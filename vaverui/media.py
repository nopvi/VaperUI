import hashlib
import json
import math
import os
import re
import struct
import subprocess
import time
import urllib.parse
import urllib.request
import wave
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from .config import CACHE_DIR, is_fresh, read_json, write_json

LRCLIB_UA = "ForestMint/1.0 (Arch Linux + Hyprland port)"
_LYRIC_RETRY = {}
_LYRIC_RETRY_SECS = 45.0
_ROMAJI_CACHE = {}
_ROMAJI_CACHE_LIMIT = 512
_KAKASI = None
_KAKASI_FAILED = False
_TS_TAG_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
_ENHANCED_TAG_RE = re.compile(r"<\d+:\d+(?:\.\d+)?>")


def _gdbus_mpris(prop_or_method: str, is_method=False):
    try:
        res = subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.ListNames"],
            capture_output=True, text=True, timeout=1.5
        )
        names = re.findall(r"org\.mpris\.MediaPlayer2\.[A-Za-z0-9_.-]+", res.stdout)
        if not names:
            return None
        dest = next((n for n in names if "spotify" in n.lower()), names[0])
        if is_method:
            subprocess.run(
                ["gdbus", "call", "--session", "--dest", dest, "--object-path", "/org/mpris/MediaPlayer2", "--method", f"org.mpris.MediaPlayer2.Player.{prop_or_method}"],
                capture_output=True, timeout=1.5
            )
            return True
        res2 = subprocess.run(
            ["gdbus", "call", "--session", "--dest", dest, "--object-path", "/org/mpris/MediaPlayer2", "--method", "org.freedesktop.DBus.Properties.GetAll", "org.mpris.MediaPlayer2.Player"],
            capture_output=True, text=True, timeout=1.5
        )
        return res2.stdout
    except Exception:
        return None


def seek_to(seconds: float) -> bool:
    try:
        sec = max(0, int(float(seconds)))
        res = subprocess.run(["playerctl", "position", str(sec)], capture_output=True, timeout=1.5)
        return res.returncode == 0
    except Exception:
        return False


def _cache_art(art_url: str) -> str:
    if not art_url:
        return ""
    if art_url.startswith("file://"):
        return art_url[7:]
    if art_url.startswith("http"):
        key = hashlib.md5(art_url.encode()).hexdigest()[:12]
        art_file = CACHE_DIR / f"art_{key}.img"
        if not art_file.exists():
            try:
                req = urllib.request.Request(art_url, headers={"User-Agent": "ForestMint/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as r:
                    art_file.write_bytes(r.read())
            except Exception:
                return ""
        return str(art_file)
    return ""


def play_song(query: str):
    q = (query or "").strip()
    if not q:
        return False
    # Prefer official Spotify client if installed
    if subprocess.run(["which", "spotify"], capture_output=True).returncode == 0:
        uri = f"spotify:search:{urllib.parse.quote(q)}"
        subprocess.Popen(["spotify", f"--uri={uri}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last_file = CACHE_DIR / "last_track.json"
        write_json(last_file, {"title": q, "artist": "Spotify", "art_path": "", "query": q})
        return True
    pid_file = CACHE_DIR / "mpv_music.pid"
    if pid_file.exists():
        try:
            os.kill(int(pid_file.read_text().strip()), 15)
        except Exception:
            pass
    try:
        res = subprocess.run(
            [
                "yt-dlp", "--no-warnings", "--js-runtimes", "node:/usr/bin/node",
                "--print", "title", "--print", "thumbnail", "--print", "urls",
                "-f", "bestaudio/best", f"ytsearch1:{q}",
            ],
            capture_output=True, text=True, timeout=15,
        )
        lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
        if len(lines) >= 3:
            title, thumb_url, stream_url = lines[0], lines[1], lines[2]
        elif len(lines) == 2:
            title, thumb_url, stream_url = lines[0], "", lines[1]
        else:
            return False
    except Exception:
        return False

    art_path = _cache_art(thumb_url) if thumb_url else ""
    proc = subprocess.Popen(
        ["mpv", "--no-video", "--ao=pulse", f"--force-media-title={title}", stream_url],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    pid_file.write_text(str(proc.pid))
    last_file = CACHE_DIR / "last_track.json"
    write_json(last_file, {"title": title, "artist": "YouTube Audio (mpv)", "art_path": art_path, "query": q})
    return True


def _has_japanese(text):
    for ch in str(text or ""):
        o = ord(ch)
        if (0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF or 0x3400 <= o <= 0x9FFF
                or 0xFF66 <= o <= 0xFF9F):
            return True
    return False


def _is_hiragana(ch):
    return "\u3040" <= ch <= "\u309f"


def _get_kakasi():
    global _KAKASI, _KAKASI_FAILED
    if _KAKASI is not None or _KAKASI_FAILED:
        return _KAKASI
    try:
        import pykakasi  # optional dependency: python-pykakasi (extra)
        _KAKASI = pykakasi.kakasi()
    except Exception:
        _KAKASI_FAILED = True
        _KAKASI = None
    return _KAKASI


def to_romaji(text):
    """Convert Japanese lyrics (kanji/kana) to Hepburn romaji.

    Returns "" for non-Japanese text (so English lyrics are not duplicated)
    and when pykakasi is not installed.  Particle readings are corrected
    (は -> wa, へ -> e, を -> o) because kakasi otherwise prints "ha"/"he"/"wo".
    """
    text = str(text or "").strip()
    if not text or not _has_japanese(text):
        return ""
    if text in _ROMAJI_CACHE:
        return _ROMAJI_CACHE[text]
    kks = _get_kakasi()
    if kks is None:
        return ""
    try:
        tokens = []
        for item in kks.convert(text):
            orig = str(item.get("orig") or "")
            rom = str(item.get("hepburn") or item.get("romaji") or item.get("hira") or orig)
            rom = rom.replace("・", " ").strip()
            if not rom:
                continue
            if orig == "は":
                rom = "wa"
            elif orig.endswith("は") and rom.endswith("ha"):
                rom = rom[:-2] + "wa"
            elif orig == "へ":
                rom = "e"
            elif orig == "を":
                rom = "o"
            tokens.append((orig, rom))
        out = ""
        prev_orig = ""
        punctuation = "、。！？!?.,;:・"
        for orig, rom in tokens:
            need_space = bool(out)
            if need_space:
                if orig and orig[0] in punctuation:
                    need_space = False
                elif prev_orig and prev_orig[-1] in punctuation:
                    need_space = False
                elif (prev_orig and orig and _is_hiragana(prev_orig[-1])
                      and _is_hiragana(orig[0])):
                    # Inflectional endings split by kakasi (解け + るまで ->
                    # toke + rumade) join without a space.
                    need_space = False
            out += (" " if need_space else "") + rom
            prev_orig = orig
        out = re.sub(r"\s+", " ", out).strip()
    except Exception:
        return ""
    if len(_ROMAJI_CACHE) >= _ROMAJI_CACHE_LIMIT:
        _ROMAJI_CACHE.clear()
    _ROMAJI_CACHE[text] = out
    return out


def _parse_synced_lyrics(text):
    """Parse LRC text into sorted ``[timestamp_sec, line]`` pairs."""
    out = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        tags = list(_TS_TAG_RE.finditer(line))
        if not tags:
            continue
        m = re.match(r"^(?:\s*\[\d+:\d+(?:\.\d+)?\])+\s*(.*)$", line)
        words = m.group(1) if m else line[tags[-1].end():]
        words = _ENHANCED_TAG_RE.sub("", words).strip()
        if not words:
            continue
        for tag in tags:
            ts = round(int(tag.group(1)) * 60 + float(tag.group(2)), 3)
            out.append([ts, words])
    out.sort(key=lambda x: x[0])
    return out


def _http_json(url, timeout=2.5):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": LRCLIB_UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _lyric_variants(title, artist):
    """Query variants: raw metadata, cleaned title, primary artist."""
    def clean_title(t):
        t = re.sub(
            r"\s*[\(\[][^)\]]*(?:feat\.?|ft\.?|with\s|remaster|live|version|ver\.?|edit|mix)[^)\]]*[\)\]]",
            "", t, flags=re.I)
        return re.sub(r"\s+", " ", t).strip()

    def primary_artist(a):
        return re.split(r"\s*(?:,|&|;|\bfeat\.?\b|\bft\.?\b|\s+x\s+)\s*", a,
                        maxsplit=1, flags=re.I)[0].strip()

    ct = clean_title(title) or title
    pa = primary_artist(artist) or artist
    pairs = []
    for tt, aa in ((title, artist), (ct, artist), (title, pa), (ct, pa)):
        if tt and aa and (tt, aa) not in pairs:
            pairs.append((tt, aa))
    return pairs


def _fetch_synced_lyrics(title, artist, duration=0.0):
    """Look up time-synced lyrics on LRCLIB (exact /get, then /search)."""
    pairs = _lyric_variants(title, artist)
    for tt, aa in pairs:
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(
            {"track_name": tt, "artist_name": aa})
        data = _http_json(url)
        if isinstance(data, dict):
            parsed = _parse_synced_lyrics(data.get("syncedLyrics") or "")
            if parsed:
                return parsed
    for tt, aa in pairs:
        url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(
            {"track_name": tt, "artist_name": aa})
        data = _http_json(url)
        if not isinstance(data, list):
            continue
        candidates = []
        for item in data:
            if not isinstance(item, dict):
                continue
            parsed = _parse_synced_lyrics(item.get("syncedLyrics") or "")
            if not parsed:
                continue
            try:
                dur = float(item.get("duration") or 0)
            except (TypeError, ValueError):
                dur = 0.0
            diff = abs(dur - float(duration)) if duration and dur else 9999.0
            candidates.append((diff, parsed))
        if candidates:
            candidates.sort(key=lambda c: c[0])
            return candidates[0][1]
    return []


def get_mpris():
    last_file = CACHE_DIR / "last_track.json"
    last_track = read_json(last_file)
    raw = _gdbus_mpris("GetAll")
    if not raw:
        return {"playing": False, "last_track": last_track}

    status_m = re.search(r"'PlaybackStatus': <'([^']+)'>", raw)
    status = status_m.group(1) if status_m else "Stopped"
    title_m = re.search(r"'xesam:title': <'([^']+)'>", raw)
    artist_m = re.search(r"'xesam:artist': <\['([^']+)'", raw)
    art_m = re.search(r"'mpris:artUrl': <'([^']+)'>", raw)
    len_m = re.search(r"'mpris:length': <(?:uint64 |int64 )?(\d+)>", raw)
    pos_m = re.search(r"'Position': <(?:int64 |uint64 )?(\d+)>", raw)

    title = title_m.group(1) if title_m else ""
    artist = artist_m.group(1) if artist_m else ""
    art_path = _cache_art(art_m.group(1) if art_m else "")
    length_s = int(len_m.group(1)) / 1_000_000 if len_m else 0
    pos_s = int(pos_m.group(1)) / 1_000_000 if pos_m else 0

    if not title or status == "Stopped":
        return {"playing": False, "last_track": last_track}

    # Save last played track
    write_json(last_file, {
        "title": title,
        "artist": artist,
        "art_path": art_path,
        "query": f"{artist} {title}".strip(),
    })

    lyric_line, lyric_next = "", ""
    lyric_romaji, lyric_next_romaji = "", ""
    if artist and title:
        key = hashlib.md5(f"{artist}|{title}".lower().encode()).hexdigest()[:12]
        l_cache = CACHE_DIR / f"lyrics_{key}.json"
        l_data = read_json(l_cache)
        synced = l_data.get("synced") if isinstance(l_data, dict) else None
        if not isinstance(synced, list):
            synced = []
        if not synced:
            # Never cache an empty/failed lookup (old versions did, which left
            # a track permanently without lyrics after one transient error);
            # retry after a short back-off instead.
            now = time.monotonic()
            if now >= _LYRIC_RETRY.get(key, 0.0):
                fetched = _fetch_synced_lyrics(title, artist, length_s)
                if fetched:
                    synced = fetched
                    write_json(l_cache, {"synced": synced, "fetched_at": int(time.time())})
                    _LYRIC_RETRY.pop(key, None)
                else:
                    _LYRIC_RETRY[key] = now + _LYRIC_RETRY_SECS
        idx = -1
        for i, item in enumerate(synced):
            try:
                ts = float(item[0])
            except (TypeError, ValueError, IndexError):
                continue
            if ts <= pos_s + 0.3:
                idx = i
            else:
                break
        if idx >= 0:
            lyric_line = str(synced[idx][1])
            lyric_next = str(synced[idx + 1][1]) if idx + 1 < len(synced) else ""
            lyric_romaji = to_romaji(lyric_line)
            lyric_next_romaji = to_romaji(lyric_next)

    return {
        "playing": True,
        "status": status,
        "title": title,
        "artist": artist,
        "art_path": art_path,
        "pos": round(pos_s),
        "len": round(length_s),
        "lyric": lyric_line,
        "lyric_next": lyric_next,
        "lyric_romaji": lyric_romaji,
        "lyric_next_romaji": lyric_next_romaji,
    }


