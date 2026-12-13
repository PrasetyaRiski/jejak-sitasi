"""Cross-platform path and runtime resolution for the Jejak Sitasi app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "jejak-sitasi"
APP_DISPLAY_NAME = "Jejak Sitasi"
APP_ID = "jejak-sitasi"
APP_VERSION = "1.1.0"

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"
IS_LINUX = not IS_WINDOWS and not IS_MACOS

FROZEN = bool(getattr(sys, "frozen", False))


def _xdg(env_var: str, fallback: str) -> Path:
    value = os.environ.get(env_var)
    if value:
        return Path(value).expanduser()
    return Path.home() / fallback


def data_dir() -> Path:
    """Writable location for citations_db.json etc."""
    if IS_WINDOWS:
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        target = base / APP_DISPLAY_NAME
    elif IS_MACOS:
        target = Path.home() / "Library" / "Application Support" / APP_DISPLAY_NAME
    else:
        target = _xdg("XDG_DATA_HOME", ".local/share") / APP_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target


def config_dir() -> Path:
    if IS_WINDOWS:
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        target = base / APP_DISPLAY_NAME
    elif IS_MACOS:
        target = Path.home() / "Library" / "Preferences" / APP_DISPLAY_NAME
    else:
        target = _xdg("XDG_CONFIG_HOME", ".config") / APP_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target


def settings_file() -> Path:
    return config_dir() / "settings.json"


def resource_root() -> Path:
    """Root that contains core-viewer/ and word-addin/ (works frozen or from source)."""
    if FROZEN:
        # PyInstaller --add-data puts everything under sys._MEIPASS
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent


def static_dir() -> Path:
    root = resource_root()
    for candidate in (root / "core-viewer" / "public", root / "public"):
        if candidate.is_dir():
            return candidate
    return root / "core-viewer" / "public"


def word_dir() -> Path:
    root = resource_root()
    for candidate in (root / "word-addin" / "src", root / "word"):
        if candidate.is_dir():
            return candidate
    return root / "word-addin" / "src"


def server_script() -> Path | None:
    root = resource_root()
    script = root / "core-viewer" / "server.py"
    return script if script.is_file() else None


def shared_dir() -> Path | None:
    """Folder holding citation_types.py (bundled as _shared when frozen)."""
    root = resource_root()
    for candidate in (root / "shared", root / "_shared"):
        if (candidate / "citation_types.py").is_file():
            return candidate
    return None


def ensure_import_paths() -> None:
    for path in (
        shared_dir(),
        resource_root() / "mendeley-bridge" / "src",
        resource_root() / "core-viewer",
    ):
        if path and path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))


def installed_launcher() -> Path | None:
    """Return the installed desktop launcher, if any."""
    if IS_WINDOWS:
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", Path.home())) / "JejakSitasi" / "jejak-sitasi.exe",
        ]
    elif IS_MACOS:
        candidates = [Path.home() / "Applications" / "Jejak Sitasi.app"]
    else:
        candidates = [
            Path.home() / ".local" / "bin" / "jejak-sitasi",
            Path("/usr/local/bin/jejak-sitasi"),
        ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def server_command(port: int, extra: list[str] | None = None) -> list[str]:
    """Command line that starts the app in server-only mode."""
    extra = extra or []
    launcher = installed_launcher()
    if launcher and launcher.is_file():
        return [str(launcher), "--server-only", "--port", str(port), *extra]
    if FROZEN:
        return [sys.executable, "--server-only", "--port", str(port), *extra]
    entry = Path(__file__).resolve().parent / "app.py"
    return [sys.executable, str(entry), "--server-only", "--port", str(port), *extra]


def viewer_url(host: str, port: int, cite_id: str | None = None) -> str:
    base = f"http://{host}:{port}/viewer"
    if cite_id:
        from urllib.parse import quote

        return f"{base}?citeId={quote(cite_id)}"
    return base
