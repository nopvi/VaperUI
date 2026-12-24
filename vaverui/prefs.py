"""VaverUI preferences window (GTK3).

VaverUI's Anime Paper preferences sheet: General, Widgets, Companion and
AI / Integrations.  Saving writes ~/.config/vaverui/config.json with
:func:`config.save_config`, restyles itself and nudges the running HUD daemon
(if any) via IPC so changes apply live.
"""

import json
import os
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import __version__  # noqa: E402
from .config import (  # noqa: E402
    WIDGET_KEYS,
    config_file_path,
    load_config,
    save_config,
)
from .gtk_util import add_class, label  # noqa: E402
from .ipc import daemon_running, send_command  # noqa: E402
from .themes import (  # noqa: E402
    COMPANION_SPECIES,
    LAYOUT_PRESETS,
    MOSS_SKINS,
    THEME_PRESETS,
    build_gtk_css,
    is_light_tokens,
    resolve_theme_tokens,
)

WIDGET_LABELS = {
    "clock": "Center clock & date",
    "weather": "Weather",
    "todos": "To-do list",
    "music": "Now playing",
    "lyrics": "Synchronised lyrics",
    "focus": "Focus timer",
    "notifications": "Notifications (swaync)",
    "agenda": "Agenda (ICS)",
    "system": "System meters",
    "notes": "Quick notes",
    "github": "GitHub contributions",
    "rss": "RSS headlines",
    "docker": "Docker panel",
    "smarthome": "Smart Home panel",
    "ai": "AI assistant",
    "moss": "Moss companion",
}

MONITORS = ["primary"] + [f"DP-{i}" for i in range(1, 4)] + [f"HDMI-A-{i}" for i in range(1, 4)]


def _entry(value="", placeholder="", password=False, width=260):
    e = Gtk.Entry()
    e.set_text("" if value is None else str(value))
    if placeholder:
        e.set_placeholder_text(placeholder)
    if password:
        e.set_visibility(False)
        e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
    if width:
        e.set_size_request(int(width), -1)
    return e


def _spin(value, low, high, step=1, digits=0, width=96):
    sp = Gtk.SpinButton.new_with_range(float(low), float(high), float(step))
    sp.set_digits(int(digits))
    sp.set_value(float(value))
    sp.set_size_request(int(width), -1)
    return sp


def _switch(active):
    sw = Gtk.Switch()
    sw.set_active(bool(active))
    sw.set_halign(Gtk.Align.END)
    sw.set_valign(Gtk.Align.CENTER)
    return sw


def _combo(options, active_key):
    cb = Gtk.ComboBoxText()
    for key, text in options:
        cb.append(str(key), str(text))
    if active_key is not None and any(str(k) == str(active_key) for k, _ in options):
        cb.set_active_id(str(active_key))
    else:
        cb.set_active(0)
    return cb


def _row(title, widget, hint=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    add_class(box, "fm-prefs-row")
    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    lbl = Gtk.Label(label=str(title), xalign=0.0)
    lbl.set_hexpand(True)
    lbl.set_valign(Gtk.Align.CENTER)
    top.pack_start(lbl, True, True, 0)
    widget.set_valign(Gtk.Align.CENTER)
    top.pack_end(widget, False, False, 0)
    box.pack_start(top, False, False, 0)
    if hint:
        h = label(hint, ("fm-muted",), wrap=True)
        h.set_xalign(0.0)
        box.pack_start(h, False, False, 0)
    return box


def _section(title, hint=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_margin_top(10)
    lbl = label(title.upper(), ("fm-section-title",))
    lbl.set_margin_top(6)
    box.pack_start(lbl, False, False, 0)
    if hint:
        h = label(hint, ("fm-muted",), wrap=True)
        h.set_xalign(0.0)
        box.pack_start(h, False, False, 0)
    return box


def _tab_box():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    box.set_margin_top(12)
    box.set_margin_bottom(16)
    box.set_margin_start(16)
    box.set_margin_end(16)
    return box


def _scrolled(child):
    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sw.add(child)
    return sw


def _theme_label(key, selected=False, text_color="#2a2320"):
    preset = THEME_PRESETS.get(key, {})
    accent = preset.get("accent", "#c94f4f")
    text = str(preset.get("label", key))
    esc = GLib.markup_escape_text
    mark = "✓ " if selected else "● "
    col = text_color or "#2a2320"
    return (f'<span foreground="{accent}">{mark}</span>'
            f'<span foreground="{col}">{esc(text)}</span>')


class PrefsWindow(Gtk.Window):
    def __init__(self, start_tab=0):
        super().__init__(title="VaverUI Preferences")
        self.set_default_size(920, 740)
        self.set_size_request(780, 560)
        self.set_position(Gtk.WindowPosition.CENTER)
        try:
            Gdk.set_program_class("vaverui-prefs")
            self.set_icon_name("preferences-desktop-theme")
        except Exception:
            pass
        add_class(self, "fm-prefs-window")
        self.cfg = load_config()
        self.tokens = resolve_theme_tokens(self.cfg)
        self.is_light = is_light_tokens(self.tokens)
        try:
            settings = Gtk.Settings.get_default()
            if settings is not None:
                settings.set_property("gtk-application-prefer-dark-theme", not self.is_light)
        except Exception:
            pass
        self._css_provider = Gtk.CssProvider()
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, self._css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self._apply_css()

        self._status_timer = None
        self._theme_key = self.cfg.get("theme") if self.cfg.get("theme") in THEME_PRESETS else "anime-paper"
        self._theme_buttons = {}
        self._swatch_widgets = {}

        self._build_ui()
        self.connect("destroy", self._on_destroy)
        self.connect("key-press-event", self._on_key)
        self._apply_css()
        self.show_all()
        # gtk_notebook only honours set_current_page once pages are realized.
        if 0 <= int(start_tab or 0) < 4:
            self.notebook.set_current_page(int(start_tab))

    # ------------------------------------------------------------------ CSS
    def _apply_css(self):
        try:
            css = build_gtk_css(self.tokens, ui_scale=1.0)
            data = css.encode("utf-8")
            try:
                self._css_provider.load_from_data(data)
            except TypeError:
                self._css_provider.load_from_data(data, -1)
        except Exception as exc:
            print(f"[vaverui-prefs] CSS load failed: {exc}", file=sys.stderr)

    def _restyle(self):
        self.cfg = load_config()
        self.tokens = resolve_theme_tokens(self.cfg)
        self.is_light = is_light_tokens(self.tokens)
        self._apply_css()
        self._refresh_theme_markup()
        self.queue_draw()

    # ------------------------------------------------------------------- UI
    def _build_ui(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        add_class(root, "fm-prefs-root")
        self.add(root)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.set_margin_top(14)
        header.set_margin_bottom(8)
        header.set_margin_start(16)
        header.set_margin_end(16)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        titles.pack_start(label("VaverUI  ✎", ("fm-prefs-title",)), False, False, 0)
        titles.pack_start(
            label(f"Anime Paper desktop · HUD + rail for Arch Linux + Hyprland — v{__version__}", ("fm-prefs-sub",)),
            False, False, 0)
        titles.set_hexpand(True)
        header.pack_start(titles, True, True, 0)
        self.status_lbl = label("", ("fm-muted",), xalign=1.0)
        header.pack_start(self.status_lbl, False, False, 4)
        close_btn = Gtk.Button(label="Close")
        close_btn.connect("clicked", lambda _b: self.close())
        header.pack_end(close_btn, False, False, 0)
        save_btn = Gtk.Button(label="Save & Apply")
        add_class(save_btn, "suggested-action")
        save_btn.connect("clicked", self._on_save)
        header.pack_end(save_btn, False, False, 0)
        root.pack_start(header, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        root.pack_start(sep, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        root.pack_start(self.notebook, True, True, 0)

        self.notebook.append_page(_scrolled(self._build_general_tab()), Gtk.Label(label="General"))
        self.notebook.append_page(_scrolled(self._build_widgets_tab()), Gtk.Label(label="Widgets"))
        self.notebook.append_page(_scrolled(self._build_moss_tab()), Gtk.Label(label="Moss"))
        self.notebook.append_page(_scrolled(self._build_integrations_tab()), Gtk.Label(label="AI & Integrations"))

        hint = label(
            f"Saved to {config_file_path()} — changes apply live; monitor or rail-position edits rebuild the HUD.",
            ("fm-muted",), wrap=True)
        hint.set_xalign(0.0)
        hint.set_margin_top(6)
        hint.set_margin_bottom(10)
        hint.set_margin_start(16)
        hint.set_margin_end(16)
        root.pack_start(hint, False, False, 0)

    # ------------------------------------------------------------- General
    def _build_general_tab(self):
        cfg = self.cfg
        box = _tab_box()

        box.pack_start(_section("Clock & weather"), False, False, 0)
        self.clock24_sw = _switch(cfg.get("clock_24h", True) is not False)
        box.pack_start(_row("24-hour clock", self.clock24_sw, "Off uses 12-hour AM/PM"), False, False, 0)

        self.city_entry = _entry(cfg.get("city", "Pune"), "e.g. Pune, London", width=200)
        box.pack_start(_row("Weather city", self.city_entry), False, False, 0)

        cities_raw = cfg.get("weather_cities")
        cities_txt = ", ".join(str(c) for c in cities_raw) if isinstance(cities_raw, list) else ""
        self.cities_entry = _entry(cities_txt, "Optional: cycle on click, comma-separated", width=300)
        box.pack_start(_row("Extra weather cities", self.cities_entry,
                            "When two or more are set, clicking the weather cycles between them."), False, False, 0)

        self.unit_combo = _combo(
            [("celsius", "Celsius (°C)"), ("fahrenheit", "Fahrenheit (°F)")],
            cfg.get("weather_unit", "celsius"),
        )
        box.pack_start(_row("Temperature unit", self.unit_combo), False, False, 0)

        box.pack_start(_section("Rail & display"), False, False, 0)
        self.monitor_combo = _combo(
            [(m, "Primary (focused)" if m == "primary" else m) for m in MONITORS],
            cfg.get("preferred_monitor", "primary"),
        )
        box.pack_start(_row("HUD monitor", self.monitor_combo,
                            "Changes to this value rebuild the HUD on the chosen output."), False, False, 0)
        rail_pos = str(cfg.get("rail_position") or "bottom").strip().lower()
        if rail_pos not in ("bottom", "left", "right"):
            rail_pos = "bottom"
        self.rail_pos_combo = _combo(
            [("bottom", "Bottom dock"), ("left", "Left edge"), ("right", "Right edge")],
            rail_pos,
        )
        box.pack_start(_row("Bar position", self.rail_pos_combo,
                            "Bottom dock is the Anime Paper default; left/right draw the vertical bookmark rail."), False, False, 0)
        self.rail_label_entry = _entry(cfg.get("rail_label", "VAVERUI • ANIME PAPER"), width=280)
        box.pack_start(_row("Bar label", self.rail_label_entry,
                            "Handwritten label on the bar (rotated when the bar is on a side edge)."),
                       False, False, 0)
        self.opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.45, 0.95, 0.01)
        self.opacity_scale.set_digits(2)
        self.opacity_scale.set_value(float(cfg.get("surface_opacity", 0.80) or 0.80))
        self.opacity_scale.set_size_request(220, -1)
        box.pack_start(_row("Glass opacity", self.opacity_scale,
                            "Background opacity of the Cairo HUD cards and popovers."), False, False, 0)

        box.pack_start(_section("Focus timer"), False, False, 0)
        self.focus_min_spin = _spin(cfg.get("focus_min", 25), 1, 180, 1)
        box.pack_start(_row("Focus length (minutes)", self.focus_min_spin), False, False, 0)
        self.break_min_spin = _spin(cfg.get("break_min", 5), 1, 60, 1)
        box.pack_start(_row("Break length (minutes)", self.break_min_spin), False, False, 0)
        self.auto_break_sw = _switch(cfg.get("focus_auto_break") is True)
        box.pack_start(_row("Auto-start break after focus", self.auto_break_sw), False, False, 0)
        self.focus_sound_sw = _switch(cfg.get("focus_sound", True) is not False)
        box.pack_start(_row("Play chime when a session finishes", self.focus_sound_sw), False, False, 0)

        box.pack_start(_section("Theme", "Pick a preset, then optionally override individual colors."), False, False, 0)
        swatch_wrap = Gtk.FlowBox()
        swatch_wrap.set_selection_mode(Gtk.SelectionMode.NONE)
        swatch_wrap.set_max_children_per_line(3)
        swatch_wrap.set_row_spacing(6)
        swatch_wrap.set_column_spacing(6)
        for key in THEME_PRESETS:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            add_class(btn, "fm-theme-swatch")
            lbl = Gtk.Label()
            lbl.set_markup(_theme_label(key, key == self._theme_key, self.tokens.get("text")))
            btn.add(lbl)
            btn.get_style_context().add_class(f"fm-swatch-{key}")
            btn.connect("clicked", self._on_theme_pick, key)
            self._theme_buttons[key] = (btn, lbl)
            swatch_wrap.add(btn)
        box.pack_start(swatch_wrap, False, False, 0)

        colors = cfg.get("theme_colors") if isinstance(cfg.get("theme_colors"), dict) else {}
        grid = Gtk.Grid()
        grid.set_column_spacing(10)
        grid.set_row_spacing(6)
        grid.set_margin_top(6)
        self.color_entries = {}
        color_fields = [
            ("accent", "Accent"), ("accent_soft", "Accent soft"), ("accent_fg", "Accent text"),
            ("muted", "Muted text"), ("text", "Body text"), ("surface_rgb", "Surface RGB"),
        ]
        for i, (key, title) in enumerate(color_fields):
            col = 0 if i < 3 else 2
            row = i if i < 3 else i - 3
            lbl = Gtk.Label(label=title, xalign=0.0)
            grid.attach(lbl, col, row, 1, 1)
            e = _entry(colors.get(key, ""), "#rrggbb" if key != "surface_rgb" else "251, 245, 233", width=110)
            grid.attach(e, col + 1, row, 1, 1)
            self.color_entries[key] = e
        box.pack_start(grid, False, False, 0)
        reset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_row.set_margin_top(4)
        reset_btn = Gtk.Button(label="Reset custom colors")
        reset_btn.connect("clicked", self._on_reset_colors)
        reset_row.pack_start(reset_btn, False, False, 0)
        reset_row.pack_start(label("Empty fields fall back to the selected theme preset.", ("fm-muted",)),
                             False, False, 0)
        box.pack_start(reset_row, False, False, 0)

        return box

    # ------------------------------------------------------------- Widgets
    def _build_widgets_tab(self):
        cfg = self.cfg
        widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), dict) else {}
        box = _tab_box()

        box.pack_start(_section("Layout presets",
                                "Presets tick the matching widgets below; press Save & Apply to commit."),
                       False, False, 0)
        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for key, preset in LAYOUT_PRESETS.items():
            btn = Gtk.Button(label=str(preset.get("label", key)))
            btn.connect("clicked", self._on_layout_preset, key)
            preset_row.pack_start(btn, False, False, 0)
        box.pack_start(preset_row, False, False, 0)

        box.pack_start(_section("Visible HUD widgets"), False, False, 0)
        self.widget_switches = {}
        for key in WIDGET_KEYS:
            default_on = cfg.get("moss_enabled", True) is not False if key == "moss" else True
            on = widgets.get(key, default_on) is not False if key != "moss" else (
                cfg.get("moss_enabled", True) is not False and widgets.get("moss", True) is not False
            )
            sw = _switch(on)
            self.widget_switches[key] = sw
            box.pack_start(_row(WIDGET_LABELS.get(key, key), sw), False, False, 0)
        return box

    # ---------------------------------------------------------------- Moss
    def _build_moss_tab(self):
        cfg = self.cfg
        moss = cfg.get("moss") if isinstance(cfg.get("moss"), dict) else {}
        box = _tab_box()

        box.pack_start(_section("Companion"),
                       False, False, 0)
        self.moss_enabled_sw = _switch(cfg.get("moss_enabled", True) is not False)
        box.pack_start(_row("Show desktop pet", self.moss_enabled_sw), False, False, 0)

        default_species = "mochi"
        species_cur = moss.get("species") if moss.get("species") in COMPANION_SPECIES else default_species
        default_skin = COMPANION_SPECIES[species_cur].get("default_skin", "paper-cream")
        default_name = COMPANION_SPECIES[species_cur].get("default_name", "Mochi")
        self.moss_name_entry = _entry(moss.get("name", default_name) or default_name, default_name, width=200)
        box.pack_start(_row("Name", self.moss_name_entry), False, False, 0)

        species_opts = [(k, v.get("label", k)) for k, v in COMPANION_SPECIES.items()]
        self.moss_species_combo = _combo(species_opts, species_cur)
        box.pack_start(_row("Species", self.moss_species_combo,
                            "Mochi paper bunny, Moss sproutling, Pebble sketch frog, Bramble pine buddy, Lumi paper wisp or Pip fox spirit."),
                       False, False, 0)
        self._species_prev = species_cur

        skin_opts = [(k, v.get("label", k)) for k, v in MOSS_SKINS.items()]
        self.moss_skin_combo = _combo(skin_opts, moss.get("skin", default_skin))
        box.pack_start(_row("Skin", self.moss_skin_combo), False, False, 0)

        self.moss_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.7, 1.5, 0.05)
        self.moss_scale.set_digits(2)
        self.moss_scale.set_value(float(moss.get("scale", 1.0) or 1.0))
        self.moss_scale.set_size_request(220, -1)
        box.pack_start(_row("Size", self.moss_scale), False, False, 0)

        self.moss_roam_sw = _switch(moss.get("roam_enabled", True) is not False)
        box.pack_start(_row("Roam around the desktop", self.moss_roam_sw), False, False, 0)
        self.moss_sleep_spin = _spin(moss.get("sleep_timeout_sec", 25), 10, 600, 5)
        box.pack_start(_row("Sleep after idle (seconds)", self.moss_sleep_spin), False, False, 0)
        self.moss_bubbles_sw = _switch(moss.get("show_thought_bubbles", True) is not False)
        box.pack_start(_row("Thought bubbles", self.moss_bubbles_sw), False, False, 0)
        self.moss_fireflies_sw = _switch(moss.get("show_fireflies", True) is not False)
        box.pack_start(_row("Fireflies when calm", self.moss_fireflies_sw), False, False, 0)
        self.moss_greet_sw = _switch(moss.get("greeting_on_unlock", True) is not False)
        box.pack_start(_row("Greet on unlock / wake", self.moss_greet_sw), False, False, 0)
        self.moss_greet_entry = _entry(moss.get("greeting_text", ""), "Optional custom greeting (e.g. Hello, Nop!)",
                                       width=300)
        box.pack_start(_row("Custom greeting", self.moss_greet_entry), False, False, 0)
        self.moss_lock_sw = _switch(moss.get("show_on_lock_screen", False) is True)
        box.pack_start(_row("Show while fullscreen / locked", self.moss_lock_sw), False, False, 0)

        box.pack_start(_section("Play",
                                "Use the rail → hub → Moss, or: vaverui moss <hop|dance|flip|berry|nap|return>"),
                       False, False, 0)
        play_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for text, action in (("Pet", "pet"), ("Berry", "berry"), ("Dance", "dance"), ("Hop", "hop"),
                             ("Nap", "nap"), ("Return to chat", "return")):
            btn = Gtk.Button(label=text)
            btn.connect("clicked", lambda _b, a=action: self._moss_play(a))
            play_row.pack_start(btn, False, False, 0)
        box.pack_start(play_row, False, False, 0)
        return box

    # ------------------------------------------------------- AI & integrations
    def _build_integrations_tab(self):
        cfg = self.cfg
        box = _tab_box()

        box.pack_start(_section("FreeLLM AI assistant"),
                       False, False, 0)
        self.ai_url_entry = _entry(cfg.get("freellm_url", "http://127.0.0.1:3001"), width=300)
        box.pack_start(_row("FreeLLM base URL", self.ai_url_entry), False, False, 0)
        self.ai_key_entry = _entry(cfg.get("freellm_api_key", ""), "sk-...", password=True, width=300)
        box.pack_start(_row("API key", self.ai_key_entry, "Stored in plaintext in config.json."), False, False, 0)
        self.ai_model_entry = _entry(cfg.get("freellm_model", "auto"), "auto", width=220)
        box.pack_start(_row("Model", self.ai_model_entry), False, False, 0)
        self.ai_voice_entry = _entry(cfg.get("freellm_voice", "alloy"), "alloy", width=220)
        box.pack_start(_row("TTS voice", self.ai_voice_entry), False, False, 0)

        box.pack_start(_section("Smart Home"),
                       False, False, 0)
        self.ha_url_entry = _entry(cfg.get("ha_url", "http://127.0.0.1:8123"), width=300)
        box.pack_start(_row("Home Assistant URL", self.ha_url_entry), False, False, 0)
        self.ha_token_entry = _entry(cfg.get("ha_token", ""), "Long-lived access token", password=True, width=300)
        box.pack_start(_row("Home Assistant token", self.ha_token_entry), False, False, 0)
        self.matter_url_entry = _entry(cfg.get("matter_hub_url", ""), "http://127.0.0.1:8482", width=300)
        box.pack_start(_row("Matter / Alexa hub URL", self.matter_url_entry), False, False, 0)
        self.bt_mac_entry = _entry(cfg.get("bt_speaker_mac", ""), "AA:BB:CC:DD:EE:FF", width=220)
        box.pack_start(_row("Bluetooth speaker MAC", self.bt_mac_entry), False, False, 0)
        self.bt_name_entry = _entry(cfg.get("bt_speaker_name", ""), "Speaker name", width=220)
        box.pack_start(_row("Bluetooth speaker name", self.bt_name_entry), False, False, 0)
        self.router_entry = _entry(cfg.get("router_ip", ""), "Auto-detected from default route", width=220)
        box.pack_start(_row("Router IP", self.router_entry), False, False, 0)

        box.pack_start(_section("Feeds & files"),
                       False, False, 0)
        self.github_entry = _entry(cfg.get("github_username", ""), "GitHub username", width=220)
        box.pack_start(_row("GitHub username", self.github_entry), False, False, 0)
        self.rss_url_entry = _entry(cfg.get("rss_url", ""), "https://hnrss.org/frontpage", width=320)
        box.pack_start(_row("RSS feed URL", self.rss_url_entry), False, False, 0)
        self.rss_label_entry = _entry(cfg.get("rss_source_label", ""), "Hacker News", width=220)
        box.pack_start(_row("RSS source label", self.rss_label_entry), False, False, 0)

        self.todos_entry = _entry(cfg.get("todos_file", "~/.config/vaverui/todos.json"), width=320)
        box.pack_start(_row("To-do file", self.todos_entry), False, False, 0)
        self.notes_entry = _entry(cfg.get("notes_file", "~/.config/vaverui/notes.json"), width=320)
        box.pack_start(_row("Notes file", self.notes_entry), False, False, 0)
        self.ics_entry = _entry(cfg.get("calendar_ics", "~/.config/vaverui/agenda.ics"), width=320)
        box.pack_start(_row("Calendar ICS file", self.ics_entry), False, False, 0)

        wp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.wallpaper_entry = _entry(cfg.get("wallpaper_path", ""), "Auto-detect from awww/swww", width=250)
        wp_row.pack_start(self.wallpaper_entry, True, True, 0)
        browse = Gtk.Button(label="Browse…")
        browse.connect("clicked", self._on_browse_wallpaper)
        wp_row.pack_start(browse, False, False, 0)
        box.pack_start(_row("Wallpaper (applied at login)", wp_row,
                            "Also used for theme 'auto'. Set with vaverui wallpaper <path>; empty = auto-detect."), False, False, 0)

        box.pack_start(_section("Refresh intervals (seconds)"), False, False, 0)
        ri = cfg.get("refresh_intervals") if isinstance(cfg.get("refresh_intervals"), dict) else {}
        self._interval_spins = {}
        grid = Gtk.Grid()
        grid.set_column_spacing(10)
        grid.set_row_spacing(6)
        interval_fields = [
            ("clock_sec", "Clock", 1, 60), ("system_sec", "System", 1, 60),
            ("mpris_sec", "Media", 1, 60), ("docker_sec", "Docker", 5, 600),
            ("agenda_sec", "Agenda", 10, 3600), ("weather_sec", "Weather", 60, 86400),
            ("github_sec", "GitHub", 60, 86400), ("rss_sec", "RSS", 60, 86400),
        ]
        defaults = {"clock_sec": 1, "system_sec": 2, "mpris_sec": 2, "docker_sec": 15,
                    "agenda_sec": 60, "weather_sec": 900, "github_sec": 1800, "rss_sec": 1800}
        for i, (key, title, low, high) in enumerate(interval_fields):
            col = 0 if i < 4 else 3
            row = i if i < 4 else i - 4
            lbl = Gtk.Label(label=title, xalign=0.0)
            grid.attach(lbl, col, row, 1, 1)
            sp = _spin(ri.get(key, defaults[key]), low, high, 1, width=90)
            grid.attach(sp, col + 1, row, 1, 1)
            self._interval_spins[key] = sp
        box.pack_start(grid, False, False, 0)
        return box

    # -------------------------------------------------------------- actions
    def _refresh_theme_markup(self):
        for k, (_b, lbl) in getattr(self, "_theme_buttons", {}).items():
            lbl.set_markup(_theme_label(k, k == self._theme_key, self.tokens.get("text")))

    def _on_theme_pick(self, _btn, key):
        self._theme_key = key
        self._refresh_theme_markup()

    def _on_reset_colors(self):
        for e in self.color_entries.values():
            e.set_text("")

    def _on_layout_preset(self, _btn, key):
        preset = LAYOUT_PRESETS.get(key)
        if not preset:
            return
        include = set(preset.get("widgets") or [])
        for k, sw in self.widget_switches.items():
            sw.set_active(k in include)
        # Presets never turn Moss off (the companion lives next to the chat box).
        if "moss" in self.widget_switches:
            self.widget_switches["moss"].set_active(True)
        self._set_status(f"Layout preset selected: {preset.get('label', key)} — press Save & Apply")

    def _moss_play(self, action):
        if not daemon_running():
            self._set_status("Start the VaverUI daemon first (vaverui --daemon)")
            return
        ok, reply = send_command(f"moss:{action}", timeout=2.0)
        self._set_status(f"Moss: {action}" if ok else f"Moss: {reply}")

    def _on_browse_wallpaper(self, _btn):
        dlg = Gtk.FileChooserDialog(title="Choose wallpaper", transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        flt.add_mime_type("image/png")
        flt.add_mime_type("image/jpeg")
        flt.add_mime_type("image/webp")
        flt.add_pattern("*.png")
        flt.add_pattern("*.jpg")
        flt.add_pattern("*.jpeg")
        flt.add_pattern("*.webp")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            fn = dlg.get_filename()
            if fn:
                self.wallpaper_entry.set_text(fn)
        dlg.destroy()

    def _set_status(self, text, clear_after=None):
        self.status_lbl.set_text(str(text or ""))
        if self._status_timer is not None:
            try:
                GLib.source_remove(self._status_timer)
            except Exception:
                pass
            self._status_timer = None
        if clear_after:
            self._status_timer = GLib.timeout_add(int(clear_after * 1000), self._clear_status)

    def _clear_status(self):
        self._status_timer = None
        self.status_lbl.set_text("")
        return False

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if (event.state & Gdk.ModifierType.CONTROL_MASK) and event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            self._on_save(None)
            return True
        return False

    def _on_save(self, _btn):
        cfg = self.cfg

        def text(entry):
            return entry.get_text().strip()

        # ---- validation
        cities = [c.strip() for c in text(self.cities_entry).split(",") if c.strip()]
        colors = {}
        for key, entry in self.color_entries.items():
            val = text(entry)
            if not val:
                continue
            if key == "surface_rgb":
                parts = [p.strip() for p in val.split(",")]
                if len(parts) != 3 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                    self._set_status("Surface RGB must be like: 251, 245, 233", clear_after=5)
                    return
                colors[key] = ", ".join(str(int(p)) for p in parts)
            else:
                if not (len(val) == 7 and val.startswith("#")):
                    self._set_status(f"{key} must be a hex color like #c94f4f", clear_after=5)
                    return
                try:
                    int(val[1:], 16)
                except ValueError:
                    self._set_status(f"{key} must be a hex color like #c94f4f", clear_after=5)
                    return
                colors[key] = val.lower()

        moss_old = cfg.get("moss") if isinstance(cfg.get("moss"), dict) else {}
        moss = dict(moss_old)
        species = self.moss_species_combo.get_active_id() or "mochi"
        moss.update({
            "name": text(self.moss_name_entry) or COMPANION_SPECIES.get(species, {}).get("default_name", "Mochi"),
            "species": species,
            "skin": self.moss_skin_combo.get_active_id() or COMPANION_SPECIES.get(species, {}).get("default_skin", "paper-cream"),
            "scale": round(float(self.moss_scale.get_value()), 2),
            "roam_enabled": bool(self.moss_roam_sw.get_active()),
            "sleep_timeout_sec": int(self.moss_sleep_spin.get_value()),
            "show_thought_bubbles": bool(self.moss_bubbles_sw.get_active()),
            "show_fireflies": bool(self.moss_fireflies_sw.get_active()),
            "greeting_on_unlock": bool(self.moss_greet_sw.get_active()),
            "greeting_text": text(self.moss_greet_entry),
            "show_on_lock_screen": bool(self.moss_lock_sw.get_active()),
        })

        widgets = {k: bool(sw.get_active()) for k, sw in self.widget_switches.items()}
        intervals = dict(cfg.get("refresh_intervals") or {})
        for k, sp in self._interval_spins.items():
            intervals[k] = int(sp.get_value())

        updates = {
            "clock_24h": bool(self.clock24_sw.get_active()),
            "city": text(self.city_entry) or "Pune",
            "weather_cities": cities,
            "weather_unit": self.unit_combo.get_active_id() or "celsius",
            "preferred_monitor": self.monitor_combo.get_active_id() or "primary",
            "rail_position": self.rail_pos_combo.get_active_id() or "bottom",
            "rail_label": text(self.rail_label_entry) or "VAVERUI • ANIME PAPER",
            "surface_opacity": round(float(self.opacity_scale.get_value()), 2),
            "focus_min": int(self.focus_min_spin.get_value()),
            "break_min": int(self.break_min_spin.get_value()),
            "focus_auto_break": bool(self.auto_break_sw.get_active()),
            "focus_sound": bool(self.focus_sound_sw.get_active()),
            "theme": self._theme_key,
            "theme_colors": colors,
            "widgets": widgets,
            "moss_enabled": bool(self.moss_enabled_sw.get_active()),
            "moss": moss,
            "freellm_url": text(self.ai_url_entry) or "http://127.0.0.1:3001",
            "freellm_api_key": text(self.ai_key_entry),
            "freellm_model": text(self.ai_model_entry) or "auto",
            "freellm_voice": text(self.ai_voice_entry) or "alloy",
            "ha_url": text(self.ha_url_entry) or "http://127.0.0.1:8123",
            "ha_token": text(self.ha_token_entry),
            "matter_hub_url": text(self.matter_url_entry),
            "bt_speaker_mac": text(self.bt_mac_entry),
            "bt_speaker_name": text(self.bt_name_entry),
            "router_ip": text(self.router_entry),
            "github_username": text(self.github_entry),
            "rss_url": text(self.rss_url_entry),
            "rss_source_label": text(self.rss_label_entry) or "RSS",
            "todos_file": text(self.todos_entry) or "~/.config/vaverui/todos.json",
            "notes_file": text(self.notes_entry) or "~/.config/vaverui/notes.json",
            "calendar_ics": text(self.ics_entry) or "~/.config/vaverui/agenda.ics",
            "wallpaper_path": text(self.wallpaper_entry),
            "refresh_intervals": intervals,
        }
        if not save_config(updates):
            self._set_status("Could not write config.json", clear_after=5)
            return
        self._restyle()
        applied_live = False
        if daemon_running():
            ok, _reply = send_command("reload", timeout=2.5)
            applied_live = bool(ok)
        if applied_live:
            self._set_status("Saved — applied live ✓", clear_after=4)
        else:
            self._set_status("Saved — start the daemon with: vaverui --daemon", clear_after=6)

    def _on_destroy(self, *_args):
        try:
            Gtk.main_quit()
        except Exception:
            pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    start_tab = 0
    if "--tab" in argv:
        try:
            start_tab = int(argv[argv.index("--tab") + 1])
        except Exception:
            start_tab = 0
    if "--version" in argv or "-v" in argv:
        print(f"vaverui-prefs {__version__}")
        return 0
    # Wayland app_id / WM_CLASS come from the GLib program name, not argv[0].
    GLib.set_prgname("vaverui-prefs")
    try:
        Gdk.set_program_class("vaverui-prefs")
    except Exception:
        pass
    try:
        Gtk.init(None)
    except Exception as exc:
        print(f"vaverui-prefs: cannot initialise GTK3/Wayland display: {exc}", file=sys.stderr)
        return 1
    PrefsWindow(start_tab=start_tab)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
