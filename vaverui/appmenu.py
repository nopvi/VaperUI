"""XDG desktop-entry discovery and launching for VaverUI's Start menu.

The Start menu (``panels.StartMenuPanel``) is a GTK popover anchored to the
paper bar, inspired by the Windows Start menu: search, pinned app tiles, an
alphabetical all-apps list and a footer with preferences / power.  This module
keeps the desktop-file logic free of GTK so it can be unit-tested headless.
"""

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

# Default pinned shortcuts (desktop IDs); missing entries are skipped and the
# grid is filled with the remaining installed apps by :func:`resolve_pinned`.
DEFAULT_PINNED = [
    "firefox.desktop",
    "google-chrome.desktop",
    "kitty.desktop",
    "org.gnome.Nautilus.desktop",
    "org.kde.dolphin.desktop",
    "discord.desktop",
    "spotify.desktop",
    "mpv.desktop",
    "btop.desktop",
    "org.pulseaudio.pavucontrol.desktop",
    "blueman-manager.desktop",
    "vim.desktop",
]


def _data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or "~/.local/share").expanduser()


def desktop_dirs():
    """Application directories in XDG precedence order (user first)."""
    dirs = []

    def add(path):
        try:
            path = Path(path).expanduser()
        except Exception:
            return
        if path not in dirs and path.is_dir():
            dirs.append(path)

    home = Path.home()
    add(_data_home() / "applications")
    add(_data_home() / "flatpak/exports/share/applications")
    add(home / ".local/share/applications")
    add(home / ".local/share/flatpak/exports/share/applications")
    add("/var/lib/flatpak/exports/share/applications")
    for base in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if base.strip():
            add(Path(base.strip()) / "applications")
    add("/var/lib/snapd/desktop/applications")
    return dirs


def _unescape(value):
    """Unescape desktop-entry string escapes (\\s, \\n, \\t, \\\\ ...)."""
    out = []
    i = 0
    mapping = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append(mapping.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _read_desktop_group(path):
    """Return key -> value for the ``[Desktop Entry]`` group only."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    data = {}
    in_entry = False
    started = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip()
            if group == "Desktop Entry":
                in_entry = True
                started = True
            elif started:
                break
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if "[" in key:  # skip localized keys such as Name[id]
            continue
        data[key] = _unescape(value.strip())
    return data if started else None


def _truthy(value):
    return str(value or "").strip().lower() in ("1", "true", "yes")


def _current_desktops():
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "")
    return {part.strip().casefold() for part in raw.split(":") if part.strip()}


def _visible_in_desktop(data):
    only = {p.strip().casefold() for p in str(data.get("OnlyShowIn") or "").split(";") if p.strip()}
    hide = {p.strip().casefold() for p in str(data.get("NotShowIn") or "").split(";") if p.strip()}
    current = _current_desktops()
    if not current:
        return True
    if only and not (only & current):
        return False
    if hide and (hide & current):
        return False
    return True


def _executable_exists(token):
    tok = str(token or "").strip()
    if not tok:
        return False
    tok = os.path.expanduser(tok)
    if "/" in tok:
        path = Path(tok)
        return path.is_file() and os.access(str(path), os.X_OK)
    return shutil.which(tok) is not None


def expand_exec(exec_line, entry=None):
    """Expand desktop-entry Exec field codes into an argv list."""
    entry = entry or {}
    raw = str(exec_line or "").strip()
    if not raw:
        return []
    try:
        tokens = shlex.split(raw, posix=True)
    except ValueError:
        tokens = raw.split()
    name = str(entry.get("name") or "")
    icon = str(entry.get("icon") or "")
    desktop_file = str(entry.get("file") or "")
    out = []
    for tok in tokens:
        if tok == "%i":
            if icon:
                out.extend(["--icon", icon])
            continue
        if tok == "%c":
            if name:
                out.append(name)
            continue
        if tok == "%k":
            if desktop_file:
                out.append(desktop_file)
            continue
        t = tok.replace("%%", "\x00")
        t = t.replace("%c", name).replace("%k", desktop_file)
        t = re.sub(r"%[fFuUdDnNvm]", "", t)
        t = t.replace("\x00", "%")
        t = t.strip()
        if t:
            out.append(t)
    return out


def build_command(entry):
    """The launch argv for a parsed entry ($TERMINAL handled by launcher)."""
    return expand_exec(entry.get("exec"), entry)


def parse_desktop_file(path, base=None):
    """Parse one .desktop file into an app dict, or None if it should be hidden."""
    path = Path(path)
    data = _read_desktop_group(path)
    if not data:
        return None
    if _truthy(data.get("Hidden")) or _truthy(data.get("NoDisplay")):
        return None
    entry_type = str(data.get("Type") or "Application").strip()
    if entry_type != "Application":
        return None
    if not _visible_in_desktop(data):
        return None
    name = str(data.get("Name") or "").strip()
    exec_line = str(data.get("Exec") or "").strip()
    if not name or not exec_line:
        return None
    try_exec = str(data.get("TryExec") or "").strip()
    if try_exec and not _executable_exists(try_exec):
        return None

    if base is not None:
        try:
            rel = path.resolve().relative_to(Path(base).resolve())
            desktop_id = "-".join(rel.parts)
        except Exception:
            desktop_id = path.name
    else:
        desktop_id = path.name

    entry = {
        "id": desktop_id,
        "file": str(path),
        "name": name,
        "generic": str(data.get("GenericName") or "").strip(),
        "comment": str(data.get("Comment") or "").strip(),
        "icon": str(data.get("Icon") or "").strip(),
        "exec": exec_line,
        "path": str(data.get("Path") or "").strip(),
        "terminal": _truthy(data.get("Terminal")),
        "categories": [p for p in str(data.get("Categories") or "").split(";") if p],
        "keywords": [p for p in str(data.get("Keywords") or "").split(";") if p],
    }
    cmd = build_command(entry)
    if not cmd or not _executable_exists(cmd[0]):
        return None
    return entry


def list_desktop_entries(dirs=None):
    """Scan application directories, newest user overrides winning, sorted by name."""
    roots = [Path(p) for p in dirs] if dirs is not None else desktop_dirs()
    seen = set()
    entries = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            files = sorted(root.rglob("*.desktop"))
        except OSError:
            continue
        for path in files:
            try:
                rel = path.relative_to(root)
            except ValueError:
                rel = Path(path.name)
            desktop_id = "-".join(rel.parts)
            if desktop_id in seen:
                continue
            seen.add(desktop_id)  # hidden overrides also mask system copies
            try:
                entry = parse_desktop_file(path, base=root)
            except Exception:
                entry = None
            if entry:
                entry["id"] = desktop_id
                entries.append(entry)
    entries.sort(key=lambda e: str(e.get("name") or "").casefold())
    return entries


def resolve_pinned(entries, specs=None, limit=12):
    """Resolve pinned specs (desktop IDs, stems or names) then fill the grid."""
    out = []
    seen = set()

    def add(entry):
        key = entry.get("id") or entry.get("file")
        if key in seen:
            return False
        seen.add(key)
        out.append(entry)
        return True

    for spec in (specs or []):
        if not isinstance(spec, str):
            continue
        token = spec.strip().casefold()
        if not token:
            continue
        token_id = token if token.endswith(".desktop") else token + ".desktop"
        for entry in entries:
            eid = str(entry.get("id") or "").casefold()
            stem = eid[:-8] if eid.endswith(".desktop") else eid
            if eid in (token, token_id) or stem == token or token == str(entry.get("name") or "").casefold():
                add(entry)
                break
        if len(out) >= limit:
            break
    if len(out) < limit:
        for entry in entries:
            add(entry)
            if len(out) >= limit:
                break
    return out[:limit]


def _fuzzy_match(needle, haystack):
    pos = 0
    for ch in needle:
        pos = haystack.find(ch, pos)
        if pos < 0:
            return False
        pos += 1
    return True


def score_entry(entry, query):
    """Relevance score for a query against an app entry (0 = no match)."""
    q = " ".join(str(query or "").casefold().split())
    if not q:
        return 1
    name = str(entry.get("name") or "").casefold()
    generic = str(entry.get("generic") or "").casefold()
    comment = str(entry.get("comment") or "").casefold()
    keywords = " ".join(entry.get("keywords") or []).casefold()
    if name == q:
        return 1000
    if name.startswith(q):
        return 900
    if any(part.startswith(q) for part in name.split()):
        return 820
    if q in name:
        return 740
    parts = q.split()
    if len(parts) > 1 and all(p in name for p in parts):
        return 690
    if generic.startswith(q):
        return 560
    if q in generic:
        return 480
    if q in keywords:
        return 430
    if q in comment:
        return 380
    if _fuzzy_match(q.replace(" ", ""), name.replace(" ", "")):
        return 240
    return 0


def search_entries(entries, query):
    """Filter + rank entries for a search query (empty query keeps all)."""
    q = str(query or "").strip()
    if not q:
        return list(entries)
    scored = []
    for entry in entries:
        score = score_entry(entry, q)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda item: (-item[0], str(item[1].get("name") or "").casefold()))
    return [entry for _score, entry in scored]


def launch_desktop_entry(entry):
    """Launch a parsed entry, wrapping Terminal=true apps in $TERMINAL/kitty."""
    cmd = build_command(entry)
    if not cmd:
        return False
    cwd = None
    raw_path = str(entry.get("path") or "").strip()
    if raw_path:
        candidate = Path(os.path.expanduser(raw_path))
        if candidate.is_dir():
            cwd = str(candidate)
    if cwd is None:
        cwd = str(Path.home())

    if entry.get("terminal"):
        from . import hyprland

        term = hyprland.terminal_command()
        if not term:
            return False
        term = list(term)
        base = os.path.basename(term[0])
        if base == "kitty":
            extra = []
            if cwd:
                extra.extend(["--directory", cwd])
                cwd = None
            cmd = term + extra + cmd
        else:
            cmd = term + ["-e"] + cmd

    try:
        subprocess.Popen(
            cmd,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        return True
    except Exception:
        return False
