"""Main window: sidebar navigation + stacked pages."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import platform_paths as paths
import server_manager as sm
from ui.page_home import HomePage
from ui.page_import import ImportPage
from ui.page_library import LibraryPage
from ui.page_settings import SettingsPage
from ui.page_viewer import ViewerPage
from ui.page_guide import GuidePage
from ui.theme import colors_for

NAV_ITEMS = [
    "Beranda",
    "Pustaka",
    "Impor",
    "Viewer",
    "Pengaturan",
    "Panduan",
]



class MainWindow(QMainWindow):
    def __init__(self, manager: sm.ServerManager, settings, embedded_viewer: bool = True):
        super().__init__()
        self.manager = manager
        self.settings = settings

        # Qt appends " — <applicationDisplayName>" itself, so this must not
        # repeat the app name (otherwise the title bar shows it twice).
        self.setWindowTitle("Verifikasi Bukti Sitasi")
        self.setWindowIcon(self._load_icon())
        self.resize(1140, 720)
        self.setMinimumSize(820, 520)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # sidebar ----------------------------------------------------------
        sidebar_shell = QWidget()
        sidebar_shell.setObjectName("SidebarShell")
        sidebar_shell.setFixedWidth(208)
        shell = QVBoxLayout(sidebar_shell)
        shell.setContentsMargins(16, 18, 8, 10)
        shell.setSpacing(2)

        brand = QLabel("Jejak Sitasi")
        brand.setObjectName("BrandName")
        kicker = QLabel("VERIFIKASI BUKTI SITASI")
        kicker.setObjectName("BrandKicker")
        shell.addWidget(brand)
        shell.addWidget(kicker)
        shell.addSpacing(12)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFocusPolicy(Qt.NoFocus)
        for label in NAV_ITEMS:
            self.sidebar.addItem(QListWidgetItem(label))
        shell.addWidget(self.sidebar, 1)

        btn_about = QPushButton("Tentang Aplikasi")
        btn_about.setObjectName("SidebarAbout")
        btn_about.setCursor(Qt.PointingHandCursor)
        btn_about.clicked.connect(self._open_about)
        shell.addWidget(btn_about)

        # pages ------------------------------------------------------------
        self.stack = QStackedWidget()
        self.home = HomePage(manager, settings, self)
        self.library = LibraryPage(manager, settings, self)
        self.importer = ImportPage(manager, settings, self)
        self.viewer = ViewerPage(manager, settings, self, embedded=embedded_viewer)
        self.settings_page = SettingsPage(manager, settings, self)
        self.guide = GuidePage(settings, self)

        for page in (self.home, self.library, self.importer, self.viewer, self.settings_page, self.guide):
            self.stack.addWidget(page)

        layout.addWidget(sidebar_shell)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.sidebar.currentRowChanged.connect(self._on_tab_changed)
        self.sidebar.setCurrentRow(0)

        self.library.openRequested.connect(self._show_in_viewer)
        self.settings_page.settingsApplied.connect(self._apply_settings)

        self.statusBar().showMessage("Siap")
        self.manager.stateChanged.connect(self._update_status)
        self.manager.focusViewerRequested.connect(self._show_in_viewer_and_activate)

        self._add_shortcuts()
        self._update_status(self.manager.state)

    # ------------------------------------------------------------------ utils
    def _load_icon(self):
        from PySide6.QtGui import QIcon

        root = paths.resource_root()
        icon = QIcon()
        for base in (
            root / "desktop_app" / "assets",
            root / "assets",
            root / "core-viewer" / "public",
        ):
            if not base.is_dir():
                continue
            for size in (16, 24, 32, 48, 64, 128, 256):
                png = base / f"icon-{size}.png"
                if png.is_file():
                    icon.addFile(str(png))
            svg = base / "icon.svg"
            if svg.is_file():
                icon.addFile(str(svg))
        return icon if not icon.isNull() else QIcon()

    def _add_shortcuts(self) -> None:
        for index, _label in enumerate(NAV_ITEMS, start=1):
            action = QAction(self)
            action.setShortcut(QKeySequence(f"Ctrl+{index}"))
            action.triggered.connect(lambda _=False, i=index - 1: self.sidebar.setCurrentRow(i))
            self.addAction(action)

        reload_action = QAction(self)
        reload_action.setShortcut(QKeySequence("Ctrl+R"))
        reload_action.triggered.connect(self.library.reload)
        self.addAction(reload_action)

    def _update_status(self, state: str) -> None:
        palette = colors_for(self.settings.theme)
        labels = {
            sm.STATE_RUNNING: "● Server aktif (embedded)",
            sm.STATE_EXTERNAL: "● Server eksternal terhubung",
            sm.STATE_STARTING: "◐ Menyalakan server…",
            sm.STATE_STOPPED: "○ Server berhenti",
            sm.STATE_ERROR: "▲ Server error",
        }
        colors = {
            sm.STATE_RUNNING: palette["ok"],
            sm.STATE_EXTERNAL: palette["warn"],
            sm.STATE_STARTING: palette["warn"],
            sm.STATE_STOPPED: palette["muted"],
            sm.STATE_ERROR: palette["err"],
        }
        text = labels.get(state, state)
        color = colors.get(state, palette["muted"])
        self.statusBar().setStyleSheet(f"color: {color};")
        self.statusBar().showMessage(text)

    def _on_tab_changed(self, index: int) -> None:
        prev_index = self.stack.currentIndex()
        self.stack.setCurrentIndex(index)
        if index == 3:  # Viewer tab
            if not self.viewer.has_loaded():
                self.viewer.open_citation(None)
        elif prev_index in (1, 2, 3):
            # Leaving heavy pages (Library/Import/Viewer), release unneeded memory
            try:
                import memory_utils
                memory_utils.trim_memory()
            except Exception:
                pass

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and self.isMinimized():
            try:
                import memory_utils
                memory_utils.trim_memory()
            except Exception:
                pass

    def _show_in_viewer(self, cite_id: str | None = None) -> None:
        self.sidebar.setCurrentRow(3)
        self.viewer.open_citation(cite_id if cite_id else None)

    def _show_in_viewer_and_activate(self, cite_id: str = "") -> None:
        self._show_in_viewer(cite_id)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_about(self) -> None:
        from ui.dialog_about import AboutDialog

        if not hasattr(self, "_about_dialog") or self._about_dialog is None:
            self._about_dialog = AboutDialog(self)
        self._about_dialog.show()
        self._about_dialog.raise_()
        self._about_dialog.activateWindow()

    def _apply_settings(self, settings) -> None:
        """Apply theme change and move a running server to newly saved port / idle timeout."""
        from PySide6.QtWidgets import QApplication
        from ui.theme import apply_palette

        app = QApplication.instance()
        if app:
            apply_palette(app, settings.theme)
        self._update_status(self.manager.state)
        self.home._on_state(self.manager.state)

        port_changed = self.manager.port != settings.port
        idle_changed = self.manager.idle_timeout != settings.idle_timeout
        if not port_changed and not idle_changed:
            return

        was_online = self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)
        if was_online:
            self.manager.stop()

        self.manager.port = settings.port
        self.manager.idle_timeout = settings.idle_timeout

        if was_online:
            self.manager.start()

        # The viewer always follows the saved port, even when the server is off.
        self.viewer.open_citation(None)
        self.home._tick()
