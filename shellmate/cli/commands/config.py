"""`sm config`: two plain rows, one line per change, one-line errors.

    API key        Groq (gsk_****cdef)
    Tab accepts    off (turn on: sm config set tab on)

    sm config                       show the rows (offers to add a key if you have none)
    sm config key                   guided key entry (nothing lands in your shell history)
    sm config set tab on|off        Tab accepts a ShellMate suggestion
    sm config set GROQ_API_KEY ...  save a key without prompts
Advanced: `sm config set <dotted.key> <value>` and `sm config provider <role> <name> [model]`
still work; they are not listed on purpose (docs/TUI_REDESIGN.md).
"""

import os
import sys

import click
from rich.text import Text

from shellmate.config import (
    CREDENTIAL_KEYS,
    get_config,
    get_credential_status,
    load_env,
    save_env,
    set_config_value,
)
from shellmate.providers.validate_keys import validate_api_key

_PROVIDER_MENU = [
    ("GROQ_API_KEY", "Groq"),
    ("OPENROUTER_API_KEY", "OpenRouter"),
    ("XAI_API_KEY", "Grok (xAI)"),
]
_NAME_FOR_KEY = dict(_PROVIDER_MENU)
MAX_ROUNDS = 20  # a terminal that keeps feeding input must never spin the loop forever


def _is_interactive():
    if os.environ.get("SM_NONINTERACTIVE"):
        return False
    try:
        return os.isatty(0)
    except (OSError, AttributeError):
        return False


def _out(line: str = ""):
    from shellmate.ui.runtime.console_factory import ConsoleFactory

    ConsoleFactory().create().print(Text(line), soft_wrap=True)


def _fail(message: str, hint: str = None):
    from shellmate.cli.main import print_error_panel

    print_error_panel(message, hint)
    sys.exit(2)


def _mask(key: str) -> str:
    """One masking rule everywhere (the credentials module's), so the view and `set` agree."""
    from shellmate.config.credentials import _mask_key

    return _mask_key(key)


def _configured_keys() -> list:
    """[(provider name, masked value)] for every AI key that is set."""
    status = get_credential_status()
    return [
        (_NAME_FOR_KEY[k], status.get(k, {}).get("masked", ""))
        for k, _ in _PROVIDER_MENU
        if status.get(k, {}).get("configured")
    ]


def config():
    args = [a for a in sys.argv[2:] if a]
    sub = args[0].lower() if args else ""

    if sub == "set":
        args = args[1:]
        if not args:
            _fail("nothing to set", "sm config set tab on")
        return _config_set(args[0], args[1] if len(args) > 1 else "")
    if sub == "key":
        return _guided_key_entry()
    if sub == "provider" and len(args) >= 3:
        return _set_provider(args[1].lower(), args[2], args[3] if len(args) > 3 else "")
    if args and not args[0].startswith("-"):
        return _config_set(args[0], args[1] if len(args) > 1 else "")  # legacy: sm config KEY value

    _show_state()
    if "--show" not in args and _is_interactive() and not _configured_keys():
        if click.confirm("Add an API key now?", default=True):
            _guided_key_entry()


def _show_state():
    from shellmate.cli.summary import LABEL_WIDTH, tab_row

    keys = _configured_keys()
    value = ", ".join(f"{name} ({masked})" for name, masked in keys) if keys else "none - add one: sm config key"
    _out(f"  {'API key'.ljust(LABEL_WIDTH)}{value}")
    _out(tab_row())


def _config_set(key: str, value: str):
    from shellmate.config.settings import TAB_ALIASES, parse_on_off, set_tab_autocomplete

    upper = key.upper()

    if upper in TAB_ALIASES:
        enabled = parse_on_off(value)
        if enabled is None:
            _fail(f"'{value}' is not on or off", "sm config set tab on|off")
        set_tab_autocomplete(enabled)
        if enabled:
            _out("Tab accepts: on - press Tab to take a suggestion.")
        else:
            _out("Tab accepts: off - Tab keeps your shell's own completion.")
        return

    if upper in CREDENTIAL_KEYS:
        env = load_env()
        env[upper] = value
        save_env(env)
        _out(f"Saved {upper} ({_mask(value)}).")
        return

    if "." in key:  # advanced: dotted config path
        set_config_value(key, value)
        _out(f"Set {key} = {value}")
        return

    _fail(f"unknown setting '{key}'", "sm config")


# ---- guided key entry ---------------------------------------------------------------------
def _guided_key_entry():
    if not _is_interactive():
        _fail("no keyboard to ask on", "sm config set GROQ_API_KEY <key>")

    changed = False
    for _ in range(MAX_ROUNDS):
        env = load_env()
        _out("Which provider?")
        for i, (key, name) in enumerate(_PROVIDER_MENU, start=1):
            current = (env.get(key) or os.environ.get(key) or "").strip()
            _out(f"  {i}  {name.ljust(12)}{_mask(current) if current else 'not set'}")
        try:
            choice = click.prompt("Number (Enter to finish)", default="", show_default=False).strip()
        except (EOFError, click.Abort):
            break
        if choice.lower() in ("", "0", "q", "quit", "done", "exit"):
            break
        if not choice.isdigit() or not 1 <= int(choice) <= len(_PROVIDER_MENU):
            _out("Please type 1, 2 or 3.")
            continue
        key, name = _PROVIDER_MENU[int(choice) - 1]
        if _ask_and_save_key(env, key, name):
            changed = True

    if changed:
        _out("Done. Start ShellMate: sm enable")


def _ask_and_save_key(env: dict, key: str, name: str) -> bool:
    url = CREDENTIAL_KEYS.get(key, {}).get("doc_url", "")
    ask = f"Paste your {name} key" + (f" (get one: {url})" if url else "")
    # Not hidden on purpose: hidden input breaks clipboard paste in some Windows terminals,
    # and the key is stored in a local, user-only file anyway.
    try:
        value = click.prompt(ask, default="", show_default=False).strip()
    except (EOFError, click.Abort):
        return False
    if not value:
        _out("Cancelled.")
        return False

    ok, message = validate_api_key(key, value)
    if ok:
        _out("Checking... ok.")
    else:
        _out(f"Check failed: {message}.")
        if not click.confirm("Save it anyway?", default=False):
            _out("Not saved.")
            return False

    env[key] = value
    save_env(env)
    _out(f"Saved {name} ({_mask(value)}).")
    return True


def _set_provider(role: str, primary: str, model: str):
    """Advanced: choose the provider/model for a role."""
    cfg = get_config()
    cfg.setdefault("providers", {}).setdefault(role, {})["primary"] = primary
    if model:
        cfg["providers"][role]["model"] = model

    from shellmate.config.manager import get_config_manager

    get_config_manager().save(cfg)
    _out(f"Provider for {role}: {primary}" + (f" ({model})" if model else ""))
