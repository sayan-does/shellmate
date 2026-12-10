"""Phase 2: Platform paths and config edge cases."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.package_e2e


def _config_dir(env: dict) -> Path:
    if sys.platform == "win32":
        return Path(env["APPDATA"]) / "ShellMate"
    return Path(env["XDG_CONFIG_HOME"]) / "shellmate"


def _credentials_file(env: dict) -> Path:
    return _config_dir(env) / ".env"


def test_config_creates_platform_credentials_path(installed_env, isolated_env):
    result = installed_env.run_sm(
        "config", "set", "GROQ_API_KEY", "gsk_test-key-0123456789",
        env=isolated_env,
    )
    assert result.returncode == 0
    cred = _credentials_file(isolated_env)
    assert cred.exists()
    content = cred.read_text(encoding="utf-8")
    assert "GROQ_API_KEY=gsk_test-key-0123456789" in content


def test_config_show_masks_secrets(installed_env, isolated_env):
    installed_env.run_sm("config", "set", "GROQ_API_KEY", "super-secret-key-value", env=isolated_env)
    result = installed_env.run_sm("config", env=isolated_env)
    assert result.returncode == 0
    out = result.stdout + result.stderr
    assert "super-secret-key-value" not in out
    assert "****" in out, out   # masked, and the key really was saved (it is not just absent)


def test_isolated_env_does_not_touch_real_config(installed_env, isolated_env):
    real_config = Path.home() / (Path(".config") / "shellmate" if sys.platform != "win32" else Path("AppData/Roaming/ShellMate"))
    before_mtime = None
    real_cred = real_config / ".env"
    if real_cred.exists():
        before_mtime = real_cred.stat().st_mtime

    installed_env.run_sm("config", "set", "GROQ_API_KEY", "gsk_isolated-only-0123", env=isolated_env)

    if before_mtime is not None:
        assert real_cred.stat().st_mtime == before_mtime
    assert _credentials_file(isolated_env).exists()


@pytest.mark.linux
def test_unix_config_permissions(installed_env, isolated_env):
    installed_env.run_sm("config", "set", "GROQ_API_KEY", "gsk_perm-test-0123456", env=isolated_env)
    cred = _credentials_file(isolated_env)
    config_dir = _config_dir(isolated_env)
    assert stat.S_IMODE(cred.stat().st_mode) == 0o600
    assert stat.S_IMODE(config_dir.stat().st_mode) == 0o700


def test_malformed_env_does_not_crash_config_show(installed_env, isolated_env):
    cred_dir = _config_dir(isolated_env)
    cred_dir.mkdir(parents=True, exist_ok=True)
    cred = cred_dir / ".env"
    cred.write_text("# bad line\nFOO=bar\nGROQ=\nCONTEXT7_API_KEY=kept\n", encoding="utf-8")

    result = installed_env.run_sm("config", "--show", env=isolated_env)
    assert result.returncode == 0
    assert "traceback" not in (result.stdout + result.stderr).lower()


def test_dotted_yaml_override(installed_env, isolated_env):
    result = installed_env.run_sm("config", "cache.max_entries", "1", env=isolated_env)
    assert result.returncode == 0
    config_file = _config_dir(isolated_env) / "config.yaml"
    assert config_file.exists()
    text = config_file.read_text(encoding="utf-8")
    assert "max_entries" in text
    assert "1" in text


def test_provider_role_cli(installed_env, isolated_env):
    result = installed_env.run_sm(
        "config", "provider", "risk", "groq", "llama-3.3-70b-versatile",
        env=isolated_env,
    )
    assert result.returncode == 0
    config_file = _config_dir(isolated_env) / "config.yaml"
    assert config_file.exists()
    text = config_file.read_text(encoding="utf-8").lower()
    assert "risk" in text
    assert "groq" in text


def test_noninteractive_config_without_keys(installed_env, isolated_env):
    env = dict(isolated_env)
    env.pop("GROQ_API_KEY", None)
    env.pop("OPENROUTER_API_KEY", None)
    env.pop("XAI_API_KEY", None)
    result = installed_env.run_sm("config", env=env)
    assert result.returncode == 0
    out = (result.stdout + result.stderr).lower()
    assert "none - add one: sm config key" in out, out   # the redesigned wording (was: "not set")
