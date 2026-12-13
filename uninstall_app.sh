#!/usr/bin/env bash
# Remove the Jejak Sitasi desktop app (keeps your citation data).
set -uo pipefail

LAUNCHER="$HOME/.local/bin/jejak-sitasi"
DESKTOP="$HOME/.local/share/applications/jejak-sitasi.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/jejak-sitasi.svg"
AUTOSTART_UNIT="$HOME/.config/systemd/user/jejak-sitasi.service"
AUTOSTART_DESKTOP="$HOME/.config/autostart/jejak-sitasi.desktop"

echo "🧹 Menghapus aplikasi Jejak Sitasi…"

if [ -f "$AUTOSTART_UNIT" ]; then
  systemctl --user disable --now jejak-sitasi.service >/dev/null 2>&1 || true
  rm -f "$AUTOSTART_UNIT"
  systemctl --user daemon-reload >/dev/null 2>&1 || true
  echo "  • Autostart systemd dihapus"
fi

rm -f "$AUTOSTART_DESKTOP" && echo "  • Autostart desktop dihapus"
rm -f "$LAUNCHER" && echo "  • Launcher dihapus"
rm -f "$DESKTOP" && echo "  • Menu aplikasi dihapus"
rm -f "$ICON" && echo "  • Ikon dihapus"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true

echo
echo "✅ Selesai. Data rujukan tetap tersimpan di:"
echo "   ${XDG_DATA_HOME:-$HOME/.local/share}/jejak-sitasi/citations_db.json"
echo
echo "   Hapus manual folder tersebut bila ingin menghapus seluruh data."
