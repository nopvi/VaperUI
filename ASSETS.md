# Aset & Lisensi VaverUI

Semua aset visual dan font yang dibundel di `assets/` berasal dari sumber berlisensi
terbuka yang mengizinkan redistribusi dan modifikasi. Tidak ada aset anime berhak cipta
pihak ketiga, sprite Pokémon, atau karya berlisensi ketat yang dibundel di repositori ini.

## Ringkasan lisensi

| Kategori | Aset | Lisensi | Berkas lisensi |
| --- | --- | --- | --- |
| Kode & UI | VaverUI (fork dari EnKIUI © 2026 Chetan Upare) | MIT | `LICENSE` |
| Font UI | **Zen Maru Gothic** (Regular, Medium, Bold, Black) | SIL Open Font License 1.1 | `assets/fonts/licenses/OFL-ZenMaruGothic.txt` |
| Font tulisan tangan | **Kalam** (Regular, Bold) | SIL Open Font License 1.1 | `assets/fonts/licenses/OFL-Kalam.txt` |
| Font aksen / hanko | **Shippori Mincho** (Bold) | SIL Open Font License 1.1 | `assets/fonts/licenses/OFL-ShipporiMincho.txt` |
| Ikon | **Lucide Icons** (subset SVG di `assets/icons/lucide/`) | ISC | `assets/icons/lucide/LICENSE` |
| Tekstur kertas | **ambientCG** Paper001, Paper004, Paper006 | CC0 1.0 | `assets/textures/` (lihat di bawah) |
| Ilustrasi karakter | **Anime girl – publicdomainq.net** via Wikimedia Commons | CC0 / Public Domain | `assets/art/` |
| Wallpaper, overlay, washi, cuaca, kompanion | Dibuat khusus untuk VaverUI | MIT (kode repo) | — |

## Sumber & atribusi

### Font (Google Fonts / SIL OFL 1.1)

- **Zen Maru Gothic** — The Zen Maru Gothic Project Authors
  <https://github.com/googlefonts/zen-marugothic> · <https://fonts.google.com/specimen/Zen+Maru+Gothic>
- **Kalam** — Indian Type Foundry
  <https://github.com/google/fonts/tree/main/ofl/kalam> · <https://fonts.google.com/specimen/Kalam>
- **Shippori Mincho** — The Shippori Mincho Project Authors
  <https://github.com/fontdasu/ShipporiMincho> · <https://fonts.google.com/specimen/Shippori+Mincho>

Berkas lisensi lengkap disimpan di `assets/fonts/licenses/`. Font juga dipasang ke
`~/.local/share/fonts/vaverui/` oleh `./install.sh` agar dapat dipakai oleh GTK, Cairo/Pango,
kitty, dan aplikasi lain di sistem.

### Ikon (Lucide, ISC)

- <https://lucide.dev> · <https://github.com/lucide-icons/lucide>
- Subset ikon SVG di `assets/icons/lucide/` dirender oleh HUD (Cairo/GdkPixbuf) dan panel GTK.
- Lisensi ISC lengkap: `assets/icons/lucide/LICENSE`.

### Tekstur kertas (ambientCG, CC0 1.0)

- <https://ambientcg.com/view?id=Paper001> — tekstur kertas polos
- <https://ambientcg.com/view?id=Paper004> — kertas krem/ivory
- <https://ambientcg.com/view?id=Paper006> — kertas kraft
- <https://docs.ambientcg.com/license/> — CC0 1.0 Universal (domain publik)

Turunan yang dibundel (di-olah ulang menjadi tile/overlay untuk UI):

- `assets/textures/paper-fiber.png`, `paper-ivory-tile.png`, `paper-kraft-tile.png`,
  `paper-corrugated-tile.png` — dari Paper001/Paper004/Paper006.
- `assets/textures/washi-coral.png`, `washi-sakura.png`, `washi-matcha.png`,
  `washi-indigo.png` — pola selotip washi prosedural (MIT, dibuat untuk VaverUI).

### Ilustrasi karakter (CC0 / domain publik)

- **Anime girl** oleh publicdomainq.net, diunggah ke Wikimedia Commons dengan lisensi
  CC0 1.0 / Public Domain:
  <https://commons.wikimedia.org/wiki/File:Anime_girl_publicdomainq.png>
  (lisensi CC0: <https://creativecommons.org/publicdomain/zero/1.0/>)
- `assets/art/anime-girl-cc0.png` — berkas asli yang diunduh.
- `assets/art/anime-girl-sticker.png` — potongan stiker berbingkai kertas putih yang dibuat
  dari berkas di atas untuk kolase wallpaper Anime Paper.
- Tidak ada karakter anime/IP berhak cipta yang digunakan.

### Karya orisinal VaverUI

Dibuat langsung untuk repositori ini (MIT):

- `assets/wallpaper-anime-paper.png` — wallpaper 1920×1080 kolase kertas (skrip pembuat:
  `tools/build_wallpaper.py`; menggunakan tekstur CC0 dan stiker CC0 di atas).
- `assets/scrim-overlay.png` dan `assets/scrim-overlay-dark.png` — overlay kertas untuk HUD.
- `assets/weather-*.svg` — enam ikon cuaca gambar tangan.
- **Mochi (Paper Bunny Spirit)** — kompanion yang digambar secara prosedural dengan Cairo
  oleh `vaverui/moss_render.py`; tidak ada sprite eksternal.
- `assets/textures/washi-*.png` — selotip washi prosedural.

## Aset yang dihapus dari EnKIUI / Forest Mint

VaverUI adalah fork yang di-rebrand dan dirombak total. Aset berikut **tidak** ikut dibundel:

- Sprite dan maskot **Bulbasaur / Pokémon** (dan seluruh penyebutan spesies/skin `bulbasaur`).
- Wallpaper, ikon, cuaca, dan gambar anime/IP berlisensi tidak jelas dari repositori lama.
- Screenshot lama dan dokumentasi EnKIUI/Forest Mint (diganti dengan tangkapan layar baru).

## Lisensi proyek

Kode sumber VaverUI dilisensikan di bawah **MIT License** — lihat `LICENSE`.
Hak cipta asli EnKIUI © 2026 Chetan Upare dipertahankan; modifikasi VaverUI dan tema
Anime Paper © 2026 nopvi.
