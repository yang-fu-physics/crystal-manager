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
_FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(?:>[ ]?)*([ ]{0,3})(`{3,}|~{3,})(.*)$")
_MD_UPLOAD_DEST_RE = re.compile(r"^\(\s*<?upload://([^>\s)]*)>?(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)")
_MD_UPLOAD_REFDEF_RE = re.compile(r"^[ ]{0,3}\[([^\[\]\n]{1,999})\]:[ \t]*<?upload://([^>\s]*)>?(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?[ \t]*$")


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


def _strip_markdown_code(text):
    out = []
    fence_char = None
    fence_len = 0
    prev_blank = True
    in_indented = False
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if fence_char is not None:
            stripped = re.sub(r"^[ ]{0,3}(?:>[ ]?)*", "", body)
            if re.match(r"^[ ]{0,3}" + re.escape(fence_char) + r"{" + str(fence_len) + r",}[ \t]*$", stripped):
                fence_char = None
                prev_blank = True
            continue
        if not body.strip():
            prev_blank = True
            in_indented = False
            out.append(line)
            continue
        if (body.startswith("    ") or body.startswith("\t")) and (in_indented or prev_blank):
            in_indented = True
            prev_blank = False
            continue
        in_indented = False
        fm = _FENCE_OPEN_RE.match(body)
        if fm and not (fm.group(2)[0] == "`" and "`" in fm.group(3)):
            fence_char = fm.group(2)[0]
            fence_len = len(fm.group(2))
            prev_blank = False
            continue
        prev_blank = False
        out.append(line)
    # Strip inline code spans of matching backtick runs.
    joined = "".join(out)
    res = []
    i = 0
    n = len(joined)
    while i < n:
        if joined[i] == "`":
            ticks = 0
            while i + ticks < n and joined[i + ticks] == "`":
                ticks += 1
            j = i + ticks
            found = -1
            while j < n:
                if joined[j] == "`":
                    run = 0
                    while j + run < n and joined[j + run] == "`":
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
            res.append(joined[i : i + ticks])
            i += ticks
            continue
        res.append(joined[i])
        i += 1
    return "".join(res)


def _find_balanced_bracket(text, open_pos):
    depth = 1
    i = open_pos + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def extract_upload_image_refs(text):
    cleaned = _strip_markdown_code(text)
    ref_defs = {}
    can_start_def = True
    for line in cleaned.splitlines():
        if not line.strip():
            can_start_def = True
            continue
        if can_start_def:
            m = _MD_UPLOAD_REFDEF_RE.match(line)
            if m:
                label = " ".join(m.group(1).strip().split()).casefold()
                if label and label not in ref_defs:
                    ref_defs[label] = m.group(2)
                continue
        can_start_def = False

    refs = []
    i = 0
    n = len(cleaned)
    while i < n:
        if cleaned[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if cleaned[i] == "!" and i + 1 < n and cleaned[i + 1] == "[":
            close_alt = _find_balanced_bracket(cleaned, i + 1)
            if close_alt < 0:
                i += 2
                continue
            nxt = close_alt + 1
            if nxt < n and cleaned[nxt] == "(":
                dm = _MD_UPLOAD_DEST_RE.match(cleaned[nxt:])
                if dm:
                    refs.append(dm.group(1))
                    i = nxt + dm.end()
                    continue
            elif nxt < n and cleaned[nxt] == "[":
                close_ref = _find_balanced_bracket(cleaned, nxt)
                if close_ref >= 0:
                    raw_label = cleaned[nxt + 1 : close_ref] or cleaned[i + 2 : close_alt]
                    label = " ".join(raw_label.strip().split()).casefold()
                    if label in ref_defs:
                        refs.append(ref_defs[label])
                        i = close_ref + 1
                        continue
            label = " ".join(cleaned[i + 2 : close_alt].strip().split()).casefold()
            if label in ref_defs:
                refs.append(ref_defs[label])
                i = close_alt + 1
                continue
            i += 2
            continue
        i += 1
    return refs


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
