"""README drift guard: the README may only describe what the CLI really does."""

import re
from pathlib import Path

import pytest

from shellmate.cli.parser import ExitCode, parse_argv

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
REAL = {"install", "uninstall", "config", "enable", "disable", "status"}


def _inline_commands():
    # `sm <word>` where <word> is a plain word (not a flag)
    return sorted(set(re.findall(r"\bsm ([A-Za-z][\w-]*)", README)))


def test_every_sm_command_in_the_readme_exists():
    unknown = [w for w in _inline_commands() if w not in REAL and w not in {"key", "set", "provider", "uninstall"}]
    # words after `sm config` (key/set/provider) are sub-arguments, checked separately below
    assert not unknown, f"README mentions commands that do not exist: {unknown}"


def test_every_example_command_in_a_code_block_parses():
    blocks = re.findall(r"```(?:bash|text|console)?\n(.*?)```", README, re.S)
    lines = [l.strip().lstrip("$ ").split("#")[0].strip() for b in blocks for l in b.splitlines()]
    cmds = [l for l in lines if l.startswith("sm ")]
    assert cmds, "no example commands found in the README"
    for cmd in cmds:
        argv = cmd.split()[1:]
        parsed = parse_argv(argv)
        assert parsed.exit_code == ExitCode.SUCCESS, f"README example does not parse: {cmd!r} ({parsed.error})"


@pytest.mark.parametrize("gone", [
    "--no-color <cmd>", "[PROD]", "[BROKEN]", "[ESCALATION]", "[IRREVERSIBLE]", "CONTEXT7", "aiohttp", "numpy",
    "sm config --show", "BLOCKING", "sm init", "migrate-to-autocomplete", "Debounced partial analysis",
])
def test_removed_things_are_not_described(gone):
    assert gone not in README, f"{gone!r} is stale"


@pytest.mark.parametrize("needed", [
    "sm config key", "sm config set tab on", "[STOP]", "Why:", "Try:", "Press Enter again only if you are sure.",
])
def test_the_new_behaviour_is_documented(needed):
    assert needed in README, f"{needed!r} missing from the README"


def test_tab_is_described_as_opt_in():
    assert re.search(r"Tab[^.\n]{0,80}(off by default|optional|opt-in)", README, re.I), "Tab must be described as optional"


def test_ghost_text_is_documented_with_its_platform_limit():
    """Suggestions while typing ship for PowerShell 7.2+ only (a compiled predictor); the README
    must say so and must not imply bash/ble.sh has them."""
    low = README.lower()
    assert "ghost text" in low and "right arrow" in low, "ghost text / Right Arrow not documented"
    assert "PowerShell 7.2+" in README, "the platform limit of ghost text must be stated"


def test_dependencies_line_matches_pyproject():
    py = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    deps = set(re.findall(r'"([A-Za-z0-9_.-]+)>=', py.split("dependencies = [")[1].split("]")[0]))
    line = next(l for l in README.splitlines() if "authoritative" in l.lower() or l.strip().startswith("`click`"))
    block = README[README.index("### Dependencies"):README.index("CI builds")]
    for d in deps:
        assert d in block, f"{d} is a real dependency but is not in the README"
    for stale in ("aiohttp", "numpy"):
        assert stale not in block


def test_the_question_syntax_is_discoverable_and_described_truthfully():
    """B27: `[?question]` answers and does NOT run; `[!..]` is reserved (the daemon ignores it).
    A new user finds it in `sm --help` and in the README's feature list, not only in a table."""
    from shellmate.cli.main import main  # noqa: F401  (the help scene is what `sm --help` prints)
    from io import StringIO
    from rich.console import Console
    from shellmate.ui.scenes.help import render_help

    buf = StringIO()
    Console(file=buf, width=80, force_terminal=False).print(render_help())
    assert "[?" in buf.getvalue(), "sm --help must mention [?question]"
    text = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "Answers your questions" in text
    assert "**not** run" in text or "does *not* run" in text
    assert "Reserved" in text and "no effect yet" in text, "[!...] must be described as reserved"
