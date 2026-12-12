import io
import sys
from importlib import metadata

import pytest

import osc7501
from osc7501 import encode
from osc7501 import passthrough as pt
from osc7501.cli import main


class _Out(io.StringIO):
    def __init__(self, *, tty: bool) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


def _run(monkeypatch: pytest.MonkeyPatch, argv: list[str], *, out_tty: bool = False, err_tty: bool = False):
    out, err = _Out(tty=out_tty), _Out(tty=err_tty)
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    code = main(argv)
    return code, out.getvalue(), err.getvalue()


def test_stdout_writes_one_report_even_when_piped(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out, err = _run(monkeypatch, ["working", "--stdout", "--msg", "Thinking", "--app", "claude", "--id", "s1"])
    assert code == 0
    assert out == encode("working", msg="Thinking", app="claude", id="s1")
    assert err == ""


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["idle"], encode("idle")),
        (["done", "--msg", "ok", "--title", "T"], encode("done", msg="ok", title="T")),
        (["error", "--msg", "boom"], encode("error", msg="boom")),
        (["working", "--progress", "40"], encode("working", progress=40)),
        (["blocked", "--kind", "permission", "--msg", "Run rm?"], encode("blocked", kind="permission", msg="Run rm?")),
        (["blocked", "--kind", "auth", "--progress", "10"], encode("blocked", kind="auth", progress=10)),
        (["clear"], encode("clear")),
        (["clear", "--id", "a/b"], encode("clear", id="a/b")),
    ],
)
def test_each_command_matches_encode(monkeypatch: pytest.MonkeyPatch, argv: list[str], expected: str) -> None:
    code, out, _ = _run(monkeypatch, [*argv, "--stdout"])
    assert code == 0
    assert out == expected


def test_passthrough_tmux_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    _, out, _ = _run(monkeypatch, ["done", "--stdout", "--passthrough", "tmux"])
    assert out == pt.wrap(encode("done"), "tmux")


def test_passthrough_screen_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    _, out, _ = _run(monkeypatch, ["done", "--stdout", "--passthrough", "screen"])
    assert out == pt.wrap(encode("done"), "screen")


def test_passthrough_defaults_to_auto_from_tmux_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0")
    _, out, _ = _run(monkeypatch, ["done", "--stdout"])
    assert out == pt.wrap(encode("done"), "tmux")
    _, out, _ = _run(monkeypatch, ["done", "--stdout", "--passthrough", "none"])
    assert out == encode("done")


def test_auto_prefers_a_terminal_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out, err = _run(monkeypatch, ["done"], err_tty=True)
    assert (code, out, err) == (0, "", encode("done"))


def test_auto_falls_back_to_a_terminal_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    _, out, err = _run(monkeypatch, ["done"], out_tty=True)
    assert (out, err) == (encode("done"), "")


def test_tty_flag_writes_to_dev_tty(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    sink = tmp_path / "tty"
    real_open = open

    def fake_open(path, mode="r", *a, **kw):
        return real_open(sink if path == "/dev/tty" else path, mode, *a, **kw)

    monkeypatch.setattr("builtins.open", fake_open)
    code, out, err = _run(monkeypatch, ["done", "--tty", "--msg", "hi"])
    assert (code, out, err) == (0, "", "")
    assert sink.read_text() == encode("done", msg="hi")


def test_auto_uses_dev_tty_when_stdio_is_piped(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    sink = tmp_path / "tty"
    real_open = open
    monkeypatch.setattr("builtins.open", lambda p, m="r", *a, **k: real_open(sink if p == "/dev/tty" else p, m, *a, **k))
    code, out, err = _run(monkeypatch, ["working"])
    assert (code, out, err) == (0, "", "")
    assert sink.read_text() == encode("working")


def _no_tty(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(path, *a, **k):
        raise OSError("no tty")

    monkeypatch.setattr("builtins.open", deny)


def test_no_terminal_is_exit_0_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _no_tty(monkeypatch)
    assert _run(monkeypatch, ["done"]) == (0, "", "")


def test_no_terminal_with_strict_is_exit_1(monkeypatch: pytest.MonkeyPatch) -> None:
    _no_tty(monkeypatch)
    code, out, err = _run(monkeypatch, ["done", "--strict"])
    assert code == 1
    assert out == ""
    assert "no terminal" in err


def test_invalid_field_exits_2_and_writes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["done", "--stdout", "--app", "bad app"])
    assert exc.value.code == 2


def test_progress_out_of_range_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["working", "--stdout", "--progress", "101"])
    assert exc.value.code == 2


def test_clear_rejects_msg(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["clear", "--stdout", "--msg", "x"])
    assert exc.value.code == 2


def test_progress_is_not_valid_for_done(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["done", "--stdout", "--progress", "5"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [[], ["bogus"], ["done", "--passthrough", "zellij"], ["done", "--stdout", "--tty"], ["blocked", "--kind", "nope"]],
)
def test_usage_errors_exit_2(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, argv)
    assert exc.value.code == 2


def test_version_exits_0(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["--version"])
    assert exc.value.code == 0
    assert sys.stdout.getvalue() == f"osc7501 {osc7501.__version__}\n"  # type: ignore[attr-defined]
    assert osc7501.__version__ == metadata.version("osc7501")


def test_help_lists_every_command(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, ["--help"])
    assert exc.value.code == 0
    text = sys.stdout.getvalue()  # type: ignore[attr-defined]
    for name in ("idle", "working", "done", "blocked", "error", "clear", "detect", "allow-passthrough"):
        assert name in text


def test_subcommand_help_lists_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit):
        _run(monkeypatch, ["blocked", "--help"])
    text = sys.stdout.getvalue()  # type: ignore[attr-defined]
    for flag in ("--passthrough", "--tty", "--stdout", "--kind", "--progress", "--msg", "--strict"):
        assert flag in text


def test_detect_exit_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    from osc7501 import Detection, Support

    monkeypatch.setattr("osc7501.cli.detect", lambda timeout: Support(Detection.SUPPORTED, frozenset(), frozenset()))
    code, out, _ = _run(monkeypatch, ["detect"])
    assert (code, out) == (0, "supported\n")
    monkeypatch.setattr("osc7501.cli.detect", lambda timeout: Support(Detection.UNKNOWN, frozenset(), frozenset()))
    code, out, _ = _run(monkeypatch, ["detect"])
    assert (code, out) == (1, "unknown\n")


def test_python_dash_m_entrypoint() -> None:
    import subprocess

    proc = subprocess.run(
        [sys.executable, "-m", "osc7501", "done", "--stdout", "--passthrough", "none", "--msg", "hi"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout == encode("done", msg="hi")


def test_cli_subprocess_exit_code_on_bad_input() -> None:
    import subprocess

    proc = subprocess.run(
        [sys.executable, "-m", "osc7501", "done", "--stdout", "--app", "bad app"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "invalid app" in proc.stderr
