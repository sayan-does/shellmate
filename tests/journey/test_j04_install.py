"""J04/J12/B1: install the way a PowerShell user does, then load the profile in a
fresh real terminal and check the adapter has everything it needs."""

import re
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
SM = f'"{sys.executable}" -m shellmate.cli.main'


def _install(t):
    t.paste(f"& {SM} install")
    t.press("Enter")
    assert t.wait_for_text("configure API keys now", timeout=40), t.screen_text()
    t.type("n")
    t.press("Enter")
    t.wait_for_idle(1.0, timeout=20)


def _profile(home) -> Path:
    found = list(home.rglob("*profile.ps1"))
    assert found, f"no PowerShell profile written under {home}"
    return found[0]


def _adapter_path_in(profile_text: str) -> Path:
    m = re.search(r"\. '([^']*powershell_adapter\.ps1)'", profile_text)
    assert m, f"profile has no adapter source line:\n{profile_text}"
    return Path(m.group(1).replace("''", "'"))


@pytest.fixture
def installed(user_env, home):
    t = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO), name="j04-install")
    try:
        _install(t)
        t.screenshot("after-install")
        yield t, home
    finally:
        t.close()


def test_j04_install_writes_profile_line_for_powershell(installed):
    t, home = installed
    out = t.screen_text()
    assert "Shell hooks installed" in out, out
    assert "bashrc" not in out, "PowerShell user was given bash instructions:\n" + out
    assert "powershell_adapter.ps1" in _profile(home).read_text(encoding="utf-8", errors="replace")


def test_b1_profile_points_at_an_adapter_that_can_find_its_helpers(installed):
    """B1: the sourced adapter locates ipc/ps_client.py and rules/catastrophic_matcher.py
    relative to itself. A lone copied file has neither, so nothing would ever work."""
    t, home = installed
    adapter = _adapter_path_in(_profile(home).read_text(encoding="utf-8", errors="replace"))
    assert adapter.exists(), f"profile sources a file that does not exist: {adapter}"
    root = adapter.parent.parent  # $script:ShellMateRoot as the adapter resolves it
    missing = [str(p.relative_to(root)) for p in (
        root / "ipc" / "ps_client.py",
        root / "rules" / "catastrophic_matcher.py",
    ) if not p.exists()]
    assert not missing, f"adapter at {adapter} cannot work; missing next to it: {missing}"


def test_b1_install_twice_keeps_exactly_one_adapter_line(installed):
    t, home = installed
    t.press("Ctrl+L")
    _install(t)
    text = _profile(home).read_text(encoding="utf-8", errors="replace")
    assert len(re.findall(r"powershell_adapter\.ps1", text)) == 2 and text.count("# ShellMate hook") == 1, text
    # one comment marker and one source line (the path appears twice inside that single line)


def test_b1_old_style_profile_line_is_migrated_not_duplicated(user_env, home):
    old = home / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    old.write_text(
        '# my stuff\n# ShellMate hook\n. "$env:USERPROFILE\\.shellmate\\adapters\\powershell_adapter.ps1"\n',
        encoding="utf-8",
    )
    t = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO), name="j04-migrate")
    try:
        _install(t)
    finally:
        t.close()
    text = old.read_text(encoding="utf-8", errors="replace")
    assert ".shellmate\\adapters" not in text, "old-style line still present:\n" + text
    assert "# my stuff" in text, "user's own profile content was lost"
    assert text.count("# ShellMate hook") == 1 and "Test-Path" in text, text


def test_b1_end_to_end_installed_profile_actually_blocks_rm_rf(installed, user_env):
    """Install, then start a FRESH shell, load the installed profile, and verify the
    catastrophic block really works. `rm` is stubbed: this must never delete anything."""
    t, home = installed
    profile = _profile(home)
    t2 = T.Terminal.launch(env={**user_env, "SM_NONINTERACTIVE": None}, cwd=str(REPO), name="j04-fresh", settle=1.0)
    try:
        t2.run_silent(f". '{profile}'", settle=4.0)
        ran = home / "rm-ran.marker"
        t2.run_silent(f"function global:rm {{ Set-Content -Path '{ran}' -Value ran }}", settle=1.5)
        t2.type("rm -rf /")
        t2.press("Enter")
        assert t2.wait_for_text("BLOCKING", timeout=20), t2.screen_text()
        assert not ran.exists(), "rm -rf / EXECUTED: the installed adapter did not block it"
        t2.press("Ctrl+C")
    finally:
        t2.close()
