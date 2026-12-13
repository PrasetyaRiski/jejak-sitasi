"""Cross-platform "start at login" integration.

Linux   : systemd --user unit (preferred) or a GNOME autostart .desktop entry.
Windows : HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run registry value.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

import platform_paths as paths

MODE_SYSTEMD = "systemd"
MODE_DESKTOP = "desktop"
MODE_WINDOWS = "windows-run-key"
MODE_NONE = "none"

UNIT_NAME = "jejak-sitasi.service"
REGISTRY_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REGISTRY_VALUE = "JejakSitasi"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)


def systemd_available() -> bool:
    if paths.IS_WINDOWS or paths.IS_MACOS:
        return False
    if shutil.which("systemctl") is None:
        return False
    code, out = _run(["systemctl", "--user", "is-system-running"], timeout=6)
    return code == 0 or "running" in out or "degraded" in out


def unit_path() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / UNIT_NAME


def desktop_entry_path() -> Path:
    return Path.home() / ".config" / "autostart" / "jejak-sitasi.desktop"


def supported_modes() -> list[str]:
    if paths.IS_WINDOWS:
        return [MODE_WINDOWS, MODE_NONE]
    modes = [MODE_NONE]
    if systemd_available():
        modes.insert(0, MODE_SYSTEMD)
    modes.insert(0, MODE_DESKTOP)
    return modes


def _exec_command(port: int) -> list[str]:
    return paths.server_command(port, extra=[])


# --------------------------------------------------------------------------- #
# systemd
# --------------------------------------------------------------------------- #
def _write_systemd_unit(port: int) -> Path:
    cmd = " ".join(shlex.quote(part) for part in _exec_command(port))
    content = f"""[Unit]
Description=Jejak Sitasi evidence verification server
Documentation=http://127.0.0.1:{port}/viewer
After=network.target

[Service]
Type=simple
ExecStart={cmd}
WorkingDirectory={shlex.quote(str(paths.data_dir()))}
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
"""
    target = unit_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def _enable_systemd(port: int) -> tuple[bool, str]:
    _write_systemd_unit(port)
    _run(["systemctl", "--user", "daemon-reload"])
    code, out = _run(["systemctl", "--user", "enable", "--now", UNIT_NAME])
    return code == 0, out.strip()


def _disable_systemd() -> tuple[bool, str]:
    code, out = _run(["systemctl", "--user", "disable", "--now", UNIT_NAME])
    try:
        unit_path().unlink(missing_ok=True)
    except OSError:
        pass
    _run(["systemctl", "--user", "daemon-reload"])
    return code == 0, out.strip()


def systemd_running() -> bool:
    if systemd_available() is False:
        return False
    code, _ = _run(["systemctl", "--user", "is-active", "--quiet", UNIT_NAME], timeout=6)
    return code == 0


# --------------------------------------------------------------------------- #
# GNOME / XDG autostart
# --------------------------------------------------------------------------- #
def _write_desktop_entry(port: int) -> Path:
    cmd = " ".join(shlex.quote(part) for part in _exec_command(port))
    content = f"""[Desktop Entry]
Type=Application
Name=Jejak Sitasi Server
Comment=Server verifikasi bukti sitasi (lokal)
Exec={cmd}
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
StartupNotify=false
"""
    target = desktop_entry_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def _enable_desktop(port: int) -> tuple[bool, str]:
    target = _write_desktop_entry(port)
    return True, f"Autostart ditulis ke {target}"


def _disable_desktop() -> tuple[bool, str]:
    try:
        desktop_entry_path().unlink(missing_ok=True)
        return True, "Autostart GNOME dihapus"
    except OSError as exc:
        return False, str(exc)


# --------------------------------------------------------------------------- #
# Windows registry
# --------------------------------------------------------------------------- #
def _enable_windows(port: int) -> tuple[bool, str]:
    try:
        import winreg
    except ImportError:
        return False, "winreg tidak tersedia"

    cmd = subprocess.list2cmdline(_exec_command(port))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, REGISTRY_VALUE, 0, winreg.REG_SZ, cmd)
        return True, "Ditambahkan ke startup Windows (HKCU\\Run)"
    except OSError as exc:
        return False, str(exc)


def _disable_windows() -> tuple[bool, str]:
    try:
        import winreg
    except ImportError:
        return False, "winreg tidak tersedia"

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, REGISTRY_VALUE)
        return True, "Dihapus dari startup Windows"
    except FileNotFoundError:
        return True, "Tidak ada entri startup"
    except OSError as exc:
        return False, str(exc)


def _windows_enabled() -> bool:
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
            winreg.QueryValueEx(key, REGISTRY_VALUE)
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #
def current_state() -> dict:
    if paths.IS_WINDOWS:
        enabled = _windows_enabled()
        return {"mode": MODE_WINDOWS if enabled else MODE_NONE, "enabled": enabled}

    state = {"mode": MODE_NONE, "enabled": False, "active": False}
    if unit_path().exists():
        state.update(mode=MODE_SYSTEMD, enabled=True, active=systemd_running())
    elif desktop_entry_path().exists():
        state.update(mode=MODE_DESKTOP, enabled=True)
    return state


def enable(mode: str, port: int) -> tuple[bool, str]:
    """Enable autostart, disabling any previously configured mechanism first."""
    disable()

    if mode == MODE_SYSTEMD:
        ok, message = _enable_systemd(port)
        if not ok:
            # fall back to a plain autostart entry so the toggle still works
            ok, message = _enable_desktop(port)
            message = f"systemd gagal ({message}); memakai autostart GNOME."
        return ok, message

    if mode == MODE_DESKTOP:
        return _enable_desktop(port)

    if mode == MODE_WINDOWS:
        return _enable_windows(port)

    return True, "Autostart dimatikan"


def disable() -> tuple[bool, str]:
    if paths.IS_WINDOWS:
        return _disable_windows()

    messages = []
    ok = True
    if unit_path().exists():
        result, out = _disable_systemd()
        ok = ok and result
        messages.append(out or "systemd dinonaktifkan")
    if desktop_entry_path().exists():
        result, out = _disable_desktop()
        ok = ok and result
        messages.append(out)
    return ok, "; ".join(messages) if messages else "Autostart sudah mati"
