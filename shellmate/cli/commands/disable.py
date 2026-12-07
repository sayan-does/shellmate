"""`sm disable`: one plain line.

    ShellMate stopped.            (it was running)
    ShellMate is not running.     (nothing to do)
"""

import contextlib
import io

from shellmate.daemon.lifecycle import stop_daemon


def disable():
    from shellmate.ui.runtime.console_factory import ConsoleFactory
    from rich.text import Text

    console = ConsoleFactory().create()

    # stop_daemon prints its own progress; capture it and say it our way.
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        stop_daemon()
    said = captured.getvalue()

    if "not running" in said.lower():
        console.print(Text("ShellMate is not running."))
        return
    console.print(Text("ShellMate stopped."))
    for line in said.splitlines():
        if line.lower().startswith("warning"):
            console.print(Text(f"  Heads up       {line.split(':', 1)[-1].strip()}"))
