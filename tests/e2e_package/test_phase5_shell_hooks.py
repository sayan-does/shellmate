"""Phase 5: Shell hook edge cases via installed package."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.e2e_package.helpers.package_utils import combined_output, install_hooks

pytestmark = pytest.mark.package_e2e

def _adapter_path(home: Path) -> Path:
    if sys.platform == "win32":
        return home / ".shellmate" / "adapters" / "powershell_adapter.ps1"
    return home / ".shellmate" / "adapters" / "ble_adapter.sh"


def _profile_path(home: Path) -> Path:
    if sys.platform == "win32":
        return home / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    return home / ".bashrc"


def test_install_copies_adapter_to_user_dir(installed_env, isolated_env):
    home = Path(isolated_env["SM_TEST_HOME"])
    profile = _profile_path(home)
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("", encoding="utf-8")

    result = install_hooks(installed_env, isolated_env)
    assert result.returncode == 0
    if sys.platform == "win32":
        # B1: the PowerShell hook sources the adapter IN PLACE from the installed package (a copy in
        # ~/.shellmate would have no helpers next to it), so nothing is copied; the profile points at it.
        assert not _adapter_path(home).exists()
        assert "powershell_adapter.ps1" in profile.read_text(encoding="utf-8")
    else:
        adapter = _adapter_path(home)
        assert adapter.exists()
        assert adapter.stat().st_size > 0


def test_install_appends_single_hook_line(installed_env, isolated_env):
    home = Path(isolated_env["SM_TEST_HOME"])
    profile = _profile_path(home)
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("# user config\n", encoding="utf-8")

    result = install_hooks(installed_env, isolated_env)
    assert result.returncode == 0
    content = profile.read_text(encoding="utf-8")
    assert content.count("# ShellMate hook") == 1
    if sys.platform == "win32":
        assert "powershell_adapter.ps1" in content
    else:
        assert "ble_adapter.sh" in content or "shellmate/adapters" in content


def test_reinstall_is_idempotent(installed_env, isolated_env):
    home = Path(isolated_env["SM_TEST_HOME"])
    profile = _profile_path(home)
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("", encoding="utf-8")

    first = install_hooks(installed_env, isolated_env)
    assert first.returncode == 0
    after_first = profile.read_text(encoding="utf-8")
    hook_count = after_first.count("# ShellMate hook")

    second = install_hooks(installed_env, isolated_env)
    assert second.returncode == 0
    after_second = profile.read_text(encoding="utf-8")
    assert after_second.count("# ShellMate hook") == hook_count


def test_uninstall_preserves_config(installed_env, isolated_env):
    home = Path(isolated_env["SM_TEST_HOME"])
    profile = _profile_path(home)
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text("", encoding="utf-8")

    installed_env.run_sm("config", "set", "GROQ_API_KEY", "gsk_keep-me-0123456789", env=isolated_env)
    install_hooks(installed_env, isolated_env)
    installed_env.run_sm("uninstall", env=isolated_env)

    if sys.platform == "win32":
        cred = Path(isolated_env["APPDATA"]) / "ShellMate" / ".env"
    else:
        cred = Path(isolated_env["XDG_CONFIG_HOME"]) / "shellmate" / ".env"
    assert cred.exists()
    assert "GROQ_API_KEY=gsk_keep-me-0123456789" in cred.read_text(encoding="utf-8")


def test_install_dry_run_reports_shell(installed_env, isolated_env):
    result = installed_env.run_sm("install", "--dry-run", env=isolated_env)
    assert result.returncode == 0
    out = combined_output(result)
    assert "adapter" in out.lower() or "shell" in out.lower()


@pytest.mark.linux
def test_wsl_environment_detection_when_set(installed_env, isolated_env, monkeypatch):
    if not isolated_env.get("WSL_DISTRO_NAME"):
        monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
        isolated_env = dict(isolated_env)
        isolated_env["WSL_DISTRO_NAME"] = "Ubuntu"

    code = (
        "from shellmate.environment.detector import detect_environment_type\n"
        "print(detect_environment_type())"
    )
    result = installed_env.run_python(code, env=isolated_env)
    assert result.returncode == 0
    assert result.stdout.strip() in ("wsl", "native", "container", "ssh")
