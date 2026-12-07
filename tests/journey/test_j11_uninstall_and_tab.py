"""J11 uninstall, J14 Tab suggestion path (real pwsh)."""

import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
SM = f'& "{sys.executable}" -m shellmate.cli.main'
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


def _profile_text(home) -> str:
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in home.rglob("*profile.ps1")
    )


def test_j11_uninstall_removes_the_profile_line(user_env, home):
    t = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO), name="j11")
    try:
        t.paste(f"{SM} install"); t.press("Enter")
        assert t.wait_for_text("configure API keys now", timeout=40), t.screen_text()
        t.type("n"); t.press("Enter")
        t.wait_for_idle(1.0, timeout=20)
        assert "powershell_adapter" in _profile_text(home), "install did not write the profile line"

        out = t.run(f"{SM} uninstall", timeout=60)
        t.screenshot("uninstall")
        assert "Traceback" not in out, out
        assert "powershell_adapter" not in _profile_text(home), "uninstall left the hook in the profile\n" + out
    finally:
        t.close()


def test_j11_uninstall_dry_run_changes_nothing(user_env, home):
    t = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO), name="j11-dry")
    try:
        t.paste(f"{SM} install"); t.press("Enter")
        assert t.wait_for_text("configure API keys now", timeout=40), t.screen_text()
        t.type("n"); t.press("Enter")
        t.wait_for_idle(1.0, timeout=20)
        before = _profile_text(home)
        out = t.run(f"{SM} uninstall --dry-run", timeout=60)
        assert "DRY RUN" in out, out
        assert _profile_text(home) == before
    finally:
        t.close()


@pytest.fixture
def pw(user_env):
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j14", settle=4.0)
    try:
        yield t
    finally:
        t.close()


def test_j14_tab_shows_a_suggestion_then_second_tab_accepts_it(pw):
    pw.type("git pu", delay=0.05)
    pw.press("Tab")
    pw.wait_for_idle(1.5, timeout=10)
    pw.screenshot("after-first-tab")
    first = pw.screen_text()
    assert "git push" in first or "git pull" in first, "first Tab showed no suggestion:\n" + first
    pw.press("Tab")
    pw.wait_for_idle(1.5, timeout=10)
    pw.screenshot("after-second-tab")
    prompt_lines = [l for l in pw.lines() if l.startswith("PS ")]
    assert prompt_lines and ("git push" in prompt_lines[-1] or "git pull" in prompt_lines[-1]), (
        "second Tab did not accept the suggestion:\n" + pw.screen_text()
    )
    pw.press("Ctrl+C")
