"""Hyprland, wallpaper and desktop integration helpers.

Every compositor interaction goes through ``hyprctl``.  Nothing here touches
Hyprland configuration files; keybind/autostart integration is handled by the
installer/uninstaller instead.
"""

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import __version__
from .config import CACHE_DIR, ROOT_DIR


def hyprctl(*args, timeout=1.5):
    try:
        res = subprocess.run(
            ["hyprctl", *[str(a) for a in args]],
            capture_output=True, text=True, timeout=timeout,
        )
        if res.returncode != 0:
            return ""
        return res.stdout.strip()
    except Exception:
        return ""


def hyprctl_json(*args, timeout=1.5):
    out = hyprctl("-j", *args, timeout=timeout)
    if not out:
        return None
    try:
        return json.loads(out)
    except Exception:
        return None


def is_hyprland_running():
    if not shutil.which("hyprctl"):
        return False
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return False
    return bool(hyprctl("version", timeout=1.0))


def get_monitors():
    data = hyprctl_json("monitors")
    out = []
    if isinstance(data, list):
        for m in data:
            try:
                out.append({
                    "id": int(m.get("id", len(out))),
                    "name": str(m.get("name") or f"MONITOR-{len(out) + 1}"),
                    "width": int(m.get("width") or 1920),
                    "height": int(m.get("height") or 1080),
                    "x": int(m.get("x") or 0),
                    "y": int(m.get("y") or 0),
                    "scale": float(m.get("scale") or 1.0),
                    "focused": bool(m.get("focused")),
                    "disabled": bool(m.get("disabled")),
                    "active_workspace": int(((m.get("activeWorkspace") or {}).get("id")) or 0),
                    # Hyprland reports reserved exclusive zones in logical px as
                    # [left, top, right, bottom].  Used by the rail to fit under
                    # an existing top bar instead of running off-screen.
                    "reserved": [int(v or 0) for v in (list(m.get("reserved") or []) + [0, 0, 0, 0])[:4]],
                })
            except Exception:
                continue
    return [m for m in out if not m["disabled"]]


def select_monitor(cfg, monitors):
    """Pick the HUD monitor according to preferred_monitor.

    ``primary`` means the currently focused Hyprland monitor (falling back to
    the first monitor).  An integer selects by index, a string selects by
    connector name (case-insensitive substring match also accepted).
    """
    if not monitors:
        return None
    pref = (cfg or {}).get("preferred_monitor", "primary")
    if isinstance(pref, bool):
        pref = "primary"
    if isinstance(pref, int):
        return monitors[pref] if 0 <= pref < len(monitors) else (monitors[0])
    pref_s = str(pref or "primary").strip()
    if pref_s.isdigit():
        idx = int(pref_s)
        return monitors[idx] if 0 <= idx < len(monitors) else monitors[0]
    if pref_s.lower() in ("", "primary", "auto", "focused"):
        return next((m for m in monitors if m.get("focused")), monitors[0])
    low = pref_s.lower()
    for m in monitors:
        if m["name"].lower() == low:
            return m
    for m in monitors:
        if low in m["name"].lower():
            return m
    return next((m for m in monitors if m.get("focused")), monitors[0])


def get_clients():
    data = hyprctl_json("clients")
    out = []
    if not isinstance(data, list):
        return out
    for idx, c in enumerate(data):
        try:
            out.append({
                "address": str(c.get("address") or ""),
                "class": str(c.get("class") or c.get("initialClass") or "app"),
                "title": str(c.get("title") or ""),
                "workspace": (c.get("workspace") or {}).get("id", 0),
                "hidden": bool(c.get("hidden")),
                "mapped": bool(c.get("mapped", True)),
                "focusHistoryID": int(c.get("focusHistoryID", 999 + idx)),
                "xwayland": bool(c.get("xwayland")),
            })
        except Exception:
            continue
    return out


def get_workspaces():
    data = hyprctl_json("workspaces")
    out = []
    if not isinstance(data, list):
        return out
    for w in data:
        try:
            wid = int(w.get("id", 0))
            if wid > 0:
                out.append({"id": wid, "name": str(w.get("name") or wid), "windows": int(w.get("windows", 0))})
        except Exception:
            continue
    out.sort(key=lambda x: x["id"])
    return out


def get_active_window():
    data = hyprctl_json("activewindow")
    if not isinstance(data, dict):
        return None
    return {
        "address": str(data.get("address") or ""),
        "class": str(data.get("class") or ""),
        "title": str(data.get("title") or ""),
    }


def get_state():
    monitors = get_monitors()
    clients = get_clients()
    workspaces = get_workspaces()
    active = get_active_window() or {}
    active_addr = active.get("address", "")
    for c in clients:
        c["active"] = bool(active_addr and c["address"] == active_addr)
    focused_mon = next((m for m in monitors if m.get("focused")), monitors[0] if monitors else {})
    return {
        "monitors": monitors,
        "clients": clients,
        "workspaces": workspaces,
        "active": active,
        "active_workspace": int(focused_mon.get("active_workspace") or 0),
    }


_DISPATCH_MODE = None


def _lua_quote(value):
    s = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{s}"'


def dispatch_mode():
    """Return ``"lua"`` on Hyprland 0.57+ Lua-config sessions, else ``"legacy"``.

    Since Hyprland 0.57 with a Lua config, ``hyprctl dispatch`` evaluates its
    argument as a Lua dispatcher expression (``hl.dsp.*``) instead of the old
    ``dispatcher arg`` text form.  Probe once with the harmless ``no_op``
    dispatcher and cache the answer.
    """
    global _DISPATCH_MODE
    if _DISPATCH_MODE is not None:
        return _DISPATCH_MODE
    try:
        res = subprocess.run(
            ["hyprctl", "dispatch", "hl.dsp.no_op()"],
            capture_output=True, text=True, timeout=1.0,
        )
        out = (res.stdout or "").strip().lower()
        err = (res.stderr or "").strip().lower()
        if res.returncode == 0 and out == "ok" and not err:
            _DISPATCH_MODE = "lua"
        else:
            _DISPATCH_MODE = "legacy"
    except Exception:
        _DISPATCH_MODE = "legacy"
    return _DISPATCH_MODE


def lua_dispatch(expr, timeout=1.5):
    """Run a Lua dispatcher expression such as ``hl.dsp.focus({...})``."""
    return hyprctl("dispatch", expr, timeout=timeout) == "ok"


def _lua_legacy_dispatch(args, timeout=1.5):
    """Translate the handful of legacy dispatchers we use into ``hl.dsp`` Lua."""
    if not args:
        return False
    name = str(args[0] or "").strip()
    arg = str(args[1]).strip() if len(args) > 1 else ""
    if ":" in name and not name.startswith("hl."):
        # Plugin dispatcher names like "hyprexpo:expo": no generic Lua bridge.
        return False
    if name == "workspace":
        if arg.lstrip("-").isdigit():
            return lua_dispatch(f"hl.dsp.focus({{ workspace = {int(arg)} }})", timeout=timeout)
        return lua_dispatch(f"hl.dsp.focus({{ workspace = {_lua_quote(arg)} }})", timeout=timeout)
    if name == "focuswindow":
        return lua_dispatch(f"hl.dsp.focus({{ window = {_lua_quote(arg)} }})", timeout=timeout)
    if name == "togglespecialworkspace":
        return lua_dispatch(f"hl.dsp.workspace.toggle_special({_lua_quote(arg)})", timeout=timeout)
    if name == "exit":
        return lua_dispatch("hl.dsp.exit()", timeout=timeout)
    if name == "exec":
        return lua_dispatch(f"hl.dsp.exec_cmd({_lua_quote(arg)})", timeout=timeout)
    if name == "killactive":
        return lua_dispatch("hl.dsp.window.close()", timeout=timeout)
    if name == "fullscreen":
        return lua_dispatch(f"hl.dsp.window.fullscreen({{ action = {_lua_quote(arg or 'toggle')} }})", timeout=timeout)
    if name == "togglefloating":
        return lua_dispatch(f"hl.dsp.window.float({{ action = {_lua_quote(arg or 'toggle')} }})", timeout=timeout)
    return False


def dispatch(*args, timeout=1.5):
    """Issue a dispatcher call (legacy text form or Lua ``hl.dsp`` on 0.57+)."""
    if not args:
        return False
    if dispatch_mode() == "lua":
        return _lua_legacy_dispatch(args, timeout=timeout)
    out = hyprctl("dispatch", *args, timeout=timeout)
    return out not in ("", "Invalid dispatcher")


def focus_window(address):
    if not address:
        return False
    if dispatch_mode() == "lua":
        return lua_dispatch(f"hl.dsp.focus({{ window = {_lua_quote('address:' + str(address))} }})")
    return dispatch("focuswindow", f"address:{address}")


def toggle_show_desktop(workspace_name="vaverui-desktop"):
    """Hide all windows by switching to an empty named special workspace."""
    if dispatch_mode() == "lua":
        return lua_dispatch(f"hl.dsp.workspace.toggle_special({_lua_quote(workspace_name)})")
    return dispatch("togglespecialworkspace", workspace_name)


def goto_workspace(ws_id):
    try:
        wid = int(ws_id)
        if dispatch_mode() == "lua":
            return lua_dispatch(f"hl.dsp.focus({{ workspace = {wid} }})")
        return dispatch("workspace", str(wid))
    except Exception:
        return False


def window_icon_name(client):
    cls = (client.get("class") or "").strip().lower()
    alias = {
        "google-chrome": "google-chrome", "chromium": "chromium", "kitty": "kitty",
        "firefox": "firefox", "org.gnome.nautilus": "org.gnome.Nautilus",
        "foot": "foot", "code": "code", "spotify": "spotify",
    }
    return alias.get(cls, cls or "application-x-executable")


def _first_available(candidates):
    for cand in candidates:
        if isinstance(cand, (list, tuple)):
            if shutil.which(cand[0]):
                return list(cand)
        elif shutil.which(cand):
            return [cand]
    return None


def launcher_command():
    enforced = os.environ.get("VAVERUI_LAUNCHER", "").strip()
    if enforced:
        return enforced.split()
    return _first_available([
        ["wofi", "--show", "drun"],
        ["fuzzel"],
        ["rofi", "-show", "drun"],
        ["walker"],
        ["hyprlauncher"],
        ("tofi-drun",),
        ("dmenu_run",),
    ])


def launch_launcher():
    cmd = launcher_command()
    if cmd:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            pass
    # Last-resort: open preferences so the button is never a no-op.
    open_preferences()
    return False


def _prefs_command():
    local = Path.home() / ".local" / "bin" / "vaverui-prefs"
    if local.exists():
        return [str(local)]
    repo = ROOT_DIR / "bin" / "vaverui-prefs"
    if repo.exists():
        return [str(repo)]
    found = shutil.which("vaverui-prefs")
    if found:
        return [found]
    return [str(repo)]


def open_preferences():
    try:
        subprocess.Popen(_prefs_command(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def open_system_settings(section=None):
    """Open desktop settings; on Arch that is usually VaverUI prefs."""
    candidates = [
        ("vaverui-prefs", []),
        ("gnome-control-center", [section] if section else []),
        ("systemsettings", []),
        ("xfce4-settings-manager", []),
    ]
    for cmd, args in candidates:
        found = shutil.which(cmd)
        if found:
            try:
                subprocess.Popen([found, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except Exception:
                continue
    return open_preferences()


def open_file_manager(path=None):
    for cmd in ("nautilus", "dolphin", "thunar", "pcmanfm", "nemo"):
        found = shutil.which(cmd)
        if found:
            try:
                args = [found]
                if cmd == "nautilus" and path:
                    args.append(str(path))
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except Exception:
                continue
    return _xdg_open(str(path or Path.home()))


def _xdg_open(target):
    try:
        subprocess.Popen(["xdg-open", str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def open_url(url):
    if not url:
        return False
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return _xdg_open(url)


def terminal_command():
    env_term = os.environ.get("TERMINAL", "").strip()
    if env_term:
        return env_term.split()
    return _first_available([
        ("kitty",), ("foot",), ("alacritty",), ("wezterm",), ("konsole",),
        ("gnome-terminal",), ("xfce4-terminal",), ("xterm",),
    ])


def open_terminal(workdir=None):
    cmd = terminal_command()
    if not cmd:
        return False
    cwd = None
    if workdir:
        p = Path(os.path.expanduser(workdir))
        if p.is_dir():
            cwd = str(p)
    try:
        if cmd[0] == "kitty" and cwd:
            cmd = [cmd[0], "--directory", cwd, *cmd[1:]]
            cwd = None
        subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ wallpaper
def default_wallpaper_path():
    """Path of the bundled VaverUI default wallpaper ("" if missing)."""
    path = ROOT_DIR / "assets" / "wallpaper-anime-paper.png"
    return str(path) if path.is_file() else ""


def _wallpaper_cli():
    """Return (cli_path, daemon_path) for awww/swww, or (None, None)."""
    for cli, daemon in (("awww", "awww-daemon"), ("swww", "swww-daemon")):
        exe = shutil.which(cli)
        if exe:
            return exe, shutil.which(daemon) or daemon
    return None, None


def wallpaper_daemon_running(exe=None):
    """True when the awww/swww daemon answers a query."""
    exe = exe or _wallpaper_cli()[0]
    if not exe:
        return False
    try:
        res = subprocess.run([exe, "query"], capture_output=True, text=True, timeout=1.5)
    except Exception:
        return False
    return res.returncode == 0


def ensure_wallpaper_daemon(timeout=2.5):
    """Start awww-daemon / swww-daemon detached when none is running."""
    exe, daemon = _wallpaper_cli()
    if not exe:
        return False
    if wallpaper_daemon_running(exe):
        return True
    try:
        subprocess.Popen(
            [daemon],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        return False
    deadline = time.monotonic() + max(0.2, float(timeout))
    while time.monotonic() < deadline:
        time.sleep(0.1)
        if wallpaper_daemon_running(exe):
            return True
    return False


def apply_wallpaper(path=None, transition=True):
    """Set the wallpaper through awww/swww, starting its daemon if needed.

    ``path`` may be a file path, or None / "" / "default" for the bundled
    VaverUI wallpaper.  Returns the absolute applied path, or None on failure.
    """
    raw = str(path or "").strip()
    if raw in ("", "default", "--default"):
        target = default_wallpaper_path()
    else:
        target = os.path.abspath(os.path.expanduser(raw))
    if not target or not os.path.isfile(target):
        return None
    exe, _daemon = _wallpaper_cli()
    if not exe:
        return None
    if not ensure_wallpaper_daemon():
        return None
    cmd = [exe, "img", target, "--resize", "crop", "--crop-gravity", "center"]
    if transition:
        cmd += [
            "--transition-type", "grow",
            "--transition-pos", "0.5,0.52",
            "--transition-duration", "1.2",
            "--transition-fps", "60",
        ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0)
    except Exception:
        return None
    return target if res.returncode == 0 else None


def detect_wallpaper_path(cfg=None):
    """Best-effort detection of the active wallpaper (awww/swww/hyprpaper).

    Returns an absolute path string or None.  Never modifies the wallpaper.
    """
    env_path = os.environ.get("VAVERUI_WALLPAPER", "").strip()
    if env_path and os.path.isfile(os.path.expanduser(env_path)):
        return os.path.expanduser(env_path)

    cfg_path = str((cfg or {}).get("wallpaper_path") or "").strip()
    if cfg_path:
        p = Path(os.path.expanduser(cfg_path))
        if p.is_file():
            return str(p)

    def _clean(p):
        p = (p or "").strip().strip("'\"")
        if p.startswith("file://"):
            p = p[7:]
        p = os.path.expanduser(p)
        return p if p and os.path.isfile(p) else None

    # awww / swww query: "eDP-1: 1920x1080, scale: 1, currently displaying: image: /path"
    for cmd in (["awww", "query"], ["swww", "query"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5)
        except Exception:
            continue
        for line in (res.stdout or "").splitlines():
            m = re.search(r"currently displaying:\s*(?:image:\s*)?(.+?)\s*$", line)
            if m:
                p = _clean(m.group(1))
                if p:
                    return p

    # hyprpaper: `hyprctl hyprpaper listactive` -> "DP-1 = /path/wall.png"
    if shutil.which("hyprctl"):
        for query in (("hyprpaper", "listactive"), ("hyprpaper", "listloaded")):
            try:
                res = subprocess.run(["hyprctl", *query], capture_output=True, text=True, timeout=1.2)
            except Exception:
                continue
            for line in (res.stdout or "").splitlines():
                if "=" in line:
                    p = _clean(line.split("=", 1)[1])
                    if p:
                        return p
                elif "/" in line:
                    p = _clean(line)
                    if p:
                        return p

    # Hyprpaper config fallback
    conf = Path.home() / ".config" / "hypr" / "hyprpaper.conf"
    if conf.exists():
        try:
            for line in conf.read_text(encoding="utf-8", errors="ignore").splitlines():
                m = re.search(r"^\s*preload\s*=\s*(.+)$", line)
                if m:
                    p = _clean(m.group(1))
                    if p:
                        return p
        except Exception:
            pass

    # Cache file written by helper tooling
    cache_file = CACHE_DIR / "wallpaper-path"
    if cache_file.exists():
        try:
            p = _clean(cache_file.read_text(encoding="utf-8"))
            if p:
                return p
        except Exception:
            pass

    # GNOME fallback keeps the function useful under other desktops/test mocks
    if shutil.which("gsettings"):
        try:
            for key in ("picture-uri-dark", "picture-uri"):
                res = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.background", key],
                    capture_output=True, text=True, timeout=1.0,
                )
                p = _clean((res.stdout or "").strip())
                if p:
                    return p
        except Exception:
            pass
    return None


def lock_screen():
    for cmd in (["hyprlock"], ["loginctl", "lock-session"], ["swaylock"], ["gtklock"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except Exception:
                continue
    return False


def power_action(action):
    action = (action or "").lower()
    if action == "lock":
        return lock_screen()
    try:
        if action == "logout":
            if dispatch_mode() == "lua":
                lua_dispatch("hl.dsp.exit()")
            else:
                dispatch("exit")
        elif action == "suspend":
            subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif action in ("reboot", "restart"):
            subprocess.Popen(["systemctl", "reboot"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif action in ("poweroff", "shutdown"):
            subprocess.Popen(["systemctl", "poweroff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return False
        return True
    except Exception:
        return False


def doctor_hyprland():
    monitors = get_monitors()
    return {
        "hyprland_running": is_hyprland_running(),
        "hyprctl": shutil.which("hyprctl") or "",
        "monitors": [m["name"] for m in monitors],
        "launcher": " ".join(launcher_command() or []),
        "terminal": " ".join(terminal_command() or []),
        "wallpaper": detect_wallpaper_path() or "",
        "layer_shell": _has_layer_shell(),
    }


def _has_layer_shell():
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell  # noqa: F401
        return bool(GtkLayerShell.is_supported())
    except Exception:
        return False
