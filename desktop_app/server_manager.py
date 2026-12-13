"""Server lifecycle management for the Jejak Sitasi desktop app.

The manager supports two modes:

* EMBEDDED  - the HTTP server runs inside the desktop app process (thread).
* EXTERNAL  - a server we did not start is already answering on the port
              (started by systemd, the CLI, or another app instance).
"""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path  # noqa: F401  (used in type hints)
from typing import Optional

from PySide6.QtCore import QObject, Signal

import platform_paths as paths

STATE_STOPPED = "stopped"
STATE_STARTING = "starting"
STATE_RUNNING = "running"
STATE_EXTERNAL = "external"
STATE_STOPPING = "stopping"
STATE_ERROR = "error"


def probe(host: str, port: int, timeout: float = 1.2) -> Optional[dict]:
    """Return the /api/health payload when an Jejak Sitasi server answers."""
    url = f"http://{host}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            if response.status != 200:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            if isinstance(payload, dict) and payload.get("service") == "jejak-sitasi":
                return payload
    except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
        return None
    return None


class ServerManager(QObject):
    stateChanged = Signal(str)       # one of the STATE_* constants
    logLine = Signal(str)
    focusViewerRequested = Signal(str)

    def __init__(self, host: str = "127.0.0.1", port: int = 8989, idle_timeout: int = 0,
                 parent=None):
        super().__init__(parent)
        self.host = host
        self.port = port
        self.idle_timeout = idle_timeout
        self.state = STATE_STOPPED
        self.detail = ""
        self._httpd = None
        self._thread = None
        self._module = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ info
    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def is_embedded(self) -> bool:
        return self._httpd is not None

    def _set_state(self, state: str, detail: str = "") -> None:
        # The 4-second health tick calls refresh() constantly; emitting on every
        # call would re-run the UI handlers (including network probes) each time.
        changed = state != self.state or detail != self.detail
        self.state = state
        self.detail = detail
        if changed:
            self.stateChanged.emit(state)

    # --------------------------------------------------------------- loading
    def _load_server_module(self):
        if self._module is not None:
            self._module.CONFIG["focus_callback"] = self.focusViewerRequested.emit
            return self._module

        # Preferred path: a statically importable module. This is what PyInstaller
        # analyses, so every stdlib dependency ends up in the bundle.
        try:
            import server as ac_server  # noqa: PLC0415  (by design, lazy)

            ac_server.CONFIG["focus_callback"] = self.focusViewerRequested.emit
            self._module = ac_server
            return ac_server
        except ImportError:
            pass

        script = paths.server_script()
        if script is None:
            raise FileNotFoundError("core-viewer/server.py tidak ditemukan di bundle aplikasi.")

        spec = importlib.util.spec_from_file_location("ac_server", str(script))
        if spec is None or spec.loader is None:
            raise ImportError(f"Tidak bisa memuat server dari {script}")
        module = importlib.util.module_from_spec(spec)
        sys.modules["ac_server"] = module
        spec.loader.exec_module(module)
        module.CONFIG["focus_callback"] = self.focusViewerRequested.emit
        self._module = module
        return module

    # ---------------------------------------------------------------- control
    def refresh(self) -> str:
        """Cheap state probe, returns the current state."""
        if self.is_embedded:
            self._set_state(STATE_RUNNING, "Server berjalan di dalam aplikasi")
            return self.state
        payload = probe(self.host, self.port)
        if payload:
            self._set_state(
                STATE_EXTERNAL,
                f"Terhubung ke server eksternal (pid {payload.get('pid', '?')})",
            )
        elif self.state in (STATE_RUNNING, STATE_EXTERNAL):
            self._set_state(STATE_STOPPED, "Server tidak merespons")
        return self.state

    def start(self) -> bool:
        if self.is_embedded:
            return True

        self._set_state(STATE_STARTING, "Memeriksa server yang sudah berjalan...")
        payload = probe(self.host, self.port)
        if payload:
            pid = payload.get("pid", "?")
            self._set_state(
                STATE_EXTERNAL,
                f"Memakai server yang sudah berjalan (pid {pid})",
            )
            self.logLine.emit(
                f"[app] Server sudah berjalan di luar aplikasi (pid {pid}). "
                "Tombol Hentikan/Restart mengendalikan server itu."
            )
            return True

        try:
            module = self._load_server_module()
        except Exception as exc:  # noqa: BLE001
            self._set_state(STATE_ERROR, f"Gagal memuat server: {exc}")
            return False

        module.set_log_sink(lambda line: self.logLine.emit(line))

        try:
            httpd, thread = module.start_embedded(
                host=self.host,
                port=self.port,
                data_dir=paths.data_dir(),
                static_dir=paths.static_dir(),
                word_dir=paths.word_dir(),
                idle_timeout=self.idle_timeout,
            )
        except OSError as exc:
            self._set_state(
                STATE_ERROR,
                f"Port {self.port} tidak bisa dipakai: {exc}. "
                "Hentikan proses lain atau ubah port di Pengaturan.",
            )
            return False
        except Exception as exc:  # noqa: BLE001
            self._set_state(STATE_ERROR, f"Server gagal dijalankan: {exc}")
            return False

        self._httpd = httpd
        self._thread = thread

        for _ in range(40):  # wait up to ~2s for the socket to accept
            if probe(self.host, self.port, timeout=0.35):
                self._set_state(STATE_RUNNING, "Server berjalan di dalam aplikasi")
                return True
            time.sleep(0.05)

        self._set_state(STATE_ERROR, "Server tidak merespons setelah dijalankan.")
        return False

    def stop(self) -> None:
        if self._httpd is None:
            if self.state == STATE_EXTERNAL:
                self._stop_external()
                return

            self._set_state(STATE_STOPPED, "Server sudah berhenti")
            return

        with self._lock:
            httpd = self._httpd
            self._httpd = None
            self._thread = None

        self._set_state(STATE_STOPPED, "Menghentikan server...")
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:  # noqa: BLE001
            pass
        self.logLine.emit("[app] Server dihentikan.")
        self._set_state(STATE_STOPPED, "Server berhenti")

    def restart(self) -> bool:
        # Restart must also replace a server this app did not start, otherwise
        # the button reports success while the old process keeps serving.
        if self.is_embedded or self.state == STATE_EXTERNAL:
            self.stop()
            time.sleep(0.2)
        return self.start()

    # ------------------------------------------------------------ external
    def _stop_external(self) -> None:
        """Ask a server started outside the app (systemd/CLI) to shut down."""
        self.logLine.emit("[app] Meminta server eksternal berhenti…")
        request = urllib.request.Request(
            f"{self.base_url}/api/shutdown",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                response.read()
        except (urllib.error.URLError, OSError) as exc:
            self.logLine.emit(f"[app] Server tidak menerima permintaan berhenti: {exc}")

        deadline = time.time() + 6
        while time.time() < deadline:
            if probe(self.host, self.port, timeout=0.3) is None:
                self.logLine.emit("[app] Server eksternal berhenti.")
                self._set_state(STATE_STOPPED, "Server eksternal dihentikan")
                return
            time.sleep(0.15)

        self.logLine.emit("[app] Server eksternal masih merespons setelah 6 detik.")
        self._set_state(
            STATE_ERROR,
            "Server eksternal tidak mau berhenti (versi lama tanpa /api/shutdown?).",
        )

    def shutdown(self) -> None:
        """Called on application exit."""
        if self.is_embedded:
            self.stop()
