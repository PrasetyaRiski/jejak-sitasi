# Jejak Sitasi

Ekstensi rujukan **berbukti** untuk **Microsoft Word** dan **LibreOffice Writer**, plus **aplikasi desktop** untuk Linux dan Windows.

Klik satu sitasi → PDF jurnal langsung terbuka di halaman yang benar dan **kalimat yang dirujuk disorot otomatis**.

Dua audiens, dua alur:

| Peran | Yang dilakukan |
|---|---|
| **Penulis** | Blok kalimat bukti di PDF → simpan sebagai rujukan → sisipkan sitasi ke naskah Word/LibreOffice |
| **Reviewer** | Klik sitasi di naskah → bukti teks + halaman PDF tampil seketika untuk diverifikasi |

---

## Mulai cepat (Linux)

```bash
cd "/home/kiki/DataGua/anchored-citation"

./install_app.sh     # sekali saja: pasang PySide6 + launcher + ikon menu
jejak-sitasi    # atau klik "Jejak Sitasi" di menu aplikasi
```

Aplikasi akan menyalakan server verifikasi secara otomatis. Tidak perlu terminal lagi.

Sudah memakai versi lama? Salin data lama ke nama baru satu kali:

```bash
./build/migrate-from-anchored-citation.sh
```

Skrip menyalin (bukan memindahkan) database dan pengaturan, jadi versi lama tetap
utuh sebagai cadangan sampai Anda yakin semuanya berjalan.

Alternatif tanpa aplikasi desktop:

```bash
./start.sh serve      # server saja (mode CLI)
./start.sh status     # cek status
```

---

## Aplikasi desktop (Linux + Windows)

Satu basis kode Python + Qt (PySide6), UI sama di kedua OS.

| Halaman | Fungsi |
|---|---|
| **Beranda** | Status server, port, jumlah rujukan, PID, tombol Mulai/Hentikan/Restart, log langsung |
| **Pustaka** | Daftar semua rujukan, pencarian, buka bukti, salin tag, hapus satu, **hapus semua** (dengan konfirmasi + backup) |
| **Impor** | Impor `.bib` Mendeley, daftarkan folder PDF otomatis, deteksi database Mendeley |
| **Viewer** | PDF.js tertanam (QtWebEngine) — sorotan bukti tanpa keluar dari aplikasi |
| **Pengaturan** | Port, idle timeout, autostart (systemd/GNOME/Windows Run), lokasi data |
| **Panduan** | Petunjuk tiga langkah + tab Linux/LibreOffice dan Windows/Word |

### Autostart tanpa CLI

Di **Pengaturan**, pilih salah satu lalu klik *Terapkan*:

* **Linux** → `systemd --user` (auto-restart) atau autostart sesi GNOME (paling andal bila proyek ada di partisi terpisah)
* **Windows** → entry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`

Aktifkan sekali, dan server selalu siap setiap kali Anda login.

**Launcher tahan partisi belum ter-mount.** `build/install-linux.sh` menulis
`~/.local/bin/jejak-sitasi` yang memeriksa folder proyek lebih dulu; bila
belum ada, launcher memanggil `udisksctl mount` untuk partisi penyimpan proyek
(berdasarkan UUID), menunggu maksimal 10 detik, lalu menjalankan server. Jadi
autostart, ikon menu, dan pemicu dari Word/LibreOffice tetap bekerja setelah
reboot tanpa entri `/etc/fstab`. Kegagalan dicatat di
`~/.local/state/jejak-sitasi/launcher.log`.

Jalankan ulang pemasangan launcher kapan pun dengan `./build/install-linux.sh`.

---

## Struktur proyek

```
anchored-citation/              # nama folder proyek (tidak diubah)
├── start.sh                     # dispatcher: gui | serve | status | install | build
├── install_app.sh               # pasang aplikasi (Linux)
├── uninstall_app.sh             # hapus aplikasi & autostart
├── requirements.txt
│
├── desktop_app/                 # [BARU] Control center Linux + Windows
│   ├── app.py                   # QApplication, mode --server-only / --smoke-test
│   ├── platform_paths.py        # data dir per-OS, resolusi resource, launcher
│   ├── server_manager.py        # embedded/external server, health, log stream
│   ├── autostart.py             # systemd | XDG autostart | Windows registry
│   ├── library.py               # klien API, impor BibTeX, auto-pair PDF, Mendeley
│   ├── settings.py              # settings.json
│   ├── ui/                      # theme, widgets, 6 halaman, main window
│   └── assets/                  # icon.svg, icon.ico, PNG set, fonts/
│
├── core-viewer/                 # Server verifikasi + viewer PDF.js
│   ├── server.py                # REST API, PDF range streaming, idle timeout
│   ├── citations_db.json        # contoh (hanya dipakai dengan --seed)
│   └── public/                  # viewer offline (pdfjs, highlighter, app)
│
├── word-addin/                  # Add-in Microsoft Word (Office.js)
│   ├── manifest.xml
│   └── src/                     # taskpane html/css/js
│
├── mendeley-bridge/             # Integrasi Mendeley
│   ├── mendeley_cli.py
│   └── src/{mendeley_scanner,bibtex_importer}.py
│
├── libreoffice-ext/             # Ekstensi LibreOffice (PyUNO)
│   ├── jejak-sitasi.oxt
│   ├── build_oxt.sh / install_local.sh
│   └── package/
│
└── build/                       # Linux .sh, Windows .ps1, Inno Setup, ikon, CI
```

---

## Integrasi Microsoft Word

### Windows (otomatis)
Installer `JejakSitasi-Setup.exe` (dibangun dari `build/windows.ps1`) melakukan:
1. memasang aplikasi + server,
2. mendaftarkan manifest add-in ke `HKCU\Software\Microsoft\Office\16.0\WEF\Developer`,
3. menawarkan autostart server,
4. memasang ekstensi LibreOffice bila terdeteksi.

Setelah itu tombol **Jejak Sitasi → Buka Panel Rujukan** muncul di ribbon Word.

### Fitur Panel Samping Word:
* **Pencarian Cepat:** Menyaring koleksi rujukan seketika berdasarkan judul, penulis, atau tahun.
* **Pilihan Format Sitasi:** `[1]` Nomor Dokumen (IEEE/Vancouver), `(Penulis, Tahun)` (APA/Harvard), atau `¹` Superscript (Nature/AMA).
* **Penomoran Urutan Naskah:** Penomoran sitasi `[1]`, `[2]`, `[3]` di seluruh dokumen otomatis dirapikan mengikuti urutan kemunculan dari awal dokumen.
* **Verifikasi In-App:** Klik sitasi di naskah untuk melihat detail bukti di taskpane atau buka langsung di aplikasi desktop tanpa peramban eksternal.

### Linux / manual (Word Online)
1. Jalankan aplikasi (server otomatis aktif).
2. Buka [Word Online](https://office.live.com/start/Word.aspx) → **Insert → Add-ins → Upload My Add-in**.
3. Pilih `word-addin/manifest.xml`.

> Browser modern mengizinkan halaman HTTPS mengakses `http://127.0.0.1`, jadi taskpane tetap bisa menghubungi server lokal.

---

## Integrasi LibreOffice Writer

Ekstensi `.oxt` yang sama dipakai di Linux dan Windows.

> Sudah pernah memasang versi lama? Hapus dulu ekstensi **Anchored Citation** di
> *Tools → Extension Manager* sebelum memasang `jejak-sitasi.oxt`, agar tidak ada
> dua menu yang aktif bersamaan.

```bash
# Linux
libreoffice-ext/install_local.sh

# Windows (dari folder aplikasi)
unopkg.com add -f libreoffice-ext\jejak-sitasi.oxt
```

Menu & Toolbar baru **Jejak Sitasi**:
* **Buka Panel Rujukan & Sitasi…** — membuka panel rujukan interaktif di samping dokumen dengan pencarian cepat, daftar paper, pratinjau bukti teks, dan pilihan format
* **Verifikasi Sitasi pada Kursor** — mendeteksi nomor/teks sitasi di bawah kursor dan seketika membuka kalimat bukti di aplikasi desktop Jejak Sitasi
* **Rapikan Penomoran Sitasi Dokumen** — memindai seluruh sitasi dan menyelaraskan penomoran `[1]`, `[2]`, `[3]` sesuai urutan posisi di dokumen
* **Buka Studio PDF & Highlighter** — membuka viewer studio untuk menandai kalimat bukti baru pada PDF

---

## Integrasi Mendeley

Lewat aplikasi: **Impor → Impor BibTeX** (ekspor `.bib` dari Mendeley Reference Manager) atau **Daftarkan folder PDF**.

Lewat CLI:

```bash
python3 mendeley-bridge/mendeley_cli.py scan                       # cari database lokal
python3 mendeley-bridge/mendeley_cli.py list                       # daftar paper
python3 mendeley-bridge/mendeley_cli.py import-bib library.bib     # impor .bib
python3 mendeley-bridge/mendeley_cli.py auto-pair ~/Documents      # daftar PDF
```

Path Windows (`C:\Users\...`) dan format `file = {:path:pdf}` sudah didukung.

---

## Detail teknis

| Item | Linux | Windows |
|---|---|---|
| Data rujukan | `~/.local/share/jejak-sitasi/citations_db.json` | `%APPDATA%\Jejak Sitasi\citations_db.json` |
| Konfigurasi | `~/.config/jejak-sitasi/settings.json` | `%APPDATA%\Jejak Sitasi\settings.json` |
| Server default | `127.0.0.1:8989` (hanya loopback) | sama |
| Autostart | systemd user unit / XDG | `HKCU\...\Run` |
| Launcher | `~/.local/bin/jejak-sitasi` | `%LOCALAPPDATA%\Programs\JejakSitasi` |

**API singkat**

```
GET    /api/health                     status + versi + jumlah rujukan
GET    /api/citations                  daftar rujukan
GET    /api/citations/<id>             detail rujukan
POST   /api/citations                  tambah/ubah rujukan
DELETE /api/citations/<id>             hapus satu rujukan
DELETE /api/citations                  kosongkan semua (backup otomatis dulu)
GET    /api/pdf?path=<path>            streaming PDF (Range/206)
GET    /viewer?citeId=<id>             viewer + sorotan otomatis
```

**Backup otomatis:** setiap "Hapus semua" menyalin database ke
`<data-dir>/backup/citations_db-<waktu>-clear-all.json` sebelum menghapus, sehingga bisa dipulihkan manual.

**Mekanisme sorotan:** teks halaman PDF dinormalisasi (spasi, hyphen, zero-width) lalu dicocokkan dengan `quoteText`; jika tidak persis, dipakai *prefix match* 65% agar tetap ketemu saat ada catatan kaki atau pemenggalan kata.

`.textLayer` selalu diisi `--scale-factor` sesuai zoom, karena pdf.js 3.x mengukur tinggi font span dengan variabel itu; tanpa nilai tersebut kotak sorotan lebih tinggi daripada baris teks.

**Menautkan bukti ke rujukan yang sudah ada:** di mode **Penulis**, blok teks pada PDF lalu klik *Jadikan rujukan*. Dialog menampilkan opsi *Perbarui rujukan aktif* (aktif secara default) sehingga halaman dan kutipan masuk ke rujukan yang sama tanpa membuat entri duplikat. Hapus centang untuk membuat rujukan baru.

Rujukan hasil impor tidak punya teks bukti (`quoteText` kosong) sampai Anda menandainya dengan mode Penulis; ini disengaja agar badge menampilkan **Tanpa kutipan**, bukan "kutipan tidak ditemukan".

---

## Build

### Linux
```bash
./start.sh build                  # PyInstaller → dist/jejak-sitasi/
```
Bundle bisa dijalankan tanpa venv dan tanpa terminal.

### Windows
```powershell
.\build\windows.ps1               # venv-win + PyInstaller + Inno Setup (jika ada)
```

### CI (kedua OS sekaligus)
`.github/workflows/build.yml` membuat artefak Linux (`.tar.gz`) dan Windows (`JejakSitasi-Setup.exe`) secara otomatis, plus smoke test UI headless.

**Ukuran artefak:** bundle Linux ±595 MB (Qt + QtWebEngine). Ingin lebih ringan? Build dengan
`--no-embedded-viewer` (viewer dibuka di browser) dan hapus `PySide6-Addons` dari venv build.

**Catatan rilis Windows:** `dist\JejakSitasi-Setup.exe` dihasilkan Inno Setup. Bila Office
mengabaikan kunci `WEF\Developer`, gunakan jalur *Trusted Add-in Catalogs* seperti pada
`word-addin/README.md`.

---

## Troubleshooting

| Gejala | Solusi |
|---|---|
| "Port 8989 tidak bisa dipakai" | Ada server lain; ubah port di Pengaturan, atau hentikan proses lama (`ss -lptn 'sport = :8989'`) |
| Taskpane Word kosong | Pastikan aplikasi/server berjalan, lalu reload add-in |
| Sorotan tidak muncul | Lihat badge: **Tanpa kutipan** berarti rujukan belum punya teks bukti — buka **Penulis**, blok kalimat, lalu *Jadikan rujukan* (rujukan aktif akan diperbarui, bukan diduplikasi) |
| Sorotan tidak muncul (badge kuning) | Teks PDF hasil scan (gambar) tidak punya text layer — perlu OCR; atau kutipan berasal dari halaman lain |
| Viewer embedded gagal | Aplikasi otomatis jatuh ke mode "buka di browser"; pastikan `libegl1`/`libgl1` terpasang |
| Autostart tidak jalan | Cek `systemctl --user status jejak-sitasi` atau `journalctl --user -u jejak-sitasi -f` |
| `ERR_CONNECTION_REFUSED` di `127.0.0.1:8989` | Server belum jalan: jalankan aplikasi, atau aktifkan Pengaturan → Autostart. Alamat ini hanya berlaku di mesin yang sama |
| "folder program tidak ditemukan" saat membuka aplikasi | Partisi penyimpan proyek belum ter-mount dan auto-mount gagal — lihat `~/.local/state/jejak-sitasi/launcher.log` |
| Ingin membuka viewer dari HP/laptop lain | Tidak didukung default: server hanya bind loopback. Butuh bind `0.0.0.0` + token akses + allowlist folder PDF |

---

## Keamanan & batasan

* Server **hanya** bind ke `127.0.0.1`; tidak terekspos ke jaringan.
* Tidak ada autentikasi — siapa pun di mesin yang sama bisa membaca API. Cukup untuk pemakaian pribadi.
* Hanya file `.pdf` yang boleh di-stream lewat `/api/pdf`.
* PDF hasil scan tanpa *text layer* tidak bisa disorot otomatis.
* QtWebEngine menambah ±200 MB pada aplikasi; gunakan `--no-embedded-viewer` bila ingin lebih ringan.

---

## 👤 Pengembang

**Prasetya Riski Wa'afan**  
S1 Teknik Informatika — Universitas Muhammadiyah Ponorogo  
Ponorogo, Indonesia  

* Portofolio: [prasetyarizki.my.id](https://prasetyarizki.my.id)
* GitHub: [@PrasetyaRiski](https://github.com/PrasetyaRiski)
* Proyek: [Jejak Sitasi — Verifikasi Bukti Sitasi](https://prasetyarizki.my.id)
