"""VaverUI (Arch + Hyprland port) test-suite.

Run from the repository root:

    python3 -m unittest discover -s tests -v

The tests are display-optional: everything runs headless.  GTK dependent tests
skip gracefully when PyGObject / Gtk 3 typelibs are unavailable.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Pango", "1.0")
    from gi.repository import Gtk, Pango
    HAVE_GTK = True
except Exception:  # pragma: no cover - depends on host packages
    HAVE_GTK = False


def _isolated_env(tmp: Path, extra_cfg=None):
    """Build env + user config so CLI commands never touch the real HOME."""
    cfg_dir = tmp / "config"
    cache_dir = tmp / "cache"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    user_cfg = {
        "todos_file": str(cfg_dir / "todos.json"),
        "notes_file": str(cfg_dir / "notes.json"),
        "calendar_ics": str(cfg_dir / "agenda.ics"),
        "memory_file": str(cfg_dir / "memory.json"),
    }
    if extra_cfg:
        user_cfg.update(extra_cfg)
    cfg_file = cfg_dir / "config.json"
    cfg_file.write_text(json.dumps(user_cfg), encoding="utf-8")
    env = dict(os.environ)
    env.update({
        "VAVERUI_CONFIG_DIR": str(cfg_dir),
        "VAVERUI_CACHE_DIR": str(cache_dir),
        "VAVERUI_CONFIG_FILE": str(cfg_file),
    })
    return env, cfg_dir, cfg_file


def _run_json(env, *args):
    res = subprocess.run(
        [str(ROOT / "bin" / "vaverui-data"), *args],
        env=env, capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0:
        raise AssertionError(f"command failed ({res.returncode}): {args}\n{res.stderr}")
    return json.loads(res.stdout)


class ConfigAndDataCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fm-test-cli-"))
        self.env, self.cfg_dir, self.cfg_file = _isolated_env(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_todos_roundtrip(self):
        added = _run_json(self.env, "todos", "--action", "add", "--arg", "Buy oat milk")
        self.assertIn("Buy oat milk", json.dumps(added))
        listed = _run_json(self.env, "todos", "--action", "list")
        self.assertIn("Buy oat milk", json.dumps(listed))
        todos = json.loads((self.cfg_dir / "todos.json").read_text())
        self.assertEqual(len(todos), 1)
        todo_id = todos[0]["id"]
        done = _run_json(self.env, "todos", "--action", "toggle", "--arg", todo_id)
        self.assertTrue(json.loads((self.cfg_dir / "todos.json").read_text())[0]["done"])
        self.assertIsInstance(done, (dict, list))
        _run_json(self.env, "todos", "--action", "remove", "--arg", todo_id)
        self.assertEqual(json.loads((self.cfg_dir / "todos.json").read_text()), [])

    def test_notes_roundtrip(self):
        _run_json(self.env, "notes", "--action", "add", "--arg", "Remember the milk")
        listed = _run_json(self.env, "notes", "--action", "list")
        self.assertIn("Remember the milk", json.dumps(listed))
        notes = json.loads((self.cfg_dir / "notes.json").read_text())
        self.assertEqual(len(notes), 1)
        _run_json(self.env, "notes", "--action", "remove", "--arg", str(notes[0]["id"]))
        self.assertEqual(json.loads((self.cfg_dir / "notes.json").read_text()), [])

    def test_agenda_roundtrip(self):
        _run_json(self.env, "agenda", "--action", "add", "--arg", "14:30 Design review")
        ics = (self.cfg_dir / "agenda.ics").read_text()
        self.assertIn("Design review", ics)
        self.assertIn("BEGIN:VEVENT", ics)
        listed = _run_json(self.env, "agenda", "--action", "list")
        self.assertIn("Design review", json.dumps(listed))

    def test_config_set_get_unset_and_secret_masking(self):
        res = _run_json(self.env, "config", "--action", "set", "--arg", "city=Berlin")
        self.assertTrue(res["ok"])
        got = _run_json(self.env, "config", "--action", "get", "--arg", "city")
        self.assertEqual(got["value"], "Berlin")
        self.assertEqual(json.loads(self.cfg_file.read_text())["city"], "Berlin")

        _run_json(self.env, "config", "--action", "set", "--arg", "freellm_api_key=sk-supersecret")
        got_key = _run_json(self.env, "config", "--action", "get", "--arg", "freellm_api_key")
        self.assertTrue(got_key["value"].startswith("sk-s"))
        self.assertNotIn("supersecret", got_key["value"])

        removed = _run_json(self.env, "config", "--action", "unset", "--arg", "city")
        self.assertTrue(removed["ok"])
        self.assertNotIn("city", json.loads(self.cfg_file.read_text()))

    def test_system_control_wallpaper_doctor_json(self):
        sysinfo = _run_json(self.env, "system")
        self.assertIsInstance(sysinfo, dict)
        self.assertIn("cpu", sysinfo)
        ctrl = _run_json(self.env, "control", "--action", "status")
        self.assertIsInstance(ctrl, dict)
        wp = _run_json(self.env, "wallpaper-colors")
        self.assertIsInstance(wp, dict)
        doc = _run_json(self.env, "doctor")
        self.assertTrue(doc.get("ok"))
        self.assertIn("tools", doc)

    def test_data_cli_has_no_gtk_requirement(self):
        # data_cli must work headless (no DISPLAY / WAYLAND_DISPLAY needed).
        env = dict(self.env)
        env.pop("WAYLAND_DISPLAY", None)
        env.pop("DISPLAY", None)
        out = _run_json(env, "control", "--action", "status")
        self.assertIsInstance(out, dict)


class ThemeTests(unittest.TestCase):
    def test_all_presets_resolve(self):
        from vaverui.themes import THEME_PRESETS, resolve_theme_tokens
        self.assertGreaterEqual(len(THEME_PRESETS), 6)
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            for field in ("accent", "accent_soft", "accent_fg", "muted", "text", "surface_rgb", "accent_rgb"):
                self.assertTrue(toks.get(field), f"{key}: missing {field}")
            self.assertRegex(toks["accent"], r"^#[0-9a-fA-F]{6}$")
            self.assertRegex(toks["surface_rgb"], r"^\d+\s*,\s*\d+\s*,\s*\d+$")

    def test_custom_overrides_and_auto_colors(self):
        from vaverui.themes import resolve_theme_tokens
        toks = resolve_theme_tokens({
            "theme": "anime-paper",
            "theme_colors": {"accent": "#ff00aa", "surface_rgb": "1, 2, 3"},
            "surface_opacity": 0.5,
        })
        self.assertEqual(toks["accent"].lower(), "#ff00aa")
        self.assertEqual(toks["surface_rgb"], "1, 2, 3")
        auto = resolve_theme_tokens({"theme": "auto"}, auto_colors={"accent": "#123456", "surface_rgb": "4, 5, 6"})
        self.assertEqual(auto["accent"].lower(), "#123456")
        self.assertEqual(auto["surface_rgb"], "4, 5, 6")
        # Auto mode must ignore injected colors for non-auto themes.
        manual = resolve_theme_tokens({"theme": "midnight-cyan"}, auto_colors={"accent": "#123456"})
        self.assertNotEqual(manual["accent"].lower(), "#123456")

    def test_invalid_custom_colors_are_ignored(self):
        from vaverui.themes import THEME_PRESETS, resolve_theme_tokens
        toks = resolve_theme_tokens({
            "theme": "anime-paper",
            "theme_colors": {"accent": "not-a-color", "surface_rgb": "nope"},
        })
        self.assertEqual(toks["accent"].lower(), THEME_PRESETS["anime-paper"]["accent"].lower())
        self.assertEqual(toks["surface_rgb"], THEME_PRESETS["anime-paper"]["surface_rgb"])

    @unittest.skipUnless(HAVE_GTK, "PyGObject / GTK3 typelibs not available")
    def test_generated_css_loads_in_gtk_provider(self):
        # Gtk.CssProvider rejects the whole stylesheet on any invalid GTK3
        # property (e.g. GTK4-only `width`, unsupported `letter-spacing`).
        from vaverui.themes import THEME_PRESETS, resolve_theme_tokens, build_gtk_css
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            for ui_scale in (0.85, 1.0, 1.25):
                css = build_gtk_css(toks, ui_scale=ui_scale)
                provider = Gtk.CssProvider()
                errors = []
                provider.connect("parsing-error", lambda _p, _s, err: errors.append(err.message))
                try:
                    provider.load_from_data(css.encode("utf-8"))
                except Exception as exc:  # GLib.Error on parse failure
                    self.fail(f"CSS for {key} @ {ui_scale} failed to load: {exc}")
                self.assertEqual(errors, [], f"{key} @ {ui_scale}: {errors}")
                self.assertEqual(css.count("{"), css.count("}"), f"unbalanced braces for {key}")
                self.assertNotIn(".fm-rail-launcher", css)
                self.assertIn(".fm-rail-hub-recording", css)
                self.assertIn(".fm-rec-option", css)
                self.assertIn(".fm-rec-elapsed", css)

    def test_moss_config_resolution(self):
        from vaverui.themes import resolve_moss_config
        default = resolve_moss_config({})
        self.assertEqual(default["name"], "Mochi")
        self.assertEqual(default["species"], "mochi")
        self.assertEqual(default["skin_key"], "paper-cream")
        custom = resolve_moss_config({"moss": {
            "name": "  Sprout  ", "species": "pip", "skin": "ocean-slime",
            "scale": 9.0, "sleep_timeout_sec": 1, "show_thought_bubbles": False,
        }})
        self.assertEqual(custom["name"], "Sprout")
        self.assertEqual(custom["species"], "pip")
        self.assertEqual(custom["skin_key"], "ocean-slime")
        self.assertEqual(custom["scale"], 1.5)          # clamped
        self.assertGreaterEqual(custom["sleep_timeout_sec"], 10)
        self.assertFalse(custom["show_thought_bubbles"])
        fallback = resolve_moss_config({"moss": {"species": "dragon", "skin": "plaid", "scale": "x"}})
        self.assertEqual(fallback["species"], "mochi")
        self.assertEqual(fallback["skin_key"], "paper-cream")
        self.assertEqual(fallback["scale"], 1.0)
        legacy = resolve_moss_config({"moss": {"species": "moss", "skin": "plaid"}})
        self.assertEqual(legacy["species"], "moss")
        self.assertEqual(legacy["skin_key"], "forest-moss")


class TerminalThemeTests(unittest.TestCase):
    def test_kitty_palette_follows_theme_tokens(self):
        from vaverui import terminal
        from vaverui.themes import THEME_PRESETS, resolve_theme_tokens
        built = {}
        for key in THEME_PRESETS:
            toks = resolve_theme_tokens({"theme": key})
            conf = terminal.build_kitty_theme(toks)
            built[key] = conf
            self.assertIn("background " + terminal._surface_hex(toks), conf)
            self.assertIn("foreground " + toks["text"].lower(), conf)
            self.assertIn("cursor " + toks["accent"].lower(), conf)
            self.assertIn("selection_background " + toks["accent"].lower(), conf)
            # All 16 ANSI colours are valid hex values.
            import re
            for n in range(16):
                m = re.search(rf"^color{n}\s+(#[0-9a-fA-F]{{6}})\s*$", conf, re.M)
                self.assertIsNotNone(m, f"{key}: color{n} missing")
            self.assertEqual(conf.count("{"), conf.count("}"))
        self.assertIn("background #fbf5e9", built["anime-paper"])
        self.assertIn("foreground #2a2320", built["anime-paper"])
        self.assertIn("cursor #c94f4f", built["anime-paper"])
        self.assertIn("background #1a1922", built["midnight-manga"])
        self.assertIn("foreground #f5eee4", built["midnight-manga"])
        self.assertIn("cursor #ff8080", built["midnight-manga"])
        self.assertIn("selection_foreground #1a1214", built["midnight-manga"])
        self.assertIn("active_tab_background #c94f4f", built["anime-paper"])
        self.assertNotEqual(terminal.build_kitty_theme(resolve_theme_tokens({"theme": "anime-paper"})),
                            terminal.build_kitty_theme(resolve_theme_tokens({"theme": "sakura-letter"})))

    def test_sync_terminal_theme_updates_kitty_and_starship_idempotently(self):
        from vaverui import terminal
        from vaverui.themes import resolve_theme_tokens
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-term-"))
        try:
            kitty = tmp / "kitty"
            kitty.mkdir()
            starship = tmp / "starship.toml"
            starship.write_text(
                'palette = "noctalia"\n\n[palettes.noctalia]\n'
                'gold = "#ffd54b"  # accent\n'
                'void_deep = "#05050f"\n'
                'void = "#0f1024"\n'
                'void_surface = "#111320"\n'
                'void_border = "#1e2030"\n'
                'teal = "#10f2c1"\n'
                'teal_dim = "#0dd1a8"\n'
                'mint = "#e2f4e7"\n'
                'fg = "#e8e8f0"\n'
                'fg_dim = "#9a9cb0"\n'
                'fg_muted = "#6b6d80"\n'
                'red = "#ff6b6b"\n'
                'red_bg = "#2a0d0d"\n'
                'gold_bg = "#2a2408"\n'
                'teal_bg = "#052a22"\n'
                'mint_bg = "#0a2a12"\n\n'
                '[character]\nsuccess_symbol = "[❯](bold fg:gold)"\n',
                encoding="utf-8",
            )
            env = {"XDG_CONFIG_HOME": str(tmp), "HOME": str(tmp)}
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch.object(terminal, "_reload_kitty") as reload_mock:
                for var in ("STARSHIP_CONFIG",):
                    os.environ.pop(var, None)
                paper = resolve_theme_tokens({"theme": "anime-paper"})
                res = terminal.sync_terminal_theme(paper)
                self.assertEqual(res, {"kitty_changed": True, "starship_changed": True})
                self.assertEqual(reload_mock.call_count, 1)
                kconf = (kitty / "vaverui-theme.conf").read_text()
                self.assertIn("background #fbf5e9", kconf)
                self.assertIn("cursor #c94f4f", kconf)
                sconf = starship.read_text()
                self.assertIn('gold = "#c94f4f"  # accent', sconf)
                self.assertIn('void = "#fbf5e9"', sconf)
                self.assertIn("[character]", sconf)
                self.assertIn('success_symbol = "[❯](bold fg:gold)"', sconf)

                # Same tokens -> no rewrite and no kitty reload signal.
                res2 = terminal.sync_terminal_theme(paper)
                self.assertEqual(res2, {"kitty_changed": False, "starship_changed": False})
                self.assertEqual(reload_mock.call_count, 1)

                # Switching preset updates both files and reloads kitty once.
                sakura = resolve_theme_tokens({"theme": "sakura-letter"})
                res3 = terminal.sync_terminal_theme(sakura)
                self.assertEqual(res3, {"kitty_changed": True, "starship_changed": True})
                self.assertEqual(reload_mock.call_count, 2)
                self.assertIn("background #fceff0", (kitty / "vaverui-theme.conf").read_text())
                self.assertIn('gold = "#b84a6a"  # accent', starship.read_text())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_sync_terminal_theme_noop_without_terminal_configs(self):
        from vaverui import terminal
        from vaverui.themes import resolve_theme_tokens
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-term-none-"))
        try:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(tmp), "HOME": str(tmp)}, clear=False), \
                 mock.patch.object(terminal, "_reload_kitty") as reload_mock:
                os.environ.pop("STARSHIP_CONFIG", None)
                res = terminal.sync_terminal_theme(resolve_theme_tokens({"theme": "anime-paper"}))
                self.assertEqual(res, {"kitty_changed": False, "starship_changed": False})
                reload_mock.assert_not_called()
                self.assertFalse((tmp / "kitty").exists())
                self.assertFalse((tmp / "starship.toml").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class HyprlandTests(unittest.TestCase):
    def test_select_monitor(self):
        from vaverui.hyprland import select_monitor
        mons = [
            {"id": 0, "name": "DP-1", "focused": False},
            {"id": 1, "name": "eDP-1", "focused": True},
            {"id": 2, "name": "HDMI-A-1", "focused": False},
        ]
        self.assertEqual(select_monitor({"preferred_monitor": "primary"}, mons)["name"], "eDP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "DP-1"}, mons)["name"], "DP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "dp-1"}, mons)["name"], "DP-1")
        self.assertEqual(select_monitor({"preferred_monitor": "hdmi"}, mons)["name"], "HDMI-A-1")
        self.assertEqual(select_monitor({"preferred_monitor": "1"}, mons)["name"], "eDP-1")
        self.assertEqual(select_monitor({"preferred_monitor": 2}, mons)["name"], "HDMI-A-1")
        self.assertEqual(select_monitor({"preferred_monitor": "NOPE"}, mons)["name"], "eDP-1")
        self.assertIsNone(select_monitor({}, []))
        self.assertEqual(select_monitor({"preferred_monitor": 99}, mons)["name"], "DP-1")

    def test_get_monitors_parsing(self):
        from vaverui import hyprland
        fake = [
            {"id": 0, "name": "eDP-1", "width": 1920, "height": 1080, "x": 0, "y": 0,
             "scale": 1.0, "focused": True, "disabled": False, "reserved": [0, 58, 0, 0]},
            {"id": 1, "name": "DP-1", "width": 2560, "height": 1440, "x": 1920, "y": 0,
             "scale": 2.0, "focused": False, "disabled": True},
            {"id": 2, "name": "HDMI-A-1", "width": 1920, "height": 1080, "x": 1920, "y": 0,
             "scale": 1.0, "focused": False},
        ]
        with mock.patch.object(hyprland, "hyprctl_json", return_value=fake):
            mons = hyprland.get_monitors()
        self.assertEqual([m["name"] for m in mons], ["eDP-1", "HDMI-A-1"])
        self.assertTrue(mons[0]["focused"])
        self.assertEqual(mons[0]["reserved"], [0, 58, 0, 0])
        self.assertEqual(mons[1]["reserved"], [0, 0, 0, 0])
        self.assertEqual(mons[0]["active_workspace"], 0)
        self.assertEqual(mons[1]["x"], 1920)

    def test_lua_dispatch_translation(self):
        from vaverui import hyprland
        captured = []
        with mock.patch.object(hyprland, "dispatch_mode", return_value="lua"), \
             mock.patch.object(hyprland, "lua_dispatch", side_effect=lambda expr, timeout=1.5: captured.append(expr) or True):
            self.assertTrue(hyprland.dispatch("workspace", "3"))
            self.assertTrue(hyprland.dispatch("focuswindow", "address:0xabc"))
            self.assertTrue(hyprland.dispatch("togglespecialworkspace", "vaverui-desktop"))
            self.assertTrue(hyprland.dispatch("exec", "kitty"))
            self.assertFalse(hyprland.dispatch("hyprexpo:expo", "toggle"))
            self.assertTrue(hyprland.focus_window("0xabc"))
            self.assertTrue(hyprland.toggle_show_desktop("fm-desktop"))
            self.assertTrue(hyprland.goto_workspace(2))
        self.assertEqual(captured, [
            "hl.dsp.focus({ workspace = 3 })",
            'hl.dsp.focus({ window = "address:0xabc" })',
            'hl.dsp.workspace.toggle_special("vaverui-desktop")',
            'hl.dsp.exec_cmd("kitty")',
            'hl.dsp.focus({ window = "address:0xabc" })',
            'hl.dsp.workspace.toggle_special("fm-desktop")',
            "hl.dsp.focus({ workspace = 2 })",
        ])

    def test_legacy_dispatch_path(self):
        from vaverui import hyprland
        with mock.patch.object(hyprland, "dispatch_mode", return_value="legacy"), \
             mock.patch.object(hyprland, "hyprctl", return_value="ok") as hc:
            self.assertTrue(hyprland.dispatch("workspace", "3"))
            self.assertTrue(hyprland.focus_window("0xtest"))
            self.assertTrue(hyprland.toggle_show_desktop("fm-desktop"))
            self.assertTrue(hyprland.goto_workspace(4))
        self.assertEqual(hc.call_args_list[0], mock.call("dispatch", "workspace", "3", timeout=1.5))
        self.assertEqual(hc.call_args_list[1], mock.call("dispatch", "focuswindow", "address:0xtest", timeout=1.5))
        self.assertEqual(hc.call_args_list[2], mock.call("dispatch", "togglespecialworkspace", "fm-desktop", timeout=1.5))
        self.assertEqual(hc.call_args_list[3], mock.call("dispatch", "workspace", "4", timeout=1.5))

    def test_dispatch_mode_probe(self):
        from vaverui import hyprland
        old = hyprland._DISPATCH_MODE
        try:
            hyprland._DISPATCH_MODE = None
            ok_res = subprocess.CompletedProcess(["hyprctl"], 0, stdout="ok\n", stderr="")
            with mock.patch.object(hyprland.subprocess, "run", return_value=ok_res):
                self.assertEqual(hyprland.dispatch_mode(), "lua")
            hyprland._DISPATCH_MODE = None
            bad_res = subprocess.CompletedProcess(["hyprctl"], 0, stdout="Invalid dispatcher\n", stderr="")
            with mock.patch.object(hyprland.subprocess, "run", return_value=bad_res):
                self.assertEqual(hyprland.dispatch_mode(), "legacy")
        finally:
            hyprland._DISPATCH_MODE = old


class LyricsTests(unittest.TestCase):
    def test_parse_synced_lyrics(self):
        from vaverui.media import _parse_synced_lyrics
        lrc = (
            "[ar:Eve]\n"
            "[00:12.34] こんにちは\n"
            "[00:15.00][00:20.50] さようなら\n"
            "[00:25.10]<00:25.10>hello <00:26.00>world\n"
            "[00:30.00]\n"
        )
        parsed = _parse_synced_lyrics(lrc)
        self.assertEqual(parsed, [
            [12.34, "こんにちは"],
            [15.0, "さようなら"],
            [20.5, "さようなら"],
            [25.1, "hello world"],
        ])
        self.assertEqual(_parse_synced_lyrics(""), [])

    def test_to_romaji(self):
        from vaverui import media
        if media._get_kakasi() is None:
            self.skipTest("python-pykakasi not installed")
        self.assertEqual(media.to_romaji("Hello world"), "")
        self.assertEqual(media.to_romaji("この魔法が解けるまで"), "kono mahou ga tokerumade")
        self.assertEqual(media.to_romaji("朝が降るまでは"), "asa ga furumadewa")
        self.assertIn("keshiki", media.to_romaji("この景色を眺めていたいから"))
        self.assertEqual(media.to_romaji(""), "")

    def test_fetch_synced_lyrics_exact_and_search_fallback(self):
        from vaverui import media
        exact = {"syncedLyrics": "[00:01.00]exact line"}
        with mock.patch.object(media, "_http_json", return_value=exact) as hj:
            self.assertEqual(media._fetch_synced_lyrics("Shirayuki", "Eve"), [[1.0, "exact line"]])
            self.assertEqual(hj.call_count, 1)
            self.assertIn("/api/get?", hj.call_args[0][0])

        # /api/get fails (None) for every variant -> /api/search fallback picks
        # the result with the closest duration that actually has syncedLyrics.
        search = [
            {"duration": 100.0, "syncedLyrics": "[00:01.00]wrong"},
            {"duration": 180.0, "syncedLyrics": "[00:02.00]right"},
            {"duration": 179.0, "syncedLyrics": ""},
        ]
        calls = []

        def fake_http(url, timeout=2.5):
            calls.append(url)
            if "/api/search?" in url:
                return search
            return None

        with mock.patch.object(media, "_http_json", side_effect=fake_http):
            got = media._fetch_synced_lyrics("Song (feat. Guest) [Remastered]", "Artist & Other", 179.5)
        self.assertEqual(got, [[2.0, "right"]])
        self.assertTrue(any("/api/get?" in u for u in calls))
        self.assertTrue(any("/api/search?" in u for u in calls))
        # Cleaned variant (title without decorations, primary artist) is queried.
        self.assertTrue(any("Artist" in u and "Guest" not in u and "Remastered" not in u for u in calls))

    def test_fetch_failure_is_empty(self):
        from vaverui import media
        with mock.patch.object(media, "_http_json", return_value=None):
            self.assertEqual(media._fetch_synced_lyrics("Unknown", "Nobody"), [])


class MossTests(unittest.TestCase):
    def test_draw_all_species_and_skins(self):
        import cairo
        from vaverui.moss_render import MossState
        from vaverui.themes import COMPANION_SPECIES, MOSS_SKINS, resolve_moss_config
        for species in COMPANION_SPECIES:
            for skin in MOSS_SKINS:
                cfg = {"moss": {"species": species, "skin": skin, "scale": 1.0}}
                mc = resolve_moss_config(cfg)
                moss = MossState(area=(80, 80, 500, 320), cfg=cfg, seed=3)
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 420, 320)
                cr = cairo.Context(surf)
                now = time.monotonic()
                moss.update(0.016, now, cfg=cfg, playing=True, focus_running=False, pointer=None, allow_roam=True)
                moss.draw(cr, 100, 100, 1.0, now, mc, {"playing": True, "hovered": False})
                surf.flush()
                data = bytes(surf.get_data())
                self.assertTrue(any(data[i] for i in range(0, len(data), 97)),
                                f"nothing drawn for species={species} skin={skin}")

    def test_moods_and_interactions_do_not_crash(self):
        import cairo
        from vaverui.moss_render import MossState
        from vaverui.themes import resolve_moss_config
        cfg = {"moss": {"name": "Sprout", "species": "pebble", "skin": "forest-moss"}}
        mc = resolve_moss_config(cfg)
        moss = MossState(area=(60, 100, 800, 500), cfg=cfg, seed=7)
        now = time.monotonic()
        self.assertTrue(moss.contains(moss.x + 20, moss.y + 25, 1.0))
        moss.feel("dance", now)
        moss.feel("pet", now)
        moss.think("hello", now)
        moss.confetti(now)
        moss.feel("berry", now)
        moss.feel("sleep", now)
        moss.feel("wake", now)
        moss.feel("walk", now)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 400)
        cr = cairo.Context(surf)
        for step in range(20):
            now += 0.05
            moss.update(0.05, now, cfg=cfg, playing=False, focus_running=True, pointer=(moss.x, moss.y), allow_roam=True)
            moss.draw(cr, 40, 40, 1.0, now, mc, {"playing": False, "hovered": True})
        self.assertIn(moss.mood, {"calm", "walk", "run", "roam", "dance", "pet", "love", "cheer", "sleep",
                                  "wake", "yawn", "berry", "worried", "cry", "shy", "land", "thinking",
                                  "approach", "carry", "flip", "peekaboo", "nap"})
        self.assertIsNotNone(moss.mood)


class RailLauncherTests(unittest.TestCase):
    def test_top_launcher_removed(self):
        rail_src = (ROOT / "vaverui" / "rail.py").read_text(encoding="utf-8")
        themes_src = (ROOT / "vaverui" / "themes.py").read_text(encoding="utf-8")
        # The top circular launcher button was removed; the bottom Start menu stays.
        self.assertNotIn('make_button("launcher"', rail_src)
        self.assertNotIn(".fm-rail-launcher", themes_src)
        self.assertIn("Start menu", rail_src)

    def test_rail_positions_include_bottom_dock_default(self):
        from vaverui.themes import RAIL_POSITIONS, normalize_rail_position
        self.assertEqual(RAIL_POSITIONS, ("bottom", "left", "right"))
        self.assertEqual(normalize_rail_position(None), "bottom")
        self.assertEqual(normalize_rail_position("LEFT"), "left")
        self.assertEqual(normalize_rail_position("right"), "right")
        self.assertEqual(normalize_rail_position("sideways"), "bottom")
        self.assertEqual(normalize_rail_position("sideways", default="left"), "left")
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["rail_position"], "bottom")

    def test_bottom_dock_layout_support(self):
        rail_src = (ROOT / "vaverui" / "rail.py").read_text(encoding="utf-8")
        hud_src = (ROOT / "vaverui" / "hud.py").read_text(encoding="utf-8")
        themes_src = (ROOT / "vaverui" / "themes.py").read_text(encoding="utf-8")
        prefs_src = (ROOT / "vaverui" / "prefs.py").read_text(encoding="utf-8")
        # Horizontal dock inherits the paper strip styling in separate classes.
        self.assertIn(".fm-rail-bottom", themes_src)
        self.assertIn(".fm-rail-horizontal", themes_src)
        self.assertIn('add_class(root, "fm-rail-bottom")', rail_src)
        self.assertIn("Gtk.Orientation.HORIZONTAL if self.is_bottom", rail_src)
        # HUD lifts its widgets above the dock strip when it sits at the bottom.
        self.assertIn('"rail_h": rail_h, "rail_pos": rail_pos', hud_src)
        self.assertIn('return normalize_rail_position((self._cfg() or {}).get("rail_position"))', hud_src)
        self.assertIn("anchor_top = rail_pos == \"bottom\" and reserved[1] == 0", hud_src)
        self.assertIn('("bottom", "Bottom dock")', prefs_src)


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fm-test-rec-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_modes_args_elapsed_and_config_defaults(self):
        from vaverui.recorder import (
            RECORDER_MODES,
            RecorderController,
            format_elapsed,
            normalize_mode,
            normalize_quality,
        )
        self.assertEqual([m["label"] for m in RECORDER_MODES], ["Mute", "System sound", "System + mic"])
        self.assertEqual(normalize_mode("Mute"), "mute")
        self.assertEqual(normalize_mode("system sound"), "system")
        self.assertEqual(normalize_mode("System + mic"), "both")
        self.assertEqual(normalize_mode("system sound + mic"), "both")
        self.assertEqual(normalize_mode("nope"), "")
        self.assertEqual(normalize_quality("bogus"), "very_high")
        self.assertEqual(format_elapsed(0), "00:00")
        self.assertEqual(format_elapsed(65), "01:05")
        self.assertEqual(format_elapsed(3661), "1:01:01")

        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["recorder_audio"], "system")
        self.assertEqual(cfg["record_fps"], 60)
        self.assertEqual(cfg["record_quality"], "very_high")

        ctrl = RecorderController(
            record_dir=self.tmp / "rec",
            runtime_dir=self.tmp / "run",
            cache_dir=self.tmp / "cache",
            fps=999,
            quality="nope",
        )
        self.assertEqual(ctrl.fps, 120)
        self.assertEqual(ctrl.quality, "very_high")
        out = self.tmp / "out.mp4"
        ipc = self.tmp / "rec.sock"
        mute_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "mute", out, ipc)
        self.assertNotIn("-a", mute_args)
        self.assertIn("-w", mute_args)
        self.assertIn("screen", mute_args)
        system_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "system", out, ipc)
        self.assertEqual(system_args[system_args.index("-a") + 1], "default_output")
        both_args = ctrl.build_args("/usr/bin/gpu-screen-recorder", "both", out, ipc)
        self.assertEqual(both_args[both_args.index("-a") + 1], "default_output|default_input")

        ctrl.configure(audio_mode="both", fps=30, quality="high")
        self.assertEqual(ctrl.audio_mode, "both")
        self.assertEqual(ctrl.fps, 30)
        self.assertEqual(ctrl.quality, "high")
        self.assertEqual(ctrl.build_args("gsr", "mute", out, ipc)[4], "30")

    def _fake_tools(self):
        bin_dir = self.tmp / "fakebin"
        bin_dir.mkdir(exist_ok=True)
        gsr_log = self.tmp / "gsr.log"
        cli_log = self.tmp / "cli.log"
        gsr = bin_dir / "gpu-screen-recorder"
        gsr.write_text(
            "#!/usr/bin/env python3\n"
            "import os, signal, sys, time\n"
            "args = sys.argv[1:]\n"
            "log = os.environ.get('FAKE_GSR_LOG')\n"
            "if log:\n"
            "    open(log, 'a').write(' '.join(args) + '\\n')\n"
            "def val(flag):\n"
            "    return args[args.index(flag) + 1]\n"
            "out = val('-o')\n"
            "ipc = val('-ipc')\n"
            "open(out, 'wb').write(b'fake-video-data')\n"
            "open(ipc, 'w').write(str(os.getpid()))\n"
            "signal.signal(signal.SIGTERM, lambda *_a: sys.exit(0))\n"
            "signal.signal(signal.SIGINT, lambda *_a: sys.exit(0))\n"
            "while True:\n"
            "    time.sleep(0.05)\n",
            encoding="utf-8",
        )
        gsr.chmod(0o755)
        cli = bin_dir / "gsr-cli"
        cli.write_text(
            "#!/usr/bin/env python3\n"
            "import os, signal, sys\n"
            "args = sys.argv[1:]\n"
            "log = os.environ.get('FAKE_GSRCLI_LOG')\n"
            "if log:\n"
            "    open(log, 'a').write(' '.join(args) + '\\n')\n"
            "if '-ipc' not in args:\n"
            "    sys.exit(2)\n"
            "ipc = args[args.index('-ipc') + 1]\n"
            "cmd = args[2] if len(args) > 2 else ''\n"
            "if cmd == 'stop':\n"
            "    pid = int(open(ipc).read().strip())\n"
            "    os.kill(pid, signal.SIGTERM)\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        cli.chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
        env["FAKE_GSR_LOG"] = str(gsr_log)
        env["FAKE_GSRCLI_LOG"] = str(cli_log)
        return env, gsr_log, cli_log

    def test_start_pause_resume_stop_with_fake_recorder(self):
        from vaverui.recorder import RecorderController
        env, gsr_log, cli_log = self._fake_tools()
        changes = []
        notifs = []

        def wait_for(pred, timeout=5.0):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.02)
            return False

        with mock.patch.dict(os.environ, env, clear=False):
            ctrl = RecorderController(
                on_change=lambda: changes.append(ctrl.status()),
                on_notify=lambda title, body: notifs.append((title, body)),
                record_dir=self.tmp / "rec",
                runtime_dir=self.tmp / "run",
                cache_dir=self.tmp / "cache",
                audio_mode="both",
            )
            self.assertTrue(ctrl.start())
            self.assertTrue(wait_for(lambda: ctrl.state == "recording" and any(
                t == "Recording started" for t, _b in notifs)))
            status = ctrl.status()
            self.assertTrue(status["active"])
            self.assertEqual(status["audio_mode"], "both")
            self.assertEqual(status["audio_label"], "System + mic")
            out = Path(status["output"])
            self.assertTrue(out.is_file())
            args_text = gsr_log.read_text(encoding="utf-8")
            self.assertIn("-a default_output|default_input", args_text)
            self.assertIn("-q very_high", args_text)

            self.assertTrue(ctrl.toggle_pause())
            self.assertTrue(wait_for(lambda: ctrl.state == "paused"))
            self.assertTrue(ctrl.toggle_pause())
            self.assertTrue(wait_for(lambda: ctrl.state == "recording"))
            self.assertEqual(cli_log.read_text(encoding="utf-8").count("set-paused"), 2)

            self.assertTrue(ctrl.stop())
            self.assertTrue(wait_for(lambda: ctrl.state == "idle" and not ctrl.busy and any(
                t == "Recording saved" for t, _b in notifs)))
            final = ctrl.status()
            self.assertFalse(final["active"])
            self.assertEqual(final["last_saved"], str(out))
            self.assertEqual(final["error"], "")
            self.assertTrue(any(t == "Recording saved" and str(out) in b for t, b in notifs))
            self.assertTrue(changes)

    def test_missing_tool_reports_error(self):
        from vaverui.recorder import RecorderController
        notifs = []

        def wait_for(pred, timeout=5.0):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.02)
            return False

        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "empty")}, clear=False):
            ctrl = RecorderController(
                on_notify=lambda title, body: notifs.append((title, body)),
                record_dir=self.tmp / "rec",
                runtime_dir=self.tmp / "run",
                cache_dir=self.tmp / "cache",
                audio_mode="mute",
            )
            self.assertTrue(ctrl.start())
            self.assertTrue(wait_for(lambda: ctrl.state == "idle" and not ctrl.busy and ctrl.error))
            self.assertIn("not installed", ctrl.error)
            self.assertTrue(any(t == "Screen recorder" for t, _b in notifs))

    def test_ui_wiring_for_record_menu(self):
        panels_src = (ROOT / "vaverui" / "panels.py").read_text(encoding="utf-8")
        self.assertIn('"record", record_label', panels_src)
        self.assertIn('self.app.open_panel("recorder")', panels_src)
        self.assertIn("class RecorderPanel", panels_src)
        self.assertIn('"recorder": RecorderPanel', panels_src)

    def test_record_cli_command_resolution(self):
        try:
            from vaverui import app as app_mod
        except Exception as exc:  # pragma: no cover - depends on GTK typelibs
            self.skipTest(f"app import unavailable: {exc}")
        from types import SimpleNamespace

        def resolve(*argv):
            cmd, *rest = argv
            return app_mod._resolve_cli_command(SimpleNamespace(ipc=None, command=cmd, rest=rest))

        self.assertEqual(resolve("record"), "record:panel")
        self.assertEqual(resolve("record", "stop"), "record:stop")
        self.assertEqual(resolve("record", "pause"), "record:pause")
        self.assertEqual(resolve("record", "status"), "record:status")
        self.assertEqual(resolve("record", "system+mic"), "record:both")
        self.assertEqual(resolve("record", "system", "sound"), "record:system")
        self.assertEqual(resolve("record", "start", "mute"), "record:start:mute")
        self.assertEqual(resolve("record-pause"), "record:pause")
        self.assertEqual(resolve("panel", "recorder"), "open-panel:recorder")
        with self.assertRaises(SystemExit):
            resolve("record", "bogus-mode")


class IPCTests(unittest.TestCase):
    def test_socket_roundtrip(self):
        from vaverui import ipc
        tmp = Path(tempfile.mkdtemp(prefix="fm-test-ipc-"))
        old_runtime = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(tmp)
        sock_path = ipc.socket_path()
        self.assertEqual(sock_path, tmp / "vaverui.sock")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(sock_path))
        server.listen(4)
        server.settimeout(5)
        stop = threading.Event()

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except Exception:
                    break
                with conn:
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = conn.recv(1024)
                        if not chunk:
                            break
                        data += chunk
                    cmd = data.decode().strip()
                    reply = "pong" if cmd == "ping" else f"echo:{cmd}"
                    conn.sendall((reply + "\n").encode())

        th = threading.Thread(target=serve, daemon=True)
        th.start()
        try:
            self.assertTrue(ipc.daemon_running(timeout=1.0))
            self.assertEqual(ipc.send_command("status"), (True, "echo:status"))
            self.assertEqual(ipc.send_command("line1\nline2"), (True, "echo:line1 line2"))

            # Stop the fake server and remove its socket, then verify the client
            # reports not-running.  Still using the temp runtime dir so a real
            # daemon on /run/user/... cannot answer the ping.
            stop.set()
            server.close()
            sock_path.unlink()
            self.assertFalse(ipc.daemon_running(timeout=0.3))
        finally:
            stop.set()
            try:
                server.close()
            except Exception:
                pass
            try:
                sock_path.unlink()
            except Exception:
                pass
            if old_runtime is None:
                os.environ.pop("XDG_RUNTIME_DIR", None)
            else:
                os.environ["XDG_RUNTIME_DIR"] = old_runtime
        shutil.rmtree(tmp, ignore_errors=True)


class PrefsTests(unittest.TestCase):
    @unittest.skipUnless(HAVE_GTK, "GTK/Pango typelibs not available")
    def test_theme_label_markup_is_valid(self):
        from vaverui.prefs import _theme_label
        from vaverui.themes import THEME_PRESETS
        for key in THEME_PRESETS:
            for selected in (False, True):
                markup = _theme_label(key, selected)
                ok, _attrs, text, _accel = Pango.parse_markup(markup, -1, "\x00")
                self.assertTrue(ok, f"invalid markup for {key}: {markup}")
                self.assertIn(THEME_PRESETS[key]["label"], text)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.fake_home = Path(tempfile.mkdtemp(prefix="fm-test-home-"))
        hypr = self.fake_home / ".config" / "hypr"
        hypr.mkdir(parents=True)
        (hypr / "hyprland.lua").write_text(
            'hl.config({ general = { gaps_in = 2 } })\nrequire("autostart")\n', encoding="utf-8")
        self.cfg_dir = self.fake_home / ".config" / "vaverui"
        self.cfg_dir.mkdir(parents=True)
        self.cfg_dir.joinpath("config.json").write_text('{"theme": "matcha-sketch", "city": "Oslo"}', encoding="utf-8")
        self.kitty_dir = self.fake_home / ".config" / "kitty"
        self.kitty_dir.mkdir(parents=True)
        self.kitty_dir.joinpath("kitty.conf").write_text(
            "# test kitty config\ninclude mywife-theme.conf\nfont_size 12\n", encoding="utf-8")
        self.starship_path = self.fake_home / ".config" / "starship.toml"
        self.starship_path.write_text(
            'palette = "noctalia"\n\n[palettes.noctalia]\n'
            'gold = "#ffd54b"\nvoid_deep = "#05050f"\nvoid = "#0f1024"\n'
            'void_surface = "#111320"\nvoid_border = "#1e2030"\n'
            'teal = "#10f2c1"\nteal_dim = "#0dd1a8"\nmint = "#e2f4e7"\n'
            'fg = "#e8e8f0"\nfg_dim = "#9a9cb0"\nfg_muted = "#6b6d80"\n'
            'red = "#ff6b6b"\nred_bg = "#2a0d0d"\ngold_bg = "#2a2408"\n'
            'teal_bg = "#052a22"\nmint_bg = "#0a2a12"\n\n'
            '[character]\nsuccess_symbol = "[❯](bold fg:gold)"\n',
            encoding="utf-8",
        )
        self.env = dict(os.environ)
        self.env["HOME"] = str(self.fake_home)
        self.env["XDG_CONFIG_HOME"] = str(self.fake_home / ".config")
        self.env.pop("STARSHIP_CONFIG", None)
        # Isolate the IPC socket so wrappers/uninstaller in the fake HOME can
        # never stop a real running VaverUI daemon.
        run_dir = self.fake_home / "run"
        run_dir.mkdir()
        self.env["XDG_RUNTIME_DIR"] = str(run_dir)
        self.env.pop("VAVERUI_HOME", None)
        self.env.pop("VAVERUI_CONFIG_DIR", None)

    def tearDown(self):
        shutil.rmtree(self.fake_home, ignore_errors=True)

    def test_wallpaper_cli_uses_fake_awww(self):
        fake_bin = self.fake_home / "fakebin"
        fake_bin.mkdir()
        log = self.fake_home / "awww.log"
        fake_awww = fake_bin / "awww"
        fake_awww.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"" + str(log) + "\"\nexit 0\n",
            encoding="utf-8",
        )
        fake_awww.chmod(0o755)
        env = dict(self.env)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
        res = subprocess.run([str(ROOT / "bin" / "vaverui"), "wallpaper"], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        called = log.read_text(encoding="utf-8")
        self.assertIn("img", called)
        self.assertIn("wallpaper-anime-paper.png", called)
        self.assertIn("crop", called)
        res_bad = subprocess.run([str(ROOT / "bin" / "vaverui"), "wallpaper", "/nope/missing.png"],
                                 env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(res_bad.returncode, 0)
        saved = json.loads((self.cfg_dir / "config.json").read_text(encoding="utf-8"))
        self.assertTrue(saved["wallpaper_path"].endswith("wallpaper-anime-paper.png"))
        # Explicit choice is persisted as an absolute path for login restore.
        custom = self.fake_home / "Pictures" / "custom.png"
        custom.parent.mkdir(parents=True)
        custom.write_bytes(b"png")
        res_custom = subprocess.run([str(ROOT / "bin" / "vaverui"), "wallpaper", str(custom)],
                                    env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(res_custom.returncode, 0, res_custom.stderr)
        saved = json.loads((self.cfg_dir / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["wallpaper_path"], str(custom))
        self.assertIn(str(custom), (self.fake_home / "awww.log").read_text(encoding="utf-8"))

    def test_apply_wallpaper_starts_daemon_when_down(self):
        fake_bin = self.fake_home / "fakebin"
        fake_bin.mkdir(exist_ok=True)
        log = self.fake_home / "awww-daemon.log"
        up = self.fake_home / "daemon-up"
        awww = fake_bin / "awww"
        awww.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$*\" >> \"" + str(self.fake_home / "awww2.log") + "\"\n"
            "if [ \"$1\" = query ]; then\n"
            "  [ -f \"" + str(up) + "\" ] && exit 0\n"
            "  exit 1\n"
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        awww.chmod(0o755)
        daemon = fake_bin / "awww-daemon"
        daemon.write_text(
            "#!/bin/sh\n"
            "printf 'started\\n' >> \"" + str(log) + "\"\n"
            "touch \"" + str(up) + "\"\n",
            encoding="utf-8",
        )
        daemon.chmod(0o755)
        img = self.fake_home / "wall.png"
        img.write_bytes(b"png")
        env = dict(self.env)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
        code = (
            "import os, sys; sys.path.insert(0, sys.argv[1]); "
            "from vaverui import hyprland; "
            "p = hyprland.apply_wallpaper(sys.argv[2], transition=False); "
            "assert p == sys.argv[2], p"
        )
        with mock.patch.dict(os.environ, {"PATH": env["PATH"]}, clear=False):
            res = subprocess.run([sys.executable, "-c", code, str(ROOT), str(img)],
                                 env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("started", log.read_text(encoding="utf-8"))
        self.assertIn("img", (self.fake_home / "awww2.log").read_text(encoding="utf-8"))

    def test_install_idempotent_and_uninstall(self):
        res = subprocess.run([str(ROOT / "install.sh"), "--skip-checks"], env=self.env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        app_dir = self.fake_home / ".local" / "share" / "vaverui"
        bin_dir = self.fake_home / ".local" / "bin"
        self.assertTrue((app_dir / "vaverui" / "app.py").is_file())
        for name in ("vaverui", "vaverui-prefs", "vaverui-data", "vaverui-moss",
                     "vaverui-uninstall"):
            self.assertTrue(os.access(bin_dir / name, os.X_OK), name)
        # Existing user config is preserved, missing data files are seeded.
        self.assertEqual(json.loads((self.cfg_dir / "config.json").read_text())["theme"], "matcha-sketch")
        for f in ("todos.json", "notes.json", "agenda.ics", "memory.json"):
            self.assertTrue((self.cfg_dir / f).is_file(), f)
        hypr_lua = self.fake_home / ".config" / "hypr" / "hyprland.lua"
        text = hypr_lua.read_text()
        self.assertEqual(text.count('require("vaverui")'), 1)
        self.assertIn("vaverui: begin", text)
        self.assertTrue((self.fake_home / ".config" / "hypr" / "hyprland.lua.bak.vaverui").is_file())
        fragment_path = self.fake_home / ".config" / "hypr" / "vaverui.lua"
        fragment = fragment_path.read_text()
        self.assertIn("hl.on(\"hyprland.start\"", fragment)
        # Centered floating windows + optional hyprbars titlebar loader/config.
        self.assertIn("vaverui-float-all-windows", fragment)
        self.assertIn("hyprbars", fragment)
        self.assertIn("add_button", fragment)
        # Regression: loading the plugin during config parse crashed Hyprland.
        self.assertNotIn("hl.plugin.load", fragment)
        self.assertTrue(os.access(app_dir / "hypr" / "build-hyprbars.sh", os.X_OK))

        # Bundled OFL fonts are installed to the user font dir.
        font_dir = self.fake_home / ".local" / "share" / "fonts" / "vaverui"
        self.assertTrue((font_dir / "ZenMaruGothic-Regular.ttf").is_file())
        self.assertTrue((font_dir / "Kalam-Regular.ttf").is_file())

        # kitty + Starship are synced with the user's existing theme (matcha-sketch).
        kitty_conf = self.kitty_dir.joinpath("kitty.conf").read_text()
        self.assertEqual(kitty_conf.count("# vaverui: begin"), 1)
        self.assertEqual(kitty_conf.count("include vaverui-theme.conf"), 1)
        self.assertIn("include mywife-theme.conf", kitty_conf)  # original kept, overridden at end
        kitty_theme = self.kitty_dir.joinpath("vaverui-theme.conf").read_text()
        self.assertIn("background #f0f3e7", kitty_theme)
        self.assertIn("cursor #4e7d5b", kitty_theme)
        starship_conf = self.starship_path.read_text()
        self.assertIn('gold = "#4e7d5b"', starship_conf)
        self.assertIn('void_deep = "#f7fbf3"', starship_conf)
        self.assertIn("[character]", starship_conf)

        # Wrappers work from the installed location.
        ver = subprocess.run([str(bin_dir / "vaverui"), "--version"], env=self.env,
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("vaverui 1.0.0", ver.stdout)

        # Second install is idempotent (no duplicate include, no config clobber).
        res2 = subprocess.run([str(ROOT / "install.sh"), "--skip-checks"], env=self.env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(res2.returncode, 0, res2.stderr + res2.stdout)
        self.assertEqual(hypr_lua.read_text().count('require("vaverui")'), 1)
        self.assertEqual(json.loads((self.cfg_dir / "config.json").read_text())["theme"], "matcha-sketch")
        self.assertEqual(self.kitty_dir.joinpath("kitty.conf").read_text().count("# vaverui: begin"), 1)
        self.assertEqual(self.kitty_dir.joinpath("kitty.conf").read_text().count("include vaverui-theme.conf"), 1)

        # Uninstall --purge removes everything and strips the include block.
        res3 = subprocess.run([str(bin_dir / "vaverui-uninstall"), "--purge"], env=self.env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(res3.returncode, 0, res3.stderr + res3.stdout)
        self.assertFalse(app_dir.exists())
        self.assertFalse((bin_dir / "vaverui").exists())
        self.assertFalse(self.cfg_dir.exists())
        self.assertNotIn("vaverui", hypr_lua.read_text())
        self.assertIn('require("autostart")', hypr_lua.read_text())
        self.assertFalse((self.fake_home / ".config" / "hypr" / "vaverui.lua").exists())
        self.assertFalse(font_dir.exists())
        self.assertFalse(self.kitty_dir.joinpath("vaverui-theme.conf").exists())
        kitty_after = self.kitty_dir.joinpath("kitty.conf").read_text()
        self.assertNotIn("vaverui", kitty_after)
        self.assertIn("include mywife-theme.conf", kitty_after)
        self.assertIn("font_size 12", kitty_after)



class AppMenuTests(unittest.TestCase):
    """Headless tests for the Windows-style Start menu backend (appmenu.py)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vaverui-start-"))
        self.root = self.tmp / "user-apps"
        self.root.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _desktop(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        return path

    def test_parse_desktop_entries_filters_and_nested_ids(self):
        from vaverui import appmenu
        self._desktop("firefox.desktop", "[Desktop Entry]\nType=Application\nName=Firefox\n"
                      "GenericName=Web Browser\nComment=Browse the web\nExec=true %u\n"
                      "Icon=firefox\nCategories=Network;WebBrowser;\nKeywords=internet;web;\n")
        self._desktop("kitty.desktop", "[Desktop Entry]\nType=Application\nName=kitty\n"
                      "Exec=true\nTerminal=true\n")
        self._desktop("hidden.desktop", "[Desktop Entry]\nType=Application\nName=Hidden\n"
                      "Exec=true\nNoDisplay=true\n")
        self._desktop("hidden-flag.desktop", "[Desktop Entry]\nType=Application\nName=Gone\n"
                      "Exec=true\nHidden=true\n")
        self._desktop("link.desktop", "[Desktop Entry]\nType=Link\nName=Link\nURL=https://x\n")
        self._desktop("xfce.desktop", "[Desktop Entry]\nType=Application\nName=XFCE Only\n"
                      "Exec=true\nOnlyShowIn=XFCE;\n")
        self._desktop("nothl.desktop", "[Desktop Entry]\nType=Application\nName=No HL\n"
                      "Exec=true\nNotShowIn=Hyprland;\n")
        self._desktop("badtry.desktop", "[Desktop Entry]\nType=Application\nName=Bad\n"
                      "Exec=true\nTryExec=/nonexistent/vaverui-tool\n")
        self._desktop("noexec.desktop", "[Desktop Entry]\nType=Application\nName=NoExec\n")
        self._desktop("missing.desktop", "[Desktop Entry]\nType=Application\nName=MissingBin\n"
                      "Exec=vaverui-binary-that-does-not-exist --flag\n")
        self._desktop("nested/deep/editor.desktop",
                      "[Desktop Entry]\nType=Application\nName=Editor\nName[fr]=Éditeur\n"
                      "GenericName=Text Editor\nExec=true %F\nIcon=accessories-text-editor\n"
                      "Path=/tmp\nTerminal=false\n")
        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "Hyprland"}):
            entries = appmenu.list_desktop_entries([self.root])
        by_id = {e["id"]: e for e in entries}
        self.assertEqual(sorted(by_id), ["editor.desktop" if False else "firefox.desktop", "kitty.desktop", "nested-deep-editor.desktop"])
        fx = by_id["firefox.desktop"]
        self.assertEqual(fx["name"], "Firefox")
        self.assertEqual(fx["generic"], "Web Browser")
        self.assertEqual(fx["comment"], "Browse the web")
        self.assertEqual(fx["icon"], "firefox")
        self.assertEqual(fx["keywords"], ["internet", "web"])
        self.assertFalse(fx["terminal"])
        self.assertTrue(by_id["kitty.desktop"]["terminal"])
        ed = by_id["nested-deep-editor.desktop"]
        self.assertEqual(ed["name"], "Editor")  # localized keys ignored
        self.assertEqual(ed["generic"], "Text Editor")
        self.assertEqual(ed["path"], "/tmp")
        self.assertEqual([e["name"] for e in entries], ["Editor", "Firefox", "kitty"])

    def test_user_override_and_hidden_mask_system_copy(self):
        from vaverui import appmenu
        sysdir = self.tmp / "sys-apps"
        sysdir.mkdir()
        (sysdir / "foo.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=System Foo\nExec=true\n", encoding="utf-8")
        (sysdir / "bar.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=System Bar\nExec=true\n", encoding="utf-8")
        self._desktop("foo.desktop", "[Desktop Entry]\nType=Application\nName=User Foo\nExec=true\n")
        self._desktop("bar.desktop", "[Desktop Entry]\nType=Application\nName=System Bar\n"
                      "Exec=true\nHidden=true\n")
        entries = appmenu.list_desktop_entries([self.root, sysdir])
        self.assertEqual([(e["id"], e["name"]) for e in entries], [("foo.desktop", "User Foo")])

    def test_exec_field_codes_expansion(self):
        from vaverui import appmenu
        entry = {"name": "My App", "icon": "myicon", "file": "/usr/share/applications/my.desktop"}
        self.assertEqual(
            appmenu.expand_exec("myapp --file %f --icon %i %c %k %% %U", entry),
            ["myapp", "--file", "--icon", "--icon", "myicon", "My App",
             "/usr/share/applications/my.desktop", "%"],
        )
        self.assertEqual(appmenu.expand_exec("app --name=%c --desk=%k --pct=100%%", entry),
                         ["app", "--name=My App", "--desk=/usr/share/applications/my.desktop", "--pct=100%"])
        self.assertEqual(appmenu.expand_exec("app %F %u", entry), ["app"])
        self.assertEqual(appmenu.expand_exec("", entry), [])
        self.assertEqual(appmenu.expand_exec("app %i", {"name": "NoIcon"}), ["app"])
        # Quoted arguments survive shlex splitting.
        self.assertEqual(appmenu.expand_exec('sh -c "echo hello %u"', entry),
                         ["sh", "-c", "echo hello"])

    def test_search_ranking_and_fuzzy(self):
        from vaverui import appmenu
        entries = [
            {"id": "a.desktop", "name": "Firefox", "generic": "Web Browser", "keywords": ["internet"], "comment": "Browse the web"},
            {"id": "b.desktop", "name": "Files", "generic": "File Manager", "keywords": ["nautilus"], "comment": "Access files"},
            {"id": "c.desktop", "name": "kitty", "generic": "Terminal emulator", "keywords": [], "comment": "Fast terminal"},
            {"id": "d.desktop", "name": "Google Chrome", "generic": "Web Browser", "keywords": [], "comment": "Internet"},
        ]
        self.assertEqual(appmenu.search_entries(entries, ""), entries)
        self.assertEqual(appmenu.search_entries(entries, "  "), entries)
        self.assertEqual(appmenu.search_entries(entries, "firefox")[0]["id"], "a.desktop")
        self.assertEqual(appmenu.search_entries(entries, "chrome")[0]["id"], "d.desktop")
        self.assertEqual(appmenu.search_entries(entries, "web browser")[0]["id"], "a.desktop")
        self.assertEqual(appmenu.search_entries(entries, "file manager")[0]["id"], "b.desktop")
        self.assertEqual(appmenu.search_entries(entries, "nautilus")[0]["id"], "b.desktop")
        self.assertEqual(appmenu.search_entries(entries, "frefx")[0]["id"], "a.desktop")
        self.assertEqual(appmenu.search_entries(entries, "zzzz-nope"), [])

    def test_resolve_pinned_order_dedupe_and_fill(self):
        from vaverui import appmenu
        entries = [
            {"id": "alpha.desktop", "name": "Alpha"},
            {"id": "beta.desktop", "name": "Beta"},
            {"id": "gamma.desktop", "name": "Gamma"},
            {"id": "delta.desktop", "name": "Delta"},
        ]
        got = appmenu.resolve_pinned(entries, ["gamma.desktop", "Alpha", "missing.desktop", "gamma", "beta.desktop"], limit=4)
        self.assertEqual([e["id"] for e in got], ["gamma.desktop", "alpha.desktop", "beta.desktop", "delta.desktop"])
        self.assertEqual([e["id"] for e in appmenu.resolve_pinned(entries, [], limit=2)], ["alpha.desktop", "beta.desktop"])
        self.assertEqual([e["id"] for e in appmenu.resolve_pinned(entries, ["zzz"], limit=2)], ["alpha.desktop", "beta.desktop"])
        self.assertEqual(appmenu.resolve_pinned(entries, appmenu.DEFAULT_PINNED, limit=0), [])

    def test_launch_desktop_entry_spawns_detached_process(self):
        from vaverui import appmenu
        workdir = self.tmp / "work"
        workdir.mkdir()
        entry = {"id": "foo.desktop", "name": "Foo", "icon": "foo", "file": "/x/foo.desktop",
                 "exec": "foo --open %u", "path": str(workdir), "terminal": False}
        with mock.patch("vaverui.appmenu.subprocess.Popen") as popen:
            ok = appmenu.launch_desktop_entry(entry)
        self.assertTrue(ok)
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["foo", "--open"])
        self.assertEqual(kwargs["cwd"], str(workdir))
        self.assertTrue(kwargs["start_new_session"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(kwargs["stdout"], subprocess.DEVNULL)
        self.assertIs(kwargs["stderr"], subprocess.DEVNULL)

    def test_launch_terminal_entries_uses_kitty_or_terminal_e(self):
        from vaverui import appmenu
        entry = {"id": "btop.desktop", "name": "btop", "icon": "btop", "file": "/x/btop.desktop",
                 "exec": "btop", "path": "", "terminal": True}
        with mock.patch.dict(os.environ, {"TERMINAL": "kitty", "HOME": str(self.tmp)}), \
             mock.patch("vaverui.appmenu.subprocess.Popen") as popen:
            self.assertTrue(appmenu.launch_desktop_entry(entry))
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["kitty", "--directory", str(self.tmp), "btop"])
        self.assertIsNone(kwargs["cwd"])
        with mock.patch.dict(os.environ, {"TERMINAL": "alacritty", "HOME": str(self.tmp)}), \
             mock.patch("vaverui.appmenu.subprocess.Popen") as popen:
            self.assertTrue(appmenu.launch_desktop_entry(entry))
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["alacritty", "-e", "btop"])

    def test_launch_failures_return_false(self):
        from vaverui import appmenu
        entry = {"id": "foo.desktop", "name": "Foo", "exec": "foo", "file": "/x/foo.desktop"}
        with mock.patch("vaverui.appmenu.subprocess.Popen", side_effect=OSError("boom")):
            self.assertFalse(appmenu.launch_desktop_entry(entry))
        self.assertFalse(appmenu.launch_desktop_entry({"exec": "", "name": "Empty"}))
        with mock.patch.dict(os.environ, {"TERMINAL": "", "PATH": "/nonexistent"}), \
             mock.patch("vaverui.appmenu.subprocess.Popen") as popen:
            term_entry = dict(entry, terminal=True)
            self.assertFalse(appmenu.launch_desktop_entry(term_entry))
            popen.assert_not_called()

    def test_start_menu_wiring_and_css(self):
        app_src = (ROOT / "vaverui" / "app.py").read_text(encoding="utf-8")
        panels_src = (ROOT / "vaverui" / "panels.py").read_text(encoding="utf-8")
        themes_src = (ROOT / "vaverui" / "themes.py").read_text(encoding="utf-8")
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertIn('"apps": StartMenuPanel', panels_src)
        self.assertIn("class StartMenuPanel(PopoverBase)", panels_src)
        self.assertIn('add_class(btn, "fm-start-tile")', panels_src)
        # Built-in menu replaces wofi unless VAVERUI_LAUNCHER overrides it.
        self.assertIn('os.environ.get("VAVERUI_LAUNCHER"', app_src)
        self.assertIn('self.open_panel("apps")', app_src)
        self.assertIn('"launcher": "open-panel:apps"', app_src)
        self.assertIn('"apps": "open-panel:apps"', app_src)
        self.assertIn(".fm-start-tile", themes_src)
        self.assertIn(".fm-start-app", themes_src)
        self.assertIn(".fm-start-search", themes_src)
        self.assertIn(".fm-start-search-hint", themes_src)
        self.assertIn('label("Search apps...", ("fm-start-search-hint",))', panels_src)
        self.assertEqual(cfg["app_menu_pinned"][0], "firefox.desktop")
        self.assertIn("app_menu_pinned", (ROOT / "vaverui" / "config.py").read_text(encoding="utf-8"))
        lua = (ROOT / "hypr" / "vaverui.lua").read_text(encoding="utf-8")
        self.assertIn("panel apps", lua)
        self.assertIn("SUPER + ALT + Space", lua)
        # Tapping Super alone opens the Start menu on key release.
        self.assertIn('hl.bind("Super_L", hl.dsp.exec_cmd(bin .. " launcher"), { release = true })', lua)
        install_src = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("bindr = SUPER, Super_L, exec, $HOME/.local/bin/vaverui launcher", install_src)

    @unittest.skipUnless(HAVE_GTK, "GTK 3 typelibs not available")
    def test_start_menu_panel_class_registered(self):
        from vaverui import panels
        self.assertIs(panels.PANEL_CLASSES.get("apps"), panels.StartMenuPanel)
        self.assertEqual(panels.StartMenuPanel.name, "apps")
        self.assertTrue(panels.StartMenuPanel.wants_keyboard)

if __name__ == "__main__":
    unittest.main()
