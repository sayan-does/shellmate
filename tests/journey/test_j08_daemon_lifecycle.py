"""J08-J10, J20, J21: enable -> status -> talk to the daemon -> disable, with a real
daemon, driven in a real terminal. Guarded so a real user daemon is never touched
and nothing is leaked (see conftest.daemon_guard)."""

import json
import socket
import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.conftest import DAEMON_PORT, _port_listening

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
SM = f'& "{sys.executable}" -m shellmate.cli.main'


def ipc(command: str, **fields) -> dict:
    """Send one JSON request to the daemon the way the adapters do."""
    with socket.create_connection(("127.0.0.1", DAEMON_PORT), timeout=10) as s:
        s.sendall(json.dumps({"command": command, "request_id": "t1", **fields}).encode())
        s.settimeout(15)
        chunks = []
        try:
            while True:
                b = s.recv(65536)
                if not b:
                    break
                chunks.append(b)
                try:
                    return json.loads(b"".join(chunks))
                except ValueError:
                    continue
        except socket.timeout:
            pass
    return json.loads(b"".join(chunks))


@pytest.fixture
def term(user_env, daemon_guard):
    env = dict(user_env)
    env.pop("NO_COLOR", None)  # a real user has colour
    t = T.Terminal.launch(env=env, cwd=str(REPO), cols=110, rows=60, name="j08")
    try:
        yield t
    finally:
        t.close()


def run(term, cmd, quiet=3.0, timeout=60):
    term.press("Ctrl+L")
    time.sleep(0.4)
    term.paste(f"{SM} {cmd}")
    term.press("Enter")
    term.wait_for_idle(quiet, timeout=timeout)
    return term.screen_text()


def test_full_daemon_journey(term):
    # J08 enable: stages complete, ends Ready, says what is active
    out = run(term, "enable")
    term.screenshot("enable")
    assert "Ready" in out, out
    assert "Autocomplete" in out and "Consequence preview" in out, out
    assert "Traceback" not in out and "Error" not in out, out
    assert _port_listening(), "enable printed Ready but nothing is listening"

    # J09 status while running
    out = run(term, "status")
    term.screenshot("status-running")
    assert "Running" in out or "running" in out, out
    for agent in ("watcher", "librarian", "environment", "command_chain", "query"):
        assert agent in out, f"agent {agent} missing from status:\n{out}"

    # J20 endpoints, the same calls the adapters make
    assert ipc("health").get("healthy") is True
    hit = ipc("/instant-check", partial="rm -rf /")
    assert hit.get("matched") is True, hit
    miss = ipc("/instant-check", partial="ls -la")
    assert miss.get("matched") is False, miss

    # J21 no API key: deterministic path still answers, status says keys are missing
    out = run(term, "status")
    assert "not_configured" in out or "not configured" in out.lower(), out

    # J10 disable
    out = run(term, "disable")
    term.screenshot("disable")
    assert "disabled" in out.lower(), out
    time.sleep(1.0)
    assert not _port_listening(), "disable said done but the daemon is still listening"

    # status after disable says Stopped
    out = run(term, "status")
    assert "Stopped" in out or "stopped" in out, out


def test_enable_twice_is_idempotent(term):
    run(term, "enable")
    assert _port_listening()
    out = run(term, "enable")
    term.screenshot("enable-twice")
    assert "Traceback" not in out, out
    assert _port_listening()
    assert "already" in out.lower() or "Ready" in out, out


def test_disable_when_not_running_is_friendly(term):
    out = run(term, "disable")
    term.screenshot("disable-idle")
    assert "Traceback" not in out, out
