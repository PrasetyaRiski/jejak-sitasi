"""Impor: BibTeX import, PDF folder auto-pair, Mendeley discovery."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import library
import server_manager as sm
from ui.widgets import Card, button


class ImportWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, base_url: str, kind: str, path: Optional[Path] = None, parent=None):
        super().__init__(parent)
        self.base_url = base_url
        self.kind = kind
        self.path = path

    def run(self) -> None:  # noqa: D401
        try:
            if self.kind == "bib":
                created = library.import_bibtex(
                    self.base_url, self.path, progress=self._emit_progress
                )
                self.finished_ok.emit(
                    f"Selesai — {len(created)} rujukan ditambahkan dari {self.path.name}."
                )
            elif self.kind == "mendeley":
                db_str = str(self.path) if self.path else None
                created = library.import_mendeley(
                    self.base_url, db_path=db_str, progress=self._emit_progress
                )
                self.finished_ok.emit(
                    f"Selesai — {len(created)} rujukan dari Mendeley berhasil diimpor ke pustaka."
                )
            else:
                created = library.auto_pair_folder(
                    self.base_url, self.path, progress=self._emit_progress
                )
                self.finished_ok.emit(
                    f"Selesai — {len(created)} rujukan ditambahkan dari {self.path.name}."
                )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _emit_progress(self, current: int, total: int, label: str) -> None:
        self.progress.emit(current, total, label)


class MendeleyScanWorker(QThread):
    finished_scan = Signal(dict)
    failed = Signal(str)

    def run(self) -> None:  # noqa: D401
        try:
            res = library.scan_mendeley()
            self.finished_scan.emit(res)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ImportPage(QWidget):
    def __init__(self, manager: sm.ServerManager, settings, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings
        self._worker: ImportWorker | None = None
        self._scan_worker: MendeleyScanWorker | None = None
        self._mendeley_db: Path | None = None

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

        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("Impor & Integrasi")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Pilih salah satu metode lokal untuk memasukkan dokumen ke pustaka rujukan.")
        subtitle.setObjectName("Muted")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        root.addLayout(title_box)

        # Segmented Button Bar for the 3 options
        seg_bar = QFrame()
        seg_bar.setObjectName("SegmentedBar")
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(4, 4, 4, 4)
        seg_layout.setSpacing(4)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.tab_mendeley = QPushButton("Mendeley Otomatis")
        self.tab_bibtex = QPushButton("Berkas BibTeX (.bib)")
        self.tab_folder = QPushButton("Folder Berkas PDF")

        self.tabs = [self.tab_mendeley, self.tab_bibtex, self.tab_folder]
        for btn in self.tabs:
            btn.setObjectName("SegmentBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            self.btn_group.addButton(btn)
            seg_layout.addWidget(btn)

        seg_row = QHBoxLayout()
        seg_row.addWidget(seg_bar)
        seg_row.addStretch(1)
        root.addLayout(seg_row)

        # Stacked Pages for the 3 options
        self.stack = QStackedWidget()

        # OPSI 1: Mendeley -------------------------------------------------
        mendeley_card = Card("Deteksi Database Mendeley Lokal")
        hint_mendeley = QLabel(
            "Memindai database lokal Mendeley Reference Manager atau Mendeley Desktop secara otomatis. "
            "Semua paper dan file PDF yang sudah terhubung akan langsung diimpor ke pustaka."
        )
        hint_mendeley.setObjectName("Muted")
        hint_mendeley.setWordWrap(True)
        mendeley_card.add(hint_mendeley)

        self.mendeley_status = QLabel("Klik tombol di bawah untuk memeriksa database Mendeley di komputer.")
        self.mendeley_status.setObjectName("TipItem")
        self.mendeley_status.setWordWrap(True)
        mendeley_card.add(self.mendeley_status)

        mendeley_row = QHBoxLayout()
        self.btn_scan = button("Pindai Mendeley")
        self.btn_import_mendeley = button("Impor dari Mendeley", "Primary")
        self.btn_import_mendeley.setVisible(False)
        mendeley_row.addWidget(self.btn_scan)
        mendeley_row.addWidget(self.btn_import_mendeley)
        mendeley_row.addStretch(1)
        mendeley_card.body.addLayout(mendeley_row)

        # OPSI 2: BibTeX ---------------------------------------------------
        bib_card = Card("Impor Berkas BibTeX (.bib)")
        hint = QLabel(
            "Ekspor pustaka dari Mendeley Reference Manager atau Zotero ke file .bib, lalu impor di sini. "
            "Lokasi file PDF yang tertulis di dalam file .bib akan otomatis ditautkan ke pustaka."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        bib_card.add(hint)

        bib_row = QHBoxLayout()
        self.bib_path = QLineEdit()
        self.bib_path.setPlaceholderText("/path/ke/library.bib")
        btn_browse_bib = button("Pilih file…")
        self.btn_import = button("Impor", "Primary")
        bib_row.addWidget(self.bib_path, 1)
        bib_row.addWidget(btn_browse_bib)
        bib_row.addWidget(self.btn_import)
        bib_card.body.addLayout(bib_row)

        # OPSI 3: Folder auto-pair -----------------------------------------
        folder_card = Card("Daftarkan Folder Berkas PDF")
        hint2 = QLabel(
            "Semua file PDF di dalam folder yang Anda pilih (termasuk subfolder) akan didaftarkan sebagai rujukan. "
            "Judul artikel diambil dari nama file dan dapat Anda sunting lewat viewer."
        )
        hint2.setObjectName("Muted")
        hint2.setWordWrap(True)
        folder_card.add(hint2)

        folder_row = QHBoxLayout()
        self.folder_path = QLineEdit()
        self.folder_path.setPlaceholderText("/home/user/Documents/Papers")
        btn_browse_folder = button("Pilih folder…")
        self.btn_pair = button("Daftarkan", "Primary")
        folder_row.addWidget(self.folder_path, 1)
        folder_row.addWidget(btn_browse_folder)
        folder_row.addWidget(self.btn_pair)
        folder_card.body.addLayout(folder_row)

        # Add all 3 cards to the stack
        self.stack.addWidget(mendeley_card)
        self.stack.addWidget(bib_card)
        self.stack.addWidget(folder_card)
        root.addWidget(self.stack)

        self.tab_mendeley.clicked.connect(lambda: self._set_mode(0))
        self.tab_bibtex.clicked.connect(lambda: self._set_mode(1))
        self.tab_folder.clicked.connect(lambda: self._set_mode(2))
        self._set_mode(0)

        # progress ---------------------------------------------------------
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)

        scroll.setWidget(container)
        page_layout.addWidget(scroll)

        btn_browse_bib.clicked.connect(self._pick_bib)
        btn_browse_folder.clicked.connect(self._pick_folder)
        self.btn_import.clicked.connect(self._start_bib)
        self.btn_pair.clicked.connect(self._start_pair)
        self.btn_scan.clicked.connect(self._scan_mendeley)
        self.btn_import_mendeley.clicked.connect(self._start_mendeley)

        self.manager.stateChanged.connect(self._online_state)
        self._online_state(self.manager.state)

    # ------------------------------------------------------------------ utils
    def _set_mode(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.tabs):
            btn.setChecked(i == index)

    def _online(self) -> bool:
        return self.manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL)

    def _online_state(self, state: str) -> None:
        online = self._online()
        for widget in (self.btn_import, self.btn_pair):
            widget.setEnabled(online and self._worker is None)
        self.btn_import_mendeley.setEnabled(
            online and self._worker is None and self._mendeley_db is not None
        )
        if not online:
            self.status.setText("Server belum berjalan — nyalakan dari halaman Beranda.")

    def _pick_bib(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Pilih file BibTeX", "", "BibTeX (*.bib);;Semua file (*)"
        )
        if filename:
            self.bib_path.setText(filename)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih folder PDF")
        if folder:
            self.folder_path.setText(folder)

    # ------------------------------------------------------------------ jobs
    def _start_bib(self) -> None:
        raw = self.bib_path.text().strip()
        path = Path(raw).expanduser()
        if not path.is_file():
            self.status.setText("⚠ File BibTeX tidak ditemukan.")
            return
        self._run("bib", path)

    def _start_pair(self) -> None:
        raw = self.folder_path.text().strip()
        folder = Path(raw).expanduser()
        if not folder.is_dir():
            self.status.setText("⚠ Folder tidak ditemukan.")
            return
        self._run("pair", folder)

    def _start_mendeley(self) -> None:
        if not self._mendeley_db:
            self.status.setText("⚠ Pindai database Mendeley terlebih dahulu.")
            return
        self._run("mendeley", self._mendeley_db)

    def _run(self, kind: str, path: Optional[Path]) -> None:
        if self._worker is not None:
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        label_target = path.name if path else "Mendeley"
        self.status.setText(f"Memproses {label_target}…")
        self._online_state(self.manager.state)

        self._worker = ImportWorker(self.manager.base_url, kind, path, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._cleanup)
        self._worker.start()

    def _on_progress(self, current: int, total: int, label: str) -> None:
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(current)
        self.status.setText(f"{current}/{total} — {label[:70]}")

    def _on_done(self, message: str) -> None:
        self.status.setText(f"✓ {message}")
        self.progress.setRange(0, 1)
        self.progress.setValue(1)

    def _on_failed(self, message: str) -> None:
        self.status.setText(f"⚠ {message}")
        self.progress.setVisible(False)

    def _cleanup(self) -> None:
        if self._worker is not None:
            self._worker.wait(500)
            self._worker = None
        self.progress.setVisible(False)
        self._online_state(self.manager.state)
        try:
            import memory_utils
            memory_utils.trim_memory()
        except Exception:
            pass

    # ------------------------------------------------------------------ scan
    def _scan_mendeley(self) -> None:
        if self._scan_worker is not None:
            return
        self.btn_scan.setEnabled(False)
        self.mendeley_status.setText("Memindai database Mendeley…")
        self._scan_worker = MendeleyScanWorker(self)
        self._scan_worker.finished_scan.connect(self._on_mendeley_scanned)
        self._scan_worker.failed.connect(self._on_mendeley_scan_failed)
        self._scan_worker.finished.connect(self._scan_cleanup)
        self._scan_worker.start()

    def _scan_cleanup(self) -> None:
        if self._scan_worker is not None:
            self._scan_worker.wait(500)
            self._scan_worker = None
        self.btn_scan.setEnabled(True)
        try:
            import memory_utils
            memory_utils.trim_memory()
        except Exception:
            pass

    def _on_mendeley_scanned(self, result: dict) -> None:
        if result.get("available"):
            databases = result.get("databases") or []
            db_path = Path(databases[0])
            self._mendeley_db = db_path
            schema = result.get("schema_label", "Mendeley")
            papers = result.get("papers", 0)
            with_pdf = result.get("papers_with_pdf", 0)
            self.mendeley_status.setText(
                f"✓ Ditemukan {schema} ({papers} paper, {with_pdf} memiliki file PDF terhubung).\n"
                f"Database: {db_path.name}\n"
                f"Lokasi: {db_path.parent}"
            )
            self.btn_import_mendeley.setVisible(True)
            self.btn_import_mendeley.setEnabled(self._online() and self._worker is None)
        else:
            self.mendeley_status.setText(
                "Tidak ada database Mendeley yang terdeteksi di sistem atau mount saat ini.\n"
                "Tips: Anda juga bisa mengekspor pustaka ke file .bib dari Mendeley lalu mengimpornya lewat opsi di atas."
                + (f"\n\nDetail: {result.get('error')}" if result.get("error") else "")
            )
            self.btn_import_mendeley.setVisible(False)
            self._mendeley_db = None

    def _on_mendeley_scan_failed(self, error: str) -> None:
        self.mendeley_status.setText(f"⚠ Gagal memindai: {error}")
        self.btn_import_mendeley.setVisible(False)
        self._mendeley_db = None
