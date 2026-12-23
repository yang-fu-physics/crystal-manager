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
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request


COLLECTIONS = ("photos", "edx_images", "xrd_images", "data_files", "other_files")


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


def http_call(url, token, method="GET", body=None, timeout=30, out_file=None, force=False):
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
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
            404: "Sample, family, or attachment not found",
            409: "Conflict: duplicate ID or stale family journal version",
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

    p_dl = sub.add_parser("download", help="Download an original sample attachment")
    p_dl.add_argument("--url", help="Relative download_url returned by GET /api/samples/<id>")
    p_dl.add_argument("--sample", help="Sample ID (alternative to --url)")
    p_dl.add_argument("--collection", choices=COLLECTIONS, help="Attachment collection")
    p_dl.add_argument("--attachment", type=int, help="Attachment integer ID")
    p_dl.add_argument("--out", required=True, help="Output file path")
    p_dl.add_argument("--force", action="store_true", help="Overwrite output file if it already exists")

    p_prop = sub.add_parser("propose", help="Submit operator-confirmed write proposal (POST /api/proposals)")
    group = p_prop.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to UTF-8 JSON proposal file (BOM allowed)")
    group.add_argument("--stdin", action="store_true", help="Read UTF-8 JSON proposal from stdin (BOM allowed)")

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
        if args.url:
            target_url = resolve_same_origin(base, args.url)
        elif args.sample and args.collection and args.attachment:
            sid = urllib.parse.quote(args.sample.strip(), safe="")
            target_url = f"{base}/api/samples/{sid}/attachments/{args.collection}/{args.attachment}"
        else:
            raise SystemExit("Provide either --url or all of --sample, --collection, and --attachment.")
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
        try:
            json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON proposal: {exc}") from exc
        http_call(f"{base}/api/proposals", token, method="POST", body=raw.encode("utf-8"), timeout=args.timeout)


if __name__ == "__main__":
    main()
