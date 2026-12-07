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
