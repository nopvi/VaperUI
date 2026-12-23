"""Background-layer Cairo HUD for the VaverUI Anime Paper desktop on Hyprland.

A single transparent, click-through full-monitor surface on the Wayland
``background`` layer draws all ambient widgets (clock, weather, todos, media,
lyrics, focus timer, notifications, agenda, system meters, notes, GitHub,
RSS, AI assistant box and Moss).  Interactive areas are punched into the
surface input region so normal desktop clicks pass through everywhere else.
"""

import math
import os
import time
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell, Pango, PangoCairo  # noqa: E402

from . import hyprland  # noqa: E402
from .themes import hex_to_rgb, is_light_tokens, normalize_rail_position  # noqa: E402

FONT_UI = "Zen Maru Gothic"
FONT_HAND = "Kalam"

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
MONTHS_EN = ["January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"]
MONTHS_SHORT_EN = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                   "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


# ----------------------------------------------------------------- text helpers
def _weight(w):
    if isinstance(w, int):
        return w
    return {
        "normal": Pango.Weight.NORMAL, "bold": Pango.Weight.BOLD,
        "medium": Pango.Weight.MEDIUM, "semibold": Pango.Weight.SEMIBOLD,
        "heavy": Pango.Weight.HEAVY, "ultrabold": Pango.Weight.ULTRABOLD,
        "light": Pango.Weight.LIGHT,
    }.get(str(w).lower(), Pango.Weight.NORMAL)


def _color(hex_color, alpha=1.0):
    if isinstance(hex_color, (tuple, list)):
        if len(hex_color) == 4:
            return (hex_color[0], hex_color[1], hex_color[2], hex_color[3] * alpha)
        if len(hex_color) == 3:
            return (hex_color[0], hex_color[1], hex_color[2], alpha)
        return (0.9, 0.96, 0.92, alpha)
    if str(hex_color).startswith("rgba"):
        return hex_color
    r, g, b = hex_to_rgb(hex_color, (230, 244, 234))
    return (r / 255.0, g / 255.0, b / 255.0, alpha)


def rgba(hex_color, alpha):
    r, g, b = hex_to_rgb(hex_color, (230, 244, 234))
    return r / 255.0, g / 255.0, b / 255.0, alpha


def _rgb_csv(rgb_csv):
    try:
        r, g, b = [int(float(x.strip())) for x in str(rgb_csv).split(",")]
        return max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))
    except Exception:
        return 9, 26, 22


def draw_text(cr, text, x, y, size, color, weight=400, family=FONT_UI, align="left",
              max_w=None, max_lines=1, spacing=0.0, alpha=1.0, shadow=False,
              italic=False, underline=False, strikethrough=False, ellipsize=True):
    """Draw Pango text; returns (width, height) in pixels."""
    text = "" if text is None else str(text)
    layout = PangoCairo.create_layout(cr)
    desc = Pango.FontDescription()
    desc.set_family(family)
    desc.set_absolute_size(max(1.0, float(size)) * Pango.SCALE)
    desc.set_weight(_weight(weight))
    if italic:
        desc.set_style(Pango.Style.ITALIC)
    layout.set_font_description(desc)
    layout.set_text(text, -1)
    attrs = Pango.AttrList()
    if spacing:
        attrs.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
    if underline:
        attrs.insert(Pango.attr_underline_new(Pango.Underline.SINGLE))
    if strikethrough:
        attrs.insert(Pango.attr_strikethrough_new(True))
    if attrs:
        layout.set_attributes(attrs)
    if max_w is not None:
        max_w = max(1.0, float(max_w))
        layout.set_width(int(max_w * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        if max_lines and max_lines > 0:
            if max_lines == 1 and ellipsize:
                layout.set_ellipsize(Pango.EllipsizeMode.END)
            else:
                layout.set_ellipsize(Pango.EllipsizeMode.END)
                try:
                    layout.set_height(-int(max_lines))
                except Exception:
                    pass
        if align == "center":
            layout.set_alignment(Pango.Alignment.CENTER)
        elif align == "right":
            layout.set_alignment(Pango.Alignment.RIGHT)
        box_w = max_w
    else:
        box_w = layout.get_pixel_size()[0]
    pw, ph = layout.get_pixel_size()
    if max_w is None:
        if align == "center":
            px = x - box_w / 2.0
        elif align == "right":
            px = x - box_w
        else:
            px = x
    else:
        if align == "center":
            px = x - box_w / 2.0
        elif align == "right":
            px = x - box_w
        else:
            px = x
    if shadow:
        cr.save()
        cr.set_source_rgba(0.16, 0.12, 0.10, 0.30 * alpha)
        cr.move_to(px, y + max(1.2, size * 0.055))
        PangoCairo.show_layout(cr, layout)
        cr.restore()
    cr.set_source_rgba(*_color(color, alpha))
    cr.move_to(px, y)
    PangoCairo.show_layout(cr, layout)
    return pw, ph


def round_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    cr.close_path()


def fill_round(cr, x, y, w, h, r, color, alpha=1.0):
    round_rect(cr, x, y, w, h, r)
    cr.set_source_rgba(*_color(color, alpha))
    cr.fill()


def stroke_round(cr, x, y, w, h, r, color, alpha=1.0, line_w=1.0):
    round_rect(cr, x, y, w, h, r)
    cr.set_source_rgba(*_color(color, alpha))
    cr.set_line_width(line_w)
    cr.stroke()


def fmt_time(sec):
    s = max(0, int(sec or 0))
    return f"{s // 60}:{s % 60:02d}"


def _fmt_secs(sec):
    s = max(0, int(sec or 0))
    h, rem = divmod(s, 3600)
    m, _ = divmod(rem, 60)
    return f"{h}h {m}m" if h else f"{m}m"


class HudWindow(Gtk.Window):
    def __init__(self, app, monitor=None, width=1920, height=1080):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.W = max(320, int(width))
        self.H = max(240, int(height))
        self.scale = min(self.W / 1920.0, self.H / 1080.0)
        self.monitor = monitor
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_size_request(self.W, self.H)
        self.set_default_size(self.W, self.H)
        screen = self.get_screen()
        if screen:
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_button_press)
        self.connect("button-release-event", self.on_button_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("leave-notify-event", self.on_leave)

        self._clickables = []
        self._full_redraw = True
        self._scene_surface = None
        self._scrim_pb = None
        self._scrim_size = None
        self._scrim_path = None
        self.clickables = []
        self.pointer = None
        self._moss_press = None
        self._moss_dragging = False
        self._last_moss_rect = None
        self._last_click_time = 0.0
        self._last_click_pos = (0, 0)
        self._icon_cache = {}
        self._input_region = None

        self._init_layer_shell()

    def _rail_pos(self):
        return normalize_rail_position((self._cfg() or {}).get("rail_position"))

    def _init_layer_shell(self):
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "vaverui-hud")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.BOTTOM)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(self, 0)
        # Anchoring to an edge that carries an exclusive zone (the paper bar,
        # another top bar) offsets the surface and clips the HUD.  With the
        # bottom dock, anchor to the top edge (unless a top bar reserves it)
        # plus the side opposite any side rail; with left/right rails keep
        # anchoring bottom + opposite side.  That keeps the full-monitor
        # surface at (0, 0).
        rail_pos = self._rail_pos()
        reserved = [0, 0, 0, 0]
        try:
            mon = getattr(self.app, "monitor", None) or {}
            reserved = [int(v or 0) for v in (list(mon.get("reserved") or []) + [0, 0, 0, 0])[:4]]
        except Exception:
            reserved = [0, 0, 0, 0]
        anchor_top = rail_pos == "bottom" and reserved[1] == 0
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, anchor_top)
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM, not anchor_top)
        if rail_pos == "right":
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.LEFT, True)
        else:
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
        if self.monitor is not None:
            try:
                GtkLayerShell.set_monitor(self, self.monitor)
            except Exception:
                pass

    # ------------------------------------------------------------ app plumbing
    def _tokens(self):
        return self.app.tokens

    def _cfg(self):
        return self.app.cfg

    def _widget_on(self, key):
        cfg = self._cfg()
        widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), dict) else {}
        if key == "moss":
            return cfg.get("moss_enabled", True) is not False and widgets.get("moss", True) is not False
        return widgets.get(key, True) is not False

    def queue_full(self):
        self._full_redraw = True
        self.queue_draw()

    def _add_clickable(self, x, y, w, h, cb):
        if w > 0 and h > 0:
            self._clickables.append({"x": float(x), "y": float(y), "w": float(w), "h": float(h), "cb": cb})

    # --------------------------------------------------------------- geometry
    @property
    def s(self):
        return self.scale

    def _layout(self):
        s = self.s
        W, H = self.W, self.H
        rail_pos = self._rail_pos()
        rail_bottom = rail_pos == "bottom"
        rail_right = rail_pos == "right"
        rail_w = int(getattr(self.app, "rail_w", round(54 * s)) or round(54 * s))
        if rail_bottom:
            # Bottom dock: columns hug both monitor edges, centered widgets
            # use the full width, and everything lifts above the dock strip.
            margin_l, margin_r = round(36 * s), round(36 * s)
            rail_h = rail_w
        elif rail_right:
            margin_l, margin_r = round(36 * s), rail_w + round(40 * s)
            rail_h = 0
        else:
            margin_l, margin_r = rail_w + round(40 * s), round(36 * s)
            rail_h = 0
        left_x = margin_l
        col_w = round(320 * s)
        right_w = round(360 * s)
        right_x = W - margin_r - right_w
        center_w = round(720 * s)
        if rail_bottom:
            center_x0 = (W - center_w) / 2.0
        else:
            center_x0 = rail_w + (W - rail_w - center_w) / 2.0
        lower_left_y = max(round(H * 0.48), H - rail_h - round(310 * s))
        lower_right_y = max(round(H * 0.45), H - rail_h - round(455 * s))
        return {
            "rail_w": rail_w, "rail_h": rail_h, "rail_pos": rail_pos,
            "rail_right": rail_right, "rail_bottom": rail_bottom,
            "left_x": left_x, "col_w": col_w, "right_x": right_x, "right_w": right_w,
            "center_x0": center_x0, "center_w": center_w,
            "lower_left_y": lower_left_y, "lower_right_y": lower_right_y,
            "top_y": round(44 * s),
        }

    def _ai_rect(self):
        s = self.s
        lay = self._layout()
        rail_w = lay["rail_w"]
        w = round(480 * s)
        h = round(104 * s)
        if lay["rail_bottom"]:
            cx = self.W / 2.0
        else:
            cx = rail_w + (self.W - rail_w) / 2.0
        return cx - w / 2.0, self.H - lay["rail_h"] - round(190 * s), w, h

    def _moss_area(self):
        s = self.s
        W, H = self.W, self.H
        rail_pos = self._rail_pos()
        if getattr(self.app, "moss_docked", True):
            ax, ay, aw, ah = self._ai_rect()
            bw = 156.0 * s
            bh = 154.0 * s
            x0 = ax + aw - bw - 6.0 * s
            y0 = ay - 144.0 * s
            x0 = max(4.0, min(W - bw - 4.0, x0))
            y0 = max(4.0, min(H - bh - 4.0, y0))
            return (x0, y0, bw, bh)
        rail_w = int(getattr(self.app, "rail_w", round(54 * s)) or round(54 * s))
        rail_h = rail_w if rail_pos == "bottom" else 0
        if rail_pos == "right":
            x0, x1 = round(60 * s), W - rail_w - round(80 * s)
        elif rail_pos == "bottom":
            x0, x1 = round(80 * s), W - round(80 * s)
        else:
            x0, x1 = rail_w + round(80 * s), W - round(80 * s)
        y0 = round(H * 0.30)
        return (x0, y0, max(240.0, x1 - x0), max(180.0, H - y0 - rail_h - round(170 * s)))

    def refresh_moss_area(self):
        moss = getattr(self.app, "moss", None)
        if moss is not None:
            old_bbox = self._moss_bbox()
            moss.area = self._moss_area()
            # Keep Moss inside the new bounds without teleporting far away.
            ax, ay, aw, ah = moss.area
            mscale = self.s * getattr(self.app, "moss_cfg", {}).get("scale", 1.0)
            moss.x = max(ax - 20 * mscale, min(ax + aw - 20 * mscale, moss.x))
            moss.y = max(ay - 20 * mscale, min(ay + ah - 30 * mscale, moss.y))
        self.queue_full()
        self.queue_moss_draw()

    # ------------------------------------------------------------- draw: pieces
    def _draw_section_header(self, cr, x, y, w, title, actions=None):
        """Draw a handwritten section header + wavy underline; returns y after divider."""
        s = self.s
        t = self._tokens()
        hdr_h = round(20 * s)
        title_size = 12.5 * s
        title_text = str(title)
        title_w = draw_text(cr, title_text, x, y - round(1 * s), title_size, t["accent"],
                            weight="bold", family=FONT_HAND,
                            max_w=w - round(70 * s) if actions else w)[0]
        # tiny highlighter tick behind the title, like a marker swash
        cr.save()
        round_rect(cr, x - round(4 * s), y + round(13 * s), min(max(title_w + round(8 * s), 26 * s), w), round(6 * s), round(3 * s))
        cr.set_source_rgba(*rgba(t["accent_soft"], 0.38))
        cr.fill()
        cr.restore()
        draw_text(cr, title_text, x, y - round(1 * s), title_size, t["accent"],
                  weight="bold", family=FONT_HAND,
                  max_w=w - round(70 * s) if actions else w)
        if actions:
            ax = x + w
            for label, cb in reversed(actions):
                label = str(label)
                is_long = len(label) > 1
                fsize = 10.5 * s if is_long else 14 * s
                tw = self._measure(cr, label, fsize, "bold", spacing=0.5 * s if is_long else 0, family=FONT_HAND)
                bw = max(round(20 * s), tw + round(10 * s))
                bx = ax - bw
                cy = y + hdr_h / 2.0
                draw_text(cr, label, bx + bw / 2.0, cy - (fsize * 0.72), fsize, t["muted"],
                          weight="bold", align="center", spacing=0.5 * s if is_long else 0, family=FONT_HAND)
                self._add_clickable(bx - 2 * s, y - 1 * s, bw + 4 * s, hdr_h + 2 * s, cb)
                ax = bx - round(2 * s)
        div_y = y + hdr_h
        # hand-drawn wavy ink underline
        cr.save()
        cr.set_source_rgba(*rgba(t["accent"], 0.42))
        cr.set_line_width(max(1.2, 1.4 * s))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        steps = max(8, int(w / (9 * s)))
        for i in range(steps + 1):
            px = x + (w * i / steps)
            py = div_y + 3 * s + math.sin(i * 0.9) * 1.3 * s
            if i == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.stroke()
        cr.restore()
        return div_y + round(11 * s)

    @staticmethod
    def _measure(cr, text, size, weight="normal", spacing=0.0, family=FONT_UI):
        layout = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription()
        desc.set_family(family)
        desc.set_absolute_size(max(1.0, float(size)) * Pango.SCALE)
        desc.set_weight(_weight(weight))
        layout.set_font_description(desc)
        layout.set_text(str(text or ""), -1)
        if spacing:
            attrs = Pango.AttrList()
            attrs.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
            layout.set_attributes(attrs)
        w, h = layout.get_pixel_size()
        return w

    def _muted(self):
        return self._tokens()["muted"]

    def _dim(self, alpha=0.62):
        t = self._tokens()
        return rgba(t["text"], alpha)

    def _glass(self, cr, x, y, w, h, r, alpha_add=0.0):
        """Anime-paper card: warm sheet fill, ink outline and a tiny offset shadow."""
        t = self._tokens()
        sr, sg, sb = _rgb_csv(t["surface_rgb"])
        fill_a = min(0.985, t["popover_alpha"] + alpha_add)
        cr.save()
        # offset paper shadow
        round_rect(cr, x + 3.0, y + 4.0, w, h, r)
        cr.set_source_rgba(*rgba(t["text"], 0.20))
        cr.fill()
        round_rect(cr, x, y, w, h, r)
        cr.set_source_rgba(sr / 255.0, sg / 255.0, sb / 255.0, fill_a)
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(t["text"], 0.62))
        cr.set_line_width(1.6)
        cr.stroke()
        # washi-tape header strip
        tape_w = min(round(46 * self.s), w * 0.28)
        cr.save()
        round_rect(cr, x + round(14 * self.s), y - round(5 * self.s), tape_w, round(11 * self.s), round(2 * self.s))
        cr.set_source_rgba(*rgba(t["accent"], 0.78))
        cr.fill()
        cr.restore()
        cr.restore()

    def _load_icon(self, name, size):
        key = (name, int(size))
        if key in self._icon_cache:
            return self._icon_cache[key]
        pb = None
        path = ASSETS_DIR / name
        try:
            if path.exists():
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), int(size), int(size), True)
        except Exception:
            pb = None
        self._icon_cache[key] = pb
        return pb

    def _paint_pixbuf(self, cr, pb, x, y):
        if pb is None:
            return
        Gdk.cairo_set_source_pixbuf(cr, pb, x, y)
        cr.paint()

    # --------------------------------------------------------------- draw: root
    def _paint_scrim(self, cr):
        light = is_light_tokens(self._tokens())
        path = ASSETS_DIR / ("scrim-overlay.png" if light else "scrim-overlay-dark.png")
        if not path.exists():
            return
        key = str(path)
        if self._scrim_pb is None or self._scrim_size != (self.W, self.H) or self._scrim_path != key:
            try:
                self._scrim_pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(key, self.W, self.H, False)
                self._scrim_size = (self.W, self.H)
                self._scrim_path = key
            except Exception:
                self._scrim_pb = None
                return
        try:
            Gdk.cairo_set_source_pixbuf(cr, self._scrim_pb, 0, 0)
            cr.paint()
        except Exception:
            pass

    def _paint_scene(self):
        if self._scene_surface is None:
            self._scene_surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H)
        if not self._full_redraw:
            return
        self._full_redraw = False
        cr = cairo.Context(self._scene_surface)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        self._paint_scrim(cr)
        self._clickables = []
        self._seekable = None
        self._paint_widgets(cr)
        self.clickables = list(self._clickables)
        self._scene_surface.flush()
        self._update_input_shape()

    def on_draw(self, _widget, cr):
        # Clear to transparent within the damaged region, composite the cached
        # widget scene (so Moss partial repaints never erase widgets beneath)
        # and finally draw Moss on top.
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self._full_redraw:
            self._paint_scene()
        if self._scene_surface is not None:
            cr.save()
            cr.set_source_surface(self._scene_surface, 0, 0)
            cr.paint()
            cr.restore()
        self._paint_moss(cr)
        self._last_moss_rect = self._moss_bbox()
        return False

    def _intersects(self, cx1, cy1, cx2, cy2, x, y, w, h):
        return not (cx2 < x or cx1 > x + w or cy2 < y or cy1 > y + h)

    # ------------------------------------------------------------ draw: widgets
    def _paint_widgets(self, cr):
        self._paint_clock(cr)
        lay = self._layout()
        if self._widget_on("weather") or self._widget_on("todos"):
            self._paint_upper_left(cr, lay["left_x"], round(44 * self.s), round(320 * self.s))
        if self._widget_on("music") or self._widget_on("lyrics") or self._widget_on("focus"):
            self._paint_lower_left(cr, lay["left_x"], lay["lower_left_y"], round(330 * self.s))
        if self._widget_on("notifications") or self._widget_on("agenda") or self._widget_on("system"):
            self._paint_upper_right(cr, lay["right_x"], round(44 * self.s), lay["right_w"])
        if self._widget_on("notes") or self._widget_on("github") or self._widget_on("rss"):
            self._paint_lower_right(cr, lay["right_x"], lay["lower_right_y"], lay["right_w"])
        if self._widget_on("ai"):
            self._paint_ai_box(cr, lay)
        self._paint_toast(cr)

    def _paint_clock(self, cr):
        if not self._widget_on("clock"):
            return
        s = self.s
        lay = self._layout()
        t = self._tokens()
        cfg = self._cfg()
        now = time.localtime()
        x0, w = lay["center_x0"], lay["center_w"]
        y = round(60 * s)
        date_str = f"✎  {DAYS_EN[(now.tm_wday + 1) % 7]} {now.tm_mday} {MONTHS_EN[now.tm_mon - 1]}  ♡"
        draw_text(cr, date_str, x0 + w / 2.0, y, 23 * s, t["accent"], weight="bold",
                  align="center", shadow=True, family=FONT_HAND)
        use24 = cfg.get("clock_24h", True) is not False
        if use24:
            clock_str = f"{now.tm_hour:02d}:{now.tm_min:02d}"
        else:
            h12 = now.tm_hour % 12 or 12
            clock_str = f"{h12}:{now.tm_min:02d}" + (" AM" if now.tm_hour < 12 else " PM")
        cy = y + round(21 * s)
        cw, ch = draw_text(cr, clock_str, x0 + w / 2.0, cy, 126 * s, t["text"], weight=900,
                           align="center", spacing=-3.5 * s, shadow=True, family=FONT_UI)
        # hand-drawn double underline under the clock
        uy = cy + ch + round(3 * s)
        cr.save()
        cr.set_line_width(max(1.5, 2.2 * s))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for j, (col, off, al) in enumerate(((t["accent"], 0.0, 0.82), (t["accent_soft"], 5.0 * s, 0.62))):
            cr.set_source_rgba(*rgba(col, al))
            cr.move_to(x0 + w / 2.0 - cw * 0.28, uy + off)
            cr.curve_to(x0 + w / 2.0 - cw * 0.10, uy + off - 3 * s,
                        x0 + w / 2.0 + cw * 0.10, uy + off + 3 * s,
                        x0 + w / 2.0 + cw * 0.28, uy + off)
            cr.stroke()
        cr.restore()

    def _paint_upper_left(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        cur_y = y
        if self._widget_on("weather"):
            cur_y = self._paint_weather(cr, x, cur_y, w)
            cur_y += round(18 * s)
        if self._widget_on("todos"):
            cur_y = self._paint_todos(cr, x, cur_y, w)

    def _paint_weather(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        d = app.data.get("weather") or {}
        cfg = self._cfg()
        y = self._draw_section_header(cr, x, y, w, "WEATHER", [
            ("↻", lambda: app.refresh_widget("weather", force=True)),
        ])
        if not d.get("available"):
            draw_text(cr, "--°", x, y, 52 * s, t["accent"], weight=800)
            draw_text(cr, d.get("desc") or "Weather unavailable", x + round(86 * s), y + round(10 * s),
                      12 * s, t["text"], weight=600, max_w=w - round(90 * s))
            draw_text(cr, d.get("city") or cfg.get("city") or "", x + round(86 * s), y + round(30 * s),
                      10.5 * s, self._muted(), max_w=w - round(90 * s))
            return y + round(60 * s)

        temp_str = f"{d.get('temp', '--')}°"
        tw, th = draw_text(cr, temp_str, x, y, 52 * s, t["accent"], weight=800)
        info_x = x + tw + round(12 * s)
        icon_size = round(46 * s)
        icon_pb = self._load_icon(d.get("icon") or "weather-clear-day.svg", icon_size)
        if icon_pb:
            self._paint_pixbuf(cr, icon_pb, x + w - icon_size, y + round(4 * s))
        else:
            draw_text(cr, "☀", x + w - round(36 * s), y + round(6 * s), 34 * s, t["accent_soft"], align="center")
        desc_x = info_x
        desc_w = w - (info_x - x) - icon_size - round(6 * s)
        desc = f"{d.get('city', '')} • {d.get('desc', '')}"
        dw, dh = draw_text(cr, desc, desc_x, y + round(9 * s), 12 * s, t["text"], weight=600, max_w=desc_w)
        cities = cfg.get("weather_cities") if isinstance(cfg.get("weather_cities"), list) else []
        if len([c for c in cities if str(c).strip()]) >= 2:
            self._add_clickable(desc_x, y + round(5 * s), desc_w, dh + round(4 * s), app.cycle_weather_city)
        wind_part = ""
        if d.get("wind") is not None:
            wind_part = f" • Wind {d.get('wind')} {d.get('wind_unit', 'km/h')}"
        sub = f"Feels like {d.get('apparent', '--')}° • Humidity {d.get('humidity', '--')}%{wind_part}"
        draw_text(cr, sub, desc_x, y + round(9 * s) + dh + round(3 * s), 10.5 * s, self._muted(),
                  max_w=desc_w, max_lines=2)
        fy = y + round(68 * s)
        forecast = d.get("forecast") or []
        col_w = round(58 * s)
        for i, f in enumerate(forecast[:3]):
            fx = x + i * (col_w + round(6 * s))
            draw_text(cr, str(f.get("day", "")), fx + col_w / 2.0, fy, 9.5 * s, self._muted(),
                      weight="bold", align="center", spacing=1.0 * s)
            if f.get("min") is not None:
                txt = f"{f.get('temp')}°/{f.get('min')}°"
            else:
                txt = f"{f.get('temp')}°"
            draw_text(cr, txt, fx + col_w / 2.0, fy + round(15 * s), 13 * s, t["text"],
                      weight=700, align="center")
        return fy + round(34 * s)

    def _paint_todos(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        todos = app.data.get("todos")
        todos = todos if isinstance(todos, list) else []
        done = sum(1 for it in todos if it.get("done"))
        title = f"TO DO • {done}/{len(todos)}" if todos else "TO DO"
        y = self._draw_section_header(cr, x, y, w, title, [
            ("+", lambda: app.open_input("todo")),
            ("CLEAR", app.clear_done_todos),
        ])
        if not todos:
            draw_text(cr, "No tasks yet — press + to add one", x, y, 11 * s, self._muted(), italic=True)
            return y + round(22 * s)
        row_h = round(22 * s)
        for item in todos[:6]:
            iy = y
            done_flag = bool(item.get("done"))
            cb_size = 15 * s
            cy = iy + row_h / 2.0
            cx = x + round(10 * s)
            if done_flag:
                cr.arc(cx, cy, cb_size / 2.0, 0, math.pi * 2)
                cr.set_source_rgba(*rgba(t["accent"], 0.78))
                cr.fill()
                draw_text(cr, "✓", cx, cy - 7.5 * s, 10 * s, t["accent_fg"], weight=900, align="center")
            else:
                cr.arc(cx, cy, cb_size / 2.0, 0, math.pi * 2)
                cr.set_source_rgba(*rgba(t["accent"], 0.55))
                cr.set_line_width(1.5 * s)
                cr.stroke()
            tid = item.get("id")
            toggle_cb = (lambda tid=tid: app.toggle_todo(tid))
            text = str(item.get("text") or "")
            text_x = x + round(28 * s)
            right_reserve = round(44 * s)
            draw_text(cr, text, text_x, cy - 8 * s, 12 * s,
                      rgba(t["text"], 0.46) if done_flag else t["text"],
                      max_w=w - (text_x - x) - right_reserve, strikethrough=done_flag)
            self._add_clickable(x, iy, w - right_reserve, row_h, toggle_cb)
            # pin + delete
            px = x + w - round(38 * s)
            pin_label = "★" if item.get("pinned") else "☆"
            draw_text(cr, pin_label, px, cy - 8 * s, 11.5 * s,
                      t["accent"] if item.get("pinned") else rgba(t["text"], 0.32), align="center")
            self._add_clickable(px - round(10 * s), iy, round(20 * s), row_h,
                                (lambda tid=tid: app.pin_todo(tid)))
            dx = x + w - round(12 * s)
            draw_text(cr, "×", dx, cy - 9 * s, 14 * s, rgba(t["text"], 0.35), align="center")
            self._add_clickable(dx - round(10 * s), iy, round(20 * s), row_h,
                                (lambda tid=tid: app.delete_todo(tid)))
            y += row_h
        return y

    def _paint_lower_left(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        cur_y = y
        mpris = app.data.get("mpris") or {}
        playing = bool(mpris.get("playing"))
        if self._widget_on("lyrics") and playing and mpris.get("lyric"):
            self._paint_lyrics(cr, x, cur_y, w, mpris)
            cur_y = self._lyrics_bottom
            cur_y += round(8 * s)
        if self._widget_on("music"):
            cur_y = self._paint_now_playing(cr, x, cur_y, w, mpris)
            cur_y += round(12 * s)
        if self._widget_on("focus"):
            cur_y = self._paint_focus(cr, x, cur_y, w)
        return cur_y

    def _paint_lyrics(self, cr, x, y, w, mpris):
        s = self.s
        t = self._tokens()
        cy = y
        draw_text(cr, "SYNCED LYRICS", x, cy, 10 * s, self._muted())
        cy += round(15 * s)
        _, h = draw_text(cr, mpris.get("lyric") or "", x, cy, 15 * s, t["text"], weight=600,
                         max_w=w, max_lines=2, shadow=True)
        cy += h + round(2 * s)
        romaji = str(mpris.get("lyric_romaji") or "").strip()
        if romaji:
            _, hr = draw_text(cr, romaji, x, cy, 11 * s, t["accent"], weight=500,
                              max_w=w, max_lines=2, shadow=True)
            cy += hr + round(3 * s)
        if mpris.get("lyric_next"):
            _, h2 = draw_text(cr, mpris.get("lyric_next"), x, cy, 11 * s, self._muted(),
                              italic=True, max_w=w, max_lines=1, shadow=True)
            cy += h2
        self._lyrics_bottom = cy
        return cy

    def _paint_now_playing(self, cr, x, y, w, mpris):
        s = self.s
        t = self._tokens()
        app = self.app
        y = self._draw_section_header(cr, x, y, w, "NOW PLAYING")
        playing = bool(mpris.get("playing"))
        status = str(mpris.get("status") or "")
        last_track = mpris.get("last_track") if isinstance(mpris.get("last_track"), dict) else {}
        art_size = round(46 * s)
        art_path = mpris.get("art_path") or (last_track.get("art_path") if last_track else "")
        art_drawn = False
        if art_path and os.path.isfile(art_path):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(art_path, art_size, art_size, True)
                cr.save()
                round_rect(cr, x, y, art_size, art_size, 9 * s)
                cr.clip()
                Gdk.cairo_set_source_pixbuf(cr, pb, x, y)
                cr.paint()
                cr.restore()
                stroke_round(cr, x, y, art_size, art_size, 9 * s, t["accent"], 0.25)
                art_drawn = True
            except Exception:
                art_drawn = False
        if not art_drawn:
            fill_round(cr, x, y, art_size, art_size, 9 * s, t["accent"], 0.10)
            stroke_round(cr, x, y, art_size, art_size, 9 * s, t["accent"], 0.25)
            draw_text(cr, "♪", x + art_size / 2.0, y + round(8 * s), 24 * s, t["accent"], align="center")
        info_x = x + art_size + round(12 * s)
        info_w = w - art_size - round(12 * s)
        if playing:
            title = mpris.get("title") or "Unknown track"
            artist = mpris.get("artist") or ""
        elif last_track and last_track.get("title"):
            title = last_track.get("title") or ""
            artist = last_track.get("artist") or "Paused"
        else:
            title = "Player idle"
            artist = 'Open AI mic & say "play <song>"'
        draw_text(cr, title, info_x, y + round(1 * s), 13 * s, t["text"], weight=700, max_w=info_w,
                  shadow=True)
        draw_text(cr, artist, info_x, y + round(19 * s), 11 * s, self._muted(), max_w=info_w)
        # Controls row
        cy = y + round(40 * s)
        pos = app.mpris_pos()
        total = float(mpris.get("len") or 0)
        btn_r = round(11 * s)
        ty = cy + round(8 * s)
        draw_text(cr, fmt_time(pos), info_x, cy, 10.5 * s, self._muted())
        px = info_x + round(38 * s)
        # prev
        draw_text(cr, "⏮", px, cy - 1 * s, 14 * s, t["text"], align="center")
        self._add_clickable(px - 13 * s, cy - 8 * s, 26 * s, 24 * s,
                            lambda: app.media_action("Previous"))
        px += round(24 * s)
        # play / pause
        fill_round(cr, px - 14 * s, cy - 6 * s, 28 * s, 22 * s, 7 * s, t["accent"], 0.14)
        stroke_round(cr, px - 14 * s, cy - 6 * s, 28 * s, 22 * s, 7 * s, t["accent"], 0.28)
        draw_text(cr, "⏸" if playing else "▶", px, cy - 3 * s, 13 * s, t["text"], align="center")
        self._add_clickable(px - 16 * s, cy - 8 * s, 32 * s, 26 * s,
                            lambda: app.media_action("PlayPause"))
        px += round(28 * s)
        # next
        draw_text(cr, "⏭", px, cy - 1 * s, 14 * s, t["text"], align="center")
        self._add_clickable(px - 13 * s, cy - 8 * s, 26 * s, 24 * s,
                            lambda: app.media_action("Next"))
        px += round(24 * s)
        if total > 0:
            draw_text(cr, fmt_time(total), px, cy, 10.5 * s, self._muted())
            px += round(38 * s)
        else:
            fill_round(cr, px, cy + round(1 * s), round(34 * s), round(14 * s), 5 * s, t["accent"], 0.16)
            stroke_round(cr, px, cy + round(1 * s), round(34 * s), round(14 * s), 5 * s, t["accent"], 0.55)
            draw_text(cr, "LIVE", px + round(17 * s), cy + round(3 * s), 9 * s, t["accent"],
                      weight=800, align="center", spacing=0.8 * s)
            px += round(40 * s)
        # Equalizer
        eq_x = min(info_x + info_w - round(34 * s), px + round(4 * s))
        eq_y = cy + round(16 * s)
        t_now = time.monotonic()
        for i in range(5):
            if playing:
                bh = 4 + abs(math.sin(t_now * 5.5 + i * 1.15)) * 10
            else:
                bh = 3.0
            fill_round(cr, eq_x + i * round(6 * s), eq_y - bh * s, round(3 * s), max(2.0, bh * s),
                       round(1.5 * s), t["accent"])
        # Progress bar
        by = y + round(76 * s)
        bar_w = max(round(120 * s), min(round(240 * s), w - round(4 * s)))
        bar_h = max(3.0, 3 * s)
        fill_round(cr, x, by, bar_w, bar_h, bar_h / 2.0, t["text"], 0.13)
        frac = min(1.0, max(0.0, (pos / total) if (playing and total > 0) else 0.0))
        if frac > 0:
            fill_round(cr, x, by, bar_w * frac, bar_h, bar_h / 2.0, t["accent"])
        if total > 0:
            def _seek(ev_x, _x=x, _bw=bar_w, _total=total):
                pct = max(0.0, min(1.0, (ev_x - _x) / _bw))
                app.media_action("SeekTo", str(int(round(pct * _total))))
            self._seekable = (x - 4 * s, by - 7 * s, bar_w + 8 * s, 18 * s, _seek)
        return by + round(12 * s)

    def _paint_focus(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        y = self._draw_section_header(cr, x, y, w, "FOCUS TIMER", [
            ("↻", app.focus_reset),
        ])
        f = app.focus
        time_txt = fmt_time(f.get("secs", 0))
        tw, th = draw_text(cr, time_txt, x, y - round(2 * s), 24 * s, t["accent"], weight=700)
        nx = x + tw + round(10 * s)
        if f.get("count_today"):
            draw_text(cr, f"×{f['count_today']} today", nx, y + round(8 * s), 10.5 * s, self._muted())
        # Mode chip
        mode = f.get("mode", "focus")
        mode_label = "Focus" if mode == "focus" else "Break"
        chip_w, chip_h = round(58 * s), round(26 * s)
        mx = x + w - chip_w - round(38 * s)
        my = y - round(1 * s)
        fill_round(cr, mx, my, chip_w, chip_h, 7 * s, t["accent"], 0.12)
        stroke_round(cr, mx, my, chip_w, chip_h, 7 * s, t["accent"], 0.28)
        draw_text(cr, mode_label, mx + chip_w / 2.0, my + round(5 * s), 11.5 * s, t["text"],
                  weight=600, align="center")
        self._add_clickable(mx, my, chip_w, chip_h, app.focus_toggle_mode)
        # Play / pause
        bx = x + w - round(16 * s)
        fill_round(cr, bx - 12 * s, my, 26 * s, chip_h, 7 * s, t["accent"], 0.12)
        stroke_round(cr, bx - 12 * s, my, 26 * s, chip_h, 7 * s, t["accent"], 0.28)
        draw_text(cr, "⏸" if f.get("running") else "▶", bx + 1 * s, my + round(4 * s), 13 * s,
                  t["text"], align="center")
        self._add_clickable(bx - 15 * s, my, 32 * s, chip_h, app.focus_toggle)
        return y + round(34 * s)

    def _paint_upper_right(self, cr, x, y, w):
        s = self.s
        cur_y = y
        if self._widget_on("notifications"):
            cur_y = self._paint_notifications(cr, x, cur_y, w)
            if cur_y > y:
                cur_y += round(18 * s)
        if self._widget_on("agenda"):
            cur_y = self._paint_agenda(cr, x, cur_y, w) + round(18 * s)
        if self._widget_on("system"):
            cur_y = self._paint_system(cr, x, cur_y, w)
        return cur_y

    def _paint_notifications(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        notifs = app.data.get("notifications")
        notifs = notifs if isinstance(notifs, list) else []
        if not notifs:
            return y
        actions = [("CLEAR", app.clear_notifications)]
        if app.swaync_available():
            actions.insert(0, ("DND", app.toggle_dnd))
        cy = self._draw_section_header(cr, x, y, w, "NOTIFICATIONS", actions)
        for n in notifs[:4]:
            nid = n.get("id")
            card_h = round(46 * s)
            if n.get("body"):
                card_h = round(58 * s)
            self._glass(cr, x, cy, w, card_h, 11 * s, alpha_add=0.12)
            draw_text(cr, "•", x + round(13 * s), cy + round(6 * s), 18 * s, t["accent"])
            draw_text(cr, f"{n.get('app', 'System')} • {n.get('time', '')}", x + round(26 * s),
                      cy + round(7 * s), 9.5 * s, self._muted(), max_w=w - round(64 * s))
            draw_text(cr, n.get("title") or "Notification", x + round(26 * s), cy + round(21 * s),
                      12 * s, t["text"], weight=600, max_w=w - round(64 * s))
            if n.get("body"):
                draw_text(cr, n.get("body"), x + round(26 * s), cy + round(37 * s), 10 * s,
                          self._muted(), max_w=w - round(64 * s))
            gx = x + w - round(14 * s)
            draw_text(cr, "×", gx, cy + round(10 * s), 14 * s, rgba(t["text"], 0.45), align="center")
            self._add_clickable(gx - round(11 * s), cy + round(2 * s), round(24 * s), round(24 * s),
                                (lambda nid=nid: app.delete_notification(nid)))
            cy += card_h + round(5 * s)
        return cy

    def _paint_agenda(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        d = app.data.get("agenda") or {}
        y = self._draw_section_header(cr, x, y, w, "AGENDA", [
            ("+", lambda: app.open_input("agenda")),
        ])
        events = d.get("events") if isinstance(d, dict) else None
        if not d.get("available") or not events:
            draw_text(cr, "No upcoming events", x, y, 11 * s, self._muted(), italic=True)
            return y + round(20 * s)
        now_dt = time.localtime()
        now_min = now_dt.tm_hour * 60 + now_dt.tm_min
        badge_assigned = False
        row_h = round(22 * s)
        time_w = round(76 * s)
        for ev in events[:5]:
            past = bool(ev.get("past"))
            time_str = str(ev.get("time") or "")
            draw_text(cr, time_str, x, y + round(3 * s), 12 * s,
                      rgba(t["muted"], 0.65) if past else t["accent"], weight=700, max_w=time_w)
            title_x = x + time_w + round(6 * s)
            reserve = round(88 * s) if ev.get("id") else 0
            draw_text(cr, ev.get("summary") or "", title_x, y + round(3 * s), 12 * s,
                      rgba(t["text"], 0.45) if past else t["text"],
                      max_w=w - time_w - round(6 * s) - reserve)
            badge = ""
            if not past and not badge_assigned:
                import re as _re
                m = _re.match(r"^(\d{1,2}):(\d{2})(?:\s*(AM|PM))?$", time_str.strip(), _re.I)
                if m:
                    hh, mm = int(m.group(1)), int(m.group(2))
                    ampm = (m.group(3) or "").upper()
                    if ampm == "PM" and hh < 12:
                        hh += 12
                    if ampm == "AM" and hh == 12:
                        hh = 0
                    diff = (hh * 60 + mm) - now_min
                    if diff >= -15:
                        if diff <= 0:
                            badge = "now"
                        else:
                            h, rem = divmod(diff, 60)
                            badge = (f"in {h}h {rem}m" if h and rem else (f"in {h}h" if h else f"in {rem}m"))
            if badge:
                draw_text(cr, badge, x + w - round(20 * s), y + round(4 * s), 10 * s, t["accent"],
                          weight=600, align="right")
                badge_assigned = True
            if ev.get("id"):
                gx = x + w - round(8 * s)
                draw_text(cr, "×", gx, y + round(3 * s), 13 * s, rgba(t["text"], 0.35), align="center")
                self._add_clickable(gx - round(10 * s), y, round(22 * s), row_h,
                                    (lambda eid=ev.get("id"): app.delete_agenda(eid)))
            y += row_h
        return y

    def _paint_system(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        d = app.data.get("system") or {}
        y = self._draw_section_header(cr, x, y, w, "SYSTEM", [
            ("↗", app.open_system_monitor),
        ])
        label_w = round(66 * s)
        track_w = min(round(185 * s), w - label_w - round(62 * s))
        val_w = round(56 * s)
        pct_keys = [("cpu", "CPU"), ("mem", "Memory"), ("disk", "Disk"), ("net", "Network")]
        if isinstance(d.get("gpu"), (int, float)):
            pct_keys.insert(2, ("gpu", "GPU"))
        row_h = round(24 * s)
        for key, label in pct_keys:
            pct = max(0, min(100, d.get(key) or 0))
            draw_text(cr, label, x, y + round(5 * s), 11.5 * s, self._muted())
            ty = y + round(11 * s)
            fill_round(cr, x + label_w, ty, track_w, max(3.0, 3 * s), max(1.5, 1.5 * s), t["text"], 0.13)
            if pct > 0:
                fill_round(cr, x + label_w, ty, track_w * pct / 100.0, max(3.0, 3 * s),
                           max(1.5, 1.5 * s), t["accent"])
            draw_text(cr, f"{int(pct)}%", x + w, y + round(5 * s), 11.5 * s, t["text"], weight=600,
                      align="right")
            y += row_h
            if key == "net":
                draw_text(cr, f"↓ {d.get('rx_mbs', 0)} MB/s   ↑ {d.get('tx_mbs', 0)} MB/s",
                          x + w, y - round(4 * s), 10.5 * s, self._muted(), align="right")
                y += round(14 * s)
        # Battery
        has_bat = isinstance(d.get("battery"), (int, float))
        if has_bat:
            bat = max(0, min(100, d.get("battery") or 0))
            st = str(d.get("battery_status") or "").lower()
            chg = st == "charging" or bool(d.get("ac_online"))
            draw_text(cr, "Battery", x, y + round(5 * s), 11.5 * s, self._muted())
            ty = y + round(11 * s)
            fill_round(cr, x + label_w, ty, track_w, max(3.0, 3 * s), max(1.5, 1.5 * s), t["text"], 0.13)
            if bat > 0:
                fill_round(cr, x + label_w, ty, track_w * bat / 100.0, max(3.0, 3 * s),
                           max(1.5, 1.5 * s), t["accent"])
            draw_text(cr, f"{round(bat)}%⚡" if chg else f"{round(bat)}%", x + w, y + round(5 * s),
                      11.5 * s, t["accent"] if chg else t["text"], weight=600, align="right")
            y += row_h
        elif isinstance(d.get("battery"), str):
            draw_text(cr, "Battery", x, y + round(5 * s), 11.5 * s, self._muted())
            draw_text(cr, "AC", x + w, y + round(5 * s), 11.5 * s, t["text"], align="right")
            y += row_h
        parts = []
        if isinstance(d.get("temp_c"), (int, float)):
            parts.append(f"Temp {d['temp_c']}°C")
        if d.get("uptime"):
            parts.append(f"Up {d['uptime']}")
        if parts:
            draw_text(cr, " • ".join(parts), x, y + round(2 * s), 11 * s, self._muted())
            y += round(18 * s)
        return y

    def _paint_lower_right(self, cr, x, y, w):
        s = self.s
        cur_y = y
        if self._widget_on("notes"):
            cur_y = self._paint_notes(cr, x, cur_y, w) + round(16 * s)
        if self._widget_on("github"):
            cur_y = self._paint_github(cr, x, cur_y, w) + round(16 * s)
        if self._widget_on("rss"):
            cur_y = self._paint_rss(cr, x, cur_y, w)
        return cur_y

    def _paint_notes(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        y = self._draw_section_header(cr, x, y, w, "QUICK NOTES")
        notes = app.data.get("notes")
        notes = notes if isinstance(notes, list) else []
        if not notes:
            draw_text(cr, "No notes yet", x, y, 11 * s, self._muted(), italic=True)
            y += round(20 * s)
        else:
            row_h = round(22 * s)
            for it in notes[:4]:
                draw_text(cr, it.get("text") or "", x, y + round(3 * s), 12 * s, t["text"],
                          max_w=w - round(24 * s))
                gx = x + w - round(10 * s)
                draw_text(cr, "×", gx, y + round(3 * s), 13 * s, rgba(t["text"], 0.35), align="center")
                self._add_clickable(gx - round(10 * s), y, round(22 * s), row_h,
                                    (lambda nid=it.get("id"): app.delete_note(nid)))
                y += row_h
        # add pill
        pill_h = round(26 * s)
        cr.save()
        round_rect(cr, x, y, w, pill_h, 8 * s)
        cr.set_source_rgba(*rgba(t["text"], 0.055))
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(t["text"], 0.34))
        cr.set_line_width(1.2)
        cr.set_dash([4 * s, 3 * s])
        cr.stroke()
        cr.restore()
        draw_text(cr, "+ Add a note...", x + round(10 * s), y + round(6 * s), 11.5 * s, self._muted(), family=FONT_HAND)
        self._add_clickable(x, y, w, pill_h, lambda: app.open_input("note"))
        return y + pill_h

    def _paint_github(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        d = app.data.get("github") or {}
        cfg = self._cfg()
        actions = []
        if cfg.get("github_username"):
            actions.append(("↗", app.open_github_profile))
        y = self._draw_section_header(cr, x, y, w, "GITHUB • CONTRIBUTIONS", actions)
        if not d.get("available"):
            draw_text(cr, d.get("reason") or "GitHub data unavailable", x, y, 11 * s,
                      self._muted(), italic=True, max_w=w)
            return y + round(22 * s)
        cells = d.get("cells") or []
        cols = max(1, math.ceil(len(cells) / 7.0))
        cell = 10 * s
        gap = 3 * s
        day_w = round(30 * s)
        grid_x = x + day_w
        grid_y = y
        day_labels = ["Mon.", "Tue.", "Wed.", "Thu.", "Fri.", "Sat.", "Sun."]
        for r, lbl in enumerate(day_labels):
            draw_text(cr, lbl, x + day_w - round(5 * s), grid_y + r * (cell + gap) - 1 * s, 8.5 * s,
                      self._muted(), align="right")
        # Keep the grid within the column width; compress spacing if needed.
        avail = w - day_w - round(150 * s)
        max_cols = max(1, int(avail // (cell + gap)))
        col_step = cell + gap
        if cols > max_cols:
            col_step = max(cell + 1.5 * s, (w - day_w - round(150 * s)) / cols)
        for c in range(cols):
            for r in range(7):
                idx = c * 7 + r
                if idx >= len(cells):
                    break
                lvl = int(cells[idx] or 0)
                lvl = max(0, min(4, lvl))
                if lvl == 0:
                    col, alpha = t["text"], 0.09
                elif lvl == 1:
                    col, alpha = t["accent"], 0.25
                elif lvl == 2:
                    col, alpha = t["accent"], 0.50
                elif lvl == 3:
                    col, alpha = t["accent"], 0.78
                else:
                    col, alpha = t["accent"], 1.0
                fill_round(cr, grid_x + c * col_step, grid_y + r * (cell + gap), cell, cell,
                           max(1.5, 2 * s), col, alpha)
        stats_x = grid_x + cols * col_step + round(12 * s)
        stats_w = x + w - stats_x
        if stats_w > round(70 * s):
            draw_text(cr, str(d.get("total", 0)), stats_x, grid_y - round(2 * s), 30 * s, t["text"],
                      weight=800)
            draw_text(cr, "contributions this year", stats_x, grid_y + round(34 * s), 11 * s,
                      self._muted(), max_w=stats_w)
            sy = grid_y + round(50 * s)
            if d.get("streak"):
                draw_text(cr, f"Best streak: {d.get('streak')} days", stats_x, sy, 11.5 * s,
                          self._muted(), max_w=stats_w)
                sy += round(16 * s)
            if d.get("repos") is not None:
                draw_text(cr, f"{d.get('repos')} public repos", stats_x, sy, 11.5 * s,
                          self._muted(), max_w=stats_w)
        return grid_y + 7 * (cell + gap) + round(2 * s)

    def _paint_rss(self, cr, x, y, w):
        s = self.s
        t = self._tokens()
        app = self.app
        d = app.data.get("rss") or {}
        source = d.get("source") or self._cfg().get("rss_source_label") or "RSS"
        title = f"TECH NEWS • {str(source).upper()}"[:42]
        y = self._draw_section_header(cr, x, y, w, title, [
            ("↻", lambda: app.refresh_widget("rss", force=True)),
        ])
        items = d.get("items") if isinstance(d, dict) else None
        if not d.get("available") or not items:
            draw_text(cr, f"Feed unavailable ({source})", x, y, 11 * s, self._muted(), italic=True)
            return y + round(22 * s)
        row_h = round(22 * s)
        for it in items[:4]:
            iy = y
            draw_text(cr, str(it.get("time") or ""), x, iy + round(3 * s), 11 * s, t["accent"],
                      weight=600, max_w=round(44 * s))
            tx = x + round(48 * s)
            draw_text(cr, it.get("title") or "", tx, iy + round(3 * s), 11.5 * s, t["text"],
                      max_w=w - round(48 * s))
            if it.get("url"):
                self._add_clickable(x, iy, w, row_h, (lambda url=it["url"]: app.open_url(url)))
            y += row_h
        draw_text(cr, f"Source: {source}", x + w, y + round(1 * s), 11 * s, self._muted(), align="right")
        return y + round(20 * s)

    def _paint_ai_box(self, cr, lay):
        s = self.s
        t = self._tokens()
        app = self.app
        x, y, w, h = self._ai_rect()
        self._glass(cr, x, y, w, h, 14 * s)
        draw_text(cr, "AI ASSISTANT • FREELLM", x + round(16 * s), y + round(11 * s), 10 * s,
                  self._muted(), weight="bold", spacing=2.0 * s)
        draw_text(cr, "click to open chat", x + w - round(16 * s), y + round(11 * s), 9.5 * s,
                  rgba(t["accent"], 0.8), align="right")
        ai = app.ai
        body_y = y + round(32 * s)
        max_w = w - round(32 * s)
        if ai.get("status"):
            draw_text(cr, "● " + str(ai.get("status")), x + round(16 * s), body_y, 11.5 * s,
                      t["accent"], weight=600, max_w=max_w, max_lines=2)
        elif ai.get("last_reply"):
            last_user = ""
            for msg in reversed(ai.get("history") or []):
                if msg.get("role") == "user":
                    last_user = msg.get("content") or ""
                    break
            if last_user:
                draw_text(cr, "You: " + last_user, x + round(16 * s), body_y, 10.5 * s,
                          self._muted(), max_w=max_w)
                body_y += round(16 * s)
            draw_text(cr, "AI: " + str(ai.get("last_reply")), x + round(16 * s), body_y, 12 * s,
                      t["text"], max_w=max_w, max_lines=2)
        else:
            draw_text(cr, "Ask FreeLLM anything — say \"play music\", set timers, or control your desktop.",
                      x + round(16 * s), body_y, 12 * s, self._muted(), max_w=max_w, max_lines=2)
        # Input hint pill
        pill_y = y + h - round(30 * s)
        pill_h = round(22 * s)
        fill_round(cr, x + round(16 * s), pill_y, w - round(32 * s), pill_h, 8 * s, t["text"], 0.06)
        stroke_round(cr, x + round(16 * s), pill_y, w - round(32 * s), pill_h, 8 * s, t["text"], 0.34)
        draw_text(cr, "Ask FreeLLM...", x + round(28 * s), pill_y + round(4 * s), 11.5 * s, self._muted())
        draw_text(cr, "🖂", x + w - round(30 * s), pill_y + round(3 * s), 12 * s, t["accent"], align="center")
        self._add_clickable(x, y, w, h, app.open_ai)

    def _paint_toast(self, cr):
        app = self.app
        now = time.monotonic()
        if not app.toast or now >= app.toast_until:
            return
        s = self.s
        t = self._tokens()
        text = str(app.toast)
        fade = min(1.0, max(0.0, (app.toast_until - now) / 0.5))
        tw = self._measure(cr, text, 12 * s, 600)
        w = tw + 36 * s
        h = round(34 * s)
        lay = self._layout()
        x = (self.W - w) / 2.0
        y = self.H - lay["rail_h"] - round(240 * s)
        self._glass(cr, x, y, w, h, 10 * s)
        draw_text(cr, text, self.W / 2.0, y + round(9 * s), 12 * s, t["text"], weight=600,
                  align="center", alpha=fade)

    # ------------------------------------------------------------- draw: moss
    def _moss_bbox(self):
        app = self.app
        moss = getattr(app, "moss", None)
        if moss is None or not self._widget_on("moss"):
            return None
        s = self.s * app.moss_cfg["scale"]
        x, y = moss.x, moss.y
        return (x - 34 * s, y - 54 * s, x + 96 * s, y + 56 * s)

    def _paint_moss(self, cr):
        app = self.app
        moss = getattr(app, "moss", None)
        if moss is None or not self._widget_on("moss"):
            return
        s = self.s * app.moss_cfg["scale"]
        now = time.monotonic()
        mpris = app.data.get("mpris") or {}
        env = {
            "reduced": False,
            "hovered": bool(self.pointer and moss.contains(self.pointer[0], self.pointer[1], s)),
            "playing": bool(mpris.get("playing")),
            "focus_running": bool(app.focus.get("running") and app.focus.get("mode") == "focus"),
            "weather": app.data.get("weather") or {},
            "cpu": (app.data.get("system") or {}).get("cpu", 0),
            "bond": app.moss_bond,
        }
        moss.draw(cr, moss.x, moss.y, s, now, app.moss_cfg, env)

    def queue_moss_draw(self):
        rects = [r for r in (self._last_moss_rect, self._moss_bbox()) if r]
        if not rects:
            self.queue_draw()
            return
        x1 = min(r[0] for r in rects) - 4
        y1 = min(r[1] for r in rects) - 4
        x2 = max(r[2] for r in rects) + 4
        y2 = max(r[3] for r in rects) + 4
        self.queue_draw_area(int(x1), int(y1), int(x2 - x1), int(y2 - y1))

    # ---------------------------------------------------------------- tick
    def tick_moss(self, dt):
        app = self.app
        moss = getattr(app, "moss", None)
        if moss is None:
            return False
        now = time.monotonic()
        mpris = app.data.get("mpris") or {}
        moss.update(dt, now, cfg=app.cfg, playing=bool(mpris.get("playing")),
                    focus_running=bool(app.focus.get("running")),
                    pointer=self.pointer, reduced=False, allow_roam=moss.mood != "thinking")
        self.queue_moss_draw()
        return True

    # ------------------------------------------------------------- input events
    def _moss_hit(self, x, y):
        app = self.app
        moss = getattr(app, "moss", None)
        if moss is None or not self._widget_on("moss"):
            return False
        s = self.s * app.moss_cfg["scale"]
        return moss.contains(x, y, s)

    def _update_input_shape(self):
        gdkwin = self.get_window()
        if gdkwin is None:
            return
        import cairo as _c
        region = _c.Region()
        for c in self.clickables:
            try:
                region.union(_c.RectangleInt(int(c["x"]), int(c["y"]), int(math.ceil(c["w"])), int(math.ceil(c["h"]))))
            except Exception:
                pass
        seek = getattr(self, "_seekable", None)
        if seek:
            try:
                region.union(_c.RectangleInt(int(seek[0]), int(seek[1]), int(math.ceil(seek[2])), int(math.ceil(seek[3]))))
            except Exception:
                pass
        mb = self._moss_bbox()
        if mb:
            try:
                region.union(_c.RectangleInt(int(mb[0]) - 60, int(mb[1]) - 30,
                                             int(mb[2] - mb[0]) + 120, int(mb[3] - mb[1]) + 50))
            except Exception:
                pass
        try:
            gdkwin.input_shape_combine_region(region, 0, 0)
            self._input_region = region
        except Exception:
            pass

    def on_button_press(self, _widget, event):
        x, y = event.x, event.y
        now = time.monotonic()
        if self._moss_hit(x, y):
            moss = self.app.moss
            if event.button == 3:
                self.app.open_panel("moss", at=(int(x), int(y)))
                return True
            if event.button != 1:
                return False
            double = (now - self._last_click_time) < 0.36 and abs(x - self._last_click_pos[0]) < 14 and abs(y - self._last_click_pos[1]) < 14
            self._last_click_time = now
            self._last_click_pos = (x, y)
            self._moss_press = (x, y, now)
            if double:
                self.app.moss_berry(now)
                self._moss_press = None
                return True
            if getattr(moss, "sleeping", False):
                self.app.feel_moss("wake")
            else:
                self.app.wake_moss()
            return True
        # Seek bar uses absolute coordinates
        seek = getattr(self, "_seekable", None)
        if seek and event.button == 1:
            sx, sy, sw, sh, cb = seek
            if sx <= x <= sx + sw and sy <= y <= sy + sh:
                cb(x)
                return True
        for c in reversed(self.clickables):
            if c["x"] <= x <= c["x"] + c["w"] and c["y"] <= y <= c["y"] + c["h"]:
                try:
                    c["cb"]()
                except Exception as exc:
                    print(f"[vaverui] click handler failed: {exc}")
                return True
        return False

    def on_motion(self, _widget, event):
        self.pointer = (event.x, event.y)
        if self._moss_press is not None and (event.state & Gdk.ModifierType.BUTTON1_MASK):
            px, py, t0 = self._moss_press
            if not self._moss_dragging and (abs(event.x - px) > 5 or abs(event.y - py) > 5):
                self._moss_dragging = True
                moss = self.app.moss
                s = self.s * self.app.moss_cfg["scale"]
                if getattr(self.app, "moss_docked", True):
                    self.app.moss_set_docked(False, save=True, recenter=False)
                moss.grab(event.x, event.y, s)
            if self._moss_dragging:
                moss = self.app.moss
                s = self.s * self.app.moss_cfg["scale"]
                moss.drag_to(event.x, event.y, s)
                self.queue_moss_draw()
        return False

    def on_button_release(self, _widget, event):
        if self._moss_press is not None:
            now = time.monotonic()
            if self._moss_dragging:
                self.app.moss_release(now)
            else:
                self.app.moss_pet(now)
            self._moss_press = None
            self._moss_dragging = False
            return True
        return False

    def on_leave(self, _widget, _event):
        self.pointer = None
        return False
