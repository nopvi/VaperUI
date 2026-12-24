# VaverUI — Anime Paper for Arch Linux + Hyprland

**Showcase site:** [docs/index.html](docs/index.html) (ready for GitHub Pages)

VaverUI is a **full UI overhaul** of EnKIUI / Forest Mint into an **anime-paper**
desktop: warm cream paper, sumi ink, vermilion accents (*hanko*), washi tape, paper-cut
cards with offset shadows, and handwritten Kalam lettering. Every surface is a native
Wayland layer-shell surface for **Hyprland 0.57+ (Lua config)** — no GNOME Shell, no
external panels.

The old `forest-mint-hyprland` / EnKIUI repo is left untouched; VaverUI is a new repo
(MIT fork) with fully rebranded package, commands, paths, and assets.

![VaverUI Anime Paper desktop with bottom bar](docs/screenshots/desktop-hud.png)

## What's new in VaverUI

- **Bottom bar by default** — horizontal bookmark-style paper bar/dock: *show desktop*
  button, workspaces 1–6, active window switcher, handwritten `VAVERUI • ANIME PAPER`
  label, date & compact clock, and control cluster (AI mic, volume, Wi-Fi, Bluetooth,
  battery, theme/preferences, control hub, power, Start menu). Bar position can be
  switched between **Bottom dock / Left edge / Right edge** in *Preferences → Bar
  position* without restarting. All HUD widgets lift above the dock automatically, and
  popovers open right above the bar.
- **Windows-style Start menu** — the app button at the right end of the dock **or tapping
  `Super` (Windows key)** opens/closes the paper menu with live search, a 6-column pinned
  tile grid, all apps from XDG `.desktop` files, plus a profile/preferences footer and
  power button. Tap `Super` uses a release bind so combos like `SUPER + R`,
  `SUPER + ALT + Space`, `SUPER + drag`, etc. keep working. Prefer wofi/fuzzel? Set
  `VAVERUI_LAUNCHER="wofi --show drun"`. See
  [docs/screenshots/start-menu.jpg](docs/screenshots/start-menu.jpg).
- **`anime-paper` theme** — warm cream paper palette `#fbf5e9`, ink `#2a2320`, vermilion
  accent `#c94f4f`, sakura secondary `#e58f9c`; plus 4 more themes + `auto`:
  `sakura-letter`, `matcha-sketch`, `midnight-manga`, `blueprint-sky`, `auto`.
- **New fonts** — **Zen Maru Gothic** (UI), **Kalam** (handwriting), **Shippori Mincho**
  (hanko/display), installed automatically to `~/.local/share/fonts/vaverui/` (OFL).
- **Mochi (Paper Bunny Spirit)** — new companion replacing the old mascot, drawn
  procedurally with Cairo; species `mochi`, skin `paper-cream`. No more Bulbasaur/Pokémon.
- **Paper HUD** — handwritten section headers with wavy underlines, ink-edged paper cards,
  washi tape stickers, calligraphy-style clock title, and paper overlays.
- **Full rebrand** — package `vaverui`; commands `vaverui`, `vaverui-prefs`,
  `vaverui-data`, `vaverui-moss`, `vaverui-uninstall`; paths `~/.local/share/vaverui`,
  `~/.config/vaverui`, `~/.cache/vaverui`; env `VAVERUI_*`; layer namespaces
  `vaverui-hud`, `vaverui-rail`, `vaverui-panel`; Hyprland fragment
  `hypr/vaverui.lua`.
- **Wallpaper & clean-licensed assets** — 1920×1080 anime paper wallpaper (paper collage +
  CC0 character stickers), ambientCG CC0 paper textures, Lucide icons (ISC), OFL fonts.
  See [`ASSETS.md`](ASSETS.md) for the full manifest.
- **Matching terminal** — kitty (`vaverui-theme.conf`) and Starship are synced
  automatically with the active theme palette, including live theme switches.

## Screenshots

| Bottom dock + HUD | Control hub |
| --- | --- |
| [![Anime Paper desktop](docs/screenshots/desktop-hud.png)](docs/screenshots/desktop-hud.png) | [![Control hub above the bar](docs/screenshots/control-hub.png)](docs/screenshots/control-hub.png) |
| **Preferences — Bar position: Bottom dock** | **Terminal sync (kitty + Starship)** |
| [![VaverUI Preferences](docs/screenshots/preferences.png)](docs/screenshots/preferences.png) | [![kitty and Starship paper theme](docs/screenshots/terminal-sync.png)](docs/screenshots/terminal-sync.png) |

| Sakura Letter | Matcha Sketch | Midnight Manga | Blueprint Sky |
| --- | --- | --- | --- |
| ![Sakura Letter](docs/screenshots/theme-sakura-letter.jpg) | ![Matcha Sketch](docs/screenshots/theme-matcha-sketch.jpg) | ![Midnight Manga](docs/screenshots/theme-midnight-manga.jpg) | ![Blueprint Sky](docs/screenshots/theme-blueprint-sky.jpg) |

## Features

- **Full-monitor HUD** on the background layer (`vaverui-hud`): large clock, weather
  (Open-Meteo), to-dos, now playing MEDIA/MPRIS, synced lyrics, focus timer,
  notifications, agenda (ICS), system meters, quick notes, GitHub contributions, RSS, AI
  box, and Mochi.
- **Paper bar/dock** (`vaverui-rail`) on bottom / left / right: workspaces 1–6, window
  switcher, date-clock, quick controls, Windows-style Start menu.
- **Start menu** (`vaverui panel apps` / `vaverui launcher`, or tap `Super`): live search
  (name, generic name, comment, keywords, fuzzy), 12 pinned tiles from `app_menu_pinned`,
  alphabetical list of all XDG apps, Preferences + Power footer, `↑`/`↓`/`Enter`/`Esc`
  navigation.
- **Paper popovers** (`vaverui-panel`): Start menu, control hub, screen recorder, volume,
  brightness, Wi-Fi, power, theme, widgets, Docker, Smart Home, Mochi, AI chat, input.
- **4-tab Preferences** (`vaverui-prefs`): General, Widgets, Moss, AI & Integrations —
  including **Bar position** picker, bar label, paper opacity, theme, and scale.
- **AI assistant** (FreeLLM/OpenAI-compatible endpoint) + optional voice commands.
- **Screen recorder** via `gpu-screen-recorder` with audio choices *Mute / System sound /
  System + mic*, FPS, and quality.
- **Live themes**: switch themes in Preferences or `vaverui theme <name>`; GTK, HUD,
  kitty, and Starship follow immediately.
- **Config hot-reload** and **Unix socket IPC** (`vaverui status`, `vaverui panel ...`).
- **100% open-licensed assets** (MIT / OFL / ISC / CC0).

## Requirements

- Arch Linux with Hyprland **0.57+** and Lua config (`hyprland.lua`).
- `python3`, `python-gobject`, `gtk3`, `gtk-layer-shell`, `python-cairo`, `python-pil`,
  `python-numpy`, `librsvg`, `rsvg-convert` (for assets), `fontconfig`.
- Optional: `kitty`, `starship`, `playerctl`, `wpctl`/`pactl`, `brightnessctl`, `nmcli`,
  `bluetoothctl`, `swaync`, `grim`, `slurp`, `awww`/`swww`, `gpu-screen-recorder`,
  `wl-clipboard`, `hyprbars` (titlebar plugin).
- `./install.sh` checks core dependencies; use `--skip-checks` to skip the check.

## Installation

```bash
# from this repo (once published) or straight from the local folder
git clone https://github.com/nopvi/VaperUI.git ~/VaverUI
cd ~/VaverUI
./install.sh
```

Or straight from this folder without cloning:

```bash
cd /home/nopvi/VaverUI
./install.sh
```

The installer will:

1. Copy the app to `~/.local/share/vaverui` and wrappers to `~/.local/bin/` (`vaverui`,
   `vaverui-prefs`, `vaverui-data`, `vaverui-moss`, `vaverui-uninstall`).
2. Install OFL fonts to `~/.local/share/fonts/vaverui/` and run `fc-cache`.
3. Seed config in `~/.config/vaverui/` (existing config is never overwritten).
4. Write `~/.config/hypr/vaverui.lua` and add `require("vaverui")` to
   `~/.config/hypr/hyprland.lua` (with `-- vaverui: begin/end` markers).
5. Add `include vaverui-theme.conf` to `kitty.conf` and sync the terminal theme
   (kitty + Starship).

After installing, start the daemon without waiting to log in again:

```bash
~/.local/bin/vaverui --daemon &
```

or reload Hyprland (`hyprctl reload`); the `vaverui.lua` fragment starts the daemon on
`hyprland.start`. If an old daemon is still running (`forest_mint`), stop it first or
disable the `require("forest-mint")` line in `hyprland.lua`.

## Using the bottom bar

- New default: `"rail_position": "bottom"` in `~/.config/vaverui/config.json`.
- Change via GUI: `vaverui prefs` → **General** tab → **Bar position** → choose
  *Bottom dock* / *Left edge* / *Right edge* → **Save & Apply**. The HUD rebuilds
  immediately.
- Change via CLI:

```bash
vaverui-prefs             # open the preferences window (or: vaverui prefs)
vaverui panel theme       # open the quick theme picker
vaverui toggle-rail       # hide / show the bar
```

Or edit `~/.config/vaverui/config.json` directly (auto-reloaded without restart):

```json
{ "rail_position": "bottom", "rail_label": "VAVERUI • ANIME PAPER" }
```

When the bar is at the bottom, the whole HUD column, AI box, Mochi, and toasts shift up
above the 54 px strip; control popovers appear above the right cluster of the bar. When
the bar returns to left/right, it becomes a vertical *paper bookmark* with a handwritten
label rotated 90°.

## CLI commands

```bash
vaverui --daemon                     # start HUD + bar
vaverui status                       # daemon JSON status
vaverui toggle-ai | toggle-focus | toggle-widgets | toggle-moss | toggle-rail
vaverui panel apps|hub|recorder|volume|brightness|wifi|power|theme|widgets|docker|smarthome|moss|ai
vaverui launcher                     # Windows-style Start menu (same as: vaverui panel apps)
vaverui prefs                        # Preferences window
vaverui panel theme                  # theme picker (anime-paper, sakura-letter, ...)
vaverui wallpaper [path]             # set + save wallpaper (restored at login; default anime-paper)
vaverui record [stop|pause|resume|status|mute|system|both]
vaverui moss pet|dance|walk|status
vaverui input <todo|note|agenda>     # add an item via the input popover
vaverui toast "message"              # show a HUD toast
vaverui reload                       # reload config.json + theme
vaverui stop                         # stop the daemon
vaverui --list-commands              # full list of IPC/CLI commands
```

Tap `Super` (Windows key) to toggle the Start menu. Example Hyprland shortcuts installed by
the fragment: `SUPER + ALT + Space` (Start menu / `vaverui launcher`), `A` (AI),
`F` (focus), `H` (widgets), `R` (control hub), `P` (preferences), `M` (Mochi pet), `comma`
(volume). In the live config, `SUPER + R` is also mapped to `vaverui launcher`.

The `vaverui wallpaper [path]` choice is stored in `wallpaper_path` in
`~/.config/vaverui/config.json`; the VaverUI daemon starts `awww-daemon`/`swww-daemon`
itself and reapplies that wallpaper at every login, so it won't revert to the old
wallpaper after reboot. If migrating from Noctalia/MYWIFEUI, make sure the legacy scripts
`~/.config/hypr/scripts/autostart.sh` and `reload-theme.sh` no longer call `awww img` with
the old state at `~/.local/state/mywife-theme/wallpaper`.

## Main configuration

`~/.config/vaverui/config.json` (hot-reload):

| Key | Default | Description |
| --- | --- | --- |
| `theme` | `anime-paper` | `anime-paper`, `sakura-letter`, `matcha-sketch`, `midnight-manga`, `blueprint-sky`, `auto` |
| `rail_position` | `bottom` | `bottom` (dock) · `left` · `right` |
| `rail_label` | `VAVERUI • ANIME PAPER` | handwritten label on the bar |
| `app_menu_pinned` | 12 apps (Firefox, Chrome, kitty, Files, ...) | list of desktop IDs/names for pinned Start menu tiles; the rest fill in automatically |
| `surface_opacity` | `0.8` | paper card opacity in the HUD |
| `city` | `Pune` | Open-Meteo weather city |
| `github_username` | `nopvi` | GitHub contributions widget |
| `moss` | `{"name":"Mochi","species":"mochi","skin":"paper-cream",...}` | Mochi companion |
| `moss_enabled` | `true` | show Mochi |
| `widgets` | all `true` | turn individual widgets off with `false` |
| `recorder_audio` | `system` | audio source for screen recording: `mute` / `system` / `both` |

## Backup before the changes

Before VaverUI was installed, the desktop configs and old repo were backed up to:

```
/home/nopvi/Backups/pre-vaverui-20261224-051550/
```

It contains: `desktop-configs.tar.zst` (desktop configs), `forest-mint-hyprland-repo.tar.zst`
(old repo), `screenshot-before.png`, `hyprctl` JSON, package/font lists, and
`SHA256SUMS`. To restore:

```bash
# restore desktop configs (careful: overwrites current config)
cd /home/nopvi/Backups/pre-vaverui-20261224-051550
sha256sum -c SHA256SUMS
tar --zstd -xf desktop-configs.tar.zst -C ~
# restore the old repo if needed
tar --zstd -xf forest-mint-hyprland-repo.tar.zst -C /home/nopvi
```

The original repo `/home/nopvi/forest-mint-hyprland` is still intact at commit `bada2df`.

## Uninstall

```bash
vaverui-uninstall
# or
~/.local/share/vaverui/uninstall.sh
```

The uninstaller removes the package, wrappers, VaverUI fonts, the `vaverui.lua` fragment,
the `require("vaverui")` line, the kitty include, and (optionally) `~/.config/vaverui`.

## Repository structure

```
vaverui/            Python package: app, hud, rail, panels, prefs, themes, terminal, moss_render, ...
assets/             wallpaper, paper textures, washi, Lucide icons, OFL fonts, weather icons, CC0 art
bin/                wrappers: vaverui, vaverui-prefs, vaverui-data, vaverui-moss
hypr/               Hyprland fragment vaverui.lua + hyprbars build script
data/               sample agenda.ics, todos.json, notes.json, memory.json
docs/               static showcase site + screenshots
tests/              unittest suite (48 tests)
tools/              build_wallpaper.py (regenerate wallpaper/overlays/stickers)
install.sh          idempotent installer
uninstall.sh        uninstaller
config.json         default configuration
ASSETS.md           asset manifest & attribution
LICENSE             MIT (EnKIUI © 2026 Chetan Upare; VaverUI © 2026 nopvi)
```

## License & credits

- **Code:** MIT — see [`LICENSE`](LICENSE).
- **Forked from:** [EnKIUI](https://github.com/nopvi/EnKIUI) by Chetan Upare (MIT).
- **Fonts:** Zen Maru Gothic, Kalam, Shippori Mincho — SIL OFL 1.1.
- **Icons:** Lucide — ISC.
- **Paper textures:** ambientCG — CC0.
- **Sticker illustration:** Anime girl by publicdomainq.net via Wikimedia Commons — CC0.
- Full details: [`ASSETS.md`](ASSETS.md).
