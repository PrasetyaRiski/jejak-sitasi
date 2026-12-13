"""Viewer: embed the PDF.js evidence viewer inside the app window."""

from __future__ import annotations

import urllib.parse
import webbrowser

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

import platform_paths as paths
import server_manager as sm
from ui.widgets import button

WEBENGINE_AVAILABLE = True
WEBENGINE_ERROR = ""
try:  # pragma: no cover - import guard
    from PySide6.QtWebEngineWidgets import QWebEngineView
except Exception as exc:  # noqa: BLE001
    WEBENGINE_AVAILABLE = False
    WEBENGINE_ERROR = str(exc)


class ViewerPage(QWidget):
    def __init__(self, manager: sm.ServerManager, settings, parent=None, embedded: bool = True):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings
        self._pending_url: str | None = None
        self._current_cite_id: str | None = None
        self._web: QWebEngineView | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Studio Viewer")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.url_field = QLineEdit()
        self.url_field.setReadOnly(True)
        self.url_field.setMinimumWidth(320)
        self.btn_reload = button("Muat ulang", tooltip="Muat ulang")
        self.btn_external = button("Buka di browser", tooltip="Buka di browser default")
        header.addWidget(self.url_field)
        header.addWidget(self.btn_reload)
        header.addWidget(self.btn_external)
        root.addLayout(header)

        if embedded and WEBENGINE_AVAILABLE:
            self._web = QWebEngineView(self)
            try:
                prof = self._web.page().profile()
                prof.setHttpCacheMaximumSize(50 * 1024 * 1024)  # 50MB cap
            except Exception:
                pass
            self._web.urlChanged.connect(self._on_url_changed)
            root.addWidget(self._web, 1)
        else:
            fallback = QLabel(
                "Mesin tampilan web (QtWebEngine) tidak tersedia pada instalasi ini.\n"
                f"{WEBENGINE_ERROR}\n\nGunakan tombol “Buka di browser” untuk melihat PDF dan sorotan bukti."
                if WEBENGINE_ERROR
                else "Tampilan embedded dimatikan. Gunakan tombol “Buka di browser”."
            )
            fallback.setObjectName("Muted")
            fallback.setWordWrap(True)
            root.addWidget(fallback, 1)

        self.btn_reload.clicked.connect(self._reload)
        self.btn_external.clicked.connect(self._open_external)
        self.manager.stateChanged.connect(self._on_state)
        self._on_state(self.manager.state)

    # ------------------------------------------------------------------ api
    def has_loaded(self) -> bool:
        if self._web is None:
            return False
        url = self._web.url().toString()
        return bool(url and url != "about:blank")

    def open_citation(self, cite_id: str | None = None) -> None:
        online = self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)

        # Re-focusing the citation that is already open must not reload the
        # whole PDF (expensive on low-RAM machines). Cursor moves in Word used
        # to trigger a full reload several times per second.
        if (
            cite_id
            and cite_id == self._current_cite_id
            and online
            and self.has_loaded()
        ):
            self.url_field.setText(
                paths.viewer_url(self.settings.host, self.settings.port, cite_id)
            )
            return

        self._current_cite_id = cite_id or None
        self._pending_url = paths.viewer_url(
            self.settings.host, self.settings.port, cite_id
        )
        self.url_field.setText(self._pending_url)
        if online:
            self._navigate(self._pending_url)
            self._pending_url = None
        else:
            if self._web is not None:
                self._web.setHtml(
                    "<body style='font-family:sans-serif;padding:32px'>"
                    "<h2>Server belum berjalan</h2>"
                    "<p>Nyalakan server dari halaman Beranda terlebih dahulu.</p>"
                    "</body>"
                )

    def _on_url_changed(self, url: QUrl) -> None:
        try:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url.toString()).query)
            cite_id = (query.get("citeId", [""])[0] or "").strip()
            if cite_id:
                self._current_cite_id = cite_id
        except Exception:
            pass

    def _navigate(self, url: str) -> None:
        if self._web is not None:
            sep = "&" if "?" in url else "?"
            target = f"{url}{sep}inApp=1" if "inApp=" not in url else url
            self._web.setUrl(QUrl(target))
        else:
            webbrowser.open(url)

    def _reload(self) -> None:
        url = self.url_field.text() or paths.viewer_url(
            self.settings.host, self.settings.port
        )
        self._navigate(url)

    def _open_external(self) -> None:
        base_url = self.url_field.text() or paths.viewer_url(
            self.settings.host, self.settings.port
        )
        sep = "&" if "?" in base_url else "?"
        webbrowser.open(f"{base_url}{sep}browser=1")

    def _on_state(self, state: str) -> None:
        online = state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)
        self.btn_reload.setEnabled(online)
        if online and self._pending_url:
            self._navigate(self._pending_url)
            self._pending_url = None
