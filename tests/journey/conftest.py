"""Shared fixtures for journey tests: an isolated 'user' on a throwaway machine."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ADAPTER_DIR = REPO / "shellmate" / "adapters"


@pytest.fixture
def home(tmp_path):
    """A fresh fake user profile. Nothing here touches the real one."""
    h = tmp_path / "home"
    for sub in ("AppData/Roaming", "AppData/Local", "Documents/PowerShell"):
        (h / sub).mkdir(parents=True)
    return h


@pytest.fixture
def user_env(home):
    env = dict(os.environ)
    env.update(
        USERPROFILE=str(home),
        HOME=str(home),
        APPDATA=str(home / "AppData" / "Roaming"),
        LOCALAPPDATA=str(home / "AppData" / "Local"),
        SM_NONINTERACTIVE="1",
        PYTHONIOENCODING="utf-8",
        PYTHONPATH=str(REPO) + os.pathsep + env.get("PYTHONPATH", ""),
        NO_COLOR="1",
    )
    for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY"):
        env.pop(k, None)
    return env


DAEMON_PORT = 9823  # fixed in shellmate/config/defaults.py, no override exists


def _port_listening(port=DAEMON_PORT) -> bool:
    import socket

    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _kill_daemons_of(home) -> list:
    """Kill python processes that belong to THIS test's fake home (matched by env)."""
    import psutil

    killed = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if "python" not in (p.info["name"] or "").lower():
                continue
            if p.environ().get("USERPROFILE") == str(home):
                p.kill()
                killed.append(p.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed


@pytest.fixture
def daemon_guard(home, user_env):
    """Safe real-daemon test: never touch a daemon we didn't start, never leak ours."""
    import time

    if _port_listening():
        pytest.skip(f"port {DAEMON_PORT} already in use (a real ShellMate daemon?); not touching it")
    yield
    subprocess.run(
        [sys.executable, "-m", "shellmate.cli.main", "disable"],
        env=user_env, cwd=str(REPO), capture_output=True, timeout=60,
    )
    leaked = _kill_daemons_of(home)
    time.sleep(0.5)
    assert not _port_listening(), f"daemon leaked on port {DAEMON_PORT} after test"
    # A leak that `sm disable` missed is itself a product bug worth knowing about.
    assert not leaked, f"`sm disable` left daemon process(es) running: {leaked}"


@pytest.fixture
def sm(user_env):
    """Run `sm <args>` the way a user would; returns CompletedProcess."""

    def run(*args, timeout=60, stdin=None):
        return subprocess.run(
            [sys.executable, "-m", "shellmate.cli.main", *args],
            env=user_env, cwd=str(REPO), capture_output=True, text=True,
            timeout=timeout, input=stdin, encoding="utf-8", errors="replace",
        )

    return run
