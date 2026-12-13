# Microsoft Word Add-in — Jejak Sitasi

Taskpane Word yang menampilkan bukti rujukan (judul, penulis, halaman, kutipan persis) dan
membuka PDF di halaman yang benar dengan sorotan otomatis.

## Prasyarat

Aplikasi/server harus berjalan di `http://127.0.0.1:8989`:

```bash
jejak-sitasi          # aplikasi desktop (server ikut menyala)
# atau
./start.sh serve           # server saja
```

## Windows — instal otomatis (disarankan)

Installer `JejakSitasi-Setup.exe` (dibangun dari `build/windows.ps1`) akan:

1. memasang aplikasi + server,
2. menyalin `manifest.xml` ke folder aplikasi,
3. mendaftarkan add-in ke registry:
   `HKCU\Software\Microsoft\Office\16.0\WEF\Developer\<add-in-id>` → path manifest,
4. menawarkan autostart server saat login.

Buka Word → tab **Jejak Sitasi** → **Buka Panel Rujukan**.

> Jika Office Anda memakai kebijakan *Trusted Add-in Catalogs*, daftarkan folder
> `%LOCALAPPDATA%\Programs\JejakSitasi\addin` sebagai catalog, lalu tambahkan add-in
> lewat **Insert → My Add-ins → Shared Folder**.

## Word Online / sideload manual

1. Buka dokumen di [Word Online](https://office.live.com/start/Word.aspx).
2. **Insert → Add-ins → Upload My Add-in**.
3. Pilih `word-addin/manifest.xml`.

## Word Desktop (Windows) — sideload manual

1. Bagikan folder `word-addin/` sebagai network share.
2. Word → **File → Options → Trust Center → Trust Center Settings → Trusted Add-in Catalogs**.
3. Tambahkan share tersebut, centang *Show in Menu*, restart Word.
4. **Insert → My Add-ins → Shared Folder → Jejak Sitasi**.

## Fitur taskpane

| Tab | Fungsi |
|---|---|
| **Pustaka & Sitasi** | Panel rujukan gaya Mendeley: pencarian instan, pemilihan format sitasi (`[1]`, `(Penulis, 2024)`, `¹`), pratinjau bukti teks, penyisipan ke naskah, dan penomoran otomatis berurutan sesuai posisi naskah |
| **Verifikasi** | Mengikuti kursor: jika berada di dalam `ContentControl` sitasi, detail bukti langsung tampil + tombol *Buka & Sorot di Desktop* |
| **PDF Viewer** | Menampilkan viewer PDF langsung di panel Word jika diinginkan |

Metadata bukti disimpan di `ContentControl.tag` (JSON) dan ikut tersimpan di dalam file `.docx`,
sehingga dokumen tetap bisa diverifikasi di komputer lain (selama PDF sumbernya tersedia).

## Catatan port

`manifest.xml` dan `taskpane.js` memakai port **8989**. Jika Anda mengganti port di aplikasi,
ubah juga `SourceLocation`/`AppDomain` di manifest dan konstanta `SERVER_URL` di `taskpane.js`.
