#!/usr/bin/env bash
# Install the Linux launcher, menu entry, and icon into the user's home.
#
# The generated launcher mounts the project partition on demand, so autostart
# and "click the icon" keep working after a reboot without /etc/fstab (no root).
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
LAUNCHER="$BIN_DIR/jejak-sitasi"

# Which partition holds the project? Empty when it lives on the home filesystem.
SOURCE="$(findmnt -no SOURCE -T "$PROJECT_DIR" 2>/dev/null || true)"
PARTITION_UUID=""
if [ -n "$SOURCE" ] && [ -b "$SOURCE" ]; then
  PARTITION_UUID="$(lsblk -no UUID "$SOURCE" 2>/dev/null | head -1 || true)"
fi

mkdir -p "$BIN_DIR" "$APP_DIR" "$ICON_DIR"

cat > "$LAUNCHER" <<LAUNCHER_EOF
#!/usr/bin/env bash
# Dibuat otomatis oleh build/install-linux.sh - jangan diedit manual.
set -u

PROJECT_DIR="$PROJECT_DIR"
PARTITION_UUID="$PARTITION_UUID"
WAIT_STEPS=40   # 40 x 0.25 s = 10 s

ensure_project() {
  [ -d "\$PROJECT_DIR" ] && return 0
  [ -n "\$PARTITION_UUID" ] || return 1
  command -v udisksctl >/dev/null 2>&1 || return 1
  udisksctl mount --no-user-interaction -b "/dev/disk/by-uuid/\$PARTITION_UUID" >/dev/null 2>&1 || true
  local step=0
  while [ "\$step" -lt "\$WAIT_STEPS" ]; do
    [ -d "\$PROJECT_DIR" ] && return 0
    sleep 0.25
    step=\$((step + 1))
  done
  return 1
}

if ! ensure_project; then
  STATE_DIR="\${XDG_STATE_HOME:-\$HOME/.local/state}/jejak-sitasi"
  mkdir -p "\$STATE_DIR" 2>/dev/null || true
  {
    date '+%Y-%m-%d %H:%M:%S'
    echo "gagal: \$PROJECT_DIR tidak ada; partisi UUID=\${PARTITION_UUID:-?} tidak bisa di-mount"
    echo "--- mount yang aktif ---"
    findmnt -rno SOURCE,TARGET 2>/dev/null || true
  } >> "\$STATE_DIR/launcher.log" 2>/dev/null || true
  {
    echo "Jejak Sitasi: folder program tidak ditemukan."
    echo "Partisi penyimpanan belum ter-mount. Buka file manager, mount partisi tersebut, lalu jalankan lagi."
    echo "Log: \$STATE_DIR/launcher.log"
  } >&2
  exit 1
fi

STATE_DIR="\${XDG_STATE_HOME:-\$HOME/.local/state}/jejak-sitasi"
mkdir -p "\$STATE_DIR" 2>/dev/null || true

# Pulihkan symlink NTFS (pseudo-symlink "IntxLNK") yang tampil sebagai file
# biasa, mis. .venv/bin/python yang memicu "Exec format error".
REPAIR_PY=/usr/bin/python3
[ -x "\$REPAIR_PY" ] || REPAIR_PY="\$(command -v python3 2>/dev/null || true)"
if [ -n "\$REPAIR_PY" ] && [ -f "\$PROJECT_DIR/build/repair_symlinks.py" ]; then
  repair_out="\$("\$REPAIR_PY" "\$PROJECT_DIR/build/repair_symlinks.py" "\$PROJECT_DIR" 2>&1 || true)"
  if [ -n "\$repair_out" ]; then
    {
      echo "[\$(date '+%Y-%m-%d %H:%M:%S')]"
      printf '%s\\n' "\$repair_out"
    } >> "\$STATE_DIR/repair.log" 2>/dev/null || true
  fi
fi

if ! "\$PROJECT_DIR/.venv/bin/python" -c 'import sys' >/dev/null 2>&1; then
  msg="Jejak Sitasi: lingkungan Python (.venv) rusak dan gagal diperbaiki otomatis."
  {
    date '+%Y-%m-%d %H:%M:%S'
    echo "\$msg"
    ls -la "\$PROJECT_DIR/.venv/bin" 2>/dev/null || true
  } >> "\$STATE_DIR/launcher.log" 2>/dev/null || true
  command -v notify-send >/dev/null 2>&1 && notify-send "Jejak Sitasi" "\$msg" || true
  echo "\$msg" >&2
  echo "Log: \$STATE_DIR/launcher.log" >&2
  exit 1
fi

exec "\$PROJECT_DIR/.venv/bin/python" "\$PROJECT_DIR/desktop_app/app.py" "\$@"
LAUNCHER_EOF
chmod +x "$LAUNCHER"

cat > "$APP_DIR/jejak-sitasi.desktop" <<DESKTOP_EOF
[Desktop Entry]
Type=Application
Name=Jejak Sitasi
GenericName=Evidence Citation Verifier
Comment=Verifikasi bukti sitasi ke halaman dan kalimat PDF jurnal
Exec=$LAUNCHER
Icon=jejak-sitasi
Terminal=false
Categories=Office;
Keywords=citation;reference;pdf;mendeley;research;
StartupNotify=true
StartupWMClass=jejak-sitasi
DESKTOP_EOF

ln -sf "$APP_DIR/jejak-sitasi.desktop" "$APP_DIR/org.jejaksitasi.ControlCenter.desktop"

# Install all standard icon resolutions for GNOME Shell, Dash, and Alt-Tab
for size in 16 24 32 48 64 128 256; do
  size_dir="$HOME/.local/share/icons/hicolor/${size}x${size}/apps"
  mkdir -p "$size_dir"
  if [ -f "$PROJECT_DIR/desktop_app/assets/icon-${size}.png" ]; then
    cp -f "$PROJECT_DIR/desktop_app/assets/icon-${size}.png" "$size_dir/jejak-sitasi.png"
  fi
done

if [ -f "$PROJECT_DIR/desktop_app/assets/icon.svg" ]; then
  cp -f "$PROJECT_DIR/desktop_app/assets/icon.svg" "$ICON_DIR/jejak-sitasi.svg"
fi

command -v gtk-update-icon-cache >/dev/null 2>&1 && \
  gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

command -v update-desktop-database >/dev/null 2>&1 && \
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true

touch "$APP_DIR/jejak-sitasi.desktop"

echo "✅ Launcher : $LAUNCHER"
if [ -n "$PARTITION_UUID" ]; then
  echo "   Partisi  : UUID $PARTITION_UUID (di-mount otomatis saat dibutuhkan)"
else
  echo "   Partisi  : tidak perlu (proyek ada di filesystem home)"
fi
echo "   Menu     : $APP_DIR/jejak-sitasi.desktop"
