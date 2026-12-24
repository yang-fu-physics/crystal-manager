#!/usr/bin/env python3
"""Zero-dependency CLI helper for the Crystal Manager external Bearer API.

Environment variables:
  CRYSTAL_MANAGER_URL       HTTPS base URL of the server, e.g. https://your-domain.example
  CRYSTAL_READ_TOKEN        Read-only API token (or use CRYSTAL_READ_TOKEN_FILE)
  CRYSTAL_READ_TOKEN_FILE   Path to a UTF-8 file containing the read-only token
  CRYSTAL_WRITE_TOKEN       Read-write API token (or use CRYSTAL_WRITE_TOKEN_FILE)
  CRYSTAL_WRITE_TOKEN_FILE  Path to a UTF-8 file containing the read-write token
"""

import argparse
import html
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid


COLLECTIONS = ("photos", "edx_images", "xrd_images", "data_files", "other_files")
JOURNAL_IMAGE_ID_RE = re.compile(r"^[0-9a-f]{32}$")
UPLOAD_IMAGE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_JOURNAL_IMAGE_BYTES = 12 * 1024 * 1024
_ASCII_PUNCT = frozenset(r'!"#$%&' "'" r'()*+,-./:;<=>?@[\]^_`{|}~')
_FENCE_OPEN_RE = re.compile(r"^([ ]{0,3})(`{3,}|~{3,})(.*)$")
_LIST_MARKER_RE = re.compile(r"^([ ]{0,3})([-+*]|\d{1,9}[.)])([ \t]+|$)")
_REF_DEF_LABEL_RE = re.compile(r"^[ ]{0,3}\[([^\[\]\n]{1,999})\]:[ \t]*")
_AUTOLINK_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\x00-\x20<>]*$")
_AUTOLINK_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
_UNESCAPE_PUNCT_RE = re.compile(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])')


def _unescape_md_dest(raw):
    return html.unescape(_UNESCAPE_PUNCT_RE.sub(r"\1", raw))


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Never follow HTTP redirects so Authorization headers cannot leak cross-origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(NoRedirectHandler())


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except OSError:
                pass


def clean_secret(text):
    value = text.strip().lstrip("\ufeff")
    if not value or any(ch in value for ch in ("\r", "\n", "\x00")):
        return None
    return value


TOKEN_ERROR_MESSAGES = {
    "env_invalid": "source: env; empty or contains line breaks/NUL",
    "file_missing": "source: file; file not found",
    "file_invalid_utf8": "source: file; not valid UTF-8",
    "file_unreadable": "source: file; unreadable",
    "file_invalid_format": "source: file; empty or contains line breaks/NUL",
}


def read_token_file(path_str):
    try:
        path = Path(path_str).expanduser()
        if not path.is_file():
            return None, "missing"
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return None, "invalid_utf8"
    except (OSError, ValueError, RuntimeError):
        return None, "unreadable"
    tok = clean_secret(content)
    if not tok:
        return None, "invalid_format"
    return tok, "file"


def resolve_token_kind(kind):
    if kind == "read":
        env_var, file_var = "CRYSTAL_READ_TOKEN", "CRYSTAL_READ_TOKEN_FILE"
    else:
        env_var, file_var = "CRYSTAL_WRITE_TOKEN", "CRYSTAL_WRITE_TOKEN_FILE"

    raw = os.environ.get(env_var)
    if raw:
        tok = clean_secret(raw)
        if tok:
            return tok, "env"
        env_status = "env_invalid"
    else:
        env_status = None

    file_path = os.environ.get(file_var)
    if file_path:
        tok, status = read_token_file(file_path)
        if tok:
            return tok, "file"
        return None, f"file_{status}"

    return None, env_status


def format_token_status(tok, src):
    if tok:
        return f"OK (source: {src})"
    if src in TOKEN_ERROR_MESSAGES:
        return f"INVALID ({TOKEN_ERROR_MESSAGES[src]})"
    return "NOT FOUND"


def validate_base_url(cli_base, allow_http=False):
    raw = (cli_base or os.environ.get("CRYSTAL_MANAGER_URL", "")).strip()
    if not raw:
        return None, "NOT SET (set CRYSTAL_MANAGER_URL or pass --base-url)"
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return None, "INVALID (URL must not contain whitespace or control characters)"
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return None, "INVALID (malformed URL)"
    allowed_schemes = ("https", "http") if allow_http else ("https",)
    if parsed.scheme not in allowed_schemes:
        if parsed.scheme == "http":
            return None, "INVALID (HTTPS is required by default; pass --allow-http only for trusted local testing)"
        return None, "INVALID (must start with https://)"
    if (
        not parsed.netloc
        or "@" in parsed.netloc
        or "\\" in parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        return None, "INVALID (must be a clean origin/base URL without credentials, query, or fragment)"
    try:
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None, "INVALID (invalid hostname or port)"
    if not hostname:
        return None, "INVALID (missing hostname)"
    host_part = parsed.netloc
    if host_part.startswith("["):
        closing = host_part.find("]")
        if closing == -1:
            return None, "INVALID (malformed IPv6 host)"
        port_part = host_part[closing + 1 :]
    else:
        _, sep, rest = host_part.partition(":")
        port_part = f":{rest}" if sep else ""
    if port_part:
        if not port_part.startswith(":") or not port_part[1:].isascii() or not port_part[1:].isdigit():
            return None, "INVALID (invalid port)"
        port_num = int(port_part[1:])
        if not (1 <= port_num <= 65535):
            return None, "INVALID (port must be between 1 and 65535)"
    if port is not None and not (1 <= port <= 65535):
        return None, "INVALID (port must be between 1 and 65535)"
    return raw.rstrip("/"), parsed.scheme


def require_base_url(cli_base, allow_http=False):
    base, info = validate_base_url(cli_base, allow_http=allow_http)
    if not base:
        raise SystemExit(f"Invalid CRYSTAL_MANAGER_URL: {info}")
    return base


def require_token(required_kind):
    if required_kind == "write":
        tok, src = resolve_token_kind("write")
        if not tok:
            if src in TOKEN_ERROR_MESSAGES:
                raise SystemExit(
                    f"Read-write token invalid ({TOKEN_ERROR_MESSAGES[src]}). "
                    "Check CRYSTAL_WRITE_TOKEN or CRYSTAL_WRITE_TOKEN_FILE."
                )
            raise SystemExit("Read-write token not found. Set CRYSTAL_WRITE_TOKEN or CRYSTAL_WRITE_TOKEN_FILE.")
        return tok, src
    r_tok, r_src = resolve_token_kind("read")
    if r_tok:
        return r_tok, r_src
    # Read-write token also grants all read-only endpoints.
    w_tok, w_src = resolve_token_kind("write")
    if w_tok:
        return w_tok, w_src
    err_src = r_src or w_src
    if err_src in TOKEN_ERROR_MESSAGES:
        raise SystemExit(
            f"API token invalid ({TOKEN_ERROR_MESSAGES[err_src]}). "
            "Check CRYSTAL_READ_TOKEN(_FILE) or CRYSTAL_WRITE_TOKEN(_FILE)."
        )
    raise SystemExit("API token not found. Set CRYSTAL_READ_TOKEN(_FILE) or CRYSTAL_WRITE_TOKEN(_FILE).")


def read_utf8_stdin():
    buf = getattr(sys.stdin, "buffer", None)
    if buf is not None:
        try:
            return buf.read().decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise SystemExit(f"Invalid UTF-8 input on stdin: {exc}") from exc
    return sys.stdin.read().lstrip("\ufeff")


def encode_path_segments(text):
    return "/".join(urllib.parse.quote(seg, safe="") for seg in text.strip().split("/"))


def resolve_same_origin(base, target):
    if target.startswith("//"):
        raise SystemExit("Refusing protocol-relative URL.")
    try:
        parsed = urllib.parse.urlsplit(target)
    except ValueError as exc:
        raise SystemExit("Invalid download URL.") from exc
    if parsed.scheme:
        base_parsed = urllib.parse.urlsplit(base)
        if parsed.scheme != base_parsed.scheme or parsed.netloc != base_parsed.netloc:
            raise SystemExit("Refusing to send Bearer token to a different origin.")
        return target
    rel = target if target.startswith("/") else "/" + target
    return base + rel


def _normalize_ref_label(label):
    return " ".join(label.strip().split()).casefold()


def _advance_cols(text, pos, target_cols, start_col=0):
    col = start_col
    n = len(text)
    while pos < n and col - start_col < target_cols:
        ch = text[pos]
        if ch == " ":
            col += 1
            pos += 1
        elif ch == "\t":
            step = 4 - (col % 4)
            if col - start_col + step > target_cols:
                break
            col += step
            pos += 1
        else:
            break
    return pos, col - start_col


def _lead_cols(text, pos, start_col=0):
    col = start_col
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch == " ":
            col += 1
            pos += 1
        elif ch == "\t":
            col += 4 - (col % 4)
            pos += 1
        else:
            break
    return pos, col - start_col


def _parse_md_dest(text, pos, end):
    if pos >= end:
        return None
    if text[pos] == "<":
        start = i = pos + 1
        while i < end:
            ch = text[i]
            if ch == "\\" and i + 1 < end and text[i + 1] in _ASCII_PUNCT:
                i += 2
                continue
            if ch in ("\n", "\r", "<"):
                return None
            if ch == ">":
                return start, i, i + 1
            i += 1
        return None
    start = i = pos
    depth = 0
    while i < end:
        ch = text[i]
        if ch == "\\" and i + 1 < end and text[i + 1] in _ASCII_PUNCT:
            i += 2
            continue
        if ord(ch) <= 0x20 or ord(ch) == 0x7F:
            break
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        i += 1
    if i == start or depth != 0:
        return None
    return start, i, i


def _skip_md_title(text, pos, end, unclosed_until=None):
    i = pos
    while i < end and text[i] in " \t":
        i += 1
    had_ws = i > pos
    if i < end and text[i] in "\r\n":
        i += 2 if text[i : i + 2] == "\r\n" else 1
        while i < end and text[i] in " \t":
            i += 1
        had_ws = True
    if not had_ws or i >= end or text[i] not in ('"', "'", "("):
        return i
    quote = text[i]
    if unclosed_until is not None and i < unclosed_until.get(quote, -1):
        return None
    close = ")" if quote == "(" else quote
    j = i + 1
    while j < end:
        ch = text[j]
        if ch == "\\" and j + 1 < end and text[j + 1] in _ASCII_PUNCT:
            j += 2
            continue
        if ch == close:
            k = j + 1
            while k < end and text[k] in " \t":
                k += 1
            if k < end and text[k] in "\r\n":
                k += 2 if text[k : k + 2] == "\r\n" else 1
                while k < end and text[k] in " \t":
                    k += 1
            return k
        if ch == "(" and quote == "(":
            return None
        if ch == "\n" and j + 1 < end:
            nxt = j + 1
            while nxt < end and text[nxt] in " \t":
                nxt += 1
            if nxt < end and text[nxt] in "\r\n":
                if unclosed_until is not None:
                    unclosed_until[quote] = j
                return None
        j += 1
    if unclosed_until is not None:
        unclosed_until[quote] = end
    return None


def _is_md_title_line(rest):
    s = rest.strip(" \t")
    if not s or s[0] not in ('"', "'", "("):
        return False
    return _skip_md_title(" " + s, 0, len(s) + 1) == len(s) + 1


def _strip_containers(body, containers):
    pos = col = 0
    n = len(body)
    for kind, req in containers:
        if kind == "bq":
            ws_pos, ws_cols = _lead_cols(body, pos, col)
            if ws_cols <= 3 and ws_pos < n and body[ws_pos] == ">":
                pos = ws_pos + 1
                col += ws_cols + 1
                if pos < n and body[pos] == " ":
                    pos += 1
                    col += 1
                elif pos < n and body[pos] == "\t" and (4 - (col % 4)) == 1:
                    pos += 1
                    col += 1
            else:
                return None
        else:
            if body[pos:].strip(" \t") == "":
                return ""
            pos2, consumed = _advance_cols(body, pos, req, col)
            if consumed < req:
                return None
            pos = pos2
            col += consumed
    return body[pos:]


def _preprocess_md_blocks(text):
    raw_lines = text.splitlines(keepends=True)
    lines = []
    for line in raw_lines:
        nl_len = 2 if line.endswith("\r\n") else (1 if line.endswith(("\n", "\r")) else 0)
        body = line[:-nl_len] if nl_len else line
        lines.append((body, line[len(body) :]))

    n_lines = len(lines)
    masked = [None] * n_lines
    ref_defs = {}
    fence_char = None
    fence_len = 0
    fence_containers = ()
    active_containers = []
    prev_blank = can_start_def = True
    in_indented = False
    math_fail = set()

    idx = 0
    while idx < n_lines:
        body, nl = lines[idx]
        if masked[idx] is not None:
            idx += 1
            continue
        if fence_char is not None:
            rem = _strip_containers(body, fence_containers)
            if rem is None:
                fence_char = None
            else:
                masked[idx] = " " * len(body) + nl
                if rem and re.match(r"^[ ]{0,3}" + re.escape(fence_char) + r"{" + str(fence_len) + r",}[ \t]*$", rem):
                    fence_char = None
                    prev_blank = can_start_def = True
                    in_indented = False
                idx += 1
                continue

        pos = col = 0
        n_body = len(body)
        matched_c = []
        blank_mid = False
        for kind, req in active_containers:
            if kind == "bq":
                ws_pos, ws_cols = _lead_cols(body, pos, col)
                if ws_cols <= 3 and ws_pos < n_body and body[ws_pos] == ">":
                    pos = ws_pos + 1
                    col += ws_cols + 1
                    if pos < n_body and body[pos] == " ":
                        pos += 1
                        col += 1
                    elif pos < n_body and body[pos] == "\t" and (4 - (col % 4)) == 1:
                        pos += 1
                        col += 1
                    matched_c.append(("bq", 0))
                else:
                    break
            else:
                if body[pos:].strip(" \t") == "":
                    blank_mid = True
                    matched_c.append(("list", req))
                    break
                pos2, consumed = _advance_cols(body, pos, req, col)
                if consumed < req:
                    break
                pos = pos2
                col += consumed
                matched_c.append(("list", req))

        if blank_mid or body[pos:].strip(" \t") == "":
            active_containers = matched_c
            masked[idx] = " " * n_body + nl
            prev_blank = can_start_def = True
            idx += 1
            continue

        opened_c = False
        while pos < n_body:
            ws_pos, ws_cols = _lead_cols(body, pos, col)
            if ws_cols <= 3 and ws_pos < n_body and body[ws_pos] == ">":
                pos = ws_pos + 1
                col += ws_cols + 1
                if pos < n_body and body[pos] == " ":
                    pos += 1
                    col += 1
                elif pos < n_body and body[pos] == "\t" and (4 - (col % 4)) == 1:
                    pos += 1
                    col += 1
                matched_c.append(("bq", 0))
                opened_c = prev_blank = can_start_def = True
                in_indented = False
                continue
            rem = body[pos:]
            lm = _LIST_MARKER_RE.match(rem)
            if lm:
                m_end = lm.end()
                if m_end == len(rem):
                    w = len(lm.group(1)) + len(lm.group(2)) + 1
                else:
                    w = _lead_cols(rem, len(lm.group(1)) + len(lm.group(2)), col)[1] + len(lm.group(1)) + len(lm.group(2))
                pos += m_end
                col += w
                matched_c.append(("list", w))
                opened_c = prev_blank = can_start_def = True
                in_indented = False
                continue
            break

        active_containers = matched_c
        c_tuple = tuple(active_containers)
        rest = body[pos:]
        if rest.strip(" \t") == "":
            masked[idx] = " " * n_body + nl
            prev_blank = can_start_def = True
            idx += 1
            continue
        _, extra = _lead_cols(body, pos, col)
        if extra >= 4 and (in_indented or prev_blank):
            masked[idx] = " " * n_body + nl
            in_indented = True
            prev_blank = can_start_def = False
            idx += 1
            continue
        in_indented = False
        fm = _FENCE_OPEN_RE.match(rest)
        if fm and not (fm.group(2)[0] == "`" and "`" in fm.group(3)):
            fence_char, fence_len, fence_containers = fm.group(2)[0], len(fm.group(2)), c_tuple
            masked[idx] = " " * n_body + nl
            prev_blank = can_start_def = False
            idx += 1
            continue
        if re.match(r"^[ ]{0,3}\$\$", rest):
            sr = rest.lstrip(" ")
            if len(sr) > 4 and sr.rstrip(" \t").endswith("$$"):
                masked[idx] = " " * n_body + nl
                prev_blank = can_start_def = True
                idx += 1
                continue
            if sr.strip(" \t") == "$$":
                if c_tuple not in math_fail:
                    close_i = None
                    for j in range(idx + 1, n_lines):
                        jr = _strip_containers(lines[j][0], c_tuple)
                        if jr is None:
                            break
                        if jr.rstrip(" \t").endswith("$$") and jr.strip(" \t"):
                            close_i = j
                            break
                    if close_i is not None:
                        for j in range(idx, close_i + 1):
                            masked[j] = " " * len(lines[j][0]) + lines[j][1]
                        prev_blank = can_start_def = True
                        idx = close_i + 1
                        continue
                    math_fail.add(c_tuple)
        if can_start_def:
            rm = _REF_DEF_LABEL_RE.match(rest)
            if rm:
                label = _normalize_ref_label(rm.group(1))
                ac = rm.end()
                if label and ac < len(rest):
                    parsed = _parse_md_dest(rest, ac, len(rest))
                    if parsed is not None:
                        ds, de, ad = parsed
                        at = _skip_md_title(rest, ad, len(rest))
                        if at is not None and rest[at:].strip(" \t") == "":
                            had_t = rest[ad:].strip(" \t") != ""
                            if label not in ref_defs:
                                ref_defs[label] = rest[ds:de]
                            masked[idx] = " " * n_body + nl
                            if not had_t and idx + 1 < n_lines:
                                nr = _strip_containers(lines[idx + 1][0], c_tuple)
                                if nr and _is_md_title_line(nr):
                                    masked[idx + 1] = " " * len(lines[idx + 1][0]) + lines[idx + 1][1]
                                    idx += 1
                            prev_blank = False
                            can_start_def = True
                            idx += 1
                            continue
                elif label and ac == len(rest) and idx + 1 < n_lines:
                    nb, nnl = lines[idx + 1]
                    nr = _strip_containers(nb, c_tuple)
                    if nr and nr.strip(" \t"):
                        dp = len(nr) - len(nr.lstrip(" \t"))
                        parsed = _parse_md_dest(nr, dp, len(nr))
                        if parsed is not None:
                            ds, de, ad = parsed
                            at = _skip_md_title(nr, ad, len(nr))
                            if at is not None and nr[at:].strip(" \t") == "":
                                had_t = nr[ad:].strip(" \t") != ""
                                if label not in ref_defs:
                                    ref_defs[label] = nr[ds:de]
                                masked[idx] = " " * n_body + nl
                                masked[idx + 1] = " " * len(nb) + nnl
                                idx += 1
                                if not had_t and idx + 1 < n_lines:
                                    tr = _strip_containers(lines[idx + 1][0], c_tuple)
                                    if tr and _is_md_title_line(tr):
                                        masked[idx + 1] = " " * len(lines[idx + 1][0]) + lines[idx + 1][1]
                                        idx += 1
                                prev_blank = False
                                can_start_def = True
                                idx += 1
                                continue
        masked[idx] = (" " * pos) + rest + nl
        prev_blank = can_start_def = False
        idx += 1
    return "".join(masked), ref_defs


def _find_para_end(text, pos, end):
    i = pos
    while i < end:
        nl = text.find("\n", i, end)
        if nl < 0:
            return end
        j = nl + 1
        while j < end and text[j] in " \t\r":
            j += 1
        if j < end and text[j] == "\n":
            return nl
        i = nl + 1
    return end


def extract_upload_image_refs(text):
    if not text:
        return []
    masked, ref_defs = _preprocess_md_blocks(text)
    n = len(masked)
    stack = []
    records = []
    failed_bt = set()
    dd_fail = sd_fail = -1
    unclosed_q = {}

    i = 0
    while i < n:
        ch = masked[i]
        if ch == "\\" and i + 1 < n and masked[i + 1] in _ASCII_PUNCT:
            i += 2
            continue
        if ch == "`":
            ticks = 0
            while i + ticks < n and masked[i + ticks] == "`":
                ticks += 1
            if ticks not in failed_bt:
                j = i + ticks
                found = -1
                while j < n:
                    if masked[j] == "`":
                        run = 0
                        while j + run < n and masked[j + run] == "`":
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
                failed_bt.add(ticks)
            i += ticks
            continue
        if ch == "$":
            if i + 1 < n and masked[i + 1] == "$":
                if i >= dd_fail:
                    pe = _find_para_end(masked, i + 2, n)
                    j = i + 2
                    found = -1
                    while j + 1 < pe:
                        if masked[j] == "\\" and masked[j + 1] in _ASCII_PUNCT:
                            j += 2
                            continue
                        if masked[j] == "$" and masked[j + 1] == "$":
                            found = j + 2
                            break
                        j += 1
                    if found != -1:
                        i = found
                        continue
                    dd_fail = pe
                i += 2
                continue
            if i >= sd_fail and i + 1 < n and masked[i + 1] not in " \t\r\n":
                pe = _find_para_end(masked, i + 1, n)
                j = i + 1
                found = -1
                while j < pe:
                    if masked[j] == "\\" and j + 1 < pe and masked[j + 1] in _ASCII_PUNCT:
                        j += 2
                        continue
                    if masked[j] == "$" and masked[j - 1] not in " \t\r\n" and not (
                        j + 1 < n and masked[j + 1].isascii() and masked[j + 1].isdigit()
                    ):
                        found = j + 1
                        break
                    j += 1
                if found != -1:
                    i = found
                    continue
                sd_fail = pe
            i += 1
            continue
        if ch == "<":
            gt = masked.find(">", i + 1, min(n, i + 2048))
            if gt != -1:
                inner = masked[i + 1 : gt]
                if "\n" not in inner and "\r" not in inner and (
                    _AUTOLINK_SCHEME_RE.match(inner) or _AUTOLINK_EMAIL_RE.match(inner)
                ):
                    i = gt + 1
                    continue
            i += 1
            continue
        if ch == "!" and i + 1 < n and masked[i + 1] == "[":
            stack.append([i, True, True])
            i += 2
            continue
        if ch == "[":
            stack.append([i, False, True])
            i += 1
            continue
        if ch == "]":
            if not stack:
                i += 1
                continue
            open_pos, is_image, active = stack.pop()
            if not active:
                i += 1
                continue
            nxt = i + 1
            matched = None
            if nxt < n and masked[nxt] == "(":
                pos = nxt + 1
                while pos < n and masked[pos] in " \t":
                    pos += 1
                if pos < n and masked[pos] in "\r\n":
                    pos += 2 if masked[pos : pos + 2] == "\r\n" else 1
                    while pos < n and masked[pos] in " \t":
                        pos += 1
                parsed = _parse_md_dest(masked, pos, n)
                if parsed is not None:
                    ds, de, ad = parsed
                    at = _skip_md_title(masked, ad, n, unclosed_q)
                    if at is not None and at < n and masked[at] == ")":
                        matched = (masked[ds:de], at + 1)
            elif nxt < n and masked[nxt] == "[" and ref_defs:
                j = nxt + 1
                limit = min(n, nxt + 1001)
                cr = -1
                while j < limit:
                    if masked[j] == "\\" and j + 1 < limit and masked[j + 1] in _ASCII_PUNCT:
                        j += 2
                        continue
                    if masked[j] == "[":
                        break
                    if masked[j] == "]":
                        cr = j
                        break
                    j += 1
                if cr != -1:
                    rl = masked[nxt + 1 : cr] or masked[open_pos + (2 if is_image else 1) : i]
                    dest = ref_defs.get(_normalize_ref_label(rl))
                    if dest is not None:
                        matched = (dest, cr + 1)
            if matched is None and ref_defs:
                alt_s = open_pos + (2 if is_image else 1)
                if i - alt_s <= 999:
                    dest = ref_defs.get(_normalize_ref_label(masked[alt_s:i]))
                    if dest is not None:
                        matched = (dest, i + 1)
            if matched is not None:
                dest, resume = matched
                if is_image:
                    while records and records[-1][0] >= open_pos:
                        records.pop()
                    records.append((open_pos, dest))
                else:
                    for op in stack:
                        if not op[1]:
                            op[2] = False
                i = resume
                continue
            i += 1
            continue
        i += 1
    decoded = [_unescape_md_dest(dest) for _, dest in records]
    return [dest[len("upload://") :] for dest in decoded if dest.startswith("upload://")]


def encode_multipart_proposal(raw_json, image_specs):
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON proposal: {exc}") from exc
    if not isinstance(parsed, dict) or set(parsed) != {"family_note"} or not isinstance(parsed["family_note"], dict):
        raise SystemExit("--image can only be used with a family_note proposal.")
    if not 1 <= len(image_specs) <= 8:
        raise SystemExit("Attach between 1 and 8 images per proposal.")
    new_text = parsed["family_note"].get("new_text")
    if not isinstance(new_text, str):
        raise SystemExit("family_note.new_text must be a string when attaching images.")

    refs = set()
    for ref in extract_upload_image_refs(new_text):
        if not UPLOAD_IMAGE_KEY_RE.fullmatch(ref) or ref == "payload":
            raise SystemExit(f"Invalid upload:// image placeholder key: {ref!r}")
        refs.add(ref)

    files = []
    seen = set()
    for spec in image_specs:
        if "=" not in spec:
            raise SystemExit("Each --image argument must use KEY=PATH format.")
        key, path_str = spec.split("=", 1)
        key = key.strip()
        if not UPLOAD_IMAGE_KEY_RE.fullmatch(key) or key == "payload":
            raise SystemExit(f"Invalid image key {key!r} (use 1-64 ASCII letters, digits, '.', '_', or '-').")
        if key in seen:
            raise SystemExit(f"Duplicate --image key: {key!r}")
        if key not in refs:
            raise SystemExit(f"Image key {key!r} is not referenced via upload://{key} in family_note.new_text.")
        seen.add(key)

        path = Path(path_str).expanduser()
        try:
            if not path.is_file():
                raise SystemExit(f"Image file not found for key {key!r}.")
            size = path.stat().st_size
            if size > MAX_JOURNAL_IMAGE_BYTES:
                raise SystemExit(f"Image for key {key!r} exceeds the 12 MB per-image limit.")
            data = path.read_bytes()
        except OSError as exc:
            raise SystemExit(f"Cannot read image for key {key!r} ({type(exc).__name__}).") from None
        if len(data) > MAX_JOURNAL_IMAGE_BYTES:
            raise SystemExit(f"Image for key {key!r} exceeds the 12 MB per-image limit.")
        clean_name = re.sub(r'[\x00-\x1f\x7f"\\]', "", path.name).strip() or f"{key}.bin"
        mime = mimetypes.guess_type(clean_name)[0] or "application/octet-stream"
        files.append((key, clean_name, mime, data))

    missing = sorted(refs - seen)
    if missing:
        raise SystemExit(f"Missing --image file(s) for upload:// reference(s): {', '.join(missing)}")

    boundary = "crystal-" + uuid.uuid4().hex
    boundary_bytes = boundary.encode("ascii")
    parts = [
        b"--" + boundary_bytes + b"\r\n"
        b'Content-Disposition: form-data; name="payload"\r\n'
        b"Content-Type: application/json; charset=utf-8\r\n\r\n"
        + raw_json.encode("utf-8") + b"\r\n"
    ]
    for key, filename, mime, data in files:
        ascii_name = filename.encode("ascii", "ignore").decode("ascii").strip() or f"{key}.bin"
        if ascii_name == filename:
            disp = f'form-data; name="{key}"; filename="{ascii_name}"'
        else:
            encoded = urllib.parse.quote(filename, safe="")
            disp = f"form-data; name=\"{key}\"; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"
        parts.append(
            b"--" + boundary_bytes + b"\r\n"
            + f"Content-Disposition: {disp}\r\n".encode("ascii")
            + f"Content-Type: {mime}\r\n\r\n".encode("ascii")
            + data + b"\r\n"
        )
    parts.append(b"--" + boundary_bytes + b"--\r\n")
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def http_call(url, token, method="GET", body=None, content_type=None, timeout=30, out_file=None, force=False):
    headers = {}
    if body is not None:
        headers["Content-Type"] = content_type or "application/json; charset=utf-8"
        headers["Accept"] = "application/json"
    elif out_file is None:
        headers["Accept"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    req.add_unredirected_header("Authorization", f"Bearer {token}")

    if out_file is not None:
        dest = Path(out_file)
        overwrite_error = "Refusing to overwrite existing file (pass --force to overwrite)"
        try:
            if not force and dest.exists():
                raise SystemExit(overwrite_error)
        except OSError as exc:
            raise SystemExit(f"Cannot check download destination ({type(exc).__name__}).") from None

    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            if out_file is not None:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    raise SystemExit(f"Cannot create download directory ({type(exc).__name__}).") from None
                data = resp.read()
                mode = "wb" if force else "xb"
                try:
                    with open(dest, mode) as fp:
                        fp.write(data)
                except FileExistsError:
                    raise SystemExit(overwrite_error) from None
                except OSError as exc:
                    raise SystemExit(f"Cannot save download ({type(exc).__name__}).") from None
                print(f"Downloaded {len(data)} bytes.")
                return
            payload = json.loads(resp.read().decode("utf-8"))
            print(json.dumps(payload, ensure_ascii=False, indent=2))
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            print(
                f"HTTP {exc.code} {exc.reason} (Refused to follow HTTP redirect so Authorization header is never forwarded)",
                file=sys.stderr,
            )
            raise SystemExit(1) from exc
        err_text = exc.read().decode("utf-8", errors="replace").strip()
        try:
            err_text = json.dumps(json.loads(err_text), ensure_ascii=False)
        except json.JSONDecodeError:
            pass
        hints = {
            400: "Invalid parameters, schema violation, or limit exceeded",
            401: "Invalid, missing, expired, or disabled API token",
            403: "Forbidden under current API token; check token scope or use web UI",
            404: "Sample, family, attachment, or journal image not found",
            409: "Conflict: duplicate ID or stale family journal version",
            413: "Request body exceeds server upload size limit (100 MB)",
        }
        hint = hints.get(exc.code, "")
        suffix = f" ({hint})" if hint else ""
        msg = f"HTTP {exc.code} {exc.reason}{suffix}"
        if err_text:
            msg += "\n" + (err_text[:800] + "..." if len(err_text) > 800 else err_text)
        print(msg, file=sys.stderr)
        raise SystemExit(1) from exc
    except urllib.error.URLError as exc:
        print(f"Request failed: {exc.reason}", file=sys.stderr)
        raise SystemExit(1) from exc


def build_parser():
    parser = argparse.ArgumentParser(description="Crystal Manager external Bearer API client.")
    parser.add_argument("--base-url", help="Override CRYSTAL_MANAGER_URL (must be HTTPS unless --allow-http)")
    parser.add_argument("--allow-http", action="store_true", help="Allow plain http:// (trusted local testing only)")
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout in seconds (default: 30)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check-token", help="Verify URL validity and token availability without printing URLs, paths, or secrets")

    p_samples = sub.add_parser("samples", help="List or filter samples")
    p_samples.add_argument("--query", "-q", default="")
    p_samples.add_argument("--family", default="")
    p_samples.add_argument("--parent-compound", default="")
    p_samples.add_argument("--dopant", default="")
    p_samples.add_argument("--tag", default="")
    p_samples.add_argument("--sort", choices=("date", "manual"), default="date")

    p_sample = sub.add_parser("sample", help="Read single sample detail by exact ID")
    p_sample.add_argument("sample_id")

    sub.add_parser("families", help="List all families, counts, and current journal versions")

    p_journal = sub.add_parser("journal", help="Read current Markdown research journal for a family")
    p_journal.add_argument("family")

    p_dl = sub.add_parser("download", help="Download a sample attachment or current family journal image")
    p_dl.add_argument("--url", help="Relative download_url or /api/family-note/images/<id> path")
    p_dl.add_argument("--journal-image", help="32-hex standalone journal image ID from current family journal")
    p_dl.add_argument("--sample", help="Sample ID (alternative to --url / --journal-image)")
    p_dl.add_argument("--collection", choices=COLLECTIONS, help="Attachment collection")
    p_dl.add_argument("--attachment", type=int, help="Attachment integer ID")
    p_dl.add_argument("--out", required=True, help="Output file path")
    p_dl.add_argument("--force", action="store_true", help="Overwrite output file if it already exists")

    p_prop = sub.add_parser("propose", help="Submit operator-confirmed write proposal (POST /api/proposals)")
    group = p_prop.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to UTF-8 JSON proposal file (BOM allowed)")
    group.add_argument("--stdin", action="store_true", help="Read UTF-8 JSON proposal from stdin (BOM allowed)")
    p_prop.add_argument(
        "--image",
        action="append",
        default=[],
        metavar="KEY=PATH",
        help="Attach a standalone journal image (1-8 static PNG/JPEG/WebP, <=12 MB each) matching upload://KEY in family_note.new_text",
    )

    return parser


def main():
    configure_stdio()
    args = build_parser().parse_args()

    if args.command == "check-token":
        base, url_info = validate_base_url(args.base_url, allow_http=args.allow_http)
        print(f"Base URL:    {'OK (' + url_info + ')' if base else url_info}")
        r_tok, r_src = resolve_token_kind("read")
        w_tok, w_src = resolve_token_kind("write")
        print(f"Read token:  {format_token_status(r_tok, r_src)}")
        print(f"Write token: {format_token_status(w_tok, w_src)}")
        if r_tok and w_tok and r_tok == w_tok:
            print("WARNING: Read and write tokens are identical; server enforces read-only permissions.")
        has_invalid_token = (r_tok is None and r_src is not None) or (w_tok is None and w_src is not None)
        if not base or (not r_tok and not w_tok) or has_invalid_token:
            raise SystemExit(1)
        return

    base = require_base_url(args.base_url, allow_http=args.allow_http)

    if args.command == "samples":
        token, _ = require_token("read")
        params = {}
        if args.query:
            params["q"] = args.query
        if args.family:
            params["family"] = args.family
        if args.parent_compound:
            params["parent_compound"] = args.parent_compound
        if args.dopant:
            params["dopant"] = args.dopant
        if args.tag:
            params["tag"] = args.tag
        if args.sort != "date":
            params["sort"] = args.sort
        qs = ("?" + urllib.parse.urlencode(params)) if params else ""
        http_call(f"{base}/api/samples{qs}", token, timeout=args.timeout)
        return

    if args.command == "sample":
        token, _ = require_token("read")
        sid = urllib.parse.quote(args.sample_id.strip(), safe="")
        http_call(f"{base}/api/samples/{sid}", token, timeout=args.timeout)
        return

    if args.command == "families":
        token, _ = require_token("read")
        http_call(f"{base}/api/families", token, timeout=args.timeout)
        return

    if args.command == "journal":
        token, _ = require_token("read")
        encoded = encode_path_segments(args.family)
        http_call(f"{base}/api/families/{encoded}", token, timeout=args.timeout)
        return

    if args.command == "download":
        token, _ = require_token("read")
        has_sample_ref = any((args.sample, args.collection, args.attachment is not None))
        modes = sum((bool(args.url), bool(args.journal_image), has_sample_ref))
        if modes != 1:
            raise SystemExit("Provide exactly one of --url, --journal-image, or --sample/--collection/--attachment.")
        if args.url:
            target_url = resolve_same_origin(base, args.url)
        elif args.journal_image:
            image_id = args.journal_image.strip()
            if not JOURNAL_IMAGE_ID_RE.fullmatch(image_id):
                raise SystemExit("Invalid --journal-image ID (expected 32 lowercase hex characters).")
            target_url = f"{base}/api/family-note/images/{image_id}"
        elif args.sample and args.collection and args.attachment:
            sid = urllib.parse.quote(args.sample.strip(), safe="")
            target_url = f"{base}/api/samples/{sid}/attachments/{args.collection}/{args.attachment}"
        else:
            raise SystemExit("When downloading a sample attachment, provide all of --sample, --collection, and --attachment.")
        http_call(target_url, token, timeout=args.timeout, out_file=args.out, force=args.force)
        return

    if args.command == "propose":
        token, _ = require_token("write")
        if args.stdin:
            raw = read_utf8_stdin()
        else:
            try:
                raw = Path(args.file).read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                raise SystemExit("Proposal file must be UTF-8 encoded.") from None
            except OSError as exc:
                raise SystemExit(f"Cannot read proposal file ({type(exc).__name__}).") from None
        if args.image:
            body, content_type = encode_multipart_proposal(raw, args.image)
            http_call(
                f"{base}/api/proposals",
                token,
                method="POST",
                body=body,
                content_type=content_type,
                timeout=args.timeout,
            )
            return
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON proposal: {exc}") from exc
        if (
            isinstance(parsed, dict)
            and isinstance(parsed.get("family_note"), dict)
            and isinstance(parsed["family_note"].get("new_text"), str)
            and extract_upload_image_refs(parsed["family_note"]["new_text"])
        ):
            raise SystemExit(
                "family_note.new_text contains upload:// image placeholder(s), but no --image flags were provided."
            )
        http_call(f"{base}/api/proposals", token, method="POST", body=raw.encode("utf-8"), timeout=args.timeout)


if __name__ == "__main__":
    main()
