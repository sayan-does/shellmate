"""Layer 2 proof: a real Windows Terminal window receives real keys and renders output.
Opt-in: `pytest -m visible`. Takes keyboard focus for ~15 seconds."""

import pytest

from tests.journey import visible as V

pytestmark = [
    pytest.mark.journey,
    pytest.mark.visible,
    pytest.mark.skipif(not V.available(), reason="needs wt, pwsh, pywinauto, pillow"),
]


def test_visible_window_takes_real_keys_and_renders(tmp_path):
    import time

    marker = tmp_path / "typed.ok"
    t = V.VisibleTerminal.attach("ShellMate-E2E")
    t.type(f"Set-Content -Path '{marker}' -Value (6*7)")
    t.press("ENTER")
    # PROOF the keys arrived: the shell itself must have run what we typed.
    deadline = time.time() + 10
    while time.time() < deadline and not marker.exists():
        time.sleep(0.3)
    t.screenshot("smoke")
    assert marker.exists(), (
        "keystrokes did not reach the terminal. If the window title starts with "
        "'Administrator:', Windows blocks input from a non-elevated process (UIPI)."
    )
    assert marker.read_text().strip() == "42"
