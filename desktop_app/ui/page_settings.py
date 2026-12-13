"""Pengaturan: port, idle timeout, autostart, folders."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import autostart
import platform_paths as paths
import server_manager as sm
from ui.widgets import Card, button


class SettingsPage(QWidget):
    settingsApplied = Signal(object)  # Settings

    def __init__(self, manager: sm.ServerManager, settings, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(28, 22, 28, 24)
        root.setSpacing(16)

        title = QLabel("Pengaturan")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        # server card ------------------------------------------------------
        server_card = Card("Server")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(12)

        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(settings.port)
        self.port.setFixedWidth(140)
        form.addRow("Port lokal", self.port)

        self.idle = QSpinBox()
        self.idle.setRange(0, 86400)
        self.idle.setSingleStep(300)
        self.idle.setSuffix(" detik")
        self.idle.setSpecialValueText("Nonaktif")
        self.idle.setValue(settings.idle_timeout)
        self.idle.setFixedWidth(200)
        form.addRow("Mati otomatis saat idle", self.idle)

        self.start_on_launch = QComboBox()
        self.start_on_launch.addItem("Ya — nyalakan server saat aplikasi dibuka", True)
        self.start_on_launch.addItem("Tidak — nyalakan manual", False)
        self.start_on_launch.setCurrentIndex(0 if settings.start_server_on_launch else 1)
        self.start_on_launch.setMaximumWidth(360)
        form.addRow("Saat aplikasi dibuka", self.start_on_launch)

        server_card.body.addLayout(form)
        root.addWidget(server_card)

        # appearance card --------------------------------------------------
        theme_card = Card("Tampilan")
        theme_form = QFormLayout()
        theme_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        theme_form.setHorizontalSpacing(24)
        theme_form.setVerticalSpacing(12)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Mengikuti Sistem", "system")
        self.theme_combo.addItem("Kertas (Terang)", "light")
        self.theme_combo.addItem("Tinta (Gelap)", "dark")
        self._select_theme(settings.theme)
        self.theme_combo.setFixedWidth(220)
        theme_form.addRow("Tema warna", self.theme_combo)

        theme_card.body.addLayout(theme_form)
        root.addWidget(theme_card)

        # autostart card ---------------------------------------------------
        boot_card = Card("Jalankan otomatis saat login")
        self.autostart_combo = QComboBox()
        labels = {
            autostart.MODE_SYSTEMD: "systemd (disarankan, auto-restart)",
            autostart.MODE_DESKTOP: "Autostart sesi desktop (GNOME)",
            autostart.MODE_WINDOWS: "Startup Windows (HKCU Run)",
            autostart.MODE_NONE: "Nonaktif",
        }
        for mode in autostart.supported_modes():
            self.autostart_combo.addItem(labels.get(mode, mode), mode)
        self._select_mode(settings.autostart_mode)
        self.autostart_combo.setMaximumWidth(380)

        boot_row = QHBoxLayout()
        boot_row.addWidget(self.autostart_combo)
        self.btn_autostart = button("Terapkan")
        boot_row.addWidget(self.btn_autostart)
        boot_row.addStretch(1)
        boot_card.body.addLayout(boot_row)

        self.autostart_hint = QLabel("")
        self.autostart_hint.setObjectName("Muted")
        self.autostart_hint.setWordWrap(True)
        boot_card.body.addWidget(self.autostart_hint)
        root.addWidget(boot_card)

        # paths card -------------------------------------------------------
        paths_card = Card("Lokasi data")
        self.data_dir = QLineEdit(str(paths.data_dir()))
        self.data_dir.setReadOnly(True)
        self.data_dir.setMaximumWidth(580)
        row = QHBoxLayout()
        row.addWidget(self.data_dir, 1)
        btn_open = button("Buka folder")
        btn_open.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_dir())))
        )
        row.addWidget(btn_open)
        row.addStretch(1)
        paths_card.body.addLayout(row)
        root.addWidget(paths_card)

        # about card -------------------------------------------------------
        about_card = Card("Tentang Aplikasi & Pengembang")
        about_row = QHBoxLayout()
        about_lbl = QLabel(
            "Jejak Sitasi v1.1.0 • Dikembangkan oleh Prasetya Riski Wa'afan (Universitas Muhammadiyah Ponorogo)"
        )
        about_lbl.setObjectName("Muted")
        about_lbl.setWordWrap(True)
        about_btn = button("Detail Pengembang")
        about_btn.clicked.connect(self._open_about)
        about_row.addWidget(about_lbl, 1)
        about_row.addWidget(about_btn)
        about_card.body.addLayout(about_row)
        root.addWidget(about_card)

        # apply ------------------------------------------------------------
        actions = QHBoxLayout()
        self.btn_apply = button("Simpan pengaturan", "Primary")
        actions.addWidget(self.btn_apply)
        actions.addStretch(1)
        root.addLayout(actions)

        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)

        scroll.setWidget(container)
        page_layout.addWidget(scroll)

        self.btn_apply.clicked.connect(self._apply)
        self.btn_autostart.clicked.connect(self._apply_autostart)
        self._refresh_autostart_state()

    # ------------------------------------------------------------------ utils
    def _select_theme(self, theme: str) -> None:
        index = self.theme_combo.findData(theme)
        self.theme_combo.setCurrentIndex(index if index >= 0 else 0)

    def _open_about(self) -> None:
        from ui.dialog_about import AboutDialog

        if not hasattr(self, "_about_dialog") or self._about_dialog is None:
            self._about_dialog = AboutDialog(self.window())
        self._about_dialog.show()
        self._about_dialog.raise_()
        self._about_dialog.activateWindow()

    def _select_mode(self, mode: str) -> None:
        index = self.autostart_combo.findData(mode)
        self.autostart_combo.setCurrentIndex(index if index >= 0 else 0)

    def _refresh_autostart_state(self) -> None:
        state = autostart.current_state()
        self._select_mode(state.get("mode", autostart.MODE_NONE))
        if state.get("enabled"):
            extra = " · sedang aktif" if state.get("active") else ""
            self.autostart_hint.setText(f"Autostart aktif via {state.get('mode')}{extra}.")
        else:
            self.autostart_hint.setText("Autostart belum aktif.")

    def _apply(self) -> None:
        previous_port = self.settings.port
        previous_theme = self.settings.theme
        self.settings.port = self.port.value()
        self.settings.idle_timeout = self.idle.value()
        self.settings.start_server_on_launch = bool(self.start_on_launch.currentData())
        self.settings.theme = str(self.theme_combo.currentData() or "system")
        self.settings.save()
        notes = []
        if self.settings.port != previous_port:
            notes.append("server dipindahkan ke port baru")
        if self.settings.theme != previous_theme:
            notes.append("tema tampilan diperbarui")
        note = (" (" + ", ".join(notes) + ")") if notes else ""
        self.status.setText(
            f"✓ Disimpan. Port {self.settings.port}; idle timeout "
            f"{self.settings.idle_timeout or 'nonaktif'}.{note}"
        )
        self.settingsApplied.emit(self.settings)

    def _apply_autostart(self) -> None:
        mode = self.autostart_combo.currentData()
        # Always use the saved port so the autostart entry matches the server
        # the app actually starts (the spinbox may hold an unsaved value).
        port = self.settings.port
        if mode == autostart.MODE_NONE:
            ok, message = autostart.disable()
        else:
            ok, message = autostart.enable(mode, port)
        self.settings.autostart_mode = mode
        self.settings.save()
        self.status.setText(("✓ " if ok else "⚠ ") + message)
        self._refresh_autostart_state()
