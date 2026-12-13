#!/bin/bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$DIR/package"
OUTPUT_OXT="$DIR/jejak-sitasi.oxt"

echo "📦 Mengompresi paket LibreOffice Extension (.oxt)..."

cd "$PACKAGE_DIR"
rm -f "$OUTPUT_OXT"
zip -r "$OUTPUT_OXT" META-INF description.xml Addons.xcu JejakSitasi.py

echo "✅ Berhasil memaketkan: $OUTPUT_OXT"
ls -lh "$OUTPUT_OXT"
