"""Help / usage scene: one short screen, no boxes, no flags."""

from __future__ import annotations

from rich.console import Console, Group
from rich.text import Text

from shellmate.cli.version import VERSION
from shellmate.ui.runtime import tokens

# (command, what it does). Flags (--dry-run, --no-color, ...) are deliberately not listed:
# NO_COLOR is honoured, and the rest are advanced. See docs/TUI_REDESIGN.md.
_ROWS = [
    ("sm install", "Set up your shell"),
    ("sm enable", "Start ShellMate"),
    ("sm disable", "Stop ShellMate"),
    ("sm status", "Is it running? Is AI on?"),
    ("sm config", "Add an API key, turn Tab autocomplete on/off"),
    ("sm uninstall", "Remove it"),
]


def render_help(*, console_width: int | None = None) -> Group:
    pad = max(len(cmd) for cmd, _ in _ROWS) + 2
    lines = [
        Text(f"ShellMate {VERSION} - a safety net for your shell commands", style="bold"),
        Text(""),
    ]
    for cmd, desc in _ROWS:
        row = Text("  ")
        row.append(cmd.ljust(pad), style=tokens.ACCENT)
        row.append(desc)
        lines.append(row)
    lines.append(Text(""))
    lines.append(Text("First time?  sm install, then sm enable.", style=tokens.MUTED))
    lines.append(Text("Curious about a command?  Type [?your question] after it.", style=tokens.MUTED))
    return Group(*lines)


def print_help(console: Console | None = None) -> None:
    from shellmate.ui.runtime.console_factory import ConsoleFactory

    c = console or ConsoleFactory().create()
    c.print(render_help(console_width=c.width), soft_wrap=False)
