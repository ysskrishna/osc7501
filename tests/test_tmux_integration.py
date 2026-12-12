"""Run osc7501 inside a real tmux server and read what tmux sends to the outer terminal."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

import pytest

if sys.platform == "win32":
    pytest.skip("tmux integration needs a POSIX pty", allow_module_level=True)

import pty  # noqa: E402
import select  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("tmux") is None, reason="tmux is not installed")

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run_in_tmux(pane_args: str, *, allow_passthrough: bool = True) -> bytes:
    """Start a tmux client on a pty, run the pane command, return the client's output bytes."""
    sock = f"osc7501-{uuid.uuid4().hex[:8]}"
    cmd = f"{sys.executable} -m osc7501 {pane_args}; sleep 1"
    conf = "set -g allow-passthrough on\n" if allow_passthrough else "set -g allow-passthrough off\n"
    conf_path = os.path.join(tempfile.gettempdir(), f"{sock}.conf")
    with open(conf_path, "w") as handle:
        handle.write(conf)
    env = {**os.environ, "PYTHONPATH": _REPO, "TERM": "xterm-256color"}
    env.pop("TMUX", None)
    pid, fd = pty.fork()
    if pid == 0:  # child: becomes the tmux client
        os.execvpe("tmux", ["tmux", "-L", sock, "-f", conf_path, "new-session", "-x", "80", "-y", "24", cmd], env)
    out = b""
    deadline = time.monotonic() + 4
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([fd], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
    finally:
        subprocess.run(["tmux", "-L", sock, "kill-server"], capture_output=True, check=False)
        try:
            os.close(fd)
        except OSError:
            pass
        os.waitpid(pid, 0)
        os.unlink(conf_path)
    return out


def test_pane_has_tmux_set_and_auto_wraps_so_the_outer_terminal_gets_a_clean_osc() -> None:
    out = _run_in_tmux("working --msg Thinking --app claude --id s1 --tty")
    assert b"\x1b]7501;state=working:id=s1:app=claude:msg=VGhpbmtpbmc=\x1b\\" in out


def test_passthrough_none_is_dropped_by_tmux() -> None:
    out = _run_in_tmux("working --msg Thinking --app claude --tty --passthrough none")
    assert b"7501;state=working" not in out


def test_passthrough_tmux_flag_reaches_the_outer_terminal() -> None:
    out = _run_in_tmux("done --msg Done --app claude --tty --passthrough tmux")
    assert b"\x1b]7501;state=done:app=claude:msg=RG9uZQ==\x1b\\" in out


def test_tmux_drops_the_report_when_allow_passthrough_is_off() -> None:
    out = _run_in_tmux("working --app claude --tty", allow_passthrough=False)
    assert b"7501;state=working" not in out
