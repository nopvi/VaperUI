#!/usr/bin/env bash
# VaverUI HUD + rail — installer for Arch Linux + Hyprland.
#
# Installs into the user's home only (no root required):
#   ~/.local/share/vaverui   application files
#   ~/.local/bin/vaverui*             command wrappers
#   ~/.config/vaverui                 configuration + data (seeded, never overwritten)
#   ~/.config/hypr/vaverui.lua        Hyprland fragment: autostart, floating windows,
#                                         mouse-draggable titlebar loader, rules, keybinds
#   ~/.local/share/fonts/vaverui            bundled OFL fonts (Zen Maru Gothic / Kalam)
#   ~/.config/hypr/hyprland.lua           adds `require("vaverui")` (backed up first)
#
# The live Hyprland session is NOT reloaded automatically.  After installing,
# either run `vaverui --daemon` right away or reload Hyprland when ready
# (the fragment starts the daemon automatically on next login).
set -euo pipefail

SRC_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/vaverui"
BIN_DIR="$HOME/.local/bin"
CONFIG_DIR="${VAVERUI_CONFIG_DIR:-$HOME/.config/vaverui}"
HYPR_DIR="$HOME/.config/hypr"
WITH_HYPR=1
SKIP_CHECKS=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Options:
  --no-hypr       Do not touch ~/.config/hypr (no autostart/rules/keybinds)
  --skip-checks   Skip the Python/GTK dependency check
  -h, --help      Show this help

Everything is installed under $HOME.  Existing configuration, todos, notes and
calendar data in ~/.config/vaverui are preserved.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --no-hypr) WITH_HYPR=0 ;;
    --skip-checks) SKIP_CHECKS=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "install.sh: unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

say()  { printf '  %s\n' "$*"; }
head1() { printf '\n== %s\n' "$*"; }

# ---------------------------------------------------------------- dependency check
if [ "$SKIP_CHECKS" -eq 0 ]; then
  head1 "Checking dependencies"
  missing=""
  command -v python3 >/dev/null 2>&1 || missing="$missing python python-gobject gtk3 gtk-layer-shell python-cairo python-pillow"
  if [ -z "$missing" ]; then
    if ! python3 - <<'PY' >/dev/null 2>&1
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gtk, Gdk, GtkLayerShell, GLib, Pango, PangoCairo  # noqa: F401
import cairo  # noqa: F401
import PIL  # noqa: F401
PY
    then
      missing="python-gobject gtk3 gtk-layer-shell python-cairo python-pillow"
    fi
  fi
  if [ -n "$missing" ]; then
    echo "install.sh: missing required packages:$missing" >&2
    echo "Install them on Arch with:" >&2
    echo "  sudo pacman -S --needed$missing" >&2
    echo "(re-run with --skip-checks to bypass this check)" >&2
    exit 1
  fi
  say "Python 3 + GTK3 + gtk-layer-shell + Cairo + Pillow: OK"

  optional_missing=""
  for c in hyprctl playerctl wpctl nmcli bluetoothctl brightnessctl swaync-client \
           ffmpeg gpu-screen-recorder gsr-cli wofi rofi fuzzel fontconfig curl docker; do
    command -v "$c" >/dev/null 2>&1 || optional_missing="$optional_missing $c"
  done
  python3 -c 'import pykakasi' >/dev/null 2>&1 || optional_missing="$optional_missing python-pykakasi"
  fc-list :lang=ja 2>/dev/null | grep -q . || optional_missing="$optional_missing ttf-vlgothic"
  [ -n "$optional_missing" ] && say "Optional tools not found:$optional_missing (features using them stay disabled/fallback)"
fi

# ---------------------------------------------------------------- copy application
head1 "Installing application to $APP_DIR"
if [ "$SRC_DIR" != "$APP_DIR" ]; then
  rm -rf "$APP_DIR"
  mkdir -p "$APP_DIR"
  for item in vaverui bin assets data config.json LICENSE README.md hypr uninstall.sh; do
    [ -e "$SRC_DIR/$item" ] || continue
    cp -a "$SRC_DIR/$item" "$APP_DIR/$item"
  done
  find "$APP_DIR" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
  find "$APP_DIR/vaverui" -maxdepth 1 -type f -name '*.pyc' -delete 2>/dev/null || true
else
  say "already running from the install directory; keeping files in place"
fi
chmod +x "$APP_DIR"/bin/vaverui* "$APP_DIR"/install.sh "$APP_DIR"/uninstall.sh \
         "$APP_DIR"/hypr/build-hyprbars.sh 2>/dev/null || true
say "package files -> $APP_DIR"

# ---------------------------------------------------------------- wrappers
head1 "Installing command wrappers to $BIN_DIR"
mkdir -p "$BIN_DIR"
for w in vaverui vaverui-prefs vaverui-data vaverui-moss; do
  install -m 755 "$APP_DIR/bin/$w" "$BIN_DIR/$w"
  say "$BIN_DIR/$w"
done
if [ -f "$APP_DIR/uninstall.sh" ]; then
  install -m 755 "$APP_DIR/uninstall.sh" "$BIN_DIR/vaverui-uninstall"
  say "$BIN_DIR/vaverui-uninstall"
fi
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) say "Note: $BIN_DIR is not in your PATH — add it or call $BIN_DIR/vaverui directly" ;;
esac

# ---------------------------------------------------------------- fonts
head1 "Installing bundled fonts (Zen Maru Gothic, Kalam, Shippori Mincho)"
FONT_DIR="$HOME/.local/share/fonts/vaverui"
mkdir -p "$FONT_DIR"
cp -f "$APP_DIR"/assets/fonts/*.ttf "$FONT_DIR/" 2>/dev/null || true
cp -f "$APP_DIR"/assets/fonts/licenses/* "$FONT_DIR/" 2>/dev/null || true
if command -v fc-cache >/dev/null 2>&1; then
  fc-cache -f "$FONT_DIR" >/dev/null 2>&1 || true
fi
say "fonts -> $FONT_DIR ($(ls "$FONT_DIR"/*.ttf 2>/dev/null | wc -l) faces, OFL)"

# ---------------------------------------------------------------- seed config/data
head1 "Seeding configuration in $CONFIG_DIR (existing files are kept)"
mkdir -p "$CONFIG_DIR" "$HOME/.cache/vaverui"
if [ ! -f "$CONFIG_DIR/config.json" ]; then
  cp "$APP_DIR/config.json" "$CONFIG_DIR/config.json"
  say "created config.json"
else
  say "kept existing config.json"
fi
if [ ! -f "$CONFIG_DIR/todos.json" ]; then
  cp "$APP_DIR/data/todos.json" "$CONFIG_DIR/todos.json"
  say "created todos.json"
else
  say "kept existing todos.json"
fi
if [ ! -f "$CONFIG_DIR/notes.json" ]; then
  printf '[]\n' > "$CONFIG_DIR/notes.json"
  say "created notes.json"
else
  say "kept existing notes.json"
fi
if [ ! -f "$CONFIG_DIR/agenda.ics" ]; then
  cp "$APP_DIR/data/agenda.ics" "$CONFIG_DIR/agenda.ics"
  say "created agenda.ics"
else
  say "kept existing agenda.ics"
fi
if [ ! -f "$CONFIG_DIR/memory.json" ]; then
  printf '{}\n' > "$CONFIG_DIR/memory.json"
  say "created memory.json"
else
  say "kept existing memory.json"
fi

# ---------------------------------------------------------------- Hyprland integration
if [ "$WITH_HYPR" -eq 1 ]; then
  head1 "Hyprland integration in $HYPR_DIR"
  if [ -d "$HYPR_DIR" ]; then
    HYPR_LUA=0
    if [ -f "$HYPR_DIR/hyprland.lua" ]; then
      HYPR_LUA=1
      install -m 644 "$APP_DIR/hypr/vaverui.lua" "$HYPR_DIR/vaverui.lua"
      say "wrote $HYPR_DIR/vaverui.lua"
      if grep -q 'require("vaverui")' "$HYPR_DIR/hyprland.lua"; then
        say "hyprland.lua already includes vaverui"
      else
        if [ ! -f "$HYPR_DIR/hyprland.lua.bak.vaverui" ]; then
          cp -a "$HYPR_DIR/hyprland.lua" "$HYPR_DIR/hyprland.lua.bak.vaverui"
          say "backup -> $HYPR_DIR/hyprland.lua.bak.vaverui"
        fi
        # Make sure the file ends with a newline before appending.
        [ -n "$(tail -c 1 "$HYPR_DIR/hyprland.lua" 2>/dev/null || true)" ] && printf '\n' >> "$HYPR_DIR/hyprland.lua"
        cat >> "$HYPR_DIR/hyprland.lua" <<'EOF'
-- vaverui: begin
require("vaverui")
-- vaverui: end
EOF
        say "added require(\"vaverui\") to hyprland.lua"
      fi
    elif [ -f "$HYPR_DIR/hyprland.conf" ]; then
      # Legacy hyprlang config (Hyprland < 0.57 or hand-written conf).
      cat > "$HYPR_DIR/vaverui.conf" <<'EOF'
# VaverUI HUD + rail — legacy Hyprland config fragment (generated by install.sh)
exec-once = $HOME/.local/bin/vaverui --daemon
windowrulev2 = float, class:^(vaverui-prefs)$
windowrulev2 = center, class:^(vaverui-prefs)$
windowrulev2 = size 900 720, class:^(vaverui-prefs)$
layerrule = blur, vaverui-panel
layerrule = noanim, vaverui-panel
bindr = SUPER, Super_L, exec, $HOME/.local/bin/vaverui launcher
bind = SUPER ALT, Space, exec, $HOME/.local/bin/vaverui panel apps
bind = SUPER ALT, A, exec, $HOME/.local/bin/vaverui toggle-ai
bind = SUPER ALT, F, exec, $HOME/.local/bin/vaverui toggle-focus
bind = SUPER ALT, H, exec, $HOME/.local/bin/vaverui toggle-widgets
bind = SUPER ALT, R, exec, $HOME/.local/bin/vaverui panel hub
bind = SUPER ALT, P, exec, $HOME/.local/bin/vaverui prefs
bind = SUPER ALT, M, exec, $HOME/.local/bin/vaverui moss pet
bind = SUPER ALT, comma, exec, $HOME/.local/bin/vaverui panel volume
EOF
      say "wrote $HYPR_DIR/vaverui.conf"
      if grep -q 'vaverui.conf' "$HYPR_DIR/hyprland.conf"; then
        say "hyprland.conf already sources vaverui.conf"
      else
        if [ ! -f "$HYPR_DIR/hyprland.conf.bak.vaverui" ]; then
          cp -a "$HYPR_DIR/hyprland.conf" "$HYPR_DIR/hyprland.conf.bak.vaverui"
          say "backup -> $HYPR_DIR/hyprland.conf.bak.vaverui"
        fi
        [ -n "$(tail -c 1 "$HYPR_DIR/hyprland.conf" 2>/dev/null || true)" ] && printf '\n' >> "$HYPR_DIR/hyprland.conf"
        printf '\n# vaverui: begin\nsource = ~/.config/hypr/vaverui.conf\n# vaverui: end\n' >> "$HYPR_DIR/hyprland.conf"
        say "added source of vaverui.conf to hyprland.conf"
      fi
    else
      HYPR_LUA=1
      install -m 644 "$APP_DIR/hypr/vaverui.lua" "$HYPR_DIR/vaverui.lua"
      say "wrote $HYPR_DIR/vaverui.lua (add require(\"vaverui\") to your Hyprland config)"
    fi
    if [ "$HYPR_LUA" -eq 1 ] && [ ! -f "$HOME/.local/lib/hyprland/hyprbars.so" ]; then
      say "hyprbars titlebar plugin not found — floating windows still work; build titlebars with:"
      say "  $APP_DIR/hypr/build-hyprbars.sh"
    fi
  else
    say "$HYPR_DIR not found — skipping Hyprland autostart/keybinds (use --no-hypr to silence)"
  fi
fi

# ---------------------------------------------------------------- terminal theme
head1 "Syncing terminal theme (kitty + Starship)"
KITTY_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/kitty"
if [ -f "$KITTY_DIR/kitty.conf" ]; then
  if grep -qF 'include vaverui-theme.conf' "$KITTY_DIR/kitty.conf"; then
    say "$KITTY_DIR/kitty.conf already includes vaverui-theme.conf"
  else
    [ -n "$(tail -c 1 "$KITTY_DIR/kitty.conf" 2>/dev/null || true)" ] && printf '\n' >> "$KITTY_DIR/kitty.conf"
    cat >> "$KITTY_DIR/kitty.conf" <<'EOF'

# vaverui: begin
include vaverui-theme.conf
# vaverui: end
EOF
    say "added vaverui theme include to $KITTY_DIR/kitty.conf"
  fi
else
  say "$KITTY_DIR/kitty.conf not found — skipping kitty include"
fi
if python3 - "$APP_DIR" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from vaverui import config, terminal, themes
cfg = config.load_config()
tokens = themes.resolve_theme_tokens(cfg)
res = terminal.sync_terminal_theme(tokens, reload_kitty=False)
if res.get("kitty_changed"):
    print("wrote", terminal.kitty_theme_path())
if res.get("starship_changed"):
    print("synced", terminal.starship_config_path())
if not res.get("kitty_changed") and not res.get("starship_changed"):
    print("terminal theme already up to date")
PY
then
  :
else
  say "terminal theme sync skipped (optional)"
fi

# ---------------------------------------------------------------- done
cat <<EOF

VaverUI is installed.

Next steps:
  • Start now (no reload needed):   $BIN_DIR/vaverui --daemon &
  • Or reload Hyprland when ready:  hyprctl reload   (the fragment starts it on login)
  • Open preferences:               $BIN_DIR/vaverui prefs   (or SUPER + ALT + P)
  • Try the AI panel / focus timer: vaverui toggle-ai / vaverui toggle-focus
  • Remove everything:              $BIN_DIR/vaverui-uninstall   (add --purge to delete config)
EOF
