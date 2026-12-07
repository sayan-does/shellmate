"""Phase 5.2 step 4: the CLI screens, with line budgets so they cannot quietly grow back.

Assertions are key phrases and budgets, never full-string snapshots."""

import re

import pytest

pytestmark = pytest.mark.journey

COMMANDS = ["install", "enable", "disable", "status", "config", "uninstall"]
BOX = "┌│└╭╰─┐┘╮╯"


def _lines(text):
    return [l for l in text.splitlines() if l.strip()]


# ---- help -----------------------------------------------------------------------------
@pytest.mark.parametrize("argv", [[], ["--help"], ["-h"]])
def test_help_is_short_and_lists_each_command_once(sm, argv):
    r = sm(*argv)
    assert r.returncode == 0, r.stderr
    lines = _lines(r.stdout)
    assert len(lines) <= 12, f"help is {len(lines)} lines:\n{r.stdout}"
    assert all(len(l) <= 80 for l in r.stdout.splitlines())
    for cmd in COMMANDS:
        hits = [l for l in lines if l.strip().startswith(f"sm {cmd}")]
        assert len(hits) == 1, f"'sm {cmd}' appears {len(hits)} times:\n{r.stdout}"


def test_help_has_the_version_and_a_first_time_hint(sm):
    out = sm("--help").stdout
    assert re.search(r"ShellMate \d+\.\d+\.\d+", out), out
    assert "First time?" in out and "sm install" in out and "sm enable" in out


def test_help_does_not_advertise_flags_that_are_leaving(sm):
    out = sm("--help").stdout
    for gone in ("--no-color", "--quiet", "--verbose", "Examples", "Intelligent command safety layer"):
        assert gone not in out, f"{gone!r} should not be in help:\n{out}"


def test_help_has_no_boxes(sm):
    out = sm("--help").stdout
    assert not any(ch in out for ch in BOX), out


# ---- errors ---------------------------------------------------------------------------
def test_unknown_command_is_one_plain_line_with_a_way_out(sm):
    r = sm("frobnicate")
    text = (r.stdout + r.stderr)
    assert r.returncode == 2
    assert len(_lines(text)) == 1, text
    assert "frobnicate" in text and "sm --help" in text, text
    assert text.lstrip().startswith("sm:"), text
    assert not any(ch in text for ch in BOX), "errors are a line, not a box"


def test_errors_go_to_stderr_so_pipes_stay_clean(sm):
    r = sm("frobnicate")
    assert r.stdout.strip() == "" and "frobnicate" in r.stderr


def test_a_test_file_path_is_not_mistaken_for_a_command(sm):
    r = sm("tests/test_x.py")
    text = r.stdout + r.stderr
    assert r.returncode == 2 and len(_lines(text)) == 1 and "sm --help" in text, text
