#!/usr/bin/env python3
"""
Mendeley Bridge CLI
Tools for scanning Mendeley libraries, importing BibTeX exports, and registering PDFs into Jejak Sitasi.
"""

import sys
import os
import json
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
sys.path.insert(0, str(BASE_DIR / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "shared"))

from mendeley_scanner import MendeleyScanner
from bibtex_importer import BibtexImporter
from citation_types import JejakSitasi

DB_FILE = PROJECT_ROOT / "core-viewer" / "citations_db.json"

def get_registry() -> dict:
    if DB_FILE.exists():
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"citations": {}}

def save_registry(data: dict):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def cmd_scan(args):
    print("🔍 Memindai instalasi & database Mendeley lokal...")
    scanner = MendeleyScanner()
    dbs = scanner.found_databases
    if not dbs:
        print("⚠️ Tidak ditemukan file database Mendeley SQLite default di sistem.")
        print("   Catatan: Jika Anda menggunakan Mendeley Reference Manager modern, ekspor library Anda")
        print("   ke file .bib lalu gunakan: python3 mendeley_cli.py import-bib <file.bib>")
        return

    print(f"✅ Ditemukan {len(dbs)} database Mendeley:")
    for db in dbs:
        print(f"  - {db}")

    papers = scanner.extract_papers()
    print(f"\n📊 Total paper ditemukan di database: {len(papers)}")
    with_pdf = [p for p in papers if p.get("pdfPath")]
    print(f"📄 Paper dengan tautan PDF lokal: {len(with_pdf)}")

def cmd_list(args):
    scanner = MendeleyScanner()
    papers = scanner.extract_papers()
    if not papers:
        print("Belum ada paper di database Mendeley terdeteksi.")
        return

    print(f"\n{'ID':<8} | {'Tahun':<5} | {'Judul':<55} | PDF Terhubung")
    print("-" * 90)
    for p in papers[:25]:
        title = (p['title'][:52] + '...') if len(p['title']) > 55 else p['title']
        has_pdf = "✅ Ada" if p.get('pdfPath') else "❌ Tidak"
        print(f"{p['mendeleyId']:<8} | {str(p.get('year', '-')):<5} | {title:<55} | {has_pdf}")
    if len(papers) > 25:
        print(f"\n... dan {len(papers) - 25} paper lainnya.")

def cmd_import_bib(args):
    bib_path = Path(args.file).resolve()
    print(f"📥 Mengimpor Mendeley BibTeX dari: {bib_path}")
    entries = BibtexImporter.parse_file(bib_path)
    print(f"Ditemukan {len(entries)} entri sitasi.")

    registry = get_registry()
    count = 0
    for e in entries:
        cid = f"cite-{e['citeKey'] or count}"
        citation = JejakSitasi(
            id=cid,
            cite_key=f"[{e['citeKey']}]",
            title=e["title"],
            authors=e["authors"],
            year=e.get("year"),
            journal=e.get("journal"),
            doi=e.get("doi"),
            pdf_path=e.get("pdfPath", ""),
            page=1,
            quote_text=f"Rujukan dari {e['title']}"
        )
        registry.setdefault("citations", {})[cid] = citation.to_dict()
        count += 1

    save_registry(registry)
    print(f"✅ Berhasil mengimpor {count} sitasi ke registry Core Viewer ({DB_FILE})")

def cmd_auto_pair(args):
    folder = Path(args.folder).resolve()
    print(f"📂 Memindai file PDF di: {folder}")
    pdfs = list(folder.glob("**/*.pdf"))
    print(f"Ditemukan {len(pdfs)} file PDF.")

    registry = get_registry()
    added = 0
    for pdf in pdfs:
        cid = f"cite-auto-{pdf.stem[:18]}"
        if cid not in registry.get("citations", {}):
            citation = JejakSitasi(
                id=cid,
                cite_key=f"[{pdf.stem[:10]}]",
                title=pdf.stem.replace("_", " ").replace("-", " ").title(),
                pdf_path=str(pdf),
                page=1,
                quote_text="Kutipan bukti belum diatur. Buka di viewer untuk memilih teks.",
                year=2024
            )
            registry.setdefault("citations", {})[cid] = citation.to_dict()
            added += 1

    save_registry(registry)
    print(f"✅ Berhasil mendaftarkan {added} PDF baru ke Core Viewer.")

def main():
    parser = argparse.ArgumentParser(description="Mendeley Bridge for Jejak Sitasi")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("scan", help="Scan local system for Mendeley DB")
    subparsers.add_parser("list", help="List papers from Mendeley DB")
    
    p_bib = subparsers.add_parser("import-bib", help="Import Mendeley .bib export")
    p_bib.add_argument("file", help="Path to .bib file")

    p_pair = subparsers.add_parser("auto-pair", help="Auto-pair PDF files in folder")
    p_pair.add_argument("folder", help="Directory containing PDF files")

    args = parser.parse_args()
    if args.command == "scan":
        cmd_scan(args)
    elif args.command == "list":
        cmd_list(args)
    elif args.command == "import-bib":
        cmd_import_bib(args)
    elif args.command == "auto-pair":
        cmd_auto_pair(args)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
