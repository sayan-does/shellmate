"""
UNIFIED_SPEC Phase 2 — Matcher wiring to adapters.

Verifies catastrophic matcher is wired into ble.sh + PSReadLine adapters
and meets the instant-tier latency budget (P99 < 10ms).
"""

from __future__ import annotations

import time

import pytest

from shellmate.rules.catastrophic_matcher import match_catastrophic
from tests.helpers.paths import adapter_path


def test_ble_adapter_wires_instant_matcher():
    """ble_adapter.sh must reach the catastrophic matcher via sm_instant_check (by path, so it
    always uses the same package as the adapter)."""
    adapter = adapter_path("ble_adapter.sh").read_text(encoding="utf-8")
    assert "sm_instant_check" in adapter
    assert "catastrophic_matcher.py" in adapter
    assert "shellmate-on-keystroke" in adapter
    assert "_shellmate_start_debounce" in adapter
    assert "analyze_partial_debounced" in adapter


def test_ble_adapter_wires_tab_consequence():
    """UX T2: Tab×2 accepts completion and shows consequence preview."""
    adapter = adapter_path("ble_adapter.sh").read_text(encoding="utf-8")
    assert "_SHELLMATE_TAB_STATE" in adapter
    assert "_shellmate_show_consequence_async" in adapter
    assert "_shellmate_draw_preview" in adapter  # was _shellmate_render_consequence (3 hand-placed lines)
    assert "ble-bind -f C-i" in adapter
    assert "consequence_shown" in adapter
    assert "PRECMD+=ble/widget/shellmate-complete" not in adapter


def test_powershell_adapter_wires_instant_matcher():
    """powershell_adapter.ps1 must invoke instant catastrophic check."""
    adapter = adapter_path("powershell_adapter.ps1").read_text(encoding="utf-8")
    assert "Invoke-ShellMateInstantCheck" in adapter
    assert "catastrophic_matcher" in adapter or "instant_check" in adapter
    assert "Show-ShellMateAnnotation" in adapter
    assert "Start-ShellMateDebounce" in adapter


def test_ps_client_exposes_instant_path():
    """ipc/ps_client.py --instant path works without daemon."""
    from shellmate.ipc.ps_client import PSReadLineSyncClient

    client = PSReadLineSyncClient()
    result = client.instant_check_sync("rm -rf /")
    assert result.get("matched") is True
    assert result.get("message")


def test_instant_tier_offline_no_daemon():
    """Matcher works when daemon is not required (silent-fallback companion)."""
    result = match_catastrophic("rm -rf /")
    assert result["matched"] is True
    safe = match_catastrophic("echo hello")
    assert safe.get("matched") is False


def test_matcher_p99_under_10ms():
    """100 matcher calls → P99 must be < 10ms (UNIFIED_SPEC Step 2.4)."""
    # Warm cache so first-load YAML cost is excluded from steady-state budget
    match_catastrophic("git status")

    commands = [
        "rm -rf /",
        "git push --force",
        "docker rm -f $(docker ps -aq)",
        "git status",
        "ls -la",
    ]
    latencies = []
    for i in range(100):
        cmd = commands[i % len(commands)]
        start = time.perf_counter()
        match_catastrophic(cmd)
        latencies.append((time.perf_counter() - start) * 1000)

    latencies.sort()
    p99 = latencies[99]
    assert p99 < 10, f"Matcher P99 {p99:.2f}ms exceeds 10ms target"
