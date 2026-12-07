"""Console construction and shared tokens (the live part of the old visual-language tests)."""

from __future__ import annotations

from shellmate.ui.runtime import tokens
from shellmate.ui.runtime.console_factory import ConsoleFactory, is_plain_mode


def test_plain_mode_no_color_flag():
    assert is_plain_mode(no_color=True, force_terminal=True, environ={}) is True


def test_plain_mode_ci_env():
    assert is_plain_mode(force_terminal=True, environ={"CI": "1"}) is True


def test_plain_mode_no_color_env():
    assert is_plain_mode(force_terminal=True, environ={"NO_COLOR": "1"}) is True


def test_plain_mode_force_terminal_false():
    assert is_plain_mode(force_terminal=False, environ={}) is True


def test_plain_mode_interactive():
    assert is_plain_mode(force_terminal=True, environ={}) is False


def test_console_factory_accepts_width_kwarg():
    c = ConsoleFactory(width=72, force_terminal=True).create()
    assert c.width == 72


def test_wide_uses_content_max_width():
    assert tokens.content_width(200) == tokens.CONTENT_MAX_WIDTH
    assert tokens.content_width(50) == 50


def test_ascii_icons():
    icons = tokens.icons(ascii_safe=True)
    assert all(v.isascii() for v in icons.values())
