"""
Mendeley SQLite & Modern Reference Manager Scanner & Extractor.
Supports both:
1. Mendeley Reference Manager (modern Electron app, databases/*.db, FTS5 + userfiles/*.pdf)
2. Mendeley Desktop (classic Qt app, *.sqlite, Documents + DocumentFiles)
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import sqlite3
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional


class MendeleyScanner:
    def __init__(self):
        self.found_databases: List[Path] = []
        self.detect_databases()

    def _try_mount_windows_partition(self) -> None:
        """On Linux dual-boot systems, try mounting unmounted NTFS partitions read-only."""
        if os.name == "nt" or not shutil.which("lsblk") or not shutil.which("udisksctl"):
            return
        try:
            out = subprocess.run(
                ["lsblk", "-J", "-o", "NAME,FSTYPE,MOUNTPOINTS,SIZE"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            ).stdout
            import json

            data = json.loads(out)
            candidates = []

            def walk(devices):
                for dev in devices:
                    # Look for NTFS partitions that are not currently mounted
                    if dev.get("fstype") == "ntfs" and not any(dev.get("mountpoints", [])):
                        name = dev.get("name")
                        if name:
                            candidates.append(f"/dev/{name}")
                    if "children" in dev:
                        walk(dev["children"])

            walk(data.get("blockdevices", []))
            for dev_path in candidates:
                subprocess.run(
                    ["udisksctl", "mount", "-b", dev_path, "--options", "ro"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
        except Exception:
            pass

    def detect_databases(self) -> List[Path]:
        """Search system paths and mounts for Mendeley databases."""
        search_patterns: List[str] = []

        home = Path.home()

        # 1. Mendeley Reference Manager (Modern .db)
        # Linux
        search_patterns.append(str(home / ".config/Mendeley Reference Manager/databases/*.db"))
        # Windows
        if os.environ.get("APPDATA"):
            search_patterns.append(
                os.path.join(os.environ["APPDATA"], "Mendeley Reference Manager", "databases", "*.db")
            )
        # macOS
        search_patterns.append(
            str(home / "Library/Application Support/Mendeley Reference Manager/databases/*.db")
        )
        # Linux dual-boot mounts
        search_patterns.extend([
            "/run/media/*/*/Users/*/AppData/Roaming/Mendeley Reference Manager/databases/*.db",
            "/media/*/*/Users/*/AppData/Roaming/Mendeley Reference Manager/databases/*.db",
            "/mnt/c/Users/*/AppData/Roaming/Mendeley Reference Manager/databases/*.db",
        ])

        # 2. Mendeley Desktop (Classic .sqlite)
        # Linux
        search_patterns.append(str(home / ".local/share/data/Mendeley Ltd./Mendeley Desktop/*.sqlite"))
        search_patterns.append(str(home / ".local/share/Mendeley Ltd./Mendeley Desktop/*.sqlite"))
        # Windows
        if os.environ.get("LOCALAPPDATA"):
            search_patterns.append(
                os.path.join(os.environ["LOCALAPPDATA"], "Mendeley Ltd", "Mendeley Desktop", "*.sqlite")
            )
        if os.environ.get("APPDATA"):
            search_patterns.append(
                os.path.join(os.environ["APPDATA"], "Mendeley Ltd", "Mendeley Desktop", "*.sqlite")
            )
        # macOS
        search_patterns.append(
            str(home / "Library/Application Support/Mendeley Desktop/*.sqlite")
        )
        # Linux dual-boot mounts
        search_patterns.extend([
            "/run/media/*/*/Users/*/AppData/Local/Mendeley Ltd/Mendeley Desktop/*.sqlite",
            "/media/*/*/Users/*/AppData/Local/Mendeley Ltd/Mendeley Desktop/*.sqlite",
            "/mnt/c/Users/*/AppData/Local/Mendeley Ltd/Mendeley Desktop/*.sqlite",
        ])

        found: List[Path] = []

        def run_glob():
            discovered = []
            for pattern in search_patterns:
                matches = glob.glob(pattern)
                for m in matches:
                    p = Path(m)
                    if p.is_file() and not p.name.endswith("-journal") and not p.name.endswith("-wal"):
                        discovered.append(p)
            return discovered

        found = run_glob()

        # If nothing found yet on Linux, try mounting unmounted NTFS partition and retry
        if not found and os.name != "nt":
            self._try_mount_windows_partition()
            found = run_glob()

        # Deduplicate while preserving order
        unique: List[Path] = []
        seen = set()
        for p in found:
            resolved = str(p.resolve())
            if resolved not in seen:
                seen.add(resolved)
                unique.append(p)

        self.found_databases = unique
        return unique

    def _open_connection(self, db_path: Path) -> sqlite3.Connection:
        """Safely connect to SQLite database even on read-only NTFS mounts."""
        # Try URI read-only connection first
        try:
            encoded = urllib.parse.quote(str(db_path))
            return sqlite3.connect(f"file:{encoded}?mode=ro&immutable=1", uri=True)
        except Exception:
            pass

        try:
            return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        except Exception:
            pass

        # Fallback: copy to temporary file if the underlying mount prohibits direct locking
        import tempfile
        tmp = Path(tempfile.gettempdir()) / f"ac_mendeley_{os.getpid()}.db"
        shutil.copy2(db_path, tmp)
        return sqlite3.connect(str(tmp))

    def detect_schema_type(self, db_path: Path) -> str:
        """Returns 'mrm' for Mendeley Reference Manager or 'desktop' for Mendeley Desktop."""
        try:
            conn = self._open_connection(db_path)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {r[0] for r in cur.fetchall()}
            conn.close()
            if "documents_fts" in tables:
                return "mrm"
            if "Documents" in tables:
                return "desktop"
        except Exception:
            pass
        return "unknown"

    def extract_papers(self, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Reads documents and their linked local PDF files from either Mendeley DB format."""
        target_db = db_path or (self.found_databases[0] if self.found_databases else None)
        if not target_db or not target_db.is_file():
            return []

        schema_type = self.detect_schema_type(target_db)
        if schema_type == "mrm":
            return self._extract_mrm(target_db)
        if schema_type == "desktop":
            return self._extract_desktop(target_db)
        return []

    # ----------------------------------------------------------------------- #
    # Mendeley Reference Manager (Modern)
    # ----------------------------------------------------------------------- #
    def _extract_mrm(self, target_db: Path) -> List[Dict[str, Any]]:
        conn = self._open_connection(target_db)
        cur = conn.cursor()

        # Find userfiles directory for local PDFs
        userfiles_dir = target_db.parent.parent / "userfiles"
        file_map: Dict[str, str] = {}
        try:
            cur.execute("SELECT id, document_id FROM files_fts")
            for file_id, doc_id in cur.fetchall():
                if not file_id or not doc_id:
                    continue
                pdf_candidate = userfiles_dir / f"{file_id}.pdf"
                if pdf_candidate.is_file():
                    file_map[doc_id] = str(pdf_candidate)
        except Exception:
            pass

        results: List[Dict[str, Any]] = []
        seen_docs: Dict[str, Dict[str, Any]] = {}

        try:
            cur.execute(
                "SELECT id, title, authors, source, year, abstract, identifiers, citation_key "
                "FROM documents_fts"
            )
            for row in cur.fetchall():
                doc_id, title, authors_str, source, year, abstract, identifiers, citation_key = row
                if not title and not doc_id:
                    continue

                # Parse year
                yr = None
                if year:
                    try:
                        yr = int(float(year))
                    except (ValueError, TypeError):
                        pass

                # Parse DOI
                doi = ""
                if identifiers:
                    m = re.search(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", identifiers)
                    if m:
                        doi = m.group(0)

                # Parse authors into list
                authors: List[str] = []
                if authors_str:
                    # In MRM authors are space/name delimited. Keep readable author string.
                    authors = [authors_str.strip()]

                # Build citeKey
                cite_key = citation_key
                if not cite_key or cite_key.startswith("mendeley-"):
                    first = ""
                    if authors_str:
                        first = authors_str.split()[0]
                    if not first and title:
                        first = re.sub(r"[^a-zA-Z0-9]", "", title.split()[0])
                    first = first or "Mendeley"
                    cite_key = f"{first}_{yr}" if yr else first

                record = {
                    "mendeleyId": str(doc_id),
                    "title": title or "Untitled Document",
                    "authors": authors,
                    "year": yr,
                    "journal": source or "",
                    "doi": doi,
                    "abstract": abstract or "",
                    "pdfPath": file_map.get(doc_id, ""),
                    "citeKey": cite_key,
                }

                # Deduplicate by doc_id (preferring entry with attached PDF)
                existing = seen_docs.get(doc_id)
                if not existing or (not existing.get("pdfPath") and record.get("pdfPath")):
                    seen_docs[doc_id] = record

        except Exception as exc:
            print(f"[MendeleyScanner] MRM query error: {exc}")
        finally:
            conn.close()

        results = list(seen_docs.values())
        return results

    # ----------------------------------------------------------------------- #
    # Mendeley Desktop (Classic)
    # ----------------------------------------------------------------------- #
    def _extract_desktop(self, target_db: Path) -> List[Dict[str, Any]]:
        conn = self._open_connection(target_db)
        cursor = conn.cursor()

        query = """
        SELECT 
            d.id,
            d.title,
            d.year,
            d.publication,
            d.doi,
            d.uuid,
            f.localUrl,
            d.abstract
        FROM Documents d
        LEFT JOIN DocumentFiles df ON d.id = df.documentId
        LEFT JOIN Files f ON df.fileHash = f.hash
        WHERE d.deletionPending = 'false'
        ORDER BY d.year DESC;
        """

        results = []
        try:
            cursor.execute(query)
            rows = cursor.fetchall()

            for row in rows:
                doc_id, title, year, publication, doi, uuid, local_url, abstract = row

                # Fetch authors
                author_cursor = conn.cursor()
                author_cursor.execute("""
                    SELECT firstNames, lastName 
                    FROM DocumentContributors 
                    WHERE documentId = ? AND contribution = 'DocumentAuthor'
                    ORDER BY id ASC;
                """, (doc_id,))
                author_rows = author_cursor.fetchall()
                authors = [f"{a[0]} {a[1]}".strip() for a in author_rows if a[1]]

                # Normalize local URL
                clean_path = ""
                if local_url:
                    clean_path = local_url
                    if clean_path.startswith("file:///"):
                        clean_path = clean_path[len("file:///"):]
                    elif clean_path.startswith("file://"):
                        clean_path = urllib.parse.unquote(clean_path[len("file://"):])
                    if os.name == "nt":
                        clean_path = clean_path.replace("/", "\\")

                first = authors[0].split()[-1] if authors else "Mendeley"
                cite_key = f"{first}_{year}" if year else first

                results.append({
                    "mendeleyId": str(doc_id),
                    "uuid": uuid,
                    "title": title or "Untitled Document",
                    "year": year,
                    "journal": publication or "",
                    "doi": doi or "",
                    "authors": authors,
                    "pdfPath": clean_path,
                    "abstract": abstract or "",
                    "citeKey": cite_key,
                })
        except Exception as e:
            print(f"[MendeleyScanner] Classic Desktop query error: {e}")
        finally:
            conn.close()

        return results

    def extract_annotations(self, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Extract user highlights and notes made directly inside Mendeley PDF reader."""
        target_db = db_path or (self.found_databases[0] if self.found_databases else None)
        if not target_db:
            return []

        annotations = []
        try:
            conn = self._open_connection(target_db)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    fa.documentId, 
                    fa.page, 
                    fa.rects, 
                    fa.note, 
                    d.title
                FROM FileAnnotations fa
                JOIN Documents d ON fa.documentId = d.id
                WHERE fa.page IS NOT NULL;
            """)
            for row in cursor.fetchall():
                annotations.append({
                    "documentId": row[0],
                    "page": row[1] + 1,
                    "rects": row[2],
                    "note": row[3],
                    "title": row[4],
                })
            conn.close()
        except Exception:
            pass

        return annotations
