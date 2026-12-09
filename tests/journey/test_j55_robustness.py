"""What real machines and real typing do to the journey: a username with a space or a non-ASCII
letter, quotes and shell syntax inside the command, two terminals at once, a daemon that dies
while a shell is open. `rm` is always stubbed (install_rm_stub proves it first)."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.conftest import _kill_daemons_of
from tests.journey.flows import install_rm_stub

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


@pytest.fixture
def user_env(user_env):  # noqa: F811
    user_env.pop("SHELL", None)
    return user_env


def _launch(env, name, **kw):
    return T.Terminal.launch(adapter=ADAPTER, env=env, cwd=str(REPO), name=name, settle=5.0, **kw)


# ---- quoting: the gate must see the command exactly as typed ------------------------------
@pytest.mark.parametrize("typed", [
    'rm -rf "/"',
    "rm -rf '/'",
    "rm -rf /  # trailing comment",
    "rm   -rf    /",
])
def test_catastrophic_command_is_caught_however_it_is_quoted_or_spaced(user_env, tmp_path, typed):
    t = _launch(user_env, "j55-quote")
    try:
        ran = tmp_path / "rm-ran.marker"
        install_rm_stub(t, ran)
        t.type(typed, delay=0.02)
        t.press("Enter")
        stopped = t.wait_for_text("[STOP]", timeout=15)
        time.sleep(0.8)
        assert stopped and not ran.exists(), f"{typed!r}: not stopped on the first Enter\n{t.screen_text()}"
    finally:
        t.close()


@pytest.mark.parametrize("typed,expect", [
    ('Write-Output "it`\'s fine"', "it's fine"),
    ("Write-Output 'a \"quoted\" word'", 'a "quoted" word'),
    ("Write-Output $(1+2)", "3"),
    ("Write-Output 'tab\there; and; semicolons'", "semicolons"),
])
def test_safe_commands_with_quotes_and_syntax_run_normally(user_env, typed, expect):
    t = _launch(user_env, "j55-safe")
    try:
        t.type(typed, delay=0.01)
        t.press("Enter")
        assert t.wait_for_text(expect, timeout=15), t.screen_text()
        assert "[STOP]" not in t.screen_text() and "exception" not in t.screen_text().lower()
    finally:
        t.close()


def test_a_very_long_command_line_still_runs(user_env, tmp_path):
    t = _launch(user_env, "j55-long")
    try:
        marker = tmp_path / "long.marker"
        t.paste(f"Set-Content -Path '{marker}' -Value '{'x' * 1500}'")
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=15), "a 1500-character command never ran"
    finally:
        t.close()


# ---- who the user is ------------------------------------------------------------------------
def test_install_and_hook_work_for_a_home_with_spaces_and_non_ascii_letters(tmp_path):
    home = tmp_path / "Sayan Dás Ünïcode"
    (home / "AppData" / "Roaming").mkdir(parents=True)
    (home / "AppData" / "Local").mkdir(parents=True)
    env = dict(os.environ, USERPROFILE=str(home), HOME=str(home), APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), SM_NONINTERACTIVE="1", PYTHONIOENCODING="utf-8",
               PYTHONPATH=str(REPO), NO_COLOR="1")
    env.pop("SHELL", None)
    for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY"):
        env.pop(k, None)
    r = subprocess.run([sys.executable, "-m", "shellmate.cli.main", "install"], env=env, input="", cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stdout + r.stderr
    t = T.Terminal.launch(env=env, cwd=str(REPO), name="j55-home", load_profile=True, settle=6.0)
    try:
        time.sleep(4)
        out = t.run("Get-Command Invoke-ShellMateInstantCheck -ErrorAction SilentlyContinue | "
                    "ForEach-Object { 'HOOK_LOADED' }", timeout=30)
        assert "HOOK_LOADED" in out.replace("'HOOK_LOADED'", ""), "the profile hook did not load in this home\n" + t.screen_text()
    finally:
        t.close()


# ---- two terminals, one daemon; a daemon that dies --------------------------------------------
def test_two_terminals_share_one_daemon_and_both_are_protected(user_env, sm, daemon_guard, tmp_path):
    assert "ready (" in sm("enable", timeout=90).stdout
    a = _launch(user_env, "j55-a")
    b = _launch(user_env, "j55-b")
    try:
        marks = []
        for t, n in ((a, "a"), (b, "b")):
            m = tmp_path / f"rm-{n}.marker"
            install_rm_stub(t, m)
            marks.append(m)
            t.type("rm -rf /", delay=0.02)
        a.press("Enter"); b.press("Enter")
        assert a.wait_for_text("[STOP]", timeout=15) and b.wait_for_text("[STOP]", timeout=15)
        time.sleep(0.8)
        assert not any(m.exists() for m in marks)
        a.press("Enter"); b.press("Enter")
        assert a.wait_until(marks[0].exists, timeout=10) and b.wait_until(marks[1].exists, timeout=10)
    finally:
        a.close(); b.close()


def test_the_daemon_dying_under_an_open_shell_changes_nothing_for_the_user(user_env, home, sm, daemon_guard, tmp_path):
    assert "ready (" in sm("enable", timeout=90).stdout
    t = _launch(user_env, "j55-die")
    try:
        ran = tmp_path / "rm-ran.marker"
        install_rm_stub(t, ran)
        assert _kill_daemons_of(home), "no daemon to kill"
        time.sleep(1.0)
        marker = tmp_path / "after.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ok", delay=0.01)
        start = time.time()
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=6) and time.time() - start < 2.5, "Enter stalled without a daemon"
        t.type("rm -rf /", delay=0.02)                          # the local rules still protect
        t.press("Enter")
        assert t.wait_for_text("[STOP]", timeout=15), t.screen_text()
        assert not ran.exists()
    finally:
        t.close()
