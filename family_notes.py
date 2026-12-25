"""Append-only family journals. The latest snapshot is also the current document."""
from collections import Counter
from contextlib import closing
import hashlib
import re
import secrets
import uuid
from io import BytesIO

from PIL import Image, ImageOps
from difflib import unified_diff
from markdown_it import MarkdownIt
from markdown_it.common.entities import entities as _MD_ENTITIES
from markdown_it.common.normalize_url import normalizeLink as _upstream_normalize_link
from markdown_it.common.utils import (
    ASCII_TRIM_CHARS as _ASCII_TRIM_CHARS,
    MD_TRIM_CHARS,
    charCodeAt,
    charStrAt,
    isStrSpace,
    isValidEntityCode,
    isWhiteSpace,
)
from markdown_it.helpers.parse_link_destination import _Result as _LinkDestResult
from markdown_it.rules_block.heading import heading as _upstream_heading
from markdown_it.rules_block.lheading import lheading as _upstream_lheading
from markdown_it.rules_block.paragraph import paragraph as _upstream_paragraph
from markdown_it.rules_block.reference import MAX_LABEL_LENGTH, getNextLine, reference as _upstream_reference
from markdown_it.rules_block.table import (
    MAX_AUTOCOMPLETED_CELLS as _TABLE_MAX_AUTOCOMPLETED_CELLS,
    getLine as _table_get_line,
    headerLineRe as _TABLE_HEADER_LINE_RE,
)
from markdown_it.rules_inline.image import image as _upstream_image

from flask import Blueprint, Response, g, jsonify, request
from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models

api = Blueprint('families', __name__)
LIMIT = 100_000
IMAGE_REF = re.compile(r'/api/family-note/images/([0-9a-f]{32})(?![0-9a-f])')
EXACT_IMAGE_PATH = re.compile(r'^/api/family-note/images/([0-9a-f]{32})\Z')
_SAFE_URL_SCHEME = re.compile(r'^(?:https?://|mailto:)', re.IGNORECASE)
UPLOAD_IMAGE_KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_LITERAL_UPLOAD_REF = re.compile(r'upload://([A-Za-z0-9._-]+)')
MAX_IMAGE_BYTES = 12 * 1024 * 1024
IMAGE_MIME_EXTENSIONS = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp'}
IMAGE_RESPONSE_HEADERS = {
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; sandbox",
}


def _cached_parse_link_label(state, start, disableNested=False):
    """Memoized drop-in replacement for markdown-it-py parseLinkLabel to avoid slow repeated scans."""
    pos_max = state.posMax
    caches = getattr(state, '_label_end_caches', None)
    if caches is None:
        caches = {}
        state._label_end_caches = caches
    memo = caches.get(pos_max)
    if memo is None:
        memo = {}
        caches[pos_max] = memo
    disable = bool(disableNested)
    key = (start, disable)
    cached = memo.get(key)
    if cached is not None:
        return cached
    if state.src.find(']', start + 1, pos_max) < 0:
        memo[(start, False)] = -1
        memo[(start, True)] = -1
        return -1

    old_pos = state.pos
    state.pos = start + 1
    level = 1
    found = False
    skip_token = state.md.inline.skipToken

    while state.pos < pos_max:
        marker = state.src[state.pos]
        if marker == ']':
            level -= 1
            if level == 0:
                found = True
                break

        prev_pos = state.pos
        skip_token(state)
        if marker == '[':
            if prev_pos == state.pos - 1:
                sub = memo.get((prev_pos, disable))
                if sub is not None:
                    if sub < 0:
                        state.pos = old_pos
                        memo[key] = -1
                        if not disable:
                            memo[(start, True)] = -1
                        return -1
                    state.pos = sub
                    skip_token(state)
                    continue
                level += 1
            elif disable:
                state.pos = old_pos
                memo[key] = -1
                return -1

    label_end = state.pos if found else -1
    state.pos = old_pos
    memo[key] = label_end
    if label_end < 0 and not disable:
        memo[(start, True)] = -1
    elif label_end >= 0 and disable:
        memo[(start, False)] = label_end
    return label_end


_JS_TRIM_CHARS = MD_TRIM_CHARS + '\ufeff'
_JS_TRIM_RE = re.compile('[' + re.escape(_JS_TRIM_CHARS) + ']+')
_PY_ONLY_STRIP = frozenset('\x1c\x1d\x1e\x1f\x85')
_JS_UNESCAPE_ALL_RE = re.compile(
    r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])|&([a-z#][a-z0-9]{1,31});',
    re.IGNORECASE,
)
_JS_DIGITAL_ENTITY_8_RE = re.compile(r'^#(?:x[a-f0-9]{1,8}|[0-9]{1,8})$', re.IGNORECASE)
_JS_DIGITAL_ENTITY_LONG_RE = re.compile(r'^#(?:x[a-f0-9]{9,30}|[0-9]{9,31})$', re.IGNORECASE)
_JS_ENTITY_C1_MAP = (
    8364, 0, 8218, 402, 8222, 8230, 8224, 8225, 710, 8240, 352, 8249, 338, 0, 381, 0,
    0, 8216, 8217, 8220, 8221, 8226, 8211, 8212, 732, 8482, 353, 8250, 339, 0, 382, 376,
)


def _js_decode_long_codepoint(code):
    if code == 0 or 0xD800 <= code <= 0xDFFF or code > 0x10FFFF:
        return '\ufffd'
    if 128 <= code <= 159:
        mapped = _JS_ENTITY_C1_MAP[code - 128]
        if mapped:
            return chr(mapped)
    return chr(code)


def _js_unescape_all(text):
    """Port of bundled markdown-it.umd.min.js unescapeAll (including >8-digit padded entity fallback)."""
    if '\\' not in text and '&' not in text:
        return text

    def _replace(match):
        escaped = match.group(1)
        if escaped is not None:
            return escaped
        body = match.group(2)
        full = match.group(0)
        if body[0] == '#':
            if _JS_DIGITAL_ENTITY_8_RE.fullmatch(body):
                code = int(body[2:], 16) if body[1] in ('x', 'X') else int(body[1:], 10)
                return chr(code) if isValidEntityCode(code) else full
            if _JS_DIGITAL_ENTITY_LONG_RE.fullmatch(body):
                code = int(body[2:], 16) if body[1] in ('x', 'X') else int(body[1:], 10)
                return _js_decode_long_codepoint(code)
            return full
        return _MD_ENTITIES.get(body, full)

    return _JS_UNESCAPE_ALL_RE.sub(_replace, text)


def _js_trim(text):
    return text.strip(_JS_TRIM_CHARS)


def _js_normalize_link(url):
    """Normalize destination URLs using JS String.prototype.trim() semantics before mdurl."""
    trimmed = _js_trim(url)
    if not trimmed:
        return ''
    start = 0
    end = len(trimmed)
    while start < end and trimmed[start] in _PY_ONLY_STRIP:
        start += 1
    while end > start and trimmed[end - 1] in _PY_ONLY_STRIP:
        end -= 1
    if start > 0 or end < len(trimmed):
        prefix = ''.join(f'%{b:02X}' for b in trimmed[:start].encode('utf-8'))
        suffix = ''.join(f'%{b:02X}' for b in trimmed[end:].encode('utf-8'))
        trimmed = prefix + trimmed[start:end] + suffix
    return _upstream_normalize_link(trimmed)


def _js_trim_with_span(text):
    left = 0
    right = len(text)
    while left < right and text[left] in _JS_TRIM_CHARS:
        left += 1
    while right > left and text[right - 1] in _JS_TRIM_CHARS:
        right -= 1
    return text[left:right], left


def _table_split_with_cols(trimmed_line, col_base):
    """Exact equivalent of markdown-it escapedSplit returning [(cell_text, [col_offset, ...]), ...]."""
    cells = []
    pos = 0
    length = len(trimmed_line)
    is_escaped = False
    last_pos = 0
    cur_text = []
    cur_cols = []
    while pos < length:
        ch = trimmed_line[pos]
        if ch == '|':
            if not is_escaped:
                cur_text.append(trimmed_line[last_pos:pos])
                cur_cols.extend(range(col_base + last_pos, col_base + pos))
                cells.append((''.join(cur_text), cur_cols))
                cur_text = []
                cur_cols = []
                last_pos = pos + 1
            else:
                cur_text.append(trimmed_line[last_pos:pos - 1])
                cur_cols.extend(range(col_base + last_pos, col_base + pos - 1))
                last_pos = pos
        is_escaped = (ch == '\\')
        pos += 1
    cur_text.append(trimmed_line[last_pos:])
    cur_cols.extend(range(col_base + last_pos, col_base + length))
    cells.append((''.join(cur_text), cur_cols))
    return cells


def _line_raw_start(src, bmark):
    return src.rfind('\n', 0, bmark) + 1


def _table_line_col_base(state, line, trim_left):
    raw_line_start = _line_raw_start(state.src, state.bMarks[line])
    return (state.bMarks[line] - raw_line_start) + state.tShift[line] + trim_left


def _ascii_trim_with_coords(text, coords):
    left = 0
    right = len(text)
    while left < right and text[left] in _ASCII_TRIM_CHARS:
        left += 1
    while right > left and text[right - 1] in _ASCII_TRIM_CHARS:
        right -= 1
    return text[left:right], coords[left:right]


def _get_lines_with_coords(state, begin, end, indent):
    """Exact mirror of StateBlock.getLines(..., keepLastLF=False) returning (text, [(line, col), ...])."""
    if begin >= end:
        return '', []
    src = state.src
    src_len = len(src)
    chunks = []
    coords = []
    for line in range(begin, end):
        line_indent = 0
        line_start = first = state.bMarks[line]
        raw_line_start = _line_raw_start(src, line_start)
        last = state.eMarks[line] + 1 if line + 1 < end else state.eMarks[line]
        if last > src_len:
            last = src_len
        while first < last and line_indent < indent:
            ch = src[first]
            if isStrSpace(ch):
                if ch == '\t':
                    line_indent += 4 - (line_indent + state.bsCount[line]) % 4
                else:
                    line_indent += 1
            elif first - line_start < state.tShift[line]:
                line_indent += 1
            else:
                break
            first += 1
        if line_indent > indent:
            pad_len = line_indent - indent
            tab_col = (first - 1) - raw_line_start
            chunks.append(' ' * pad_len)
            coords.extend((line, tab_col) for _ in range(pad_len))
        seg = src[first:last]
        col0 = first - raw_line_start
        chunks.append(seg)
        coords.extend((line, col0 + offset) for offset in range(len(seg)))
    return ''.join(chunks), coords


def _attach_getlines_coords(state, tokens, blk_indent):
    for tok in tokens:
        if tok.type == 'inline' and tok.map:
            raw, coords = _get_lines_with_coords(state, tok.map[0], tok.map[1], blk_indent)
            trimmed, trimmed_coords = _ascii_trim_with_coords(raw, coords)
            if trimmed == tok.content:
                tok.meta['src_coords'] = trimmed_coords


def _tracking_paragraph_rule(state, startLine, endLine, silent):
    before_len = len(state.tokens)
    blk_indent = state.blkIndent
    ok = _upstream_paragraph(state, startLine, endLine, silent)
    if ok and not silent:
        _attach_getlines_coords(state, state.tokens[before_len:], blk_indent)
    return ok


def _tracking_lheading_rule(state, startLine, endLine, silent):
    before_len = len(state.tokens)
    blk_indent = state.blkIndent
    ok = _upstream_lheading(state, startLine, endLine, silent)
    if ok and not silent:
        _attach_getlines_coords(state, state.tokens[before_len:], blk_indent)
    return ok


def _tracking_heading_rule(state, startLine, endLine, silent):
    before_len = len(state.tokens)
    ok = _upstream_heading(state, startLine, endLine, silent)
    if ok and not silent:
        level = len(state.tokens[before_len].markup)
        for tok in state.tokens[before_len:]:
            if tok.type == 'inline' and tok.map:
                line = tok.map[0]
                pos = state.bMarks[line] + state.tShift[line] + level
                maximum = state.skipSpacesBack(state.eMarks[line], pos)
                tmp = state.skipCharsStrBack(maximum, '#', pos)
                if tmp > pos and isStrSpace(state.src[tmp - 1]):
                    maximum = tmp
                raw_line_start = _line_raw_start(state.src, state.bMarks[line])
                raw = state.src[pos:maximum]
                col0 = pos - raw_line_start
                coords = [(line, col0 + i) for i in range(len(raw))]
                trimmed, trimmed_coords = _ascii_trim_with_coords(raw, coords)
                if trimmed == tok.content:
                    tok.meta['src_coords'] = trimmed_coords
    return ok


def _js_trim_cell_with_cols(cell_text, cell_cols):
    left = 0
    right = len(cell_text)
    while left < right and cell_text[left] in _JS_TRIM_CHARS:
        left += 1
    while right > left and cell_text[right - 1] in _JS_TRIM_CHARS:
        right -= 1
    return cell_text[left:right], cell_cols[left:right]


def _js_table_rule(state, startLine, endLine, silent):
    """Port of markdown-it-py table rule using JS String.prototype.trim() and recording exact column maps."""
    tbody_lines = None
    if startLine + 2 > endLine:
        return False
    next_line = startLine + 1
    if state.sCount[next_line] < state.blkIndent:
        return False
    if state.is_code_block(next_line):
        return False

    pos = state.bMarks[next_line] + state.tShift[next_line]
    if pos >= state.eMarks[next_line]:
        return False
    first_ch = state.src[pos]
    pos += 1
    if first_ch not in ('|', '-', ':'):
        return False
    if pos >= state.eMarks[next_line]:
        return False
    second_ch = state.src[pos]
    pos += 1
    if second_ch not in ('|', '-', ':') and not isStrSpace(second_ch):
        return False
    if first_ch == '-' and isStrSpace(second_ch):
        return False
    while pos < state.eMarks[next_line]:
        ch = state.src[pos]
        if ch not in ('|', '-', ':') and not isStrSpace(ch):
            return False
        pos += 1

    line_text = _table_get_line(state, startLine + 1)
    columns = line_text.split('|')
    aligns = []
    for i, col in enumerate(columns):
        t = _js_trim(col)
        if not t:
            if i == 0 or i == len(columns) - 1:
                continue
            return False
        if not _TABLE_HEADER_LINE_RE.search(t):
            return False
        if charStrAt(t, len(t) - 1) == ':':
            aligns.append('center' if charStrAt(t, 0) == ':' else 'right')
        elif charStrAt(t, 0) == ':':
            aligns.append('left')
        else:
            aligns.append('')

    raw_header = _table_get_line(state, startLine)
    line_text, header_trim_left = _js_trim_with_span(raw_header)
    if '|' not in line_text:
        return False
    if state.is_code_block(startLine):
        return False
    header_cells = _table_split_with_cols(line_text, _table_line_col_base(state, startLine, header_trim_left))
    if header_cells and header_cells[0][0] == '':
        header_cells.pop(0)
    if header_cells and header_cells[-1][0] == '':
        header_cells.pop()
    column_count = len(header_cells)
    if column_count == 0 or column_count != len(aligns):
        return False
    if silent:
        return True

    old_parent_type = state.parentType
    state.parentType = 'table'
    terminator_rules = state.md.block.ruler.getRules('blockquote')

    token = state.push('table_open', 'table', 1)
    token.map = table_lines = [startLine, 0]
    token = state.push('thead_open', 'thead', 1)
    token.map = [startLine, startLine + 1]
    token = state.push('tr_open', 'tr', 1)
    token.map = [startLine, startLine + 1]
    for i, (col_text, col_map) in enumerate(header_cells):
        token = state.push('th_open', 'th', 1)
        if aligns[i]:
            token.attrs = {'style': 'text-align:' + aligns[i]}
        token = state.push('inline', '', 0)
        token.map = [startLine, startLine + 1]
        trimmed_text, trimmed_cols = _js_trim_cell_with_cols(col_text, col_map)
        token.content = trimmed_text
        token.meta['src_coords'] = [(startLine, col) for col in trimmed_cols]
        token.children = []
        state.push('th_close', 'th', -1)
    state.push('tr_close', 'tr', -1)
    state.push('thead_close', 'thead', -1)

    autocompleted_cells = 0
    next_line = startLine + 2
    while next_line < endLine:
        if state.sCount[next_line] < state.blkIndent:
            break
        if any(rule(state, next_line, endLine, True) for rule in terminator_rules):
            break
        raw_row = _table_get_line(state, next_line)
        line_text, row_trim_left = _js_trim_with_span(raw_row)
        if not line_text:
            break
        if state.is_code_block(next_line):
            break
        row_cells = _table_split_with_cols(line_text, _table_line_col_base(state, next_line, row_trim_left))
        if row_cells and row_cells[0][0] == '':
            row_cells.pop(0)
        if row_cells and row_cells[-1][0] == '':
            row_cells.pop()
        autocompleted_cells += column_count - len(row_cells)
        if autocompleted_cells > _TABLE_MAX_AUTOCOMPLETED_CELLS:
            break
        if next_line == startLine + 2:
            token = state.push('tbody_open', 'tbody', 1)
            token.map = tbody_lines = [startLine + 2, 0]
        token = state.push('tr_open', 'tr', 1)
        token.map = [next_line, next_line + 1]
        for i in range(column_count):
            token = state.push('td_open', 'td', 1)
            if aligns[i]:
                token.attrs = {'style': 'text-align:' + aligns[i]}
            token = state.push('inline', '', 0)
            token.map = [next_line, next_line + 1]
            if i < len(row_cells) and row_cells[i][0]:
                trimmed_text, trimmed_cols = _js_trim_cell_with_cols(*row_cells[i])
                token.content = trimmed_text
                token.meta['src_coords'] = [(next_line, col) for col in trimmed_cols]
            else:
                token.content = ''
            token.children = []
            state.push('td_close', 'td', -1)
        state.push('tr_close', 'tr', -1)
        next_line += 1

    if tbody_lines:
        state.push('tbody_close', 'tbody', -1)
        tbody_lines[1] = next_line
    state.push('table_close', 'table', -1)
    table_lines[1] = next_line
    state.parentType = old_parent_type
    state.line = next_line
    return True


def _js_normalize_reference(label):
    return _JS_TRIM_RE.sub(' ', _js_trim(label)).lower().upper()


class _JsReferenceMap(dict):
    """Reference dictionary matching browser markdown-it JS normalizeReference (including U+FEFF)."""

    def get(self, key, default=None):
        return super().get(_js_normalize_reference(key), default)

    def __contains__(self, key):
        return super().__contains__(_js_normalize_reference(key))

    def __getitem__(self, key):
        return super().__getitem__(_js_normalize_reference(key))

    def __setitem__(self, key, value):
        norm = _js_normalize_reference(key)
        if norm not in self:
            super().__setitem__(norm, value)


def _js_reference_rule(state, startLine, endLine, silent):
    """Wrap markdown-it-py reference rule so U+FEFF-only labels are rejected and lookup uses JS normalization."""
    pos = state.bMarks[startLine] + state.tShift[startLine]
    if not state.is_code_block(startLine) and pos < state.eMarks[startLine] and state.src[pos] == '[':
        string = state.src[pos:state.eMarks[startLine] + 1]
        maximum = len(string)
        next_line = startLine + 1
        label_end = None
        i = 1
        while i < maximum and i <= MAX_LABEL_LENGTH + 1:
            ch = string[i]
            if ch == '[':
                return False
            if ch == ']':
                label_end = i
                break
            if ch == '\n':
                line_content = getNextLine(state, next_line)
                if line_content is not None:
                    string += line_content
                    maximum = len(string)
                    next_line += 1
            elif ch == '\\':
                i += 1
                if i < maximum and string[i] == '\n':
                    line_content = getNextLine(state, next_line)
                    if line_content is not None:
                        string += line_content
                        maximum = len(string)
                        next_line += 1
            i += 1
        if label_end is not None and not _js_normalize_reference(string[1:label_end]):
            return False
        if not silent and 'references' not in state.env:
            state.env['references'] = _JsReferenceMap()
            matched = _upstream_reference(state, startLine, endLine, silent)
            if not matched and not state.env['references']:
                del state.env['references']
            return matched
    return _upstream_reference(state, startLine, endLine, silent)


def _is_escaped_dollar(src, pos):
    backslashes = 0
    i = pos - 1
    while i >= 0 and src[i] == '\\':
        backslashes += 1
        i -= 1
    return backslashes > 0 and (backslashes % 2 == 1)


def _is_js_digit_at(src, idx):
    return 0 <= idx < len(src) and '0' <= src[idx] <= '9'


def _is_md_ws_at(src, idx):
    return 0 <= idx < len(src) and isWhiteSpace(ord(src[idx]))


def _browser_dollarmath_plugin(md):
    """Port of bundled static/js/vendor/markdown-it-dollarmath.umd.min.js with journal.js options."""

    def math_inline(state, silent):
        src = state.src
        pos = state.pos
        if src[pos] != '$':
            return False
        if _is_md_ws_at(src, pos + 1):
            return False
        if _is_js_digit_at(src, pos - 1):
            return False
        if _is_escaped_dollar(src, pos):
            return False

        is_double = pos + 1 < len(src) and src[pos + 1] == '$'
        search = pos + (2 if is_double else 1)
        end = -1
        while True:
            end = src.find('$', search)
            if end < 0:
                return False
            if _is_escaped_dollar(src, end):
                search = end + 1
            elif is_double and (end + 1 >= len(src) or src[end + 1] != '$'):
                search = end + 1
            else:
                if is_double:
                    end += 1
                break

        if _is_md_ws_at(src, end - 1):
            return False
        if _is_js_digit_at(src, end + 1):
            return False

        content = src[pos + 2:end - 1] if is_double else src[pos + 1:end]
        if not content:
            return False

        if not silent:
            token = state.push('math_inline_double' if is_double else 'math_inline', 'math', 0)
            token.content = content
            token.markup = '$$' if is_double else '$'
        state.pos = end + 1
        return True

    def math_block(state, startLine, endLine, silent):
        pos = state.bMarks[startLine] + state.tShift[startLine]
        end = state.eMarks[startLine]
        if state.sCount[startLine] - state.blkIndent >= 4:
            return False
        if pos + 2 > end:
            return False
        if state.src[pos] != '$' or state.src[pos + 1] != '$':
            return False

        have_end_marker = False
        next_line = startLine
        line_text = state.src[pos:end]
        trimmed = _js_trim(line_text)
        if len(trimmed) > 3 and trimmed.endswith('$$'):
            have_end_marker = True
            end = end - 2 - (len(line_text) - len(trimmed))

        if not have_end_marker:
            fail_cache = getattr(state, '_math_block_fail_until', None)
            if fail_cache is None:
                fail_cache = {}
                state._math_block_fail_until = fail_cache
            cache_key = (state.parentType, state.blkIndent, endLine)
            if startLine < fail_cache.get(cache_key, -1):
                return False
            hit_blank = False
            while next_line + 1 < endLine:
                next_line += 1
                line_start = state.bMarks[next_line] + state.tShift[next_line]
                end = state.eMarks[next_line]
                line_text = state.src[line_start:end]
                next_trimmed = _js_trim(line_text)
                if next_trimmed.endswith('$$'):
                    have_end_marker = True
                    end = end - 2 - (len(line_text) - len(next_trimmed))
                    break
                if next_trimmed == '':
                    hit_blank = True
                    break
            if not have_end_marker:
                fail_limit = next_line if hit_blank else endLine
                if fail_limit > fail_cache.get(cache_key, -1):
                    fail_cache[cache_key] = fail_limit
                return False

        state.line = next_line + 1
        if not silent:
            token = state.push('math_block', 'math', 0)
            token.block = True
            token.content = _js_trim(state.src[pos + 2:end])
            token.markup = '$$'
            token.map = [startLine, state.line]
        return True

    md.inline.ruler.before('escape', 'math_inline', math_inline)
    md.block.ruler.before('fence', 'math_block', math_block)


def _js_parse_link_destination(string, pos, maximum):
    """Port of bundled markdown-it.umd.min.js parseLinkDestination (consumes '\\' before space)."""
    start = pos
    result = _LinkDestResult()
    if charCodeAt(string, pos) == 0x3C:
        pos += 1
        while pos < maximum:
            code = charCodeAt(string, pos)
            if code == 0x0A or code == 0x3C:
                return result
            if code == 0x3E:
                result.pos = pos + 1
                result.str = _js_unescape_all(string[start + 1:pos])
                result.ok = True
                return result
            if code == 0x5C and pos + 1 < maximum:
                pos += 2
                continue
            pos += 1
        return result

    level = 0
    while pos < maximum:
        code = charCodeAt(string, pos)
        if code is None or code == 0x20 or code < 0x20 or code == 0x7F:
            break
        if code == 0x5C and pos + 1 < maximum:
            if charCodeAt(string, pos + 1) == 0x20:
                pos += 1
                continue
            pos += 2
            continue
        if code == 0x28:
            level += 1
            if level > 32:
                return result
        if code == 0x29:
            if level == 0:
                break
            level -= 1
        pos += 1

    if start == pos or level != 0:
        return result
    result.str = _js_unescape_all(string[start:pos])
    result.pos = pos
    result.ok = True
    return result


_NEWLINE_RE = re.compile(r'\r\n?|\n')


def _tracking_image_rule(state, silent):
    """Wrap markdown-it-py image rule to record each emitted image token's span inside inline.content."""
    old_pos = state.pos
    before_len = len(state.tokens)
    ok = _upstream_image(state, silent)
    if ok and not silent and len(state.tokens) > before_len:
        tok = state.tokens[-1]
        if tok.type == 'image':
            tok.meta['inline_span'] = (old_pos, state.pos)
    return ok


def _line_bounds(text):
    bounds = []
    pos = 0
    for match in _NEWLINE_RE.finditer(text):
        bounds.append((pos, match.start()))
        pos = match.end()
    bounds.append((pos, len(text)))
    return bounds


def _build_journal_markdown(allow_upload=False):
    """Build a MarkdownIt parser aligned 1:1 with static/js/markdown.js and static/js/journal.js."""
    md = MarkdownIt('js-default', {'html': False, 'breaks': True}).use(_browser_dollarmath_plugin)
    md.block.ruler.at('table', _js_table_rule, {'alt': ['paragraph', 'reference']})
    md.block.ruler.at('reference', _js_reference_rule)
    md.block.ruler.at('heading', _tracking_heading_rule, {'alt': ['paragraph', 'reference', 'blockquote']})
    md.block.ruler.at('lheading', _tracking_lheading_rule)
    md.block.ruler.at('paragraph', _tracking_paragraph_rule)
    md.inline.ruler.at('image', _tracking_image_rule)
    md.helpers.parseLinkLabel = _cached_parse_link_label
    md.helpers.parseLinkDestination = _js_parse_link_destination
    md.normalizeLink = _js_normalize_link
    if allow_upload:
        md.validateLink = lambda url: (
            url.startswith('upload://')
            or bool(EXACT_IMAGE_PATH.fullmatch(url))
            or bool(_SAFE_URL_SCHEME.match(url))
        )
    else:
        md.validateLink = lambda url: (
            bool(EXACT_IMAGE_PATH.fullmatch(url))
            or bool(_SAFE_URL_SCHEME.match(url))
        )
    return md


_JOURNAL_MD = _build_journal_markdown(allow_upload=False)
_UPLOAD_MD = _build_journal_markdown(allow_upload=True)


def _image_occurrences(md, content):
    """Collect active top-level image token (doc_offset, src) pairs (ignoring nested images in alt text)."""
    if not content:
        return []
    bounds = None
    results = []
    for token in md.parse(content):
        if token.type != 'inline' or not token.children:
            continue
        images = [child for child in token.children if child.type == 'image' and child.attrGet('src')]
        if not images:
            continue
        if bounds is None:
            bounds = _line_bounds(content)
        src_coords = token.meta.get('src_coords')
        for child in images:
            src = child.attrGet('src')
            i_start, _ = child.meta.get('inline_span', (0, 0))
            if src_coords is not None and 0 <= i_start < len(src_coords):
                doc_line, doc_col = src_coords[i_start]
                doc_offset = bounds[doc_line][0] + doc_col if 0 <= doc_line < len(bounds) else i_start
            else:
                doc_offset = i_start
            results.append((doc_offset, src))
    return results


def _image_srcs(md, content):
    """Collect active top-level image token src values (ignoring nested images inside alt text)."""
    if not content:
        return []
    srcs = []
    for token in md.parse(content):
        if token.type != 'inline' or not token.children:
            continue
        for child in token.children:
            if child.type == 'image':
                src = child.attrGet('src')
                if src:
                    srcs.append(src)
    return srcs


def active_image_occurrences(content):
    """Return list of (doc_offset, 32-hex ID) for active site-local Markdown images in content."""
    out = []
    for pos, src in _image_occurrences(_JOURNAL_MD, content):
        match = EXACT_IMAGE_PATH.fullmatch(src)
        if match:
            out.append((pos, match.group(1)))
    return out


def active_image_counts(content):
    """Return Counter of 32-hex IDs referenced as active site-local Markdown images in content."""
    counts = Counter()
    for src in _image_srcs(_JOURNAL_MD, content):
        match = EXACT_IMAGE_PATH.fullmatch(src)
        if match:
            counts[match.group(1)] += 1
    return counts


def active_image_refs(content):
    """Return 32-hex IDs referenced as active site-local Markdown images in content."""
    return set(active_image_counts(content))


def active_upload_occurrences(content):
    """Return list of (doc_offset, key) for active upload:// Markdown images in content."""
    return [
        (pos, src[len('upload://'):])
        for pos, src in _image_occurrences(_UPLOAD_MD, content)
        if src.startswith('upload://')
    ]


def active_upload_keys(content):
    """Return active upload:// image keys referenced as Markdown images in content."""
    return [
        src[len('upload://'):]
        for src in _image_srcs(_UPLOAD_MD, content)
        if src.startswith('upload://')
    ]


def _is_destination_candidate(content, start):
    """True only when content[start:] sits where a CommonMark inline or reference destination can begin."""
    i = start - 1
    saw_inner_ws = False
    while i >= 0 and content[i] in ' \t':
        saw_inner_ws = True
        i -= 1
    if i >= 0 and content[i] == '<':
        i -= 1
    elif saw_inner_ws:
        i = start - 1
    while i >= 0 and content[i] in ' \t\r\n>':
        i -= 1
    return (
        i >= 1
        and content[i] in ('(', ':')
        and content[i - 1] == ']'
        and not _is_escaped_dollar(content, i - 1)
    )


def _upload_image_spans_with_srcs(content):
    """Locate exact literal upload://<key> source spans via unique nonce tagging."""
    orig_srcs = _image_srcs(_UPLOAD_MD, content)
    upload_srcs = [src for src in orig_srcs if src.startswith('upload://')]
    if not upload_srcs:
        return orig_srcs, []

    for src in upload_srcs:
        key = src[len('upload://'):]
        if not UPLOAD_IMAGE_KEY.fullmatch(key) or key == 'payload':
            raise BadRequest('图片占位符格式无效，仅允许字母、数字、点、下划线和连字符')

    occurrences = [
        (m.start(), m.end(), m.group(1))
        for m in _LITERAL_UPLOAD_REF.finditer(content)
        if _is_destination_candidate(content, m.start())
    ]
    if not occurrences:
        raise BadRequest('图片占位符必须使用字面 upload://<key> 语法，不支持转义或 HTML 实体编码')

    unescaped_content = _js_unescape_all(content)
    nonce = secrets.token_hex(4)
    while nonce in content or nonce in unescaped_content:
        nonce = secrets.token_hex(4)

    pieces = []
    cursor = 0
    tag_to_occ = {}
    for idx, (start, end, key) in enumerate(occurrences):
        tag = f'upload://{nonce}_{idx}_{nonce}'
        tag_to_occ[tag] = (start, end, key)
        pieces.append(content[cursor:start])
        pieces.append(tag)
        cursor = end
    pieces.append(content[cursor:])
    tagged_content = ''.join(pieces)

    tagged_srcs = _image_srcs(_UPLOAD_MD, tagged_content)
    if len(tagged_srcs) != len(orig_srcs):
        raise BadRequest('图片占位符语法无效，请使用标准的 ![说明](upload://<key>) 写法')

    tag_re = re.compile(rf'upload://{nonce}_(\d+)_{nonce}')
    spans = []
    seen_spans = set()
    for orig_src, tagged_src in zip(orig_srcs, tagged_srcs):
        if orig_src.startswith('upload://'):
            occ = tag_to_occ.get(tagged_src)
            if occ is None or occ[2] != orig_src[len('upload://'):]:
                raise BadRequest('图片占位符必须使用字面 upload://<key> 语法，不支持转义或 HTML 实体编码')
            span_key = (occ[0], occ[1])
            if span_key not in seen_spans:
                seen_spans.add(span_key)
                spans.append(occ)
        else:
            restored = tag_re.sub(
                lambda m: ('upload://' + tag_to_occ[m.group(0)][2]) if m.group(0) in tag_to_occ else m.group(0),
                tagged_src,
            )
            if restored != orig_src:
                raise BadRequest('图片占位符语法无效，请使用标准的 ![说明](upload://<key>) 写法')

    spans.sort(key=lambda item: item[0])
    return orig_srcs, spans


def upload_image_spans(content):
    """Return active Markdown image destination spans using literal upload:// placeholders."""
    return _upload_image_spans_with_srcs(content)[1]


def decode_image(file):
    raw = file.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise BadRequest('单张图片不能超过 12 MB')
    try:
        with Image.open(BytesIO(raw), formats=('PNG', 'JPEG', 'WEBP')) as image:
            if image.width * image.height > 12_000_000 or getattr(image, 'is_animated', False):
                raise BadRequest('仅支持不超过 1200 万像素的静态图片')
            fmt = image.format
            rendered = ImageOps.exif_transpose(image)
            if fmt == 'PNG':
                if 'transparency' in rendered.info:
                    rendered = rendered.convert('RGBA')
                options = dict(optimize=True)
            elif fmt == 'WEBP':
                options = dict(quality=90, method=4)
            else:
                if rendered.mode not in ('RGB', 'L'):
                    rendered = rendered.convert('RGB')
                options = dict(quality=90, optimize=True)
            rendered.info.clear()
            output = BytesIO()
            rendered.save(output, format=fmt, **options)
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError, EOFError) as exc:
        raise BadRequest('请上传有效的 PNG、JPEG 或 WebP 图片') from exc
    if output.tell() > MAX_IMAGE_BYTES:
        raise BadRequest('转换后单张图片不能超过 12 MB')
    return 'image/' + fmt.lower(), output.getvalue()


def clean_image_filename(filename, key, mime):
    raw = filename if isinstance(filename, str) else ''
    name = re.sub(r'[\x00-\x1f\x7f]', '', raw.replace('\\', '/').split('/')[-1]).strip()
    if name in ('', '.', '..'):
        return key + IMAGE_MIME_EXTENSIONS.get(mime, '')
    return name[:120]


def stage_proposal_images(files, new_text, family):
    """Validate and re-encode 1-8 external proposal images, rewriting upload://<key> refs."""
    validate(new_text)
    if not files or len(files) > 8:
        raise BadRequest('请一次附带 1 至 8 张新图片')
    orig_srcs, spans = _upload_image_spans_with_srcs(new_text)
    refs = {ref for _, _, ref in spans}
    file_by_key = {}
    for key, file in files:
        if not isinstance(key, str) or not UPLOAD_IMAGE_KEY.fullmatch(key) or key == 'payload':
            raise BadRequest('上传的图片字段名无效，仅允许字母、数字、点、下划线和连字符')
        if key in file_by_key:
            raise BadRequest(f'上传的图片字段名重复：{key}')
        if key not in refs:
            raise BadRequest(f'上传的图片 {key} 未在正文中以 Markdown 插图语法引用')
        file_by_key[key] = file
    missing = sorted(refs - file_by_key.keys())
    if missing:
        raise BadRequest(
            '正文中的插图占位符缺少对应的上传文件：'
            + ', '.join('upload://' + key for key in missing)
        )
    ordered = [(key, file_by_key[key]) for key in dict.fromkeys(ref for _, _, ref in spans)]
    staged = []
    mapping = {}
    for key, file in ordered:
        mime, data = decode_image(file)
        image_id = uuid.uuid4().hex
        mapping[key] = image_id
        staged.append({
            'id': image_id,
            'key': key,
            'family': family,
            'filename': clean_image_filename(getattr(file, 'filename', ''), key, mime),
            'mime': mime,
            'data': data,
            'size': len(data),
        })
    pieces = []
    cursor = 0
    for start, end, ref in spans:
        pieces.append(new_text[cursor:start])
        pieces.append('/api/family-note/images/' + mapping[ref])
        cursor = end
    pieces.append(new_text[cursor:])
    rewritten = ''.join(pieces)
    validate(rewritten)
    expected_srcs = [
        '/api/family-note/images/' + mapping[src[len('upload://'):]]
        if src.startswith('upload://') else src
        for src in orig_srcs
    ]
    rewritten_occurrences = _image_occurrences(_JOURNAL_MD, rewritten)
    if [src for _, src in rewritten_occurrences] != expected_srcs:
        raise BadRequest('图片占位符替换后 Markdown 结构发生变化，请检查插图语法')
    positions_by_id = {}
    for pos, src in rewritten_occurrences:
        match = EXACT_IMAGE_PATH.fullmatch(src)
        if match:
            positions_by_id.setdefault(match.group(1), []).append(pos)
    for item in staged:
        item['positions'] = positions_by_id.get(item['id'], [])
    return rewritten, staged


def uploaded_images():
    content = request.form.get('content')
    validate(content)
    refs = set(IMAGE_REF.findall(content))
    files = list(request.files.items(multi=True))
    if not files or len(files) > 8:
        raise BadRequest('请一次保存 1 至 8 张新图片')
    images = {}
    for key, file in files:
        if key not in refs or key in images:
            raise BadRequest('图片引用无效或重复')
        images[key] = decode_image(file)
    return content, images


@api.get('/api/family-note/images/<image_id>')
def image(image_id):
    with closing(models.get_db()) as conn:
        row = conn.execute('SELECT family, mime, data FROM family_images WHERE id=?', (image_id,)).fetchone()
        if row is not None and g.get('read_only_token'):
            latest = conn.execute(
                'SELECT content FROM family_versions WHERE family=? ORDER BY id DESC LIMIT 1',
                (row['family'],),
            ).fetchone()
            if latest is None or image_id not in active_image_refs(latest['content']):
                row = None
    if row is None:
        raise NotFound('图片不存在')
    return Response(row['data'], mimetype=row['mime'], headers=IMAGE_RESPONSE_HEADERS)


def validate(content):
    if not isinstance(content, str) or len(content) > LIMIT:
        raise BadRequest('研究记录必须是最多 100,000 字符的文本')
    try:
        content.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise BadRequest('研究记录包含无效的 Unicode 字符') from exc


def get(conn, name):
    row = conn.execute('SELECT * FROM family_versions WHERE family=? ORDER BY id DESC LIMIT 1',
                       (name,)).fetchone()
    if not row and (not name or not conn.execute('SELECT 1 FROM samples WHERE family=?', (name,)).fetchone()):
        raise NotFound('体系不存在')
    doc = dict(row) if row else dict(family=name, content='', id=None)
    doc['version'] = digest(name, doc['id'])
    return doc


def digest(name, revision):
    # Immutable, never reused snapshot IDs distinguish even a restore to identical text.
    return hashlib.sha256(f'{name}:{revision}'.encode()).hexdigest()


def validate_images(conn, name, content, allowed_ids=(), active_ids=None):
    ids = set(IMAGE_REF.findall(content))
    ids.update(active_image_refs(content) if active_ids is None else active_ids)
    for key in ids:
        if key in allowed_ids:
            continue
        if not conn.execute('SELECT 1 FROM family_images WHERE id=? AND family=?', (key, name)).fetchone():
            raise BadRequest('图片不属于当前研究记录或已失效')


def snapshot(conn, name, content, source, summary):
    validate(content)
    validate_images(conn, name, content)
    conn.execute('INSERT INTO family_versions(family,origin,content,source,summary,created_at) '
                 'VALUES(?,?,?,?,?,?)', (name, name, content, source, summary, config.get_local_now().isoformat()))
    return get(conn, name)


def save(conn, current, content, source, summary=''):
    if content == current['content']:
        return current
    return snapshot(conn, current['family'], content, source, summary)


def version(conn, name, revision):
    if type(revision) is not int or not 0 < revision <= 2**63 - 1:
        raise BadRequest('版本号无效')
    row = conn.execute('SELECT * FROM family_versions WHERE family=? AND id=?', (name, revision)).fetchone()
    if not row:
        raise NotFound('未找到该版本')
    return dict(row)


def rename(conn, source, target, data):
    counts = dict(conn.execute('SELECT family,count(*) FROM samples WHERE family IN (?,?) GROUP BY family',
                               (source, target)))
    ids = dict(conn.execute('SELECT family,max(id) FROM family_versions WHERE family IN (?,?) GROUP BY family',
                            (source, target)))
    known = counts.keys() | ids.keys()
    if source not in known or (target in known and data.get('merge') is not True):
        raise Conflict('体系已变化，请刷新并确认是否合并')
    for key, name in [('source', source), ('target', target)]:
        if counts.get(name, 0) != data.get(key + '_count'):
            raise Conflict('样品数量已变化，请刷新后重新确认')
        expected = digest(name, ids[name]) if name in ids else None
        if data.get(key + '_version') != expected:
            raise Conflict('研究记录已变化，请重新确认')
    if source in ids:
        old = get(conn, source)['content']
        base = get(conn, target)['content'] if target in ids else ''
        conn.execute('UPDATE family_versions SET family=? WHERE family=?', (target, source))
        conn.execute('UPDATE family_images SET family=? WHERE family=?', (target, source))
        if target in known:
            combined = f'{base}\n\n---\n\n## 合并自 {source}\n\n{old}' if base and old else base or old
            snapshot(conn, target, combined, 'merge', source)
    return counts.get(source, 0)


@api.get('/api/families')
def index():
    with closing(models.get_db()) as conn:
        rows = conn.execute("""
            WITH counts AS (SELECT family, count(*) AS n FROM samples WHERE family<>'' GROUP BY family),
                 notes AS (SELECT family, max(id) AS revision FROM family_versions GROUP BY family)
            SELECT family, n, revision FROM counts LEFT JOIN notes USING(family)
            UNION ALL SELECT family, 0, revision FROM notes WHERE family NOT IN (SELECT family FROM counts)
            ORDER BY n DESC, family
        """)
        result = jsonify([dict(name=name, count=n, version=digest(name, rev) if rev else None)
                          for name, n, rev in rows])
        result.cache_control.no_store = True
        return result


def response(doc):
    result = jsonify(doc)
    result.set_etag(doc['version'])
    result.cache_control.no_store = True
    return result


@api.get('/api/families/<path:name>')
def detail(name):
    with closing(models.get_db()) as conn:
        return response(get(conn, models.family_name(name)))


@api.get('/api/family-note')
def read():
    return detail(request.args.get('name'))


def changes(before, after):
    return list(unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                             fromfile='before', tofile='after', n=2, lineterm=''))[2:]


@api.get('/api/family-note/history')
def history():
    name = models.family_name(request.args.get('name'))
    with closing(models.get_db()) as conn:
        if 'id' in request.args:
            past = version(conn, name, request.args.get('id', type=int))
            current = get(conn, name)
            if request.if_match.star_tag or not request.if_match.contains_weak(current['version']):
                raise Conflict('研究记录已变化，请重新加载')
            result = jsonify(**past, diff=changes(past['content'], current['content']))
        else:
            result = jsonify([dict(r) for r in conn.execute(
                'SELECT id,origin,source,summary,created_at FROM family_versions WHERE family=? ORDER BY id DESC',
                (name,))])
        result.cache_control.no_store = True
        return result


@api.route('/api/family-note', methods=['PUT', 'DELETE'])
def write():
    name = models.family_name(request.args.get('name'))
    # Decode before taking SQLite's write lock. The revision check and both inserts are atomic.
    upload = request.method == 'PUT' and request.mimetype == 'multipart/form-data'
    if not request.if_match or request.if_match.star_tag:
        raise Conflict('研究记录已变化，请重新加载')
    if upload:
        content, images = uploaded_images()
    with models.transaction() as conn:
        current = get(conn, name)
        if not request.if_match.contains_weak(current['version']):
            raise Conflict('研究记录已变化，请重新加载')
        if request.method == 'DELETE':
            if conn.execute('SELECT 1 FROM samples WHERE family=?', (name,)).fetchone():
                raise Conflict('仅可删除没有样品的体系记录')
            conn.execute('DELETE FROM family_images WHERE family=?', (name,))
            conn.execute('DELETE FROM family_versions WHERE family=?', (name,))
            if conn.execute('PRAGMA auto_vacuum').fetchone()[0] == 2:
                conn.execute('PRAGMA incremental_vacuum').fetchall()
            return '', 204
        if upload:
            if content == current['content']:
                raise Conflict('正文未变化，请重新打开记录')
            for key, (mime, data) in images.items():
                if conn.execute('SELECT 1 FROM family_images WHERE id=?', (key,)).fetchone():
                    raise Conflict('图片已存在，请重新打开记录')
                conn.execute('INSERT INTO family_images(id,family,mime,data) VALUES(?,?,?,?)',
                             (key, name, mime, data))
            return response(save(conn, current, content, 'manual'))
        data = request.get_json()
        if not isinstance(data, dict):
            raise BadRequest('无效的研究记录')
        if 'restore' in data:
            previous = version(conn, name, data['restore'])
            return response(save(conn, current, previous['content'], 'restore', previous['created_at']))
        return response(save(conn, current, data.get('content'), 'manual'))
