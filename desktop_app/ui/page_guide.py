"""Panduan: In-app user guide for Linux & Windows workflows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.widgets import Card


class StepCard(Card):
    """Clean instructional card with step number and action points."""

    def __init__(self, step_num: int, title: str, description: str, tips: list[str] | None = None, parent=None):
        super().__init__(title=None, parent=parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.body.setSpacing(12)

        # Header row
        header = QHBoxLayout()
        header.setSpacing(8)

        badge = QLabel(f"{step_num}.")
        badge.setObjectName("StepBadge")
        badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("StepTitle")

        header.addWidget(badge, 0, Qt.AlignTop)
        header.addWidget(title_lbl, 1)
        self.body.addLayout(header)

        # Description
        desc_lbl = QLabel(description)
        desc_lbl.setWordWrap(True)
        self.body.addWidget(desc_lbl)

        # Bullet tips
        if tips:
            tips_box = QFrame()
            tips_box.setAttribute(Qt.WA_StyledBackground, True)
            tips_box.setObjectName("TipsBox")
            tips_layout = QVBoxLayout(tips_box)
            tips_layout.setContentsMargins(14, 12, 14, 12)
            tips_layout.setSpacing(8)

            for tip in tips:
                item = QLabel(f"•  {tip}")
                item.setObjectName("TipItem")
                item.setWordWrap(True)
                tips_layout.addWidget(item)

            self.body.addWidget(tips_box)


class CalloutCard(QFrame):
    """Informational callout for important notes (e.g. OCR, shortcuts)."""

    def __init__(self, title: str, text: str, kind: str = "info", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("CalloutInfo" if kind == "info" else "CalloutWarn")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        t_lbl = QLabel(title.upper())
        t_lbl.setObjectName("CardTitle")
        layout.addWidget(t_lbl)

        msg_lbl = QLabel(text)
        msg_lbl.setWordWrap(True)
        layout.addWidget(msg_lbl)


class GuidePage(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # Page Header
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("Panduan Penggunaan")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Petunjuk alur kerja verifikasi sitasi untuk Linux dan Windows.")
        subtitle.setObjectName("Muted")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        root.addLayout(title_box)

        # Segmented Tab Bar — its own row so it never fights the title for width
        seg_bar = QFrame()
        seg_bar.setObjectName("SegmentedBar")
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(4, 4, 4, 4)
        seg_layout.setSpacing(4)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.btn_workflow = QPushButton("Alur Inti (3 Langkah)")
        self.btn_linux = QPushButton("Linux · LibreOffice")
        self.btn_windows = QPushButton("Windows · Word")

        self.tabs = [self.btn_workflow, self.btn_linux, self.btn_windows]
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

        # Scroll Area for Content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 4, 12, 16)
        scroll_layout.setSpacing(16)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_workflow_view())
        self.stack.addWidget(self._build_linux_view())
        self.stack.addWidget(self._build_windows_view())

        scroll_layout.addWidget(self.stack)
        scroll.setWidget(scroll_content)
        root.addWidget(scroll, 1)

        # Connect tabs
        self.btn_workflow.clicked.connect(lambda: self._set_active_tab(0))
        self.btn_linux.clicked.connect(lambda: self._set_active_tab(1))
        self.btn_windows.clicked.connect(lambda: self._set_active_tab(2))

        self.btn_workflow.setChecked(True)
        self._set_active_tab(0)

    def _set_active_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.tabs):
            btn.setChecked(i == index)

    # ----------------------------------------------------------------------- #
    # TAB 1: Alur Inti Universal
    # ----------------------------------------------------------------------- #
    def _build_workflow_view(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        layout.addWidget(StepCard(
            1,
            "Masukkan Rujukan ke Pustaka (3 Opsi Lokal)",
            "Gunakan tombol pemilih di tab 'Impor' untuk memilih salah satu dari 3 metode lokal:",
            tips=[
                "Opsi 1 — Mendeley Otomatis (Disarankan): Klik tombol 'Mendeley Otomatis' → klik 'Pindai Mendeley' → 'Impor dari Mendeley'. Seluruh paper dan file PDF lokal langsung terhubung otomatis.",
                "Opsi 2 — Berkas BibTeX (.bib): Ekspor pustaka Mendeley atau Zotero ke file .bib, lalu pilih file tersebut di tab 'Berkas BibTeX (.bib)'.",
                "Opsi 3 — Folder Berkas PDF: Pilih folder di komputer yang berisi kumpulan file PDF jurnal untuk didaftarkan sekaligus ke pustaka.",
                "Semua metode 100% offline, tanpa butuh kuota internet, dan aman dibaca langsung dari harddisk/SSD Anda.",
            ]
        ))

        layout.addWidget(StepCard(
            2,
            "Tandai Teks Bukti pada PDF (Mode Penulis)",
            "Kutipan yang kredibel harus memiliki bukti kalimat spesifik di dalam PDF jurnal:",
            tips=[
                "Buka menu 'Viewer' (atau klik 'Buka bukti' dari baris rujukan di menu Pustaka).",
                "Aktifkan mode 'Penulis' pada tombol di bilah atas Studio Viewer.",
                "Blok kalimat kunci di dalam PDF yang menjadi dasar argumen tulisan Anda menggunakan mouse.",
                "Klik tombol melayang 'Jadikan rujukan' yang muncul di atas seleksi teks.",
                "Pastikan opsi 'Perbarui rujukan aktif' tercentang agar kutipan dan halaman bukti langsung tersimpan ke rujukan tersebut tanpa membuat entri duplikat.",
                "Klik 'Simpan'. Teks bukti kini resmi terjangkar pada halaman tersebut.",
            ]
        ))

        layout.addWidget(StepCard(
            3,
            "Verifikasi Sorotan Bukti (Mode Penelaah / Reviewer)",
            "Setiap kali rujukan dibuka oleh penelaah, dosen, reviewer, atau Anda sendiri:",
            tips=[
                "Secara default, Studio Viewer langsung membuka dalam mode Penelaah.",
                "Halaman PDF otomatis melompat ke nomor halaman tempat bukti berada.",
                "Teks bukti otomatis tersorot dengan pita amber (Terverifikasi · sorotan aktif).",
                "Kotak sorotan proporsional dan otomatis menyesuaikan tingkat pembesaran (zoom).",
                "Gunakan tombol 'Lompat ke kutipan' di panel kanan jika Anda sedang membaca halaman lain dan ingin kembali ke sorotan.",
            ]
        ))

        layout.addWidget(CalloutCard(
            "Penting: PDF Gambar Murni (Scan) Memerlukan OCR",
            "Sorotan otomatis bekerja dengan mencocokkan teks pada 'text layer' PDF. "
            "Jika jurnal Anda adalah hasil scan kamera/gambar murni yang tidak bisa diblok teksnya, "
            "jalankan OCR terlebih dahulu (misalnya via OCRmyPDF atau Adobe Acrobat) agar lapisan teks terbentuk.",
            kind="warn"
        ))

        layout.addStretch(1)
        return w

    # ----------------------------------------------------------------------- #
    # TAB 2: Panduan Khusus Linux (LibreOffice)
    # ----------------------------------------------------------------------- #
    def _build_linux_view(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        layout.addWidget(StepCard(
            1,
            "Memasang Ekstensi LibreOffice Writer",
            "Jejak Sitasi menyediakan ekstensi resmi (.oxt) untuk LibreOffice Writer di Linux:",
            tips=[
                "File ekstensi berada di folder proyek: libreoffice-ext/jejak-sitasi.oxt.",
                "Jika Anda pernah memasang versi lama, hapus dulu ekstensi 'Anchored Citation' di Manajemen Ekstensi agar tidak muncul dua menu.",
                "Buka LibreOffice Writer → menu Alat (Tools) → Manajemen Ekstensi (Extension Manager).",
                "Klik 'Tambah' (Add), pilih file jejak-sitasi.oxt, lalu restart LibreOffice.",
                "Menu dan toolbar 'Jejak Sitasi' akan muncul di LibreOffice Writer.",
            ]
        ))

        layout.addWidget(StepCard(
            2,
            "Membuka Panel Rujukan & Menyisipkan Sitasi",
            "Bekerja berdampingan dengan dokumen naskah Writer Anda melalui panel rujukan interaktif:",
            tips=[
                "Pastikan aplikasi desktop Jejak Sitasi sedang aktif di latar belakang.",
                "Klik tombol 'Panel Sitasi' di toolbar LibreOffice (atau menu Jejak Sitasi → Buka Panel Rujukan & Sitasi).",
                "Jendela panel rujukan interaktif akan terbuka di samping dokumen Anda tanpa menghalangi penulisan.",
                "Cari paper dengan cepat menggunakan kolom pencarian (judul, penulis, atau tahun).",
                "Pilih format rujukan: [1] Nomor Dokumen (IEEE), (Penulis, Tahun) (APA), atau Superscript ¹ (Nature).",
                "Klik 'Sisipkan ke Naskah': sitasi akan disisipkan dan penomoran [1], [2], [3] di seluruh dokumen otomatis dirapikan sesuai urutan kemunculan di teks!",
                "Gunakan tombol 'Sisip & Buka Bukti' jika Anda ingin menyisipkan sekaligus memverifikasi kalimat bukti di aplikasi desktop.",
            ]
        ))

        layout.addWidget(StepCard(
            3,
            "Membuka Bukti Sorotan Sekali Klik (100% In-App)",
            "Saat Anda atau reviewer ingin menguji keabsahan klaim naskah:",
            tips=[
                "Letakkan kursor teks di dalam nomor/teks sitasi yang ingin diverifikasi.",
                "Klik tombol 'Verifikasi Bukti' di toolbar LibreOffice (atau menu Jejak Sitasi → Verifikasi Sitasi pada Kursor).",
                "Aplikasi Jejak Sitasi seketika muncul ke depan layar, membuka tab Viewer internal, melompat ke halaman yang tepat, dan menyorot kalimat buktinya.",
                "Browser eksternal tidak akan pernah terbuka — seluruh proses verifikasi berlangsung langsung di dalam aplikasi.",
                "Anda juga dapat mengklik tombol 'Rapikan Urutan' di toolbar kapan saja untuk menyelaraskan urutan penomoran sitasi di dokumen.",
            ]
        ))

        layout.addWidget(CalloutCard(
            "Pintasan Keyboard di Aplikasi Desktop (Linux)",
            "• Ctrl+1: Beranda | Ctrl+2: Pustaka | Ctrl+3: Impor | Ctrl+4: Viewer | Ctrl+5: Pengaturan | Ctrl+6: Panduan\n"
            "• Ctrl+R: Memuat ulang daftar pustaka secara instan.\n"
            "• Autostart: Anda dapat mengaktifkan autostart login via sesi desktop GNOME atau systemd di menu Pengaturan.",
            kind="info"
        ))

        layout.addStretch(1)
        return w

    # ----------------------------------------------------------------------- #
    # TAB 3: Panduan Khusus Windows (MS Word)
    # ----------------------------------------------------------------------- #
    def _build_windows_view(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        layout.addWidget(StepCard(
            1,
            "Menghubungkan Add-in ke Microsoft Word",
            "Jejak Sitasi terintegrasi dengan Word menggunakan Office Web Add-in modern:",
            tips=[
                "Pastikan server lokal berjalan (status hijau pada port 8989).",
                "Manifest Word berada di folder: word-addin/manifest.xml.",
                "Buka Word → tab Sisipkan (Insert) → Add-in Saya (My Add-ins) → Unggah Add-in Saya (Sideload Manifest).",
                "Pilih manifest.xml. Tombol 'Jejak Sitasi' akan muncul di ribbon Word.",
            ]
        ))

        layout.addWidget(StepCard(
            2,
            "Memakai Panel Samping (Taskpane) Word",
            "Bekerja langsung berdampingan dengan dokumen naskah Word Anda:",
            tips=[
                "Klik tombol 'Buka Panel Rujukan' di ribbon Word untuk membuka taskpane Jejak Sitasi.",
                "Cari paper dengan cepat menggunakan kolom pencarian (judul, penulis, tahun) yang menyaring daftar rujukan seketika.",
                "Pilih format tampilan sitasi: [1] Nomor Dokumen (IEEE/Vancouver), (Penulis, Tahun) (APA/Harvard), atau Superscript ¹.",
                "Klik 'Sisipkan ke Naskah Word' untuk menaruh rujukan berpenanda bukti ke posisi kursor teks.",
                "Penomoran [1], [2], [3] di seluruh dokumen Word otomatis dirapikan mengikuti urutan kemunculan dari awal naskah!",
                "Gunakan tombol 'Rapikan Penomoran Dokumen' kapan saja untuk memindai ulang urutan sitasi.",
            ]
        ))

        layout.addWidget(StepCard(
            3,
            "Verifikasi Bukti dari Word (100% In-App)",
            "Memverifikasi rujukan langsung dari lembar kerja Word:",
            tips=[
                "Klik rujukan yang ada di dokumen Word: tab 'Verifikasi' pada panel taskpane langsung mendeteksi sitasi di bawah kursor.",
                "Klik 'Buka & Sorot di Viewer Desktop' atau 'Sisip & Buka Bukti': aplikasi desktop Jejak Sitasi seketika muncul ke depan layar dan melompat ke kalimat bukti pada PDF.",
                "Anda juga dapat melihat dokumen PDF langsung di dalam Word melalui tab 'PDF Viewer' pada panel samping.",
                "Browser eksternal tidak akan pernah terbuka — seluruh alur verifikasi berjalan di dalam aplikasi.",
            ]
        ))

        layout.addWidget(CalloutCard(
            "Mendeley di Windows",
            "Mendeley Reference Manager di Windows menyimpan basis data di %APPDATA%\\Mendeley Reference Manager. "
            "Aplikasi Jejak Sitasi otomatis membaca database dan folder 'userfiles' untuk menghubungkan file PDF asli secara langsung.",
            kind="info"
        ))

        layout.addStretch(1)
        return w
