"""Main controller for the VaverUI desktop on Arch Linux + Hyprland.

Owns the two layer-shell surfaces (background HUD + paper rail/dock), all
popovers, timers, backend worker threads, config hot-reload, focus timer,
Moss companion state and the Unix-socket IPC used by CLI/keybinds.
"""

import argparse
import ast
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import date, datetime

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import __version__, hyprland, media, smarthome, system, terminal  # noqa: E402
from . import ai as ai_mod  # noqa: E402
from .config import (  # noqa: E402
    CACHE_DIR,
    CONFIG_DIR,
    WIDGET_KEYS,
    config_file_path,
    load_config,
    read_json,
    save_config,
    write_json,
)
from .hud import HudWindow, fmt_time  # noqa: E402
from .ipc import socket_path  # noqa: E402
from .moss_render import MossState  # noqa: E402
from .recorder import (  # noqa: E402
    RecorderController,
    clamp_fps,
    normalize_mode,
    normalize_quality,
)
from .panels import (  # noqa: E402
    PANEL_CLASSES,
    AiPanel,
    InputPanel,
)
from .rail import RailWindow  # noqa: E402
from .themes import (  # noqa: E402
    LAYOUT_PRESETS,
    MOSS_SKINS,
    COMPANION_SPECIES,
    THEME_PRESETS,
    build_gtk_css,
    normalize_rail_position,
    resolve_moss_config,
    resolve_theme_tokens,
)


def _today_str():
    return date.today().isoformat()


def _to_int(value, default=0, low=None, high=None):
    try:
        out = int(float(value))
    except (TypeError, ValueError):
        out = default
    if low is not None:
        out = max(low, out)
    if high is not None:
        out = min(high, out)
    return out


def _norm_widgets(raw):
    out = {}
    if isinstance(raw, dict):
        for k in WIDGET_KEYS:
            if k in raw:
                out[k] = raw[k] is not False
    return out


class ForestMintApp:
    def __init__(self, argv=None):
        self._quitting = False
        self._timers = []
        self._css_provider = None
        self._cfg_monitor = None
        self._cfg_reload_timer = None
        self._ipc_server = None
        self._ipc_thread = None
        self._ipc_conn = None
        self._notif_proc = None
        self._notif_thread = None

        # ------------------------------------------------------------ config
        self.cfg = load_config()
        self.auto_colors = None
        self.tokens = resolve_theme_tokens(self.cfg, self.auto_colors)
        self.moss_cfg = resolve_moss_config(self.cfg)
        self.ui_scale = 1.0

        # ------------------------------------------------------------- state
        self.data = {
            "weather": {},
            "todos": [],
            "notes": [],
            "mpris": {},
            "agenda": {"available": True, "events": []},
            "github": {},
            "rss": {},
            "system": {},
            "notifications": [],
            "control": {},
            "hyprland": {},
            "recorder": {},
        }
        self._mpris_at = time.monotonic()
        self._was_playing = False
        self._moss_sense_at = 0.0
        self._moss_sense_busy = False
        self._moss_last_save = time.monotonic()
        self._moss_last_tick = time.monotonic()

        # UI state
        self.hud = None
        self.rail = None
        self.panel = None
        self.monitor = {"width": 1920, "height": 1080, "x": 0, "y": 0, "_gdk_monitor": None}
        self.rail_w = 54
        self._hud_hidden = False
        self._rail_hidden = False
        self._active_monitor_pref = self.cfg.get("preferred_monitor", "primary")
        self._active_rail_pos = normalize_rail_position(self.cfg.get("rail_position"))

        # Toast
        self.toast = ""
        self.toast_until = 0.0
        self._toast_timer = None

        # Focus timer
        self.focus = {
            "secs": max(1, _to_int(self.cfg.get("focus_min"), 25)) * 60,
            "running": False,
            "mode": "focus",
            "count_today": 0,
            "date": _today_str(),
        }
        self._load_focus_state()

        # AI
        self.ai = {
            "status": "",
            "last_reply": "",
            "history": [],
            "busy": False,
            "speak": True,
        }
        self._ai_req_id = 0
        self._load_ai_state()

        # Notifications / DND
        self._notifs_path = CACHE_DIR / "notifications.json"
        self._dnd = False
        self._swaync_available = bool(shutil.which("swaync-client"))
        cached_notifs = read_json(self._notifs_path)
        if isinstance(cached_notifs, list):
            clean = []
            for n in cached_notifs[:5]:
                if not isinstance(n, dict):
                    continue
                clean.append({
                    "id": str(n.get("id") or f"{int(time.time() * 1000)}-{len(clean)}"),
                    "app": str(n.get("app") or "System"),
                    "title": str(n.get("title") or "Notification"),
                    "body": str(n.get("body") or ""),
                    "time": str(n.get("time") or ""),
                })
            self.data["notifications"] = clean

        # Screen recorder (control hub -> Screen Record)
        self.recorder = RecorderController(
            on_change=self._on_recorder_change,
            on_notify=self._notify_recorder,
            dispatch=GLib.idle_add,
            record_dir=self._record_dir_from_cfg(self.cfg),
            audio_mode=normalize_mode(self.cfg.get("recorder_audio")) or "system",
            fps=clamp_fps(self.cfg.get("record_fps", 60)),
            quality=normalize_quality(self.cfg.get("record_quality", "very_high")),
        )
        self.data["recorder"] = self.recorder.status()

        # Control / caching
        self.control = {}
        self._control_inflight = False
        self._live_inflight = False
        self._swaync_inflight = False
        self._hypr_inflight = False

        # Moss companion (needs config + loaded state)
        self._moss_path = CONFIG_DIR / "moss.json"
        self.moss_state = self._load_moss_state()
        self.moss = MossState(cfg=self.cfg)
        self.moss_docked = self.moss_state.get("docked", True) is not False
        self._moss_last_tick = time.monotonic()

        # Initial UI + services
        self._build_windows(initial=True)
        self._refresh_auto_colors_if_needed()
        self._watch_config()
        self._start_services()
        self._restore_pending_timers()
        self._refresh_all_initial()
        self._update_clock()
        self._hypr_tick()
        self._control_tick(initial=True)
        self._swaync_tick(initial=True)
        self._moss_schedule(50)

    # =====================================================================
    # Async helpers
    # =====================================================================
    def _async(self, fn, cb=None, err=None):
        def run():
            try:
                res = fn()
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[vaverui] background task failed: {exc}")
                res = err
            if cb is not None:
                GLib.idle_add(self._deliver_async, cb, res)

        threading.Thread(target=run, daemon=True).start()

    def _deliver_async(self, cb, res):
        if self._quitting:
            return False
        try:
            cb(res)
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[vaverui] async callback failed: {exc}")
        return False

    # =====================================================================
    # Monitor / windows / CSS
    # =====================================================================
    def _match_gdk_monitor(self, sel, mons):
        try:
            display = Gdk.Display.get_default()
        except Exception:
            display = None
        if display is None:
            return None
        try:
            count = display.get_n_monitors()
        except Exception:
            count = 0
        gmons = []
        for i in range(count):
            try:
                gmons.append(display.get_monitor(i))
            except Exception:
                pass
        if not gmons:
            return None
        if len(gmons) == 1:
            return gmons[0]
        if sel:
            for gm in gmons:
                try:
                    geom = gm.get_geometry()
                    gscale = float(gm.get_scale() or 1.0)
                    if (abs(geom.width * gscale - sel.get("width", 0)) <= 3
                            and abs(geom.height * gscale - sel.get("height", 0)) <= 3):
                        return gm
                except Exception:
                    pass
            try:
                if mons and len(mons) == len(gmons):
                    idx = mons.index(sel)
                    if 0 <= idx < len(gmons):
                        return gmons[idx]
            except Exception:
                pass
        try:
            gm = display.get_primary_monitor()
            if gm is not None:
                return gm
        except Exception:
            pass
        return gmons[0]

    def _choose_monitor(self):
        mons = []
        try:
            mons = hyprland.get_monitors()
        except Exception:
            mons = []
        sel = None
        if mons:
            try:
                sel = hyprland.select_monitor(self.cfg, mons)
            except Exception:
                sel = mons[0]
        gdk_mon = self._match_gdk_monitor(sel, mons)

        if sel:
            scale = float(sel.get("scale") or 1.0) or 1.0
            w = max(320, int(round(float(sel.get("width") or 1920) / scale)))
            h = max(240, int(round(float(sel.get("height") or 1080) / scale)))
            name = str(sel.get("name") or "")
            x = int(round(float(sel.get("x") or 0) / scale))
            y = int(round(float(sel.get("y") or 0) / scale))
            return {
                "width": w,
                "height": h,
                "x": x,
                "y": y,
                "name": name,
                "scale": scale,
                # Exclusive zones reserved by existing layers (bar, etc.),
                # [left, top, right, bottom] in logical px.
                "reserved": [int(v or 0) for v in (list(sel.get("reserved") or []) + [0, 0, 0, 0])[:4]],
                "_gdk_monitor": gdk_mon,
            }

        # Fallback: GDK monitor geometry when Hyprland isn't reachable.
        w, h, x, y = 1920, 1080, 0, 0
        name = ""
        scale = 1.0
        if gdk_mon is not None:
            try:
                geom = gdk_mon.get_geometry()
                w = max(640, int(geom.width))
                h = max(480, int(geom.height))
                x, y = int(geom.x), int(geom.y)
                scale = float(gdk_mon.get_scale() or 1.0)
                name = str(gdk_mon.get_model() or "")
            except Exception:
                pass
        return {
            "width": w, "height": h, "x": x, "y": y, "name": name,
            "scale": scale, "_gdk_monitor": gdk_mon,
        }

    def _ensure_css_provider(self):
        if self._css_provider is not None:
            return
        provider = Gtk.CssProvider()
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self._css_provider = provider

    def _apply_theme_css(self):
        if self._css_provider is None:
            return
        try:
            css = build_gtk_css(self.tokens, ui_scale=self.ui_scale)
            data = css.encode("utf-8")
            try:
                self._css_provider.load_from_data(data)
            except TypeError:
                self._css_provider.load_from_data(data, -1)
        except Exception as exc:
            print(f"[vaverui] CSS load failed: {exc}")
        # Keep kitty + Starship prompt colours aligned with the active theme.
        try:
            terminal.sync_terminal_theme(self.tokens)
        except Exception as exc:
            print(f"[vaverui] terminal theme sync failed: {exc}")

    def _build_windows(self, initial=False):
        if self.panel is not None:
            self.close_panel()
        for attr in ("hud", "rail"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
                setattr(self, attr, None)

        self.monitor = self._choose_monitor()
        w, h = self.monitor["width"], self.monitor["height"]
        s = min(w / 1920.0, h / 1080.0)
        self.rail_w = max(40, int(round(54 * s)))
        self.ui_scale = max(0.85, min(1.25, s if s > 0 else 1.0))
        self._ensure_css_provider()
        self._apply_theme_css()

        self.hud = HudWindow(self, self.monitor.get("_gdk_monitor"), width=w, height=h)
        self._sync_moss_to_hud(initial=True)
        self.hud.show_all()
        if self._hud_hidden:
            self.hud.hide()

        self.rail = RailWindow(self, self.monitor, self.rail_w)
        self.rail.update_clock(time.localtime())
        self.rail.update_cfg(self.cfg)
        if self.control:
            self.rail.update_controls(self.control)
        if self.data.get("system"):
            self.rail.update_system(self.data["system"])
        if self.data.get("hyprland"):
            self.rail.update_hyprland(self.data["hyprland"])
        if self.recorder is not None:
            self.rail.update_recorder(self.recorder.status())
        self.rail.show_all()
        if self._rail_hidden:
            self.rail.hide()

        self._active_monitor_pref = self.cfg.get("preferred_monitor", "primary")
        self._active_rail_pos = normalize_rail_position(self.cfg.get("rail_position"))

    def _sync_moss_to_hud(self, initial=False):
        if self.hud is None:
            return
        moss = self.moss
        hud = self.hud
        area = hud._moss_area()
        moss.area = area
        mscale = hud.s * float(self.moss_cfg.get("scale", 1.0) or 1.0)
        ax, ay, aw, ah = area
        st = self.moss_state
        if self.moss_docked:
            moss.x, moss.y = ax, ay
            moss.roam_target = None
        else:
            x, y = st.get("x"), st.get("y")
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                moss.x = max(ax - 20 * mscale, min(ax + aw - 20 * mscale, float(x)))
                moss.y = max(ay - 20 * mscale, min(ay + ah - 30 * mscale, float(y)))
            else:
                moss.x = ax + aw * 0.62
                moss.y = ay + ah * 0.72
        if not initial:
            hud.refresh_moss_area()
            if self.moss_docked:
                moss.x, moss.y = ax, ay
            hud.queue_moss_draw()

    def _ui_scale(self):
        return self.ui_scale

    # =====================================================================
    # Config reload / theme
    # =====================================================================
    def _watch_config(self):
        try:
            path = config_file_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            self._cfg_dir_monitor = Gio.File.new_for_path(str(path.parent)).monitor_directory(
                Gio.FileMonitorFlags.NONE, None
            )
            self._cfg_dir_monitor.connect("changed", self._on_cfg_file_changed)
        except Exception as exc:
            print(f"[vaverui] config monitor unavailable: {exc}")

    def _on_cfg_file_changed(self, _monitor, file, _other, _event):
        try:
            name = file.get_basename() if file else ""
        except Exception:
            name = ""
        if name and name != config_file_path().name:
            return
        if self._cfg_reload_timer is not None:
            try:
                GLib.source_remove(self._cfg_reload_timer)
            except Exception:
                pass
        self._cfg_reload_timer = GLib.timeout_add(500, self._debounced_config_reload)

    def _debounced_config_reload(self):
        self._cfg_reload_timer = None
        if not self._quitting:
            self._reload_config()
        return False

    def _reload_config(self):
        old_cfg = self.cfg
        self.cfg = load_config()
        cfg = self.cfg
        if cfg.get("theme") != "auto":
            self.auto_colors = None
        self.tokens = resolve_theme_tokens(cfg, self.auto_colors)
        self.moss_cfg = resolve_moss_config(cfg)
        self._apply_theme_css()

        new_rail_pos = normalize_rail_position(cfg.get("rail_position"))
        new_mon_pref = cfg.get("preferred_monitor", "primary")
        if new_mon_pref != self._active_monitor_pref or new_rail_pos != self._active_rail_pos:
            self._build_windows()
        else:
            if self.hud is not None:
                self.hud.queue_full()
                self._sync_moss_to_hud()
            if self.rail is not None:
                self.rail.update_cfg(cfg)
                self.rail.update_clock(time.localtime())
                self.rail.refresh_theme()

        if not self.focus.get("running"):
            self.focus_reset(persist=True, silent=True)

        # Refresh only what the changed config keys affect.
        keys = set(cfg.keys()) | set(old_cfg.keys())
        changed = {k for k in keys if old_cfg.get(k) != cfg.get(k)}
        if not changed or changed & {"city", "weather_unit", "weather_cities"}:
            self.refresh_widget("weather")
        if not changed or changed & {"todos_file"}:
            self.refresh_widget("todos")
        if not changed or changed & {"notes_file"}:
            self.refresh_widget("notes")
        if not changed or changed & {"calendar_ics", "agenda_days"}:
            self.refresh_widget("agenda")
        if not changed or changed & {"github_username"}:
            self.refresh_widget("github")
        if not changed or changed & {"rss_url", "rss_source_label", "rss_feeds"}:
            self.refresh_widget("rss")
        if not changed or changed & {"theme", "moss"} or cfg.get("theme") == "auto":
            self._refresh_auto_colors_if_needed()
        if changed & {"wallpaper_path"}:
            raw = str(cfg.get("wallpaper_path") or "").strip()
            if raw:
                target = os.path.abspath(os.path.expanduser(raw))
                if os.path.isfile(target):
                    active = hyprland.detect_wallpaper_path() or ""
                    if not active or os.path.abspath(os.path.expanduser(active)) != target:
                        self._async(
                            lambda t=target: hyprland.apply_wallpaper(t),
                            self._on_wallpaper_applied,
                        )
        if changed & {"moss"} or changed & {"moss_enabled"}:
            self._moss_last_save = time.monotonic()
        if changed & {"recorder_audio", "record_dir", "record_fps", "record_quality"}:
            self._configure_recorder()

    def _on_wallpaper_applied(self, applied):
        if not self._quitting and applied and self.cfg.get("theme") == "auto":
            self._refresh_auto_colors_if_needed()

    def _refresh_auto_colors_if_needed(self):
        if self.cfg.get("theme") != "auto":
            self.auto_colors = None
            return
        if self.auto_colors:
            self.tokens = resolve_theme_tokens(self.cfg, self.auto_colors)
            self._apply_theme_css()
        self._async(system.get_wallpaper_colors, self._apply_auto_colors)

    def _apply_auto_colors(self, cols):
        if self._quitting or self.cfg.get("theme") != "auto":
            return
        if not isinstance(cols, dict) or not cols.get("accent"):
            return
        self.auto_colors = cols
        self.tokens = resolve_theme_tokens(self.cfg, self.auto_colors)
        self._apply_theme_css()
        if self.hud is not None:
            self.hud.queue_full()
        if self.rail is not None:
            self.rail.refresh_theme()

    def _save_cfg_update(self, updates, toast=None):
        if not save_config(updates):
            self.show_toast("Could not save config.json")
            return False
        # Apply locally immediately; the FileMonitor will also reload within 500ms.
        self.cfg = load_config()
        self.tokens = resolve_theme_tokens(self.cfg, self.auto_colors)
        self.moss_cfg = resolve_moss_config(self.cfg)
        self._apply_theme_css()
        if self.hud is not None:
            self.hud.queue_full()
            self.hud.refresh_moss_area()
        if self.rail is not None:
            self.rail.update_cfg(self.cfg)
            self.rail.refresh_theme()
        if not self.focus.get("running"):
            self.focus_reset(persist=True, silent=True)
        if set(updates) & {"recorder_audio", "record_dir", "record_fps", "record_quality"}:
            self._configure_recorder()
        if toast:
            self.show_toast(toast)
        return True

    def set_theme(self, key):
        if key not in THEME_PRESETS:
            return
        if key == "auto":
            self.auto_colors = None
        else:
            self.auto_colors = None
        ok = self._save_cfg_update({"theme": key})
        if not ok:
            return
        if key == "auto":
            self._refresh_auto_colors_if_needed()
        self.show_toast(f"Theme: {THEME_PRESETS[key].get('label', key)}")

    def reset_accent(self):
        tc = self.cfg.get("theme_colors") if isinstance(self.cfg.get("theme_colors"), dict) else {}
        tc = {k: v for k, v in tc.items() if k not in ("accent", "accent_soft")}
        self.cfg["theme_colors"] = tc
        if self._save_cfg_update({"theme_colors": tc}):
            self.show_toast("Custom accent reset")

    # =====================================================================
    # Widgets
    # =====================================================================
    def _widget_on(self, key):
        cfg = self.cfg
        widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), dict) else {}
        if key == "moss":
            return cfg.get("moss_enabled", True) is not False and widgets.get("moss", True) is not False
        return widgets.get(key, True) is not False

    def widget_on(self, key):
        return self._widget_on(key)

    def toggle_widget(self, key):
        if key not in WIDGET_KEYS:
            return
        widgets = dict(self.cfg.get("widgets") or {})
        new_val = not self._widget_on(key)
        widgets[key] = new_val
        updates = {"widgets": widgets}
        if key == "moss" and new_val:
            updates["moss_enabled"] = True
        self._save_cfg_update(updates)
        if key == "moss":
            if new_val:
                if self.moss.sleeping:
                    self.feel_moss("wake")
            else:
                self.moss.sleeping = False
        label = dict((k, k.replace("_", " ").title()) for k in WIDGET_KEYS).get(key, key)
        self.show_toast(f"{label}: {'shown' if new_val else 'hidden'}")

    def set_widgets(self, wdict, moss_enabled=True):
        widgets = dict(self.cfg.get("widgets") or {})
        for k, v in (wdict or {}).items():
            if k in WIDGET_KEYS:
                widgets[k] = bool(v)
        self.cfg["widgets"] = widgets
        self.cfg["moss_enabled"] = bool(moss_enabled)
        self._save_cfg_update({"widgets": widgets, "moss_enabled": bool(moss_enabled)})

    def apply_layout_preset(self, pkey):
        preset = LAYOUT_PRESETS.get(pkey)
        if not preset:
            return
        include = set(preset.get("widgets") or [])
        widgets = {k: (k in include) for k in WIDGET_KEYS}
        moss_enabled = True if "moss" in include else (self.cfg.get("moss_enabled", True) is not False)
        self.set_widgets(widgets, moss_enabled=moss_enabled)
        self.show_toast(f"Layout: {preset.get('label', pkey)}")

    def refresh_widget(self, name, force=False):
        if name == "weather":
            self._async(lambda: system.get_weather(self.cfg, force=bool(force)), self._apply_weather)
        elif name == "todos":
            self.data["todos"] = system.handle_todos(self.cfg, "list")
            self._hud_queue_full()
        elif name == "notes":
            self.data["notes"] = system.handle_notes(self.cfg, "list")
            self._hud_queue_full()
        elif name == "agenda":
            self.data["agenda"] = system.get_agenda(self.cfg)
            self._hud_queue_full()
        elif name == "github":
            self._async(lambda: system.get_github(self.cfg), lambda d: self._apply_named("github", d))
        elif name == "rss":
            self._async(lambda: system.get_rss(self.cfg), lambda d: self._apply_named("rss", d))
        elif name == "system":
            self._async(system.get_system, self._apply_system)
        elif name in ("music", "mpris"):
            self._async(media.get_mpris, self._apply_mpris)
        elif name == "control":
            self.refresh_control()
        elif name == "docker":
            # Docker only shows inside the popover; it refreshes when opened.
            p = self.panel
            if p is not None and hasattr(p, "refresh"):
                try:
                    p.refresh()
                except Exception:
                    pass
        elif name == "smarthome":
            p = self.panel
            if p is not None and getattr(p, "name", "") == "smarthome":
                try:
                    p.refresh()
                except Exception:
                    pass
        elif name == "notifications":
            self._hud_queue_full()

    def refresh_all(self):
        for name in ("weather", "todos", "notes", "agenda", "github", "rss"):
            self.refresh_widget(name)
        self._live_tick(force=True)
        self.refresh_control()
        self.show_toast("Widgets refreshed")

    def _refresh_all_initial(self):
        for name in ("weather", "todos", "notes", "agenda", "github", "rss"):
            self.refresh_widget(name)
        self._live_tick(force=True)

    def _hud_queue_full(self):
        if self.hud is not None:
            self.hud.queue_full()

    def _apply_weather(self, d):
        if not isinstance(d, dict):
            return
        self.data["weather"] = d
        self._hud_queue_full()

    def _apply_named(self, key, d):
        if not isinstance(d, dict):
            return
        self.data[key] = d
        self._hud_queue_full()

    def _apply_system(self, d):
        if not isinstance(d, dict):
            return
        self.data["system"] = d
        if self.rail is not None:
            self.rail.update_system(d)
        if self._widget_on("system"):
            self._hud_queue_full()

    def _apply_mpris(self, d):
        if not isinstance(d, dict):
            return
        prev = self.data.get("mpris") or {}
        self.data["mpris"] = d
        self._mpris_at = time.monotonic()
        if self._widget_on("music") or self._widget_on("lyrics"):
            self._hud_queue_full()
        playing = bool(d.get("playing"))
        if playing and not self._was_playing:
            self._moss_sense("music just started playing")
        self._was_playing = playing

    def _live_tick(self, force=False):
        if self._live_inflight and not force:
            return
        self._live_inflight = True

        def run():
            return {"system": system.get_system(), "mpris": media.get_mpris()}

        def done(d):
            self._live_inflight = False
            if not isinstance(d, dict):
                return
            if "system" in d:
                self._apply_system(d["system"])
            if "mpris" in d:
                self._apply_mpris(d["mpris"])

        self._async(run, done, err=None)

    def mpris_pos(self):
        mpris = self.data.get("mpris") or {}
        if not mpris.get("playing"):
            return 0
        try:
            pos = float(mpris.get("pos") or 0) + max(0.0, time.monotonic() - self._mpris_at)
        except (TypeError, ValueError):
            pos = 0.0
        try:
            total = float(mpris.get("len") or 0)
        except (TypeError, ValueError):
            total = 0.0
        if total > 0:
            pos = min(total, pos)
        return int(max(0.0, pos))

    def media_action(self, action, arg=""):
        def run():
            try:
                if action == "SeekTo":
                    media.seek_to(float(arg or 0))
                elif action == "PlayLast":
                    if arg:
                        media.play_song(arg)
                elif action in ("PlayPause", "Next", "Previous", "Stop"):
                    media._gdbus_mpris(action, is_method=True)
                else:
                    media._gdbus_mpris(str(action), is_method=True)
            except Exception as exc:
                print(f"[vaverui] media action failed: {exc}")
            time.sleep(0.15)
            try:
                return media.get_mpris()
            except Exception:
                return None

        self._async(run, self._apply_mpris, err=None)

    # =====================================================================
    # Todos / notes / agenda / weather city
    # =====================================================================
    def toggle_todo(self, tid):
        system.handle_todos(self.cfg, "toggle", tid)
        self.refresh_widget("todos")

    def pin_todo(self, tid):
        system.handle_todos(self.cfg, "pin", tid)
        self.refresh_widget("todos")

    def delete_todo(self, tid):
        system.handle_todos(self.cfg, "delete", tid)
        self.refresh_widget("todos")

    def clear_done_todos(self):
        system.handle_todos(self.cfg, "clear_done")
        self.refresh_widget("todos")

    def delete_note(self, nid):
        system.handle_notes(self.cfg, "delete", str(nid))
        self.refresh_widget("notes")

    def delete_agenda(self, eid):
        system.handle_agenda(self.cfg, "delete", eid)
        self.refresh_widget("agenda")

    def cycle_weather_city(self):
        cities = self.cfg.get("weather_cities") if isinstance(self.cfg.get("weather_cities"), list) else []
        cities = [str(c).strip() for c in cities if str(c).strip()]
        if len(cities) < 2:
            return
        cur = str(self.cfg.get("city") or "").strip().lower()
        idx = next((i for i, c in enumerate(cities) if c.lower() == cur), -1)
        nxt = cities[(idx + 1) % len(cities)]
        self.cfg["city"] = nxt
        self._save_cfg_update({"city": nxt}, toast=f"Weather: {nxt}")
        self.refresh_widget("weather", force=True)

    def submit_input(self, kind, text):
        text = str(text or "").strip()
        if not text:
            return
        if kind == "todo":
            system.handle_todos(self.cfg, "add", text)
            self.refresh_widget("todos")
            self.show_toast("Task added")
        elif kind == "note":
            system.handle_notes(self.cfg, "add", text)
            self.refresh_widget("notes")
            self.show_toast("Note added")
        elif kind == "agenda":
            system.handle_agenda(self.cfg, "add", text)
            self.refresh_widget("agenda")
            self.show_toast("Event added")

    # =====================================================================
    # Control panel / Wi-Fi / Bluetooth / brightness / volume
    # =====================================================================
    def _apply_control(self, ctrl):
        self._control_inflight = False
        if not isinstance(ctrl, dict):
            return
        self.control = ctrl
        self.data["control"] = ctrl
        if self.rail is not None:
            try:
                self.rail.update_controls(ctrl)
            except Exception:
                pass
        p = self.panel
        if p is not None and hasattr(p, "on_controls"):
            try:
                p.on_controls(ctrl)
            except Exception:
                pass

    def refresh_control(self):
        if self._control_inflight:
            return
        self._control_inflight = True
        self._async(lambda: system.handle_control("status"), self._apply_control, err=None)

    def control_action(self, action, arg=""):
        def run():
            try:
                ctrl = system.handle_control(action, arg)
            except Exception as exc:
                print(f"[vaverui] control action failed: {exc}")
                ctrl = None
            return ctrl, action

        def done(pair):
            if not isinstance(pair, tuple):
                return
            ctrl, act = pair
            self._apply_control(ctrl)
            if isinstance(ctrl, dict):
                if act == "wifi-toggle":
                    self.show_toast("Wi-Fi on" if ctrl.get("wifi") else "Wi-Fi off")
                elif act == "bt-toggle":
                    self.show_toast("Bluetooth on" if ctrl.get("bt") else "Bluetooth off")
                elif act == "wifi-connect":
                    self.show_toast(f"Wi-Fi: {arg}")

        self._async(run, done, err=None)

    def fetch_wifi(self, cb):
        self._async(lambda: system.handle_control("wifi-list"), cb, err=None)

    def fetch_docker(self, cb):
        self._async(lambda: system.handle_docker("list"), cb, err=None)

    def docker_action(self, action, name, cb):
        self._async(lambda: system.handle_docker(action, name), cb, err=None)

    def fetch_smarthome(self, cb):
        self._async(lambda: smarthome.handle_smarthome(self.cfg, "status", ""), cb, err=None)

    def smarthome_action(self, action, arg, cb=None):
        def done(d):
            if action == "alexa_tts":
                sent = isinstance(d, dict) and bool(d.get("reachable"))
                self.show_toast("Announcement sent" if sent else "Smart Home unavailable")
            if cb is not None:
                cb(d if isinstance(d, dict) else None)

        self._async(lambda: smarthome.handle_smarthome(self.cfg, action, arg), done, err=None)

    def _control_tick(self, initial=False):
        if initial:
            self.refresh_control()
            self._add_timer(4, self._control_tick)
        else:
            if not self._quitting:
                self.refresh_control()
            return True
        return False

    # =====================================================================
    # Screen recorder (control hub -> Screen Record)
    # =====================================================================
    def _record_dir_from_cfg(self, cfg):
        env_dir = os.environ.get("VAVERUI_RECORD_DIR")
        if env_dir:
            return os.path.expanduser(env_dir)
        raw = str((cfg or {}).get("record_dir") or "").strip()
        if raw:
            return os.path.expanduser(raw)
        return os.path.expanduser("~/Videos/Recordings")

    def _configure_recorder(self):
        if self.recorder is None:
            return
        cfg = self.cfg or {}
        self.recorder.configure(
            record_dir=self._record_dir_from_cfg(cfg),
            audio_mode=normalize_mode(cfg.get("recorder_audio")) or "system",
            fps=clamp_fps(cfg.get("record_fps", 60)),
            quality=normalize_quality(cfg.get("record_quality", "very_high")),
        )

    def _on_recorder_change(self):
        if self._quitting:
            return
        self._sync_recorder_ui()

    def _sync_recorder_ui(self):
        try:
            status = self.recorder.status()
        except Exception:
            return
        self.data["recorder"] = status
        if self.rail is not None:
            try:
                self.rail.update_recorder(status)
            except Exception:
                pass
        p = self.panel
        if p is not None and hasattr(p, "on_recorder"):
            try:
                p.on_recorder(status)
            except Exception:
                pass

    def _recorder_tick(self):
        if self._quitting:
            return False
        if self.recorder.active:
            self.recorder.check_alive()
            self._sync_recorder_ui()
        return True

    def _notify_recorder(self, title, body):
        if self._quitting:
            return
        title = str(title or "Screen recorder")
        body = str(body or "")
        if title == "Screen recorder":
            self.show_toast(body or title)
        elif title == "Recording started":
            info = str(self.recorder.status().get("audio_label") or "")
            self.show_toast(f"Recording started · {info}" if info else title)
        elif title == "Recorder stopped unexpectedly":
            self.show_toast(f"{title} · saved" if body.startswith("Saved:") else title)
        else:
            self.show_toast(title)
        try:
            if shutil.which("notify-send"):
                subprocess.Popen(
                    ["notify-send", "-a", "VaverUI", "-i", "media-record-symbolic", title, body],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
        except Exception:
            pass

    def recorder_start(self, mode=None):
        if self.recorder.active or self.recorder.busy:
            self.show_toast("Recording already in progress")
            return False
        if mode is not None:
            norm = normalize_mode(mode)
            if not norm:
                self.show_toast(f"Unknown audio mode: {mode}")
                return False
        else:
            norm = normalize_mode(self.cfg.get("recorder_audio")) or self.recorder.audio_mode
        if norm != self.recorder.audio_mode:
            if not self.recorder.set_audio_mode(norm):
                self.show_toast("Recorder is busy")
                return False
        if normalize_mode(self.cfg.get("recorder_audio")) != norm:
            self._save_cfg_update({"recorder_audio": norm})
        ok = self.recorder.start(norm)
        if not ok:
            self.show_toast(self.recorder.error or "Could not start screen recording")
        return bool(ok)

    def recorder_stop(self):
        if not self.recorder.stop():
            if self.recorder.active:
                self.show_toast("Recorder is busy")
            else:
                self.show_toast("No recording in progress")
            return False
        return True

    def recorder_toggle_pause(self):
        if not self.recorder.toggle_pause():
            if self.recorder.active:
                self.show_toast("Recorder is busy")
            else:
                self.show_toast("No active recording to pause")
            return False
        return True

    def recorder_toggle(self):
        if self.recorder.active:
            return self.recorder_stop()
        return self.recorder_start(None)

    # =====================================================================
    # Focus timer
    # =====================================================================
    def _focus_duration(self, mode=None):
        mode = mode or self.focus.get("mode", "focus")
        if mode == "break":
            return max(1, _to_int(self.cfg.get("break_min"), 5)) * 60
        return max(1, _to_int(self.cfg.get("focus_min"), 25)) * 60

    def _focus_state_path(self):
        return CACHE_DIR / "focus_state.json"

    def _load_focus_state(self):
        saved = read_json(self._focus_state_path())
        if not isinstance(saved, dict):
            return
        if saved.get("date") == _today_str():
            self.focus["count_today"] = _to_int(saved.get("count_today"), 0, low=0)
        mode = saved.get("mode")
        if mode in ("focus", "break"):
            self.focus["mode"] = mode
        secs = saved.get("secs")
        if isinstance(secs, (int, float)) and secs > 0:
            self.focus["secs"] = int(secs)
        else:
            self.focus["secs"] = self._focus_duration(self.focus["mode"])
        self.focus["running"] = bool(saved.get("running")) and self.focus["secs"] > 0

    def _save_focus_state(self, quiet=False):
        write_json(self._focus_state_path(), {
            "date": self.focus.get("date", _today_str()),
            "count_today": self.focus.get("count_today", 0),
            "mode": self.focus.get("mode", "focus"),
            "secs": self.focus.get("secs", 0),
            "running": bool(self.focus.get("running")),
        })

    def focus_toggle(self):
        f = self.focus
        f["running"] = not bool(f.get("running"))
        if f["running"] and f.get("secs", 0) <= 0:
            f["secs"] = self._focus_duration(f.get("mode"))
        self._save_focus_state()
        self._hud_queue_full()

    def focus_toggle_mode(self):
        f = self.focus
        f["mode"] = "break" if f.get("mode", "focus") == "focus" else "focus"
        f["running"] = False
        f["secs"] = self._focus_duration(f["mode"])
        self._save_focus_state()
        self._hud_queue_full()

    def focus_reset(self, persist=True, silent=False):
        f = self.focus
        f["running"] = False
        f["secs"] = self._focus_duration(f.get("mode", "focus"))
        if persist:
            self._save_focus_state()
        if not silent:
            self._hud_queue_full()

    def _focus_tick(self):
        f = self.focus
        if f.get("running"):
            f["secs"] = max(0, int(f.get("secs", 0)) - 1)
            if f["secs"] <= 0:
                self._focus_complete()
            else:
                self._save_focus_state()
                self._hud_queue_full()
        # Roll over daily count label even when idle across midnight.
        if f.get("date") != _today_str() and not f.get("running"):
            f["date"] = _today_str()
            f["count_today"] = 0
            self._hud_queue_full()
        return True

    def _play_focus_chime(self):
        if self.cfg.get("focus_sound", True) is False:
            return
        if shutil.which("canberra-gtk-play"):
            try:
                subprocess.Popen(
                    ["canberra-gtk-play", "-i", "complete", "-d", "VaverUI Focus"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                pass
        oga = "/usr/share/sounds/freedesktop/stereo/complete.oga"
        for player in ("paplay", "pw-play"):
            if shutil.which(player) and os.path.isfile(oga):
                try:
                    subprocess.Popen([player, oga], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except Exception:
                    pass
        try:
            Gdk.beep()
        except Exception:
            pass

    def _focus_complete(self):
        f = self.focus
        f["running"] = False
        was_focus = f.get("mode", "focus") == "focus"
        if was_focus:
            today = _today_str()
            if f.get("date") != today:
                f["date"] = today
                f["count_today"] = 0
            f["count_today"] = int(f.get("count_today", 0)) + 1
        self._play_focus_chime()
        self.show_toast("Focus session complete!" if was_focus else "Break complete!")
        if self._widget_on("moss"):
            now = time.monotonic()
            self.moss.confetti(now)
            self.feel_moss("cheer", True)
        if was_focus and self.cfg.get("focus_auto_break") is True:
            f["mode"] = "break"
            f["secs"] = self._focus_duration("break")
            f["running"] = True
        self._save_focus_state()
        self._hud_queue_full()

    # =====================================================================
    # AI assistant
    # =====================================================================
    def _load_ai_state(self):
        hist = read_json(CACHE_DIR / "ai_history.json")
        if isinstance(hist, list):
            clean = []
            for m in hist[-12:]:
                if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
                    clean.append({"role": m["role"], "content": str(m.get("content") or "")})
            self.ai["history"] = clean
        try:
            last = (CACHE_DIR / "ai_last_reply.txt")
            if last.exists():
                self.ai["last_reply"] = last.read_text(encoding="utf-8").strip()
        except Exception:
            pass

    def _notify_ai_panel(self):
        p = self.panel
        if isinstance(p, AiPanel):
            try:
                p.on_ai_updated()
            except Exception:
                pass

    def open_ai(self):
        if self.panel is not None and getattr(self.panel, "name", None) == "ai":
            self.close_panel()
            return
        self.open_panel("ai")

    def ai_request(self, action="chat", arg="", moss=False):
        if self.ai.get("busy"):
            return
        self._ai_req_id += 1
        req_id = self._ai_req_id
        self.ai["busy"] = True
        if action == "mic-auto":
            self.ai["status"] = "Listening... speak now"
        else:
            self.ai["status"] = "Thinking..."
        if action == "chat" and str(arg or "").strip():
            # Optimistic user bubble; replaced by the backend history on result.
            self.ai.setdefault("history", []).append({"role": "user", "content": str(arg).strip()})
        if self._widget_on("moss") and not self.moss.dragging:
            self.moss.think("thinking...", time.monotonic(), 12.0)
            self.feel_moss("thinking", True)
        self._hud_queue_full()
        self._notify_ai_panel()

        cfg_snap = dict(self.cfg)
        speak = bool(self.ai.get("speak", True))

        def run():
            return ai_mod.handle_ai(cfg_snap, action, arg, speak=speak)

        def done(d):
            self._on_ai_result(req_id, action, arg, moss, d)

        self._async(run, done, err={"ok": False, "error": "AI request failed"})

    def _on_ai_result(self, req_id, action, arg, moss, d):
        if req_id != self._ai_req_id:
            return  # cancelled / superseded
        self.ai["busy"] = False
        if not isinstance(d, dict):
            d = {"ok": False, "error": "FreeLLM unavailable"}
        if not d.get("ok"):
            self.ai["status"] = str(d.get("error") or "FreeLLM unavailable")
            if self._widget_on("moss") and not self.moss.dragging:
                self.feel_moss("fail", True)
            self._hud_queue_full()
            self._notify_ai_panel()
            return

        reply = str(d.get("reply") or "")
        self.ai["status"] = ""
        if reply:
            self.ai["last_reply"] = reply
        hist = d.get("history")
        if isinstance(hist, list):
            self.ai["history"] = hist[-12:]
        elif reply:
            self.ai.setdefault("history", []).append({"role": "assistant", "content": reply})
            self.ai["history"] = self.ai["history"][-12:]

        if self._widget_on("moss") and not self.moss.dragging:
            self.feel_moss(d.get("mood") or "cheer", True)
            if moss and reply:
                self.moss.think(reply[:40], time.monotonic(), 5.0)
                if self.hud is not None:
                    self.hud.queue_moss_draw()

        for target in d.get("refresh") or []:
            if target == "agenda":
                self.refresh_widget("agenda")
            elif target == "todos":
                self.refresh_widget("todos")
            elif target == "notes":
                self.refresh_widget("notes")
            elif target == "weather":
                self.refresh_widget("weather", force=True)
            elif target in ("mpris", "music"):
                self.refresh_widget("mpris")
            elif target == "docker":
                self.refresh_widget("docker")
            elif target == "smarthome":
                self.refresh_widget("smarthome")
            elif target == "control":
                self.refresh_control()
            elif target == "github":
                self.refresh_widget("github")
            elif target == "rss":
                self.refresh_widget("rss")
            elif target == "system":
                self.refresh_widget("system")

        ui_action = str(d.get("ui_action") or "")
        if ui_action:
            self._run_ui_action(ui_action)

        # An AI config action (set_config/set_city) writes config.json; make
        # sure our in-memory config picks it up even if the monitor is slow.
        if d.get("refresh") or ui_action:
            GLib.timeout_add(350, self._ai_cfg_reload)

        self._hud_queue_full()
        self._notify_ai_panel()

    def _ai_cfg_reload(self):
        if not self._quitting:
            self._reload_config()
        return False

    def _run_ui_action(self, ui_action):
        kind, _, val = ui_action.partition(":")
        if kind == "timer":
            parts = val.split(None, 1)
            secs = _to_int(parts[0] if parts else 0, 0)
            secs = max(5, secs)
            msg = (parts[1].strip() if len(parts) > 1 and parts[1].strip() else "Reminder")
            self._set_desktop_timer(secs, msg)
        elif kind == "ui_action":
            act, _, sub = val.partition(":")
            if act == "overview":
                if not hyprland.dispatch("hyprexpo:expo", "toggle"):
                    self.launch_launcher()
            elif act == "app_drawer":
                self.launch_launcher()
            elif act == "show_desktop":
                self.toggle_show_desktop()
            elif act == "workspace":
                self.goto_workspace(_to_int(sub, 1, low=1))
        elif kind == "power_action":
            self.power_action(val.lower())

    def ai_cancel(self):
        if not self.ai.get("busy"):
            return
        self._ai_req_id += 1
        self.ai["busy"] = False
        self.ai["status"] = "Request cancelled"
        if self._widget_on("moss") and not self.moss.dragging:
            self.feel_moss("calm", True)
        self._hud_queue_full()
        self._notify_ai_panel()

    def ai_replay(self, cb):
        def done(d):
            if self._quitting:
                return
            if isinstance(d, dict) and d.get("ok"):
                self.ai["status"] = ""
            else:
                self.ai["status"] = str((d or {}).get("error") or "Replay failed")
            self._hud_queue_full()
            if cb is not None:
                cb(d)

        self._async(lambda: ai_mod.handle_ai(self.cfg, "replay", "", speak=True), done,
                    err={"ok": False, "error": "Replay failed"})

    def ai_clear(self, cb):
        def done(d):
            self.ai["history"] = []
            self.ai["last_reply"] = ""
            self.ai["status"] = "Ask FreeLLM anything or tap the mic..."
            self._hud_queue_full()
            if cb is not None:
                cb(d if isinstance(d, dict) else {"ok": False})

        self._async(lambda: ai_mod.handle_ai(self.cfg, "clear", "", speak=False), done,
                    err={"ok": False})

    def on_ai_typing(self):
        if not self._widget_on("moss") or self.moss.dragging:
            return
        if self.moss.sleeping:
            self.wake_moss()
        if time.monotonic() < getattr(self.moss, "mood_until", 0) and self.moss.mood == "thinking":
            return
        try:
            self.moss.think("listening...", time.monotonic(), 2.0)
            self.hud.queue_moss_draw()
        except Exception:
            pass

    def moss_ask(self, prompt):
        self.ai_request("chat", prompt, moss=True)

    # =====================================================================
    # Desktop timers (AI "set a timer")
    # =====================================================================
    def _timers_path(self):
        return CACHE_DIR / "pending_timers.json"

    def _set_desktop_timer(self, secs, msg):
        secs = max(5, int(secs or 0))

        def fire():
            self.show_toast(f"⏱ {msg}")
            return False

        GLib.timeout_add_seconds(secs, fire)
        entries = read_json(self._timers_path())
        if not isinstance(entries, list):
            entries = []
        entries.append({"due": time.time() + secs, "msg": msg})
        write_json(self._timers_path(), entries)
        self.show_toast(f"⏱ Timer set for {fmt_time(secs)}")

    def _restore_pending_timers(self):
        path = self._timers_path()
        entries = read_json(path)
        if not isinstance(entries, list):
            return
        now = time.time()
        live = [e for e in entries if isinstance(e, dict) and isinstance(e.get("due"), (int, float))
                and e.get("due") > now and e.get("msg")]
        try:
            path.unlink()
        except Exception:
            pass
        for e in live:
            secs = max(1, int(e["due"] - now))
            msg = str(e["msg"])

            def fire(m=msg):
                self.show_toast(f"⏱ {m}")
                return False

            GLib.timeout_add_seconds(secs, fire)

    # =====================================================================
    # Moss companion
    # =====================================================================
    def _load_moss_state(self):
        st = read_json(self._moss_path)
        if not isinstance(st, dict):
            st = {}
        mem = st.get("memory") if isinstance(st.get("memory"), dict) else {}
        mem = {
            "berries": _to_int(mem.get("berries"), 0, low=0),
            "loves": _to_int(mem.get("loves"), 0, low=0),
            "carries": _to_int(mem.get("carries"), 0, low=0),
        }
        return {
            "docked": st.get("docked", True) is not False,
            "x": st.get("x") if isinstance(st.get("x"), (int, float)) else None,
            "y": st.get("y") if isinstance(st.get("y"), (int, float)) else None,
            "memory": mem,
        }

    def _save_moss_state(self):
        if self.moss is not None and not self.moss_docked:
            self.moss_state["x"] = round(float(self.moss.x), 1)
            self.moss_state["y"] = round(float(self.moss.y), 1)
        self.moss_state["docked"] = bool(self.moss_docked)
        write_json(self._moss_path, self.moss_state)
        self._moss_last_save = time.monotonic()

    def _moss_remember(self, key):
        mem = self.moss_state.setdefault("memory", {"berries": 0, "loves": 0, "carries": 0})
        mem[key] = _to_int(mem.get(key), 0, low=0) + 1
        self._save_moss_state()

    @property
    def moss_bond(self):
        mem = (self.moss_state or {}).get("memory") or {}
        return (int(mem.get("loves", 0) or 0) + int(mem.get("berries", 0) or 0)
                + int(mem.get("carries", 0) or 0))

    def feel_moss(self, mood, wake=True):
        if self.moss is None or not self._widget_on("moss"):
            return
        m = self.moss
        now = time.monotonic()
        if mood == "sleep":
            m.force_sleep = True
            m.sleeping = True
            m.last = now - 30.0
            m.feel("sleep", now)
        else:
            m.force_sleep = False
            m.feel(mood, now)
            if wake:
                m.last = now
            else:
                m.last = now - 30.0
        if self.hud is not None:
            self.hud.queue_moss_draw()

    def wake_moss(self):
        if self.moss is None or not self._widget_on("moss"):
            return
        m = self.moss
        if m.sleeping or m.mood in ("sleep", "yawn"):
            self.feel_moss("wake", True)
        else:
            m.last = time.monotonic()
            m.force_sleep = False
            if self.hud is not None:
                self.hud.queue_moss_draw()

    def moss_pet(self, now=None):
        if self.moss is None or not self._widget_on("moss"):
            return
        now = time.monotonic() if now is None else now
        self.moss.pet(now)
        self._moss_remember("loves")
        if self.hud is not None:
            self.hud.queue_moss_draw()

    def moss_berry(self, now=None):
        if self.moss is None or not self._widget_on("moss"):
            return
        now = time.monotonic() if now is None else now
        self.moss.feel("berry", now)
        self.moss.think("berry!!", now, 2.4)
        self._moss_remember("berries")
        if self.hud is not None:
            self.hud.queue_moss_draw()

    def moss_release(self, now=None):
        if self.moss is None:
            return
        now = time.monotonic() if now is None else now
        dragged = self.moss.release(now)
        self.moss.roam_target = None
        if dragged:
            self._moss_remember("carries")
        else:
            self._save_moss_state()
        if self.hud is not None:
            self.hud.queue_moss_draw()

    def moss_set_docked(self, docked, save=True, recenter=False):
        self.moss_docked = bool(docked)
        self.moss_state["docked"] = self.moss_docked
        if self.hud is not None and self.moss is not None:
            hud = self.hud
            area = hud._moss_area()
            self.moss.area = area
            if self.moss_docked:
                self.moss.x, self.moss.y = area[0], area[1]
                self.moss.roam_target = None
            else:
                # Keep the sprite where it is when undocking (e.g. drag start).
                self.moss.roam_target = None
            hud.queue_full()
            hud.queue_moss_draw()
        if save:
            self._save_moss_state()

    def moss_action(self, action):
        action = str(action or "").strip().lower()
        name = self.moss_cfg.get("name") or "Moss"
        if action in ("enable",):
            self._save_cfg_update({"moss_enabled": True, "widgets": {**(self.cfg.get("widgets") or {}), "moss": True}},
                                  toast=f"{name} enabled")
            return True
        if action == "status":
            mem = self.moss_state.get("memory") or {}
            return {"ok": True, "docked": bool(self.moss_docked), "memory": mem,
                    "sleeping": bool(getattr(self.moss, "sleeping", False)), "name": name}
        if not self._widget_on("moss") and action not in ("disable",):
            return False
        now = time.monotonic()
        if action in ("walk", "roam"):
            self.moss_set_docked(False, save=True)
            self.feel_moss("roam", True)
            self.moss.next_roam = now + 4.0
        elif action == "run":
            self.moss_set_docked(False, save=True)
            self.feel_moss("run", True)
        elif action == "hop":
            self.feel_moss("cheer", True)
            self.moss.hop_until = now + 0.5
        elif action == "dance":
            self.feel_moss("dance", True)
        elif action == "flip":
            self.moss.confetti(now)
            self.moss.hop_until = now + 0.5
            self.feel_moss("cheer", True)
            self.moss.think("wheee!", now, 2.0)
        elif action == "berry":
            self.moss_berry(now)
        elif action == "peekaboo":
            self.feel_moss("shy", True)
            self.moss.think("peekaboo!", now, 2.0)
        elif action == "nap":
            self.feel_moss("sleep", False)
        elif action in ("return", "dock"):
            self.moss_set_docked(True, save=True, recenter=True)
            self.feel_moss("calm", True)
            self.show_toast(f"{name} returned to chat")
        elif action == "lock":
            new_val = self.cfg.get("moss_keep_running_on_lock") is not True
            self._save_cfg_update({"moss_keep_running_on_lock": new_val})
            self.show_toast(f"{name} runs on lock screen" if new_val else f"{name} hides on lock screen")
        elif action in ("disable", "hide"):
            self._save_cfg_update({"moss_enabled": False})
            self.show_toast(f"{name} disabled — re-enable in preferences")
        elif action in ("pet", "wake"):
            if action == "wake":
                self.wake_moss()
            else:
                self.moss_pet(now)
        elif action == "sleep":
            self.feel_moss("sleep", False)
        else:
            return False
        if self.hud is not None:
            self.hud.queue_moss_draw()
        return True

    def _moss_sense(self, event, force=False):
        if not self._widget_on("moss") or self._moss_sense_busy or self.ai.get("busy"):
            return
        if not str(self.cfg.get("freellm_api_key") or "").strip():
            return
        now = time.monotonic()
        if not force and (now - self._moss_sense_at) < 22.0:
            return
        self._moss_sense_at = now
        self._moss_sense_busy = True
        mem = self.moss_state.get("memory") or {}
        hr = time.localtime().tm_hour
        part = "morning" if hr < 12 else ("afternoon" if hr < 17 else ("evening" if hr < 21 else "night"))
        arg = f"{event} ({part}, berries:{mem.get('berries', 0)}, pets:{mem.get('loves', 0)})"

        def done(d):
            self._moss_sense_busy = False
            if self._quitting or not isinstance(d, dict) or not d.get("ok") or self.moss is None:
                return
            tnow = time.monotonic()
            if d.get("thought"):
                self.moss.think(str(d.get("thought")), tnow, 6.0)
            if d.get("mood") and not self.moss.dragging and not self.moss.sleeping:
                if d.get("mood") != "sleep":
                    self.feel_moss(d.get("mood"), True)
            if self.hud is not None:
                self.hud.queue_moss_draw()

        self._async(lambda: ai_mod.handle_ai(self.cfg, "moss-sense", arg, speak=False), done, err=None)

    def _moss_tick(self):
        if self._quitting or self.hud is None:
            return False
        now = time.monotonic()
        dt = now - self._moss_last_tick
        self._moss_last_tick = now
        enabled = self._widget_on("moss")
        if enabled:
            try:
                self.hud.tick_moss(dt)
            except Exception as exc:
                print(f"[vaverui] Moss tick failed: {exc}")
            if not self.moss_docked and (now - self._moss_last_save) > 5.0:
                self._save_moss_state()
        # Choose next tick interval based on animation activity.
        m = self.moss
        active = (
            m.dragging or m.mood not in ("calm", "sleep")
            or now < getattr(m, "mood_until", 0.0)
            or now < getattr(m, "hop_until", 0.0)
            or now < getattr(m, "cheer_until", 0.0)
            or now < getattr(m, "land_until", 0.0)
            or now < getattr(m, "confetti_until", 0.0)
            or getattr(m, "roam_target", None) is not None
            or (getattr(m, "thought_text", "") and now < getattr(m, "thought_until", 0.0))
        )
        if not enabled:
            interval = 500
        elif active:
            interval = 33
        elif m.sleeping:
            interval = 200
        else:
            interval = 80
        GLib.timeout_add(interval, self._moss_tick)
        return False

    def _moss_schedule(self, first_ms=50):
        self._moss_last_tick = time.monotonic()
        GLib.timeout_add(int(first_ms), self._moss_tick)

    # =====================================================================
    # Notifications / swaync
    # =====================================================================
    def swaync_available(self):
        return self._swaync_available

    def _save_notifs(self):
        write_json(self._notifs_path, (self.data.get("notifications") or [])[:5])

    def _add_notification(self, n):
        if self._quitting or not isinstance(n, dict):
            return False
        title = str(n.get("title") or "Notification")
        body = str(n.get("body") or "")
        app_name = str(n.get("app") or "System")
        if not title and not body:
            return False
        now = time.localtime()
        entry = {
            "id": f"{int(time.time() * 1000)}-{len(self.data.get('notifications') or [])}",
            "app": app_name,
            "title": title,
            "body": body,
            "time": f"{now.tm_hour:02d}:{now.tm_min:02d}",
        }
        notifs = self.data.get("notifications") or []
        notifs.insert(0, entry)
        self.data["notifications"] = notifs[:5]
        self._save_notifs()
        self._hud_queue_full()
        return False

    def delete_notification(self, nid):
        notifs = [n for n in (self.data.get("notifications") or []) if str(n.get("id")) != str(nid)]
        self.data["notifications"] = notifs
        self._save_notifs()
        self._hud_queue_full()

    def clear_notifications(self):
        self.data["notifications"] = []
        self._save_notifs()
        if self._swaync_available:
            def run():
                try:
                    subprocess.run(["swaync-client", "-C"], capture_output=True, timeout=2.0)
                except Exception:
                    pass
            self._async(run)
        self._hud_queue_full()
        self.show_toast("Notifications cleared")

    def toggle_dnd(self):
        if not self._swaync_available:
            return

        def run():
            try:
                res = subprocess.run(["swaync-client", "-d"], capture_output=True, text=True, timeout=2.0)
                out = (res.stdout or "").strip().lower()
            except Exception:
                return None
            if out in ("true", "false"):
                return out == "true"
            if "true" in out or "enabled" in out or out == "on":
                return True
            if "false" in out or "disabled" in out or out == "off":
                return False
            return not bool(self._dnd)

        def done(new_val):
            if new_val is None:
                self.show_toast("Could not toggle Do Not Disturb")
                return
            self._dnd = bool(new_val)
            self.show_toast("Do Not Disturb enabled" if self._dnd else "Notifications enabled")
            self._hud_queue_full()

        self._async(run, done, err=None)

    def _parse_bool_out(self, text):
        low = str(text or "").strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
        if "true" in low or "enabled" in low:
            return True
        if "false" in low or "disabled" in low:
            return False
        return None

    def _swaync_poll(self):
        try:
            dnd_res = subprocess.run(["swaync-client", "-D"], capture_output=True, text=True, timeout=1.5)
            count_res = subprocess.run(["swaync-client", "-c"], capture_output=True, text=True, timeout=1.5)
            dnd = self._parse_bool_out(dnd_res.stdout)
            count_s = (count_res.stdout or "").strip().splitlines()
            count = _to_int(count_s[0], 0) if count_s else 0
            return count, dnd
        except Exception:
            return None, None

    def _swaync_tick(self, initial=False):
        if not self._swaync_available:
            if initial:
                return False
            return True
        if self._swaync_inflight:
            if not initial:
                return True
            return False
        self._swaync_inflight = True

        def done(res):
            self._swaync_inflight = False
            if not isinstance(res, tuple):
                return
            count, dnd = res
            if dnd is not None:
                self._dnd = bool(dnd)
            if count == 0 and self.data.get("notifications"):
                self.data["notifications"] = []
                self._save_notifs()
                self._hud_queue_full()

        self._async(self._swaync_poll, done, err=None)
        if initial:
            self._add_timer(3, self._swaync_tick)
            return False
        return True

    # ------------------------------------------------------- notification eavesdrop
    def _start_notif_monitor(self):
        if not shutil.which("dbus-monitor"):
            return
        try:
            proc = subprocess.Popen(
                ["dbus-monitor", "--session",
                 "interface='org.freedesktop.Notifications',member='Notify'"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, bufsize=1,
            )
        except Exception:
            return
        self._notif_proc = proc

        def reader():
            active = False
            strings = []
            string_re = re.compile(r'^\s*string\s+"(.*)"\s*$')
            for raw in iter(proc.stdout.readline, ""):
                line = raw.rstrip("\n")
                if "member=Notify" in line and ("method call" in line or "signal" in line):
                    active = True
                    strings = []
                    continue
                if not active:
                    continue
                stripped = line.strip()
                if not stripped:
                    if strings:
                        self._finish_notif(strings)
                    active = False
                    strings = []
                    continue
                m = string_re.match(line)
                if m:
                    raw_s = m.group(1)
                    try:
                        val = ast.literal_eval('"' + raw_s.replace('"', '\\"') + '"')
                    except Exception:
                        val = raw_s
                    strings.append(val)
                    continue
                if len(strings) >= 4 and (stripped.startswith("int32 ") or stripped.startswith("uint32 ")):
                    self._finish_notif(strings)
                    active = False
                    strings = []
                elif not line.startswith(" ") and ("method call" in line or "signal " in line):
                    if strings:
                        self._finish_notif(strings)
                    active = False
                    strings = []

        def wrapped():
            try:
                reader()
            except Exception:
                pass

        self._notif_thread = threading.Thread(target=wrapped, daemon=True)
        self._notif_thread.start()

    def _finish_notif(self, strings):
        if len(strings) < 4:
            return
        # Notify(app_name, replaces_id, app_icon, summary, body, ...)
        app_name = strings[0] or "System"
        summary = strings[2] or ""
        body = strings[3] or ""
        if not summary and not body:
            return
        n = {"app": app_name, "title": summary or "Notification", "body": body}
        try:
            GLib.idle_add(self._add_notification, n)
        except Exception:
            pass

    def _stop_notif_monitor(self):
        proc = self._notif_proc
        self._notif_proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    # =====================================================================
    # Hyprland rail state
    # =====================================================================
    def _hypr_tick(self):
        if self._quitting:
            return False
        if self._hypr_inflight:
            return True
        self._hypr_inflight = True

        def done(state):
            self._hypr_inflight = False
            if not isinstance(state, dict):
                return
            self.data["hyprland"] = state
            if self.rail is not None:
                try:
                    self.rail.update_hyprland(state)
                except Exception:
                    pass

        self._async(hyprland.get_state, done, err=None)
        return True

    def launch_launcher(self):
        # Built-in Windows-style Start menu (search + pinned grid + all apps).
        # Set VAVERUI_LAUNCHER to use an external launcher such as wofi/fuzzel.
        if os.environ.get("VAVERUI_LAUNCHER", "").strip():
            self.close_panel()
            hyprland.launch_launcher()
            return
        self.open_panel("apps")

    def toggle_show_desktop(self):
        self.close_panel()
        hyprland.toggle_show_desktop()

    def goto_workspace(self, ws):
        hyprland.goto_workspace(ws)
        self.close_panel()

    def focus_client(self, addr):
        hyprland.focus_window(addr)

    def power_action(self, action):
        self.close_panel()
        hyprland.power_action(action)

    def open_preferences(self):
        self.close_panel()
        hyprland.open_preferences()

    def open_system_settings(self, section=None):
        hyprland.open_system_settings(section)

    def open_url(self, url):
        hyprland.open_url(url)

    def open_github_profile(self):
        user = str(self.cfg.get("github_username") or "").strip()
        if user:
            self.open_url(f"https://github.com/{user}")

    def open_system_monitor(self):
        for direct in ("missioncenter", "gnome-system-monitor", "plasma-systemmonitor", "resources"):
            if shutil.which(direct):
                try:
                    subprocess.Popen([direct], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
                except Exception:
                    pass
        term = hyprland.terminal_command()
        for tool in ("btop", "htop", "top"):
            if not shutil.which(tool):
                continue
            if term:
                try:
                    cmd = list(term) + ([tool] if term[0] == "kitty" else ["-e", tool])
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
                except Exception:
                    pass
        self.open_preferences()
        return False

    # =====================================================================
    # Panel / popover management
    # =====================================================================
    def open_panel(self, name, at=None):
        if name not in PANEL_CLASSES:
            return
        if self.panel is not None:
            same = getattr(self.panel, "name", None) == name
            self.close_panel()
            if same:
                return
        try:
            panel = PANEL_CLASSES[name](self, at=at)
        except Exception as exc:
            print(f"[vaverui] failed to open panel {name}: {exc}")
            return
        self.panel = panel
        try:
            panel.show_all()
            if getattr(panel, "wants_keyboard", False):
                panel.present()
        except Exception:
            pass

    def open_input(self, kind):
        if self.panel is not None:
            same = (getattr(self.panel, "name", None) == "input"
                    and getattr(self.panel, "kind", None) == kind)
            self.close_panel()
            if same:
                return
        panel = InputPanel(self, kind)
        self.panel = panel
        try:
            panel.show_all()
            panel.present()
        except Exception:
            pass

    def close_panel(self):
        p = self.panel
        self.panel = None
        if p is not None:
            try:
                p.close()
            except Exception:
                pass

    def on_panel_destroyed(self, panel):
        if self.panel is panel:
            self.panel = None

    def _panel_refresh(self, names=None):
        p = self.panel
        if p is None or not hasattr(p, "refresh"):
            return
        if names and getattr(p, "name", None) not in names:
            return
        try:
            p.refresh()
        except Exception:
            pass

    # =====================================================================
    # Toast / clock
    # =====================================================================
    def show_toast(self, text, duration=5.0):
        self.toast = str(text or "")
        self.toast_until = time.monotonic() + max(0.5, float(duration))
        self._hud_queue_full()
        if self._toast_timer is not None:
            try:
                GLib.source_remove(self._toast_timer)
            except Exception:
                pass
        self._toast_timer = GLib.timeout_add(int(duration * 1000) + 80, self._clear_toast)

    def _clear_toast(self):
        self._toast_timer = None
        self.toast = ""
        self.toast_until = 0.0
        self._hud_queue_full()
        return False

    def _update_clock(self):
        now = time.localtime()
        if self.rail is not None:
            try:
                self.rail.update_clock(now)
            except Exception:
                pass
        key = (now.tm_year, now.tm_yday, now.tm_hour, now.tm_min)
        if getattr(self, "_last_clock_key", None) != key:
            self._last_clock_key = key
            self._hud_queue_full()

    def _clock_tick(self):
        if self._quitting:
            return False
        self._update_clock()
        return True

    # =====================================================================
    # Timers / services
    # =====================================================================
    def _add_timer(self, seconds, fn):
        sid = GLib.timeout_add_seconds(max(1, int(seconds)), fn)
        self._timers.append(sid)
        return sid

    def _ensure_startup_wallpaper(self):
        """Start awww/swww and apply the saved wallpaper (or bundled default)."""
        if self._quitting:
            return False
        try:
            explicit = str(self.cfg.get("wallpaper_path") or "").strip()
            explicit = os.path.abspath(os.path.expanduser(explicit)) if explicit else ""
            applied = ""
            if explicit and os.path.isfile(explicit):
                if hyprland.ensure_wallpaper_daemon():
                    active = hyprland.detect_wallpaper_path() or ""
                    if active and os.path.abspath(os.path.expanduser(active)) == explicit:
                        applied = explicit
                    else:
                        applied = hyprland.apply_wallpaper(explicit) or ""
            elif not hyprland.detect_wallpaper_path(self.cfg):
                applied = hyprland.apply_wallpaper(None) or ""
            if applied and self.cfg.get("theme") == "auto":
                self._refresh_auto_colors_if_needed()
        except Exception:
            pass
        return False

    def _start_services(self):
        # One-shot: start the wallpaper daemon and restore the saved wallpaper
        # (or the bundled VaverUI wallpaper when no wallpaper is active yet).
        GLib.timeout_add(1500, self._ensure_startup_wallpaper)
        ri = self.cfg.get("refresh_intervals") if isinstance(self.cfg.get("refresh_intervals"), dict) else {}
        clock_sec = max(1, _to_int(ri.get("clock_sec"), 1))
        live_sec = max(1, _to_int(ri.get("system_sec") or ri.get("mpris_sec") or 2, 2))
        docker_sec = max(10, _to_int(ri.get("docker_sec"), 15))
        agenda_sec = max(10, _to_int(ri.get("agenda_sec"), 60))
        weather_sec = max(60, _to_int(ri.get("weather_sec"), 900))
        feed_sec = max(60, _to_int(ri.get("github_sec") or ri.get("rss_sec") or 1800, 1800))

        self._add_timer(clock_sec, self._clock_tick)
        self._add_timer(1, self._focus_tick)
        self._add_timer(1, self._recorder_tick)

        def live_loop():
            if self._quitting:
                return False
            if self._widget_on("system") or self._widget_on("music") or self._widget_on("lyrics"):
                self._live_tick()
            return True

        self._add_timer(live_sec, live_loop)

        def docker_loop():
            if self._quitting:
                return False
            p = self.panel
            if p is not None and getattr(p, "name", "") == "docker":
                self._panel_refresh({"docker"})
            return True

        self._add_timer(docker_sec, docker_loop)

        def agenda_loop():
            if self._quitting:
                return False
            if self._widget_on("agenda"):
                self.refresh_widget("agenda")
            return True

        self._add_timer(agenda_sec, agenda_loop)

        def weather_loop():
            if self._quitting:
                return False
            if self._widget_on("weather"):
                self.refresh_widget("weather")
            return True

        self._add_timer(weather_sec, weather_loop)

        def feed_loop():
            if self._quitting:
                return False
            if self._widget_on("github"):
                self.refresh_widget("github")
            if self._widget_on("rss"):
                self.refresh_widget("rss")
            return True

        self._add_timer(feed_sec, feed_loop)
        self._add_timer(2, self._hypr_loop)
        self._start_notif_monitor()

    def _hypr_loop(self):
        if self._quitting:
            return False
        self._hypr_tick()
        return True

    # =====================================================================
    # IPC server / commands
    # =====================================================================
    def _start_ipc_server(self):
        path = socket_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        if path.exists():
            try:
                path.unlink()
            except Exception:
                pass
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            srv.bind(str(path))
            try:
                os.chmod(str(path), 0o600)
            except Exception:
                pass
            srv.listen(8)
            srv.settimeout(0.5)
        except Exception as exc:
            print(f"[vaverui] IPC socket failed: {exc}")
            try:
                srv.close()
            except Exception:
                pass
            return
        self._ipc_server = srv

        def serve():
            while not self._quitting and self._ipc_server is not None:
                try:
                    conn, _addr = srv.accept()
                except socket.timeout:
                    continue
                except Exception:
                    if self._quitting:
                        break
                    time.sleep(0.1)
                    continue
                try:
                    conn.settimeout(1.0)
                    data = b""
                    while b"\n" not in data and len(data) < 4096:
                        chunk = conn.recv(1024)
                        if not chunk:
                            break
                        data += chunk
                    text = data.decode("utf-8", "replace").strip()
                    if not text:
                        conn.close()
                        continue
                    GLib.idle_add(self._handle_ipc_conn, conn, text)
                except Exception:
                    try:
                        conn.close()
                    except Exception:
                        pass

        self._ipc_thread = threading.Thread(target=serve, daemon=True)
        self._ipc_thread.start()

    def _handle_ipc_conn(self, conn, text):
        cmd = text.splitlines()[0].strip() if text else ""
        try:
            resp = self._dispatch_ipc(cmd)
        except Exception as exc:
            resp = f"error: {exc}"
        try:
            conn.sendall(((resp if resp is not None else "ok") + "\n").encode("utf-8"))
            try:
                conn.shutdown(socket.SHUT_WR)
            except Exception:
                pass
            conn.close()
        except Exception:
            pass
        return False

    def _dispatch_ipc(self, cmd):
        cmd = str(cmd or "").strip()
        if not cmd or cmd == "ping":
            return "pong"
        if cmd == "status":
            return json.dumps({
                "ok": True,
                "version": __version__,
                "pid": os.getpid(),
                "monitor": self.monitor.get("name") or "",
                "width": self.monitor.get("width"),
                "height": self.monitor.get("height"),
                "rail_w": self.rail_w,
                "hud_hidden": self._hud_hidden,
                "rail_hidden": self._rail_hidden,
                "panel": getattr(self.panel, "name", None) if self.panel is not None else None,
                "theme": self.cfg.get("theme"),
                "focus": dict(self.focus),
                "moss_docked": self.moss_docked,
                "recorder": self.recorder.status(),
            }, ensure_ascii=False)
        if cmd in ("toggle-ai", "open-ai", "ai"):
            self.open_ai()
            return "ok"
        if cmd in ("toggle-focus", "focus-toggle"):
            self.focus_toggle()
            return "ok"
        if cmd in ("toggle-widgets", "toggle-hud"):
            self._hud_hidden = not self._hud_hidden
            if self.hud is not None:
                if self._hud_hidden:
                    self.hud.hide()
                else:
                    self.hud.show_all()
                    self.hud.queue_full()
            return "HUD hidden" if self._hud_hidden else "HUD shown"
        if cmd in ("toggle-moss",):
            if self.moss_docked is False or True:
                pass
            if self._widget_on("moss"):
                self._save_cfg_update({"moss_enabled": False})
                return "Moss hidden"
            self._save_cfg_update({"moss_enabled": True, "widgets": {**(self.cfg.get("widgets") or {}), "moss": True}})
            return "Moss shown"
        if cmd in ("toggle-rail",):
            self._rail_hidden = not self._rail_hidden
            if self.rail is not None:
                if self._rail_hidden:
                    self.rail.hide()
                else:
                    self.rail.show_all()
            return "Rail hidden" if self._rail_hidden else "Rail shown"
        if cmd in ("reload", "reload-config"):
            self._reload_config()
            return "reloaded"
        if cmd in ("open-prefs", "prefs", "preferences"):
            self.open_preferences()
            return "ok"
        if cmd == "close-panel":
            self.close_panel()
            return "ok"
        if cmd.startswith("open-panel:"):
            self.open_panel(cmd.split(":", 1)[1].strip())
            return "ok"
        if cmd.startswith("input:"):
            self.open_input(cmd.split(":", 1)[1].strip())
            return "ok"
        if cmd.startswith("panel:"):
            self.open_panel(cmd.split(":", 1)[1].strip())
            return "ok"
        if cmd.startswith("toast:"):
            self.show_toast(cmd.split(":", 1)[1])
            return "ok"
        if cmd.startswith("moss:"):
            action = cmd.split(":", 1)[1].strip()
            if action == "status":
                return json.dumps(self.moss_action("status"), ensure_ascii=False)
            if action == "pet":
                self.moss_pet()
                return "ok"
            if action == "wake":
                self.wake_moss()
                return "ok"
            ok = self.moss_action(action)
            return "ok" if ok else "unsupported moss action"
        if cmd == "record" or cmd.startswith("record:"):
            sub = cmd.split(":", 1)[1].strip().lower() if ":" in cmd else "panel"
            if sub in ("", "panel", "open"):
                self.open_panel("recorder")
                return "ok"
            if sub == "stop":
                if self.recorder_stop():
                    return "ok"
                return self.recorder.error or "not recording"
            if sub in ("pause", "resume"):
                want = sub == "pause"
                if self.recorder.busy:
                    return "recorder is busy"
                if not self.recorder.set_paused(want):
                    self.show_toast("No active recording to pause" if want else "Recording is not paused")
                    return "not available"
                return "ok"
            if sub in ("toggle-pause",):
                return "ok" if self.recorder_toggle_pause() else "not available"
            if sub == "status":
                return json.dumps(self.recorder.status(), ensure_ascii=False)
            if sub == "toggle":
                if self.recorder_toggle():
                    return "ok"
                return self.recorder.error or "not available"
            mode = sub
            if mode.startswith("start"):
                mode = mode.split(":", 1)[1].strip() if ":" in mode else ""
            if mode:
                norm = normalize_mode(mode)
                if not norm:
                    return f"unknown audio mode: {mode} (use mute, system or both)"
                mode = norm
            else:
                mode = None
            if self.recorder_start(mode):
                return "ok"
            return self.recorder.error or "could not start recording"
        if cmd in ("quit", "stop", "exit"):
            GLib.idle_add(self._quit_from_ipc)
            return "stopping"
        if cmd.startswith("focus:"):
            sub = cmd.split(":", 1)[1]
            if sub == "toggle":
                self.focus_toggle()
            elif sub == "reset":
                self.focus_reset()
            elif sub == "mode":
                self.focus_toggle_mode()
            return "ok"
        return f"unknown command: {cmd}"

    def _quit_from_ipc(self):
        self.quit()
        return False

    # =====================================================================
    # Shutdown
    # =====================================================================
    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        try:
            self._save_focus_state()
        except Exception:
            pass
        try:
            if self.moss is not None:
                self._save_moss_state()
        except Exception:
            pass
        try:
            self._save_notifs()
        except Exception:
            pass
        # Stop timers
        for sid in self._timers:
            try:
                GLib.source_remove(sid)
            except Exception:
                pass
        self._timers = []
        for attr in ("_toast_timer", "_cfg_reload_timer"):
            sid = getattr(self, attr, None)
            if sid is not None:
                try:
                    GLib.source_remove(sid)
                except Exception:
                    pass
                setattr(self, attr, None)
        self._stop_notif_monitor()
        try:
            self.recorder.shutdown()
        except Exception:
            pass
        try:
            self.close_panel()
        except Exception:
            pass
        for attr in ("hud", "rail"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            if self._ipc_server is not None:
                self._ipc_server.close()
                self._ipc_server = None
        except Exception:
            pass
        try:
            p = socket_path()
            if p.exists():
                p.unlink()
        except Exception:
            pass
        try:
            Gtk.main_quit()
        except Exception:
            pass


# =====================================================================
# CLI entry point
# =====================================================================

COMMAND_ALIASES = {
    "toggle-ai": "toggle-ai",
    "ai": "toggle-ai",
    "open-ai": "toggle-ai",
    "toggle-focus": "toggle-focus",
    "toggle-widgets": "toggle-widgets",
    "toggle-hud": "toggle-widgets",
    "toggle-moss": "toggle-moss",
    "toggle-rail": "toggle-rail",
    "reload": "reload",
    "reload-config": "reload",
    "prefs": "open-prefs",
    "preferences": "open-prefs",
    "open-prefs": "open-prefs",
    "close-panel": "close-panel",
    "record-panel": "record:panel",
    "launcher": "open-panel:apps",
    "start-menu": "open-panel:apps",
    "apps": "open-panel:apps",
    "record-stop": "record:stop",
    "record-pause": "record:pause",
    "record-status": "record:status",
    "status": "status",
    "stop": "quit",
    "quit": "quit",
}


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="vaverui",
        description="VaverUI desktop HUD + rail for Arch Linux + Hyprland.",
    )
    parser.add_argument("--version", action="store_true", help="print version and exit")
    parser.add_argument("--daemon", action="store_true", help="run the desktop daemon (default)")
    parser.add_argument("--ipc", metavar="COMMAND", help="send a raw IPC command to the running daemon")
    parser.add_argument("--list-commands", action="store_true", help="show supported IPC/CLI commands")
    parser.add_argument("command", nargs="?", help="control command (toggle-ai, toggle-focus, panel NAME, moss ACTION, ...)")
    parser.add_argument("rest", nargs="*", help="extra arguments for the command")
    return parser


def _resolve_cli_command(args):
    if args.ipc:
        return args.ipc.strip()
    cmd = (args.command or "").strip()
    if not cmd:
        return ""
    low = cmd.lower()
    if low in COMMAND_ALIASES:
        return COMMAND_ALIASES[low]
    if low in ("panel", "open-panel"):
        if not args.rest:
            raise SystemExit("usage: vaverui panel <apps|hub|recorder|volume|brightness|wifi|power|theme|widgets|docker|smarthome|moss|ai>")
        return f"open-panel:{args.rest[0]}"
    if low in ("record", "rec", "screen-record"):
        parts = list(args.rest)
        if not parts:
            return "record:panel"
        first = parts[0].lower()
        if first in ("panel", "open"):
            return "record:panel"
        if first in ("stop", "pause", "resume", "status", "toggle"):
            return f"record:{first}"
        if first in ("start", "begin"):
            rest = " ".join(parts[1:]).strip()
            if not rest:
                return "record:start"
            norm = normalize_mode(rest)
            if not norm:
                raise SystemExit("usage: vaverui record [start|stop|pause|resume|status|toggle|mute|system|both]")
            return f"record:start:{norm}"
        norm = normalize_mode(" ".join(parts))
        if norm:
            return f"record:{norm}"
        raise SystemExit("usage: vaverui record [panel|start|stop|pause|resume|status|toggle|mute|system|both]")
    if low == "input":
        return f"input:{args.rest[0] if args.rest else 'todo'}"
    if low in ("moss", "moss-action"):
        if not args.rest:
            raise SystemExit("usage: vaverui moss <status|walk|run|hop|dance|flip|berry|peekaboo|nap|return|roam|lock|disable|enable|pet|wake|sleep>")
        return f"moss:{args.rest[0]}"
    if low == "focus":
        sub = args.rest[0] if args.rest else "toggle"
        return f"focus:{sub}"
    if low == "toast":
        return "toast:" + " ".join(args.rest)
    if low.startswith("moss:"):
        return low
    raise SystemExit(f"unknown command: {cmd} (see --list-commands)")


def _print_commands():
    print(
        "VaverUI commands:\n"
        "  vaverui --daemon           run the HUD + rail daemon\n"
        "  vaverui status             show daemon status JSON\n"
        "  vaverui toggle-ai          toggle the AI assistant popover\n"
        "  vaverui toggle-focus       start/pause the focus timer\n"
        "  vaverui toggle-widgets     hide/show the desktop HUD widgets\n"
        "  vaverui toggle-moss        hide/show the Moss companion\n"
        "  vaverui toggle-rail        hide/show the paper bar (rail)\n"
        "  vaverui panel <name>       open a panel: apps (Start menu), hub, recorder, volume,\n"
        "                                 brightness, wifi, power, theme, widgets, docker,\n"
        "                                 smarthome, moss, ai\n"
        "  vaverui launcher           open the Windows-style Start menu (alias: panel apps)\n"
        "  vaverui record [audio]     screen record with audio: mute | system | both, or\n"
        "                                 stop | pause | resume | status | toggle | panel\n"
        "  vaverui input <kind>       open the add-item input: todo, note, agenda\n"
        "  vaverui moss <action>      status, walk, run, hop, dance, flip, berry, peekaboo,\n"
        "                                 nap, return, roam, lock, disable, enable, pet, wake\n"
        "  vaverui focus <toggle|reset|mode>\n"
        "  vaverui reload             reload config.json + theme\n"
        "  vaverui prefs              open the preferences window\n"
        "  vaverui wallpaper [path]   set + save wallpaper (restored at login)\n"
        "  vaverui toast <text>       show a HUD toast\n"
        "  vaverui stop               stop the running daemon\n"
        "  vaverui --ipc <command>    send any raw IPC command\n"
    )


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"vaverui {__version__}")
        return 0
    if args.list_commands:
        _print_commands()
        return 0

    # Local-only command: does not need the daemon (usable from autostart too).
    if (args.command or "").strip().lower() == "wallpaper":
        from . import hyprland as _hyprland
        arg = args.rest[0] if args.rest else ""
        applied = _hyprland.apply_wallpaper(arg or None)
        if not applied:
            print("vaverui: could not set wallpaper (check path and that awww/swww is running)",
                  file=sys.stderr)
            return 1
        # Remember the choice so the daemon restores it on every login/reboot.
        try:
            save_config({"wallpaper_path": applied})
        except Exception:
            pass
        print(applied)
        return 0

    try:
        cli_cmd = _resolve_cli_command(args)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2

    from .ipc import send_command

    if cli_cmd:
        ok, reply = send_command(cli_cmd, timeout=4.0)
        if not ok:
            print(f"vaverui: daemon is not running ({reply}). Start it with: vaverui --daemon",
                  file=sys.stderr)
            return 1
        if cli_cmd == "status":
            print(reply)
        elif cli_cmd.startswith("moss:status"):
            print(reply)
        elif args.ipc or cli_cmd in ("toast:".rstrip(":"),) or cli_cmd.startswith(("toast:", "open-prefs", "reload", "toggle-", "open-panel:", "panel:", "moss:", "focus:", "record:")):
            if reply and reply not in ("ok",):
                print(reply)
        elif reply and reply != "ok":
            print(reply)
        return 0

    # Daemon mode: avoid clobbering an already-running instance.
    try:
        if socket_path().exists():
            ok, _reply = send_command("ping", timeout=0.5)
            if ok:
                print("vaverui: already running")
                return 0
    except Exception:
        pass

    try:
        Gtk.init(None)
    except Exception as exc:
        print(f"vaverui: cannot initialise GTK3/Wayland display: {exc}", file=sys.stderr)
        return 1

    app = ForestMintApp(argv)

    def on_signal(*_args):
        app.quit()
        return False

    try:
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    except Exception:
        signal_add = GLib.unix_signal_add
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal_add(GLib.PRIORITY_DEFAULT, sig, on_signal)
        except Exception:
            try:
                signal.signal(sig, lambda *_a: GLib.idle_add(app.quit))
            except Exception:
                pass

    try:
        app._start_ipc_server()
        Gtk.main()
    except KeyboardInterrupt:
        app.quit()
    finally:
        try:
            app.quit()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
