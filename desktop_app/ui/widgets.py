"""Reusable small widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(10)
        if title:
            label = QLabel(title.upper())
            label.setObjectName("CardTitle")
            self.body.addWidget(label)

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self.body.addWidget(widget, stretch)


class QuoteCard(QFrame):
    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Quote")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(4)

        self.caption = QLabel("BUKTI TEKS YANG DIRUJUK")
        self.caption.setObjectName("CardTitle")
        self.text = QLabel(text)
        self.text.setObjectName("Quote")
        self.text.setWordWrap(True)

        layout.addWidget(self.caption)
        layout.addWidget(self.text)

    def set_text(self, text: str) -> None:
        self.text.setText(text or "—")


class Stat(QWidget):
    """Small stacked label/value pair."""

    def __init__(self, caption: str, value: str = "-", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.caption = QLabel(caption.upper())
        self.caption.setObjectName("CardTitle")
        self.value = QLabel(value)
        self.value.setObjectName("Value")
        self.value.setWordWrap(True)
        layout.addWidget(self.caption)
        layout.addWidget(self.value)

    def set_value(self, value: str) -> None:
        self.value.setText(value)


class StatusPill(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.dot = QLabel("●")
        self.dot.setStyleSheet("font-size: 15px;")
        self.label = QLabel("Memeriksa…")
        self.label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.dot)
        layout.addWidget(self.label)

    def set(self, text: str, color: str) -> None:
        self.dot.setStyleSheet(f"font-size: 15px; color: {color};")
        self.label.setText(text)


def button(text: str, kind: str = "", tooltip: str = "") -> QPushButton:
    btn = QPushButton(text)
    if kind:
        btn.setObjectName(kind)
    if tooltip:
        btn.setToolTip(tooltip)
    btn.setCursor(Qt.PointingHandCursor)
    return btn
