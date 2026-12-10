"""Live AI journey (marker `live`): a user with a real Groq key. Skipped without GROQ_API_KEY.

The key is read from the environment ONLY (never written to a file, never printed). `rm` is
stubbed in the terminal test. Timing is real, so assertions allow for the AI's ~2-5 s."""

import os
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.flows import install_rm_stub
from tests.journey.test_j08_daemon_lifecycle import ipc

pytestmark = [
    pytest.mark.journey,
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="needs GROQ_API_KEY in the environment"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


@pytest.fixture
def user_env(user_env):  # noqa: F811  (extends the conftest fixture: this user HAS a key)
    user_env["GROQ_API_KEY"] = os.environ["GROQ_API_KEY"]
    user_env["SM_SKIP_KEY_CHECK"] = "1"
    return user_env


@pytest.fixture
def daemon(sm, daemon_guard):
    r = sm("enable", timeout=90)
    assert "ready (" in r.stdout, r.stdout[-400:]
    assert "AI advice      on" in r.stdout, r.stdout[-400:]
    yield


def _ask(cmd, tries=4):
    """The first answer for a new command can take longer than the client waits; the daemon keeps
    working and caches it, so asking again is how a user gets it. Returns the first ok answer."""
    last = None
    for _ in range(tries):
        last = ipc("/analyze-partial", partial=cmd)
        if last.get("status") == "ok":
            return last
        time.sleep(2)
    return last


def test_a_slow_first_answer_is_reported_in_words_not_as_an_empty_error(daemon):
    from shellmate.ipc.ps_client import PSReadLineSyncClient

    res = PSReadLineSyncClient().send_command_partial_sync("git status --short", timeout=0.01)
    assert res["status"] == "error" and res["error"].strip(), res


def test_ai_marks_a_risky_command_and_leaves_a_safe_one_quiet(daemon):
    risky = _ask("rm -rf ./*")
    assert risky["status"] == "ok", risky
    assert risky["severity"] in ("HIGH", "CRITICAL"), risky
    assert risky["preview_lines"] and risky["preview_lines"][0]["text"].startswith("[STOP]"), risky

    safe = _ask("ls -la")
    assert safe["status"] == "ok" and safe["severity"] == "SAFE", safe
    assert not safe["preview_lines"], "safe commands must print nothing"


def test_repeat_answers_come_from_the_cache_fast(daemon):
    _ask("git log --oneline")
    start = time.time()
    res = ipc("/analyze-partial", partial="git log --oneline")
    assert res["status"] == "ok" and res.get("cached") is True, res
    assert time.time() - start < 0.5


def test_enter_gates_a_risky_command_once_the_daemon_has_seen_it(user_env, daemon, tmp_path):
    _ask("rm -rf ./*")                    # warm the daemon's cache, like an earlier run would
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j52", settle=5.0)
    try:
        ran = tmp_path / "rm-ran.marker"
        install_rm_stub(t, ran)
        t.type("rm -rf ./*", delay=0.02)
        # Typing fires one daemon look-up per pause. A person finishes typing, then presses Enter;
        # wait for the daemon to go quiet first, or Enter races the queued look-ups and (by design,
        # the gate only waits 800 ms) runs ungated.
        time.sleep(3.0)
        t.press("Enter")
        assert t.wait_for_text("[STOP]", timeout=15), t.screen_text()
        time.sleep(1.0)
        assert not ran.exists(), "ran on the first Enter"
        t.press("Enter")
        assert t.wait_until(ran.exists, timeout=10), "second Enter did not run it"
        assert "gsk_" not in t.screen_text(), "a key was printed"
    finally:
        t.close()
