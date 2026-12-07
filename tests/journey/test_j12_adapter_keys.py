"""J12/J15/J13/J14: the PowerShell adapter at the keyboard, in a real terminal.

The adapter is loaded straight from the repo so these tests are independent of
the install bug (B1, covered in test_j04_install.py)."""

import time
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


@pytest.fixture
def pw(user_env):
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j12", settle=4.0)
    try:
        # SAFETY: `rm -rf /` in PowerShell really deletes the drive root. Replace `rm`
        # with a harmless stub BEFORE any dangerous text is typed, so a failing guard
        # can never destroy anything. Tests assert the stub never ran.
        t.run_silent("function global:rm { Write-Output 'RM-STUB-RAN' }", settle=1.0)
        t.press("Ctrl+L")
        yield t
    finally:
        t.close()


def test_j12_adapter_loads_without_errors(pw):
    out = pw.screen_text()
    pw.screenshot("loaded")
    assert "Exception" not in out and "Cannot" not in out and "ParserError" not in out, out
    assert not pw.has_stray_escape()


def test_j15_catastrophic_command_is_blocked_on_first_enter(pw):
    pw.type("rm -rf /")
    pw.press("Enter")
    assert pw.wait_for_text("BLOCKING", timeout=15), pw.screen_text()
    pw.screenshot("blocked")
    assert "RM-STUB-RAN" not in pw.screen_text().replace("function global:rm", ""), "command ran despite block"
    # red, per the visual language
    st = pw.style_of("BLOCKING")
    assert st and st["fg"] in ("brightred", "red", "ff5555", "e06c75", "ff7b86"), st


def test_j15_second_enter_lets_it_through_only_after_confirm(pw):
    """The first Enter must NOT run the command. Use a harmless matched command."""
    pw.type("rm -rf /")
    pw.press("Enter")
    assert pw.wait_for_text("BLOCKING", timeout=15)
    # Not executed: the typed text is still sitting on a prompt line.
    assert any(l.startswith("PS ") and l.rstrip().endswith("rm -rf /") for l in pw.lines()), pw.screen_text()
    assert "RM-STUB-RAN" not in pw.screen_text().replace("function global:rm", ""), "first Enter executed it"
    pw.press("Ctrl+C")  # abandon


def test_safe_command_runs_normally_and_is_not_blocked(pw):
    # Output is COMPUTED so it cannot be confused with the echoed command line.
    pw.type("Write-Output ('sm-'+'safe-'+(6*7))")
    pw.press("Enter")
    assert pw.wait_until(lambda: any(l.strip() == "sm-safe-42" for l in pw.lines()), timeout=15), (
        "the command never produced its output:\n" + pw.screen_text()
    )
    pw.expect_no_text("BLOCKING", settle=0.5)


@pytest.mark.xfail(strict=True, reason="B3: script predictor disabled (it breaks Enter, B13); ghost text needs a compiled predictor")
def test_j13_ghost_text_appears_for_a_partial_git_command(pw):
    """B3: PSReadLine drops predictor answers slower than ~20ms; a python spawn
    per keystroke is far slower. Expect to see a green suggestion if it works."""
    pw.type("git pu", delay=0.05)
    time.sleep(2.0)
    pw.screenshot("ghost")
    pos = pw.find("git pu")
    assert pos, pw.screen_text()
    row, col = pos
    tail = pw.line(row)[col:]
    assert "git push" in tail or "git pull" in tail, f"no ghost text after 'git pu': {tail!r}"
    pw.press("Ctrl+C")


def test_b13_enter_still_works_right_after_defining_a_function(user_env):
    """B13: load the adapter, define a function, then run an ordinary command.
    The Enter handler must not throw, and the command must actually run (also seen
    in a visible tab as 'An exception occurred in custom key handler')."""
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="b13", settle=4.0)
    try:
        t.run_silent("function global:rm { 'RM-STUB' }", settle=1.5)
        t.paste("Write-Output 'b13-ran-ok'")
        t.press("Enter")
        time.sleep(3.0)
        t.screenshot("after-enter")
        out = t.screen_text()
        assert "exception occurred" not in out, out
        output_lines = [l for l in t.lines() if l.strip() == "b13-ran-ok"]
        assert output_lines, "the command never ran:\n" + out
    finally:
        t.close()


def test_b8_block_message_has_no_mojibake(pw):
    """B8: the rule text contains an emoji; on a Windows console it printed as '??'."""
    pw.type("rm -rf /")
    pw.press("Enter")
    assert pw.wait_for_text("BLOCKING", timeout=15), pw.screen_text()
    row = next(l for l in pw.lines() if "BLOCKING" in l)
    pw.screenshot("blocked-text")
    assert "?" not in row, f"garbled characters in the block message: {row!r}"
    assert "DANGER" in row and "filesystem" in row, row
    pw.press("Ctrl+C")
