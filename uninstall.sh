#!/usr/bin/env bash
# VaverUI HUD + rail — uninstaller.  Removes only files installed by
# install.sh and the marker-guarded Hyprland include.  Configuration in
# ~/.config/vaverui is preserved unless --purge is passed.
set -euo pipefail

BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/vaverui"
CONFIG_DIR="${VAVERUI_CONFIG_DIR:-$HOME/.config/vaverui}"
CACHE_DIR="${VAVERUI_CACHE_DIR:-$HOME/.cache/vaverui}"
HYPR_DIR="$HOME/.config/hypr"
KITTY_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/kitty"
PURGE=0

usage() {
  cat <<'EOF'
Usage: vaverui-uninstall [options]

Options:
  --purge     Also delete ~/.config/vaverui and ~/.cache/vaverui
  --no-hypr   Do not touch ~/.config/hypr
  -h, --help  Show this help

The Hyprland include is removed from hyprland.lua / hyprland.conf using the
"vaverui: begin/end" marker comments; backups (*.bak.vaverui) are kept.
Run `hyprctl reload` afterwards to drop the keybinds from the running session.
EOF
}

WITH_HYPR=1
for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=1 ;;
    --no-hypr) WITH_HYPR=0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "vaverui-uninstall: unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

say() { printf '  %s\n' "$*"; }

strip_block() {
  local file="$1" begin="$2" end="$3"
  [ -f "$file" ] || return 0
  if grep -qF -e "$begin" "$file"; then
    awk -v b="$begin" -v e="$end" '
      index($0, b) { skip = 1; next }
      skip && index($0, e) { skip = 0; next }
      !skip { print }
    ' "$file" > "$file.tmp.vaverui" && mv "$file.tmp.vaverui" "$file"
    return 0
  fi
  return 1
}

printf '== Stopping daemon\n'
if [ -x "$BIN_DIR/vaverui" ]; then
  # Stop only the daemon listening on this user's VaverUI IPC socket
  # (the wrapper resolves the installed package in this HOME).
  "$BIN_DIR/vaverui" stop >/dev/null 2>&1 || true
  sleep 0.6
fi
say "daemon stopped (if it was running)"

printf '== Removing command wrappers\n'
for w in vaverui vaverui-prefs vaverui-data vaverui-moss vaverui-uninstall; do
  if [ -e "$BIN_DIR/$w" ] || [ -L "$BIN_DIR/$w" ]; then
    rm -f "$BIN_DIR/$w"
    say "$BIN_DIR/$w"
  fi
done

printf '== Removing application files\n'
if [ -d "$APP_DIR" ]; then
  rm -rf "$APP_DIR"
  say "$APP_DIR"
else
  say "$APP_DIR not present"
fi

if [ "$WITH_HYPR" -eq 1 ] && [ -d "$HYPR_DIR" ]; then
  printf '== Removing Hyprland integration\n'
  for f in vaverui.lua vaverui.conf; do
    if [ -f "$HYPR_DIR/$f" ]; then
      rm -f "$HYPR_DIR/$f"
      say "$HYPR_DIR/$f"
    fi
  done
  if [ -f "$HYPR_DIR/hyprland.lua" ]; then
    if strip_block "$HYPR_DIR/hyprland.lua" '-- vaverui: begin' '-- vaverui: end'; then
      say "removed vaverui include from hyprland.lua"
    fi
  fi
  if [ -f "$HYPR_DIR/hyprland.conf" ]; then
    if strip_block "$HYPR_DIR/hyprland.conf" '# vaverui: begin' '# vaverui: end'; then
      say "removed vaverui include from hyprland.conf"
    fi
  fi
  say "backups kept (if any): hyprland.lua.bak.vaverui / hyprland.conf.bak.vaverui"
fi

printf '== Removing terminal theme\n'
if [ -f "$KITTY_DIR/kitty.conf" ]; then
  if strip_block "$KITTY_DIR/kitty.conf" '# vaverui: begin' '# vaverui: end'; then
    say "removed vaverui include from kitty.conf"
  fi
fi
if [ -f "$KITTY_DIR/vaverui-theme.conf" ]; then
  rm -f "$KITTY_DIR/vaverui-theme.conf"
  say "$KITTY_DIR/vaverui-theme.conf"
fi

FONT_DIR="$HOME/.local/share/fonts/vaverui"
if [ -d "$FONT_DIR" ]; then
  printf '== Removing bundled fonts\n'
  rm -rf "$FONT_DIR"
  command -v fc-cache >/dev/null 2>&1 && fc-cache -f "$HOME/.local/share/fonts" >/dev/null 2>&1 || true
  say "$FONT_DIR"
fi

if [ "$PURGE" -eq 1 ]; then
  printf '== Purging configuration and cache\n'
  rm -rf "$CONFIG_DIR" "$CACHE_DIR"
  say "$CONFIG_DIR"
  say "$CACHE_DIR"
else
  say "kept configuration in $CONFIG_DIR (pass --purge to delete it)"
fi

cat <<'EOF'

VaverUI uninstalled.
Run `hyprctl reload` (or log out) if Hyprland is running so the keybinds and
autostart fragment are dropped from the active session.
EOF
