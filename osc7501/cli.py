"""Command line interface: ``osc7501 working --msg "Thinking"``. For agent hooks and shell scripts."""

import argparse
import os
import sys
from collections.abc import Sequence
from importlib import metadata
from typing import IO

from osc7501 import passthrough as _passthrough
from osc7501.encode import Kind, State, encode
from osc7501.terminal import _write, detect

_STATES = [state.value for state in State]
_PROGRESS_STATES = ("working", "blocked")


def _version() -> str:
    try:
        return metadata.version("osc7501")
    except metadata.PackageNotFoundError:  # pragma: no cover - source tree without metadata
        return "unknown"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="osc7501",
        description="Write one OSC 7501 program status report. Built for agent hooks.",
        epilog="Inside tmux, run: tmux set -g allow-passthrough on",
    )
    parser.add_argument("--version", action="version", version=f"osc7501 {_version()}")

    output = argparse.ArgumentParser(add_help=False)
    output.add_argument(
        "--passthrough",
        choices=_passthrough.MODES,
        default="auto",
        help="wrap the report for tmux or GNU screen (default: auto, from $TMUX / $STY)",
    )
    where = output.add_mutually_exclusive_group()
    where.add_argument("--tty", action="store_true", help="write to /dev/tty, even when stdio is piped")
    where.add_argument("--stdout", action="store_true", help="write to stdout, even when it is not a terminal")
    output.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 when nothing could be written (default: exit 0, so a hook never fails)",
    )

    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    for state in _STATES:
        p = sub.add_parser(state, parents=[output], help=f"write {state}")
        p.add_argument("--id", help="record id, up to 8 segments of [A-Za-z0-9_.+-]")
        if state != "clear":
            p.add_argument("--msg", help="message text")
            p.add_argument("--title", help="title text")
            p.add_argument("--app", help="app name, [A-Za-z0-9_.+-]{1,32}")
        if state == "blocked":
            p.add_argument("--kind", choices=[kind.value for kind in Kind], help="why it is blocked")
        if state in _PROGRESS_STATES:
            p.add_argument("--progress", type=int, help="0 to 100")

    probe = sub.add_parser("detect", help="ask /dev/tty whether it supports OSC 7501 (exit 0 if so)")
    probe.add_argument("--timeout", type=float, default=0.2, help="seconds to wait (default 0.2)")
    return parser


def _open_tty() -> IO[str] | None:
    try:
        return open("/dev/tty", "w", encoding="ascii")
    except OSError:
        return None


def _is_tty(stream: object) -> bool:
    isatty = getattr(stream, "isatty", None)
    return bool(isatty()) if isatty is not None else False


def _emit(args: argparse.Namespace, sequence: str) -> bool:
    """Write to the chosen target. Auto picks a terminal on stderr, then stdout, then /dev/tty."""
    if args.stdout:
        return _write(sequence, sys.stdout, True, args.passthrough)
    if args.tty:
        tty = _open_tty()
        if tty is None:
            return False
        with tty:
            return _write(sequence, tty, True, args.passthrough)
    for stream in (sys.stderr, sys.stdout):
        if _is_tty(stream):
            return _write(sequence, stream, True, args.passthrough)
    tty = _open_tty()
    if tty is None:
        return False
    with tty:
        return _write(sequence, tty, True, args.passthrough)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. Returns 0 on success, 1 for ``--strict`` with no terminal, 2 for bad input."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "detect":
        support = detect(timeout=args.timeout)
        print(support.result.value)
        return 0 if support.supported else 1

    fields = {
        name: getattr(args, name, None) for name in ("msg", "title", "app", "id", "kind", "progress")
    }
    try:
        sequence = encode(args.command, **fields)
    except ValueError as exc:
        parser.exit(2, f"osc7501: error: {exc}\n")
    try:
        wrote = _emit(args, sequence)
    except BrokenPipeError:
        # Piped to something that closed early, such as `head`. Park stdout so exit is quiet.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        wrote = False
    if not wrote and args.strict:
        print("osc7501: no terminal to write to", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
