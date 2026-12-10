"""A mistyped API key (very common). The safety net must keep working and every message must be honest:
local rules and the rules engine still stop dangerous commands, and a `[?question]` gets a plain 'no'
(not the fallback verdict dressed up as an answer). Real daemon; the fake key is sent to the provider,
so this needs a network OR accepts the 'not available' wording when offline."""
import time

import pytest

from tests.journey.test_j08_daemon_lifecycle import ipc

pytestmark = pytest.mark.journey


@pytest.fixture
def user_env(user_env):  # noqa: F811
    user_env["SM_SKIP_KEY_CHECK"] = "1"          # let the made-up key be saved without calling the provider
    user_env.pop("SHELL", None)
    return user_env


@pytest.fixture
def daemon(sm, daemon_guard):
    assert sm("config", "set", "GROQ_API_KEY", "gsk_THISISNOTAREALKEY0123456789abcdefghij").returncode == 0
    r = sm("enable", timeout=90)
    assert "ready (" in r.stdout and "AI advice      on" in r.stdout, r.stdout
    yield


def test_a_question_gets_an_honest_no_not_a_made_up_answer(daemon):
    t0 = time.time()
    res = ipc("/ask", ask_command="rm -rf ./build", queries=["why is this dangerous"], width=80)
    assert time.time() - t0 < 30, "a rejected key must not hang the shell"
    texts = [l["text"] for l in res["preview_lines"]]
    assert res["answered"] is False, texts
    assert texts[0].startswith("No answer"), texts
    assert not any(t.startswith("A:") for t in texts), texts
    assert not any("sudo su" in t or "MEDIUM risk" in t for t in texts), texts
    assert any("sm config key" in t or "sm status" in t for t in texts), texts


def test_dangerous_commands_are_still_stopped_with_a_bad_key(daemon):
    res = ipc("/analyze-partial", partial="rm -rf ./build", width=80)
    assert res["status"] == "ok"
    assert res["preview_lines"] and res["preview_lines"][0]["text"].startswith("[STOP]"), res.get("preview_lines")
    cat = ipc("/analyze-partial", partial="rm -rf /", width=80)
    assert cat["preview_lines"][0]["text"].startswith("[STOP]")
