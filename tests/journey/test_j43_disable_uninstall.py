"""Phase 5.2 step 4d/4f: `sm disable` and `sm uninstall` say one plain thing."""

import re

import pytest

pytestmark = pytest.mark.journey

BOX = "┌│└╭╰─┐┘╮╯"


def _lines(text):
    return [l for l in text.splitlines() if l.strip()]


# ---- disable ------------------------------------------------------------------------------
def test_disable_when_nothing_runs_is_one_calm_line(sm):
    r = sm("disable", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["ShellMate is not running."], r.stdout


def test_disable_a_running_daemon_is_one_line(sm, daemon_guard):
    sm("enable", timeout=90)
    r = sm("disable", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["ShellMate stopped."], r.stdout
    assert "Stopping" not in r.stdout and "has been disabled" not in r.stdout


# ---- uninstall ----------------------------------------------------------------------------
def test_uninstall_says_what_it_removed_and_what_it_kept(sm, home):
    assert sm("install", stdin="").returncode == 0
    r = sm("uninstall")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = _lines(r.stdout)
    assert len(lines) <= 3, r.stdout
    assert lines[0].startswith("Removed the ShellMate hook"), r.stdout
    assert "settings and API keys" in r.stdout and "kept" in r.stdout.lower(), r.stdout
    assert not any(ch in r.stdout for ch in BOX)


def test_uninstall_twice_does_not_pretend(sm):
    sm("install", stdin="")
    sm("uninstall")
    r = sm("uninstall")
    assert r.returncode == 0
    assert r.stdout.strip().startswith("No ShellMate hook found"), r.stdout


def test_dry_run_lists_only_files_that_have_the_hook_and_changes_nothing(sm, home):
    sm("install", stdin="")
    files = [p for p in home.rglob("*") if p.is_file() and p.name in (".bashrc", ".bash_profile", "Microsoft.PowerShell_profile.ps1")]
    before = {p: p.read_text(encoding="utf-8", errors="replace") for p in files}
    r = sm("uninstall", "--dry-run")
    assert r.returncode == 0, r.stdout + r.stderr
    hits = [l for l in _lines(r.stdout) if l.startswith("Would remove")]
    assert hits, r.stdout
    assert all("hook" in h.lower() for h in hits)
    assert {p: p.read_text(encoding="utf-8", errors="replace") for p in files} == before, "dry run changed a file"


def test_dry_run_with_nothing_installed_says_so(sm):
    r = sm("uninstall", "--dry-run")
    assert r.returncode == 0 and "nothing to remove" in r.stdout.lower(), r.stdout
