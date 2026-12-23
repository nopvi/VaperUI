"""Screen recording controller for VaverUI on Hyprland.

Records the desktop through ``gpu-screen-recorder`` (Wayland screencopy +
PipeWire audio) and controls it over its Unix IPC socket with ``gsr-cli``.
Three audio modes are supported: no audio (mute), desktop audio only, and
desktop audio mixed with the default microphone.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

RECORDER_MODES = (
    {
        "id": "mute",
        "label": "Mute",
        "detail": "No audio",
        "icon": "volume_muted",
        "audio_args": (),
    },
    {
        "id": "system",
        "label": "System sound",
        "detail": "Desktop audio only",
        "icon": "speakers",
        "audio_args": ("-a", "default_output"),
    },
    {
        "id": "both",
        "label": "System + mic",
        "detail": "Desktop audio and microphone",
        "icon": "ai",
        "audio_args": ("-a", "default_output|default_input"),
    },
)

_MODE_BY_ID = {m["id"]: m for m in RECORDER_MODES}

MODE_ALIASES = {
    "mute": "mute",
    "muted": "mute",
    "none": "mute",
    "off": "mute",
    "system": "system",
    "system sound": "system",
    "desktop": "system",
    "output": "system",
    "both": "both",
    "system+mic": "both",
    "system + mic": "both",
    "system sound + mic": "both",
    "system sound+mic": "both",
    "system+microphone": "both",
    "system + microphone": "both",
    "mic": "both",
    "microphone": "both",
}

QUALITY_CHOICES = ("low", "medium", "high", "very_high", "ultra")
ACTIVE_STATES = ("starting", "recording", "paused", "stopping")


def normalize_mode(value):
    """Return a canonical mode id (mute/system/both) or ``""``."""
    return MODE_ALIASES.get(str(value or "").strip().lower(), "")


def mode_info(mode):
    """Return the mode definition, falling back to System sound."""
    norm = normalize_mode(mode) or str(mode or "").strip().lower()
    return _MODE_BY_ID.get(norm) or _MODE_BY_ID["system"]


def normalize_quality(value):
    low = str(value or "").strip().lower()
    return low if low in QUALITY_CHOICES else "very_high"


def clamp_fps(value):
    try:
        fps = int(float(value))
    except (TypeError, ValueError):
        fps = 60
    return max(15, min(120, fps))


def format_elapsed(seconds):
    total = max(0, int(seconds or 0))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class RecorderController:
    """Owns the gpu-screen-recorder process and exposes a small state machine.

    States: idle -> starting -> recording <-> paused -> stopping -> idle.
    Process/IO work runs on worker threads; UI updates are marshalled back to
    the GTK main loop through ``dispatch`` (normally ``GLib.idle_add``).
    """

    def __init__(
        self,
        on_change=None,
        on_notify=None,
        dispatch=None,
        record_dir=None,
        runtime_dir=None,
        cache_dir=None,
        audio_mode="system",
        fps=60,
        quality="very_high",
        cursor=True,
    ):
        self.on_change = on_change or (lambda: None)
        self.on_notify = on_notify or (lambda _title, _body: None)
        self._dispatch = dispatch or (lambda fn: fn())
        self.record_dir = Path(record_dir).expanduser() if record_dir else self._default_record_dir()
        self.runtime_dir = Path(runtime_dir).expanduser() if runtime_dir else self._default_runtime_dir()
        self.cache_dir = Path(cache_dir).expanduser() if cache_dir else self._default_cache_dir()
        self.log_path = self.cache_dir / "recorder.log"
        self.audio_mode = normalize_mode(audio_mode) or "system"
        self.fps = clamp_fps(fps)
        self.quality = normalize_quality(quality)
        self.cursor = bool(cursor)
        self.state = "idle"
        self.proc = None
        self.output_path = None
        self.ipc_path = None
        self.elapsed_base = 0.0
        self.running_since = None
        self.error = ""
        self.last_saved = None
        self._busy = False
        self._closing = False
        self._cli_bin = None
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- paths
    @staticmethod
    def _default_record_dir():
        override = os.environ.get("VAVERUI_RECORD_DIR")
        if override:
            return Path(override).expanduser()
        return Path.home() / "Videos" / "Recordings"

    @staticmethod
    def _default_runtime_dir():
        return Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()).expanduser()

    @staticmethod
    def _default_cache_dir():
        override = os.environ.get("VAVERUI_CACHE_DIR")
        if override:
            return Path(override).expanduser()
        return Path(os.environ.get("XDG_CACHE_HOME", "~/.cache")).expanduser() / "vaverui"

    def _ipc_path(self):
        return self.runtime_dir / f"vaverui-recorder-{os.getpid()}.sock"

    # ------------------------------------------------------------- helpers
    @property
    def busy(self):
        return self._busy

    @property
    def active(self):
        return self.state in ACTIVE_STATES

    def elapsed(self):
        if self.state == "recording" and self.running_since is not None:
            return self.elapsed_base + max(0.0, time.monotonic() - self.running_since)
        return self.elapsed_base

    def status(self):
        info = mode_info(self.audio_mode)
        return {
            "state": self.state,
            "busy": bool(self._busy),
            "active": self.active,
            "recording": self.state in ("recording", "paused"),
            "audio_mode": self.audio_mode,
            "audio_label": info["label"],
            "elapsed": round(self.elapsed(), 2),
            "output": str(self.output_path) if self.output_path else "",
            "record_dir": str(self.record_dir),
            "fps": self.fps,
            "quality": self.quality,
            "last_saved": str(self.last_saved) if self.last_saved else "",
            "error": self.error,
        }

    def configure(self, *, record_dir=None, audio_mode=None, fps=None, quality=None):
        """Apply config changes; audio mode only changes while idle."""
        if record_dir:
            path = Path(record_dir).expanduser()
            if path != self.record_dir:
                self.record_dir = path
        if audio_mode is not None and self.state == "idle" and not self._busy:
            norm = normalize_mode(audio_mode)
            if norm:
                self.audio_mode = norm
        if fps is not None:
            self.fps = clamp_fps(fps)
        if quality is not None:
            self.quality = normalize_quality(quality)
        self._emit_change()

    def _post(self, fn):
        try:
            self._dispatch(fn)
        except Exception:
            try:
                fn()
            except Exception:
                pass

    def _emit_change(self):
        self._post(self.on_change)

    def _emit_notify(self, title, body):
        self._post(lambda: self.on_notify(title, body))

    def set_audio_mode(self, mode):
        if self.state != "idle" or self._busy:
            return False
        norm = normalize_mode(mode)
        if not norm:
            return False
        self.audio_mode = norm
        self._emit_change()
        return True

    def build_args(self, gsr_bin, mode, output, ipc):
        args = [
            str(gsr_bin), "-w", "screen", "-f", str(clamp_fps(self.fps)),
            "-q", normalize_quality(self.quality),
            "-cursor", "yes" if self.cursor else "no",
        ]
        args.extend(mode_info(mode)["audio_args"])
        args.extend(["-o", str(output), "-ipc", str(ipc)])
        return args

    # -------------------------------------------------------------- start
    def start(self, mode=None):
        if self._busy:
            return False
        if mode is not None:
            norm = normalize_mode(mode)
            if not norm:
                self.error = f"Unknown audio mode: {mode} (use mute, system or both)"
                self._emit_change()
                return False
            if self.state != "idle":
                return False
            self.audio_mode = norm
        elif self.state != "idle":
            return False
        self._closing = False
        self._busy = True
        self.error = ""
        self.state = "starting"
        self._emit_change()
        chosen = self.audio_mode
        threading.Thread(target=self._start_worker, args=(chosen,), daemon=True).start()
        return True

    def _log_tail(self):
        try:
            lines = [ln.strip() for ln in self.log_path.read_text(errors="ignore").splitlines() if ln.strip()]
            errs = [ln for ln in lines if "error" in ln.lower() or "fail" in ln.lower()]
            return (errs[-1] if errs else (lines[-1] if lines else ""))[:160]
        except Exception:
            return ""

    def _start_worker(self, mode):
        proc = None
        out = None
        ipc = None
        logf = None
        try:
            gsr = shutil.which("gpu-screen-recorder")
            cli = shutil.which("gsr-cli")
            if not gsr or not cli:
                raise RuntimeError("gpu-screen-recorder is not installed (pacman -S gpu-screen-recorder)")
            self._cli_bin = cli
            self.record_dir.mkdir(parents=True, exist_ok=True)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self.runtime_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
            out = self.record_dir / f"vaverui-recording-{stamp}.mp4"
            n = 2
            while out.exists():
                out = self.record_dir / f"vaverui-recording-{stamp}-{n}.mp4"
                n += 1
            ipc = self._ipc_path()
            try:
                ipc.unlink()
            except FileNotFoundError:
                pass
            args = self.build_args(gsr, mode, out, ipc)
            logf = open(self.log_path, "w", encoding="utf-8")
            proc = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=logf,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            with self._lock:
                self.proc = proc
            deadline = time.monotonic() + 6.0
            ready = False
            while time.monotonic() < deadline:
                if self._closing:
                    raise RuntimeError("Recorder cancelled")
                if proc.poll() is not None:
                    break
                if ipc.exists():
                    ready = True
                    break
                time.sleep(0.05)
            if not ready:
                raise RuntimeError(self._log_tail() or "Recorder failed to start")
            if self._closing:
                raise RuntimeError("Recorder cancelled")
            self._post(lambda: self._finish_start(True, (proc, out, ipc, mode), ""))
        except Exception as exc:
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if ipc is not None:
                try:
                    ipc.unlink()
                except Exception:
                    pass
            if out is not None:
                try:
                    if out.exists() and out.stat().st_size == 0:
                        out.unlink()
                except Exception:
                    pass
            msg = str(exc) or repr(exc)
            self._post(lambda: self._finish_start(False, None, msg))
        finally:
            if logf is not None:
                try:
                    logf.close()
                except Exception:
                    pass

    def _finish_start(self, ok, payload, msg):
        self._busy = False
        if not ok:
            with self._lock:
                self.proc = None
            self.state = "idle"
            self.error = msg or "Recorder failed to start"
            self._emit_change()
            self._emit_notify("Screen recorder", self.error)
            return False
        proc, out, ipc, mode = payload
        if self._closing:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                pass
            try:
                ipc.unlink()
            except Exception:
                pass
            self.state = "idle"
            self._emit_change()
            return False
        with self._lock:
            self.proc = proc
        self.output_path = out
        self.ipc_path = ipc
        self.elapsed_base = 0.0
        self.running_since = time.monotonic()
        self.state = "recording"
        self.error = ""
        self._emit_change()
        self._emit_notify("Recording started", f"{mode_info(mode)['label']} • {out}")
        return False

    # ------------------------------------------------------------------ ipc
    def _ipc_call(self, ipc, *args, timeout=8.0):
        cli = self._cli_bin or shutil.which("gsr-cli")
        if not cli or ipc is None:
            return False, "gsr-cli is not installed"
        try:
            res = subprocess.run(
                [cli, "-ipc", str(ipc), *[str(a) for a in args]],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, "Recorder command timed out"
        except Exception as exc:
            return False, str(exc) or repr(exc)
        if res.returncode == 0:
            return True, (res.stdout or "").strip()
        lines = [ln.strip() for ln in (res.stderr or res.stdout or "").splitlines() if ln.strip()]
        return False, lines[-1] if lines else "Recorder command failed"

    def _ipc(self, *args, timeout=8.0):
        ipc = self.ipc_path
        if ipc is None:
            return False, "Recorder is not running"
        deadline = time.monotonic() + 1.5
        while True:
            ok, msg = self._ipc_call(ipc, *args, timeout=timeout)
            if ok or time.monotonic() >= deadline:
                return ok, msg
            time.sleep(0.1)

    # ------------------------------------------------------ pause / resume
    def set_paused(self, paused):
        if self._busy:
            return False
        paused = bool(paused)
        if paused and self.state != "recording":
            return False
        if not paused and self.state != "paused":
            return False
        self._busy = True
        self._emit_change()
        threading.Thread(target=self._pause_worker, args=(paused,), daemon=True).start()
        return True

    def toggle_pause(self):
        if self._busy:
            return False
        if self.state == "recording":
            return self.set_paused(True)
        if self.state == "paused":
            return self.set_paused(False)
        return False

    def _pause_worker(self, target_paused):
        ok, msg = self._ipc("set-paused", "true" if target_paused else "false")
        self._post(lambda: self._finish_pause(ok, target_paused, msg))

    def _finish_pause(self, ok, target_paused, msg):
        self._busy = False
        if ok:
            now = time.monotonic()
            if target_paused:
                if self.running_since is not None:
                    self.elapsed_base += max(0.0, now - self.running_since)
                self.running_since = None
                self.state = "paused"
            else:
                self.running_since = now
                self.state = "recording"
            self.error = ""
        else:
            self.error = msg or "Could not update recorder state"
            self._emit_notify("Screen recorder", self.error)
        self._emit_change()
        return False

    # --------------------------------------------------------------- stop
    def stop(self):
        if self._busy or self.state not in ("recording", "paused"):
            return False
        if self.state == "recording" and self.running_since is not None:
            self.elapsed_base += max(0.0, time.monotonic() - self.running_since)
        self.running_since = None
        self.state = "stopping"
        self._busy = True
        self._emit_change()
        threading.Thread(target=self._stop_worker, daemon=True).start()
        return True

    def _stop_worker(self):
        ok = True
        msg = ""
        saved = None
        with self._lock:
            proc = self.proc
            ipc = self.ipc_path
            path = self.output_path
        try:
            if proc is not None and proc.poll() is None and ipc is not None:
                ipc_ok, ipc_msg = self._ipc("stop", timeout=10.0)
                if not ipc_ok:
                    msg = ipc_msg
            if proc is not None:
                try:
                    proc.wait(timeout=8.0)
                except subprocess.TimeoutExpired:
                    try:
                        proc.terminate()
                        proc.wait(timeout=2.0)
                    except Exception:
                        try:
                            proc.kill()
                            proc.wait(timeout=2.0)
                        except Exception:
                            pass
                    ok = False
                    msg = msg or "Recorder had to be terminated"
            if path is not None and path.exists() and path.stat().st_size > 0:
                saved = path
            else:
                ok = False
                msg = msg or "Recording file was not created"
        except Exception as exc:
            ok = False
            msg = str(exc) or repr(exc)
        finally:
            if ipc is not None:
                try:
                    ipc.unlink()
                except Exception:
                    pass
        self._post(lambda: self._finish_stop(ok, saved, msg))

    def _finish_stop(self, ok, saved, msg):
        self._busy = False
        with self._lock:
            self.proc = None
        self.output_path = None
        self.ipc_path = None
        self.running_since = None
        self.elapsed_base = 0.0
        self.state = "idle"
        if saved is not None:
            self.last_saved = saved
        if ok and saved is not None:
            self.error = ""
            self._emit_notify("Recording saved", str(saved))
        else:
            self.error = msg or "Failed to save recording"
            self._emit_notify("Screen recorder", self.error)
        self._emit_change()
        return False

    # ------------------------------------------------------------- monitor
    def check_alive(self):
        if self._busy or self.state not in ("recording", "paused"):
            return False
        proc = self.proc
        if proc is not None and proc.poll() is None:
            return False
        saved = None
        path = self.output_path
        if path is not None and path.exists() and path.stat().st_size > 0:
            saved = path
        ipc = self.ipc_path
        with self._lock:
            self.proc = None
        self.output_path = None
        self.ipc_path = None
        self.running_since = None
        self.elapsed_base = 0.0
        self.state = "idle"
        if ipc is not None:
            try:
                ipc.unlink()
            except Exception:
                pass
        if saved is not None:
            self.last_saved = saved
            self.error = ""
            self._emit_notify("Recorder stopped unexpectedly", f"Saved: {saved}")
        else:
            self.error = "Recorder stopped unexpectedly"
            self._emit_notify("Screen recorder", self.error)
        self._emit_change()
        return True

    def shutdown(self):
        self._closing = True
        with self._lock:
            proc = self.proc
            ipc = self.ipc_path
        if proc is not None and proc.poll() is None and ipc is not None and ipc.exists():
            self._ipc_call(ipc, "stop", timeout=5.0)
        if proc is not None:
            try:
                proc.wait(timeout=6.0)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        if ipc is not None:
            try:
                ipc.unlink()
            except Exception:
                pass
        with self._lock:
            self.proc = None
        self.output_path = None
        self.ipc_path = None
        self.running_since = None
        self.elapsed_base = 0.0
        self._busy = False
        self.state = "idle"
