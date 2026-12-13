"""Citation library access for the desktop app.

All reads/writes go through the local HTTP API so the desktop app never
races the server on citations_db.json.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

import platform_paths as paths

paths.ensure_import_paths()


class ApiError(RuntimeError):
    pass


def _request(base_url: str, path: str, method: str = "GET", payload=None, timeout: float = 8.0):
    url = f"{base_url}{path}"
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ApiError(f"HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ApiError(f"Tidak bisa menghubungi server: {exc}") from exc


def list_citations(base_url: str) -> list[dict]:
    result = _request(base_url, "/api/citations")
    return result if isinstance(result, list) else []


def add_citation(base_url: str, citation: dict, import_mode: bool = False) -> dict:
    suffix = "?mode=import" if import_mode else ""
    return _request(base_url, f"/api/citations{suffix}", "POST", citation)


def delete_citation(base_url: str, cite_id: str) -> dict:
    return _request(base_url, f"/api/citations/{urllib.parse.quote(cite_id)}", "DELETE")


def clear_citations(base_url: str) -> dict:
    """Delete every citation (the server writes a backup first)."""
    return _request(base_url, "/api/citations", "DELETE")


def shutdown_server(base_url: str) -> dict:
    """Ask a server we did not start (systemd/CLI) to stop."""
    return _request(base_url, "/api/shutdown", "POST", payload={}, timeout=3.0)


def pdf_url(base_url: str, pdf_path: str) -> str:
    return f"{base_url}/api/pdf?path={urllib.parse.quote(pdf_path, safe='')}"


# --------------------------------------------------------------------------- #
# import helpers
# --------------------------------------------------------------------------- #
def parse_bibtex(bib_file: Path) -> list[dict]:
    try:
        from bibtex_importer import BibtexImporter
    except ImportError as exc:  # pragma: no cover
        raise ApiError(f"Modul BibTeX tidak tersedia: {exc}") from exc
    return BibtexImporter.parse_file(Path(bib_file))


def _make_citation(entry: dict, index: int) -> dict:
    key = entry.get("citeKey") or f"bib-{index}"
    pdf_path = entry.get("pdfPath") or ""
    # No page/quoteText here: on re-import the server must keep existing evidence.
    return {
        "id": _bounded_id("cite-", _slug(key)),
        "citeKey": f"[{key}]",
        "title": entry.get("title") or "Untitled Document",
        "authors": entry.get("authors") or [],
        "year": entry.get("year"),
        "journal": entry.get("journal"),
        "doi": entry.get("doi"),
        "pdfPath": pdf_path,
    }


def _slug(text: str, limit: int = 48) -> str:
    import re
    cleaned = "".join(ch if ch.isalnum() else "-" for ch in str(text))
    cleaned = re.sub(r"-+", "-", cleaned)
    return cleaned.strip("-").lower()[:limit] or "item"


# Word content-control tags are capped at 64 characters, so citation ids used
# inside tags must stay short enough to fit "JS1|<format>|<id>".
MAX_ID_LEN = 48


def _bounded_id(prefix: str, slug: str, suffix: str = "") -> str:
    tail = f"-{suffix}" if suffix else ""
    room = MAX_ID_LEN - len(prefix) - len(tail)
    return f"{prefix}{slug[:max(6, room)]}{tail}"


def _stable_suffix(value: str, length: int = 8) -> str:
    import hashlib
    return hashlib.sha1(str(value).encode("utf-8")).hexdigest()[:length]


def import_bibtex(base_url: str, bib_file: Path,
                  progress: Optional[Callable[[int, int, str], None]] = None) -> list[str]:
    entries = parse_bibtex(bib_file)
    created = []
    total = len(entries)
    for index, entry in enumerate(entries, start=1):
        citation = _make_citation(entry, index)
        if progress:
            progress(index, total, citation["title"])
        try:
            add_citation(base_url, citation, import_mode=True)
            created.append(citation["id"])
        except ApiError:
            continue
    return created


def auto_pair_folder(base_url: str, folder: Path,
                     progress: Optional[Callable[[int, int, str], None]] = None) -> list[str]:
    pdfs = sorted(Path(folder).rglob("*.pdf"))
    total = len(pdfs)
    created = []
    for index, pdf in enumerate(pdfs, start=1):
        title = pdf.stem.replace("_", " ").replace("-", " ").strip().title()
        if progress:
            progress(index, total, title)
        citation = {
            "id": _bounded_id("cite-", _slug(pdf.stem), _stable_suffix(str(pdf.resolve()))),
            "citeKey": f"[{pdf.stem[:18]}]",
            "title": title or pdf.stem,
            "authors": [],
            "year": None,
            "journal": None,
            "doi": None,
            "pdfPath": str(pdf),
        }
        try:
            add_citation(base_url, citation, import_mode=True)
            created.append(citation["id"])
        except ApiError:
            continue
    return created


def scan_mendeley() -> dict:
    """Best-effort discovery of a local Mendeley database."""
    try:
        from mendeley_scanner import MendeleyScanner
    except ImportError as exc:
        return {"available": False, "error": str(exc), "databases": [], "papers": 0, "papers_with_pdf": 0}

    scanner = MendeleyScanner()
    databases = [str(p) for p in scanner.found_databases]
    papers_count = 0
    with_pdf = 0
    schema_label = "Mendeley"
    papers = []

    if databases:
        try:
            target = scanner.found_databases[0]
            stype = scanner.detect_schema_type(target)
            schema_label = "Mendeley Reference Manager" if stype == "mrm" else "Mendeley Desktop"
            papers = scanner.extract_papers(target)
            papers_count = len(papers)
            with_pdf = sum(1 for p in papers if bool(p.get("pdfPath")))
        except Exception as exc:  # noqa: BLE001
            papers_count = 0
            with_pdf = 0

    return {
        "available": bool(databases),
        "databases": databases,
        "papers": papers_count,
        "papers_with_pdf": with_pdf,
        "schema_label": schema_label,
    }


def import_mendeley(base_url: str, db_path: Optional[str] = None,
                    progress: Optional[Callable[[int, int, str], None]] = None) -> list[str]:
    """Import all papers extracted from a local Mendeley database into Jejak Sitasi."""
    try:
        from mendeley_scanner import MendeleyScanner
    except ImportError as exc:
        raise ApiError(f"Modul Mendeley Scanner tidak tersedia: {exc}") from exc

    scanner = MendeleyScanner()
    target_path = Path(db_path) if db_path else None
    papers = scanner.extract_papers(target_path)
    if not papers:
        raise ApiError("Tidak ada paper yang bisa diekstrak dari database Mendeley.")

    created = []
    total = len(papers)

    for index, paper in enumerate(papers, start=1):
        doc_id = paper.get("mendeleyId") or f"m-{index}"
        raw_key = paper.get("citeKey") or f"mendeley-{index}"

        title = paper.get("title") or "Untitled Document"
        citation = {
            "id": _bounded_id("cite-mendeley-", _slug(raw_key), _stable_suffix(str(doc_id))),
            "citeKey": f"[{raw_key}]",
            "title": title,
            "authors": paper.get("authors") or [],
            "year": paper.get("year"),
            "journal": paper.get("journal") or "",
            "doi": paper.get("doi") or "",
            "pdfPath": paper.get("pdfPath") or "",
            "mendeleyId": str(doc_id),
        }

        if progress:
            progress(index, total, title)

        try:
            add_citation(base_url, citation, import_mode=True)
            created.append(citation["id"])
        except ApiError:
            continue

    return created
