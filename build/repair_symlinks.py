#!/usr/bin/env python3
"""Perbaiki symlink NTFS yang tampil sebagai file biasa (format "IntxLNK").

ntfs-3g menyimpan symlink sebagai file berisi:

    b"IntxLNK\\x01" + path target (UTF-16LE)

File seperti itu hanya ditafsirkan sebagai symlink bila partisi di-mount
dengan opsi `symlinks`. Pada mount biasa (udisks/automount) file tersebut
terbaca sebagai file biasa, sehingga executable seperti
``.venv/bin/python`` gagal dijalankan dengan "Exec format error" dan Qt
library di ``dist/`` tidak bisa di-dlopen.

Skrip ini memindai folder proyek, mengganti setiap pseudo-symlink dengan
symlink asli (atau salinan file kecil sebagai fallback bila symlink tidak
bisa ditafsirkan), lalu memastikan ``.venv/bin/python`` benar-benar bisa
dijalankan. Aman dijalankan berulang kali (idempotent) dan tidak menyentuh
berkas di luar folder proyek.

Pemakaian:
    repair_symlinks.py [--dry-run] [--full] [PROJECT_DIR]

Keluar dengan kode 0 selalu, agar launcher tidak ikut gagal; masalah yang
tersisa dilaporkan ke stdout/stderr.
"""

from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
import sys

MAGIC = b"IntxLNK\x01"
MAX_COPY_SIZE = 32 * 1024 * 1024  # fallback salin hanya untuk berkas kecil
VENV_PYTHON_NAMES = ("python3.14", "python3", "python")
SKIP_DIRS = {".git", "__pycache__", "node_modules"}

# Batas waktu lock agar dua peluncuran bersamaan tidak saling menimpa.
LOCK_TIMEOUT_STEPS = 40  # 40 x 0.25 s = 10 s


def decode_target(path: str) -> str | None:
    """Kembalikan path target bila ``path`` adalah pseudo-symlink IntxLNK."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    if not data.startswith(MAGIC):
        return None
    try:
        target = data[len(MAGIC):].decode("utf-16-le").rstrip("\x00")
    except UnicodeDecodeError:
        return None
    return target or None


def reads_as_symlink(path: str) -> bool:
    return os.path.islink(path)


def resolve(base: str, target: str) -> str:
    return target if os.path.isabs(target) else os.path.normpath(os.path.join(base, target))


def replace_with_symlink(path: str, target: str) -> bool:
    """Ganti ``path`` dengan symlink; True bila hasilnya benar-benar symlink."""
    try:
        os.unlink(path)
        os.symlink(target, path)
    except OSError:
        return False
    return os.path.islink(path)


def replace_with_copy(path: str, source: str) -> bool:
    try:
        size = os.path.getsize(source)
        if size > MAX_COPY_SIZE:
            return False
        os.unlink(path)
        shutil.copy2(source, path)
        os.chmod(path, 0o755)
    except OSError:
        return False
    return not os.path.islink(path) and os.path.exists(path)


def repair_file(path: str) -> tuple[str, str] | str:
    """Perbaiki satu pseudo-symlink.

    Mengembalikan tuple (mode, target) untuk berhasil, ``"skip"`` bila target
    hilang, atau pesan error.
    """
    target = decode_target(path)
    if target is None:
        return "skip"
    full = resolve(os.path.dirname(path), target)
    if not os.path.exists(full):
        return f"target hilang: {path} -> {target}"

    if replace_with_symlink(path, target):
        return ("symlink", target)
    if not os.path.isdir(full) and replace_with_copy(path, full):
        return ("copy", target)
    return f"gagal diperbaiki: {path} -> {target}"


def iter_candidates(root: str):
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = os.scandir(current)
        except OSError:
            continue
        with entries:
            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in SKIP_DIRS:
                            stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if entry.stat(follow_symlinks=False).st_size > 4096:
                        # Pseudo-symlink selalu kecil (magic + path UTF-16LE).
                        continue
                except OSError:
                    continue
                yield entry.path


def scan(root: str, dry_run: bool) -> list[str]:
    messages: list[str] = []
    for path in iter_candidates(root):
        rel = os.path.relpath(path, root)
        if dry_run:
            if decode_target(path) is not None:
                messages.append(f"akan diperbaiki: {rel}")
            continue
        result = repair_file(path)
        if result == "skip":
            continue
        if isinstance(result, tuple):
            mode, target = result
            messages.append(f"diperbaiki ({mode}): {rel} -> {target}")
        else:
            messages.append(result)
    return messages


def python_runs(executable: str) -> bool:
    try:
        completed = subprocess.run(
            [executable, "-c", "import sys"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def venv_python_candidates(project_dir: str) -> list[str]:
    bin_dir = os.path.join(project_dir, ".venv", "bin")
    return [
        os.path.join(bin_dir, name)
        for name in VENV_PYTHON_NAMES
        if os.path.exists(os.path.join(bin_dir, name))
    ]


def find_working_python(project_dir: str) -> str | None:
    return next((p for p in venv_python_candidates(project_dir) if python_runs(p)), None)


def needs_full_scan(project_dir: str) -> bool:
    """Cek murah: apakah ada tanda pseudo-symlink yang perlu diperbaiki.

    Scan penuh hanya dijalankan bila canary bermasalah, supaya peluncuran
    normal tidak membayar biaya menelusuri seluruh proyek.
    """
    candidates = venv_python_candidates(project_dir)
    if any(not python_runs(path) for path in candidates):
        return True
    dist_canary = os.path.join(
        project_dir, "dist", "jejak-sitasi", "_internal", "libQt6Core.so.6"
    )
    if os.path.exists(dist_canary) and not os.path.islink(dist_canary):
        return True
    return False


def ensure_venv_python(project_dir: str) -> list[str]:
    """Pastikan .venv/bin/python* benar-benar executable."""
    bin_dir = os.path.join(project_dir, ".venv", "bin")
    if not os.path.isdir(bin_dir):
        return []

    existing = venv_python_candidates(project_dir)
    working = find_working_python(project_dir)
    if working is None:
        if not existing:
            return []
        return [f"PERINGATAN: tidak ada Python .venv yang bisa dijalankan di {bin_dir}"]

    messages: list[str] = []
    for path in existing:
        if path == working or python_runs(path):
            continue
        try:
            shutil.copy2(working, path)
        except OSError as exc:
            messages.append(f"gagal menyalin {path}: {exc}")
            continue
        messages.append(f"diperbaiki (salin python): {os.path.relpath(path, project_dir)}")
    return messages


def acquire_lock(state_dir: str):
    os.makedirs(state_dir, exist_ok=True)
    lock_path = os.path.join(state_dir, "repair.lock")
    handle = open(lock_path, "w")
    for _ in range(LOCK_TIMEOUT_STEPS):
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            import time

            time.sleep(0.25)
    handle.close()
    return None


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in argv[1:]
    full_scan = "--full" in argv[1:]

    if args:
        project_dir = os.path.abspath(args[0])
    else:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if not os.path.isdir(project_dir):
        print(f"direktori proyek tidak ditemukan: {project_dir}", file=sys.stderr)
        return 0

    state_dir = os.environ.get(
        "XDG_STATE_HOME", os.path.join(os.path.expanduser("~"), ".local", "state")
    )
    state_dir = os.path.join(state_dir, "jejak-sitasi")

    lock = None if dry_run else acquire_lock(state_dir)
    if lock is None and not dry_run:
        # Proses lain sedang memperbaiki; biarkan launcher lanjut.
        return 0

    messages: list[str] = []
    if full_scan or dry_run or needs_full_scan(project_dir):
        messages.extend(scan(project_dir, dry_run))
    if not dry_run:
        messages.extend(ensure_venv_python(project_dir))

    for message in messages:
        print(message)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(0)
