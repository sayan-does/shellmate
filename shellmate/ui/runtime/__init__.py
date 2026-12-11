"""Shared presentation runtime for ShellMate CLI output."""

from shellmate.ui.runtime.console_factory import ConsoleFactory, is_plain_mode
from shellmate.ui.runtime import tokens

__all__ = ["ConsoleFactory", "is_plain_mode", "tokens"]
