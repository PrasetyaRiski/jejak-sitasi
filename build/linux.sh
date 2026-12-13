#!/usr/bin/env bash
# Build a self-contained Linux bundle with PyInstaller.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

VENV="$PROJECT_DIR/.venv"
PY="$VENV/bin/python"

if [ ! -x "$PY" ]; then
  echo "• Membuat virtualenv…"
  python3 -m venv "$VENV"
fi

"$PY" -c "import PySide6" 2>/dev/null || "$VENV/bin/pip" install PySide6
"$PY" -c "import PyInstaller" 2>/dev/null || "$VENV/bin/pip" install pyinstaller

python3 build/make_icons.py
python3 build/make_splash.py

rm -rf build/pyinstaller dist
"$VENV/bin/pyinstaller" \
  --noconfirm \
  --paths core-viewer \
  --paths shared \
  --paths mendeley-bridge/src \
  --hidden-import server \
  --hidden-import citation_types \
  --hidden-import bibtex_importer \
  --hidden-import mendeley_scanner \
  --hidden-import http.server \
  --hidden-import socketserver \
  --hidden-import urllib.request \
  --hidden-import sqlite3 \
  --name jejak-sitasi \
  --icon desktop_app/assets/icon.ico \
  --add-data "core-viewer/server.py:core-viewer" \
  --add-data "core-viewer/public:core-viewer/public" \
  --add-data "core-viewer/citations_db.json:core-viewer" \
  --add-data "word-addin/src:word-addin/src" \
  --add-data "shared:shared" \
  --add-data "mendeley-bridge/src:mendeley-bridge/src" \
  --add-data "desktop_app/assets:desktop_app/assets" \
  --distpath dist \
  --workpath build/pyinstaller \
  desktop_app/app.py

echo
echo "✅ Bundle siap: $PROJECT_DIR/dist/jejak-sitasi/jejak-sitasi"
echo "   Uji cepat: ./dist/jejak-sitasi/jejak-sitasi --smoke-test --no-embedded-viewer"
echo
echo "   Opsional — buat AppImage (butuh appimagetool di PATH):"
echo "     ./build/linux.sh --appimage"
