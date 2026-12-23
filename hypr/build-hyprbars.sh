#!/usr/bin/env bash
# Build and install the hyprbars Hyprland plugin used by the VaverUI
# fragment (~/.config/hypr/vaverui.lua) for mouse-draggable title bars.
#
# Pinned to the hyprland-plugins commit that matches Hyprland 0.57.2.
# Override with HYPRBARS_COMMIT=<sha> if you run a different Hyprland version
# (the plugin ABI must match the running Hyprland commit).
set -euo pipefail

COMMIT="${HYPRBARS_COMMIT:-2e03a09a92ba8b0adcd2840a69d84ffc2174b886}"
REPO_URL="https://github.com/hyprwm/hyprland-plugins.git"
DEST_DIR="${HYPRBAR_PLUGIN_DIR:-$HOME/.local/lib/hyprland}"
BUILD_DIR="${HYPRBARS_BUILD_DIR:-${TMPDIR:-/tmp}/vaverui-hyprbars-build}"

missing=""
for c in git make g++ pkg-config; do
  command -v "$c" >/dev/null 2>&1 || missing="$missing $c"
done
for p in pixman-1 libdrm hyprland libinput libudev wayland-server xkbcommon; do
  pkg-config --exists "$p" 2>/dev/null || missing="$missing $p"
done
if [ -n "$missing" ]; then
  echo "build-hyprbars.sh: missing build dependencies:$missing" >&2
  echo "On Arch install: sudo pacman -S --needed base-devel git pkgconf hyprland" >&2
  exit 1
fi

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
git -C "$BUILD_DIR" init -q
git -C "$BUILD_DIR" remote add origin "$REPO_URL"
git -C "$BUILD_DIR" fetch -q --depth 1 origin "$COMMIT"
git -C "$BUILD_DIR" checkout -q FETCH_HEAD
make -C "$BUILD_DIR/hyprbars" -j"$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"

install -Dm755 "$BUILD_DIR/hyprbars/hyprbars.so" "$DEST_DIR/hyprbars.so"
echo "Installed $DEST_DIR/hyprbars.so"
echo "For the current session load it once with:"
echo "  hyprctl plugin load $DEST_DIR/hyprbars.so"
echo "(it loads automatically via vaverui.lua on the next login/reload)"
