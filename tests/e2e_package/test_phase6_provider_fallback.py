"""Phase 6: Provider fallback and credential edge cases."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.package_e2e


def _cred_file(env: dict) -> Path:
    if sys.platform == "win32":
        return Path(env["APPDATA"]) / "ShellMate" / ".env"
    return Path(env["XDG_CONFIG_HOME"]) / "shellmate" / ".env"


def test_noninteractive_config_no_keys_exits_cleanly(installed_env, isolated_env):
    env = dict(isolated_env)
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY"):
        env.pop(key, None)
    result = installed_env.run_sm("config", env=env)
    assert result.returncode == 0
    out = (result.stdout + result.stderr).lower()
    assert "traceback" not in out


def test_invalid_key_validation_in_installed_package(installed_env, isolated_env):
    code = """
from unittest.mock import patch
from shellmate.providers.validate_keys import validate_api_key
with patch(
    "shellmate.providers.validate_keys._ping_models_endpoint",
    return_value=(False, "Invalid key"),
):
    ok, msg = validate_api_key("GROQ_API_KEY", "not-a-key")
print(f"{ok}:{msg}")
"""
    # this test is about the online check itself (mocked), so the fixture's skip flag is turned off
    result = installed_env.run_python(code, env={**isolated_env, "SM_SKIP_KEY_CHECK": ""})
    assert result.returncode == 0
    assert result.stdout.strip().startswith("False:")
    assert "Invalid key" in result.stdout


def test_xai_only_credential_routing(installed_env, isolated_env):
    env = dict(isolated_env)
    env.pop("GROQ_API_KEY", None)
    env.pop("OPENROUTER_API_KEY", None)
    env["XAI_API_KEY"] = "xai-test-key"
    installed_env.run_sm("config", "XAI_API_KEY", "xai-test-key", env=env)

    code = """
from shellmate.providers.router import get_provider_status
import json
print(json.dumps(get_provider_status()))
"""
    result = installed_env.run_python(code, env=env)
    assert result.returncode == 0
    assert "xai" in result.stdout.lower()
    assert "true" in result.stdout.lower() or "available" in result.stdout.lower()


def test_analyze_risk_fallback_when_providers_fail(installed_env, isolated_env):
    code = """
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from shellmate.providers import router as router_mod
from shellmate.providers.base import ProviderError

xai = MagicMock()
xai.is_available.return_value = True
xai.analyze_risk = AsyncMock(side_effect=ProviderError("503", "xai", 503))
groq = MagicMock()
groq.is_available.return_value = True
groq.analyze_risk = AsyncMock(side_effect=ProviderError("503", "groq", 503))

with patch.object(router_mod, "_role_primary", return_value="groq"):
    with patch.object(router_mod, "get_groq_provider", return_value=groq):
        with patch.object(router_mod, "get_xai_provider", return_value=xai):
            result = asyncio.run(router_mod.analyze_risk("docker system prune -af"))
print(result.get("risk"), result.get("provider"))
"""
    result = installed_env.run_python(code, env=isolated_env)
    assert result.returncode == 0
    assert "MEDIUM" in result.stdout
    assert "fallback" in result.stdout


def test_remediation_fallback_when_all_providers_fail(installed_env, isolated_env):
    code = """
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from shellmate.providers import router as router_mod
from shellmate.providers.base import ProviderError

openrouter = MagicMock()
openrouter.is_available.return_value = True
openrouter.generate_remediation = AsyncMock(
    side_effect=ProviderError("fail", "openrouter", 503)
)
xai = MagicMock()
xai.is_available.return_value = False
groq = MagicMock()
groq.is_available.return_value = False

with patch.object(router_mod, "_role_primary", return_value="openrouter"):
    with patch.object(router_mod, "get_openrouter_provider", return_value=openrouter):
        with patch.object(router_mod, "get_xai_provider", return_value=xai):
            with patch.object(router_mod, "get_groq_provider", return_value=groq):
                with patch.object(
                    router_mod,
                    "_remediation_from_command_guide",
                    new=AsyncMock(return_value=None),
                ):
                    result = asyncio.run(
                        router_mod.generate_remediation(
                            "git reset --hard",
                            {"risk": "HIGH", "reason": "destructive", "message": "destructive"},
                        )
                    )
print(result.get("provider"), bool(result.get("alternatives")))
"""
    result = installed_env.run_python(code, env=isolated_env)
    assert result.returncode == 0
    assert "fallback" in result.stdout
    assert "True" in result.stdout


def test_seeded_invalid_key_validated_on_config(installed_env, isolated_env):
    cred_dir = _cred_file(isolated_env).parent
    cred_dir.mkdir(parents=True, exist_ok=True)
    _cred_file(isolated_env).write_text("GROQ_API_KEY=not-a-valid-key\n", encoding="utf-8")

    code = """
from unittest.mock import patch
from shellmate.providers.validate_keys import validate_stored_key
with patch(
    "shellmate.providers.validate_keys._ping_models_endpoint",
    return_value=(False, "Invalid key"),
):
    ok, msg = validate_stored_key("GROQ_API_KEY")
print(f"{ok}:{msg}")
"""
    # this test is about the online check itself (mocked), so the fixture's skip flag is turned off
    result = installed_env.run_python(code, env={**isolated_env, "SM_SKIP_KEY_CHECK": ""})
    assert result.returncode == 0
    assert result.stdout.strip().startswith("False:")


@pytest.mark.requires_api
def test_live_groq_key_validation(installed_env, api_keys):
    env = {"SM_NONINTERACTIVE": "1", "GROQ_API_KEY": api_keys["groq"]}
    code = """
from shellmate.providers.validate_keys import validate_api_key
import os
ok, msg = validate_api_key("GROQ_API_KEY", os.environ["GROQ_API_KEY"])
print(f"{ok}:{msg}")
"""
    result = installed_env.run_python(code, env=env)
    assert result.returncode == 0
    assert result.stdout.startswith("True:")
