"""User-facing on/off settings (kept tiny on purpose)."""

from __future__ import annotations

from typing import Optional

from shellmate.config.manager import get_config_value, set_config_value

_TRUE = {"on", "true", "yes", "y", "1"}
_FALSE = {"off", "false", "no", "n", "0"}

# Names a user may type after `sm config set`, mapped to the config key they control.
TAB_KEY = "ui.tab_autocomplete"
TAB_ALIASES = {"TAB", "TAB_AUTOCOMPLETE", "UI.TAB_AUTOCOMPLETE"}


def parse_on_off(value) -> Optional[bool]:
    """'on'/'yes'/'true'/'1' -> True, 'off'/'no'/'false'/'0' -> False, else None."""
    s = str(value).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return None


def tab_autocomplete_enabled() -> bool:
    """Default OFF: ShellMate never takes over Tab unless the user opts in."""
    return bool(get_config_value(TAB_KEY, False))


def set_tab_autocomplete(enabled: bool) -> None:
    set_config_value(TAB_KEY, bool(enabled))


def describe_tab_autocomplete(enabled: Optional[bool] = None) -> str:
    on = tab_autocomplete_enabled() if enabled is None else enabled
    return "on" if on else "off"
