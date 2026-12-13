"""Beranda: server status and quick actions."""

from __future__ import annotations

import webbrowser

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

import platform_paths as paths
import server_manager as sm
from ui.widgets import Card, StatusPill, button


class HomePage(QWidget):
    def __init__(self, manager: sm.ServerManager, settings, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        title = QLabel("Beranda")
        title.setObjectName("PageTitle")
        self.pill = StatusPill()
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.pill)
        root.addLayout(header)

        # status card ------------------------------------------------------
        status_card = Card("Status Server")
        self.status_detail = QLabel("Memeriksa status…")
        self.status_detail.setObjectName("Muted")
        self.status_detail.setWordWrap(True)
        status_card.add(self.status_detail)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(14)
        from ui.widgets import Stat

        self.stat_port = Stat("Port", str(settings.port))
        self.stat_count = Stat("Rujukan", "-")
        self.stat_version = Stat("Versi server", "-")
        self.stat_pid = Stat("PID", "-")
        for column, stat in enumerate(
            (self.stat_port, self.stat_count, self.stat_version, self.stat_pid)
        ):
            grid.addWidget(stat, 0, column)
        status_card.body.addLayout(grid)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.btn_start = button("Mulai", "Primary")
        self.btn_stop = button("Hentikan")
        self.btn_restart = button("Restart")
        self.btn_viewer = button("Buka Viewer")
        self.btn_copy = button("Salin URL")
        self.btn_start.setToolTip(
            "Jalankan server dari aplikasi ini. Bila port sedang dipakai server "
            "lain (systemd/CLI), server itu dihentikan lalu diganti."
        )
        self.btn_stop.setToolTip(
            "Hentikan server, termasuk server yang dijalankan systemd atau CLI."
        )
        self.btn_restart.setToolTip("Hentikan lalu jalankan ulang server.")
        for btn in (self.btn_start, self.btn_stop, self.btn_restart):
            buttons.addWidget(btn)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_viewer)
        buttons.addWidget(self.btn_copy)
        status_card.body.addLayout(buttons)
        root.addWidget(status_card)

        # log card ---------------------------------------------------------
        log_card = Card("Log Server")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(180)
        self.log.setPlaceholderText("Belum ada aktivitas.")
        log_card.body.addWidget(self.log)
        root.addWidget(log_card, 1)

        self.btn_start.clicked.connect(self._start)
        self.btn_stop.clicked.connect(self._stop)
        self.btn_restart.clicked.connect(self._restart)
        self.btn_viewer.clicked.connect(self._open_viewer)
        self.btn_copy.clicked.connect(self._copy_url)

        self.manager.stateChanged.connect(self._on_state)
        self.manager.logLine.connect(self.append_log)
        self._last_state_log = None

        self.timer = QTimer(self)
        self.timer.setInterval(8000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

        self._refresh_buttons()
        QTimer.singleShot(300, self._tick)

    # ------------------------------------------------------------------ lifecycle
    def showEvent(self, event):
        super().showEvent(event)
        self._tick()
        if not self.timer.isActive():
            self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    # ------------------------------------------------------------------ helpers
    def append_log(self, line: str) -> None:
        self.log.appendPlainText(line)
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _open_viewer(self) -> None:
        win = self.window()
        if win and hasattr(win, "_show_in_viewer"):
            win._show_in_viewer(None)
        else:
            webbrowser.open(paths.viewer_url(self.settings.host, self.settings.port))

    def _copy_url(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(
            paths.viewer_url(self.settings.host, self.settings.port)
        )
        self.append_log("[app] URL viewer disalin ke clipboard.")

    def _start(self) -> None:
        if self.manager.state == sm.STATE_EXTERNAL:
            # "Mulai" must do something: take the port over from the outside
            # server (systemd/CLI/autostart) instead of silently re-adopting it.
            self.append_log("[app] Mengambil alih server eksternal…")
            self.manager.stop()
            if self.manager.state == sm.STATE_ERROR:
                self.append_log(f"[app] {self.manager.detail}")
                self._tick()
                return
        self.append_log("[app] Menjalankan server…")
        if not self.manager.start():
            self.append_log(f"[app] Gagal: {self.manager.detail}")
        self._tick()

    def _stop(self) -> None:
        self.append_log("[app] Menghentikan server…")
        self.manager.stop()
        self._tick()

    def _restart(self) -> None:
        self.append_log("[app] Me-restart server…")
        self.manager.restart()
        self._tick()

    def _tick(self) -> None:
        self.manager.refresh()
        self._refresh_buttons()
        self._refresh_stats()

    def _refresh_stats(self) -> None:
        self.stat_port.set_value(str(self.settings.port))
        payload = None
        if self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL):
            payload = sm.probe(self.settings.host, self.settings.port, timeout=0.6)
        if payload:
            self.stat_count.set_value(str(payload.get("citationsCount", "-")))
            self.stat_version.set_value(str(payload.get("version", "-")))
            self.stat_pid.set_value(str(payload.get("pid", "-")))
        else:
            self.stat_count.set_value("-")
            self.stat_version.set_value("-")
            self.stat_pid.set_value("-")

    def _refresh_buttons(self) -> None:
        state = self.manager.state
        busy = state in (sm.STATE_STARTING, sm.STATE_STOPPING)
        self.btn_start.setEnabled(
            state in (sm.STATE_STOPPED, sm.STATE_ERROR, sm.STATE_EXTERNAL)
        )
        self.btn_stop.setEnabled(state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL))
        self.btn_restart.setEnabled(not busy)
        self.btn_viewer.setEnabled(state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL))

    def _on_state(self, state: str) -> None:
        from ui.theme import colors_for

        palette = colors_for(self.settings.theme)
        colors = {
            "running": (palette["ok"], "Server berjalan (embedded)"),
            "external": (palette["warn"], "Server eksternal terhubung"),
            "starting": (palette["warn"], "Menyalakan server…"),
            "stopped": (palette["muted"], "Server berhenti"),
            "error": (palette["err"], "Terjadi kesalahan"),
        }
        color, label = colors.get(state, (palette["muted"], state))
        self.pill.set(label, color)
        self.status_detail.setText(self.manager.detail or "—")
        self._refresh_buttons()
        key = (state, self.manager.detail)
        if key != self._last_state_log:
            self._last_state_log = key
            suffix = f" — {self.manager.detail}" if self.manager.detail else ""
            self.append_log(f"[app] {label}{suffix}")
        if state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL):
            self._refresh_stats()
