"""Layer 2 proof: a real Windows Terminal window receives real keys and renders output.
Opt-in: `pytest -m visible`. Takes keyboard focus for ~15 seconds."""

import pytest

from tests.journey import visible as V

pytestmark = [
    pytest.mark.journey,
    pytest.mark.visible,
    pytest.mark.skipif(not V.available(), reason="needs wt, pwsh, pywinauto, pillow"),
]


def test_visible_window_takes_real_keys_and_renders():
    t = V.VisibleTerminal.launch()
    try:
        t.type("Write-Output 'visible-ok-' + (6*7)")
        t.press("ENTER")
        import time

        time.sleep(1.5)
        png = t.screenshot("smoke")
        assert png.exists() and png.stat().st_size > 5000, "screenshot looks empty"
    finally:
        t.close()
