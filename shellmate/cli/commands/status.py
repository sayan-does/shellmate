"""`sm status`: is it running, and what is on. One short screen.

    ShellMate is running (pid 2210, up 00:12:31)
      Safety rules   on
      AI advice      on (Groq)
      Tab accepts    off (turn on: sm config set tab on)
      Shell hook     installed (PowerShell)
"""

from shellmate.daemon.lifecycle import check_daemon_status
from shellmate.ui.runtime.console_factory import ConsoleFactory

_OK_AGENT_STATES = {"running", "ready", "starting", "warming"}


def _uptime(seconds) -> str:
    s = int(seconds or 0)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def status():
    from shellmate.cli.summary import settings_rows

    daemon = check_daemon_status()
    console = ConsoleFactory().create()

    def out(line: str):
        console.print(line, markup=False, highlight=False)

    if daemon.get("status") == "running":
        out(f"ShellMate is running (pid {daemon.get('pid')}, up {_uptime(daemon.get('uptime_seconds'))})")
    else:
        out("ShellMate is not running. Start it: sm enable")

    for row in settings_rows():
        out(row)

    # Only trouble is worth a line: an agent that is neither running nor warming up.
    for name, state in (daemon.get("agents") or {}).items():
        if str(state) not in _OK_AGENT_STATES:
            out(f"  Problem        the {name} agent is {state}")

    # Non-fatal provider warnings (e.g. the AI model is unreachable), one line each.
    for warning in daemon.get("provider_warnings", []) or []:
        message = warning.get("message") if isinstance(warning, dict) else str(warning)
        if message:
            out(f"  Heads up       {message}")
