"""Reusable user flows for journey tests (so a prompt change is fixed in ONE place)."""

import sys
import time

SM = f'"{sys.executable}" -m shellmate.cli.main'


def interactive_install(t, keys: str = "n", tab: str = "n"):
    """Run `sm install` in terminal `t` as a person would: answer the API-key question
    (`keys`) and the Tab-autocomplete question (`tab`). Asserts both prompts appear."""
    t.paste(f"& {SM} install")
    t.press("Enter")
    assert t.wait_for_text("configure API keys now", timeout=40), t.screen_text()
    t.type(keys)
    t.press("Enter")
    assert t.wait_for_text("accept ShellMate suggestions", timeout=20), t.screen_text()
    t.type(tab)
    t.press("Enter")
    t.wait_for_idle(1.0, timeout=20)
    time.sleep(0.5)
