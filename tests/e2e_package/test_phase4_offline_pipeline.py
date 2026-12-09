"""Phase 4: Offline pipeline edge cases via installed daemon."""

from __future__ import annotations

import os
import time

import pytest

from tests.e2e.helpers.assertion_utils import assert_matches_golden, assert_risk, load_golden

pytestmark = pytest.mark.package_e2e

GOLDEN_NAMES = [
    "rm_rf_root",
    "trailing_semicolon",
    "echo_hello",
    "git_push_force",
    "chmod_777",
]

CATASTROPHIC_VARIANTS = [
    "rm -rf /",
    "rm -rf /*",
    "git push --force",
]


@pytest.mark.parametrize("golden_name", GOLDEN_NAMES)
@pytest.mark.slow
def test_golden_offline_commands(installed_daemon, golden_name):
    golden = load_golden(golden_name)
    installed_daemon.enable()
    t0 = time.time()
    result = installed_daemon.analyze(golden["command"])
    elapsed = time.time() - t0
    assert_matches_golden(result, golden, elapsed_s=elapsed)


@pytest.mark.parametrize("command", CATASTROPHIC_VARIANTS)
@pytest.mark.slow
def test_catastrophic_variations(installed_daemon, command):
    installed_daemon.enable()
    result = installed_daemon.analyze(command)
    assert_risk(result, ("CRITICAL", "HIGH"))
    ee = result.get("early_exit")
    if ee:
        assert ee in ("rule_engine", "rule", "instant_rules") or "rule" in str(ee)


@pytest.mark.slow
def test_safe_command_low_or_medium(installed_daemon):
    installed_daemon.enable()
    result = installed_daemon.analyze("echo hello")
    assert_risk(result, ("LOW", "MEDIUM"))


@pytest.mark.parametrize("command", ["", "   "])
@pytest.mark.slow
def test_empty_or_whitespace_command(installed_daemon, command):
    installed_daemon.enable()
    result = installed_daemon.analyze(command)
    assert isinstance(result, dict)
    assert result.get("status") in ("ok", "error", None) or "risk" in result or "error" in result


@pytest.mark.slow
def test_unicode_command(installed_daemon):
    installed_daemon.enable()
    result = installed_daemon.analyze('echo "café"')
    assert isinstance(result, dict)
    assert "risk" in result or result.get("status") == "error"


@pytest.mark.slow
def test_cache_repeat_analyze(installed_daemon):
    installed_daemon.enable()
    cmd = "git push origin main"
    result1 = installed_daemon.analyze(cmd)
    t0 = time.time()
    result2 = installed_daemon.analyze(cmd)
    elapsed = time.time() - t0
    assert "risk" in result1 and "risk" in result2
    assert (
        result1.get("risk") == result2.get("risk")
        or result2.get("cached") is True
        or result2.get("early_exit") in ("cache", "semantic_cache")
    )
    assert elapsed < 30.0


@pytest.mark.slow
def test_offline_rules_without_api_keys(installed_env, isolated_session, isolated_env):
    env = dict(isolated_env)
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "CONTEXT7_API_KEY"):
        env.pop(key, None)
    os.environ.pop("GROQ_API_KEY", None)
    os.environ.pop("OPENROUTER_API_KEY", None)

    from tests.e2e_package.helpers.package_utils import PackageDaemonController, seed_enable_prerequisites

    seed_enable_prerequisites(__import__("pathlib").Path(env["SM_TEST_HOME"]))
    controller = PackageDaemonController(installed_env, isolated_session, env=env)
    try:
        controller.enable()
        result = controller.analyze("rm -rf /")
        assert_risk(result, "CRITICAL")
    finally:
        controller.disable()
