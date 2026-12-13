"""Dialog 'Tentang Jejak Sitasi' (About Dialog).

Designed for clean responsiveness across any screen resolution.
Compact academic card layout in the "Kertas & Tinta" visual language.
"""

from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import platform_paths as paths
from ui.widgets import Card, button


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tentang Jejak Sitasi")
        self.setFixedWidth(490)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowTitleHint
            | Qt.WindowCloseButtonHint
            | Qt.CustomizeWindowHint
        )
        self._drag_pos = None

        # Outer layout
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Scroll area for guaranteed safety on small viewports
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(22, 20, 22, 16)
        content_layout.setSpacing(12)

        # Header with Icon + Title
        header = QHBoxLayout()
        header.setSpacing(14)

        icon_lbl = QLabel()
        root_dir = paths.resource_root()
        icon_path = root_dir / "desktop_app" / "assets" / "icon-64.png"
        if not icon_path.is_file():
            icon_path = root_dir / "assets" / "icon-64.png"
        if icon_path.is_file():
            pix = QPixmap(str(icon_path)).scaled(
                52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            icon_lbl.setPixmap(pix)
        icon_lbl.setFixedSize(52, 52)
        header.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        name = QLabel("Jejak Sitasi")
        name.setObjectName("PageTitle")
        kicker = QLabel("VERIFIKASI BUKTI SITASI • VERSI 1.1.0")
        kicker.setObjectName("CardTitle")

        title_box.addWidget(name)
        title_box.addWidget(kicker)
        header.addLayout(title_box, 1)
        content_layout.addLayout(header)

        # App description
        desc = QLabel(
            "Sistem verifikasi bukti sitasi instan ke halaman dan kalimat PDF jurnal ilmiah "
            "untuk Microsoft Word, LibreOffice Writer, dan aplikasi desktop mandiri."
        )
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        content_layout.addWidget(desc)

        # Unified Card: Developer & Project Credentials
        card = Card("Informasi Pengembang")
        card.body.setSpacing(8)

        dev_title = QLabel("<b>Prasetya Riski Wa'afan</b>")
        dev_title.setObjectName("TipItem")
        card.body.addWidget(dev_title)

        dev_sub = QLabel("S1 Teknik Informatika • Universitas Muhammadiyah Ponorogo")
        dev_sub.setObjectName("Muted")
        card.body.addWidget(dev_sub)

        # Links row
        links_row = QHBoxLayout()
        links_row.setSpacing(14)

        link_web = QLabel(
            '<a href="https://prasetyarizki.my.id" style="color: #7a2e2e; text-decoration: none; font-weight: 600;">'
            '🌐 prasetyarizki.my.id</a>'
        )
        link_web.setOpenExternalLinks(True)

        link_gh = QLabel(
            '<a href="https://github.com/PrasetyaRiski" style="color: #7a2e2e; text-decoration: none; font-weight: 600;">'
            '🐙 github.com/PrasetyaRiski</a>'
        )
        link_gh.setOpenExternalLinks(True)

        links_row.addWidget(link_web)
        links_row.addWidget(link_gh)
        links_row.addStretch(1)
        card.body.addLayout(links_row)

        # Fine divider inside card
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Plain)
        line.setStyleSheet("color: #ded8cc; background-color: #ded8cc; max-height: 1px;")
        card.body.addWidget(line)

        # Copyright notice
        cr = QLabel("© 2026 Prasetya Riski Wa'afan. Hak cipta dilindungi.")
        cr.setObjectName("Muted")
        cr.setStyleSheet("font-size: 11px;")
        card.body.addWidget(cr)

        content_layout.addWidget(card)

        # Bottom Actions
        actions = QHBoxLayout()
        actions.addStretch(1)
        btn_close = button("Tutup", "Primary")
        btn_close.setFixedWidth(90)
        btn_close.clicked.connect(self.close)
        actions.addWidget(btn_close)
        content_layout.addLayout(actions)

        scroll.setWidget(content)
        root.addWidget(scroll)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        # Position in optical focal center of parent or screen
        screen = self.screen() or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None

        if geo and self.height() > geo.height() - 60:
            self.setFixedHeight(geo.height() - 60)

        if self.parent() and hasattr(self.parent(), "frameGeometry"):
            p_geo = self.parent().frameGeometry()
            x = p_geo.x() + (p_geo.width() - self.width()) // 2
            # Optical center: place 28% from the top of parent window
            y = p_geo.y() + max(30, int((p_geo.height() - self.height()) * 0.28))
        elif geo:
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + int((geo.height() - self.height()) * 0.28)
        else:
            return

        if geo:
            x = max(geo.left() + 20, min(x, geo.right() - self.width() - 20))
            y = max(geo.top() + 40, min(y, geo.bottom() - self.height() - 40))

        self.move(x, y)
