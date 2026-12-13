#!/usr/bin/env bash
# Install the Jejak Sitasi control center for the current Linux user.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$PROJECT_DIR/.venv"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
LAUNCHER="$BIN_DIR/jejak-sitasi"

echo "📌 Jejak Sitasi — instalasi aplikasi desktop"
echo "   Proyek: $PROJECT_DIR"

# 1. Python environment ------------------------------------------------------
if [ ! -x "$VENV/bin/python" ]; then
  echo "• Membuat virtualenv…"
  python3 -m venv "$VENV"
fi

if ! "$VENV/bin/python" -c "import PySide6" >/dev/null 2>&1; then
  echo "• Memasang PySide6 (sekali saja, ±200 MB)…"
  "$VENV/bin/pip" install --upgrade pip >/dev/null
  "$VENV/bin/pip" install PySide6
fi

# 2. Launcher, ikon, dan menu ------------------------------------------------
# build/install-linux.sh adalah satu-satunya sumber launcher: ia menyematkan
# UUID partisi proyek sehingga partisi di-mount otomatis saat dibutuhkan.
mkdir -p "$BIN_DIR" "$ICON_DIR" "$APP_DIR"
bash "$PROJECT_DIR/build/install-linux.sh"
echo "• Launcher: $LAUNCHER"

command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

echo
echo "✅ Selesai."
echo "   • Buka dari menu aplikasi: “Jejak Sitasi”"
echo "   • Atau dari terminal      : jejak-sitasi"
echo "   • Server saja             : jejak-sitasi --server-only"
echo
echo "   Pastikan \$HOME/.local/bin ada di PATH Anda."
