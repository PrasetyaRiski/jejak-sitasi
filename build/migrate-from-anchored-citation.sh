#!/usr/bin/env bash
# Migrate data from the old "Anchored Citation" name to "Jejak Sitasi".
#
# Safe to run more than once: it never overwrites an existing Jejak Sitasi
# database. The old folders are left in place so you can roll back.
set -euo pipefail

OLD_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/anchored-citation"
NEW_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/jejak-sitasi"
OLD_CONF="${XDG_CONFIG_HOME:-$HOME/.config}/anchored-citation"
NEW_CONF="${XDG_CONFIG_HOME:-$HOME/.config}/jejak-sitasi"

copy_dir() {
  local src="$1" dst="$2" marker="$3"
  if [ ! -d "$src" ]; then
    echo "• Tidak ada: $src"
    return 0
  fi
  if [ -e "$dst/$marker" ]; then
    echo "• Dilewati (sudah ada): $dst/$marker"
    return 0
  fi
  mkdir -p "$dst"
  cp -a "$src/." "$dst/"
  echo "• Disalin: $src → $dst"
}

echo "🔄 Migrasi data Anchored Citation → Jejak Sitasi"
copy_dir "$OLD_DATA" "$NEW_DATA" "citations_db.json"
copy_dir "$OLD_CONF" "$NEW_CONF" "settings.json"

echo
echo "✅ Selesai."
echo "   Data baru : $NEW_DATA"
if [ -d "$OLD_DATA" ]; then
  echo "   Cadangan  : $OLD_DATA (boleh dihapus setelah verifikasi)"
fi
