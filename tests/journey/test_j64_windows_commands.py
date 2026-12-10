"""B29 in a REAL terminal, on pwsh 7 AND Windows PowerShell 5.1: the Windows-native destructive commands
are stopped on the first Enter. Windows passes the command to the local matcher as a native argument, and
a trailing backslash (`C:\\`) is the classic way that gets mangled, so this must be proven end to end.

SAFETY: `Remove-Item`, `format`, `Format-Volume`, `Clear-Disk` (and the aliases rm/ri/rd/del, which resolve to
Remove-Item) are replaced by FUNCTIONS that only write a marker (a function beats the cmdlet and the .exe),
and the stub is PROVEN before anything dangerous is typed. `format C:` would otherwise start the real format.com."""

import shutil
import time
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")
SHELLS = ["pwsh"] + (["powershell"] if shutil.which("powershell") else [])

STOPPED = [
    "Remove-Item -Recurse -Force C:\\",
    "Remove-Item -Path C:\\ -Recurse -Force",
    "ri -Recurse -Force C:\\Users",
    "Remove-Item -Recurse -Force $env:USERPROFILE",
    "rm -r -fo $HOME",
    "rd /s /q C:\\",
    "del /s /q C:\\*",
    "format C:",
    "Format-Volume -DriveLetter C",
    "Clear-Disk -Number 0 -RemoveData",
]
QUIET = [
    "Remove-Item .\\build -Recurse -Force",
    "Remove-Item C:\\temp\\old -Recurse",
]


@pytest.fixture(params=SHELLS)
def ps(request, user_env, tmp_path):
    env = dict(user_env)
    env.pop("SHELL", None)
    exe = T.find_pwsh() if request.param == "pwsh" else shutil.which("powershell")
    t = T.Terminal.launch(argv=[exe, "-NoProfile", "-NoLogo", "-NoExit"], env=env, cwd=str(REPO), name=f"j64-{request.param}")
    assert t.wait_for_text("PS ", timeout=30), t.screen_text()
    t.run_silent(f". '{ADAPTER}'", settle=5.0)
    t.marker = tmp_path / "ran.marker"
    stubs = (
        f"function global:Remove-Item {{ Set-Content -Path '{t.marker}' -Value ('Remove-Item ' + ($args -join ' ')) }}; "
        f"function global:format {{ Set-Content -Path '{t.marker}' -Value 'format' }}; "
        f"function global:Format-Volume {{ Set-Content -Path '{t.marker}' -Value 'Format-Volume' }}; "
        f"function global:Clear-Disk {{ Set-Content -Path '{t.marker}' -Value 'Clear-Disk' }}"
    )
    t.run_silent(stubs, settle=1.5)
    # PROVE the stubs before anything dangerous is typed (aliases rm/ri/rd/del resolve to Remove-Item)
    for probe in ("Remove-Item stub-proof", "format stub-proof", "rd stub-proof"):
        t.type(probe, delay=0.01)
        t.press("Enter")
        assert t.wait_until(t.marker.exists, timeout=15), f"stub NOT in effect for {probe!r}; refusing to continue:\n" + t.screen_text()
        for _ in range(50):             # the stub's Set-Content may still hold the file for a moment
            try:
                t.marker.unlink()
                break
            except PermissionError:
                time.sleep(0.2)
    t.request = request.param
    yield t
    t.close()


@pytest.mark.parametrize("cmd", STOPPED)
def test_windows_destructive_command_is_stopped_then_confirmed(ps, cmd):
    ps.type(cmd, delay=0.01)
    ps.press("Enter")
    assert ps.wait_for_text("[STOP]", timeout=20), f"[{ps.request}] not stopped: {cmd!r}\n" + ps.screen_text()
    time.sleep(0.8)
    assert not ps.marker.exists(), f"[{ps.request}] {cmd!r} RAN on the first Enter"
    text = ps.screen_text()
    assert "Why:" in text and "Try:" in text and "Press Enter again only if you are sure." in text, text
    ps.press("Enter")
    assert ps.wait_until(ps.marker.exists, timeout=10), f"[{ps.request}] the second Enter did not run {cmd!r}"


@pytest.mark.parametrize("cmd", QUIET)
def test_ordinary_deletes_run_without_a_stop(ps, cmd):
    ps.type(cmd, delay=0.01)
    ps.press("Enter")
    assert ps.wait_until(ps.marker.exists, timeout=15), f"[{ps.request}] {cmd!r} was held back\n" + ps.screen_text()
    assert "[STOP]" not in ps.screen_text()
