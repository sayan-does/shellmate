"""B27 (bash side): ps_client has an `--ask` mode so a shell without sockets can ask `/ask`."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from shellmate.ipc.ps_client import PSReadLineSyncClient

REPO = Path(__file__).resolve().parents[1]


def test_ask_sync_sends_the_cleaned_command_questions_and_width():
    fake = AsyncMock(return_value={"status": "ok", "answered": True, "preview_lines": [{"text": "A: x", "role": "answer"}]})
    with patch("shellmate.ipc.client.ShellMateClient.send_ask", fake):
        res = PSReadLineSyncClient().ask_sync("rm -rf ./build", ["why dangerous", "what next"], width=70)
    assert res["answered"] is True
    fake.assert_awaited_once()
    args, kwargs = fake.await_args
    assert args[0] == "rm -rf ./build" and list(args[1]) == ["why dangerous", "what next"]
    assert kwargs.get("width") == 70


def test_ask_sync_turns_a_failure_into_an_error_dict_not_an_exception():
    with patch("shellmate.ipc.client.ShellMateClient.send_ask", AsyncMock(side_effect=RuntimeError("boom"))):
        res = PSReadLineSyncClient().ask_sync("ls", ["q"], width=80)
    assert res["status"] == "error" and res["error"]


def test_cli_flag_exists_and_prints_json_even_when_no_daemon_runs():
    # no daemon on the fixed port in a unit run: the answer must still be valid JSON with an error
    r = subprocess.run([sys.executable, str(REPO / "shellmate" / "ipc" / "ps_client.py"), "ls", "--ask", "why", "--width", "60"],
                       capture_output=True, text=True, timeout=60, cwd=str(REPO), env={**__import__("os").environ, "PYTHONPATH": str(REPO)})
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert "status" in data
