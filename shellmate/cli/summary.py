"""The four settings lines shared by `sm enable` and `sm status`.

One place decides the wording, so the two screens can never drift apart.
(docs/TUI_REDESIGN.md section 5)"""

from __future__ import annotations

from shellmate.config.settings import tab_autocomplete_enabled

_PROVIDER_LABELS = {"groq": "Groq", "openrouter": "OpenRouter", "xai": "Grok"}
LABEL_WIDTH = 15


def ai_providers() -> list:
    """Names of the AI providers that have a usable key (e.g. ['Groq'])."""
    try:
        from shellmate.providers.router import get_provider_status

        return [_PROVIDER_LABELS.get(n, n) for n, info in get_provider_status().items() if info.get("configured")]
    except Exception:
        return []


def _row(label: str, value: str) -> str:
    return f"  {label.ljust(LABEL_WIDTH)}{value}"


def safety_rules_row() -> str:
    return _row("Safety rules", "on")


def ai_advice_row() -> str:
    names = ai_providers()
    if names:
        return _row("AI advice", f"on ({', '.join(names)})")
    return _row("AI advice", "off - no API key (add one: sm config)")


def tab_row() -> str:
    if tab_autocomplete_enabled():
        return _row("Tab accepts", "on (turn off: sm config set tab off)")
    return _row("Tab accepts", "off (turn on: sm config set tab on)")


def hook_row(*, only_if_missing: bool = False):
    from shellmate.cli.commands.install import hook_status

    installed, shell = hook_status()
    if installed:
        return None if only_if_missing else _row("Shell hook", f"installed ({shell})")
    return _row("Shell hook", "not installed - run: sm install")


def settings_rows(*, hook_only_if_missing: bool = False) -> list:
    rows = [safety_rules_row(), ai_advice_row(), tab_row()]
    hook = hook_row(only_if_missing=hook_only_if_missing)
    if hook:
        rows.append(hook)
    return rows
