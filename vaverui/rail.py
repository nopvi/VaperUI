"""Paper bookmark bar for the VaverUI desktop (bottom dock, left or right edge).

GTK3 + gtk-layer-shell replacement for the GNOME Shell chrome rail in
``rail.js``: show-desktop, Hyprland workspaces, running window switcher,
handwritten OS label, compact date/time, AI mic, volume (click + scroll
popover), Wi-Fi popover, Bluetooth toggle, battery, preferences, control hub,
power menu and app drawer.

The default ``rail_position: "bottom"`` turns the rail into a horizontal
sketchbook dock spanning the bottom edge; ``left`` and ``right`` keep the
classic vertical bookmark strip.
"""

import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell, Pango, PangoCairo  # noqa: E402

from . import hyprland  # noqa: E402
from .gtk_util import add_class, icon_image, make_button, remove_class, set_icon  # noqa: E402
from .recorder import format_elapsed  # noqa: E402
from .themes import hex_to_rgb, normalize_rail_position  # noqa: E402

MONTHS_SHORT = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


class RailWindow(Gtk.Window):
    def __init__(self, app, monitor, rail_w):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.monitor = monitor or {"width": 1920, "height": 1080, "x": 0, "y": 0}
        self.rail_w = int(rail_w)
        self.position = normalize_rail_position(self.app.cfg.get("rail_position"))
        self.is_bottom = self.position == "bottom"
        self.usable_h = self._usable_height()
        self.usable_w = self._usable_width()
        mon_w = int(self.monitor.get("width", 1920) or 1920)
        mon_h = int(self.monitor.get("height", 1080) or 1080)
        self.compact = (mon_h < 800) or (self.is_bottom and mon_w < 1280)
        self._vertical_label = ""
        self.vertical_area = None
        self.h_label = None
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        if self.is_bottom:
            self.set_size_request(self.usable_w, self.rail_w)
        else:
            self.set_size_request(self.rail_w, self.usable_h)
        screen = self.get_screen()
        if screen:
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
        self.get_style_context().add_class("fm-transparent")
        self._init_layer_shell()
        self._build()

    def _init_layer_shell(self):
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "vaverui-rail")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(self, self.rail_w)
        reserved = self.monitor.get("reserved") or [0, 0, 0, 0]
        if self.is_bottom:
            # Horizontal dock: Hyprland honours a bottom exclusive zone only
            # when the surface is anchored to BOTH left and right edges, so
            # the bar spans the monitor width and reserves the bottom strip.
            # (No reserved margins here: the monitor's reserved list can
            # still describe the previous rail while it is being rebuilt.)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
        else:
            is_right = self.position == "right"
            # Hyprland only honours a side exclusive zone when the surface is
            # also anchored to both TOP and BOTTOM (a TOP+LEFT corner anchor
            # is treated as ambiguous and reserves nothing).  With both
            # vertical anchors the compositor stretches the surface to the
            # monitor height, so compensate for any existing top/bottom
            # exclusive zones (e.g. another bar) with a bottom margin:
            # surface = [reserved_top .. monitor_height - reserved_bottom].
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, not is_right)
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, is_right)
            extra_v = max(0, int(self.monitor.get("height", 1080) or 1080) - self.usable_h)
            if extra_v:
                GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, extra_v)
        if self.monitor and self.monitor.get("_gdk_monitor") is not None:
            try:
                GtkLayerShell.set_monitor(self, self.monitor["_gdk_monitor"])
            except Exception:
                pass

    def _usable_height(self):
        """Height left between top/bottom exclusive zones (e.g. an existing bar)."""
        h = int(self.monitor.get("height", 1080) or 1080)
        reserved = self.monitor.get("reserved") or [0, 0, 0, 0]
        try:
            top = int(reserved[1] or 0)
            bottom = int(reserved[3] or 0)
        except Exception:
            top = bottom = 0
        return max(240, h - top - bottom)

    def _usable_width(self):
        """Width left between left/right exclusive zones (for the bottom dock)."""
        w = int(self.monitor.get("width", 1920) or 1920)
        reserved = self.monitor.get("reserved") or [0, 0, 0, 0]
        try:
            left = int(reserved[0] or 0)
            right = int(reserved[2] or 0)
        except Exception:
            left = right = 0
        return max(320, w - left - right)

    # ------------------------------------------------------------------ build
    def _create_widgets(self):
        # Show desktop
        self.show_desktop_btn = make_button("show_desktop", 17, ("fm-rail-btn",),
                                            self.app.toggle_show_desktop, "Show desktop")
        self.show_desktop_btn.set_halign(Gtk.Align.CENTER)
        self.show_desktop_btn.set_valign(Gtk.Align.CENTER)

        # Workspaces: fixed numbered buttons 1..6 (click to switch)
        orient = Gtk.Orientation.HORIZONTAL if self.is_bottom else Gtk.Orientation.VERTICAL
        self.ws_box = Gtk.Box(orientation=orient, spacing=3)
        self.ws_box.set_halign(Gtk.Align.CENTER)
        self.ws_box.set_valign(Gtk.Align.CENTER)
        self._ws_buttons = []
        self._ws_ids = []
        for i in range(1, 7):
            b = Gtk.Button(label=str(i))
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            add_class(b, "fm-ws-btn")
            b.set_tooltip_text(f"Switch to workspace {i}")
            b.connect("clicked", lambda _b, ws=i: self.app.goto_workspace(ws))
            b.set_halign(Gtk.Align.CENTER)
            b.set_valign(Gtk.Align.CENTER)
            self.ws_box.pack_start(b, False, False, 0)
            self._ws_buttons.append(b)
            b.show_all()

        # Running window switcher
        self.apps_box = Gtk.Box(orientation=orient, spacing=4)
        self.apps_box.set_halign(Gtk.Align.CENTER)
        self.apps_box.set_valign(Gtk.Align.CENTER)
        self._app_buttons = []

        # Date / time labels (content filled by update_clock)
        self.date_lbl = Gtk.Label(label="--")
        self.date_lbl.set_justify(Gtk.Justification.CENTER)
        self.date_lbl.set_halign(Gtk.Align.CENTER)
        self.date_lbl.set_valign(Gtk.Align.CENTER)
        add_class(self.date_lbl, "fm-rail-date")
        self.time_lbl = Gtk.Label(label="--")
        self.time_lbl.set_justify(Gtk.Justification.CENTER)
        self.time_lbl.set_halign(Gtk.Align.CENTER)
        self.time_lbl.set_valign(Gtk.Align.CENTER)
        add_class(self.time_lbl, "fm-rail-time")

        # AI assistant mic
        self.ai_btn = make_button("ai", 17, ("fm-rail-ai",), self.app.open_ai, "Ask FreeLLM")
        self.ai_btn.set_halign(Gtk.Align.CENTER)
        self.ai_btn.set_valign(Gtk.Align.CENTER)

        # Volume button + scroll wheel
        self.vol_btn = Gtk.Button()
        add_class(self.vol_btn, "fm-rail-btn")
        self.vol_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.vol_btn.set_can_focus(False)
        self.vol_btn.set_halign(Gtk.Align.CENTER)
        self.vol_btn.set_valign(Gtk.Align.CENTER)
        self.vol_icon = icon_image("volume_high", 17)
        self.vol_btn.add(self.vol_icon)
        self.vol_btn.set_tooltip_text("Volume")
        self.vol_btn.connect("clicked", lambda _b: self.app.open_panel("volume"))
        self.vol_btn.add_events(Gdk.EventMask.SCROLL_MASK)
        self.vol_btn.connect("scroll-event", self._on_vol_scroll)

        # Wi-Fi button
        self.wifi_btn = Gtk.Button()
        add_class(self.wifi_btn, "fm-rail-btn")
        self.wifi_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.wifi_btn.set_can_focus(False)
        self.wifi_btn.set_halign(Gtk.Align.CENTER)
        self.wifi_btn.set_valign(Gtk.Align.CENTER)
        self.wifi_icon = icon_image("wifi", 17)
        self.wifi_btn.add(self.wifi_icon)
        self.wifi_btn.set_tooltip_text("Wi-Fi")
        self.wifi_btn.connect("clicked", lambda _b: self.app.open_panel("wifi"))

        # Bluetooth toggle
        self.bt_btn = Gtk.Button()
        add_class(self.bt_btn, "fm-rail-btn")
        self.bt_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bt_btn.set_can_focus(False)
        self.bt_btn.set_halign(Gtk.Align.CENTER)
        self.bt_btn.set_valign(Gtk.Align.CENTER)
        self.bt_icon = icon_image("bt", 17)
        self.bt_btn.add(self.bt_icon)
        self.bt_btn.set_tooltip_text("Bluetooth")
        self.bt_btn.connect("clicked", lambda _b: self.app.control_action("bt-toggle"))

        # Battery indicator
        self.bat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.bat_box.set_halign(Gtk.Align.CENTER)
        self.bat_box.set_valign(Gtk.Align.CENTER)
        self.bat_icon = icon_image("battery", 16)
        self.bat_icon.set_halign(Gtk.Align.CENTER)
        self.bat_lbl = Gtk.Label(label="--%")
        self.bat_lbl.set_halign(Gtk.Align.CENTER)
        add_class(self.bat_lbl, "fm-rail-bat-lbl")
        self.bat_box.pack_start(self.bat_icon, False, False, 0)
        self.bat_box.pack_start(self.bat_lbl, False, False, 0)
        self.bat_btn = Gtk.Button()
        add_class(self.bat_btn, "fm-rail-btn")
        self.bat_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bat_btn.set_can_focus(False)
        self.bat_btn.set_halign(Gtk.Align.CENTER)
        self.bat_btn.set_valign(Gtk.Align.CENTER)
        self.bat_btn.add(self.bat_box)
        self.bat_btn.set_tooltip_text("Power settings")
        self.bat_btn.connect("clicked", lambda _b: self.app.open_system_settings("power"))
        self.bat_btn.set_no_show_all(True)

        # Preferences (theme/rail/widgets)
        self.prefs_btn = make_button("theme", 17, ("fm-rail-btn",),
                                     self.app.open_preferences, "VaverUI preferences")
        self.prefs_btn.set_halign(Gtk.Align.CENTER)
        self.prefs_btn.set_valign(Gtk.Align.CENTER)

        # Control hub
        self.hub_btn = make_button("hub", 17, ("fm-rail-btn",),
                                   lambda: self.app.open_panel("hub"), "Control hub")
        self.hub_btn.set_halign(Gtk.Align.CENTER)
        self.hub_btn.set_valign(Gtk.Align.CENTER)

        # Power menu
        self.power_btn = make_button("power", 17, ("fm-rail-btn", "fm-rail-power"),
                                     lambda: self.app.open_panel("power"), "Power")
        self.power_btn.set_halign(Gtk.Align.CENTER)
        self.power_btn.set_valign(Gtk.Align.CENTER)

        # Start menu (Windows-style app launcher)
        self.apps_btn = make_button("apps", 17, ("fm-rail-apps",),
                                    self.app.launch_launcher, "Start menu")
        self.apps_btn.set_halign(Gtk.Align.CENTER)
        self.apps_btn.set_valign(Gtk.Align.CENTER)

    def _sep(self):
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        add_class(sep, "fm-rail-sep")
        sep.set_valign(Gtk.Align.CENTER)
        sep.set_size_request(3, 24)
        return sep

    def _build(self):
        if self.is_bottom:
            self._build_bottom()
        else:
            self._build_vertical()
        self.update_clock(time.localtime())
        self.update_cfg(self.app.cfg)

    def _build_bottom(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        add_class(root, "fm-rail")
        add_class(root, "fm-rail-bottom")
        root.set_size_request(self.usable_w, self.rail_w)
        # A viewport-like scrolled window stops the content's natural size
        # from forcing the layer surface beyond the reserved strip.
        sw = Gtk.ScrolledWindow()
        add_class(sw, "fm-rail-scroll")
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        sw.set_overlay_scrolling(True)
        sw.set_propagate_natural_height(False)
        sw.set_propagate_natural_width(False)
        sw.set_size_request(self.usable_w, self.rail_w)
        sw.add(root)
        self.add(sw)
        self.root = root

        self._create_widgets()
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        inner.set_valign(Gtk.Align.CENTER)
        inner.set_vexpand(True)
        for side in ("top", "bottom"):
            getattr(inner, f"set_margin_{side}")(4)
        for side in ("start", "end"):
            getattr(inner, f"set_margin_{side}")(10)
        root.pack_start(inner, True, True, 0)

        left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        left.set_valign(Gtk.Align.CENTER)
        left.pack_start(self.show_desktop_btn, False, False, 0)
        left.pack_start(self._sep(), False, False, 2)
        left.pack_start(self.ws_box, False, False, 0)
        left.pack_start(self._sep(), False, False, 2)
        left.pack_start(self.apps_box, False, False, 0)
        inner.pack_start(left, False, False, 0)
        inner.pack_start(Gtk.Box(), True, True, 0)

        center = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        center.set_valign(Gtk.Align.CENTER)
        self.h_label = Gtk.Label(label=self._vertical_label or "VAVERUI • ANIME PAPER")
        self.h_label.set_valign(Gtk.Align.CENTER)
        add_class(self.h_label, "fm-rail-horizontal")
        center.pack_start(self.h_label, False, False, 0)
        center.pack_start(self.date_lbl, False, False, 0)
        center.pack_start(self.time_lbl, False, False, 0)
        inner.pack_start(center, False, False, 0)
        inner.pack_start(Gtk.Box(), True, True, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        right.set_valign(Gtk.Align.CENTER)
        for w in (self.ai_btn, self.vol_btn, self.wifi_btn, self.bt_btn,
                  self.bat_btn, self.prefs_btn, self.hub_btn, self.power_btn,
                  self.apps_btn):
            w.set_valign(Gtk.Align.CENTER)
            right.pack_start(w, False, False, 0)
        inner.pack_start(right, False, False, 0)
        self.vertical_area = None

    def _build_vertical(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        add_class(root, "fm-rail")
        if self.position == "right":
            add_class(root, "fm-rail-right")
        root.set_size_request(self.rail_w, self.usable_h)
        # A viewport-like scrolled window stops the content's natural height
        # from forcing the layer surface taller than the usable monitor area
        # (which would push the bottom buttons off-screen under a top bar).
        # Scrollbars stay hidden; the content is sized to fit in normal use.
        sw = Gtk.ScrolledWindow()
        add_class(sw, "fm-rail-scroll")
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        sw.set_overlay_scrolling(True)
        sw.set_propagate_natural_height(False)
        sw.set_propagate_natural_width(False)
        sw.set_size_request(self.rail_w, self.usable_h)
        sw.add(root)
        self.add(sw)
        self.root = root

        self._create_widgets()
        spacing = 3 if self.compact else 5
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        inner.set_valign(Gtk.Align.FILL)
        inner.set_vexpand(True)
        for side in ("top", "bottom", "start", "end"):
            getattr(inner, f"set_margin_{side}")(4)
        root.pack_start(inner, True, True, 0)

        inner.pack_start(self.show_desktop_btn, False, False, 0)
        inner.pack_start(self.ws_box, False, False, 0)
        inner.pack_start(self.apps_box, False, False, 0)
        inner.pack_start(Gtk.Box(), True, True, 0)

        # Rotated vertical label
        self.vertical_area = Gtk.DrawingArea()
        # Leave room for the inner margins + border so the rail surface stays
        # exactly rail_w wide (otherwise GTK widens it past its exclusive zone).
        label_h = 70 if self.compact else max(90, min(150, int(self.usable_h * 0.15)))
        self.vertical_area.set_size_request(max(20, self.rail_w - 10), label_h)
        self.vertical_area.connect("draw", self._draw_vertical)
        self.vertical_area.set_halign(Gtk.Align.CENTER)
        inner.pack_start(self.vertical_area, False, False, 0)

        inner.pack_start(Gtk.Box(), True, True, 0)
        inner.pack_start(self.date_lbl, False, False, 0)
        inner.pack_start(self.time_lbl, False, False, 0)
        inner.pack_start(self.ai_btn, False, False, 0)
        inner.pack_start(self.vol_btn, False, False, 0)
        inner.pack_start(self.wifi_btn, False, False, 0)
        inner.pack_start(self.bt_btn, False, False, 0)
        inner.pack_start(self.bat_btn, False, False, 0)
        inner.pack_start(self.prefs_btn, False, False, 0)
        inner.pack_start(self.hub_btn, False, False, 0)
        inner.pack_start(self.power_btn, False, False, 0)
        inner.pack_start(self.apps_btn, False, False, 0)

    # ------------------------------------------------------------------ update
    def _draw_vertical(self, area, cr):
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        text = self._vertical_label or str(self.app.cfg.get("rail_label") or "VAVERUI • ANIME PAPER")
        t = self.app.tokens
        cr.save()
        cr.translate(w / 2.0, h / 2.0)
        cr.rotate(-1.5707963267948966)
        layout = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription()
        desc.set_family("Kalam")
        desc.set_absolute_size(Pango.SCALE * (10.5 if self.compact else 11.5))
        desc.set_weight(Pango.Weight.BOLD)
        layout.set_font_description(desc)
        layout.set_text(text, -1)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(int(1.8 * Pango.SCALE)))
        layout.set_attributes(attrs)
        pw, ph = layout.get_pixel_size()
        cr.set_source_rgba(0.85, 0.42, 0.42, 0.92)
        try:
            r, g, b = hex_to_rgb(t["accent"], (201, 79, 79))
            cr.set_source_rgba(r / 255.0, g / 255.0, b / 255.0, 0.92)
        except Exception:
            pass
        cr.move_to(-pw / 2.0, -ph / 2.0)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    def _on_vol_scroll(self, _widget, event):
        d = event.direction
        if d == Gdk.ScrollDirection.UP:
            self.app.control_action("vol-up")
            return True
        if d == Gdk.ScrollDirection.DOWN:
            self.app.control_action("vol-down")
            return True
        if d == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = event.get_scroll_deltas()
            if dy < 0:
                self.app.control_action("vol-up")
                return True
            if dy > 0:
                self.app.control_action("vol-down")
                return True
        return False

    def update_clock(self, now):
        day = now.tm_mday
        month = MONTHS_SHORT[now.tm_mon - 1]
        hh = f"{now.tm_hour:02d}"
        if not (self.app.cfg.get("clock_24h", True) is not False):
            h12 = now.tm_hour % 12 or 12
            hh = f"{h12}"
        mm = f"{now.tm_min:02d}"
        if self.is_bottom:
            self.date_lbl.set_text(f"{day:02d} {month}")
            self.time_lbl.set_text(f"{hh}:{mm}")
        else:
            self.date_lbl.set_text(f"{day:02d}\n{month}")
            self.time_lbl.set_text(f"{hh}\n{mm}")

    def update_cfg(self, cfg):
        self._vertical_label = str(cfg.get("rail_label") or "VAVERUI • ANIME PAPER")
        if self.is_bottom:
            if self.h_label is not None:
                try:
                    self.h_label.set_text(self._vertical_label)
                except Exception:
                    pass
        else:
            try:
                self.vertical_area.queue_draw()
            except Exception:
                pass
        widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), dict) else {}
        ai_on = widgets.get("ai", True) is not False
        self.ai_btn.set_visible(ai_on)

    def update_controls(self, ctrl):
        if not isinstance(ctrl, dict):
            return
        muted = bool(ctrl.get("muted"))
        vol = int(ctrl.get("volume") or 0)
        if muted or vol <= 0:
            set_icon(self.vol_icon, "volume_muted", 17)
        elif vol < 35:
            set_icon(self.vol_icon, "volume_low", 17)
        elif vol < 70:
            set_icon(self.vol_icon, "volume_medium", 17)
        else:
            set_icon(self.vol_icon, "volume_high", 17)
        self.vol_btn.set_tooltip_text(f"Volume: {vol}%{' (muted)' if muted else ''}")
        wifi = bool(ctrl.get("wifi"))
        set_icon(self.wifi_icon, "wifi" if wifi else "wifi_off", 17)
        self.wifi_btn.set_tooltip_text("Wi-Fi: on" if wifi else "Wi-Fi: off")
        bt = bool(ctrl.get("bt"))
        set_icon(self.bt_icon, "bt" if bt else "bt_off", 17)
        if bt:
            remove_class(self.bt_btn, "fm-rail-btn-off")
        else:
            add_class(self.bt_btn, "fm-rail-btn-off")
        self.bt_btn.set_tooltip_text("Bluetooth: on" if bt else "Bluetooth: off")

    def update_recorder(self, status):
        if not isinstance(status, dict):
            return
        state = str(status.get("state") or "idle")
        active = bool(status.get("active")) or state not in ("idle",)
        if active:
            add_class(self.hub_btn, "fm-rail-hub-recording")
            elapsed = format_elapsed(status.get("elapsed"))
            label = str(status.get("audio_label") or "")
            if state == "recording":
                tip = f"Screen recording {elapsed} • {label}" if label else f"Screen recording {elapsed}"
            elif state == "paused":
                tip = f"Screen recording paused {elapsed}"
            elif state == "stopping":
                tip = "Saving screen recording…"
            else:
                tip = "Screen recorder starting…"
        else:
            remove_class(self.hub_btn, "fm-rail-hub-recording")
            tip = "Control hub"
        self.hub_btn.set_tooltip_text(tip)

    def update_system(self, sysdata):
        if not isinstance(sysdata, dict):
            return
        pct = sysdata.get("battery")
        if pct is None:
            self.bat_btn.hide()
            return
        self.bat_btn.show()
        # The button carries no_show_all (so rail.show_all() keeps it hidden
        # when no battery exists); show its icon/label box explicitly.
        self.bat_box.show_all()
        pct = max(0, min(100, int(pct)))
        self.bat_lbl.set_text(f"{pct}%")
        level = min(100, max(0, int(round(pct / 10.0)) * 10))
        charging = "Charging" in str(sysdata.get("battery_status") or "")
        self.bat_btn.set_tooltip_text(f"Battery {pct}%{' • charging' if charging else ''}")
        try:
            set_icon(self.bat_icon, [f"battery-level-{level}-symbolic",
                                     "battery-good-symbolic", "battery-full-symbolic",
                                     "battery-symbolic"], 16)
        except Exception:
            pass

    def update_hyprland(self, state):
        if not isinstance(state, dict):
            return
        workspaces = state.get("workspaces") or []
        active_ws = int(state.get("active_workspace") or 1)
        counts = {}
        for w in workspaces:
            try:
                counts[int(w.get("id") or 0)] = int(w.get("windows") or 0)
            except Exception:
                pass
        ws_key = (active_ws, tuple(sorted(counts.items())))
        if getattr(self, "_ws_key", None) != ws_key:
            self._ws_key = ws_key
            for i, b in enumerate(self._ws_buttons, start=1):
                remove_class(b, "fm-ws-btn", "fm-ws-btn-active")
                add_class(b, "fm-ws-btn-active" if i == active_ws else "fm-ws-btn")
                n = counts.get(i, 0)
                suffix = f" · {n} window" + ("" if n == 1 else "s") if n else ""
                b.set_tooltip_text(f"Switch to workspace {i}{suffix}")

        clients = [c for c in (state.get("clients") or [])
                   if c.get("mapped", True) and not c.get("hidden")]
        clients.sort(key=lambda c: c.get("focusHistoryID", 999))
        limit = 3 if self.compact else 6
        clients = clients[:limit]
        sig = tuple((c.get("address"), c.get("active"), hyprland.window_icon_name(c)) for c in clients)
        if getattr(self, "_apps_sig", None) == sig:
            return
        self._apps_sig = sig
        for child in list(self.apps_box.get_children()):
            child.destroy()
        for c in clients:
            icon_name = hyprland.window_icon_name(c)
            btn = make_button([icon_name, "application-x-executable-symbolic", "application-x-executable"],
                              19, ("fm-rail-app-btn", "fm-rail-app-btn-active" if c.get("active") else None),
                              (lambda addr=c.get("address"): self.app.focus_client(addr)), c.get("title") or c.get("class") or "")
            btn.set_halign(Gtk.Align.CENTER)
            btn.set_valign(Gtk.Align.CENTER)
            self.apps_box.pack_start(btn, False, False, 0)
            btn.show_all()  # show the icon too (added after rail.show_all())

    def refresh_theme(self):
        try:
            if self.is_bottom and self.h_label is not None:
                self.h_label.queue_draw()
            elif self.vertical_area is not None:
                self.vertical_area.queue_draw()
        except Exception:
            pass
