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


@pytest.mark.parametrize("stale", ["init", "analyze", "migrate-to-autocomplete"])
def test_removed_commands_are_not_advertised(sm, stale):
    """Users must not be told to run commands that no longer exist (B2/B4)."""
    r = sm("enable", timeout=60)
    # enable without an adapter prints guidance; that guidance must be runnable.
    text = r.stdout + r.stderr
    if f"sm {stale}" in text:
        bad = sm(stale)
        assert bad.returncode == 0, f"`sm enable` tells the user to run `sm {stale}`, which fails"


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
