"""Phase 5.2 step 4b/4c: `sm enable` and `sm status` as one short screen each.

Key phrases and line budgets only (never full-string snapshots)."""

import re

import pytest

pytestmark = pytest.mark.journey

BOX = "┌│└╭╰─┐┘╮╯"


def _lines(text):
    return [l for l in text.splitlines() if l.strip()]


def _row(text, label):
    """The line that starts with `label` (after indentation), or None."""
    for l in text.splitlines():
        if l.strip().startswith(label):
            return l.strip()
    return None


# ---- stopped -----------------------------------------------------------------------
def test_status_when_stopped_is_short_and_says_how_to_start(sm):
    out = sm("status").stdout
    lines = _lines(out)
    assert lines[0].startswith("ShellMate is not running"), out
    assert "sm enable" in lines[0], out
    assert len(lines) <= 8, f"{len(lines)} lines:\n{out}"
    assert not any(ch in out for ch in BOX), out
    for gone in ("Latency", "not_configured", "GROQ_API_KEY", "cache_hit_ms", "Credentials"):
        assert gone not in out, f"{gone!r} leaked into status:\n{out}"


def test_status_shows_ai_and_tab_state_in_plain_words(sm):
    out = sm("status").stdout
    ai = _row(out, "AI advice")
    assert ai and "off" in ai and "sm config" in ai, out
    assert re.search(r"Tab accepts\s+off", out), out
    sm("config", "set", "tab", "on")
    sm("config", "set", "GROQ_API_KEY", "gsk_TESTONLY1234567890abcdef")
    out = sm("status").stdout
    assert re.search(r"AI advice\s+on \(Groq\)", out), out
    assert re.search(r"Tab accepts\s+on", out), out
    assert "gsk_" not in out, "status must never print key material"


def test_status_reports_a_missing_shell_hook_and_then_not(sm):
    out = sm("status").stdout
    assert re.search(r"Shell hook\s+not installed", out) and "sm install" in out, out
    assert sm("install", stdin="").returncode == 0
    out = sm("status").stdout
    assert re.search(r"Shell hook\s+installed", out), out


# ---- running -----------------------------------------------------------------------
def test_enable_is_one_short_screen(sm, daemon_guard):
    r = sm("enable", timeout=90)
    out = r.stdout
    assert r.returncode == 0, r.stdout + r.stderr
    lines = _lines(out)
    assert len(lines) <= 8, f"{len(lines)} lines:\n{out}"
    assert re.match(r"Starting ShellMate\.\.\. ready \(\d+(\.\d+)?s\)", lines[0]), lines[0]
    assert re.search(r"Safety rules\s+on", out), out
    ai = _row(out, "AI advice")
    assert ai and "off" in ai and "no API key" in ai and "sm config" in ai, out
    assert re.search(r"Tab accepts\s+off", out) and "sm config set tab on" in out, out
    assert not any(ch in out for ch in BOX), "no logo/boxes"
    for gone in ("Autocomplete: active", "Consequence preview", "sm disable  Stop"):
        assert gone not in out, f"{gone!r} (old screen) still printed:\n{out}"


def test_enable_with_a_key_says_ai_advice_is_on(sm, daemon_guard):
    sm("config", "set", "GROQ_API_KEY", "gsk_TESTONLY1234567890abcdef")
    out = sm("enable", timeout=90).stdout
    assert re.search(r"AI advice\s+on \(Groq\)", out), out


def test_enable_mentions_a_missing_shell_hook_once(sm, daemon_guard):
    out = sm("enable", timeout=90).stdout
    assert len([l for l in out.splitlines() if "Shell hook" in l]) == 1
    assert "sm install" in _row(out, "Shell hook")


def test_status_while_running_is_one_screen_with_pid_and_uptime(sm, daemon_guard):
    sm("enable", timeout=90)
    r = sm("status")
    out = r.stdout
    lines = _lines(out)
    assert re.match(r"ShellMate is running \(pid \d+, up \d\d:\d\d:\d\d\)", lines[0]), out
    assert len(lines) <= 8, f"{len(lines)} lines:\n{out}"
    assert re.search(r"Safety rules\s+on", out), out
    assert not any(ch in out for ch in BOX), out
    for gone in ("watcher", "librarian", "Agents", "Providers", "Latency"):
        assert gone not in out, f"internal detail {gone!r} leaked:\n{out}"


def test_enable_twice_is_one_calm_line(sm, daemon_guard):
    sm("enable", timeout=90)
    r = sm("enable", timeout=90)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = _lines(r.stdout + r.stderr)
    assert len(lines) <= 2 and "already running" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr
