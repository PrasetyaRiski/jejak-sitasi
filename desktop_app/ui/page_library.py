"""Pustaka: browse, search, open and delete stored citations."""

from __future__ import annotations


from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import library
import server_manager as sm
from ui.widgets import button


class LibraryPage(QWidget):
    openRequested = Signal(str)

    def __init__(self, manager: sm.ServerManager, settings, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings
        self._records: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel("Pustaka Rujukan")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.count = QLabel("0 rujukan")
        self.count.setObjectName("Muted")
        header.addWidget(self.count)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cari judul, penulis, DOI, atau kunci sitasi…")
        self.search.setClearButtonEnabled(True)
        toolbar.addWidget(self.search, 1)

        self.btn_refresh = button("Muat ulang")
        self.btn_open = button("Buka bukti", "Primary")
        self.btn_copy = button("Salin tag")
        self.btn_delete = button("Hapus")
        self.btn_clear = button("Hapus semua", "Danger", "Kosongkan seluruh pustaka (dibuat backup otomatis)")
        for btn in (self.btn_refresh, self.btn_open, self.btn_copy, self.btn_delete):
            toolbar.addWidget(btn)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.btn_clear)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Kunci", "Judul", "Tahun", "Hal."])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        root.addWidget(self.table, 1)

        self.hint = QLabel("Pilih satu baris untuk melihat aksi.")
        self.hint.setObjectName("Muted")
        root.addWidget(self.hint)

        self.search.textChanged.connect(self._apply_filter)
        self.btn_refresh.clicked.connect(self.reload)
        self.btn_open.clicked.connect(self._open_selected)
        self.btn_copy.clicked.connect(self._copy_selected)
        self.btn_delete.clicked.connect(self._delete_selected)
        self.btn_clear.clicked.connect(self._clear_all)

        self.manager.stateChanged.connect(self._on_state)
        self._on_state(self.manager.state)

    # ------------------------------------------------------------------ loading
    def _on_state(self, state: str) -> None:
        online = state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)
        self.btn_refresh.setEnabled(online)
        self.btn_clear.setEnabled(online and bool(self._records))
        if online and not self._records:
            self.reload()

    def reload(self) -> None:
        try:
            self._records = library.list_citations(self.manager.base_url)
            self._records.sort(key=lambda r: (r.get("authors") or ["zzz"])[0].lower())
        except library.ApiError as exc:
            self.hint.setText(f"⚠ {exc}")
            self._records = []
        self._render(self._records)
        self.count.setText(f"{len(self._records)} rujukan")
        self.btn_clear.setEnabled(
            self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)
            and bool(self._records)
        )

    def _render(self, records: list[dict]) -> None:
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            key = QTableWidgetItem(str(record.get("citeKey") or record.get("id", "")))
            key.setData(Qt.UserRole, record.get("id"))
            title = QTableWidgetItem(str(record.get("title", "")))
            title.setToolTip(str(record.get("title", "")))
            year = QTableWidgetItem(str(record.get("year") or "-"))
            page = QTableWidgetItem(str(record.get("page") or "-"))
            for column, item in enumerate((key, title, year, page)):
                if column in (2, 3):
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, item)

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        if not needle:
            self._render(self._records)
            return
        filtered = []
        for record in self._records:
            haystack = " ".join(
                str(record.get(field) or "")
                for field in ("title", "citeKey", "doi", "journal", "id")
            ).lower()
            authors = " ".join(record.get("authors") or []).lower()
            if needle in haystack or needle in authors:
                filtered.append(record)
        self._render(filtered)

    # ------------------------------------------------------------------ actions
    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        cite_id = item.data(Qt.UserRole)
        for record in self._records:
            if record.get("id") == cite_id:
                return record
        return None

    def _open_selected(self) -> None:
        record = self._selected()
        if not record:
            self.hint.setText("Pilih rujukan terlebih dahulu.")
            return
        self.openRequested.emit(str(record.get("id")))

    def _copy_selected(self) -> None:
        record = self._selected()
        if not record:
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(f"[AnchoredCite:{record.get('id')}]")
        self.hint.setText(f"Tag disalin: [AnchoredCite:{record.get('id')}]")

    def _delete_selected(self) -> None:
        record = self._selected()
        if not record:
            return
        confirm = QMessageBox.question(
            self,
            "Hapus rujukan",
            f"Hapus rujukan berikut?\n\n{record.get('title')}\n\nFile PDF asli tidak akan dihapus.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        try:
            library.delete_citation(self.manager.base_url, record.get("id"))
            self.hint.setText("Rujukan dihapus.")
            self.reload()
        except library.ApiError as exc:
            self.hint.setText(f"⚠ {exc}")

    def _clear_all(self) -> None:
        total = len(self._records)
        if total == 0:
            return
        confirm = QMessageBox.warning(
            self,
            "Kosongkan seluruh pustaka",
            f"Hapus SEMUA {total} rujukan dari pustaka?\n\n"
            "• File PDF asli di disk TIDAK akan dihapus.\n"
            "• Server membuat backup otomatis sebelum menghapus.\n"
            "• Word dan LibreOffice langsung ikut kosong.\n\n"
            "Tindakan ini tidak bisa dibatalkan dari aplikasi.",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if confirm != QMessageBox.Yes:
            return
        try:
            result = library.clear_citations(self.manager.base_url)
            deleted = result.get("deleted", total)
            backup = result.get("backup")
            message = f"✓ {deleted} rujukan dihapus."
            if backup:
                message += f" Backup: {backup}"
            self.hint.setText(message)
            self._records = []
            self.reload()
        except library.ApiError as exc:
            self.hint.setText(f"⚠ Gagal menghapus: {exc}")

    def showEvent(self, event):  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL):
            self.reload()
