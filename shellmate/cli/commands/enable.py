"""`sm enable`: start the daemon and say what is on, in a handful of lines.

    Starting ShellMate... ready (1.4s)
      Safety rules   on
      AI advice      off - no API key (add one: sm config)
      Tab accepts    off (turn on: sm config set tab on)
"""

import contextlib
import io
import os
import time

from shellmate.daemon.lifecycle import (
    _query_daemon_status,
    _wait_for_daemon_ready,
    start_daemon,
)
from shellmate.daemon.session import read_session
from shellmate.config.defaults import get_default_config

READY_TIMEOUT = 30.0


def _fail(message: str, hint: str, code: int = 1):
    from shellmate.cli.main import print_error_panel

    print_error_panel(message, hint)
    raise SystemExit(code)


def enable():
    """Start the daemon (autocomplete mode)."""
    from shellmate.cli.summary import settings_rows
    from shellmate.ui.runtime.console_factory import ConsoleFactory

    # Unix autocomplete surface needs ble.sh; Windows uses the PowerShell adapter.
    if os.name != "nt" and not _check_blesh_installed():
        _fail("ble.sh not found", "install it from https://github.com/akinomyoga/ble.sh, then run: sm install")
    if os.name == "nt" and not _powershell_adapter_present():
        _fail("the PowerShell adapter is missing", "sm install")

    console = ConsoleFactory().create()
    console.print("Starting ShellMate... ", end="")
    t0 = time.time()

    # start_daemon talks to stdout; capture it and say it our way.
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        started = start_daemon(wait_ready=False)
    said = captured.getvalue().lower()

    if "already running" in said:
        console.print("already running. Check it: sm status")
        return
    if not started:
        console.print("failed.")
        if "in use" in said:
            cfg = get_default_config()["daemon"]
            _fail(f"port {cfg['port']} is used by another program", "sm disable")
        _fail("could not start the daemon", "sm status")

    cfg = get_default_config()["daemon"]
    session = read_session() or {}
    ready = _wait_for_daemon_ready(session.get("pid", 0), cfg["host"], cfg["port"], timeout=READY_TIMEOUT)
    if not ready:
        console.print("not ready.")
        _fail(f"ShellMate did not become ready in {int(READY_TIMEOUT)}s", "sm status")

    console.print(f"[green]ready[/] ({time.time() - t0:.1f}s)")
    for row in settings_rows(hook_only_if_missing=True):
        console.print(row, markup=False, highlight=False)

    # Non-fatal warnings the daemon raised at startup (e.g. the AI model is unreachable).
    try:
        warnings = (_query_daemon_status(cfg["host"], cfg["port"]) or {}).get("provider_warnings", []) or []
    except Exception:
        warnings = []
    for w in warnings:
        message = w.get("message") if isinstance(w, dict) else str(w)
        if message:
            console.print(f"  Heads up       {message}", markup=False, highlight=False)


def _check_blesh_installed():
    """Check if ble.sh is already installed"""
    blesh_paths = [
        os.path.expanduser("~/.local/share/blesh/ble.sh"),
        os.path.expanduser("~/ble.sh/out/ble.sh"),
    ]
    return any(os.path.exists(p) for p in blesh_paths)


def _powershell_adapter_present():
    """The adapter file ships inside the package; missing means a broken install."""
    try:
        from shellmate.cli.commands.install import _get_adapter_src

        return _get_adapter_src("powershell_adapter.ps1").exists()
    except Exception:
        return False
