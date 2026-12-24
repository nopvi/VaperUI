# VaverUI — Anime Paper untuk Arch Linux + Hyprland

**Situs pameran:** [docs/index.html](docs/index.html) (siap dipublikasikan lewat GitHub Pages)

VaverUI adalah **rombak UI total (full UI overhaul)** dari EnKIUI / Forest Mint menjadi
desktop bertema **anime-paper**: kertas krem hangat, tinta sumi, aksen merah vermilion
(*hanko*), pita washi, kartu bergaya potongan kertas dengan bayangan offset, dan tulisan
tangan Kalam. Semua permukaan adalah layer-shell Wayland asli untuk **Hyprland 0.57+ (config
Lua)** — tanpa GNOME Shell, tanpa panel eksternal.

Repo lama `forest-mint-hyprland` / EnKIUI tidak diubah; VaverUI adalah repositori baru
(fork MIT) dengan paket, perintah, path, dan aset yang di-rebrand penuh.

![Desktop VaverUI Anime Paper dengan bar bawah](docs/screenshots/desktop-hud.png)

## Yang baru di VaverUI

- **Bar di bawah (default)** — paper bar/dock horizontal ala *bookmark*: tombol *show desktop*,
  workspace 1–6, pengalih jendela aktif, label tulisan tangan `VAVERUI • ANIME PAPER`,
  tanggal & jam ringkas, lalu klaster kontrol (AI mic, volume, Wi-Fi, Bluetooth, baterai,
  tema/preferensi, control hub, power, Start menu). Posisi bar bisa diganti
  **Bottom dock / Left edge / Right edge** dari *Preferences → Bar position* tanpa restart.
  Semua widget HUD otomatis naik di atas dock, dan popover muncul tepat di atas bar.
- **Start menu ala Windows** — tombol aplikasi di ujung kanan dock **atau tap tombol
  `Super` (Windows key)** membuka/menutup menu kertas dengan kotak pencarian langsung, grid
  tile *pinned* 6 kolom, daftar semua aplikasi dari `.desktop` XDG, serta footer
  profil/preferensi dan tombol power. Tap `Super` memakai bind rilis sehingga kombinasi
  `SUPER + R`, `SUPER + ALT + Space`, `SUPER + drag`, dll. tetap berjalan normal. Ingin
  tetap memakai wofi/fuzzel? Setel `VAVERUI_LAUNCHER="wofi --show drun"`. Detail di
  [docs/screenshots/start-menu.jpg](docs/screenshots/start-menu.jpg).
- **Tema `anime-paper`** — palet kertas krem `#fbf5e9`, tinta `#2a2320`, aksen vermilion
  `#c94f4f`, sekunder sakura `#e58f9c`; ditambah 4 tema lain + `auto`:
  `sakura-letter`, `matcha-sketch`, `midnight-manga`, `blueprint-sky`, `auto`.
- **Font baru** — **Zen Maru Gothic** (UI), **Kalam** (tulisan tangan), **Shippori Mincho**
  (hanko/display), dipasang otomatis ke `~/.local/share/fonts/vaverui/` (OFL).
- **Mochi (Paper Bunny Spirit)** — kompanion pengganti maskot lama, digambar prosedural
  dengan Cairo; spesies `mochi`, skin `paper-cream`. Tidak ada lagi Bulbasaur/Pokémon.
- **HUD kertas** — header bagian tulisan tangan dengan garis bawah bergelombang, kartu kertas
  bertepi tinta, stiker selotip washi, judul jam bergaya kaligrafi, dan overlay kertas.
- **Rebrand penuh** — paket `vaverui`; perintah `vaverui`, `vaverui-prefs`, `vaverui-data`,
  `vaverui-moss`, `vaverui-uninstall`; path `~/.local/share/vaverui`, `~/.config/vaverui`,
  `~/.cache/vaverui`; env `VAVERUI_*`; namespace layer `vaverui-hud`, `vaverui-rail`,
  `vaverui-panel`; fragmen Hyprland `hypr/vaverui.lua`.
- **Wallpaper & aset berlisensi bersih** — wallpaper anime paper 1920×1080 (kolase kertas +
  stiker karakter CC0), tekstur kertas CC0 ambientCG, ikon Lucide (ISC), font OFL. Lihat
  [`ASSETS.md`](ASSETS.md) untuk manifest lengkap.
- **Terminal ikut bertema** — kitty (`vaverui-theme.conf`) dan Starship di-sinkronkan otomatis
  ke palet tema aktif, termasuk saat tema diganti live.

## Tangkapan layar

| Bottom dock + HUD | Control hub |
| --- | --- |
| [![Desktop Anime Paper](docs/screenshots/desktop-hud.png)](docs/screenshots/desktop-hud.png) | [![Control hub di atas bar](docs/screenshots/control-hub.png)](docs/screenshots/control-hub.png) |
| **Preferences — Bar position: Bottom dock** | **Terminal sync (kitty + Starship)** |
| [![Preferences VaverUI](docs/screenshots/preferences.png)](docs/screenshots/preferences.png) | [![kitty dan Starship paper theme](docs/screenshots/terminal-sync.png)](docs/screenshots/terminal-sync.png) |

| Sakura Letter | Matcha Sketch | Midnight Manga | Blueprint Sky |
| --- | --- | --- | --- |
| ![Sakura Letter](docs/screenshots/theme-sakura-letter.jpg) | ![Matcha Sketch](docs/screenshots/theme-matcha-sketch.jpg) | ![Midnight Manga](docs/screenshots/theme-midnight-manga.jpg) | ![Blueprint Sky](docs/screenshots/theme-blueprint-sky.jpg) |

## Fitur

- **HUD penuh monitor** di layer background (`vaverui-hud`): jam besar, cuaca (Open-Meteo),
  to-do, now playing MEDIA/MPRIS, lirik sinkron, focus timer, notifikasi, agenda (ICS),
  meter sistem, catatan cepat, kontribusi GitHub, RSS, kotak AI, dan Mochi.
- **Paper bar/dock** (`vaverui-rail`) di bawah / kiri / kanan: workspace 1–6, pengalih
  jendela, tanggal-jam, kontrol cepat, Start menu ala Windows.
- **Start menu** (`vaverui panel apps` / `vaverui launcher`, atau tap `Super`): pencarian
  live (nama, generik, komentar, keyword, fuzzy), 12 tile pinned dari `app_menu_pinned`,
  daftar alfabetis semua aplikasi XDG, footer Preferences + Power, navigasi
  `↑`/`↓`/`Enter`/`Esc`.
- **Popover kertas** (`vaverui-panel`): Start menu, control hub, perekam layar, volume,
  kecerahan, Wi-Fi, power, tema, widget, Docker, Smart Home, Mochi, AI chat, input.
- **Preferences 4 tab** (`vaverui-prefs`): General, Widgets, Moss, AI & Integrations —
  termasuk pemilih **Bar position**, label bar, opasitas kertas, tema, dan skala.
- **Asisten AI** (FreeLLM/OpenAI-compatible endpoint) + perintah suara opsional.
- **Perekam layar** via `gpu-screen-recorder` dengan pilihan audio *Mute / System sound /
  System + mic*, FPS, dan kualitas.
- **Tema live**: ganti tema di Preferences atau `vaverui theme <nama>`; GTK, HUD, kitty, dan
  Starship langsung mengikuti.
- **Hot-reload config** dan **IPC Unix socket** (`vaverui status`, `vaverui panel ...`).
- **100% aset berlisensi terbuka** (MIT / OFL / ISC / CC0).

## Kebutuhan

- Arch Linux dengan Hyprland **0.57+** dan config Lua (`hyprland.lua`).
- `python3`, `python-gobject`, `gtk3`, `gtk-layer-shell`, `python-cairo`, `python-pil`,
  `python-numpy`, `librsvg`, `rsvg-convert` (untuk aset), `fontconfig`.
- Opsional: `kitty`, `starship`, `playerctl`, `wpctl`/`pactl`, `brightnessctl`, `nmcli`,
  `bluetoothctl`, `swaync`, `grim`, `slurp`, `awww`/`swww`, `gpu-screen-recorder`,
  `wl-clipboard`, `hyprbars` (plugin titlebar).
- `./install.sh` memeriksa dependensi inti; gunakan `--skip-checks` untuk melewati pemeriksaan.

## Instalasi

```bash
# dari repo ini (setelah dipublikasikan) atau langsung dari folder lokal
git clone https://github.com/nopvi/VaverUI.git ~/VaverUI
cd ~/VaverUI
./install.sh
```

Atau dari folder ini tanpa clone:

```bash
cd /home/nopvi/VaverUI
./install.sh
```

Installer akan:

1. Menyalin aplikasi ke `~/.local/share/vaverui` dan wrapper ke `~/.local/bin/` (`vaverui`,
   `vaverui-prefs`, `vaverui-data`, `vaverui-moss`, `vaverui-uninstall`).
2. Memasang font OFL ke `~/.local/share/fonts/vaverui/` dan menjalankan `fc-cache`.
3. Menyemai config di `~/.config/vaverui/` (tidak menimpa config yang sudah ada).
4. Menulis `~/.config/hypr/vaverui.lua` dan menambahkan `require("vaverui")` ke
   `~/.config/hypr/hyprland.lua` (dengan penanda `-- vaverui: begin/end`).
5. Menambahkan `include vaverui-theme.conf` ke `kitty.conf` dan menyinkronkan tema
   terminal (kitty + Starship).

Setelah terpasang, mulai daemon tanpa menunggu relogin:

```bash
~/.local/bin/vaverui --daemon &
```

atau reload Hyprland (`hyprctl reload`); fragmen `vaverui.lua` akan menjalankan daemon saat
`hyprland.start`. Bila masih ada daemon lama (`forest_mint`), hentikan dulu atau nonaktifkan
baris `require("forest-mint")` di `hyprland.lua`.

## Menggunakan bar di bawah

- Default baru: `"rail_position": "bottom"` di `~/.config/vaverui/config.json`.
- Ubah lewat GUI: `vaverui prefs` → tab **General** → **Bar position** → pilih
  *Bottom dock* / *Left edge* / *Right edge* → **Save & Apply**. HUD langsung dibangun ulang.
- Ubah lewat CLI:

```bash
vaverui-prefs             # buka jendela preferensi (atau: vaverui prefs)
vaverui panel theme       # buka pemilih tema cepat
vaverui toggle-rail       # sembunyikan / tampilkan bar
```

Atau edit langsung `~/.config/vaverui/config.json` (tersimpan otomatis tanpa restart):

```json
{ "rail_position": "bottom", "rail_label": "VAVERUI • ANIME PAPER" }
```

Saat bar berada di bawah, seluruh kolom HUD, kotak AI, Mochi, dan toast bergeser naik di atas
strip 54 px; popover kontrol muncul di atas klaster kanan bar. Saat bar dikembalikan ke
kiri/kanan, ia kembali menjadi *paper bookmark* vertikal dengan label tulisan tangan yang
diputar 90°.

## Perintah CLI

```bash
vaverui --daemon                     # jalankan HUD + bar
vaverui status                       # status JSON daemon
vaverui toggle-ai | toggle-focus | toggle-widgets | toggle-moss | toggle-rail
vaverui panel apps|hub|recorder|volume|brightness|wifi|power|theme|widgets|docker|smarthome|moss|ai
vaverui launcher                     # Start menu ala Windows (sama dengan: vaverui panel apps)
vaverui prefs                        # jendela Preferences
vaverui panel theme                  # pemilih tema (anime-paper, sakura-letter, ...)
vaverui wallpaper [path]             # pasang + simpan wallpaper (dipakai ulang saat login; default anime-paper)
vaverui record [stop|pause|resume|status|mute|system|both]
vaverui moss pet|dance|walk|status
vaverui input <todo|note|agenda>     # tambah item lewat input popover
vaverui toast "pesan"                # tampilkan toast HUD
vaverui reload                       # muat ulang config.json + tema
vaverui stop                         # hentikan daemon
vaverui --list-commands              # daftar lengkap perintah IPC/CLI
```

Tap tombol `Super` (Windows key) membuka/menutup Start menu. Contoh pintasan Hyprland yang
dipasang fragmen: `SUPER + ALT + Space` (Start menu / `vaverui launcher`), `A` (AI),
`F` (focus), `H` (widget), `R` (control hub), `P` (preferensi), `M` (pet Mochi), `comma`
(volume). Di konfigurasi live ini, `SUPER + R` juga diarahkan ke `vaverui launcher`.

Pilihan `vaverui wallpaper [path]` disimpan ke `wallpaper_path` di
`~/.config/vaverui/config.json`; daemon VaverUI menyalakan `awww-daemon`/`swww-daemon`
sendiri dan menerapkan ulang wallpaper itu setiap login, jadi tidak kembali ke wallpaper
lama setelah reboot. Jika bermigrasi dari Noctalia/MYWIFEUI, pastikan skrip lama
`~/.config/hypr/scripts/autostart.sh` dan `reload-theme.sh` tidak lagi memanggil `awww img`
dengan state lama `~/.local/state/mywife-theme/wallpaper`.

## Konfigurasi utama

`~/.config/vaverui/config.json` (hot-reload):

| Key | Default | Keterangan |
| --- | --- | --- |
| `theme` | `anime-paper` | `anime-paper`, `sakura-letter`, `matcha-sketch`, `midnight-manga`, `blueprint-sky`, `auto` |
| `rail_position` | `bottom` | `bottom` (dock) · `left` · `right` |
| `rail_label` | `VAVERUI • ANIME PAPER` | label tulisan tangan pada bar |
| `app_menu_pinned` | 12 app (Firefox, Chrome, kitty, Files, ...) | daftar desktop ID/nama untuk tile pinned Start menu; sisanya mengisi otomatis |
| `surface_opacity` | `0.8` | opasitas kartu kertas HUD |
| `city` | `Pune` | kota cuaca Open-Meteo |
| `github_username` | `nopvi` | widget kontribusi GitHub |
| `moss` | `{"name":"Mochi","species":"mochi","skin":"paper-cream",...}` | kompanion Mochi |
| `moss_enabled` | `true` | tampilkan Mochi |
| `widgets` | semua `true` | matikan widget tertentu dengan `false` |
| `recorder_audio` | `system` | `mute` / `system` / `both` |

## Backup sebelum perubahan

Sebelum VaverUI dipasang, konfigurasi desktop dan repo lama dicadangkan ke:

```
/home/nopvi/Backups/pre-vaverui-20261224-051550/
```

Isinya: `desktop-configs.tar.zst` (config desktop), `forest-mint-hyprland-repo.tar.zst`
(repo lama), `screenshot-before.png`, JSON `hyprctl`, daftar paket/font, dan `SHA256SUMS`.
Untuk memulihkan:

```bash
# pulihkan config desktop (hati-hati: menimpa config saat ini)
cd /home/nopvi/Backups/pre-vaverui-20261224-051550
sha256sum -c SHA256SUMS
tar --zstd -xf desktop-configs.tar.zst -C ~
# pulihkan repo lama bila perlu
tar --zstd -xf forest-mint-hyprland-repo.tar.zst -C /home/nopvi
```

Repo asli `/home/nopvi/forest-mint-hyprland` tetap utuh di commit `bada2df`.

## Uninstall

```bash
vaverui-uninstall
# atau
~/.local/share/vaverui/uninstall.sh
```

Uninstaller menghapus paket, wrapper, font VaverUI, fragmen `vaverui.lua`, baris
`require("vaverui")`, include kitty, dan (opsional) config `~/.config/vaverui`.

## Struktur repositori

```
vaverui/            paket Python: app, hud, rail, panels, prefs, themes, terminal, moss_render, ...
assets/             wallpaper, tekstur kertas, washi, ikon Lucide, font OFL, ikon cuaca, art CC0
bin/                wrapper: vaverui, vaverui-prefs, vaverui-data, vaverui-moss
hypr/               fragmen Hyprland vaverui.lua + skrip build hyprbars
data/               agenda.ics, todos.json, notes.json, memory.json contoh
docs/               situs pameran statis + screenshot
tests/              test suite unittest (47 tes)
tools/              build_wallpaper.py (regenerasi wallpaper/overlay/stiker)
install.sh          installer idempoten
uninstall.sh        uninstaller
config.json         konfigurasi default
ASSETS.md           manifest & atribusi aset
LICENSE             MIT (EnKIUI © 2026 Chetan Upare; VaverUI © 2026 nopvi)
```

## Lisensi & kredit

- **Kode:** MIT — lihat [`LICENSE`](LICENSE).
- **Fork dari:** [EnKIUI](https://github.com/nopvi/EnKIUI) oleh Chetan Upare (MIT).
- **Font:** Zen Maru Gothic, Kalam, Shippori Mincho — SIL OFL 1.1.
- **Ikon:** Lucide — ISC.
- **Tekstur kertas:** ambientCG — CC0.
- **Ilustrasi stiker:** Anime girl oleh publicdomainq.net via Wikimedia Commons — CC0.
- Detail lengkap: [`ASSETS.md`](ASSETS.md).
