"""Append-only family journals. The latest snapshot is also the current document."""
from contextlib import closing
import hashlib
import html
import re
import uuid
from io import BytesIO

from PIL import Image, ImageOps
from difflib import unified_diff

from flask import Blueprint, Response, g, jsonify, request
from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models

api = Blueprint('families', __name__)
LIMIT = 100_000
IMAGE_REF = re.compile(r'/api/family-note/images/([0-9a-f]{32})(?![0-9a-f])')
EXACT_IMAGE_PATH = re.compile(r'^/api/family-note/images/([0-9a-f]{32})$')
UPLOAD_IMAGE_KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
MAX_IMAGE_BYTES = 12 * 1024 * 1024
IMAGE_MIME_EXTENSIONS = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp'}
IMAGE_RESPONSE_HEADERS = {
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; sandbox",
}
_ASCII_PUNCT = frozenset(r'!"#$%&' "'" r'()*+,-./:;<=>?@[\]^_`{|}~')
_FENCE_OPEN = re.compile(r'^([ ]{0,3})(`{3,}|~{3,})(.*)$')
_BLOCKQUOTE_PREFIX = re.compile(r'^[ ]{0,3}>[ ]?')
_LIST_MARKER = re.compile(r'^([ ]{0,3})([-+*]|\d{1,9}[.)])([ \t]+|$)')
_REF_DEF_LABEL = re.compile(r'^[ ]{0,3}\[([^\[\]\n]{1,999})\]:[ \t]*')
_AUTOLINK_SCHEME = re.compile(r'^[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\x00-\x20<>]*$')
_AUTOLINK_EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


_UNESCAPE_PUNCT = re.compile(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])')


def _unescape_destination(raw):
    return html.unescape(_UNESCAPE_PUNCT.sub(r'\1', raw))


def _normalize_ref_label(label):
    return ' '.join(label.strip().split()).casefold()


def _advance_columns(text, pos, target_cols, start_col=0):
    """Consume up to target_cols visual columns of spaces/tabs from text[pos:]. Return (new_pos, cols_consumed)."""
    col = start_col
    n = len(text)
    while pos < n and col - start_col < target_cols:
        ch = text[pos]
        if ch == ' ':
            col += 1
            pos += 1
        elif ch == '\t':
            step = 4 - (col % 4)
            if col - start_col + step > target_cols:
                break
            col += step
            pos += 1
        else:
            break
    return pos, col - start_col


def _leading_indent_cols(text, pos, start_col=0):
    """Measure leading spaces/tabs visual columns starting at text[pos:]. Return (first_non_ws_pos, cols)."""
    col = start_col
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch == ' ':
            col += 1
            pos += 1
        elif ch == '\t':
            col += 4 - (col % 4)
            pos += 1
        else:
            break
    return pos, col - start_col


def _parse_destination(text, pos, end):
    """Parse a CommonMark link/image destination starting at pos. Return (dstart, dend, next_pos) or None."""
    if pos >= end:
        return None
    if text[pos] == '<':
        start = pos + 1
        i = start
        while i < end:
            ch = text[i]
            if ch == '\\' and i + 1 < end and text[i + 1] in _ASCII_PUNCT:
                i += 2
                continue
            if ch in ('\n', '\r', '<'):
                return None
            if ch == '>':
                return start, i, i + 1
            i += 1
        return None
    start = pos
    i = pos
    depth = 0
    while i < end:
        ch = text[i]
        if ch == '\\' and i + 1 < end and text[i + 1] in _ASCII_PUNCT:
            i += 2
            continue
        if ord(ch) <= 0x20 or ord(ch) == 0x7F:
            break
        if ch == '(':
            depth += 1
        elif ch == ')':
            if depth == 0:
                break
            depth -= 1
        i += 1
    if i == start or depth != 0:
        return None
    return start, i, i


def _skip_optional_title(text, pos, end, unclosed_until=None):
    """Skip optional whitespace and optional CommonMark title. Strictly linear with unclosed_until cache."""
    i = pos
    while i < end and text[i] in ' \t':
        i += 1
    had_ws = i > pos
    if i < end and text[i] in '\r\n':
        i += 2 if text[i:i + 2] == '\r\n' else 1
        while i < end and text[i] in ' \t':
            i += 1
        had_ws = True
    if not had_ws or i >= end or text[i] not in ('"', "'", '('):
        return i
    quote = text[i]
    if unclosed_until is not None and i < unclosed_until.get(quote, -1):
        return None
    close = ')' if quote == '(' else quote
    j = i + 1
    while j < end:
        ch = text[j]
        if ch == '\\' and j + 1 < end and text[j + 1] in _ASCII_PUNCT:
            j += 2
            continue
        if ch == close:
            k = j + 1
            while k < end and text[k] in ' \t':
                k += 1
            if k < end and text[k] in '\r\n':
                k += 2 if text[k:k + 2] == '\r\n' else 1
                while k < end and text[k] in ' \t':
                    k += 1
            return k
        if ch == '(' and quote == '(':
            return None
        if ch == '\n' and j + 1 < end:
            # CommonMark titles cannot contain blank lines.
            nxt = j + 1
            while nxt < end and text[nxt] in ' \t':
                nxt += 1
            if nxt < end and text[nxt] in '\r\n':
                if unclosed_until is not None:
                    unclosed_until[quote] = j
                return None
        j += 1
    if unclosed_until is not None:
        unclosed_until[quote] = end
    return None


def _is_standalone_title(rest):
    """Check if a stripped line is a valid standalone CommonMark link title."""
    s = rest.strip(' \t')
    if not s or s[0] not in ('"', "'", '('):
        return False
    after = _skip_optional_title(' ' + s, 0, len(s) + 1)
    return after == len(s) + 1


def _strip_containers_for_check(body, containers):
    """Strip expected container sequence [('bq',), ('list', indent), ...] from body; return rem or None."""
    pos = 0
    col = 0
    n = len(body)
    for kind, req in containers:
        if kind == 'bq':
            ws_pos, ws_cols = _leading_indent_cols(body, pos, col)
            if ws_cols <= 3 and ws_pos < n and body[ws_pos] == '>':
                pos = ws_pos + 1
                col += ws_cols + 1
                if pos < n and body[pos] == ' ':
                    pos += 1
                    col += 1
                elif pos < n and body[pos] == '\t' and (4 - (col % 4)) == 1:
                    pos += 1
                    col += 1
            else:
                return None
        else:
            if body[pos:].strip(' \t') == '':
                return ''
            pos2, consumed = _advance_columns(body, pos, req, col)
            if consumed < req:
                return None
            pos = pos2
            col += consumed
    return body[pos:]


def _preprocess_markdown(text):
    """Mask code/math blocks and ref-def lines (preserving char offsets) and collect CommonMark ref_defs."""
    raw_lines = text.splitlines(keepends=True)
    lines = []
    offset = 0
    for line in raw_lines:
        nl_len = 2 if line.endswith('\r\n') else (1 if line.endswith(('\n', '\r')) else 0)
        body = line[:-nl_len] if nl_len else line
        nl = line[len(body):]
        lines.append((offset, body, nl))
        offset += len(line)

    n_lines = len(lines)
    masked_lines = [None] * n_lines
    ref_defs = {}

    fence_char = None
    fence_len = 0
    fence_containers = ()
    active_containers = []  # interleaved ('bq', 0) and ('list', indent_delta)
    prev_blank = True
    in_indented_code = False
    can_start_def = True
    math_fail_keys = set()

    idx = 0
    while idx < n_lines:
        line_offset, body, nl = lines[idx]
        if masked_lines[idx] is not None:
            idx += 1
            continue

        # 1. Inside an open fenced code block.
        if fence_char is not None:
            rem = _strip_containers_for_check(body, fence_containers)
            if rem is None:
                fence_char = None
            else:
                masked_lines[idx] = ' ' * len(body) + nl
                if rem and re.match(r'^[ ]{0,3}' + re.escape(fence_char) + r'{' + str(fence_len) + r',}[ \t]*$', rem):
                    fence_char = None
                    prev_blank = True
                    in_indented_code = False
                    can_start_def = True
                idx += 1
                continue

        # 2. Match existing active containers (interleaved blockquotes & lists), then open any new ones.
        pos = 0
        col = 0
        n_body = len(body)
        matched_containers = []
        blank_mid = False
        for kind, req in active_containers:
            if kind == 'bq':
                ws_pos, ws_cols = _leading_indent_cols(body, pos, col)
                if ws_cols <= 3 and ws_pos < n_body and body[ws_pos] == '>':
                    pos = ws_pos + 1
                    col += ws_cols + 1
                    if pos < n_body and body[pos] == ' ':
                        pos += 1
                        col += 1
                    elif pos < n_body and body[pos] == '\t' and (4 - (col % 4)) == 1:
                        pos += 1
                        col += 1
                    matched_containers.append(('bq', 0))
                else:
                    break
            else:
                if body[pos:].strip(' \t') == '':
                    blank_mid = True
                    matched_containers.append(('list', req))
                    break
                pos2, consumed = _advance_columns(body, pos, req, col)
                if consumed < req:
                    break
                pos = pos2
                col += consumed
                matched_containers.append(('list', req))

        if blank_mid or body[pos:].strip(' \t') == '':
            active_containers = matched_containers
            masked_lines[idx] = ' ' * n_body + nl
            prev_blank = True
            can_start_def = True
            idx += 1
            continue

        opened_container = False
        while pos < n_body:
            ws_pos, ws_cols = _leading_indent_cols(body, pos, col)
            if ws_cols <= 3 and ws_pos < n_body and body[ws_pos] == '>':
                pos = ws_pos + 1
                col += ws_cols + 1
                if pos < n_body and body[pos] == ' ':
                    pos += 1
                    col += 1
                elif pos < n_body and body[pos] == '\t' and (4 - (col % 4)) == 1:
                    pos += 1
                    col += 1
                matched_containers.append(('bq', 0))
                opened_container = True
                prev_blank = True
                in_indented_code = False
                can_start_def = True
                continue
            rem = body[pos:]
            lm = _LIST_MARKER.match(rem)
            if lm:
                marker_end = lm.end()
                if marker_end == len(rem):
                    marker_width = len(lm.group(1)) + len(lm.group(2)) + 1
                else:
                    marker_width = _leading_indent_cols(rem, len(lm.group(1)) + len(lm.group(2)), col)[1] + len(lm.group(1)) + len(lm.group(2))
                pos += marker_end
                col += marker_width
                matched_containers.append(('list', marker_width))
                opened_container = True
                prev_blank = True
                in_indented_code = False
                can_start_def = True
                continue
            break

        active_containers = matched_containers
        containers_tuple = tuple(active_containers)
        rest = body[pos:]
        if rest.strip(' \t') == '':
            masked_lines[idx] = ' ' * n_body + nl
            prev_blank = True
            can_start_def = True
            idx += 1
            continue

        # 3. Indented code block (>=4 visual columns past active container).
        _, extra_cols = _leading_indent_cols(body, pos, col)
        if extra_cols >= 4 and (in_indented_code or prev_blank):
            masked_lines[idx] = ' ' * n_body + nl
            in_indented_code = True
            prev_blank = False
            can_start_def = False
            idx += 1
            continue
        in_indented_code = False

        # 4. Fenced code block opener (top-level, in blockquotes, or in lists).
        fm = _FENCE_OPEN.match(rest)
        if fm and not (fm.group(2)[0] == '`' and '`' in fm.group(3)):
            fence_char = fm.group(2)[0]
            fence_len = len(fm.group(2))
            fence_containers = containers_tuple
            masked_lines[idx] = ' ' * n_body + nl
            prev_blank = False
            can_start_def = False
            idx += 1
            continue

        # 5. Block math $$ (matching markdown-it-dollarmath: single-line or closed multi-line).
        if re.match(r'^[ ]{0,3}\$\$', rest):
            stripped_rest = rest.lstrip(' ')
            if len(stripped_rest) > 4 and stripped_rest.rstrip(' \t').endswith('$$'):
                masked_lines[idx] = ' ' * n_body + nl
                prev_blank = True
                can_start_def = True
                idx += 1
                continue
            if stripped_rest.strip(' \t') == '$$':
                if containers_tuple not in math_fail_keys:
                    close_idx = None
                    for j in range(idx + 1, n_lines):
                        j_rem = _strip_containers_for_check(lines[j][1], containers_tuple)
                        if j_rem is None:
                            break
                        if j_rem.rstrip(' \t').endswith('$$') and j_rem.strip(' \t'):
                            close_idx = j
                            break
                    if close_idx is not None:
                        for j in range(idx, close_idx + 1):
                            masked_lines[j] = ' ' * len(lines[j][1]) + lines[j][2]
                        prev_blank = True
                        can_start_def = True
                        idx = close_idx + 1
                        continue
                    math_fail_keys.add(containers_tuple)

        # 6. Link reference definition (top-level, inside blockquotes, or inside lists; single or multi-line).
        if can_start_def:
            rm = _REF_DEF_LABEL.match(rest)
            if rm:
                label = _normalize_ref_label(rm.group(1))
                after_colon = rm.end()
                if label and after_colon < len(rest):
                    parsed = _parse_destination(rest, after_colon, len(rest))
                    if parsed is not None:
                        dstart, dend, after_dest = parsed
                        after_title = _skip_optional_title(rest, after_dest, len(rest))
                        if after_title is not None and rest[after_title:].strip(' \t') == '':
                            had_title = rest[after_dest:].strip(' \t') != ''
                            if label not in ref_defs:
                                abs_s = line_offset + pos + dstart
                                abs_e = line_offset + pos + dend
                                ref_defs[label] = (abs_s, abs_e, text[abs_s:abs_e])
                            masked_lines[idx] = ' ' * n_body + nl
                            if not had_title and idx + 1 < n_lines:
                                nxt_rem = _strip_containers_for_check(lines[idx + 1][1], containers_tuple)
                                if nxt_rem and _is_standalone_title(nxt_rem):
                                    masked_lines[idx + 1] = ' ' * len(lines[idx + 1][1]) + lines[idx + 1][2]
                                    idx += 1
                            prev_blank = False
                            can_start_def = True
                            idx += 1
                            continue
                elif label and after_colon == len(rest) and idx + 1 < n_lines:
                    nxt_offset, nxt_body, nxt_nl = lines[idx + 1]
                    nxt_rem = _strip_containers_for_check(nxt_body, containers_tuple)
                    if nxt_rem and nxt_rem.strip(' \t'):
                        nxt_prefix_len = len(nxt_body) - len(nxt_rem)
                        d_pos = len(nxt_rem) - len(nxt_rem.lstrip(' \t'))
                        parsed = _parse_destination(nxt_rem, d_pos, len(nxt_rem))
                        if parsed is not None:
                            dstart, dend, after_dest = parsed
                            after_title = _skip_optional_title(nxt_rem, after_dest, len(nxt_rem))
                            if after_title is not None and nxt_rem[after_title:].strip(' \t') == '':
                                had_title = nxt_rem[after_dest:].strip(' \t') != ''
                                if label not in ref_defs:
                                    abs_s = nxt_offset + nxt_prefix_len + dstart
                                    abs_e = nxt_offset + nxt_prefix_len + dend
                                    ref_defs[label] = (abs_s, abs_e, text[abs_s:abs_e])
                                masked_lines[idx] = ' ' * n_body + nl
                                masked_lines[idx + 1] = ' ' * len(nxt_body) + nxt_nl
                                idx += 1
                                if not had_title and idx + 1 < n_lines:
                                    t_rem = _strip_containers_for_check(lines[idx + 1][1], containers_tuple)
                                    if t_rem and _is_standalone_title(t_rem):
                                        masked_lines[idx + 1] = ' ' * len(lines[idx + 1][1]) + lines[idx + 1][2]
                                        idx += 1
                                prev_blank = False
                                can_start_def = True
                                idx += 1
                                continue

        # Normal inline-scannable line: mask container prefixes to spaces so offsets stay 1:1.
        masked_lines[idx] = (' ' * pos) + rest + nl
        prev_blank = False
        can_start_def = False
        idx += 1

    return ''.join(masked_lines), ref_defs


def _find_paragraph_end(text, pos, end):
    """Find the end of the current paragraph (blank line or end of text)."""
    i = pos
    while i < end:
        nl = text.find('\n', i, end)
        if nl < 0:
            return end
        j = nl + 1
        while j < end and text[j] in ' \t\r':
            j += 1
        if j < end and text[j] == '\n':
            return nl
        i = nl + 1
    return end


def _parse_inline_tail(masked, open_paren, end, unclosed_quotes):
    """Parse '(dest [title])' starting at '('. Return (dstart, dend, close_paren) or None."""
    pos = open_paren + 1
    while pos < end and masked[pos] in ' \t':
        pos += 1
    if pos < end and masked[pos] in '\r\n':
        pos += 2 if masked[pos:pos + 2] == '\r\n' else 1
        while pos < end and masked[pos] in ' \t':
            pos += 1
    parsed = _parse_destination(masked, pos, end)
    if parsed is None:
        return None
    dstart, dend, after_dest = parsed
    after_title = _skip_optional_title(masked, after_dest, end, unclosed_quotes)
    if after_title is not None and after_title < end and masked[after_title] == ')':
        return dstart, dend, after_title
    return None


def _scan_markdown_images(text):
    """Single-pass O(N) CommonMark + DollarMath scanner returning active image (dstart, dend, dest_str, is_ref)."""
    if not text:
        return []
    masked, ref_defs = _preprocess_markdown(text)
    n = len(masked)
    bracket_stack = []  # entries: [open_pos, is_image, active]
    records = []        # entries: (open_pos, dstart, dend, dest_str, is_ref)

    failed_backticks = set()
    double_dollar_fail_until = -1
    single_dollar_fail_until = -1
    unclosed_quotes = {}

    i = 0
    while i < n:
        ch = masked[i]
        if ch == '\\' and i + 1 < n and masked[i + 1] in _ASCII_PUNCT:
            i += 2
            continue

        # Inline code span (O(N) via failed_backticks cache).
        if ch == '`':
            ticks = 0
            while i + ticks < n and masked[i + ticks] == '`':
                ticks += 1
            if ticks not in failed_backticks:
                j = i + ticks
                found = -1
                while j < n:
                    if masked[j] == '`':
                        run = 0
                        while j + run < n and masked[j + run] == '`':
                            run += 1
                        if run == ticks:
                            found = j + run
                            break
                        j += run
                    else:
                        j += 1
                if found != -1:
                    i = found
                    continue
                failed_backticks.add(ticks)
            i += ticks
            continue

        # Inline math $$...$$ and $...$ (markdown-it-dollarmath: allow_space=False, allow_digits=False).
        if ch == '$':
            if i + 1 < n and masked[i + 1] == '$':
                if i >= double_dollar_fail_until:
                    para_end = _find_paragraph_end(masked, i + 2, n)
                    j = i + 2
                    found = -1
                    while j + 1 < para_end:
                        if masked[j] == '\\' and masked[j + 1] in _ASCII_PUNCT:
                            j += 2
                            continue
                        if masked[j] == '$' and masked[j + 1] == '$':
                            found = j + 2
                            break
                        j += 1
                    if found != -1:
                        i = found
                        continue
                    double_dollar_fail_until = para_end
                i += 2
                continue
            if i >= single_dollar_fail_until and i + 1 < n and masked[i + 1] not in ' \t\r\n':
                para_end = _find_paragraph_end(masked, i + 1, n)
                j = i + 1
                found = -1
                while j < para_end:
                    if masked[j] == '\\' and j + 1 < para_end and masked[j + 1] in _ASCII_PUNCT:
                        j += 2
                        continue
                    if masked[j] == '$':
                        if masked[j - 1] not in ' \t\r\n' and not (j + 1 < n and masked[j + 1].isascii() and masked[j + 1].isdigit()):
                            found = j + 1
                            break
                    j += 1
                if found != -1:
                    i = found
                    continue
                single_dollar_fail_until = para_end
            i += 1
            continue

        # Autolink <scheme:...> or <email>.
        if ch == '<':
            gt = masked.find('>', i + 1, min(n, i + 2048))
            if gt != -1:
                inner = masked[i + 1:gt]
                if '\n' not in inner and '\r' not in inner and (_AUTOLINK_SCHEME.match(inner) or _AUTOLINK_EMAIL.match(inner)):
                    i = gt + 1
                    continue
            i += 1
            continue

        # Image / link openers pushed onto stack in O(1).
        if ch == '!' and i + 1 < n and masked[i + 1] == '[':
            bracket_stack.append([i, True, True])
            i += 2
            continue
        if ch == '[':
            bracket_stack.append([i, False, True])
            i += 1
            continue

        if ch == ']':
            if not bracket_stack:
                i += 1
                continue
            open_pos, is_image, is_active = bracket_stack.pop()
            if not is_active:
                i += 1
                continue

            nxt = i + 1
            matched = None  # (dstart, dend, dest_str, is_ref, resume_pos)

            if nxt < n and masked[nxt] == '(':
                tail = _parse_inline_tail(masked, nxt, n, unclosed_quotes)
                if tail is not None:
                    dstart, dend, close_paren = tail
                    matched = (dstart, dend, text[dstart:dend], False, close_paren + 1)
            elif nxt < n and masked[nxt] == '[' and ref_defs:
                # Full or collapsed reference: [label] (max 999 chars, no unescaped '[').
                j = nxt + 1
                limit = min(n, nxt + 1001)
                close_ref = -1
                while j < limit:
                    if masked[j] == '\\' and j + 1 < limit and masked[j + 1] in _ASCII_PUNCT:
                        j += 2
                        continue
                    if masked[j] == '[':
                        break
                    if masked[j] == ']':
                        close_ref = j
                        break
                    j += 1
                if close_ref != -1:
                    raw_label = masked[nxt + 1:close_ref]
                    if not raw_label:
                        raw_label = masked[open_pos + (2 if is_image else 1):i]
                    ref = ref_defs.get(_normalize_ref_label(raw_label))
                    if ref is not None:
                        matched = (ref[0], ref[1], ref[2], True, close_ref + 1)

            if matched is None and ref_defs:
                alt_start = open_pos + (2 if is_image else 1)
                if i - alt_start <= 999:
                    ref = ref_defs.get(_normalize_ref_label(masked[alt_start:i]))
                    if ref is not None:
                        matched = (ref[0], ref[1], ref[2], True, i + 1)

            if matched is not None:
                dstart, dend, dest_str, is_ref, resume_pos = matched
                if is_image:
                    # Drop any inner image tokens inside this image's alt text (renderInlineAsText).
                    while records and records[-1][0] >= open_pos:
                        records.pop()
                    records.append((open_pos, dstart, dend, dest_str, is_ref))
                else:
                    # CommonMark: links cannot contain links, so deactivate outer non-image '['.
                    for opener in bracket_stack:
                        if not opener[1]:
                            opener[2] = False
                i = resume_pos
                continue

            i += 1
            continue

        i += 1

    return [(dstart, dend, dest_str, is_ref) for _, dstart, dend, dest_str, is_ref in records]


def inspect_markdown_images(content):
    """Single-pass inspection returning (active_image_ids, upload_image_spans)."""
    active_ids = set()
    upload_spans = []
    seen_spans = set()
    for start, end, dest, _ in _scan_markdown_images(content):
        decoded = _unescape_destination(dest)
        match = EXACT_IMAGE_PATH.fullmatch(decoded)
        if match:
            active_ids.add(match.group(1))
        elif decoded.startswith('upload://') and (start, end) not in seen_spans:
            seen_spans.add((start, end))
            upload_spans.append((start, end, decoded[len('upload://'):]))
    return active_ids, upload_spans


def active_image_refs(content):
    """Return 32-hex IDs referenced as active site-local Markdown images in content."""
    return inspect_markdown_images(content)[0]


def upload_image_spans(content):
    """Return active Markdown image destination spans using upload:// placeholders."""
    return inspect_markdown_images(content)[1]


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
    spans = upload_image_spans(new_text)
    refs = set()
    for _, _, ref in spans:
        if not UPLOAD_IMAGE_KEY.fullmatch(ref) or ref == 'payload':
            raise BadRequest('图片占位符格式无效，仅允许字母、数字、点、下划线和连字符')
        refs.add(ref)
    seen = set()
    ordered = []
    for key, file in files:
        if not UPLOAD_IMAGE_KEY.fullmatch(key) or key == 'payload' or key in seen or key not in refs:
            raise BadRequest('上传的图片字段名无效、重复或未在正文中以 Markdown 插图语法引用')
        seen.add(key)
        ordered.append((key, file))
    if seen != refs:
        raise BadRequest('正文中的 upload:// 图片引用缺少对应的上传文件')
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
    for start, end, ref in sorted(spans, key=lambda item: item[0]):
        pieces.append(new_text[cursor:start])
        pieces.append('/api/family-note/images/' + mapping[ref])
        cursor = end
    pieces.append(new_text[cursor:])
    rewritten = ''.join(pieces)
    validate(rewritten)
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


def validate_images(conn, name, content, allowed_ids=()):
    for key in set(IMAGE_REF.findall(content)):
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
