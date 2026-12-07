"""The four settings lines shared by `sm enable` and `sm status`.

One place decides the wording, so the two screens can never drift apart.
(docs/TUI_REDESIGN.md section 5)"""

from __future__ import annotations

from shellmate.config.settings import tab_autocomplete_enabled

LABEL_WIDTH = 15


# credential name -> provider label. Read from the stored keys (the same source `sm config`
# uses): importing the provider classes just to ask "is a key set?" pulled in the whole
# OpenAI client and cost ~2.5 s on every `sm status`.
_KEY_PROVIDERS = (
    ("GROQ_API_KEY", "Groq"),
    ("OPENROUTER_API_KEY", "OpenRouter"),
    ("XAI_API_KEY", "Grok"),
)


def ai_providers() -> list:
    """Names of the AI providers that have a key (e.g. ['Groq'])."""
    try:
        from shellmate.config.credentials import get_credential_status

        status = get_credential_status()
        return [name for key, name in _KEY_PROVIDERS if status.get(key, {}).get("configured")]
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
