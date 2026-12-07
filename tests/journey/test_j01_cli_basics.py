"""J01-J03, J06-J07: the plain CLI steps a new user takes first."""

import pytest

pytestmark = pytest.mark.journey


def test_j01_help_lists_the_commands(sm):
    for argv in ([], ["--help"], ["-h"]):
        r = sm(*argv)
        assert r.returncode == 0, r.stderr
        out = r.stdout
        for cmd in ("enable", "disable", "status", "config"):
            assert cmd in out, f"`sm {' '.join(argv)}` help missing {cmd!r}:\n{out}"


def test_j01_help_fits_one_screen(sm):
    r = sm("--help")
    assert len(r.stdout.splitlines()) <= 24, f"{len(r.stdout.splitlines())} lines:\n{r.stdout}"


def test_j02_version(sm):
    r = sm("--version")
    assert r.returncode == 0 and "ShellMate" in r.stdout


def test_j03_unknown_command_is_a_clear_error(sm):
    r = sm("frobnicate")
    assert r.returncode == 2
    assert "Unknown command" in (r.stdout + r.stderr)
    assert "--help" in (r.stdout + r.stderr)


def test_no_message_points_at_a_command_that_does_not_exist():
    """B2/B4: every `sm <cmd>` hint shipped to users must be a real subcommand."""
    import re
    from pathlib import Path
    from shellmate.cli.parser import _SUBCOMMANDS

    root = Path(__file__).resolve().parents[2] / "shellmate"
    bad = []
    for f in list(root.rglob("*.py")) + list(root.rglob("*.sh")) + list(root.rglob("*.zsh")) + list(root.rglob("*.ps1")):
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in re.finditer(r"\b(?:sm|shellmate) ([a-z][a-z-]+)", line):
                cmd = m.group(1)
                if line.lstrip().startswith(("#", '"""')):
                    continue
                if cmd in ("init", "analyze", "migrate-to-autocomplete"):
                    bad.append(f"{f.relative_to(root)}:{n}: {line.strip()[:100]}")
    assert not bad, "hints to removed commands:\n" + "\n".join(bad)


def test_j06_set_key_then_j07_show_masks_it(sm, home):
    secret = "gsk_TESTONLY1234567890abcdef"
    r = sm("config", "set", "GROQ_API_KEY", secret)
    assert r.returncode == 0, r.stdout + r.stderr
    shown = sm("config", "--show")
    assert shown.returncode == 0
    assert "Groq API Key" in shown.stdout
    assert "gsk_" in shown.stdout and "*" in shown.stdout, shown.stdout
    assert secret not in shown.stdout, "full key leaked in `sm config --show`"
    # the unset providers say so plainly
    assert "not set" in shown.stdout


def test_b9_install_without_a_keyboard_does_not_prompt_or_abort(sm, home):
    """B9: scripted installs (CI, provisioning) must finish cleanly: no key prompt,
    no 'Aborted', exit code 0, and a pointer to `sm config`."""
    r = sm("install", stdin="")
    out = r.stdout + r.stderr
    assert r.returncode == 0, f"exit {r.returncode}:\n{out}"
    assert "Aborted" not in out, out
    assert "[Y/n]" not in out, "install asked an interactive question with no keyboard:\n" + out
    assert "sm config" in out, "no pointer to `sm config` for adding a key:\n" + out
