"""Persisted desktop-app settings (port, idle timeout, autostart)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import platform_paths as paths


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8989
    idle_timeout: int = 0          # seconds, 0 = never
    autostart_mode: str = "none"
    theme: str = "system"          # system | dark | light
    start_server_on_launch: bool = True
    open_viewer_in_app: bool = True

    @classmethod
    def load(cls) -> "Settings":
        path = paths.settings_file()
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
        if not isinstance(data, dict):
            data = {}
        allowed = {field for field in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in allowed})

    def save(self) -> None:
        path = paths.settings_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
