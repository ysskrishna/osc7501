import pytest

from osc7501 import Job, blocked, clear, done, encode, idle, working
from osc7501 import passthrough as pt
from osc7501.terminal import _write


class _Stream:
    def __init__(self, *, tty: bool = True) -> None:
        self.tty = tty
        self.buf: list[str] = []

    def write(self, data: str) -> int:
        self.buf.append(data)
        return len(data)

    def isatty(self) -> bool:
        return self.tty

    def flush(self) -> None:
        pass

    @property
    def text(self) -> str:
        return "".join(self.buf)


SEQ = encode("done", app="make", msg="Docs built")


def test_tmux_wraps_in_dcs_and_doubles_every_esc() -> None:
    wrapped = pt.wrap(SEQ, "tmux")
    assert wrapped == "\x1bPtmux;\x1b\x1b]7501;" + SEQ[len("\x1b]7501;") : -2] + "\x1b\x1b\\" + "\x1b\\"
    assert wrapped.startswith("\x1bPtmux;")
    assert wrapped.endswith("\x1b\\")
    # Inner payload, with tmux's doubling undone, is the original report.
    inner = wrapped[len("\x1bPtmux;") : -2].replace("\x1b\x1b", "\x1b")
    assert inner == SEQ


def test_tmux_payload_has_no_single_esc() -> None:
    inner = pt.wrap(SEQ, "tmux")[len("\x1bPtmux;") : -2]
    assert "\x1b" not in inner.replace("\x1b\x1b", "")


def test_screen_wraps_in_dcs_and_ends_the_osc_with_bel() -> None:
    wrapped = pt.wrap(SEQ, "screen")
    assert wrapped == "\x1bP" + SEQ[:-2] + "\x07" + "\x1b\\"
    # The only ST is the DCS terminator, so screen does not end the DCS early.
    assert wrapped.count("\x1b\\") == 1


def test_screen_splits_long_reports_into_chunks_under_the_limit() -> None:
    long_seq = encode("working", msg="x" * 1000, title="y" * 100)
    wrapped = pt.wrap(long_seq, "screen")
    chunks = wrapped.split("\x1b\\")[:-1]
    assert len(chunks) > 1
    assert all(chunk.startswith("\x1bP") and len(chunk) - 2 <= 512 for chunk in chunks)
    rebuilt = "".join(chunk[2:] for chunk in chunks)
    assert rebuilt == long_seq[:-2] + "\x07"


def test_none_is_a_no_op() -> None:
    assert pt.wrap(SEQ, "none") == SEQ


def test_default_is_auto() -> None:
    assert pt.wrap(SEQ) == SEQ
    assert pt.check(None) == "auto"


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, "none"),
        ({"TMUX": "/tmp/tmux-1000/default,123,0"}, "tmux"),
        ({"STY": "123.pts-0.host"}, "screen"),
        ({"TMUX": "", "STY": ""}, "none"),
        ({"TMUX": "/tmp/t,1,0", "STY": "1.pts"}, "tmux"),
    ],
)
def test_auto_detection(env: dict[str, str], expected: str) -> None:
    assert pt.resolve("auto", env) == expected
    assert pt.resolve(None, env) == expected


def test_explicit_modes_ignore_the_environment() -> None:
    assert pt.resolve("none", {"TMUX": "x"}) == "none"
    assert pt.resolve("tmux", {}) == "tmux"
    assert pt.resolve("screen", {"TMUX": "x"}) == "screen"


@pytest.mark.parametrize("bad", ["TMUX", "yes", "", True, 1])
def test_unknown_mode_raises(bad: object) -> None:
    with pytest.raises(ValueError, match="unknown passthrough"):
        pt.check(bad)  # type: ignore[arg-type]


def test_auto_reads_tmux_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = _Stream()
    assert done(app="make", stream=stream) is True
    assert stream.text == encode("done", app="make")
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0")
    stream = _Stream()
    assert done(app="make", stream=stream) is True
    assert stream.text == pt.wrap(encode("done", app="make"), "tmux")


def test_every_helper_accepts_passthrough() -> None:
    for fn, kwargs in (
        (idle, {}),
        (done, {}),
        (blocked, {"kind": "permission"}),
        (clear, {}),
    ):
        stream = _Stream()
        assert fn(stream=stream, passthrough="tmux", **kwargs) is True  # type: ignore[operator]
        assert stream.text.startswith("\x1bPtmux;\x1b\x1b]7501;")
        stream = _Stream()
        assert fn(stream=stream, passthrough="none", **kwargs) is True  # type: ignore[operator]
        assert stream.text.startswith("\x1b]7501;")


def test_working_job_wraps_every_report(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TMUX", "x")
    stream = _Stream()
    with working(app="make", msg="Build", stream=stream) as job:
        job.blocked(kind="question", msg="Overwrite?")
    reports = stream.buf
    assert len(reports) == 3  # working, blocked, done on exit
    assert all(r.startswith("\x1bPtmux;") and r.endswith("\x1b\\") for r in reports)


def test_job_with_explicit_none_ignores_tmux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TMUX", "x")
    stream = _Stream()
    job = working(app="make", stream=stream, passthrough="none")
    assert isinstance(job, Job)
    assert stream.text == encode("working", app="make")


def test_job_skips_a_byte_identical_repeat_inside_tmux() -> None:
    stream = _Stream()
    job = working(msg="a", stream=stream, passthrough="tmux")
    assert job.update(msg="a") is False
    assert len(stream.buf) == 1


def test_a_pipe_still_receives_nothing_inside_tmux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TMUX", "x")
    stream = _Stream(tty=False)
    assert done(stream=stream) is False
    assert stream.buf == []


def test_enabled_true_still_forces_a_write_inside_tmux() -> None:
    stream = _Stream(tty=False)
    assert done(stream=stream, enabled=True, passthrough="tmux") is True
    assert stream.text == pt.wrap(encode("done"), "tmux")


def test_bad_passthrough_raises_even_when_disabled() -> None:
    with pytest.raises(ValueError, match="unknown passthrough"):
        done(stream=_Stream(tty=False), passthrough="zellij")
    with pytest.raises(ValueError, match="unknown passthrough"):
        working(stream=_Stream(tty=False), passthrough="zellij")


def test_write_default_passthrough_matches_v1_0_signature() -> None:
    stream = _Stream()
    assert _write(SEQ, stream, True) is True
    assert stream.text == SEQ
