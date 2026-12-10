"""Windows PowerShell 5.1 (the `powershell.exe` that ships with Windows): no predictor API, the old
PSReadLine 2.0. The adapter must still load without errors and the Enter gate must still protect.
`rm` is stubbed (alias replaced and proven) before anything dangerous is typed."""
import shutil
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.flows import install_rm_stub

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not shutil.which("powershell"), reason="needs pywinpty and Windows PowerShell 5.1"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


@pytest.fixture
def ps51(user_env):
    env = dict(user_env)
    env.pop("SHELL", None)
    t = T.Terminal.launch(argv=[shutil.which("powershell"), "-NoProfile", "-NoLogo", "-NoExit"], env=env,
                          cwd=str(REPO), name="ps51")
    assert t.wait_for_text("PS ", timeout=30), t.screen_text()
    t.run_silent(f". '{ADAPTER}'", settle=5.0)
    yield t
    t.close()


def test_the_shell_really_is_windows_powershell_5(ps51):
    out = ps51.run("$PSVersionTable.PSVersion.Major", timeout=30)
    assert any(l.strip() == "5" for l in out.splitlines()), f"not Windows PowerShell 5.x: {out}"


def test_adapter_loads_without_errors(ps51):
    low = ps51.screen_text().lower()
    assert not any(w in low for w in ("exception", "is not recognized", "cannot find", "parsererror", "at line:")), ps51.screen_text()
    out = ps51.run("(Get-Command Invoke-ShellMateInstantCheck -ErrorAction SilentlyContinue).Name", timeout=30)
    assert "Invoke-ShellMateInstantCheck" in out.replace("(Get-Command", "")


def test_a_safe_command_runs_and_is_quiet(ps51):
    ps51.type("Write-Output five-plus-five-$(5+5)", delay=0.02)
    ps51.press("Enter")
    assert ps51.wait_for_text("five-plus-five-10", timeout=15), ps51.screen_text()
    assert "[STOP]" not in ps51.screen_text()


def test_catastrophic_command_is_stopped_then_confirmed(ps51, tmp_path):
    ran = tmp_path / "rm-ran.marker"
    install_rm_stub(ps51, ran)
    ps51.type("rm -rf /", delay=0.02)
    ps51.press("Enter")
    assert ps51.wait_for_text("[STOP]", timeout=20), ps51.screen_text()
    time.sleep(0.8)
    assert not ran.exists(), "ran on the first Enter"
    ps51.press("Enter")
    assert ps51.wait_until(ran.exists, timeout=10), "the second Enter did not run it"


def test_a_question_is_answered_not_run_on_5_1_too(ps51, tmp_path):
    marker = tmp_path / "ran.marker"
    ps51.type(f"Set-Content -Path '{marker}' -Value ran [?what does this do]", delay=0.01)
    ps51.press("Enter")
    assert ps51.wait_for_text("sm enable", timeout=15), ps51.screen_text()     # no daemon: tells how to start it
    time.sleep(0.8)
    assert not marker.exists()
