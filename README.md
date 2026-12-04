# Flow Video Downloader

Tempel link video (YouTube, TikTok, Instagram, …) dan dapatkan MP4 **H.264 + AAC** yang langsung bisa di-upload ke Google Flow.
Flow menolak video AV1/VP9 ("Video upload failed"), jadi semua hasil dari sini otomatis dikonversi kalau perlu.

## Cara utama: jalan di Mac (mirip cobalt.tools, YouTube lancar)

```bash
git clone https://github.com/sayhicesar/flow-video-downloader && bash flow-video-downloader/local/install.sh
```

Buka **http://localhost:8765**, tempel link, file langsung terunduh. Menyala otomatis setiap login.
Hapus: `bash flow-video-downloader/local/install.sh --uninstall`

## Cara cadangan: online lewat GitHub Actions

YouTube sering memblokir server GitHub, jadi cara ini butuh token dan cookies.

### Cara kerja

1. Halaman web (GitHub Pages) memicu workflow `download` di GitHub Actions lewat API.
2. Workflow menjalankan `yt-dlp` + `ffmpeg` (`scripts/fetch.sh`) dan menyimpan MP4 sebagai artifact (1 hari).
3. Halaman web mengunduh artifact itu ke komputer Anda.

### Setup sekali saja

1. Buka halaman web repo ini (Settings → Pages).
2. Buat **fine-grained token**: <https://github.com/settings/personal-access-tokens/new>
   - Repository access: *Only select repositories* → repo ini
   - Repository permissions: **Actions: Read and write**
3. Di halaman web, buka **Pengaturan GitHub**, tempel token, Simpan. Token hanya disimpan di browser Anda.

### Kalau YouTube memblokir

Server GitHub kadang ditolak YouTube ("Sign in to confirm you're not a bot").
Ekspor cookies YouTube (format Netscape `cookies.txt`) dan simpan isinya sebagai secret repo **`YT_COOKIES`**
(Settings → Secrets and variables → Actions). Sebaiknya pakai akun Google cadangan, bukan akun utama.

### Jalan manual

```bash
gh workflow run download.yml -f url="https://www.youtube.com/shorts/..." -f job_id=manual
```
