"""Visual design system for VaverUI — the Anime Paper desktop.

The palette is built around warm sketchbook paper, sumi ink, vermilion
hanko red and soft sakura pastels.  Five presets ship out of the box plus an
``auto`` mode that follows the wallpaper.  The HUD, rail, popovers and
preferences window all read the same resolved tokens, and the terminal theme
is derived from them as well.
"""

import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
_ASSETS_DIR = ROOT_DIR / "assets"

THEME_PRESETS = {
    "anime-paper": {
        "label": "Anime Paper",
        "accent": "#c94f4f",
        "accent_soft": "#e58f9c",
        "accent_fg": "#fff8ec",
        "muted": "#7b6a5e",
        "text": "#2a2320",
        "surface_rgb": "251, 245, 233",
    },
    "sakura-letter": {
        "label": "Sakura Letter",
        "accent": "#b84a6a",
        "accent_soft": "#e79ab0",
        "accent_fg": "#fff6f9",
        "muted": "#8a6a78",
        "text": "#3a2530",
        "surface_rgb": "252, 239, 240",
    },
    "matcha-sketch": {
        "label": "Matcha Sketch",
        "accent": "#4e7d5b",
        "accent_soft": "#9bc4a4",
        "accent_fg": "#f7fbf3",
        "muted": "#6b7c6d",
        "text": "#25332a",
        "surface_rgb": "240, 243, 231",
    },
    "midnight-manga": {
        "label": "Midnight Manga",
        "accent": "#ff8080",
        "accent_soft": "#f4b6c2",
        "accent_fg": "#1a1214",
        "muted": "#b0a79f",
        "text": "#f5eee4",
        "surface_rgb": "26, 25, 34",
    },
    "blueprint-sky": {
        "label": "Blueprint Sky",
        "accent": "#355c7d",
        "accent_soft": "#e07a5f",
        "accent_fg": "#f3f8fc",
        "muted": "#5f7890",
        "text": "#1f3347",
        "surface_rgb": "234, 241, 248",
    },
    "auto": {
        "label": "Auto (Wallpaper)",
        "accent": "#c94f4f",
        "accent_soft": "#e58f9c",
        "accent_fg": "#fff8ec",
        "muted": "#7b6a5e",
        "text": "#2a2320",
        "surface_rgb": "251, 245, 233",
    },
}

MOSS_SKINS = {
    "paper-cream": {
        "label": "Paper Cream",
        "body": "#f4c6cf", "highlight": "#fde4e8", "belly": "#fbe3df",
        "shadow": "#c98b9a", "leaf": "#9bc4a4", "leaf_hi": "#d7ead9",
        "stem": "#5c7a63",
        "bulb": "#f7e1c2", "bulb_dark": "#c9a37a", "bulb_hi": "#fff3df",
        "spot": "#d98a99",
    },
    "terracotta": {
        "label": "Terracotta",
        "body": "#d97756", "highlight": "#ec9677", "belly": "#e68a6a",
        "shadow": "#b5593b", "leaf": "#7ad18a", "leaf_hi": "#b5f0c0",
        "stem": "#4d9b5c",
    },
    "forest-moss": {
        "label": "Matcha Moss",
        "body": "#7fb58a", "highlight": "#a9d6ae", "belly": "#d9ead6",
        "shadow": "#4f7d60", "leaf": "#8fbf9a", "leaf_hi": "#cfe6cf",
        "stem": "#3f6650",
    },
    "ocean-slime": {
        "label": "Ocean Slime",
        "body": "#4ea8de", "highlight": "#72c2f0", "belly": "#a9dcf3",
        "shadow": "#2c7da0", "leaf": "#80ffdb", "leaf_hi": "#b8ffec",
        "stem": "#2a9d8f",
    },
    "sakura-puff": {
        "label": "Sakura Puff",
        "body": "#e88ca5", "highlight": "#f4b0c3", "belly": "#f8d2dc",
        "shadow": "#b85c77", "leaf": "#a7f3ce", "leaf_hi": "#d1fae5",
        "stem": "#4d9b5c",
    },
    "midnight-ink": {
        "label": "Midnight Ink",
        "body": "#5b6472", "highlight": "#7c8798", "belly": "#8a93a3",
        "shadow": "#3b424e", "leaf": "#f2b8c6", "leaf_hi": "#fbe1e7",
        "stem": "#c76d7e",
    },
}

COMPANION_SPECIES = {
    "mochi": {"label": "Mochi (Paper Bunny Spirit)", "default_name": "Mochi", "default_skin": "paper-cream"},
    "moss": {"label": "Moss (Sproutling)", "default_name": "Moss", "default_skin": "forest-moss"},
    "pebble": {"label": "Pebble (Sketch Frog)", "default_name": "Pebble", "default_skin": "forest-moss"},
    "bramble": {"label": "Bramble (Pine Buddy)", "default_name": "Bramble", "default_skin": "terracotta"},
    "lumi": {"label": "Lumi (Paper Wisp)", "default_name": "Lumi", "default_skin": "ocean-slime"},
    "pip": {"label": "Pip (Fox Spirit)", "default_name": "Pip", "default_skin": "sakura-puff"},
}

LAYOUT_PRESETS = {
    "full": {
        "label": "Full Desk",
        "widgets": ["clock", "weather", "todos", "music", "lyrics", "focus", "notifications",
                    "agenda", "system", "notes", "github", "rss", "docker", "smarthome", "ai", "moss"],
    },
    "minimal": {
        "label": "Minimal Paper",
        "widgets": ["clock", "weather", "music", "moss"],
    },
    "focus-only": {
        "label": "Focus Mode",
        "widgets": ["clock", "focus", "todos", "notes", "music"],
    },
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_SURFACE_RE = re.compile(r"^\d+\s*,\s*\d+\s*,\s*\d+$")


def hex_to_rgb(hex_color, fallback=(201, 79, 79)):
    if not isinstance(hex_color, str):
        return fallback
    h = hex_color.strip().lstrip("#")
    if not re.match(r"^[0-9a-fA-F]{6}$", h):
        return fallback
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def hex_to_rgb_tuple(hex_color, fallback="201, 79, 79"):
    r, g, b = hex_to_rgb(hex_color, (201, 79, 79))
    if not isinstance(hex_color, str) or not _HEX_RE.match(hex_color.strip()):
        return fallback
    return f"{r}, {g}, {b}"


RAIL_POSITIONS = ("bottom", "left", "right")


def normalize_rail_position(value, default="bottom"):
    """Return a supported bar position: ``bottom`` (dock), ``left`` or ``right``."""
    pos = str(value or default).strip().lower()
    return pos if pos in RAIL_POSITIONS else default


def resolve_moss_config(cfg=None):
    cfg = cfg or {}
    mc = cfg.get("moss") if isinstance(cfg.get("moss"), dict) else {}
    species = mc.get("species") if mc.get("species") in COMPANION_SPECIES else "mochi"
    default_skin = COMPANION_SPECIES[species].get("default_skin", "paper-cream")
    skin_key = mc.get("skin") if mc.get("skin") in MOSS_SKINS else default_skin
    try:
        scale_raw = float(mc.get("scale", 1.0))
    except (TypeError, ValueError):
        scale_raw = 1.0
    scale = min(1.5, max(0.7, scale_raw))
    try:
        sleep_raw = float(mc.get("sleep_timeout_sec", 25))
    except (TypeError, ValueError):
        sleep_raw = 25
    sleep_timeout = max(10.0, sleep_raw)
    name = mc.get("name")
    default_name = COMPANION_SPECIES[species].get("default_name", "Mochi")
    name = name.strip() if isinstance(name, str) and name.strip() else default_name
    greeting = mc.get("greeting_text")
    return {
        "name": name,
        "species": species,
        "skin": MOSS_SKINS[skin_key],
        "skin_key": skin_key,
        "scale": scale,
        "roam_enabled": mc.get("roam_enabled") is not False,
        "sleep_timeout_sec": sleep_timeout,
        "show_thought_bubbles": mc.get("show_thought_bubbles") is not False,
        "show_fireflies": mc.get("show_fireflies") is not False,
        "show_on_lock_screen": mc.get("show_on_lock_screen") is True,
        "greeting_on_unlock": mc.get("greeting_on_unlock") is not False,
        "greeting_text": greeting.strip() if isinstance(greeting, str) else "",
    }


def resolve_theme_tokens(cfg=None, auto_colors=None):
    cfg = cfg or {}
    base_preset = THEME_PRESETS.get(cfg.get("theme"), THEME_PRESETS["anime-paper"])
    auto = auto_colors if (cfg.get("theme") == "auto" and isinstance(auto_colors, dict)) else None
    preset = dict(base_preset)
    if auto:
        for k in ("accent", "accent_soft", "accent_fg", "muted", "text", "surface_rgb"):
            if auto.get(k):
                preset[k] = auto[k]
    custom = cfg.get("theme_colors") if isinstance(cfg.get("theme_colors"), dict) else {}

    def pick(key):
        val = custom.get(key)
        return val.strip() if isinstance(val, str) and _HEX_RE.match(val.strip()) else None

    accent = pick("accent") or preset["accent"]
    accent_soft = pick("accent_soft") or (accent if custom.get("accent") else preset["accent_soft"])
    accent_fg = pick("accent_fg") or preset["accent_fg"]
    muted = pick("muted") or preset["muted"]
    text = pick("text") or preset["text"]
    s_rgb = custom.get("surface_rgb")
    surface_rgb = s_rgb.strip() if isinstance(s_rgb, str) and _SURFACE_RE.match(s_rgb.strip()) else preset["surface_rgb"]
    try:
        op = float(cfg.get("surface_opacity", 0.80))
    except (TypeError, ValueError):
        op = 0.80
    surface_alpha = min(0.95, max(0.45, op))
    popover_alpha = min(0.975, surface_alpha + 0.175)
    return {
        "accent": accent,
        "accent_rgb": hex_to_rgb_tuple(accent),
        "accent_soft": accent_soft,
        "accent_fg": accent_fg,
        "muted": muted,
        "text": text,
        "surface_rgb": surface_rgb,
        "surface_alpha": round(surface_alpha, 2),
        "popover_alpha": round(popover_alpha, 2),
    }


def is_light_tokens(tokens):
    """True when the resolved surface is light paper (used for contrast decisions)."""
    try:
        r, g, b = [int(float(p.strip())) for p in str(tokens.get("surface_rgb", "")).split(",")]
    except Exception:
        r, g, b = 251, 245, 233
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 > 0.56


def _rgba(color, alpha):
    s = str(color).strip()
    if s.startswith("#"):
        s = hex_to_rgb_tuple(s)
    parts = [x.strip() for x in s.split(",")]
    if len(parts) != 3:
        parts = ["251", "245", "233"]
    r, g, b = parts
    return f"rgba({r}, {g}, {b}, {alpha})"


def _mix_hex(color_a, color_b, amount):
    """Blend two hex colours; ``amount`` is the share of ``color_b``."""
    ar, ag, ab = hex_to_rgb(color_a, (251, 245, 233))
    br, bg, bb = hex_to_rgb(color_b, (42, 35, 32))
    t = max(0.0, min(1.0, float(amount)))
    return "#{:02x}{:02x}{:02x}".format(
        int(round(ar + (br - ar) * t)),
        int(round(ag + (bg - ag) * t)),
        int(round(ab + (bb - ab) * t)),
    )


def build_gtk_css(tokens, ui_scale=1.0):
    """GTK3 CSS for the rail, popovers and dialogs in the Anime Paper style.

    ``ui_scale`` scales control sizes and panel typography for the monitor
    (clamped so menus stay usable on small/nested displays).
    """
    t = tokens
    acc = t["accent_rgb"]
    surf = t["surface_rgb"]
    sa, pa = t["surface_alpha"], t["popover_alpha"]
    ink = t["text"]
    light = is_light_tokens(t)
    danger = "#b23a3a" if light else "#ffb1b1"
    danger_bg = "rgba(201, 79, 79, 0.14)" if light else "rgba(248, 113, 113, 0.20)"
    danger_border = "rgba(201, 79, 79, 0.45)" if light else "rgba(248, 113, 113, 0.50)"
    entry_bg = _rgba(ink, 0.055) if light else "rgba(255, 255, 255, 0.075)"
    entry_bg_focus = _rgba(ink, 0.035) if light else "rgba(255, 255, 255, 0.11)"
    paper_hi = _mix_hex(t["accent_fg"], "#ffffff", 0.20) if light else _mix_hex(surf, "#ffffff", 0.10)

    fiber_path = _ASSETS_DIR / "textures" / "paper-fiber.png"
    fiber = ""
    if fiber_path.is_file():
        fiber = (f'background-image: url("{fiber_path}");\n'
                 f'    background-repeat: repeat;\n')

    def px(v):
        return f"{max(1, int(round(v * ui_scale)))}px"

    def fs(v):
        return f"{max(10, int(round(v * ui_scale)))}px"

    return f"""
* {{
    font-family: "Zen Maru Gothic", "Inter", "Noto Sans", sans-serif;
    -gtk-icon-shadow: none;
    text-shadow: none;
}}
window.fm-transparent, window.fm-transparent:backdrop {{
    background-color: transparent;
    background-image: none;
}}
.fm-popover {{
    background-color: {_rgba(surf, min(0.985, pa + 0.03))};
    {fiber}
    border: 2px solid {_rgba(ink, 0.72)};
    border-top: 5px solid {t['accent']};
    border-radius: {px(14)};
    padding: {px(12)};
    color: {t['text']};
    box-shadow: 5px 6px 0 {_rgba(ink, 0.22)}, 0 14px 30px rgba(30, 22, 18, 0.26);
}}
.fm-popover button {{
    background-image: none;
    box-shadow: none;
    text-shadow: none;
    -gtk-icon-shadow: none;
    outline-style: none;
}}
.fm-popover scrolledwindow, .fm-popover viewport {{
    background-color: transparent;
    background-image: none;
    border: none;
}}
.fm-sec-header, .fm-panel-header {{
    color: {t['accent']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(13.5)};
    font-weight: 700;
}}
.fm-sub {{ color: {t['muted']}; font-size: {fs(11)}; }}
.fm-muted {{ color: {t['muted']}; }}
.fm-accent {{ color: {t['accent']}; }}
.fm-title {{
    color: {t['text']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(14)};
    font-weight: 700;
}}
.fm-item {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: {px(9)};
    padding: {px(7)} {px(10)};
    color: {t['text']};
    font-size: {fs(12.5)};
    font-weight: 600;
    box-shadow: none;
    text-shadow: none;
    background-image: none;
    min-height: 0;
}}
.fm-item:hover {{
    background-color: {_rgba(t['accent'], 0.13)};
    border-color: {_rgba(ink, 0.30)};
    color: {t['accent']};
}}
.fm-item:active {{ background-color: {_rgba(t['accent'], 0.24)}; }}
.fm-item-danger:hover {{
    background-color: {danger_bg};
    border-color: {danger_border};
    color: {danger};
}}
/* Windows-style Start menu (apps popover) */
.fm-start-title {{
    color: {t['accent']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(20)};
    font-weight: 700;
}}
.fm-start-sub {{
    color: {t['muted']};
    font-size: {fs(10.5)};
    font-weight: 600;
    margin-bottom: {px(3)};
}}
.fm-start-count {{
    color: {t['muted']};
    font-size: {fs(10.5)};
    font-weight: 600;
}}
.fm-start-search {{
    font-size: {fs(13.5)};
    padding: {px(9)} {px(12)};
    border-radius: {px(12)};
}}
.fm-start-search-hint {{
    color: {_rgba(t['muted'], 0.82)};
    font-size: {fs(13.5)};
}}
.fm-start-scroll scrollbar {{ min-width: {px(8)}; }}
.fm-start-scroll scrollbar slider {{ min-width: {px(6)}; background-color: {_rgba(t['accent'], 0.48)}; }}
.fm-start-sec {{ font-size: {fs(12.5)}; }}
.fm-start-hint {{ color: {t['muted']}; font-size: {fs(10.2)}; font-weight: 500; }}
.fm-start-tile {{
    background-color: transparent;
    background-image: none;
    border: 1.5px solid transparent;
    border-radius: {px(11)};
    padding: {px(7)} {px(5)} {px(6)} {px(5)};
    min-height: {px(68)};
    box-shadow: none;
    text-shadow: none;
}}
.fm-start-tile:hover {{
    background-color: {_rgba(t['accent'], 0.13)};
    border-color: {_rgba(ink, 0.30)};
}}
.fm-start-tile:active {{ background-color: {_rgba(t['accent'], 0.24)}; }}
.fm-start-tile-name {{
    color: {t['text']};
    font-size: {fs(10.8)};
    font-weight: 600;
}}
.fm-start-divider {{
    background-color: {_rgba(ink, 0.16)};
    min-height: 1px;
    margin: {px(1)} 0;
}}
.fm-start-app {{
    background-color: transparent;
    background-image: none;
    border: 1.5px solid transparent;
    border-radius: {px(9)};
    padding: {px(6)} {px(9)};
    box-shadow: none;
    text-shadow: none;
    min-height: 0;
}}
.fm-start-app:hover {{
    background-color: {_rgba(t['accent'], 0.10)};
    border-color: {_rgba(ink, 0.20)};
}}
.fm-start-app.fm-start-selected {{
    background-color: {_rgba(t['accent'], 0.18)};
    border-color: {_rgba(ink, 0.36)};
}}
.fm-start-app-name {{
    color: {t['text']};
    font-size: {fs(12.5)};
    font-weight: 600;
}}
.fm-start-app-gen {{
    color: {t['muted']};
    font-size: {fs(10.2)};
    font-weight: 400;
}}
.fm-start-empty {{
    color: {t['muted']};
    font-size: {fs(12)};
    padding: {px(20)} {px(8)};
}}
.fm-start-footer {{
    border-top: 1.5px solid {_rgba(ink, 0.16)};
    padding-top: {px(6)};
    margin-top: {px(1)};
}}
.fm-start-user {{
    background-color: transparent;
    background-image: none;
    border: 1.5px solid transparent;
    border-radius: {px(10)};
    padding: {px(4)} {px(10)} {px(4)} {px(4)};
    box-shadow: none;
    text-shadow: none;
    min-height: 0;
}}
.fm-start-user:hover {{
    background-color: {_rgba(t['accent'], 0.12)};
    border-color: {_rgba(ink, 0.26)};
}}
.fm-start-avatar {{
    background-color: {t['accent']};
    color: {t['accent_fg']};
    border: 2px solid {_rgba(ink, 0.55)};
    border-radius: 99px;
    min-width: {px(24)};
    min-height: {px(24)};
    padding: 0;
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(15)};
    font-weight: 700;
}}
.fm-start-user-name {{
    color: {t['text']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(13)};
    font-weight: 700;
}}
.fm-start-user-sub {{
    color: {t['muted']};
    font-size: {fs(9.8)};
    font-weight: 500;
}}
.fm-start-power {{
    background-color: {_rgba(t['accent'], 0.10)};
    background-image: none;
    border: 1.5px solid {_rgba(ink, 0.34)};
    border-radius: {px(10)};
    padding: {px(6)} {px(12)};
    color: {t['text']};
    font-size: {fs(12)};
    font-weight: 700;
    box-shadow: none;
    text-shadow: none;
    min-height: 0;
}}
.fm-start-power:hover {{
    background-color: {danger_bg};
    border-color: {danger_border};
    color: {danger};
}}
.fm-rec-option {{ padding: {px(8)} {px(10)}; }}
.fm-rec-title {{ font-size: {fs(12.5)}; font-weight: 600; }}
.fm-rec-detail {{ color: {t['muted']}; font-size: {fs(10.5)}; font-weight: 400; }}
.fm-rec-option:hover .fm-rec-detail {{ color: {_rgba(t['text'], 0.86)}; }}
.fm-rec-badge {{
    color: {danger};
    background-color: {danger_bg};
    border: 1px solid {danger_border};
    border-radius: 99px;
    padding: {px(2)} {px(8)};
    font-size: {fs(9.5)};
    font-weight: 700;
}}
.fm-rec-elapsed {{
    color: {t['text']};
    font-family: "Zen Maru Gothic", "JetBrains Mono", monospace;
    font-size: {fs(20)};
    font-weight: 700;
}}
.fm-icon-btn {{
    background-color: transparent;
    background-image: none;
    border: 1px solid transparent;
    border-radius: {px(9)};
    padding: {px(5)};
    color: {t['muted']};
    box-shadow: none;
    text-shadow: none;
    min-width: 0;
    min-height: 0;
}}
.fm-icon-btn:hover {{
    background-color: {_rgba(t['accent'], 0.14)};
    border-color: {_rgba(ink, 0.32)};
    color: {t['accent']};
}}
.fm-entry, .fm-ai-entry {{
    background-color: {entry_bg};
    background-image: none;
    border: 1.5px solid {_rgba(ink, 0.38)};
    border-radius: {px(9)};
    color: {t['text']};
    caret-color: {t['accent']};
    padding: {px(7)} {px(10)};
    font-size: {fs(12.5)};
    box-shadow: none;
    min-height: 0;
}}
.fm-entry:focus, .fm-ai-entry:focus {{
    background-color: {entry_bg_focus};
    border-color: {t['accent']};
}}
.fm-chip {{
    background-color: {_rgba(t['accent'], 0.10)};
    border: 1.5px solid {_rgba(ink, 0.28)};
    border-radius: 99px;
    padding: {px(5)} {px(11)};
    color: {t['text']};
    font-size: {fs(12)};
    font-weight: 600;
}}
.fm-chip:hover {{ background-color: {_rgba(t['accent'], 0.18)}; }}
.fm-chip-on {{
    background-color: {t['accent']};
    border: 1.5px solid {_rgba(ink, 0.60)};
    color: {t['accent_fg']};
}}
.fm-track, .fm-meter-track {{
    background-color: {_rgba(ink, 0.13)};
    border-radius: 99px;
    min-height: {px(5)};
}}
.fm-fill, .fm-meter-fill {{
    background-color: {t['accent']};
    border-radius: 99px;
    min-height: {px(5)};
}}
.fm-dot-on, .fm-status-dot-on {{
    background-color: {t['accent']};
    border-radius: 99px;
    min-width: {px(9)};
    min-height: {px(9)};
}}
.fm-dot-off, .fm-status-dot-off {{
    background-color: {_rgba(ink, 0.20)};
    border-radius: 99px;
    min-width: {px(9)};
    min-height: {px(9)};
}}
.fm-danger-dot {{
    background-color: {danger};
    border-radius: 99px;
    min-width: {px(9)};
    min-height: {px(9)};
}}
.fm-scroll {{ background-color: transparent; border: none; }}
.fm-scroll scrollbar {{ background-color: transparent; border: none; min-width: {px(6)}; }}
.fm-scroll scrollbar slider {{
    background-color: {_rgba(t['accent'], 0.42)};
    border-radius: 99px;
    min-width: {px(4)};
}}
.fm-msg-user {{
    color: {t['text']};
    background-color: {_rgba(t['accent'], 0.13)};
    border: 1.5px solid {_rgba(ink, 0.24)};
    border-radius: {px(11)};
    padding: {px(8)} {px(10)};
}}
.fm-msg-bot {{
    color: {t['text']};
    background-color: {_rgba(surf, 0.78)};
    border: 1.5px solid {_rgba(ink, 0.22)};
    border-radius: {px(11)};
    padding: {px(8)} {px(10)};
}}
.fm-ai-status {{ color: {t['muted']}; font-size: {fs(11.5)}; }}
.fm-ai-mic-active, .fm-ai-mic-active:hover {{
    background-color: {danger_bg};
    border: 1.5px solid {danger_border};
    color: {danger};
}}
.fm-danger {{ color: {danger}; }}
.fm-card {{
    background-color: {_rgba(surf, 0.72)};
    border: 1.5px solid {_rgba(ink, 0.22)};
    border-radius: {px(11)};
    padding: {px(7)} {px(9)};
}}
.fm-divider {{ background-color: {_rgba(ink, 0.18)}; min-height: 1px; }}
.fm-preset-dot {{ border-radius: 99px; min-width: {px(12)}; min-height: {px(12)}; }}
.fm-hint {{ color: {t['muted']}; font-size: {fs(11)}; }}

/* Paper bookmark rail */
.fm-rail {{
    background-color: {_rgba(surf, 0.975)};
    {fiber}
    border-right: 2px solid {_rgba(ink, 0.78)};
    color: {t['text']};
    box-shadow: inset 5px 0 0 {t['accent']};
}}
.fm-rail-right {{
    border-right: none;
    border-left: 2px solid {_rgba(ink, 0.78)};
    box-shadow: inset -5px 0 0 {t['accent']};
}}
.fm-rail-bottom {{
    border-right: none;
    border-left: none;
    border-top: 2px solid {_rgba(ink, 0.78)};
    box-shadow: inset 0 5px 0 {t['accent']};
}}
.fm-rail-horizontal {{
    color: {t['accent']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(15)};
    font-weight: 700;
}}
.fm-rail-sep {{
    background-color: {_rgba(ink, 0.20)};
    min-width: 1px;
}}
.fm-rail-scroll, .fm-rail-scroll viewport {{
    background-color: transparent;
    border: none;
}}
.fm-rail button {{
    background-image: none;
    box-shadow: none;
    text-shadow: none;
    -gtk-icon-shadow: none;
    outline-style: none;
    min-width: 0;
    min-height: 0;
}}
.fm-rail-apps {{
    min-width: {px(34)};
    min-height: {px(34)};
    border-radius: {px(11)};
    background-color: {t['accent']};
    border: 2px solid {_rgba(ink, 0.70)};
    color: {t['accent_fg']};
    padding: 0;
    box-shadow: 2px 2px 0 {_rgba(ink, 0.28)};
}}
.fm-rail-apps:hover {{
    background-color: {t['accent_soft']};
    border-color: {_rgba(ink, 0.80)};
    color: {t['accent_fg']};
}}
.fm-rail-btn {{
    background-color: transparent;
    border: 1.5px solid transparent;
    border-radius: {px(9)};
    padding: {px(5)};
    color: {t['muted']};
}}
.fm-rail-btn:hover {{
    background-color: {_rgba(t['accent'], 0.13)};
    border-color: {_rgba(ink, 0.32)};
    color: {t['accent']};
}}
.fm-rail-btn-active {{
    background-color: {_rgba(t['accent'], 0.18)};
    border-color: {_rgba(ink, 0.38)};
    color: {t['accent']};
}}
.fm-rail-hub-recording {{
    background-color: {danger_bg};
    border-color: {danger_border};
    color: {danger};
}}
.fm-rail-hub-recording:hover {{
    background-color: {_rgba(t['accent'], 0.30)};
    border-color: {_rgba(ink, 0.55)};
    color: {t['accent']};
}}
.fm-rail-ai {{
    background-color: {_rgba(t['accent'], 0.14)};
    border: 1.5px solid {_rgba(ink, 0.42)};
    color: {t['accent']};
}}
.fm-rail-ai:hover {{
    background-color: {t['accent']};
    border-color: {_rgba(ink, 0.65)};
    color: {t['accent_fg']};
}}
.fm-rail-btn-off {{ color: {danger}; }}
.fm-rail-btn-off:hover {{ color: {danger}; background-color: {danger_bg}; }}
.fm-rail-power:hover {{
    background-color: {danger_bg};
    border-color: {danger_border};
    color: {danger};
}}
.fm-rail .fm-ws-btn {{
    min-width: {px(24)};
    min-height: {px(22)};
    border-radius: 99px;
    background-color: transparent;
    border: 1.5px solid {_rgba(ink, 0.32)};
    padding: 0;
    color: {_rgba(t['text'], 0.82)};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(12)};
    font-weight: 700;
}}
.fm-rail .fm-ws-btn:hover {{
    background-color: {_rgba(t['accent'], 0.14)};
    border-color: {t['accent']};
    color: {t['accent']};
}}
.fm-rail .fm-ws-btn-active {{
    min-width: {px(24)};
    min-height: {px(22)};
    border-radius: 99px;
    background-color: {t['accent']};
    border: 1.5px solid {_rgba(ink, 0.62)};
    padding: 0;
    color: {t['accent_fg']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(12)};
    font-weight: 700;
    box-shadow: 1.5px 1.5px 0 {_rgba(ink, 0.30)};
}}
.fm-rail .fm-ws-btn-active:hover {{
    background-color: {t['accent_soft']};
    border-color: {_rgba(ink, 0.62)};
    color: {t['accent_fg']};
}}
.fm-rail-app-btn {{
    min-width: {px(32)};
    min-height: {px(32)};
    border-radius: {px(9)};
    background-color: transparent;
    border: 1.5px solid transparent;
    padding: 0;
    color: {t['muted']};
}}
.fm-rail-app-btn:hover {{
    background-color: {_rgba(t['accent'], 0.12)};
    border-color: {_rgba(ink, 0.26)};
}}
.fm-rail-app-btn-active {{
    background-color: {_rgba(t['accent'], 0.16)};
    border-color: {_rgba(ink, 0.42)};
}}
.fm-rail-vertical {{
    color: {_rgba(t['accent'], 0.88)};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(11)};
    font-weight: 700;
}}
.fm-rail-date {{
    color: {t['text']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: {fs(14)};
    font-weight: 700;
}}
.fm-rail-time {{
    color: {t['accent']};
    font-size: {fs(13)};
    font-weight: 700;
}}
.fm-rail-bat-lbl {{
    color: {t['muted']};
    font-size: {max(9, int(round(8.5 * ui_scale)))}px;
    font-weight: 600;
}}
.fm-rail-bottom .fm-rail-date {{ font-size: {fs(13)}; }}
.fm-rail-bottom .fm-rail-time {{ font-size: {fs(13)}; }}

/* Preferences / input dialogs — a sheet of sketchbook paper */
.fm-prefs-window {{
    background-color: {_rgba(surf, 0.99)};
    color: {t['text']};
}}
.fm-prefs-root {{
    background-color: {_rgba(surf, 0.99)};
    {fiber}
    color: {t['text']};
}}
.fm-prefs-window label {{ color: {t['text']}; }}
.fm-prefs-window .fm-muted {{ color: {t['muted']}; }}
.fm-prefs-title {{
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: 30px;
    font-weight: 700;
    color: {t['text']};
}}
.fm-prefs-sub {{ font-size: 11.5px; color: {t['muted']}; }}
.fm-prefs-window .fm-section-title {{
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-weight: 700;
    font-size: 17px;
    color: {t['accent']};
    margin-top: 10px;
}}
.fm-prefs-window notebook header {{
    background-color: transparent;
    background-image: none;
    border-color: {_rgba(ink, 0.20)};
    box-shadow: none;
}}
.fm-prefs-window notebook tab {{
    color: {t['muted']};
    font-family: "Kalam", "Zen Maru Gothic", cursive;
    font-size: 15px;
    font-weight: 700;
    padding: 7px 16px;
    margin: 4px 3px 0 3px;
    background-color: transparent;
    border: 1.5px solid transparent;
    border-bottom: none;
    border-radius: 10px 10px 0 0;
}}
.fm-prefs-window notebook tab:hover {{
    background-color: {_rgba(t['accent'], 0.09)};
    color: {t['text']};
}}
.fm-prefs-window notebook tab:checked {{
    color: {t['accent']};
    background-color: {_rgba(surf, 0.92)};
    border: 1.5px solid {_rgba(ink, 0.45)};
    border-bottom: 3px solid {t['accent']};
    box-shadow: none;
}}
.fm-prefs-window notebook stack {{ background-color: transparent; background-image: none; }}
.fm-prefs-window entry, .fm-prefs-window spinbutton {{
    background-color: {entry_bg};
    background-image: none;
    border: 1.5px solid {_rgba(ink, 0.36)};
    border-radius: 9px;
    color: {t['text']};
    caret-color: {t['accent']};
    padding: 5px 8px;
    box-shadow: none;
}}
.fm-prefs-window entry:focus, .fm-prefs-window spinbutton:focus {{ border-color: {t['accent']}; }}
.fm-prefs-window button {{
    background-color: {_rgba(surf, 0.92)};
    {fiber}
    border: 1.5px solid {_rgba(ink, 0.48)};
    border-radius: 9px;
    color: {t['text']};
    box-shadow: 2px 2px 0 {_rgba(ink, 0.22)};
    text-shadow: none;
    padding: 5px 11px;
}}
.fm-prefs-window button:hover {{
    background-color: {_rgba(t['accent'], 0.12)};
    border-color: {t['accent']};
    color: {t['accent']};
}}
.fm-prefs-window button:active {{
    background-color: {_rgba(t['accent'], 0.22)};
    box-shadow: none;
}}
.fm-prefs-window button.suggested-action {{
    background-color: {t['accent']};
    border-color: {_rgba(ink, 0.62)};
    color: {t['accent_fg']};
    font-weight: 700;
    box-shadow: 2px 2px 0 {_rgba(ink, 0.35)};
}}
.fm-prefs-window button.suggested-action:hover {{
    background-color: {t['accent_soft']};
    color: {t['accent_fg']};
}}
.fm-prefs-window switch {{
    background-color: {_rgba(ink, 0.12)};
    background-image: none;
    border: 1.5px solid {_rgba(ink, 0.42)};
    border-radius: 99px;
    box-shadow: none;
    min-width: {px(42)};
    min-height: {px(23)};
}}
.fm-prefs-window switch:checked {{
    background-color: {t['accent']};
    border-color: {_rgba(ink, 0.55)};
}}
.fm-prefs-window switch slider {{
    background-color: {paper_hi};
    background-image: none;
    border: 1px solid {_rgba(ink, 0.30)};
    border-radius: 99px;
    box-shadow: 0 1px 2px rgba(30, 22, 18, 0.30);
    min-width: {px(16)};
    min-height: {px(16)};
}}
.fm-prefs-window checkbutton check {{
    background-color: {entry_bg};
    background-image: none;
    border: 1.5px solid {_rgba(ink, 0.42)};
    border-radius: 5px;
    box-shadow: none;
}}
.fm-prefs-window checkbutton check:checked {{
    background-color: {t['accent']};
    border-color: {_rgba(ink, 0.55)};
    color: {t['accent_fg']};
}}
.fm-prefs-window combobox button {{ padding: 4px 9px; }}
.fm-prefs-window scale trough {{
    background-color: {_rgba(ink, 0.14)};
    border: none;
    border-radius: 99px;
    min-height: 5px;
}}
.fm-prefs-window scale highlight {{ background-color: {t['accent']}; border-radius: 99px; }}
.fm-prefs-window scale slider {{
    background-color: {t['accent']};
    background-image: none;
    border: 2px solid {_rgba(surf, 0.95)};
    border-radius: 99px;
    min-width: 13px;
    min-height: 13px;
    box-shadow: 0 1px 2px {_rgba(ink, 0.35)};
}}
.fm-prefs-window scrolledwindow, .fm-prefs-window viewport {{ background-color: transparent; border: none; }}
.fm-prefs-window separator {{ background-color: {_rgba(ink, 0.16)}; }}
.fm-prefs-window .fm-prefs-row {{
    background-color: {_rgba(surf, 0.70)};
    border: 1.5px solid {_rgba(ink, 0.16)};
    border-radius: 11px;
    padding: 8px 11px;
}}
"""
