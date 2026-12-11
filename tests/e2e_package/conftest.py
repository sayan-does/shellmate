"""Shared fixtures for pip-package e2e tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tests.e2e.helpers.daemon_utils import kill_stale_daemons
from tests.e2e_package.helpers.package_utils import (
    PackageDaemonController,
    build_wheel,
    create_installed_env,
    home_env,
    seed_enable_prerequisites,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def pytest_configure(config):
    config.addinivalue_line("markers", "package_e2e: installed-wheel e2e tests")
    config.addinivalue_line("markers", "windows: Windows-only tests")
    config.addinivalue_line("markers", "linux: Linux-only tests")
    config.addinivalue_line("markers", "requires_api: needs real API keys")
    config.addinivalue_line("markers", "slow: >10s runtime")


def pytest_runtest_setup(item):
    if item.get_closest_marker("windows") and sys.platform != "win32":
        pytest.skip("Windows-only test")
    if item.get_closest_marker("linux") and sys.platform == "win32":
        pytest.skip("Linux-only test")


@pytest.fixture(scope="session", autouse=True)
def _package_e2e_session_cleanup():
    kill_stale_daemons()
    yield
    kill_stale_daemons()


@pytest.fixture(scope="session")
def installed_env(tmp_path_factory):
    """Build wheel once and install into a session-scoped venv."""
    base = tmp_path_factory.mktemp("shellmate_package_e2e")
    wheel = build_wheel(REPO_ROOT)
    env = create_installed_env(base, wheel_path=wheel)
    yield env


@pytest.fixture(scope="function")
def isolated_session(tmp_path):
    """Isolate config/state/cache dirs per test."""
    session_dir = tmp_path / "shellmate_session"
    session_dir.mkdir()

    saved = {}
    overrides = {
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "LOCALAPPDATA": str(tmp_path / "local"),
        "APPDATA": str(tmp_path / "roaming"),
    }
    for key, value in overrides.items():
        saved[key] = os.environ.get(key)
        os.environ[key] = value
        Path(value).mkdir(parents=True, exist_ok=True)

    yield session_dir

    for key, old in saved.items():
        if old is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = old


@pytest.fixture(scope="function")
def isolated_env(isolated_session, tmp_path):
    """Env dict for subprocess calls with isolated XDG/AppData paths."""
    home = tmp_path / "home"
    home.mkdir()
    env = {
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
        "APPDATA": os.environ.get("APPDATA", ""),
        "XDG_STATE_HOME": os.environ.get("XDG_STATE_HOME", ""),
        "XDG_CONFIG_HOME": os.environ.get("XDG_CONFIG_HOME", ""),
        "XDG_CACHE_HOME": os.environ.get("XDG_CACHE_HOME", ""),
        "SM_NONINTERACTIVE": "1",
        "SM_SKIP_KEY_CHECK": "1",   # saving a made-up test key must not call the provider
    }
    env.update(home_env(home))
    env["SM_TEST_HOME"] = str(home)
    return env


@pytest.fixture(scope="function")
def installed_daemon(installed_env, isolated_session, isolated_env):
    """Daemon controller backed by the installed `sm` binary."""
    home = Path(isolated_env["SM_TEST_HOME"])
    seed_enable_prerequisites(home)
    controller = PackageDaemonController(installed_env, isolated_session, env=isolated_env)
    try:
        yield controller
    finally:
        try:
            controller.disable()
        except Exception:
            pass
        kill_stale_daemons()


@pytest.fixture(scope="session")
def api_keys():
    """Optional live API keys for @requires_api tests."""
    groq = os.environ.get("GROQ_API_KEY", "")
    openrouter = os.environ.get("OPENROUTER_API_KEY", "")
    if not groq or not openrouter:
        pytest.skip("API keys required: GROQ_API_KEY, OPENROUTER_API_KEY")
    return {"groq": groq, "openrouter": openrouter}
