"""Phase 1: Packaging edge cases for installed shellmate-cli wheel."""

from __future__ import annotations

import os
import re
import sys

import pytest

from shellmate.cli.parser import ExitCode

pytestmark = pytest.mark.package_e2e

def _project_version() -> str:
    """The version the wheel is built with (pyproject.toml), not a constant that goes stale."""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    return re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)


EXPECTED_VERSION = _project_version()
BUNDLED_RESOURCES = (
    "adapters/ble_adapter.sh",
    "rules/catastrophic.yaml",
    "agents/chain_patterns.yaml",
)


def test_sm_version_entry_point(installed_env):
    result = installed_env.run_sm("--version")
    assert result.returncode == 0
    assert EXPECTED_VERSION in (result.stdout + result.stderr)


def test_shellmate_version_entry_point(installed_env):
    result = installed_env.run_shellmate("--version")
    assert result.returncode == 0
    assert EXPECTED_VERSION in (result.stdout + result.stderr)


def test_bundled_resources_present_in_installed_package(installed_env):
    checks = "\n".join(
        f"assert files('shellmate').joinpath('{path}').is_file()"
        for path in BUNDLED_RESOURCES
    )
    code = (
        "from importlib.resources import files\n"
        f"{checks}\n"
        "print('ok')"
    )
    result = installed_env.run_python(code)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_help_from_unrelated_cwd(installed_env, tmp_path):
    result = installed_env.run_sm("--help", cwd=str(tmp_path))
    assert result.returncode == 0
    out = (result.stdout + result.stderr).lower()
    assert "install" in out
    assert "config" in out
    assert "enable" in out
    assert "traceback" not in out.lower()


def test_no_color_status_parses(installed_env, isolated_env):
    result = installed_env.run_sm("--no-color", "status", env=isolated_env)
    assert result.returncode == 0
    combined = result.stdout + result.stderr
    assert not re.search(r"\x1b\[[0-9;]*m", combined)


def test_unknown_subcommand_exit_code(installed_env):
    result = installed_env.run_sm("not-a-command")
    assert result.returncode == ExitCode.USAGE_ERROR.value
    assert "unknown" in (result.stdout + result.stderr).lower()


def test_quiet_flag_accepted(installed_env):
    result = installed_env.run_sm("--quiet", "--version")
    assert result.returncode == 0
