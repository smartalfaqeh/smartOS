# FaqehOS: kit pembinaan (prototaip v0.3)

Sistem pengendalian dengan AI di terasnya. Asas: Debian 13; desktop labwc + taskbar waybar; shell web FaqehOS;
Faqeh Store, My Faqeh App (Make a Software), pengurus fail, Pengurus Tugas, Tetapan gaya Windows, enjin AI berantai,
Blender bersambung, Claude Desktop/Code automatik, Stripe (pilihan), keselamatan berlapis.

## Bina ISO
- Awan: muat naik SEMUA kandungan kit ke repositori GitHub (termasuk `.github/workflows/build-iso.yml`), tab Actions → "Bina ISO FaqehOS" → Run workflow.
  Jika repositori anda mengandungi fail versi lama, `build.sh` membuang sisa nama lama secara automatik.
- Mesin sendiri: `sudo ./build.sh` (Debian 13) atau `docker run --rm --privileged -v "$PWD":/work -w /work debian:trixie bash ./build.sh`
- USB portable (Linux): `sudo ./make-usb.sh faqehos.iso /dev/sdX`. VM: VirtualBox, 4 GB RAM, EFI, VMSVGA 128 MB, 3D acceleration.

## Tetapan pembangun (sebelum membina)
Edit `iso/config/includes.chroot_after_packages/opt/faqehos/service/branding.json`:
- `donate_url`: Stripe Payment Link anda (butang Derma). Aktifkan kad dan FPX dalam Stripe untuk MYR.
- `update_repo`: `pemilik/nama-repositori` GitHub anda (untuk semakan kemas kini).
- `VERSION` (sebelah fail itu): naikkan nombor versi setiap keluaran, dan tag keluaran GitHub sebagai `v0.3.1` dsb.
Lihat `docs/SETUP.md` untuk langkah penuh.

## Apa yang ada (v0.4)
- **Boot:** menu GRUB/BIOS disembunyikan → Plymouth (logo FaqehOS, cahaya turquoise, kilauan emas) → bunyi mula + intro 3D (dilangkau jika WebGL tiada/perlahan) → desktop.
- **Bar tugas:** butang logo (Menu Mula), tetingkap berbilang, klik kanan butang logo/jam/bunyi/kosong = menu (Pengurus Tugas, **Sesuaikan bar tugas**: kedudukan atas/bawah, saiz, ikon), klik bunyi/rangkaian/bateri = **Tetapan pantas** (Wi-Fi, Bluetooth, SIM, Hotspot, bunyi, kecerahan).
  Semua popup melalui `faqehos-ui` yang mencatat ke `~/ui.log` dan jatuh balik ke tetingkap biasa jika layer-shell gagal.
- **Bunyi sistem:** bunyi mula dan matikan (boleh dimatikan dalam Tetapan → Personalisasi).
- **AI tempatan (terbina dalam):** Qwen2.5-Coder-1.5B melalui llama.cpp. Digunakan automatik apabila API berbayar tiada atau kuota habis (sandaran terakhir dalam rantaian). Dimulakan apabila diperlukan, berhenti selepas 8 minit rehat, keutamaan rendah, semakan RAM.
  **Penjaga AI**: semak app buatan AI, mesej spam/phishing dan skrip mencurigakan secara tempatan (heuristik + AI). Realistik: 1.5B sesuai untuk tugas ringkas, bukan setanding Claude/GPT.
- **Enam aplikasi Craft terbina dalam** (PdfCraft, WordCraft, GridCraft, PhotoCraft, SoundCraft, Craft Anything; keluaran Linux rasmi ArtCraft, MIT atau Apache-2.0) dalam Faqeh Store dan Menu Mula. Dimuat turun semasa build oleh `tools/fetch-assets.py`.
- **Sambungan:** Wi-Fi (imbas/sambung/lupa), mod pesawat, Hotspot (dikesan jika adaptor menyokong AP), data SIM (ModemManager, APN/PIN), Bluetooth (imbas/pasang/sambung), printer (cari USB/rangkaian, tambah tanpa pemacu, cetak ujian), masa/tarikh/NTP, zon waktu automatik (IP) atau manual.
- Desktop, Tetapan gaya Windows (12 halaman), Faqeh Store, My Faqeh App, pengurus fail, Pengurus Tugas, Stripe, Claude Desktop/Code automatik, keselamatan berlapis: seperti v0.3.

## Mesra pengguna Windows dan Android
- Pintasan Windows: Win+Ruang (Mula), Win+E (Fail), Win+D (desktop), Win+I (Tetapan), Win+A (Tetapan pantas), Win+kiri/kanan (snap), Alt+Tab, Alt+F4, Ctrl+Shift+Esc (Pengurus Tugas), Print/Shift+Print (tangkapan skrin).
- Gaya Android: Tetapan pantas dengan jubin dan peluncur, ikon desktop diseret dengan tekan lama, menu tekan lama, sasaran sentuh lebih besar, susun atur responsif.
- Aplikasi Windows melalui Wine/Bottles/Lutris/Steam (Faqeh Store). Aplikasi Android (Waydroid) belum disertakan: kernel Debian lalai tidak menyertakan modul binder.

## Ujian
`python3 tests/selftest.py` (122 ujian servis dan konfigurasi, termasuk AI tempatan melalui pelayan llama palsu). `npm install jsdom && node tests/ui_test.js` (62 ujian UI).

## Status jujur
Diuji di sandbox: servis, semua paparan UI (jsdom), terjemahan, pengurus fail, rantaian AI, Stripe (validasi/penyembunyian kunci), sintaks semua konfigurasi dan skrip.
BELUM diuji pada VM/perkakasan: labwc/waybar/gtk-layer-shell, **popup Menu Mula/Kuasa/klik kanan selepas pembaikan saiz**, bunyi, llama.cpp+Qwen sebenar (model 1.1 GB), aplikasi Craft (GPU/wgpu), Wi-Fi/hotspot/SIM/Bluetooth/printer sebenar, tetingkap popup bersaiz tetap, intro 3D (WebGL) dalam WebKitGTK, boot senyap + retain-splash,
grub/syslinux disembunyikan, Calamares + firstboot, pemasangan Claude Desktop, Flatpak, ClamAV, panggilan API sebenar (AI, Stripe).
Jangkakan beberapa pusingan pembaikan.

## Diagnosis skrin gelap (daripada rakaman anda)
Rakaman menunjukkan serpihan jubin menu mula di tengah desktop, kemudian skrin gelap. Punca yang paling sepadan: tetingkap lutsinar skrin penuh (menu mula/kuasa)
tidak dilukis semula dengan betul dalam WebKitGTK tanpa pecutan grafik, dan tersangkut di atas segala-galanya. Pembetulan: semua tetingkap popup kini OPAK dan bersaiz tetap;
`faqehos-watch` memulakan semula desktop/bar yang terhenti dan merekod kesihatan ke `~/health.log`; earlyoom dilindungi daripada mematikan desktop; `consoleblank=0`.
Punca tidak dapat disahkan 100% tanpa menguji pada VM. Jika berulang, hantar `~/health.log`, `~/labwc.log` dan `~/desktop.log`.

## Had diketahui
- Mod live: perubahan hilang selepas reboot (melainkan USB persistence). Faqeh Store dan Claude Desktop memerlukan ruang cakera (>= 1.8 GB / 2.5 GB); dalam live ia akan menolak dengan mesej jelas.
- Faqeh Hello, Mod Pelayan dan pasaran jual-beli (Stripe Connect) belum dibina: lihat `docs/FASA3.md`.
- "Tersembunyi Linux" hanya pada jenama dan antara muka; kernel dan komponen sumber terbuka kekal (lesen dipaparkan dalam Tentang).
- Kemas kini versi FaqehOS (shell/servis) melalui GitHub belum disediakan sepenuhnya: butang semak sedia, aplikasi kemas kini melalui apt/Flatpak sahaja. Lihat `docs/SETUP.md`.
