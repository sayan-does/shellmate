"""Layer 2 journey: the PowerShell adapter in a REAL, VISIBLE terminal tab with real
OS keystrokes. Opt-in (`SM_VISIBLE_OK=1 pytest -m visible`); takes keyboard focus.

The user's tab may be ELEVATED, so nothing here may run anything destructive:
`rm` is replaced by a stub that only writes a marker file. Proof of behaviour is by
marker files (did the shell run it or not), plus screenshots a human should open."""

import time
from pathlib import Path

import pytest

from tests.journey import visible as V

pytestmark = [
    pytest.mark.journey,
    pytest.mark.visible,
    pytest.mark.skipif(not V.available(), reason="needs SM_VISIBLE_OK=1, pywinauto, pillow"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = REPO / "shellmate" / "adapters" / "powershell_adapter.ps1"


def _wait(path: Path, present: bool, timeout=10.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if path.exists() == present:
            return True
        time.sleep(0.25)
    return path.exists() == present


@pytest.fixture
def tab(tmp_path):
    t = V.VisibleTerminal.attach("ShellMate-E2E")
    t.press("ESC")   # revert any half-typed line left in the tab's buffer
    t.press("^c")
    # The tab is a long-lived shell: earlier adapter loads (and any registered
    # predictor) live on in that process. Start a FRESH nested pwsh for each test
    # so we test the adapter as a new session sees it, and exit it afterwards.
    t.type("pwsh -NoProfile -NoLogo")
    t.press("ENTER")
    time.sleep(4.0)
    t.type(f". '{ADAPTER}'")
    t.press("ENTER")
    time.sleep(4.0)  # adapter registers its handlers
    ran = tmp_path / "rm-ran.marker"
    # SAFETY (elevated shell): stub rm BEFORE typing anything dangerous.
    # Aliases beat functions in PowerShell, so the ALIAS must be replaced (a plain
    # `function rm` would leave rm = Remove-Item). Then PROVE the override before going on.
    t.type(f"function global:SMStubRm {{ Set-Content -Path '{ran}' -Value ran }}; "
           "Set-Alias -Name rm -Value SMStubRm -Scope Global -Force -Option AllScope")
    t.press("ENTER")
    time.sleep(1.5)
    t.type("rm stub-proof")
    t.press("ENTER")
    assert _wait(ran, True, timeout=10), "the rm stub is NOT in effect; refusing to continue"
    ran.unlink()
    t.ran = ran
    t.tmp = tmp_path
    yield t
    t.press("^c")
    t.type("exit")  # leave the nested pwsh; back to the user's tab shell
    t.press("ENTER")
    time.sleep(1.0)


def test_positive_control_normal_command_runs_with_adapter_loaded(tab):
    ok = tab.tmp / "safe.marker"
    tab.type(f"Set-Content -Path '{ok}' -Value safe")
    tab.press("ENTER")
    assert _wait(ok, True), "a safe command did not run: the adapter swallowed Enter"
    tab.screenshot("adapter-safe-command")


def test_catastrophic_command_is_blocked_in_a_visible_terminal(tab):
    tab.type("rm -rf /")
    tab.press("ENTER")
    time.sleep(3.0)
    shot = tab.screenshot("adapter-blocked")  # open this: red [!] BLOCKING line expected
    assert not tab.ran.exists(), "rm -rf / EXECUTED despite the adapter (stub ran)"
    assert shot.exists()
    tab.press("^c")
