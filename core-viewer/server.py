#!/usr/bin/env python3
"""
Core Verification Server for Jejak Sitasi
------------------------------------------------
Provides the REST API, PDF streaming (HTTP Range), and static viewer hosting.

Design goals
  * Zero third-party dependencies (Python standard library only)
  * Runs identically on Linux, macOS and Windows
  * Can be driven by the desktop control-center app (see desktop_app/)

Usage
  python3 server.py                      # defaults, data next to this file
  python3 server.py --port 8989 \
      --data-dir ~/.local/share/jejak-sitasi \
      --static-dir ./public \
      --idle-timeout 1800
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shutil
import signal
import sys
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

# Prefer a bundled "shared" folder (PyInstaller) before the repository layout.
for candidate in (BASE_DIR / "_shared", PROJECT_ROOT / "shared", BASE_DIR.parent / "shared"):
    if (candidate / "citation_types.py").is_file():
        sys.path.insert(0, str(candidate))
        break

from citation_types import JejakSitasi  # noqa: E402

SERVER_VERSION = "1.1.0"

# --------------------------------------------------------------------------- #
# Runtime configuration (populated by configure() / main())
# --------------------------------------------------------------------------- #
CONFIG: dict = {
    "data_dir": BASE_DIR,
    "static_dir": BASE_DIR / "public",
    "word_dir": PROJECT_ROOT / "word-addin" / "src",
    "idle_timeout": 0,          # seconds; 0 disables the watchdog
    "host": "127.0.0.1",
    "port": 8989,
    "focus_callback": None,
}

_db_lock = threading.Lock()
_last_activity = time.time()


_cached_db: dict | None = None
_cached_mtime: float = 0.0


def db_file() -> Path:
    return Path(CONFIG["data_dir"]) / "citations_db.json"


def touch_activity() -> None:
    global _last_activity
    _last_activity = time.time()


def load_db() -> dict:
    global _cached_db, _cached_mtime
    path = db_file()
    with _db_lock:
        if path.exists():
            try:
                mtime = path.stat().st_mtime
                if _cached_db is not None and mtime == _cached_mtime:
                    return _cached_db
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    if isinstance(data, dict):
                        _cached_db = data
                        _cached_mtime = mtime
                        return _cached_db
            except Exception as exc:  # corrupted file must not kill the server
                log(f"WARN  cannot read {path}: {exc}")
    if _cached_db is None:
        _cached_db = {"citations": {}}
    return _cached_db


def save_db(data: dict) -> None:
    global _cached_db, _cached_mtime
    path = db_file()
    with _db_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        _cached_db = data
        try:
            _cached_mtime = path.stat().st_mtime
        except Exception:
            _cached_mtime = time.time()


def _norm_id(value) -> str:
    """Normalise a citation id so ``--``/``-``/``_`` variants resolve together."""
    text = str(value or "").strip()
    match = re.match(r"^\[?anchoredcite:\s*(.+?)\]?$", text, re.IGNORECASE)
    if match:
        text = match.group(1)
    text = text.strip().strip("[]").strip().lower()
    text = text.replace("_", "-").replace(" ", "-")
    while "--" in text:
        text = text.replace("--", "-")
    return text.strip("-")


def _norm_key(value) -> str:
    text = str(value or "").strip().strip("[]").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    return " ".join(text.split())


def _norm_path(value) -> str:
    text = os.path.expanduser(str(value or ""))
    return os.path.normcase(text).replace("\\", "/").rstrip("/")


def _record_variants(record: dict) -> list[str]:
    variants = []
    for value in [record.get("id"), *(record.get("aliases") or [])]:
        if value and str(value) not in variants:
            variants.append(str(value))
    return variants


def _ghost_score(record: dict) -> tuple[int, int]:
    """Prefer the backup copy that actually carries evidence."""
    quote = 1 if str(record.get("quoteText") or "").strip() else 0
    try:
        page = max(1, int(record.get("page") or 1))
    except (TypeError, ValueError):
        page = 1
    return (quote, page)


def resolve_citation(cite_id: str) -> dict | None:
    """Find a citation by id/alias, tolerating dashes and truncated ids.

    Returns None instead of guessing when a lookup is ambiguous, so the viewer
    never opens the wrong paper.
    """
    if not cite_id:
        return None
    cits = load_db().get("citations", {})
    raw = str(cite_id).strip()
    if not raw:
        return None

    # 1. Exact id
    if raw in cits:
        return cits[raw]

    key = _norm_id(raw)
    if not key:
        return None

    # 2. Exact id/alias after normalisation (handles legacy "--" ids)
    matches = [
        record for record in cits.values()
        if any(_norm_id(variant) == key for variant in _record_variants(record))
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        log(f"WARN  ambiguous citation id {raw!r}: {len(matches)} kandidat")
        return None

    # 3. Unique prefix (legacy truncated tags only)
    prefix_matches = [
        record for record in cits.values()
        if any(_norm_id(variant).startswith(key + "-") for variant in _record_variants(record))
    ]
    if len(prefix_matches) == 1:
        return prefix_matches[0]
    if len(prefix_matches) > 1:
        log(f"WARN  ambiguous citation prefix {raw!r}: {len(prefix_matches)} kandidat")
        return None

    # 4. Exact citeKey (never a substring: that used to open the wrong paper)
    wanted_key = _norm_key(raw)
    if wanted_key:
        key_matches = [
            record for record in cits.values()
            if _norm_key(record.get("citeKey")) == wanted_key
        ]
        if len(key_matches) == 1:
            return key_matches[0]

    # 5. Record deleted from the library but still referenced by an old
    #    document: serve the snapshot from backups so the evidence still opens.
    ghosts = [
        (old_id, record) for old_id, record in _backup_records().items()
        if old_id not in cits and _norm_id(old_id) == key
    ]
    if ghosts:
        ghosts.sort(key=lambda item: _ghost_score(item[1]), reverse=True)
        chosen = dict(ghosts[0][1])
        aliases = list(chosen.get("aliases") or [])
        for old_id, _record in ghosts:
            if old_id != chosen.get("id") and old_id not in aliases:
                aliases.append(old_id)
        chosen["aliases"] = aliases
        log(f"Citation {raw!r} dipulihkan dari backup (record sudah dihapus).")
        return chosen

    return None


def _same_source(first: dict, second: dict) -> bool:
    """True when two records describe the same paper (used for import merging)."""
    for field in ("mendeleyId", "doi", "pdfHash"):
        left = str(first.get(field) or "").strip().lower()
        right = str(second.get(field) or "").strip().lower()
        if left and right and left == right:
            return True

    left_path, right_path = _norm_path(first.get("pdfPath")), _norm_path(second.get("pdfPath"))
    if left_path and right_path and left_path == right_path:
        return True

    left_key = _norm_key(first.get("citeKey"))
    right_key = _norm_key(second.get("citeKey"))
    if left_key and right_key and left_key == right_key and len(left_key) >= 6:
        return True

    left_title = _norm_key(first.get("title"))
    right_title = _norm_key(second.get("title"))
    left_year = str(first.get("year") or "")
    right_year = str(second.get("year") or "")
    if (
        left_title and right_title
        and left_title == right_title
        and len(left_title) >= 15
        and (not left_year or not right_year or left_year == right_year)
    ):
        return True

    return False


def _find_import_target(incoming: dict, cits: dict) -> str | None:
    incoming_id = str(incoming.get("id") or "")
    if incoming_id and incoming_id in cits:
        return incoming_id
    for cite_id, record in cits.items():
        if _same_source(incoming, record):
            return cite_id
    return None


def _merge_import(existing: dict, incoming: dict) -> dict:
    """Bibliographic import: refresh metadata but never destroy evidence."""
    merged = dict(existing)
    for field, value in incoming.items():
        if field in ("id", "aliases", "createdAt", "pdfHash"):
            continue
        if field in ("page", "quoteText", "contextBefore", "contextAfter",
                     "textCoordinates", "notes"):
            if value in (None, "", [], {}, 0):
                continue
            if field == "page" and str(value) == "1" and str(existing.get("page") or "1") != "1":
                continue
        merged[field] = value

    if not str(merged.get("quoteText") or "").strip() and str(existing.get("quoteText") or "").strip():
        merged["quoteText"] = existing["quoteText"]
    try:
        merged["page"] = max(1, int(merged.get("page") or existing.get("page") or 1))
    except (TypeError, ValueError):
        merged["page"] = existing.get("page") or 1

    merged["id"] = existing.get("id") or incoming.get("id")
    merged["createdAt"] = existing.get("createdAt") or incoming.get("createdAt")

    aliases = list(existing.get("aliases") or [])
    incoming_id = str(incoming.get("id") or "")
    if incoming_id and incoming_id != merged["id"] and incoming_id not in aliases:
        aliases.append(incoming_id)
    for old_id in _backup_aliases_for(merged):
        if old_id != merged["id"] and old_id not in aliases:
            aliases.append(old_id)
    merged["aliases"] = aliases
    return merged


def _merge_update(existing: dict, incoming: dict) -> dict:
    """Explicit edit (viewer evidence save): apply every supplied field."""
    merged = dict(existing)
    for field, value in incoming.items():
        if field == "aliases":
            continue
        merged[field] = value
    merged["id"] = existing.get("id") or incoming.get("id")
    merged["aliases"] = list(existing.get("aliases") or [])
    if not merged.get("createdAt"):
        merged["createdAt"] = existing.get("createdAt")
    return merged


_BACKUP_CACHE: dict = {"mtime": None, "records": {}}


def _backup_records() -> dict:
    """All dead citation ids ever seen in backups, for self-healing aliases."""
    backup_dir = Path(CONFIG["data_dir"]) / "backup"
    try:
        stamp = backup_dir.stat().st_mtime
    except OSError:
        return {}
    if _BACKUP_CACHE.get("mtime") == stamp:
        return _BACKUP_CACHE.get("records") or {}

    records: dict[str, dict] = {}
    try:
        for path in sorted(backup_dir.glob("citations_db-*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for cite_id, record in (payload.get("citations") or {}).items():
                if isinstance(record, dict) and cite_id not in records:
                    records[str(cite_id)] = record
    except OSError:
        pass

    _BACKUP_CACHE.update(mtime=stamp, records=records)
    return records


def _backup_aliases_for(record: dict) -> list[str]:
    return [
        old_id for old_id, old_record in _backup_records().items()
        if old_id != record.get("id") and _same_source(record, old_record)
    ]


def migrate_aliases() -> int:
    """Attach ids from older databases to current records so old documents heal."""
    db = load_db()
    cits = db.get("citations", {})
    backups = _backup_records()
    if not cits or not backups:
        return 0

    added = 0
    for cite_id, record in cits.items():
        aliases = list(record.get("aliases") or [])
        for old_id, old_record in backups.items():
            if old_id == cite_id or old_id in aliases:
                continue
            if _same_source(record, old_record):
                aliases.append(old_id)
                added += 1
        if aliases != list(record.get("aliases") or []):
            record["aliases"] = aliases

    if added:
        save_db(db)
        log(f"Alias migration: {added} alias lama dipulihkan dari backup.")
    return added


def backup_db(reason: str = "manual") -> Path | None:
    """Copy the live database into <data-dir>/backup/ before a destructive action."""
    path = db_file()
    if not path.is_file():
        return None

    backup_dir = Path(CONFIG["data_dir"]) / "backup"
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"citations_db-{stamp}-{reason}.json"
        counter = 1
        while target.exists():
            target = backup_dir / f"citations_db-{stamp}-{reason}-{counter}.json"
            counter += 1
        shutil.copy2(path, target)
        return target
    except OSError as exc:
        log(f"WARN  could not back up database: {exc}")
        return None


_LOG_SINK = None


def set_log_sink(sink) -> None:
    """Redirect log lines to a callback (used by the desktop app's log view)."""
    global _LOG_SINK
    _LOG_SINK = sink


def log(message: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {message}"
    if _LOG_SINK is not None:
        try:
            _LOG_SINK(line)
        except Exception:
            pass
    print(line, flush=True)


def is_within(child: Path, parent: Path) -> bool:
    """Cross-platform containment check (handles Windows drive letters/case)."""
    try:
        child_abs = os.path.normcase(os.path.abspath(str(child)))
        parent_abs = os.path.normcase(os.path.abspath(str(parent)))
        return os.path.commonpath([child_abs, parent_abs]) == parent_abs
    except (ValueError, OSError):
        return False


class JejakSitasiHandler(BaseHTTPRequestHandler):
    server_version = f"JejakSitasiServer/{SERVER_VERSION}"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------ utils
    def log_message(self, fmt, *args):  # route http.server noise through log()
        log("%s - %s" % (self.address_string(), fmt % args))

    def cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Range, Authorization")
        self.send_header(
            "Access-Control-Expose-Headers",
            "Content-Range, Content-Length, Accept-Ranges",
        )

    def send_json(self, status: int, data) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def send_plain(self, status: int, message: str) -> None:
        payload = message.encode("utf-8")
        self.send_response(status)
        self.cors_headers()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def serve_static(self, file_path: Path) -> None:
        if not file_path.is_file():
            self.send_plain(404, "Not found")
            return
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"
        size = file_path.stat().st_size
        self.send_response(200)
        self.cors_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(file_path, "rb") as fh:
            while chunk := fh.read(65536):
                self.wfile.write(chunk)

    def serve_pdf(self, file_path: Path) -> None:
        size = file_path.stat().st_size
        range_header = self.headers.get("Range")

        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header.replace("bytes=", "").split(",")[0]
                start_s, _, end_s = spec.partition("-")
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_plain(416, "Requested range not satisfiable")
                    return
                length = end - start + 1
                self.send_response(206)
                self.cors_headers()
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                if self.command == "HEAD":
                    return
                with open(file_path, "rb") as fh:
                    fh.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = fh.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return
            except (ValueError, OSError) as exc:
                log(f"WARN  bad Range header {range_header!r}: {exc}")

        self.send_response(200)
        self.cors_headers()
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(file_path, "rb") as fh:
            while chunk := fh.read(65536):
                self.wfile.write(chunk)

    def resolve_pdf(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        raw = query.get("path", [None])[0]
        if not raw:
            self.send_json(400, {"error": "Missing 'path' parameter"})
            return None
        try:
            target = Path(urllib.parse.unquote(raw)).expanduser().resolve()
        except (OSError, ValueError) as exc:
            self.send_json(400, {"error": f"Invalid path: {exc}"})
            return None
        if not target.is_file():
            self.send_json(404, {"error": f"File not found: {target}"})
            return None
        if target.suffix.lower() != ".pdf":
            self.send_json(415, {"error": "Only PDF files can be streamed"})
            return None
        return target

    def status_payload(self) -> dict:
        return {
            "status": "ok",
            "service": "jejak-sitasi",
            "version": SERVER_VERSION,
            "citationsCount": len(load_db().get("citations", {})),
            "dataDir": str(Path(CONFIG["data_dir"])),
            "pid": os.getpid(),
            "platform": sys.platform,
        }

    # ------------------------------------------------------------------ verbs
    def do_OPTIONS(self):
        self.send_response(204)
        self.cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        touch_activity()
        path = urllib.parse.urlparse(self.path).path

        if path in ("/api/status", "/api/health", "/healthz"):
            self.send_json(200, self.status_payload())
            return

        if path == "/api/focus":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            cite_id = query.get("citeId", [""])[0] or ""
            resolved = resolve_citation(cite_id)
            if resolved:
                cite_id = resolved["id"]
            callback = CONFIG.get("focus_callback")
            if callable(callback):
                callback(cite_id)
                self.send_json(200, {"status": "ok", "handled_in_app": True, "citeId": cite_id})
            else:
                self.send_json(200, {"status": "ok", "handled_in_app": False, "citeId": cite_id})
            return

        if path == "/api/citations":
            cits = list(load_db().get("citations", {}).values())
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            q = (query.get("q", [""])[0] or "").strip().lower()
            if q:
                filtered = []
                for c in cits:
                    authors_str = " ".join(c.get("authors") or [])
                    haystack = f"{c.get('title') or ''} {authors_str} {c.get('year') or ''} {c.get('journal') or ''} {c.get('citeKey') or ''} {c.get('quoteText') or ''} {c.get('id') or ''}".lower()
                    if q in haystack:
                        filtered.append(c)
                cits = filtered
            cits.sort(key=lambda x: str(x.get("title") or x.get("citeKey") or "").lower())
            self.send_json(200, cits)
            return

        if path.startswith("/api/citations/"):
            cite_id = urllib.parse.unquote(path[len("/api/citations/"):]).strip("/")
            record = resolve_citation(cite_id)
            if record:
                self.send_json(200, record)
            else:
                self.send_json(404, {"error": "Citation not found"})
            return

        if path == "/api/pdf":
            target = self.resolve_pdf()
            if target:
                self.serve_pdf(target)
            return

        if path.startswith("/word/"):
            relative = path[len("/word/"):].strip("/") or "taskpane.html"
            candidate = (Path(CONFIG["word_dir"]) / relative).resolve()
            if is_within(candidate, Path(CONFIG["word_dir"])):
                self.serve_static(candidate)
            else:
                self.send_plain(403, "Forbidden")
            return

        if path in ("/", "/viewer", "/index.html"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            cite_id = query.get("citeId", [""])[0] or ""
            resolved = resolve_citation(cite_id)
            if resolved:
                cite_id = resolved["id"]
            force_browser = query.get("browser", ["0"])[0] in ("1", "true")
            in_app_frame = query.get("inApp", ["0"])[0] in ("1", "true")
            callback = CONFIG.get("focus_callback")

            if callable(callback) and cite_id and not force_browser and not in_app_frame:
                callback(cite_id)
                html = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Jejak Sitasi</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f7f5f0; color: #1c1b18; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
    .card { background: #ffffff; border: 1px solid #ded8cc; border-radius: 6px; padding: 24px 32px; text-align: center; max-width: 440px; box-shadow: 0 4px 16px rgba(0,0,0,0.06); }
    h3 { color: #7a2e2e; margin: 0 0 8px 0; font-size: 18px; }
    p { color: #6e6a60; font-size: 13px; line-height: 1.5; margin: 0 0 16px 0; }
    button { background: #7a2e2e; color: #fff; border: none; padding: 8px 16px; border-radius: 4px; font-weight: 600; cursor: pointer; }
    button:hover { background: #5e2222; }
  </style>
  <script>
    window.close();
  </script>
</head>
<body>
  <div class="card">
    <h3>Jejak Sitasi</h3>
    <p>Bukti sitasi telah dibuka langsung di aplikasi desktop <b>Jejak Sitasi</b>.<br>Tab browser ini dapat Anda tutup.</p>
    <button onclick="window.close()">Tutup Tab</button>
  </div>
</body>
</html>"""
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.cors_headers()
                self.end_headers()
                self.wfile.write(body)
                return

            self.serve_static(Path(CONFIG["static_dir"]) / "index.html")
            return

        rel = path.lstrip("/")
        if rel.startswith("public/"):
            rel = rel[len("public/"):]
        candidate = (Path(CONFIG["static_dir"]) / rel).resolve()
        if is_within(candidate, Path(CONFIG["static_dir"])) and candidate.is_file():
            self.serve_static(candidate)
        else:
            self.send_plain(404, f"Path not found: {path}")

    def do_POST(self):
        touch_activity()
        path = urllib.parse.urlparse(self.path).path

        # Lets the desktop app stop a server it did not start (systemd/CLI).
        if path.rstrip("/") == "/api/shutdown":
            self.send_json(200, {"status": "shutting-down"})
            log("Shutdown requested via API.")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if path == "/api/focus":
            cite_id = ""
            try:
                length = int(self.headers.get("Content-Length", 0) or 0)
                if length > 0:
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                    cite_id = str(data.get("citeId", "") or "")
            except Exception:
                pass
            resolved = resolve_citation(cite_id)
            if resolved:
                cite_id = resolved["id"]
            callback = CONFIG.get("focus_callback")
            if callable(callback):
                callback(cite_id)
                self.send_json(200, {"status": "ok", "handled_in_app": True, "citeId": cite_id})
            else:
                self.send_json(200, {"status": "ok", "handled_in_app": False, "citeId": cite_id})
            return

        if path != "/api/citations":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self.send_json(400, {"error": "Empty body"})
            return

        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        if not isinstance(data, dict):
            self.send_json(400, {"error": "Payload must be an object"})
            return

        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (query.get("mode", [""])[0] or "").strip().lower()
        importing = mode == "import"

        if not data.get("id"):
            data["id"] = f"cite-{int(time.time() * 1000)}"
        data.setdefault("citeKey", f"[{data['id']}]")

        db = load_db()
        cits = db.setdefault("citations", {})
        existing = None
        if importing:
            target = _find_import_target(data, cits)
            if target:
                existing = cits.get(target)
        else:
            existing = cits.get(str(data["id"]))

        if existing and importing:
            merged = _merge_import(existing, data)
        elif existing:
            merged = _merge_update(existing, data)
        else:
            merged = dict(data)
            merged.setdefault("page", 1)
            merged.setdefault("quoteText", "")
            merged.setdefault("aliases", [])

        try:
            citation = JejakSitasi.from_dict(merged)
            # Normalise the PDF path so Windows and Linux JSON are interchangeable.
            citation.pdf_path = os.path.expanduser(citation.pdf_path or "")
            if not citation.pdf_hash:
                # Only hash during imports; evidence saves must stay instant.
                if importing and citation.pdf_path:
                    citation.calculate_pdf_hash()
                else:
                    citation.pdf_hash = (existing or {}).get("pdfHash")
        except Exception as exc:
            self.send_json(400, {"error": f"Invalid payload: {exc}"})
            return

        cits[citation.id] = citation.to_dict()
        save_db(db)
        self.send_json(
            200 if existing else 201,
            {
                "status": "merged" if existing else "created",
                "citation": citation.to_dict(),
                "aliases": citation.aliases,
            },
        )

    def do_DELETE(self):
        touch_activity()
        path = urllib.parse.urlparse(self.path).path

        # Bulk clear: DELETE /api/citations  (always backs up first)
        if path.rstrip("/") == "/api/citations":
            db = load_db()
            count = len(db.get("citations", {}))
            if count == 0:
                self.send_json(200, {"status": "cleared", "deleted": 0, "backup": None})
                return
            backup = backup_db("clear-all")
            save_db({"citations": {}})
            log(f"Cleared {count} citation(s); backup: {backup or 'none'}")
            self.send_json(
                200,
                {
                    "status": "cleared",
                    "deleted": count,
                    "backup": str(backup) if backup else None,
                },
            )
            return

        if not path.startswith("/api/citations/"):
            self.send_json(404, {"error": "Endpoint not found"})
            return

        cite_id = urllib.parse.unquote(path[len("/api/citations/"):]).strip("/")
        db = load_db()
        record = resolve_citation(cite_id)
        target_id = record.get("id") if record else cite_id
        removed = db.get("citations", {}).pop(target_id, None)
        if removed is None:
            self.send_json(404, {"error": "Citation not found"})
            return
        save_db(db)
        self.send_json(200, {"status": "deleted", "id": target_id})


def idle_watchdog(httpd: ThreadingHTTPServer, timeout: int) -> None:
    while True:
        time.sleep(min(60, max(5, timeout // 4)))
        if time.time() - _last_activity > timeout:
            log(f"Idle for more than {timeout}s - shutting down.")
            httpd.shutdown()
            return


def configure(args) -> None:
    data_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else BASE_DIR
    static_dir = Path(args.static_dir).expanduser().resolve() if args.static_dir else BASE_DIR / "public"
    word_dir = Path(args.word_dir).expanduser().resolve() if args.word_dir else PROJECT_ROOT / "word-addin" / "src"

    data_dir.mkdir(parents=True, exist_ok=True)
    CONFIG.update(
        data_dir=data_dir,
        static_dir=static_dir,
        word_dir=word_dir,
        idle_timeout=max(0, args.idle_timeout),
        host=args.host,
        port=args.port,
    )

    # Optional first-run demo data (only when explicitly requested).
    sample = BASE_DIR / "citations_db.json"
    if getattr(args, "seed", False) and not db_file().exists() and sample.is_file() \
            and sample.resolve() != db_file().resolve():
        try:
            save_db(json.loads(sample.read_text(encoding="utf-8")))
            log(f"Seeded database from {sample}")
        except Exception as exc:
            log(f"WARN  could not seed database: {exc}")


def start_embedded(
    host: str = "127.0.0.1",
    port: int = 8989,
    data_dir=None,
    static_dir=None,
    word_dir=None,
    idle_timeout: int = 0,
    log_sink=None,
):
    """Start the server inside the current process (used by the desktop app).

    Returns ``(httpd, thread)``; call ``httpd.shutdown()`` to stop it.
    """
    if log_sink is not None:
        set_log_sink(log_sink)

    configure(
        argparse.Namespace(
            host=host,
            port=port,
            data_dir=str(data_dir) if data_dir else None,
            static_dir=str(static_dir) if static_dir else None,
            word_dir=str(word_dir) if word_dir else None,
            idle_timeout=idle_timeout,
        )
    )

    httpd = ThreadingHTTPServer((CONFIG["host"], CONFIG["port"]), JejakSitasiHandler)
    httpd.daemon_threads = True

    try:
        migrate_aliases()
    except Exception as exc:  # never block startup on migration
        log(f"WARN  alias migration skipped: {exc}")

    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="ac-server"
    )
    thread.start()

    if CONFIG["idle_timeout"]:
        threading.Thread(
            target=idle_watchdog, args=(httpd, CONFIG["idle_timeout"]), daemon=True
        ).start()

    log(f"Embedded server listening on http://{CONFIG['host']}:{CONFIG['port']}")
    return httpd, thread


def build_argparser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jejak-sitasi-server",
        description="Evidence verification server for Jejak Sitasi",
    )
    parser.add_argument(
        "legacy_port", nargs="?", type=int, default=None,
        help="Port (legacy positional form: `server.py 8989`)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8989, help="Port (default 8989)")
    parser.add_argument("--data-dir", default=None, help="Where citations_db.json lives")
    parser.add_argument("--static-dir", default=None, help="Folder containing the viewer (public/)")
    parser.add_argument("--word-dir", default=None, help="Folder containing the Word taskpane")
    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=0,
        help="Shut down after N idle seconds (0 = never)",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Copy the bundled sample database into an empty data dir on first run",
    )
    return parser


def main(argv=None) -> int:
    parser = build_argparser()
    args = parser.parse_args(argv)
    if args.legacy_port:
        args.port = args.legacy_port

    configure(args)

    try:
        httpd = ThreadingHTTPServer((CONFIG["host"], CONFIG["port"]), JejakSitasiHandler)
    except OSError as exc:
        log(f"ERROR cannot bind {CONFIG['host']}:{CONFIG['port']} - {exc}")
        return 2

    httpd.daemon_threads = True

    try:
        migrate_aliases()
    except Exception as exc:  # never block startup on migration
        log(f"WARN  alias migration skipped: {exc}")

    def shutdown_handler(signum, _frame):
        log(f"Signal {signum} received - stopping.")
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, shutdown_handler)
        except (ValueError, AttributeError):  # not available on every platform
            pass

    log("=" * 62)
    log(f" Jejak Sitasi server v{SERVER_VERSION}")
    log(f" Viewer      : http://{CONFIG['host']}:{CONFIG['port']}/viewer")
    log(f" Word pane   : http://{CONFIG['host']}:{CONFIG['port']}/word/taskpane.html")
    log(f" Data dir    : {CONFIG['data_dir']}")
    log(f" Static dir  : {CONFIG['static_dir']}")
    if CONFIG["idle_timeout"]:
        log(f" Idle timeout: {CONFIG['idle_timeout']}s")
    log("=" * 62)

    if CONFIG["idle_timeout"]:
        threading.Thread(
            target=idle_watchdog, args=(httpd, CONFIG["idle_timeout"]), daemon=True
        ).start()

    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        log("Server stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
