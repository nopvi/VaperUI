"""Small GTK3 helpers shared by the rail, popovers and preferences window."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

# Symbolic icon fallbacks: the first icon that exists in the active theme wins.
ICON_FALLBACKS = {
    "launcher": ["view-app-grid-symbolic", "view-grid-symbolic", "system-run-symbolic",
                 "application-x-executable-symbolic"],
    "show_desktop": ["user-desktop-symbolic", "video-display-symbolic", "computer-symbolic"],
    "ai": ["audio-input-microphone-symbolic", "audio-input-microphone"],
    "volume_high": ["audio-volume-high-symbolic", "audio-volume-high"],
    "volume_medium": ["audio-volume-medium-symbolic", "audio-volume-high-symbolic"],
    "volume_low": ["audio-volume-low-symbolic", "audio-volume-muted-symbolic"],
    "volume_muted": ["audio-volume-muted-symbolic", "audio-volume-muted"],
    "wifi": ["network-wireless-signal-excellent-symbolic", "network-wireless-symbolic",
             "network-wireless-signal-good-symbolic"],
    "wifi_off": ["network-wireless-offline-symbolic", "network-wireless-signal-none-symbolic",
                 "network-wireless-symbolic"],
    "bt": ["bluetooth-active-symbolic", "bluetooth-symbolic", "bluetooth"],
    "bt_off": ["bluetooth-disabled-symbolic", "bluetooth-symbolic", "bluetooth"],
    "battery": ["battery-level-100-symbolic", "battery-full-symbolic", "battery-symbolic"],
    "theme": ["preferences-desktop-theme-symbolic", "preferences-desktop-symbolic",
              "applications-graphics-symbolic", "preferences-system-symbolic"],
    "hub": ["open-menu-symbolic", "emblem-system-symbolic"],
    "power": ["system-shutdown-symbolic", "system-shutdown"],
    "apps": ["view-app-grid-symbolic", "view-grid-symbolic", "application-x-executable-symbolic"],
    "tune": ["applications-engineering-symbolic", "system-run-symbolic"],
    "home": ["go-home-symbolic", "user-home-symbolic"],
    "settings": ["preferences-system-symbolic", "preferences-system"],
    "link": ["emblem-symbolic-link-symbolic", "web-browser-symbolic", "network-wireless-symbolic"],
    "copy": ["edit-copy-symbolic", "edit-copy"],
    "refresh": ["view-refresh-symbolic", "view-refresh"],
    "brightness": ["display-brightness-symbolic", "display-brightness"],
    "record": ["media-record-symbolic", "media-record"],
    "play": ["media-playback-start-symbolic", "media-playback-start"],
    "pause": ["media-playback-pause-symbolic", "media-playback-pause"],
    "stop": ["media-playback-stop-symbolic", "media-playback-stop"],
    "next": ["go-next-symbolic", "go-next"],
    "prev": ["go-previous-symbolic", "go-previous"],
    "up": ["go-up-symbolic", "pan-up-symbolic"],
    "down": ["go-down-symbolic", "pan-down-symbolic"],
    "pan_up": ["pan-up-symbolic", "go-up-symbolic"],
    "pan_down": ["pan-down-symbolic", "go-down-symbolic"],
    "ok": ["emblem-ok-symbolic", "object-select-symbolic", "gtk-apply"],
    "back": ["edit-undo-symbolic", "go-previous-symbolic"],
    "clear": ["edit-clear-all-symbolic", "user-trash-symbolic", "edit-clear-symbolic"],
    "minimize": ["window-minimize-symbolic", "window-minimize"],
    "close": ["window-close-symbolic", "window-close"],
    "add": ["list-add-symbolic", "list-add"],
    "remove": ["list-remove-symbolic", "list-remove"],
    "select": ["object-select-symbolic", "emblem-ok-symbolic"],
    "star": ["starred-symbolic", "starred"],
    "cancel": ["process-stop-symbolic", "process-stop"],
    "speakers": ["audio-speakers-symbolic", "audio-speakers"],
    "lock": ["system-lock-screen-symbolic", "changes-prevent-symbolic", "system-lock-screen"],
    "logout": ["system-log-out-symbolic", "application-exit-symbolic", "system-log-out"],
    "suspend": ["weather-clear-night-symbolic", "night-light-symbolic", "weather-clear-night"],
    "restart": ["system-reboot-symbolic", "view-refresh-symbolic", "system-reboot"],
    "app": ["application-x-executable-symbolic", "application-x-executable"],
    "docker": ["applications-engineering-symbolic", "system-run-symbolic"],
    "smarthome": ["go-home-symbolic", "user-home-symbolic"],
    "notifications": ["notifications-symbolic", "preferences-system-notifications-symbolic"],
}

_cache = {}


def resolve_icon(names):
    if isinstance(names, str):
        names = ICON_FALLBACKS.get(names, [names])
    try:
        theme = Gtk.IconTheme.get_default()
    except Exception:
        theme = None
    if theme is not None:
        for n in names:
            try:
                if theme.has_icon(n):
                    return n
            except Exception:
                pass
    return names[0] if names else "application-x-executable-symbolic"


def icon_image(names, size=16):
    img = Gtk.Image.new_from_icon_name(resolve_icon(names), Gtk.IconSize.BUTTON)
    try:
        img.set_pixel_size(int(size))
    except Exception:
        pass
    return img


def set_icon(img, names, size=16):
    try:
        img.set_from_icon_name(resolve_icon(names), Gtk.IconSize.BUTTON)
        img.set_pixel_size(int(size))
    except Exception:
        pass


def make_button(icon_names, size=16, classes=(), on_click=None, tooltip=None, label=None):
    btn = Gtk.Button()
    for c in classes:
        if c:
            btn.get_style_context().add_class(c)
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    if label is not None:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if icon_names:
            box.pack_start(icon_image(icon_names, size), False, False, 0)
        lbl = Gtk.Label(label=label)
        box.pack_start(lbl, True, True, 0)
        btn.add(box)
    elif icon_names:
        btn.add(icon_image(icon_names, size))
    if tooltip:
        btn.set_tooltip_text(tooltip)
    if on_click:
        btn.connect("clicked", lambda _b: on_click())
    return btn


def item_button(label, on_click=None, icon_names=None, icon_size=15, danger=False):
    btn = Gtk.Button()
    btn.get_style_context().add_class("fm-item")
    if danger:
        btn.get_style_context().add_class("fm-item-danger")
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    if icon_names:
        ic = icon_image(icon_names, icon_size)
        ic.set_valign(Gtk.Align.CENTER)
        box.pack_start(ic, False, False, 0)
    lbl = Gtk.Label(label=str(label), xalign=0.0)
    lbl.set_hexpand(True)
    box.pack_start(lbl, True, True, 0)
    btn.add(box)
    if on_click:
        btn.connect("clicked", lambda _b: on_click())
    return btn


def label(text="", classes=(), xalign=0.0, wrap=False, max_width=None):
    lbl = Gtk.Label(label=str(text or ""))
    lbl.set_xalign(xalign)
    if wrap:
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
    if max_width:
        lbl.set_max_width_chars(int(max_width))
    for c in classes:
        if c:
            lbl.get_style_context().add_class(c)
    return lbl


def clear_container(container):
    for child in list(container.get_children()):
        try:
            container.remove(child)
            child.destroy()
        except Exception:
            pass


def add_class(widget, *classes):
    ctx = widget.get_style_context()
    for c in classes:
        if c:
            ctx.add_class(c)


def remove_class(widget, *classes):
    ctx = widget.get_style_context()
    for c in classes:
        if c:
            ctx.remove_class(c)


def make_progress(width=110, height=5):
    """A tiny CSS-styled progress meter; returns (outer, fill, set_fraction)."""
    outer = Gtk.Box()
    outer.get_style_context().add_class("fm-meter-track")
    outer.set_size_request(int(width), int(height))
    outer.set_valign(Gtk.Align.CENTER)
    fill = Gtk.Box()
    fill.get_style_context().add_class("fm-meter-fill")
    fill.set_size_request(0, int(height))
    outer.pack_start(fill, False, False, 0)

    def set_fraction(frac):
        frac = max(0.0, min(1.0, float(frac or 0)))
        fill.set_size_request(int(round(width * frac)), int(height))

    return outer, fill, set_fraction


def make_status_dot(on=True, danger=False):
    dot = Gtk.Box()
    dot.set_size_request(9, 9)
    dot.set_valign(Gtk.Align.CENTER)
    if danger:
        dot.get_style_context().add_class("fm-danger-dot")
    else:
        dot.get_style_context().add_class("fm-dot-on" if on else "fm-dot-off")
    return dot
