#!/bin/bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OXT="$DIR/jejak-sitasi.oxt"

if [ ! -f "$OXT" ]; then
  echo "Menjalankan build_oxt.sh terlebih dahulu..."
  "$DIR/build_oxt.sh"
fi

# Copot ekstensi versi lama jika masih terpasang
if unopkg list 2>/dev/null | grep -q "org.anchoredcitation.writer"; then
  echo "Menghapus ekstensi versi lama (org.anchoredcitation.writer)..."
  unopkg remove org.anchoredcitation.writer >/dev/null 2>&1 || true
fi

echo "Memasang ekstensi ke LibreOffice menggunakan unopkg..."
unopkg add -f "$OXT"

echo "✅ Ekstensi Jejak Sitasi berhasil dipasang ke LibreOffice!"
echo "   Silakan buka atau restart LibreOffice Writer."
unopkg list | grep -A 2 -B 1 "org.jejaksitasi" || true
