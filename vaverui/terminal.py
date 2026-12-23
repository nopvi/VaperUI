"""Keep the terminal (kitty palette + Starship prompt) in sync with VaverUI.

The VaverUI daemon calls :func:`sync_terminal_theme` whenever the active
theme tokens change (startup, preferences, config edit or auto-wallpaper mode).
It writes ``~/.config/kitty/vaverui-theme.conf`` from the resolved theme
tokens and sends ``SIGUSR1`` to running kitty processes so the change applies
live.  The Starship prompt palette block (when present) is updated in place so
the shell prompt matches the same theme colours.

Only existing terminal configuration is touched: if there is no kitty config
directory or no Starship config, nothing is created.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

from .themes import hex_to_rgb


KITTY_THEME_NAME = "vaverui-theme.conf"

_STARSHIP_PALETTE_HEADER = "[palettes.noctalia]"
_STARSHIP_ANSI_KEYS = (
    "gold", "void_deep", "void", "void_surface", "void_border", "teal",
    "teal_dim", "mint", "fg", "fg_dim", "fg_muted", "red", "red_bg",
    "gold_bg", "teal_bg", "mint_bg",
)


def _config_home():
    raw = os.environ.get("XDG_CONFIG_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config"


def kitty_config_dir():
    return _config_home() / "kitty"


def kitty_theme_path():
    return kitty_config_dir() / KITTY_THEME_NAME


def starship_config_path():
    raw = os.environ.get("STARSHIP_CONFIG")
    if raw:
        return Path(raw).expanduser()
    return _config_home() / "starship.toml"


def _norm_hex(value, fallback="#c94f4f"):
    s = str(value or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", s):
        return s.lower()
    if re.match(r"^#[0-9a-fA-F]{3}$", s):
        return "#" + "".join(c * 2 for c in s[1:]).lower()
    return fallback.lower()


def _surface_hex(tokens):
    raw = str(tokens.get("surface_rgb") or "").strip()
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) == 3:
        try:
            rgb = [max(0, min(255, int(float(p)))) for p in parts]
            return "#{:02x}{:02x}{:02x}".format(*rgb)
        except (TypeError, ValueError):
            pass
    return "#fbf5e9"


def _mix(color_a, color_b, amount):
    """Blend two hex colours; ``amount`` is the share of ``color_b``."""
    ar, ag, ab = hex_to_rgb(_norm_hex(color_a))
    br, bg, bb = hex_to_rgb(_norm_hex(color_b))
    t = max(0.0, min(1.0, float(amount)))
    r = int(round(ar + (br - ar) * t))
    g = int(round(ag + (bg - ag) * t))
    b = int(round(ab + (bb - ab) * t))
    return "#{:02x}{:02x}{:02x}".format(r, g, b)


def _palette(tokens):
    surface = _surface_hex(tokens)
    accent = _norm_hex(tokens.get("accent"), "#c94f4f")
    accent_soft = _norm_hex(tokens.get("accent_soft"), "#e58f9c")
    accent_fg = _norm_hex(tokens.get("accent_fg"), "#fff8ec")
    muted = _norm_hex(tokens.get("muted"), "#7b6a5e")
    text = _norm_hex(tokens.get("text"), "#2a2320")
    return {
        "surface": surface,
        "surface_hi": _mix(surface, text, 0.07),
        "surface_border": _mix(surface, muted, 0.35),
        "accent": accent,
        "accent_soft": accent_soft,
        "accent_fg": accent_fg,
        "muted": muted,
        "text": text,
        "black": _mix(surface, "#000000", 0.35),
        "grey": _mix(surface, muted, 0.55),
    }


def build_kitty_theme(tokens):
    """Return kitty colour config text derived from resolved theme tokens."""
    p = _palette(tokens)
    r, g, b = hex_to_rgb(p["surface"], (251, 245, 233))
    light = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 > 0.56
    if light:
        ansi = {
            "1": "#c94f4f", "9": "#e07a7a",
            "2": "#4e7d5b", "10": "#7fb58a",
            "3": "#a9781f", "11": "#c99a3f",
            "4": "#355c7d", "12": "#6f93b5",
            "5": "#8e5685", "13": "#bd87b4",
            "6": "#2f7f86", "14": "#63b0b6",
            "7": p["text"], "15": _mix(p["surface"], "#ffffff", 0.55),
        }
    else:
        ansi = {
            "1": "#ff8080", "9": "#ffb3b3",
            "2": "#8fd3a0", "10": "#b9e8c4",
            "3": "#f2c66d", "11": "#ffe0a3",
            "4": "#8fb8e8", "12": "#bfd8f7",
            "5": "#d9b3e6", "13": "#ecd5f2",
            "6": "#7fd6d6", "14": "#b5ecec",
            "7": p["text"], "15": "#ffffff",
        }
    return f"""# VaverUI terminal palette — generated from the active Anime Paper theme.
# Do not edit by hand: change the theme in VaverUI preferences (or run
# `vaverui reload`) and this file is regenerated automatically.

background {p['surface']}
foreground {p['text']}
selection_background {p['accent']}
selection_foreground {p['accent_fg']}
cursor {p['accent']}
cursor_text_color {p['accent_fg']}
url_color {p['accent_soft']}
active_border_color {p['accent']}
inactive_border_color {p['surface_border']}
bell_border_color {p['accent_soft']}

active_tab_foreground {p['accent_fg']}
active_tab_background {p['accent']}
inactive_tab_foreground {p['muted']}
inactive_tab_background {p['surface_hi']}
tab_bar_background {p['surface']}

# ANSI palette tuned for the {'paper' if light else 'midnight'} surface
color0  {p['black']}
color8  {p['grey']}
color1  {ansi['1']}
color9  {ansi['9']}
color2  {ansi['2']}
color10 {ansi['10']}
color3  {ansi['3']}
color11 {ansi['11']}
color4  {ansi['4']}
color12 {ansi['12']}
color5  {ansi['5']}
color13 {ansi['13']}
color6  {ansi['6']}
color14 {ansi['14']}
color7  {ansi['7']}
color15 {ansi['15']}

# 256-colour extensions matched to the active theme
color16 {p['accent']}
color17 {p['accent_soft']}
color18 {p['text']}
color19 {_mix(p['accent'], p['surface'], 0.25)}
color20 {_mix(p['accent_soft'], p['surface'], 0.30)}
color21 {p['muted']}
"""


def _is_light(surface_hex):
    r, g, b = hex_to_rgb(surface_hex, (251, 245, 233))
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 > 0.56


def build_starship_palette(tokens):
    """Map the Starship palette names (kept from the existing config) to tokens."""
    p = _palette(tokens)
    return {
        "gold": p["accent"],
        "void_deep": p["accent_fg"],
        "void": p["surface"],
        "void_surface": p["surface_hi"],
        "void_border": p["surface_border"],
        "teal": p["accent_soft"],
        "teal_dim": _mix(p["accent_soft"], p["surface"], 0.25),
        "mint": p["text"],
        "fg": p["text"],
        "fg_dim": _mix(p["text"], p["surface"], 0.30),
        "fg_muted": p["muted"],
        "red": "#c94f4f" if _is_light(p["surface"]) else "#ff8080",
        "red_bg": _mix(p["surface"], "#c94f4f", 0.16),
        "gold_bg": _mix(p["surface"], p["accent"], 0.18),
        "teal_bg": _mix(p["surface"], p["accent_soft"], 0.16),
        "mint_bg": _mix(p["surface"], p["accent"], 0.12),
    }


def _write_if_changed(path, content):
    path = Path(path)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return False
    except Exception:
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp.vaverui")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:
        return False


def _sync_starship_palette(path, tokens):
    """Update colours inside ``[palettes.noctalia]`` preserving the rest of the file."""
    path = Path(path)
    try:
        original = path.read_text(encoding="utf-8")
    except Exception:
        return False
    pattern = re.compile(r"(?ms)^\[palettes\.noctalia\][^\n]*\n.*?(?=^\[|\Z)")
    match = pattern.search(original)
    if not match:
        return False
    block = match.group(0)
    colors = build_starship_palette(tokens)
    updated = block
    for key in _STARSHIP_ANSI_KEYS:
        color = colors.get(key)
        if not color:
            continue
        line_re = re.compile(
            r"(?m)^(\s*" + re.escape(key) + r"\s*=\s*)\"[^\"]*\"(\s*(?:#.*)?)$"
        )
        if line_re.search(updated):
            updated = line_re.sub(lambda m, c=color: m.group(1) + f'"{c}"' + m.group(2), updated, count=1)
    if updated == original:
        return False
    new_text = original[:match.start()] + updated + original[match.end():]
    return _write_if_changed(path, new_text)


def _reload_kitty():
    """Ask running kitty instances (same user) to reload their config."""
    pkill = shutil.which("pkill")
    if not pkill:
        return False
    try:
        res = subprocess.run(
            [pkill, "-USR1", "-x", "kitty"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5,
        )
        return res.returncode == 0
    except Exception:
        return False


def sync_terminal_theme(tokens, reload_kitty=True):
    """Sync kitty and Starship colours with ``tokens``.

    Returns ``{"kitty_changed": bool, "starship_changed": bool}``.  Missing
    terminal configuration is left untouched (no directories/files created
    except ``vaverui-theme.conf`` inside an existing kitty config dir).
    """
    kitty_changed = False
    kdir = kitty_config_dir()
    if kdir.is_dir():
        kitty_changed = _write_if_changed(kdir / KITTY_THEME_NAME, build_kitty_theme(tokens))
        if kitty_changed and reload_kitty:
            _reload_kitty()

    starship_changed = False
    spath = starship_config_path()
    if spath.is_file():
        starship_changed = _sync_starship_palette(spath, tokens)

    return {"kitty_changed": kitty_changed, "starship_changed": starship_changed}
