#!/usr/bin/env bash
# Jejak Sitasi — entry point
#
#   ./start.sh              buka aplikasi desktop (control center)
#   ./start.sh serve        jalankan server saja (mode CLI)
#   ./start.sh status       cek status server
#   ./start.sh install      pasang sebagai aplikasi (menu GNOME)
#   ./start.sh uninstall    hapus aplikasi
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$PROJECT_DIR/.venv"
PORT="${PORT:-8989}"

gui() {
  # Pulihkan symlink NTFS (pseudo-symlink "IntxLNK") sebelum menjalankan venv.
  if [ -f "$PROJECT_DIR/build/repair_symlinks.py" ] && command -v python3 >/dev/null 2>&1; then
    python3 "$PROJECT_DIR/build/repair_symlinks.py" "$PROJECT_DIR" >/dev/null 2>&1 || true
  fi
  if [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c "import PySide6" >/dev/null 2>&1; then
    exec "$VENV/bin/python" "$PROJECT_DIR/desktop_app/app.py" "$@"
  fi
  echo "Aplikasi desktop belum siap (PySide6 belum terpasang)."
  echo "Jalankan: $PROJECT_DIR/install_app.sh"
  echo "Atau pakai mode CLI: $0 serve"
  exit 1
}

serve() {
  exec python3 "$PROJECT_DIR/core-viewer/server.py" \
    --port "$PORT" \
    --data-dir "${XDG_DATA_HOME:-$HOME/.local/share}/jejak-sitasi" \
    --static-dir "$PROJECT_DIR/core-viewer/public" \
    --word-dir "$PROJECT_DIR/word-addin/src" \
    "${@:2}"
}

status() {
  if curl -fsS "http://127.0.0.1:$PORT/api/health" 2>/dev/null | head -c 400; then
    echo
  else
    echo "Server tidak aktif di port $PORT."
  fi
}

case "${1:-gui}" in
  gui|app|"")        gui "${@:2}" ;;
  serve|server)      serve "$@" ;;
  status)            status ;;
  install)           exec "$PROJECT_DIR/install_app.sh" ;;
  uninstall)         exec "$PROJECT_DIR/uninstall_app.sh" ;;
  build)             exec "$PROJECT_DIR/build/linux.sh" ;;
  *)
    cat <<EOF
Jejak Sitasi
  ./start.sh              buka aplikasi desktop
  ./start.sh serve        server saja (CLI)
  ./start.sh status       cek status server
  ./start.sh install       pasang ke menu aplikasi
  ./start.sh uninstall    hapus aplikasi
  ./start.sh build        build bundle PyInstaller
EOF
    ;;
esac
