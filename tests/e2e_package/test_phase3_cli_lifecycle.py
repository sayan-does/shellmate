"""Phase 3: CLI lifecycle edge cases via installed package."""

from __future__ import annotations

import json
import socket
import sys
import time
from pathlib import Path

import pytest

from tests.e2e.helpers.daemon_utils import kill_stale_daemons
from tests.e2e_package.helpers.package_utils import combined_output, install_hooks, seed_enable_prerequisites

pytestmark = pytest.mark.package_e2e


def test_install_dry_run_does_not_mutate_profile(installed_env, isolated_env, tmp_path):
    home = Path(isolated_env["SM_TEST_HOME"])
    if sys.platform == "win32":
        profile = home / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    else:
        profile = home / ".bashrc"
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("# original\n", encoding="utf-8")
    before = profile.read_text(encoding="utf-8")

    result = installed_env.run_sm("install", "--dry-run", env=isolated_env)
    assert result.returncode == 0
    assert profile.read_text(encoding="utf-8") == before
    out = combined_output(result).lower()
    assert "would add the shellmate hook" in out, out   # redesigned wording (was: "dry run")


def test_enable_without_prerequisites_prints_guidance(installed_env, isolated_env):
    """Linux: missing ble.sh blocks enable. Windows pip install bundles adapter in site-packages."""
    home = Path(isolated_env["SM_TEST_HOME"])
    if sys.platform == "win32":
        adapter = home / ".shellmate" / "adapters" / "powershell_adapter.ps1"
        if adapter.exists():
            adapter.unlink()
        result = installed_env.run_sm("enable", timeout=45, env=isolated_env)
        assert result.returncode == 0
        out = combined_output(result).lower()
        # Packaged install: _adapter_exists() finds adapter in site-packages, not ~/.shellmate
        assert "daemon" in out or "starting" in out or "ble.sh" in out
        installed_env.run_sm("disable", timeout=30, env=isolated_env)
        kill_stale_daemons()
        return

    blesh = home / ".local" / "share" / "blesh" / "ble.sh"
    if blesh.exists():
        blesh.unlink()
    result = installed_env.run_sm("enable", env=isolated_env)
    # redesigned: a missing prerequisite is a failure (non-zero) with ONE actionable line, not a silent exit 0
    assert result.returncode != 0
    out = combined_output(result).lower()
    assert "ble.sh not found" in out and "try:" in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="Binding test port 9823 is restricted on Windows")
def test_stale_port_holder_then_enable(installed_env, isolated_env):
    seed_enable_prerequisites(Path(isolated_env["SM_TEST_HOME"]))

    holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    holder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    holder.bind(("127.0.0.1", 9823))
    holder.listen(1)
    try:
        result = installed_env.run_sm("enable", timeout=45, env=isolated_env)
        out = combined_output(result).lower()
        assert result.returncode in (0, 1, 4)
        assert "daemon" in out or "starting" in out or "error" in out or "port" in out
    finally:
        holder.close()
        kill_stale_daemons()


@pytest.mark.slow
def test_double_enable_is_idempotent(installed_env, isolated_env):
    seed_enable_prerequisites(Path(isolated_env["SM_TEST_HOME"]))
    first = installed_env.run_sm("enable", timeout=60, env=isolated_env)
    assert first.returncode == 0
    second = installed_env.run_sm("enable", timeout=60, env=isolated_env)
    assert second.returncode == 0
    installed_env.run_sm("disable", timeout=30, env=isolated_env)
    kill_stale_daemons()


def test_disable_when_stopped(installed_env, isolated_env):
    kill_stale_daemons()
    result = installed_env.run_sm("disable", env=isolated_env)
    assert result.returncode == 0
    assert "traceback" not in combined_output(result).lower()


def test_stale_session_json_status(installed_env, isolated_env):
    state_root = Path(isolated_env["XDG_STATE_HOME" if sys.platform != "win32" else "LOCALAPPDATA"])
    if sys.platform == "win32":
        session_dir = state_root / "ShellMate" / "sessions"
    else:
        session_dir = state_root / "shellmate" / "sessions"
    session_dir.mkdir(parents=True, exist_ok=True)
    session_file = session_dir / "session.json"
    session_file.write_text(
        json.dumps({"pid": 99999999, "port": 9823, "started_at": time.time()}),
        encoding="utf-8",
    )

    result = installed_env.run_sm("status", env=isolated_env)
    assert result.returncode == 0
    out = combined_output(result).lower()
    assert "not running" in out or "stopped" in out or "daemon" in out


def test_uninstall_dry_run_then_real(installed_env, isolated_env):
    home = Path(isolated_env["SM_TEST_HOME"])
    if sys.platform == "win32":
        profile = home / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    else:
        profile = home / ".bashrc"
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("", encoding="utf-8")

    install = install_hooks(installed_env, isolated_env)
    assert install.returncode == 0
    before = profile.read_text(encoding="utf-8")
    assert "shellmate" in before.lower() or "source" in before.lower() or ". " in before.lower()

    dry = installed_env.run_sm("uninstall", "--dry-run", env=isolated_env)
    assert dry.returncode == 0
    assert "shellmate" in profile.read_text(encoding="utf-8").lower() or "source" in profile.read_text(encoding="utf-8").lower()

    real = installed_env.run_sm("uninstall", env=isolated_env)
    assert real.returncode == 0
    after = profile.read_text(encoding="utf-8").lower()
    assert "shellmate hook" not in after
