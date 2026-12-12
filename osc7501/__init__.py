"""Report terminal program status with OSC 7501."""

from importlib import metadata as _metadata

from osc7501.encode import Kind, State, encode
from osc7501.terminal import (
    Detection,
    Job,
    Support,
    blocked,
    clear,
    detect,
    done,
    error,
    idle,
    parse_reply,
    query,
    working,
)

try:
    __version__ = _metadata.version("osc7501")
except _metadata.PackageNotFoundError:  # pragma: no cover - source tree without metadata
    __version__ = "unknown"

__all__ = [
    "Detection",
    "Job",
    "Kind",
    "State",
    "Support",
    "blocked",
    "clear",
    "detect",
    "done",
    "encode",
    "error",
    "idle",
    "parse_reply",
    "query",
    "working",
]
