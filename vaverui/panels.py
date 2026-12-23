"""Layer-shell popovers for VaverUI on Hyprland (GTK3 port of panels.js).

Every popover is a small gtk-layer-shell top-layer surface anchored next to
the rail (or at the cursor for Moss's context menu / centred for the add-item
dialogs).  Widgets use the generated CSS from ``themes.build_gtk_css``.
"""

import getpass
import os
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell, Pango  # noqa: E402

from . import appmenu  # noqa: E402
from .gtk_util import (  # noqa: E402
    add_class,
    clear_container,
    icon_image,
    item_button,
    label,
    make_button,
    make_progress,
    make_status_dot,
    remove_class,
    resolve_icon,
)
from .recorder import RECORDER_MODES, format_elapsed, mode_info  # noqa: E402
from .themes import LAYOUT_PRESETS, THEME_PRESETS  # noqa: E402

WIDGET_DEFS = [
    ("clock", "Clock"),
    ("weather", "Weather"),
    ("todos", "Checklist / Todos"),
    ("music", "Media Player"),
    ("lyrics", "Lyrics"),
    ("focus", "Focus Timer"),
    ("notifications", "Notifications"),
    ("agenda", "Agenda"),
    ("system", "System Meters"),
    ("notes", "Quick Notes"),
    ("github", "GitHub Grid"),
    ("rss", "RSS Feed"),
    ("docker", "Docker"),
    ("smarthome", "Smart Home"),
    ("ai", "AI Assistant"),
    ("moss", "Moss Companion"),
]


class PopoverBase(Gtk.Window):
    name = "panel"
    default_width = 240
    wants_keyboard = False
    anchor_mode = "rail"  # rail | cursor | center

    def __init__(self, app, at=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.at = at
        self.monitor = app.monitor or {"width": 1920, "height": 1080, "x": 0, "y": 0}
        self._closed = False
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_resizable(False)
        self.get_style_context().add_class("fm-transparent")
        screen = self.get_screen()
        if screen:
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
        self._init_layer_shell()
        self.outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        add_class(self.outer, "fm-popover")
        self.outer.set_size_request(self.default_width, -1)
        self.add(self.outer)
        self.connect("key-press-event", self._on_key_press)
        self.connect("delete-event", self._on_delete)
        self.connect("destroy", self._on_destroy)

    def _init_layer_shell(self):
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "vaverui-panel")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(
            self,
            GtkLayerShell.KeyboardMode.ON_DEMAND if self.wants_keyboard else GtkLayerShell.KeyboardMode.NONE,
        )
        self.set_accept_focus(bool(self.wants_keyboard))
        self.set_focus_on_map(bool(self.wants_keyboard))
        mon = self.monitor
        W, H = int(mon.get("width", 1920)), int(mon.get("height", 1080))
        if self.anchor_mode == "cursor" and self.at:
            x = int(self.at[0])
            y = int(self.at[1])
            w = int(self.default_width)
            mx = max(8, min(W - w - 8, x))
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, True)
            # Grow upwards from the click point without overflowing the top.
            bottom = max(8, min(H - 8, H - y))
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, bottom)
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.LEFT, mx)
        elif self.anchor_mode == "center":
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, min(220, max(24, H // 4)))
        else:
            rail_pos = str(self.app.cfg.get("rail_position") or "bottom").strip().lower()
            if rail_pos not in ("bottom", "left", "right"):
                rail_pos = "bottom"
            rail_w = int(getattr(self.app, "rail_w", 54))
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
            if rail_pos == "right":
                GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, rail_w + 10)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, 16)
            elif rail_pos == "bottom":
                # Popover floats just above the bottom paper dock, aligned to
                # the right cluster of bar buttons (hub/prefs/power/apps).
                GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, 14)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, rail_w + 12)
            else:
                GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, True)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.LEFT, rail_w + 10)
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, 16)
        if mon.get("_gdk_monitor") is not None:
            try:
                GtkLayerShell.set_monitor(self, mon["_gdk_monitor"])
            except Exception:
                pass

    # ------------------------------------------------------------- lifecycle
    def _on_key_press(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.on_escape():
                return True
            self.close()
            return True
        return False

    def on_escape(self):
        return False

    def _on_delete(self, *_a):
        return False

    def _on_destroy(self, *_a):
        self._closed = True

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.destroy()
        except Exception:
            pass
        try:
            self.app.on_panel_destroyed(self)
        except Exception:
            pass

    # --------------------------------------------------------------- helpers
    def header(self, title, actions=None):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        lbl = label(title, ("fm-sec-header",), xalign=0.0)
        lbl.set_hexpand(True)
        row.pack_start(lbl, True, True, 0)
        for icon, cb, tip in (actions or []):
            btn = make_button(icon, 14, ("fm-icon-btn",), cb, tip)
            row.pack_end(btn, False, False, 0)
        return row, lbl

    def scroll_box(self, max_height=290):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        add_class(sw, "fm-scroll")
        try:
            sw.set_max_content_height(int(max_height))
            sw.set_propagate_natural_height(True)
        except Exception:
            sw.set_size_request(-1, int(min(max_height, 260)))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sw.add(box)
        return sw, box

    def on_controls(self, ctrl):
        pass


# --------------------------------------------------------------------- hub
class HubPanel(PopoverBase):
    name = "hub"
    default_width = 230

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.outer.pack_start(label("CONTROL PANEL", ("fm-sec-header",)), False, False, 0)
        record_label = "Screen Record"
        try:
            rec = app.recorder.status()
            if rec.get("active"):
                record_label = f"Screen Record · {format_elapsed(rec.get('elapsed'))}"
        except Exception:
            pass
        items = [
            ("brightness", "Brightness", lambda: self.app.open_panel("brightness")),
            ("play", "Play / Pause Media", self._media),
            ("docker", "Docker Containers", lambda: self.app.open_panel("docker")),
            ("smarthome", "Smart Home Hub", lambda: self.app.open_panel("smarthome")),
            ("record", record_label, self._record),
            ("settings", "System Settings", self._settings),
        ]
        for icon, text, fn in items:
            self.outer.pack_start(item_button(text, fn, icon_names=icon), False, False, 0)

    def _media(self):
        self.close()
        self.app.media_action("PlayPause")

    def _record(self):
        self.close()
        self.app.open_panel("recorder")

    def _settings(self):
        self.close()
        self.app.open_system_settings()


# ---------------------------------------------------------------- recorder
class RecorderPanel(PopoverBase):
    name = "recorder"
    default_width = 252

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self._rendered_key = None
        self._elapsed_lbl = None
        self._ticker = GLib.timeout_add(500, self._tick)
        self.connect("destroy", self._stop_ticker)
        self._apply(app.recorder.status())

    def _stop_ticker(self, *_args):
        if self._ticker is not None:
            try:
                GLib.source_remove(self._ticker)
            except Exception:
                pass
            self._ticker = None

    def _tick(self):
        if self._closed:
            self._ticker = None
            return False
        try:
            status = self.app.recorder.status()
        except Exception:
            return True
        self._apply(status)
        return True

    def on_recorder(self, status):
        if not self._closed:
            self._apply(status)

    def _apply(self, status):
        if not isinstance(status, dict):
            return
        key = (
            status.get("state"),
            status.get("audio_mode"),
            status.get("error"),
            status.get("last_saved"),
            status.get("output"),
        )
        if key != self._rendered_key:
            self._rendered_key = key
            self._render(status)
        else:
            self._update_elapsed(status)

    def _update_elapsed(self, status):
        if self._elapsed_lbl is not None:
            try:
                self._elapsed_lbl.set_text(format_elapsed(status.get("elapsed")))
            except Exception:
                pass

    def _render(self, status):
        clear_container(self.outer)
        self._elapsed_lbl = None
        state = str(status.get("state") or "idle")
        if state == "idle":
            self._build_idle(status)
        else:
            self._build_active(status, state)
        self.outer.show_all()

    def _build_idle(self, status):
        self.outer.pack_start(label("SCREEN RECORD", ("fm-sec-header",)), False, False, 0)
        self.outer.pack_start(label("Choose audio source", ("fm-title",)), False, False, 0)
        for mode in RECORDER_MODES:
            self.outer.pack_start(self._mode_button(mode), False, False, 0)
        save_dir = str(status.get("record_dir") or "~/Videos/Recordings")
        home = os.path.expanduser("~")
        if home and save_dir.startswith(home):
            save_dir = "~" + save_dir[len(home):]
        fps = status.get("fps") or 60
        hint = label(f"Saves to {save_dir} • {fps} fps", ("fm-hint",))
        hint.set_ellipsize(3)
        hint.set_tooltip_text(str(status.get("record_dir") or save_dir))
        self.outer.pack_start(hint, False, False, 0)
        last_saved = str(status.get("last_saved") or "")
        if last_saved:
            last = label(f"Last: {os.path.basename(last_saved)}", ("fm-hint",))
            last.set_ellipsize(3)
            last.set_tooltip_text(last_saved)
            self.outer.pack_start(last, False, False, 0)
        err = str(status.get("error") or "")
        if err:
            err_lbl = label(err, ("fm-danger", "fm-sub"))
            err_lbl.set_line_wrap(True)
            err_lbl.set_line_wrap_mode(2)
            self.outer.pack_start(err_lbl, False, False, 0)

    def _mode_button(self, mode):
        btn = Gtk.Button()
        add_class(btn, "fm-item", "fm-rec-option")
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ic = icon_image(mode["icon"], 17)
        ic.set_valign(Gtk.Align.CENTER)
        row.pack_start(ic, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title = label(mode["label"], ("fm-rec-title",))
        detail = label(mode["detail"], ("fm-rec-detail",))
        texts.pack_start(title, False, False, 0)
        texts.pack_start(detail, False, False, 0)
        row.pack_start(texts, True, True, 0)
        btn.add(row)
        btn.set_tooltip_text(f"Start recording: {mode['label']}")
        mid = mode["id"]
        btn.connect("clicked", lambda _b, m=mid: self.app.recorder_start(m))
        return btn

    def _build_active(self, status, state):
        badge_map = {
            "starting": "STARTING",
            "recording": "REC",
            "paused": "PAUSED",
            "stopping": "SAVING",
        }
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = label("SCREEN RECORD", ("fm-sec-header",))
        title.set_hexpand(True)
        hdr.pack_start(title, True, True, 0)
        dot = make_status_dot(danger=state in ("recording", "paused"))
        hdr.pack_start(dot, False, False, 0)
        hdr.pack_start(label(badge_map.get(state, state.upper()), ("fm-rec-badge",)), False, False, 0)
        self.outer.pack_start(hdr, False, False, 0)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        add_class(card, "fm-card")
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        status_text = {
            "starting": "Starting recorder…",
            "recording": "Recording",
            "paused": "Paused",
            "stopping": "Saving recording…",
        }.get(state, state.title())
        st = label(status_text, ("fm-title",))
        st.set_hexpand(True)
        top.pack_start(st, True, True, 0)
        self._elapsed_lbl = label(format_elapsed(status.get("elapsed")), ("fm-rec-elapsed",), xalign=1.0)
        top.pack_end(self._elapsed_lbl, False, False, 0)
        card.pack_start(top, False, False, 0)

        info = mode_info(status.get("audio_mode"))
        mode_lbl = label(f"{info['label']} • {info['detail']}", ("fm-sub",))
        mode_lbl.set_line_wrap(True)
        mode_lbl.set_line_wrap_mode(2)
        card.pack_start(mode_lbl, False, False, 0)

        output = str(status.get("output") or "")
        path_text = os.path.basename(output) if output else str(status.get("record_dir") or "")
        path_lbl = label(path_text, ("fm-hint",))
        path_lbl.set_ellipsize(3)
        path_lbl.set_tooltip_text(output or path_text)
        card.pack_start(path_lbl, False, False, 0)
        self.outer.pack_start(card, False, False, 0)

        if state == "recording":
            self.outer.pack_start(item_button("Pause", self.app.recorder_toggle_pause,
                                              icon_names="pause"), False, False, 0)
            self.outer.pack_start(item_button("Stop Recording", self.app.recorder_stop,
                                              icon_names="stop", danger=True), False, False, 0)
        elif state == "paused":
            self.outer.pack_start(item_button("Resume", self.app.recorder_toggle_pause,
                                              icon_names="play"), False, False, 0)
            self.outer.pack_start(item_button("Stop Recording", self.app.recorder_stop,
                                              icon_names="stop", danger=True), False, False, 0)
        else:
            busy = item_button("Starting…" if state == "starting" else "Saving…",
                               None, icon_names="record" if state == "starting" else "ok")
            busy.set_sensitive(False)
            self.outer.pack_start(busy, False, False, 0)

        err = str(status.get("error") or "")
        if err:
            err_lbl = label(err, ("fm-danger", "fm-sub"))
            err_lbl.set_line_wrap(True)
            err_lbl.set_line_wrap_mode(2)
            self.outer.pack_start(err_lbl, False, False, 0)


# ------------------------------------------------------------------ volume
class VolumePanel(PopoverBase):
    name = "volume"
    default_width = 256

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.title_lbl = label("Volume: --%", ("fm-title",))
        self.outer.pack_start(self.title_lbl, False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.pack_start(make_button("volume_muted", 14, ("fm-icon-btn",),
                                   lambda: self.app.control_action("vol-mute"), "Mute", label=None), False, False, 0)
        row.pack_start(make_button("remove", 14, ("fm-icon-btn",),
                                   lambda: self.app.control_action("vol-down"), "Volume down"), False, False, 0)
        track, fill, self._set_frac = make_progress(110, 5)
        row.pack_start(track, True, True, 0)
        row.pack_start(make_button("add", 14, ("fm-icon-btn",),
                                   lambda: self.app.control_action("vol-up"), "Volume up"), False, False, 0)
        self.outer.pack_start(row, False, False, 0)
        self.app.refresh_control()

    def on_controls(self, ctrl):
        if not ctrl:
            return
        vol = int(ctrl.get("volume") or 0)
        muted = bool(ctrl.get("muted"))
        self.title_lbl.set_text(f"Volume: {vol}%{' (muted)' if muted else ''}")
        self._set_frac(vol / 100.0)


class BrightnessPanel(PopoverBase):
    name = "brightness"
    default_width = 236

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.title_lbl = label("Brightness: --%", ("fm-title",))
        self.outer.pack_start(self.title_lbl, False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.pack_start(make_button("remove", 14, ("fm-icon-btn",),
                                   lambda: self.app.control_action("bright-down"), "Dim"), False, False, 0)
        track, fill, self._set_frac = make_progress(110, 5)
        row.pack_start(track, True, True, 0)
        row.pack_start(make_button("add", 14, ("fm-icon-btn",),
                                   lambda: self.app.control_action("bright-up"), "Brighter"), False, False, 0)
        self.outer.pack_start(row, False, False, 0)
        self.app.refresh_control()

    def on_controls(self, ctrl):
        if not ctrl:
            return
        br = int(ctrl.get("brightness") or 0)
        self.title_lbl.set_text(f"Brightness: {br}%")
        self._set_frac(br / 100.0)


# -------------------------------------------------------------------- wifi
class WifiPanel(PopoverBase):
    name = "wifi"
    default_width = 264

    def __init__(self, app, at=None):
        super().__init__(app, at)
        hdr, _ = self.header("Wi-Fi Networks", [
            ("refresh", self.refresh_list, "Rescan"),
        ])
        self.outer.pack_start(hdr, False, False, 0)
        self.toggle_btn = item_button("Turn Wi-Fi Off", self._toggle)
        self.outer.pack_start(self.toggle_btn, False, False, 0)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sw, self.list_box = self.scroll_box(280)
        self.outer.pack_start(sw, False, False, 0)
        self.refresh_list()

    def _toggle(self):
        self.app.control_action("wifi-toggle")
        GLib.timeout_add(1500, lambda: (self.refresh_list(), False)[1])

    def refresh_list(self):
        clear_container(self.list_box)
        self.list_box.pack_start(label("Scanning...", ("fm-sub",)), False, False, 0)
        self.list_box.show_all()
        self.app.fetch_wifi(self._render)

    def _render(self, d):
        if self._closed:
            return
        clear_container(self.list_box)
        if not d:
            self.list_box.pack_start(label("Wi-Fi status unavailable", ("fm-sub",)), False, False, 0)
        else:
            wifi = bool(d.get("wifi"))
            self._set_toggle_label("Turn Wi-Fi Off" if wifi else "Turn Wi-Fi On")
            if not wifi:
                self.list_box.pack_start(label("Wi-Fi is turned off", ("fm-sub",)), False, False, 0)
            else:
                nets = d.get("networks") or []
                if not nets:
                    self.list_box.pack_start(label("No networks found", ("fm-sub",)), False, False, 0)
                for net in nets:
                    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    row.pack_start(icon_image("select" if net.get("in_use") else "wifi", 14), False, False, 0)
                    ssid_lbl = label(net.get("ssid") or "", xalign=0.0)
                    ssid_lbl.set_hexpand(True)
                    try:
                        ssid_lbl.set_ellipsize(3)
                    except Exception:
                        pass
                    row.pack_start(ssid_lbl, True, True, 0)
                    row.pack_start(label(f"{net.get('signal', '')}%", ("fm-sub",)), False, False, 0)
                    btn = Gtk.Button()
                    add_class(btn, "fm-item")
                    btn.set_relief(Gtk.ReliefStyle.NONE)
                    btn.add(row)
                    ssid = net.get("ssid") or ""
                    btn.connect("clicked", lambda _b, s=ssid: self._connect(s))
                    self.list_box.pack_start(btn, False, False, 0)
        self.list_box.show_all()

    def _set_toggle_label(self, text):
        child = self.toggle_btn.get_child()
        if child:
            for c in child.get_children():
                if isinstance(c, Gtk.Label):
                    c.set_text(text)

    def _connect(self, ssid):
        self.app.close_panel()
        self.app.control_action("wifi-connect", ssid)

    def on_controls(self, ctrl):
        if ctrl:
            self._set_toggle_label("Turn Wi-Fi Off" if ctrl.get("wifi") else "Turn Wi-Fi On")


# ------------------------------------------------------------------- power
class PowerPanel(PopoverBase):
    name = "power"
    default_width = 184

    def __init__(self, app, at=None):
        super().__init__(app, at)
        items = [
            ("lock", "Lock Screen", "lock", False),
            ("logout", "Log Out", "logout", False),
            ("suspend", "Suspend", "suspend", False),
            ("reboot", "Restart", "restart", False),
            ("poweroff", "Power Off", "power", True),
        ]
        for action, text, icon, danger in items:
            self.outer.pack_start(item_button(text, (lambda a=action: self._run(a)), icon_names=icon, danger=danger),
                                  False, False, 0)

    def _run(self, action):
        self.close()
        self.app.power_action(action)


# ------------------------------------------------------------------- theme
class ThemePanel(PopoverBase):
    name = "theme"
    default_width = 220

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.outer.pack_start(self.list_box, False, False, 0)
        self.render()

    def render(self):
        clear_container(self.list_box)
        self.list_box.pack_start(label("COLOR SCHEME", ("fm-sec-header",)), False, False, 0)
        cur = self.app.cfg.get("theme") or "vaverui"
        for key, preset in THEME_PRESETS.items():
            active = key == cur
            text = f"{'✓' if active else '  '} {preset.get('label', key)}"
            self.list_box.pack_start(item_button(text, (lambda k=key: self._pick(k))), False, False, 0)
        tc = self.app.cfg.get("theme_colors") if isinstance(self.app.cfg.get("theme_colors"), dict) else {}
        if tc.get("accent"):
            self.list_box.pack_start(
                item_button(f"Reset accent ({tc.get('accent')})", self._reset_accent), False, False, 0)
        self.list_box.show_all()

    def _pick(self, key):
        self.app.set_theme(key)
        self.render()

    def _reset_accent(self):
        self.app.reset_accent()
        self.render()


# ----------------------------------------------------------------- widgets
class WidgetsPanel(PopoverBase):
    name = "widgets"
    default_width = 232

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        sw, self.list_box = self.scroll_box(590)
        self.outer.pack_start(sw, False, False, 0)
        self.render()

    def render(self):
        clear_container(self.list_box)
        self.list_box.pack_start(label("WIDGETS", ("fm-sec-header",)), False, False, 0)
        for key, text in WIDGET_DEFS:
            on = self.app.widget_on(key)
            self.list_box.pack_start(
                item_button(f"{'✓' if on else '  '} {text}", (lambda k=key: self._toggle(k))),
                False, False, 0)
        self.list_box.pack_start(item_button("Enable all", self._enable_all), False, False, 0)
        self.list_box.pack_start(item_button("Refresh all widgets", self._refresh_all), False, False, 0)
        self.list_box.pack_start(label("PRESETS", ("fm-sec-header",)), False, False, 0)
        for pkey, preset in LAYOUT_PRESETS.items():
            self.list_box.pack_start(
                item_button(preset.get("label", pkey), (lambda k=pkey: self._preset(k))),
                False, False, 0)
        self.list_box.show_all()

    def _toggle(self, key):
        self.app.toggle_widget(key)
        self.render()

    def _enable_all(self):
        self.app.set_widgets({k: True for k, _ in WIDGET_DEFS}, moss_enabled=True)
        self.render()

    def _refresh_all(self):
        self.close()
        self.app.refresh_all()

    def _preset(self, pkey):
        self.app.apply_layout_preset(pkey)
        self.render()


# ------------------------------------------------------------------ docker
class DockerPanel(PopoverBase):
    name = "docker"
    default_width = 344

    def __init__(self, app, at=None):
        super().__init__(app, at)
        hdr, self.hdr_lbl = self.header("DOCKER • CONTAINERS", [
            ("refresh", self.refresh, "Refresh"),
        ])
        self.outer.pack_start(hdr, False, False, 0)
        self.summary_lbl = label("Checking Docker...", ("fm-sub",))
        self.outer.pack_start(self.summary_lbl, False, False, 0)
        sw, self.list_box = self.scroll_box(290)
        self.outer.pack_start(sw, False, False, 0)
        self.refresh()

    def refresh(self):
        self.summary_lbl.set_text("Checking Docker...")
        self.app.fetch_docker(self.render)

    def render(self, d):
        if self._closed:
            return
        clear_container(self.list_box)
        if not d or not d.get("available"):
            self.hdr_lbl.set_text("DOCKER • CONTAINERS")
            self.summary_lbl.set_text((d or {}).get("reason") or "Docker unavailable")
            self.list_box.show_all()
            return
        running, total = d.get("running", 0), d.get("total", 0)
        self.hdr_lbl.set_text(f"DOCKER • {running}/{total} RUNNING")
        self.summary_lbl.set_text(f"{running} running / {total} total")
        for c in d.get("containers") or []:
            is_up = c.get("state") == "running"
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            add_class(row, "fm-card")
            dot = make_status_dot(is_up)
            row.pack_start(dot, False, False, 0)
            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            info.set_hexpand(True)
            name_lbl = label(c.get("name") or "", ("fm-title",))
            try:
                name_lbl.set_ellipsize(3)
            except Exception:
                pass
            info.pack_start(name_lbl, False, False, 0)
            st_lbl = label(c.get("status") or "", ("fm-sub",))
            try:
                st_lbl.set_ellipsize(3)
            except Exception:
                pass
            info.pack_start(st_lbl, False, False, 0)
            row.pack_start(info, True, True, 0)
            cname = c.get("name") or ""
            row.pack_start(make_button("stop" if is_up else "play", 14, ("fm-icon-btn",),
                                       (lambda n=cname, up=is_up: self._act("stop" if up else "start", n)),
                                       "Stop" if is_up else "Start"), False, False, 0)
            row.pack_start(make_button("refresh", 14, ("fm-icon-btn",),
                                       (lambda n=cname: self._act("restart", n)), "Restart"), False, False, 0)
            self.list_box.pack_start(row, False, False, 0)
        self.list_box.show_all()

    def _act(self, action, name):
        self.summary_lbl.set_text(f"{action.capitalize()} {name}...")
        self.app.docker_action(action, name, self.render)


# --------------------------------------------------------------- smart home
class SmartHomePanel(PopoverBase):
    name = "smarthome"
    default_width = 384
    wants_keyboard = False

    def __init__(self, app, at=None):
        super().__init__(app, at)
        hdr, _ = self.header("SMART HOME HUB", [
            ("refresh", self.refresh, "Refresh"),
            ("link", self._open_ha, "Open Home Assistant"),
        ])
        self.outer.pack_start(hdr, False, False, 0)
        self.status_lbl = label("Checking Smart Home...", ("fm-sub",), wrap=True)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.alexa_entry = Gtk.Entry()
        add_class(self.alexa_entry, "fm-entry")
        self.alexa_entry.set_placeholder_text("Announce on Echo Dot (Enter)...")
        self.alexa_entry.connect("activate", self._on_alexa)
        self.alexa_entry.set_no_show_all(True)
        self.outer.pack_start(self.status_lbl, False, False, 0)
        self.outer.pack_start(self.list_box, False, False, 0)
        self.outer.pack_start(self.alexa_entry, False, False, 0)
        self._tv_remote_open = False
        self.refresh()

    def _open_ha(self):
        url = self.app.cfg.get("ha_url") or "http://localhost:8123"
        self.app.open_url(url)

    def refresh(self):
        self.status_lbl.set_text("Checking Smart Home...")
        self.app.fetch_smarthome(self.render)

    def _on_alexa(self, entry):
        msg = entry.get_text().strip()
        if not msg:
            return
        entry.set_text("")
        self.app.smarthome_action("alexa_tts", msg)

    def _card(self, title, sub, is_on, buttons):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        add_class(card, "fm-card")
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.pack_start(make_status_dot(bool(is_on)), False, False, 0)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_hexpand(True)
        t = label(title, ("fm-title",))
        try:
            t.set_ellipsize(3)
        except Exception:
            pass
        s = label(sub, ("fm-sub",))
        try:
            s.set_ellipsize(3)
        except Exception:
            pass
        info.pack_start(t, False, False, 0)
        info.pack_start(s, False, False, 0)
        top.pack_start(info, True, True, 0)
        for b in buttons:
            top.pack_end(b, False, False, 0)
        card.pack_start(top, False, False, 0)
        return card

    def _act_btn(self, icon, action, arg, cb=None):
        return make_button(icon, 14, ("fm-icon-btn",),
                           lambda: self.app.smarthome_action(action, arg, cb or self.render),
                           arg or action)

    def _copy(self, text):
        try:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text or "", -1)
        except Exception:
            pass
        self.status_lbl.set_text(f"Copied {text}")

    def render(self, d):
        if self._closed:
            return
        clear_container(self.list_box)
        self.alexa_entry.hide()
        if not d:
            self.status_lbl.set_text("Smart Home unavailable")
            self.list_box.show_all()
            return

        router = d.get("router")
        if router:
            lat = f" • {router.get('latency_ms')} ms" if router.get("latency_ms") is not None else ""
            rsub = f"{router.get('ip')} • {'Online' if router.get('online') else 'Offline'}{lat}"
            ip = router.get("ip") or "192.168.31.1"
            url = router.get("url") or f"https://{ip}/"
            card = self._card("Jio AirFiber", rsub, bool(router.get("online")), [
                make_button("link", 14, ("fm-icon-btn",), (lambda u=url: self.app.open_url(u)), "Open router"),
                make_button("copy", 14, ("fm-icon-btn",), (lambda t=ip: self._copy(t)), "Copy IP"),
                make_button("refresh", 14, ("fm-icon-btn",), self.refresh, "Refresh"),
            ])
            self.list_box.pack_start(card, False, False, 0)

        bt = d.get("bluetooth")
        if bt:
            vol = bt.get("volume")
            vol_str = "" if vol is None else f" • {'Muted' if bt.get('muted') else str(vol) + '%'}"
            if bt.get("connected"):
                bsub = f"Connected{' • Default Output' if bt.get('is_default_sink') else ' • Not Default'}{vol_str}"
            else:
                bsub = "Disconnected"
            btns = [
                make_button("bt" if bt.get("connected") else "bt_off", 14, ("fm-icon-btn",),
                            lambda: self.app.smarthome_action("bt_cmd", "toggle", self.render), "Toggle speaker"),
            ]
            if bt.get("connected"):
                if not bt.get("is_default_sink"):
                    btns.append(make_button("speakers", 14, ("fm-icon-btn",),
                                            lambda: self.app.smarthome_action("bt_cmd", "set_output", self.render),
                                            "Set as default output"))
                btns.append(make_button("remove", 14, ("fm-icon-btn",),
                                        lambda: self.app.smarthome_action("bt_cmd", "vol_down", self.render), "Volume down"))
                btns.append(make_button("add", 14, ("fm-icon-btn",),
                                        lambda: self.app.smarthome_action("bt_cmd", "vol_up", self.render), "Volume up"))
                btns.append(make_button("volume_high" if bt.get("muted") else "volume_muted", 14, ("fm-icon-btn",),
                                        lambda: self.app.smarthome_action("bt_cmd", "mute", self.render), "Mute"))
            card = self._card(bt.get("name") or "Bluetooth Speaker", bsub, bool(bt.get("connected")), btns)
            self.list_box.pack_start(card, False, False, 0)

        tv = d.get("tv")
        if tv:
            tv_on = str(tv.get("state") or "").lower() in ("on", "playing", "idle", "paused")
            parts = [str(tv.get("state") or "unknown")]
            if tv.get("app"):
                parts.append(str(tv.get("app")))
            if tv.get("volume") is not None:
                parts.append("Muted" if tv.get("muted") else f"Vol {tv.get('volume')}%")
            tbtns = [
                make_button("pause" if tv.get("state") == "playing" else "play", 14, ("fm-icon-btn",),
                            lambda: self.app.smarthome_action("tv_cmd", "play_pause", self.render), "Play/Pause"),
                make_button("remove", 14, ("fm-icon-btn",),
                            lambda: self.app.smarthome_action("tv_cmd", "vol_down", self.render), "Volume down"),
                make_button("add", 14, ("fm-icon-btn",),
                            lambda: self.app.smarthome_action("tv_cmd", "vol_up", self.render), "Volume up"),
                make_button("pan_up" if self._tv_remote_open else "pan_down", 14, ("fm-icon-btn",),
                            self._toggle_tv_remote, "Remote"),
                make_button("power", 14, ("fm-icon-btn",),
                            lambda: self.app.smarthome_action("tv_cmd", "power", self.render), "Power"),
            ]
            card = self._card(tv.get("name") or "Family Room TV", " • ".join(parts), tv_on, tbtns)
            if self._tv_remote_open:
                dpad = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
                dpad.set_halign(Gtk.Align.CENTER)
                keys = [
                    ("prev", "left"), ("up", "up"), ("ok", "ok"), ("down", "down"), ("next", "right"),
                    ("back", "back"), ("home", "home"), ("volume_muted", "mute"),
                ]
                for icon, cmd in keys:
                    dpad.pack_start(make_button(icon, 13, ("fm-icon-btn",),
                                                (lambda c=cmd: self.app.smarthome_action("tv_cmd", c, self.render)),
                                                cmd), False, False, 0)
                card.pack_start(dpad, False, False, 0)
            self.list_box.pack_start(card, False, False, 0)

        mt = d.get("matter")
        if mt:
            fabrics = ", ".join(mt.get("fabrics") or []) if mt.get("fabrics") else ("Alexa" if mt.get("commissioned") else "Not paired")
            msub = (f"{fabrics} • {mt.get('devices', 0)} devices • {mt.get('status', 'unknown')}"
                    if mt.get("reachable") else "Matter Hub offline")
            url = mt.get("url") or "http://localhost:8482"
            card = self._card(f"Alexa Matter ({mt.get('name', 'Matter Bridge')})", msub,
                              bool(mt.get("reachable") and mt.get("commissioned")), [
                                  make_button("link", 14, ("fm-icon-btn",), (lambda u=url: self.app.open_url(u)), "Open Matter Hub"),
                                  make_button("refresh", 14, ("fm-icon-btn",), self.refresh, "Refresh"),
                              ])
            self.list_box.pack_start(card, False, False, 0)

        if not d.get("reachable"):
            self.status_lbl.set_text(d.get("reason") or "Home Assistant offline")
            self.list_box.show_all()
            return
        if not d.get("auth"):
            self.status_lbl.set_text(d.get("reason") or "Add ha_token in config.json")
            open_btn = item_button("Open Home Assistant (localhost:8123)",
                                   lambda: self.app.open_url(self.app.cfg.get("ha_url") or "http://localhost:8123"))
            self.list_box.pack_start(open_btn, False, False, 0)
            self.list_box.show_all()
            return

        if d.get("has_alexa"):
            self.alexa_entry.show()
        count = ((1 if router else 0) + (1 if bt else 0) + (1 if tv else 0)
                 + len(d.get("entities") or []))
        self.status_lbl.set_text(f"Home Assistant • {count} devices")
        for ent in d.get("entities") or []:
            state = str(ent.get("state") or "").lower()
            is_on = state in ("on", "playing", "home", "idle")
            icon = "play" if ent.get("domain") == "media_player" else "power"
            card = self._card(ent.get("name") or ent.get("id") or "", f"{ent.get('domain')} • {ent.get('state')}",
                              is_on, [
                                  make_button(icon, 14, ("fm-icon-btn",),
                                              (lambda eid=ent.get("id"): self.app.smarthome_action("toggle", eid, self.render)),
                                              "Toggle"),
                              ])
            self.list_box.pack_start(card, False, False, 0)
        self.list_box.show_all()

    def _toggle_tv_remote(self):
        self._tv_remote_open = not self._tv_remote_open
        self.app.fetch_smarthome(self.render)


# -------------------------------------------------------------------- moss
class MossPanel(PopoverBase):
    name = "moss"
    default_width = 224
    anchor_mode = "cursor"

    def __init__(self, app, at=None):
        super().__init__(app, at)
        name = app.moss_cfg.get("name") or "Moss"
        mem = app.moss_state.get("memory") or {}
        self.outer.pack_start(
            label(f"{name} • ♥ {mem.get('loves', 0) or 0} • 🫐 {mem.get('berries', 0) or 0}", ("fm-sec-header",)),
            False, False, 0)
        docked = app.moss_docked
        lock_on = app.cfg.get("moss_keep_running_on_lock") is True
        items = [
            (f"Ask {name} how he feels", lambda: self._ask("user asked how you feel right now")),
            ("Summarize my day", lambda: self._ask("give a brief friendly daily summary of my weather, agenda, and todos")),
            ("Walk around", lambda: self._moss("walk")),
            ("Run around", lambda: self._moss("run")),
            ("Hop to random spot", lambda: self._moss("hop")),
            ("Dance!", lambda: self._moss("dance")),
            ("Do a flip!", lambda: self._moss("flip")),
            (f"Give {name} a berry", lambda: self._moss("berry")),
            ("Play peekaboo", lambda: self._moss("peekaboo")),
            ("Take a nap", lambda: self._moss("nap")),
            ("Return to chat" if not docked else "Free roam desktop",
             lambda: self._moss("return" if not docked else "roam")),
            ("✓ Run on lock screen" if lock_on else "Run on lock screen", lambda: self._moss("lock")),
            (f"Disable {name}", lambda: self._moss("disable", danger=True)),
        ]
        for text, fn in items:
            danger = text.startswith("Disable ")
            self.outer.pack_start(item_button(text, fn, danger=danger), False, False, 0)

    def _ask(self, prompt):
        self.close()
        self.app.moss_ask(prompt)

    def _moss(self, action, danger=False):
        self.close()
        self.app.moss_action(action)


# ---------------------------------------------------------------------- ai
class AiPanel(PopoverBase):
    name = "ai"
    default_width = 500
    wants_keyboard = True

    def __init__(self, app, at=None):
        super().__init__(app, at)
        self.set_size_request(self.default_width, -1)
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        title = label("AI ASSISTANT • FREELLM", ("fm-sec-header",))
        title.set_hexpand(True)
        hdr.pack_start(title, True, True, 0)
        self.speak_icon = icon_image("volume_high", 13)
        self.speak_btn = Gtk.Button()
        add_class(self.speak_btn, "fm-icon-btn")
        self.speak_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.speak_btn.add(self.speak_icon)
        self.speak_btn.set_tooltip_text("Speak replies")
        self.speak_btn.connect("clicked", self._toggle_speak)
        hdr.pack_end(make_button("minimize", 13, ("fm-icon-btn",), self.close, "Collapse"), False, False, 0)
        hdr.pack_end(make_button("clear", 13, ("fm-icon-btn",), self._clear, "Clear history"), False, False, 0)
        hdr.pack_end(make_button("copy", 13, ("fm-icon-btn",), self._copy, "Copy reply"), False, False, 0)
        hdr.pack_end(make_button("play", 13, ("fm-icon-btn",), self._replay, "Replay voice"), False, False, 0)
        hdr.pack_end(self.speak_btn, False, False, 0)
        self.outer.pack_start(hdr, False, False, 0)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        add_class(self.scroll, "fm-scroll")
        self.scroll.set_size_request(-1, 180)
        self.msg_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.scroll.add(self.msg_box)
        self.outer.pack_start(self.scroll, True, True, 0)

        self.status_lbl = label("", ("fm-ai-status",), wrap=True)
        self.outer.pack_start(self.status_lbl, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.mic_btn = make_button("ai", 14, ("fm-icon-btn",), self._mic, "Voice input")
        row.pack_start(self.mic_btn, False, False, 0)
        self.entry = Gtk.Entry()
        add_class(self.entry, "fm-ai-entry")
        self.entry.set_placeholder_text("Ask FreeLLM...")
        self.entry.set_hexpand(True)
        self.entry.connect("activate", self._send)
        self.entry.connect("changed", self._on_changed)
        self.entry.connect("key-press-event", self._on_entry_key)
        row.pack_start(self.entry, True, True, 0)
        self.cancel_btn = make_button("cancel", 14, ("fm-icon-btn",), self._cancel, "Cancel request")
        self.cancel_btn.set_no_show_all(True)
        row.pack_start(self.cancel_btn, False, False, 0)
        self.send_btn = make_button("next", 14, ("fm-icon-btn",), self._send, "Send")
        row.pack_start(self.send_btn, False, False, 0)
        self.outer.pack_start(row, False, False, 0)

        self._render_history()
        self._sync_state()
        GLib.idle_add(self._grab_entry)

    def _grab_entry(self):
        if not self._closed:
            try:
                self.entry.grab_focus()
            except Exception:
                pass
        return False

    def on_escape(self):
        if self.app.ai.get("busy"):
            self._cancel()
            return True
        return False

    def _render_history(self):
        clear_container(self.msg_box)
        hist = self.app.ai.get("history") or []
        if not hist:
            self.status_lbl.set_text("Ask FreeLLM anything or tap the mic...")
        else:
            if not self.app.ai.get("busy"):
                self.status_lbl.set_text("")
            for msg in hist:
                self._append_bubble(msg.get("role") or "assistant", msg.get("content") or "")
        self.msg_box.show_all()
        GLib.idle_add(self._scroll_bottom)

    def _scroll_bottom(self):
        try:
            adj = self.scroll.get_vadjustment()
            if adj:
                adj.set_value(adj.get_upper())
        except Exception:
            pass
        return False

    def _append_bubble(self, role, text):
        if role != "user" and text:
            self.app.ai["last_reply"] = text
        prefix = "You: " if role == "user" else "AI: "
        lbl = label(f"{prefix}{text}", ("fm-msg-user" if role == "user" else "fm-msg-bot",), wrap=True)
        lbl.set_max_width_chars(58)
        lbl.set_halign(Gtk.Align.START if role != "user" else Gtk.Align.END)
        self.msg_box.pack_start(lbl, False, False, 0)
        lbl.show()
        GLib.idle_add(self._scroll_bottom)

    def on_ai_updated(self):
        if self._closed:
            return
        self._render_history()
        self._sync_state()

    def _sync_state(self):
        ai = self.app.ai
        busy = bool(ai.get("busy"))
        self.status_lbl.set_text(ai.get("status") or "")
        if busy:
            self.cancel_btn.show()
            add_class(self.mic_btn, "fm-ai-mic-active")
        else:
            self.cancel_btn.hide()
            from .gtk_util import remove_class
            remove_class(self.mic_btn, "fm-ai-mic-active")
        from .gtk_util import set_icon
        set_icon(self.speak_icon, "volume_high" if ai.get("speak", True) else "volume_muted", 13)

    def _toggle_speak(self):
        self.app.ai["speak"] = not self.app.ai.get("speak", True)
        self._sync_state()

    def _replay(self):
        self.app.ai["status"] = "Replaying voice..."
        self._sync_state()
        self.app.ai_replay(lambda d: self._after_replay(d))

    def _after_replay(self, d):
        if self._closed:
            return
        self.app.ai["status"] = "" if (d and d.get("ok")) else ((d or {}).get("error") or "Replay failed")
        self._sync_state()

    def _copy(self):
        reply = self.app.ai.get("last_reply") or ""
        if not reply:
            return
        try:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(reply, -1)
        except Exception:
            pass
        self.status_lbl.set_text("Copied reply to clipboard")

    def _clear(self):
        self.app.ai_clear(lambda d: self._on_cleared(d))

    def _on_cleared(self, _d):
        if self._closed:
            return
        self.app.ai["history"] = []
        self.app.ai["last_reply"] = ""
        self.app.ai["status"] = "Ask FreeLLM anything or tap the mic..."
        self._render_history()
        self._sync_state()

    def _mic(self):
        if self.app.ai.get("busy"):
            return
        self.app.ai_request("mic-auto", "")

    def _send(self, *_a):
        if self.app.ai.get("busy"):
            return
        txt = self.entry.get_text().strip()
        if not txt:
            return
        self.entry.set_text("")
        self._append_bubble("user", txt)
        self.app.ai_request("chat", txt)

    def _cancel(self):
        self.app.ai_cancel()

    def _on_changed(self, entry):
        if entry.get_text() and not self.app.ai.get("busy"):
            self.app.on_ai_typing()

    def _on_entry_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.app.ai.get("busy"):
                self._cancel()
                return True
            self.close()
            return True
        return False


# ------------------------------------------------------------ add-item input
class InputPanel(PopoverBase):
    name = "input"
    default_width = 380
    wants_keyboard = True
    anchor_mode = "center"

    TITLES = {"todo": "ADD TASK", "note": "ADD NOTE", "agenda": "ADD AGENDA EVENT"}
    HINTS = {
        "todo": "What needs doing?",
        "note": "Write a quick note...",
        "agenda": "e.g. 14:30 Design review",
    }

    def __init__(self, app, kind="todo", at=None):
        super().__init__(app, at)
        self.kind = kind
        self.outer.pack_start(label(self.TITLES.get(kind, "ADD"), ("fm-sec-header",)), False, False, 0)
        self.entry = Gtk.Entry()
        add_class(self.entry, "fm-entry")
        self.entry.set_placeholder_text(self.HINTS.get(kind, ""))
        self.entry.connect("activate", self._submit)
        self.outer.pack_start(self.entry, False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        cancel = make_button(None, 13, ("fm-item",), self.close, label="Cancel")
        cancel.set_can_focus(False)
        row.pack_end(cancel, False, False, 0)
        add = make_button(None, 13, ("fm-item",), lambda: self._submit(None), label="Add")
        row.pack_end(add, False, False, 0)
        self.outer.pack_start(row, False, False, 0)
        GLib.idle_add(self._grab_entry)

    def _grab_entry(self):
        if not self._closed:
            try:
                self.entry.grab_focus()
            except Exception:
                pass
        return False

    def _submit(self, _entry):
        text = self.entry.get_text().strip()
        if not text:
            return
        kind = self.kind
        self.close()
        self.app.submit_input(kind, text)


# ------------------------------------------------------------- start menu
_APP_ICON_CACHE = {}


def _resolve_icon_file(icon):
    """Find an icon file for an absolute or relative path icon name."""
    raw = str(icon or "").strip()
    if not raw:
        return None
    expanded = os.path.expanduser(raw)
    candidates = [expanded]
    base_candidates = [expanded]
    for base in ("/usr/share/pixmaps", "/usr/local/share/pixmaps"):
        base_candidates.append(os.path.join(base, os.path.basename(expanded)))
    if not os.path.splitext(expanded)[1]:
        for ext in (".png", ".svg", ".xpm"):
            for base in base_candidates:
                candidates.append(base + ext)
    for cand in candidates:
        try:
            if os.path.isfile(cand):
                return cand
        except Exception:
            continue
    return None


def _load_app_icon_pixbuf(icon, size):
    icon = str(icon or "").strip()
    size = max(8, int(size))
    key = (icon, size)
    if key in _APP_ICON_CACHE:
        return _APP_ICON_CACHE[key]
    pix = None
    try:
        theme = Gtk.IconTheme.get_default()
    except Exception:
        theme = None

    if icon:
        icon_file = _resolve_icon_file(icon)
        if icon_file:
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file_at_size(icon_file, size, size)
            except Exception:
                pix = None
        if pix is None and theme is not None:
            names = [icon]
            if os.path.splitext(icon)[1].lower() in (".png", ".svg", ".xpm"):
                names.append(os.path.splitext(icon)[0])
            for name in names:
                try:
                    info = theme.lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
                    if info is None:
                        continue
                    loaded = info.load_icon()
                    if loaded is None:
                        continue
                    if loaded.get_width() != size or loaded.get_height() != size:
                        loaded = loaded.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
                    pix = loaded
                    break
                except Exception:
                    continue
    if pix is None and theme is not None:
        for fallback in ("application-x-executable", "application-x-executable-symbolic",
                         "system-run", "system-run-symbolic"):
            try:
                info = theme.lookup_icon(fallback, size, Gtk.IconLookupFlags.FORCE_SIZE)
                if info is None:
                    continue
                loaded = info.load_icon()
                if loaded is None:
                    continue
                if loaded.get_width() != size or loaded.get_height() != size:
                    loaded = loaded.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
                pix = loaded
                break
            except Exception:
                continue
    _APP_ICON_CACHE[key] = pix
    return pix


def _app_icon_image(icon, size):
    pix = _load_app_icon_pixbuf(icon, size)
    if pix is not None:
        img = Gtk.Image.new_from_pixbuf(pix)
    else:
        img = icon_image(["application-x-executable-symbolic", "application-x-executable"], size)
    try:
        img.set_pixel_size(int(size))
    except Exception:
        pass
    return img


class StartMenuPanel(PopoverBase):
    """Windows-style Start menu anchored above the paper dock.

    Search box + pinned tile grid + all-apps list + footer (preferences and
    power).  Search filters live, Up/Down move the selection and Enter launches
    the selected app.  Entries come from XDG .desktop files (see appmenu.py).
    """

    name = "apps"
    default_width = 600
    wants_keyboard = True
    anchor_mode = "rail"
    COLUMNS = 6
    PIN_LIMIT = 12

    def __init__(self, app, at=None):
        scale = float(getattr(app, "ui_scale", 1.0) or 1.0)
        self._scale = max(0.80, min(1.35, scale))
        self.default_width = int(round(600 * self._scale))
        super().__init__(app, at)
        self._entries = []
        self._pinned = []
        self._visible = []
        self._rows = {}
        self._selected = 0
        self._query = ""
        self._navigated = False
        self._launching = False
        self.set_title("VaverUI Start")
        self._build_ui()
        self.refresh()
        GLib.idle_add(self._grab_entry)

    def _s(self, value):
        return max(1, int(round(float(value) * self._scale)))

    # ------------------------------------------------------------- building
    def _build_ui(self):
        self.outer.set_spacing(self._s(8))

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(8))
        title = label("START", ("fm-start-title",))
        sub = label("VaverUI app menu", ("fm-start-sub",))
        sub.set_valign(Gtk.Align.END)
        self.count_lbl = label("", ("fm-start-count",), xalign=1.0)
        self.count_lbl.set_halign(Gtk.Align.END)
        self.count_lbl.set_valign(Gtk.Align.END)
        hdr.pack_start(title, False, False, 0)
        hdr.pack_start(sub, False, False, 0)
        hdr.pack_end(self.count_lbl, False, False, 0)
        self.outer.pack_start(hdr, False, False, 0)

        # GtkEntry hides its native placeholder while focused, so draw a
        # paper-style hint over the entry instead (stays visible until typed).
        self.search_area = Gtk.Overlay()
        self.entry = Gtk.Entry()
        add_class(self.entry, "fm-entry", "fm-start-search")
        self.entry.set_placeholder_text("")
        self.entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.PRIMARY,
            resolve_icon(["system-search-symbolic", "edit-find-symbolic", "system-search"]),
        )
        self.entry.set_icon_activatable(Gtk.EntryIconPosition.PRIMARY, False)
        self._clear_icon = resolve_icon(["edit-clear-symbolic", "edit-clear"])
        self.entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Clear search")
        self.entry.connect("icon-press", self._on_icon_press)
        self.entry.connect("changed", self._on_search_changed)
        self.entry.connect("activate", self._on_activate)
        self.entry.connect("key-press-event", self._on_entry_key)
        self._search_hint = label("Search apps...", ("fm-start-search-hint",))
        self._search_hint.set_halign(Gtk.Align.START)
        self._search_hint.set_valign(Gtk.Align.CENTER)
        self._search_hint.set_margin_start(self._s(36))
        self.search_area.add(self.entry)
        self.search_area.add_overlay(self._search_hint)
        try:
            self.search_area.set_overlay_pass_through(self._search_hint, True)
        except Exception:
            pass
        self.outer.pack_start(self.search_area, False, False, 0)

        self.sw = Gtk.ScrolledWindow()
        self.sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sw.set_shadow_type(Gtk.ShadowType.NONE)
        add_class(self.sw, "fm-scroll", "fm-start-scroll")
        try:
            self.sw.set_overlay_scrolling(False)
        except Exception:
            pass
        mon_h = int(self.monitor.get("height", 1080) or 1080)
        rail_h = int(getattr(self.app, "rail_w", 54) or 54)
        max_body = mon_h - rail_h - self._s(180) - 30
        max_body = max(self._s(200), min(self._s(520), max_body))
        self.sw.set_max_content_height(max_body)
        self.sw.set_propagate_natural_height(True)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self._s(8))
        self.sw.add(self.content)
        self.outer.pack_start(self.sw, False, False, 0)

        # Pinned shortcuts grid
        self.pinned_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self._s(5))
        ph = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(6))
        ph.pack_start(label("PINNED", ("fm-sec-header", "fm-start-sec")), False, False, 0)
        self.pinned_hint = label("", ("fm-start-hint",), xalign=1.0)
        self.pinned_hint.set_halign(Gtk.Align.END)
        ph.pack_end(self.pinned_hint, False, False, 0)
        self.pinned_section.pack_start(ph, False, False, 0)
        self.pinned_grid = Gtk.Grid()
        self.pinned_grid.set_column_homogeneous(True)
        self.pinned_grid.set_hexpand(True)
        self.pinned_grid.set_column_spacing(self._s(2))
        self.pinned_grid.set_row_spacing(self._s(2))
        self.pinned_section.pack_start(self.pinned_grid, False, False, 0)
        self.content.pack_start(self.pinned_section, False, False, 0)

        self.divider = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        add_class(self.divider, "fm-start-divider")
        self.content.pack_start(self.divider, False, False, 0)

        # All apps / search results
        self.all_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self._s(4))
        ah = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(6))
        self.all_title = label("ALL APPS", ("fm-sec-header", "fm-start-sec"))
        self.all_count = label("", ("fm-start-hint",), xalign=1.0)
        self.all_count.set_halign(Gtk.Align.END)
        ah.pack_start(self.all_title, False, False, 0)
        ah.pack_end(self.all_count, False, False, 0)
        self.all_section.pack_start(ah, False, False, 0)
        self.all_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self._s(1))
        self.all_section.pack_start(self.all_box, False, False, 0)
        self.content.pack_start(self.all_section, False, False, 0)

        # Footer: user / preferences + power
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(6))
        add_class(footer, "fm-start-footer")
        try:
            user = (os.environ.get("USER") or getpass.getuser() or "user").strip()
        except Exception:
            user = "user"
        user = user or "user"
        avatar = Gtk.Label(label=user[:1].upper())
        add_class(avatar, "fm-start-avatar")
        avatar.set_valign(Gtk.Align.CENTER)
        avatar.set_halign(Gtk.Align.CENTER)
        u_labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        u_labels.set_valign(Gtk.Align.CENTER)
        u_labels.pack_start(label(user, ("fm-start-user-name",)), False, False, 0)
        u_labels.pack_start(label("Preferences", ("fm-start-user-sub",)), False, False, 0)
        u_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(8))
        u_box.pack_start(avatar, False, False, 0)
        u_box.pack_start(u_labels, True, True, 0)
        self.user_btn = Gtk.Button()
        self.user_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.user_btn.set_can_focus(False)
        add_class(self.user_btn, "fm-start-user")
        self.user_btn.add(u_box)
        self.user_btn.set_tooltip_text("Open VaverUI Preferences")
        self.user_btn.connect("clicked", lambda _b: self._open_prefs())
        footer.pack_start(self.user_btn, False, False, 0)
        footer.pack_start(Gtk.Box(), True, True, 0)
        self.power_btn = make_button("power", 15, ("fm-start-power",), self._open_power,
                                     "Power menu", label="Power")
        self.power_btn.set_valign(Gtk.Align.CENTER)
        footer.pack_end(self.power_btn, False, False, 0)
        self.outer.pack_start(footer, False, False, 0)

    def _make_tile(self, entry):
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.set_hexpand(True)
        add_class(btn, "fm-start-tile")
        btn.set_tooltip_text(entry.get("comment") or entry.get("generic") or entry.get("name") or "")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self._s(4))
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        ic = _app_icon_image(entry.get("icon"), self._s(34))
        ic.set_halign(Gtk.Align.CENTER)
        box.pack_start(ic, False, False, 0)
        lbl = Gtk.Label(label=str(entry.get("name") or ""))
        add_class(lbl, "fm-start-tile-name")
        lbl.set_justify(Gtk.Justification.CENTER)
        lbl.set_halign(Gtk.Align.CENTER)
        lbl.set_max_width_chars(11)
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_lines(2)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(lbl, False, False, 0)
        btn.add(box)
        btn.connect("clicked", lambda _b, e=entry: self._launch(e))
        return btn

    def _make_row(self, entry):
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        add_class(btn, "fm-start-app")
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=self._s(10))
        ic = _app_icon_image(entry.get("icon"), self._s(21))
        ic.set_valign(Gtk.Align.CENTER)
        box.pack_start(ic, False, False, 0)
        lbl = Gtk.Label(label=str(entry.get("name") or ""))
        add_class(lbl, "fm-start-app-name")
        lbl.set_xalign(0.0)
        lbl.set_hexpand(True)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(lbl, True, True, 0)
        desc = str(entry.get("generic") or "").strip()
        if desc:
            dl = Gtk.Label(label=desc)
            add_class(dl, "fm-start-app-gen")
            dl.set_xalign(1.0)
            dl.set_ellipsize(Pango.EllipsizeMode.END)
            dl.set_max_width_chars(26)
            dl.set_halign(Gtk.Align.END)
            box.pack_end(dl, False, False, 0)
        btn.add(box)
        btn.connect("clicked", lambda _b, e=entry: self._launch(e))
        return btn

    # ---------------------------------------------------------------- data
    def refresh(self):
        entries = appmenu.list_desktop_entries()
        self._entries = entries
        cfg = self.app.cfg if isinstance(self.app.cfg, dict) else {}
        specs = cfg.get("app_menu_pinned")
        if not isinstance(specs, list):
            specs = appmenu.DEFAULT_PINNED
        self._pinned = appmenu.resolve_pinned(entries, specs, limit=self.PIN_LIMIT)
        clear_container(self.pinned_grid)
        for idx, entry in enumerate(self._pinned):
            self.pinned_grid.attach(self._make_tile(entry),
                                    idx % self.COLUMNS, idx // self.COLUMNS, 1, 1)
        self.pinned_grid.show_all()
        self.pinned_hint.set_text(f"{len(self._pinned)} shortcuts")
        self.count_lbl.set_text(f"{len(entries)} apps")
        self._rows = {}
        self._apply_filter(self.entry.get_text() if hasattr(self, "entry") else "")

    def _apply_filter(self, query):
        self._query = str(query or "")
        text = self._query.strip()
        if text:
            self._visible = appmenu.search_entries(self._entries, text)
            self.all_title.set_text("RESULTS")
            self.all_count.set_text(f"{len(self._visible)} found")
        else:
            self._visible = list(self._entries)
            self.all_title.set_text("ALL APPS")
            self.all_count.set_text(f"{len(self._visible)} apps")

        for child in list(self.all_box.get_children()):
            self.all_box.remove(child)
        if not self._visible:
            msg = f"No apps found for “{text}”" if text else "No applications found"
            empty = label(msg, ("fm-start-empty",), wrap=True)
            empty.set_justify(Gtk.Justification.CENTER)
            self.all_box.pack_start(empty, False, False, 0)
        else:
            for entry in self._visible:
                key = entry.get("id") or entry.get("file")
                row = self._rows.get(key)
                if row is None:
                    row = self._make_row(entry)
                    self._rows[key] = row
                self.all_box.pack_start(row, False, False, 0)
        self.all_box.show_all()

        if text:
            self.pinned_section.hide()
            self.divider.hide()
        else:
            self.pinned_section.show()
            self.divider.show()
        self._selected = 0
        self._navigated = False
        self._update_selection()

    def _update_selection(self):
        for row in self._rows.values():
            try:
                remove_class(row, "fm-start-selected")
            except Exception:
                pass
        if not self._visible:
            return
        self._selected = max(0, min(self._selected, len(self._visible) - 1))
        show_selection = self._navigated or bool(self._query.strip())
        if not show_selection:
            return
        entry = self._visible[self._selected]
        row = self._rows.get(entry.get("id") or entry.get("file"))
        if row is not None:
            add_class(row, "fm-start-selected")
            GLib.idle_add(self._scroll_to_row, row)

    def _scroll_to_row(self, row):
        if self._closed:
            return False
        try:
            if not row.get_visible():
                return False
            ok, _x, y = row.translate_coordinates(self.content, 0, 0)
            if not ok:
                return False
            adj = self.sw.get_vadjustment()
            if adj is None:
                return False
            alloc = row.get_allocation()
            top = float(y)
            bottom = top + float(alloc.height)
            cur = float(adj.get_value())
            page = float(adj.get_page_size())
            margin = float(self._s(8))
            if top < cur + margin:
                adj.set_value(max(adj.get_lower(), top - margin))
            elif bottom > cur + page - margin:
                hi = max(adj.get_lower(), adj.get_upper() - page)
                adj.set_value(min(hi, bottom - page + margin))
        except Exception:
            pass
        return False

    # ------------------------------------------------------------- handlers
    def _grab_entry(self):
        if not self._closed:
            try:
                self.entry.grab_focus()
                self.present()
            except Exception:
                pass
        return False

    def _sync_clear_icon(self):
        has_text = bool(self.entry.get_text())
        try:
            self.entry.set_icon_from_icon_name(
                Gtk.EntryIconPosition.SECONDARY,
                self._clear_icon if has_text else None,
            )
        except Exception:
            pass
        try:
            self._search_hint.set_visible(not has_text)
        except Exception:
            pass

    def _on_icon_press(self, _entry, pos, _event):
        if pos == Gtk.EntryIconPosition.SECONDARY:
            self.entry.set_text("")
            try:
                self.entry.grab_focus()
            except Exception:
                pass

    def _on_search_changed(self, entry):
        if not self._closed:
            self._sync_clear_icon()
            self._apply_filter(entry.get_text())

    def _on_activate(self, _entry):
        self._launch_selected()

    def _on_entry_key(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            self._move_selection(1)
            return True
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            self._move_selection(-1)
            return True
        if event.keyval in (Gdk.KEY_Page_Down, Gdk.KEY_Page_Up):
            try:
                adj = self.sw.get_vadjustment()
                if adj is not None:
                    step = self._s(220)
                    delta = step if event.keyval == Gdk.KEY_Page_Down else -step
                    adj.set_value(adj.get_value() + delta)
            except Exception:
                pass
            return True
        return False

    def _move_selection(self, delta):
        if not self._visible:
            return
        if not (self._navigated or bool(self._query.strip())):
            self._navigated = True
            self._selected = 0 if delta > 0 else len(self._visible) - 1
        else:
            self._selected = (self._selected + delta) % len(self._visible)
        self._update_selection()

    def _launch_selected(self):
        if not self._visible:
            return
        idx = max(0, min(self._selected, len(self._visible) - 1))
        self._launch(self._visible[idx])

    def _launch(self, entry):
        if self._launching or self._closed:
            return
        self._launching = True
        name = str(entry.get("name") or "app")
        self.close()
        ok = False
        try:
            ok = appmenu.launch_desktop_entry(entry)
        except Exception:
            ok = False
        if not ok:
            try:
                self.app.show_toast(f"Could not launch {name}")
            except Exception:
                pass

    def _open_prefs(self):
        self.close()
        try:
            self.app.open_preferences()
        except Exception:
            pass

    def _open_power(self):
        try:
            self.app.open_panel("power")
        except Exception:
            pass


PANEL_CLASSES = {
    "apps": StartMenuPanel,
    "hub": HubPanel,
    "volume": VolumePanel,
    "brightness": BrightnessPanel,
    "wifi": WifiPanel,
    "power": PowerPanel,
    "theme": ThemePanel,
    "widgets": WidgetsPanel,
    "docker": DockerPanel,
    "smarthome": SmartHomePanel,
    "moss": MossPanel,
    "ai": AiPanel,
    "recorder": RecorderPanel,
}
