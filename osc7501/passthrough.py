"""Wrap an OSC 7501 report so tmux or GNU screen forwards it to the outer terminal."""

import os
from collections.abc import Mapping

MODES = ("auto", "tmux", "screen", "none")

_ESC = "\x1b"
_ST = "\x1b\\"
_BEL = "\x07"
# GNU screen drops a DCS string longer than 768 bytes, so long reports are split.
_SCREEN_CHUNK = 512


def check(mode: str | None) -> str:
    """Return the mode, or raise. ``None`` means ``"auto"``."""
    if mode is None:
        return "auto"
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError(f"unknown passthrough: {mode!r}")
    return mode


def resolve(mode: str | None = None, env: Mapping[str, str] | None = None) -> str:
    """Turn a mode into ``"tmux"``, ``"screen"``, or ``"none"``.

    ``"auto"`` picks tmux when ``$TMUX`` is set, then screen when ``$STY`` is set.
    """
    mode = check(mode)
    if mode != "auto":
        return mode
    environ = os.environ if env is None else env
    if environ.get("TMUX"):
        return "tmux"
    if environ.get("STY"):
        return "screen"
    return "none"


def wrap(sequence: str, mode: str | None = None, env: Mapping[str, str] | None = None) -> str:
    """Return ``sequence`` wrapped for the resolved multiplexer.

    tmux: ``ESC P tmux ; <sequence with every ESC doubled> ESC \\``. The multiplexer
    must allow it: ``set -g allow-passthrough on`` (tmux 3.3 and later).

    screen: ``ESC P <sequence> ESC \\``. The ST that ends the OSC would end the DCS
    early, so the OSC ends with BEL inside the DCS. Long reports are split into
    one DCS per chunk.
    """
    resolved = resolve(mode, env)
    if resolved == "none":
        return sequence
    if resolved == "tmux":
        return "\x1bPtmux;" + sequence.replace(_ESC, _ESC + _ESC) + _ST
    payload = sequence[: -len(_ST)] + _BEL if sequence.endswith(_ST) else sequence
    return "".join(
        f"\x1bP{payload[i : i + _SCREEN_CHUNK]}{_ST}" for i in range(0, len(payload), _SCREEN_CHUNK)
    )
