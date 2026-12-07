"""Phase 4: the Tab setting at the keyboard, in a real pwsh (adapter loaded).

OFF (default): Tab is the shell's own completion; ShellMate must not touch it.
ON: Tab accepts a ShellMate suggestion; with none showing it falls back to native.
The setting is read at every Tab press: `sm config set tab on|off` applies without
restarting the shell."""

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
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")
SM = f'& "{sys.executable}" -m shellmate.cli.main'


@pytest.fixture
def pw(user_env, tmp_path):
    t = T.Terminal.launch(adapter=ADAPTER, env=user_env, cwd=str(REPO), name="j21", settle=4.0)
    try:
        # A throwaway home has no PowerShell command-completion cache; the first completion
        # builds it (seconds of silence). Warm it so timing is about OUR behaviour only.
        t.run("Get-Command Get-Chi* | Out-Null", timeout=60)
        # Read the edit buffer from PSReadLine itself (F12 -> file). The rendered picture is
        # not trustworthy for this: cursor save/restore and redraws confuse the emulator.
        t.bufpath = tmp_path / "buffer.txt"
        t.run_silent(
            "Set-PSReadLineKeyHandler -Key F12 -ScriptBlock { $l=$null;$c=$null; "
            "[Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$l,[ref]$c); "
            f"Set-Content -LiteralPath '{t.bufpath}' -Value $l -NoNewline }}",
            settle=1.0,
        )
        yield t
    finally:
        t.close()


def _buffer(t) -> str:
    """The exact text currently in the edit line."""
    p = t.bufpath
    if p.exists():
        p.unlink()
    t.press("F12")
    t.wait_until(p.exists, timeout=5)
    time.sleep(0.2)
    return p.read_text(encoding="utf-8") if p.exists() else "<no buffer dump>"


def _set_tab(t, state: str):
    out = t.run(f"{SM} config set tab {state}", timeout=60)
    assert f"Tab autocomplete: {state}" in out, out


def _tab_on_text(t, text: str, presses: int = 1, expect=None) -> str:
    """Type `text`, press Tab `presses` times, return the edited line, then clear it.

    expect: substring(s) we are waiting to see (positive case) -> wait up to 15 s for it.
    None: we expect NOTHING to change (negative case) -> a fixed settle time."""
    t.type(text, delay=0.03)
    for _ in range(presses):
        t.press("Tab")
        t.wait_for_idle(1.0, timeout=10)
    if expect:
        wanted = (expect,) if isinstance(expect, str) else tuple(expect)
        t.wait_until(lambda: any(w in _buffer(t) for w in wanted), timeout=15)
    else:
        time.sleep(3.0)
    line = _buffer(t)
    t.screenshot("tab-" + "".join(c if c.isalnum() else "_" for c in text) + f"-x{presses}")
    t.press("Esc")           # RevertLine: empty the edit buffer
    time.sleep(0.5)
    t.press("Ctrl+C")
    time.sleep(0.3)
    return line


def test_off_by_default_native_completion_still_works(pw):
    line = _tab_on_text(pw, "Get-Chi", expect="Get-ChildItem")
    assert "Get-ChildItem" in line, f"native Tab completion was lost: {line!r}"


def test_off_by_default_shellmate_does_not_take_over_tab(pw):
    line = _tab_on_text(pw, "git pu", presses=2)
    assert "git push" not in line and "git pull" not in line, (
        f"ShellMate accepted a suggestion although Tab autocomplete is off: {line!r}"
    )


def test_on_tab_shows_then_accepts_a_suggestion(pw):
    _set_tab(pw, "on")
    pw.press("Ctrl+L")
    line = _tab_on_text(pw, "git pu", presses=2, expect=("git push", "git pull"))
    assert "git push" in line or "git pull" in line, f"Tab did not accept a suggestion: {line!r}"


def test_on_with_no_suggestion_falls_back_to_native(pw):
    _set_tab(pw, "on")
    pw.press("Ctrl+L")
    line = _tab_on_text(pw, "Get-Chi", expect="Get-ChildItem")
    assert "Get-ChildItem" in line, f"fallback to native completion failed: {line!r}"


def test_setting_applies_without_restarting_the_shell(pw):
    # off -> no takeover
    assert "git push" not in _tab_on_text(pw, "git pu", presses=2)
    # flip on in the SAME shell
    _set_tab(pw, "on")
    pw.press("Ctrl+L")
    line = _tab_on_text(pw, "git pu", presses=2, expect=("git push", "git pull"))
    assert "git push" in line or "git pull" in line, line
    # and back off
    _set_tab(pw, "off")
    pw.press("Ctrl+L")
    line = _tab_on_text(pw, "git pu", presses=2)
    assert "git push" not in line and "git pull" not in line, line
