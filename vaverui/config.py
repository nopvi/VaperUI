"""Configuration, paths and cache helpers for VaverUI on Hyprland.

The JSON schema and CLI actions intentionally stay compatible with the original
GNOME edition, with XDG-aware paths and a few Hyprland-specific options added.
"""

import json
import os
import subprocess
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
DATA_DIR = ROOT_DIR / "data"

CONFIG_DIR = Path(
    os.environ.get("VAVERUI_CONFIG_DIR")
    or (Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "vaverui")
).expanduser()
CACHE_DIR = Path(
    os.environ.get("VAVERUI_CACHE_DIR")
    or (Path(os.environ.get("XDG_CACHE_HOME", "~/.cache")).expanduser() / "vaverui")
).expanduser()
CACHE_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_PATHS = [
    Path(os.environ.get("VAVERUI_CONFIG_FILE") or (CONFIG_DIR / "config.json")).expanduser(),
    ROOT_DIR / "config.json",
]

SECRET_KEYS = {"freellm_api_key", "ha_token"}

CONFIG_DOCS = {
    "city": ("Weather city", 'e.g. "Pune", "London"'),
    "weather_cities": ("Optional list of cities to cycle on click", 'JSON array e.g. ["Pune", "London"]'),
    "weather_unit": ("Temperature unit", "celsius | fahrenheit"),
    "clock_24h": ("24-hour clock", "true | false (12-hour with AM/PM)"),
    "language": ("UI language (reserved)", "only 'en' is bundled; more languages later"),
    "preferred_monitor": ("Monitor that hosts the HUD", '"primary" (focused) or a connector name like "DP-1", or an index'),
    "calendar_ics": ("Path to your calendar file", "ICS format"),
    "agenda_days": ("Days of upcoming agenda events to show (1-7)", "default 1"),
    "todos_file": ("Path to the to-do list file", "JSON"),
    "notes_file": ("Path to the quick-notes file (Moss 'remember this' notes)", "JSON"),
    "memory_file": ("Path to the assistant's long-term memory file", "JSON"),
    "wallpaper_path": ("Saved wallpaper (re-applied at login; also used for the 'auto' theme)", 'set with: vaverui wallpaper <path> — empty = auto-detect from awww/swww'),
    "github_username": ("GitHub user for the contributions widget", "your GitHub username, e.g. nopvi"),
    "freellm_url": ("FreeLLM AI API base URL", "default http://127.0.0.1:3001"),
    "freellm_api_key": ("FreeLLM API key", "stored in plaintext, keep screenshots clean"),
    "freellm_model": ("FreeLLM model name", "e.g. auto"),
    "freellm_voice": ("Text-to-speech voice", "e.g. alloy"),
    "ha_url": ("Home Assistant URL", "default http://127.0.0.1:8123"),
    "ha_token": ("Home Assistant long-lived token", "stored in plaintext, keep screenshots clean"),
    "matter_hub_url": ("Alexa Matter bridge URL", "default http://127.0.0.1:8482"),
    "bt_speaker_mac": ("Bluetooth speaker MAC address", "found in bluetoothctl devices"),
    "bt_speaker_name": ("Bluetooth speaker display name", "e.g. Aavante Bar 1190"),
    "router_ip": ("Router gateway IP for Smart Home status", "auto-detected from default route if unset"),
    "rss_url": ("RSS feed URL", "e.g. https://hnrss.org/frontpage"),
    "rss_source_label": ("Label shown above the RSS feed", "e.g. Hacker News"),
    "rss_feeds": ("Optional list of RSS feeds", 'JSON array of {"label": "...", "url": "..."}'),
    "rail_label": ("Handwritten label on the paper bar", "e.g. VAVERUI • ANIME PAPER"),
    "rail_position": ("Where the paper bar sits", "bottom (dock) | left | right"),
    "app_menu_pinned": ("Apps pinned to the Start menu grid", 'JSON array of .desktop IDs/names e.g. ["firefox.desktop", "kitty.desktop"]'),
    "theme": ("Color scheme preset", "anime-paper | sakura-letter | matcha-sketch | midnight-manga | blueprint-sky | auto"),
    "theme_colors": ("Custom color overrides", "JSON object: accent, accent_soft, accent_fg, muted, text, surface_rgb"),
    "surface_opacity": ("Paper backdrop opacity (0.45-0.95)", "default 0.80"),
    "focus_min": ("Focus timer work duration (minutes)", "default 25"),
    "break_min": ("Focus timer break duration (minutes)", "default 5"),
    "focus_auto_break": ("Auto-start break when focus finishes", "true | false"),
    "focus_sound": ("Play chime when focus/break finishes", "true | false"),
    "recorder_audio": ("Default audio source for screen recording", "mute | system | both (System + mic)"),
    "record_dir": ("Output folder for screen recordings", "default ~/Videos/Recordings"),
    "record_fps": ("Screen recording frame rate (15-120)", "default 60"),
    "record_quality": ("gpu-screen-recorder quality preset", "low | medium | high | very_high | ultra"),
    "moss_enabled": ("Show Moss, the desktop companion", "true | false"),
    "moss_keep_running_on_lock": ("Keep Moss running when the screen is fullscreen or locked", "true | false"),
    "layout_edit_mode": ("Allow drag-and-drop repositioning of HUD panels", "true | false"),
    "widget_positions": ("Saved [x, y] HUD coordinates for widget panels", "JSON object"),
    "collapsed_sections": ("Section headers kept collapsed across reloads", "JSON array"),
    "moss": ("Desktop companion customization", "JSON object: name, species (mochi|moss|pebble|bramble|lumi|pip), skin (paper-cream|terracotta|forest-moss|ocean-slime|sakura-puff|midnight-ink), scale, roam_enabled, sleep_timeout_sec, show_thought_bubbles, show_fireflies, show_on_lock_screen, greeting_on_unlock, greeting_text"),
    "widgets": ("Per-widget on/off toggles", "JSON object: clock, weather, todos, music, lyrics, focus, notifications, agenda, system, notes, github, rss, docker, smarthome, ai, moss — set any to false to hide it"),
    "refresh_intervals": ("Widget refresh rates in seconds", "JSON object: clock_sec, system_sec, mpris_sec, docker_sec, agenda_sec, weather_sec, github_sec, rss_sec"),
}

WIDGET_KEYS = [
    "clock", "weather", "todos", "music", "lyrics", "focus", "notifications",
    "agenda", "system", "notes", "github", "rss", "docker", "smarthome", "ai", "moss",
]


def config_file_path() -> Path:
    """User configuration file (first object in CONFIG_PATHS)."""
    return Path(CONFIG_PATHS[0]).expanduser()


def _read_json_file(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def _deep_merge(base: dict, overlay: dict) -> dict:
    out = dict(base or {})
    for k, v in (overlay or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config():
    """Defaults (repo config.json) overlaid with the user's config.json."""
    merged = {}
    # Later paths have lower priority; iterate reversed so the user file wins.
    for p in reversed(CONFIG_PATHS):
        data = _read_json_file(p)
        if isinstance(data, dict):
            merged = _deep_merge(merged, data)
    return merged


def _merged_config():
    """User config on top of repo defaults (same as load_config, no writes)."""
    return load_config()


def is_fresh(path: Path, ttl_sec: int) -> bool:
    path = Path(path)
    return path.exists() and (time.time() - path.stat().st_mtime) < ttl_sec


def read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def write_json(path: Path, data):
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)
        return True
    except Exception:
        return False


def _parse_value(raw):
    """Turn a CLI string into the right JSON type (bool, number, JSON, or string)."""
    t = raw.strip()
    low = t.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        pass
    if t.startswith(("{", "[")):
        try:
            return json.loads(t)
        except Exception:
            pass
    return t


def _write_user_config(user_data: dict):
    cfg_file = config_file_path()
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    return write_json(cfg_file, user_data)


def save_config(cfg: dict):
    """Merge a full/partial config dict into the user config and save atomically."""
    user = _read_json_file(config_file_path())
    if not isinstance(user, dict):
        user = {}
    user = _deep_merge(user, cfg)
    return _write_user_config(user)


def handle_config(cfg, action, arg):
    cfg_file = config_file_path()

    if action in ("", "list", "show"):
        rows = []
        for k in sorted(set(list(CONFIG_DOCS) + list(cfg))):
            if k.startswith("_"):
                continue
            doc, hint = CONFIG_DOCS.get(k, ("Custom option", "added manually"))
            v = cfg.get(k, "<unset>")
            if k in SECRET_KEYS and isinstance(v, str) and v:
                v = v[:4] + "…******"
            rows.append({"key": k, "value": v, "doc": doc, "hint": hint})
        return {"config_file": str(cfg_file), "options": rows}

    if action == "get":
        if not arg:
            return {"ok": False, "error": 'usage: vaverui-data config --action get --arg "city"'}
        if arg not in cfg:
            return {"ok": False, "error": f"unknown or unset key: {arg}"}
        v = cfg.get(arg)
        if arg in SECRET_KEYS and isinstance(v, str) and v:
            v = v[:4] + "…******"
        return {"ok": True, "key": arg, "value": v}

    if action == "set":
        if "=" not in arg:
            return {"ok": False, "error": 'usage: vaverui-data config --action set --arg "city=London"'}
        key, _, raw = arg.partition("=")
        key, raw = key.strip(), raw.strip()
        if not key:
            return {"ok": False, "error": "missing key before '='"}
        if key in SECRET_KEYS and (not raw or raw.startswith("…")):
            return {"ok": False, "error": f"refusing to blank or copy masked value for {key}; pass the full secret"}
        user = _read_json_file(cfg_file)
        if not isinstance(user, dict):
            user = {}
        user[key] = _parse_value(raw)
        _write_user_config(user)
        return {
            "ok": True,
            "key": key,
            "value": user[key],
            "note": "Applied live within about a second; monitor or rail-position changes reload the HUD.",
        }

    if action in ("unset", "reset"):
        if not arg:
            return {"ok": False, "error": "usage: vaverui-data config --action unset --arg <key>"}
        user = _read_json_file(cfg_file)
        if not isinstance(user, dict) or arg not in user:
            return {"ok": False, "error": f"unknown key in user config: {arg}"}
        user.pop(arg, None)
        _write_user_config(user)
        return {"ok": True, "removed": arg}

    if action == "open":
        try:
            cfg_file.parent.mkdir(parents=True, exist_ok=True)
            if not cfg_file.exists():
                _write_user_config(load_config())
            subprocess.Popen(["xdg-open", str(cfg_file)])
            return {"ok": True, "opened": str(cfg_file)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    return {"ok": False, "error": f"unknown config action: {action} (use list, get, set, unset, open)"}
