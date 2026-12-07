"""J04/J12/B1: install the way a PowerShell user does, then load the profile in a
fresh real terminal and check the adapter has everything it needs."""

import os
import sys
from pathlib import Path

import pytest

from tests.journey import term as T

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

SM = f'"{sys.executable}" -m shellmate.cli.main'


@pytest.fixture
def installed(user_env, home):
    """Run `sm install` in a real pwsh against the fake home; answer 'n' to keys."""
    t = T.Terminal.launch(env=user_env, cwd=str(Path(__file__).resolve().parents[2]), name="j04-install")
    try:
        t.paste(f"& {SM} install")
        t.press("Enter")
        t.wait_for_text("configure API keys now", timeout=40)
        t.type("n")
        t.press("Enter")
        t.wait_for_idle(1.0, timeout=20)
        t.screenshot("after-install")
        yield t, home
    finally:
        t.close()


def test_j04_install_writes_profile_line_for_powershell(installed):
    t, home = installed
    out = t.screen_text()
    assert "Shell hooks installed" in out, out
    assert "bashrc" not in out, "PowerShell user was given bash instructions:\n" + out
    profiles = list(home.rglob("*profile.ps1"))
    assert profiles, f"no PowerShell profile written under {home}"
    text = profiles[0].read_text(encoding="utf-8", errors="replace")
    assert "powershell_adapter.ps1" in text


def test_b1_installed_adapter_is_self_sufficient(installed):
    """B1: the adapter copied into ~/.shellmate must find its helper files."""
    t, home = installed
    adapter = home / ".shellmate" / "adapters" / "powershell_adapter.ps1"
    assert adapter.exists(), "adapter not installed"
    root = adapter.parent.parent  # ~/.shellmate, as $script:ShellMateRoot resolves it
    needed = [
        root / "ipc" / "ps_client.py",
        root / "rules" / "catastrophic_matcher.py",
        adapter.parent / "powershell_predictor.ps1",
    ]
    missing = [str(p.relative_to(home)) for p in needed if not p.exists()]
    assert not missing, f"installed adapter cannot work; missing: {missing}"
