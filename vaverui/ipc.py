"""Unix-socket IPC between the VaverUI CLI/keybinds and the daemon.

The daemon listens on ``$XDG_RUNTIME_DIR/vaverui.sock`` (falling back to
``/tmp/vaverui-$UID.sock``).  The protocol is intentionally tiny: one
newline-terminated command per connection and a single newline-terminated
reply.
"""

import os
import socket
from pathlib import Path


SOCKET_NAME = "vaverui.sock"


def socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if runtime and os.path.isdir(runtime):
        return Path(runtime) / SOCKET_NAME
    return Path(f"/tmp/vaverui-{os.getuid()}.sock")


def send_command(cmd, timeout=4.0):
    """Send a command to the running daemon.  Returns ``(ok, reply)``."""
    path = socket_path()
    text = str(cmd or "").strip().replace("\n", " ")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(max(0.2, float(timeout)))
            sock.connect(str(path))
            sock.sendall((text + "\n").encode("utf-8"))
            chunks = []
            total = 0
            while total < 65536:
                data = sock.recv(4096)
                if not data:
                    break
                chunks.append(data)
                total += len(data)
        reply = b"".join(chunks).decode("utf-8", "replace").strip()
        return True, reply
    except Exception as exc:
        return False, str(exc)


def daemon_running(timeout=0.5):
    ok, reply = send_command("ping", timeout=timeout)
    return bool(ok and reply == "pong")
