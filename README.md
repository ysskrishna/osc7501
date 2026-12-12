# OSC 7501


[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/ysskrishna/osc7501/blob/main/LICENSE)
[![Tests](https://github.com/ysskrishna/osc7501/actions/workflows/test.yml/badge.svg)](https://github.com/ysskrishna/osc7501/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/osc7501)](https://pypi.org/project/osc7501/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/osc7501?period=total&units=INTERNATIONAL_SYSTEM&left_color=GREY&right_color=BLUE&left_text=downloads)](https://pepy.tech/projects/osc7501)
[![Author site](https://img.shields.io/badge/author-ysskrishna.space-informational)](https://ysskrishna.space)
[![Context7](https://img.shields.io/badge/Context7-docs-18181B)](https://context7.com/ysskrishna/osc7501)
[![Ask DeepWiki](https://img.shields.io/badge/DeepWiki-ask-18181B)](https://deepwiki.com/ysskrishna/osc7501)

Report terminal program status with OSC 7501.

## Features

- **States**: `idle`, `working`, `done`, `blocked`, `error`, and `clear`
- **One job**: a context manager that repeats `app`, `id`, and `title` and closes the job for you
- **Safe text**: control characters become spaces before base64, so one newline cannot drop the report
- **Optional probe**: ask the terminal whether it supports OSC 7501
- **Zero dependencies**: the library only uses the Python standard library
- **TTY gate**: reports are skipped when stderr is a pipe, unless you pass `enabled=True`
- **tmux and screen passthrough**: reports are wrapped for the multiplexer automatically, so they reach the outer terminal
- **Command line**: `osc7501 working|blocked|done ...` for shell scripts and agent hooks, no Python needed

## Why OSC 7501?

OSC 9;4 progress can say that a program is busy, at a percentage, or failed. It has no message and no way to say the program is waiting on the user. A window title is one free-form string.

OSC 7501 adds a state, a reason (`permission`, `question`, or `auth`), and a stable `app` name. The terminal decides how to show that. A terminal that does not know the sequence ignores it, so sending a report is safe.

Spec: [Program Status Protocol, revision 0.4](https://control-codes.page/proposals/osc-7501/) (2026-10-10).

## Installation

```bash
pip install osc7501
```

## Usage Examples

### Helpers

```python
from osc7501 import blocked, done, working

working(progress=40, msg="Building docs")
blocked(kind="permission", msg="Approve deploy?")
done(msg="Docs built")
```

Each report replaces the terminal's record. Repeat every field you still want. `clear()` with no `id` removes every record in the terminal.

Reports go to stderr, and only when it is a terminal.

### One job

```python
from osc7501 import working

with working(app="make", msg="Building docs") as job:
    job.blocked(kind="question", msg="Overwrite config.toml?")
    job.done(msg="Docs built")
```

`working()` writes `working` when you call it, before the `with` block. Enter writes nothing more. A clean exit writes `done` with no message. An exception writes `error`. `KeyboardInterrupt` writes `idle`. If you already called `job.done()` or `job.error()`, the exit writes nothing.

`msg` for `kind="auth"` is the prompt, never the secret.

### Detection

```python
from osc7501 import detect

print(detect().result)
```

Call `detect()` before reading input. It can consume keystrokes typed during the wait. On Windows, or when `/dev/tty` cannot be opened, the result is `Detection.UNKNOWN`. Helpers never probe on their own.

## tmux and GNU screen

A multiplexer swallows OSC 7501 unless it is wrapped in a DCS passthrough. Since 1.1.0 the library wraps for you. `passthrough="auto"` is the default: it uses tmux when `$TMUX` is set and GNU screen when `$STY` is set. Outside a multiplexer nothing changes.

```python
from osc7501 import done

done(msg="Docs built")                      # auto: wraps when $TMUX or $STY is set
done(msg="Docs built", passthrough="tmux")  # always wrap for tmux
done(msg="Docs built", passthrough="none")  # never wrap
```

| `passthrough` | Behavior |
|---------------|----------|
| `"auto"` (default) | tmux if `$TMUX` is set, else screen if `$STY` is set, else no wrapping |
| `"tmux"` | `ESC P tmux ;` + report with every ESC doubled + `ESC \` |
| `"screen"` | `ESC P` + report + `ESC \`. The OSC ends with BEL inside the DCS, and long reports are split into 512-byte DCS chunks |
| `"none"` | Write the report as is |

Every helper (`idle`, `working`, `done`, `blocked`, `error`, `clear`) takes `passthrough`, and a `Job` repeats it for each report it writes. `encode()` is unchanged. To wrap a string yourself, use `osc7501.passthrough.wrap(sequence, mode)`.

**tmux must allow passthrough.** tmux 3.3 and later drop it by default. Add this to `~/.tmux.conf`, or run it once in a running server:

```bash
set -g allow-passthrough on        # in ~/.tmux.conf
tmux set -g allow-passthrough on   # in a running server
```

Without it tmux discards the report and nothing shows. The outer terminal must also support OSC 7501. `detect()` talks to `/dev/tty` and is not wrapped, so inside a multiplexer it usually reports `UNKNOWN`.

## Command line and agent hooks

`pip install osc7501` adds an `osc7501` command (also `python -m osc7501`). One command writes one report.

```bash
osc7501 working --app claude --msg "Thinking"
osc7501 blocked --app claude --kind permission --msg "Approve rm -rf build?"
osc7501 done --app claude --msg "Finished"
osc7501 clear
osc7501 detect          # exit 0 when the terminal supports OSC 7501
osc7501 --version
```

Commands: `idle`, `working`, `done`, `blocked`, `error`, `clear`, `detect`. Options: `--msg`, `--title`, `--app`, `--id` (`clear` takes only `--id`), `--kind` (blocked), `--progress` (working, blocked).

| Flag | Meaning |
|------|---------|
| `--passthrough auto\|tmux\|screen\|none` | Wrap for a multiplexer. Default `auto` |
| `--tty` | Write to `/dev/tty`, even when stdout and stderr are piped |
| `--stdout` | Write to stdout, even when it is not a terminal |
| `--strict` | Exit 1 when nothing could be written |

With neither `--tty` nor `--stdout`, the report goes to stderr if it is a terminal, then stdout if it is a terminal, then `/dev/tty`. Hook runners usually pipe stdio, so the `/dev/tty` fallback is what lets a hook reach your terminal. If no terminal can be opened the command still exits 0, so a hook never fails; pass `--strict` to see it. Exit codes: 0 written or nothing to write, 1 `--strict` with no terminal or `detect` not supported, 2 bad input.

### Claude Code hooks

In `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "osc7501 working --app claude --msg Thinking" }] }],
    "Notification":     [{ "hooks": [{ "type": "command", "command": "osc7501 blocked --app claude --kind permission --msg 'Needs your input'" }] }],
    "Stop":             [{ "hooks": [{ "type": "command", "command": "osc7501 done --app claude --msg Finished" }] }],
    "SessionEnd":       [{ "hooks": [{ "type": "command", "command": "osc7501 clear" }] }]
  }
}
```

### Cursor hooks

In `~/.cursor/hooks.json`:

```json
{
  "version": 1,
  "hooks": {
    "beforeSubmitPrompt": [{ "command": "osc7501 working --app cursor --msg Thinking" }],
    "stop":               [{ "command": "osc7501 done --app cursor --msg Finished" }],
    "sessionEnd":         [{ "command": "osc7501 clear" }]
  }
}
```

### Other agents

Any agent that runs a shell command on an event works the same way: call `osc7501 working` when it starts a turn, `osc7501 blocked --kind question` when it waits for you, and `osc7501 done` when it ends. Use `--id` per agent session when several share one terminal.

## Where reports show up

Which terminals show a report is tracked in the [awesome-osc7501 matrix](https://github.com/hyeebeen/awesome-osc7501). Inside tmux or screen the report must also pass through the multiplexer. See the section above.

## API Reference

| Name | Description |
|------|-------------|
| `encode(state, *, msg, title, app, id, kind, progress) -> str` | Build one sequence. Does not write. |
| `working(*, msg, title, app, id, progress, stream, enabled) -> Job` | Write `working` and return a `Job`. |
| `Job.update(*, progress, msg) -> bool` | Write another `working` report. Skips a byte-identical repeat. |
| `Job.blocked(*, kind, msg, progress) -> bool` | Write `blocked`, repeating `app`, `id`, and `title`. |
| `Job.done(*, msg) -> bool` / `Job.error` / `Job.idle` | Write that state. |
| `idle`, `done`, `error`, `blocked`, `clear` | Write one report. Return `True` only when bytes were written. |
| `query() -> str` | The `OSC 7501 ; ? ST` query. |
| `parse_reply(sequence) -> Support \| None` | Parse one reply. Missing lists mean the five states and three kinds. |
| `detect(*, timeout=0.2) -> Support` | Probe `/dev/tty`. `Support.supported` is true only for `Detection.SUPPORTED`. |
| `passthrough` keyword | On every helper and `working()`. `"auto"`, `"tmux"`, `"screen"`, or `"none"`. Default `"auto"`. |
| `osc7501.passthrough.wrap(sequence, mode="auto") -> str` | Wrap one sequence for tmux or screen. |
| `State`, `Kind` | `StrEnum` values. Plain strings are accepted too. |

## Learn More

- [Program Status Protocol (OSC 7501)](https://control-codes.page/proposals/osc-7501/)
- [Mitchell Hashimoto: A Terminal Protocol for Program Status](https://mitchellh.com/writing/program-status-osc7501)
- [awesome-osc7501](https://github.com/hyeebeen/awesome-osc7501)

## Acknowledgments

- [Mitchell Hashimoto](https://github.com/mitchellh), for the specification
- [Jonah Snider](https://github.com/jonahsnider), for [osc-status](https://github.com/jonahsnider/osc-status)
- [Adam Duke](https://github.com/adamvduke), for [pst](https://github.com/adamvduke/pst)

## Contributing

We welcome contributions! Please see our [Contributing Guide](https://github.com/ysskrishna/osc7501/blob/main/CONTRIBUTING.md) for details.

## Built and maintained by

OSC 7501 is built and maintained by:

| | Name | GitHub | Role |
|---|------|--------|------|
| <img src="https://github.com/ysskrishna.png?size=120" width="60" height="60" alt="Y. Siva Sai Krishna"> | **Y. Siva Sai Krishna** | [@ysskrishna](https://github.com/ysskrishna) | Creator |

## Changelog

See [CHANGELOG](CHANGELOG.md) for release history.

## Support

If you find this library helpful:

- ⭐ Star the repository
- 🐛 [Report issues](https://github.com/ysskrishna/osc7501/issues)
- 🔀 Submit pull requests
- 💝 [Sponsor on GitHub](https://github.com/sponsors/ysskrishna)

## License

MIT © [Y. Siva Sai Krishna](https://github.com/ysskrishna) — see [LICENSE](LICENSE) for details.

---

<p align="left">
  <a href="https://github.com/ysskrishna">Author's GitHub</a> •
  <a href="https://linkedin.com/in/ysskrishna">Author's LinkedIn</a> •
  <a href="https://ysskrishna.space">Author's site</a> •
  <a href="https://pypi.org/project/osc7501/">Package on PyPI</a> •
  <a href="https://github.com/ysskrishna/osc7501/issues">Report Issues</a>
</p>
