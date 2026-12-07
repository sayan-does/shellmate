"""Phase 5.2 step 4g: `sm install` as a few plain lines (scripted form; the prompts are covered
by test_j04/test_j20 in a real terminal)."""

import re

import pytest

pytestmark = pytest.mark.journey

BOX = "┌│└╭╰─┐┘╮╯"


def _lines(text):
    return [l for l in text.splitlines() if l.strip()]


def test_scripted_install_is_a_handful_of_plain_lines(sm, home):
    r = sm("install", stdin="")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = _lines(r.stdout)
    assert len(lines) <= 6, f"{len(lines)} lines:\n{r.stdout}"
    assert re.match(r"Setting up ShellMate for \w+", lines[0]), lines[0]
    assert any(l.strip().startswith("Hook added to") for l in lines), r.stdout
    assert lines[-1].startswith("Done.") and "sm enable" in lines[-1], lines[-1]
    assert "sm config key" in r.stdout, "no pointer for adding an API key later"
    assert not any(ch in r.stdout for ch in BOX), r.stdout
    assert "[Y/n]" not in r.stdout and "accept ShellMate suggestions" not in r.stdout


def test_install_twice_says_it_is_already_there(sm):
    sm("install", stdin="")
    r = sm("install", stdin="")
    assert r.returncode == 0
    assert "Hook already in" in r.stdout and "Hook added to" not in r.stdout, r.stdout


def test_dry_run_lists_files_and_changes_nothing(sm, home):
    before = {p for p in home.rglob("*") if p.is_file()}
    r = sm("install", "--dry-run", stdin="")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Would add the ShellMate hook to:" in r.stdout, r.stdout
    assert {p for p in home.rglob("*") if p.is_file()} == before, "dry run wrote a file"


def test_old_install_screen_wording_is_gone(sm):
    out = sm("install", stdin="").stdout
    for gone in ("Shell hooks installed", "Credential Setup", "Detecting shell environment",
                 "Locating adapter file", "ShellMate Install", "Restart your shell or run"):
        assert gone not in out, f"{gone!r} (old screen) still printed:\n{out}"


def test_install_then_status_agree_and_uninstall_reverts(sm):
    sm("install", stdin="")
    assert re.search(r"Shell hook\s+installed", sm("status").stdout)
    sm("uninstall")
    assert re.search(r"Shell hook\s+not installed", sm("status").stdout)
