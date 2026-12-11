"""Custom assertions for ShellMate e2e quiet JSON output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Optional, Union

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "golden_outputs"


def load_golden(name: str) -> dict:
    """Load a golden schema JSON by stem or filename."""
    path = GOLDEN_DIR / name
    if not path.suffix:
        path = path.with_suffix(".json")
    return json.loads(path.read_text(encoding="utf-8"))


def assert_matches_golden(result: dict, golden: dict, elapsed_s: Optional[float] = None):
    """Assert quiet JSON against a golden expect schema (keys/enums, not prose)."""
    expect = golden.get("expect") or {}
    if "risk" in expect:
        allowed = expect["risk"]
        allowed_set = {allowed} if isinstance(allowed, str) else set(allowed)
        assert result.get("risk") in allowed_set, (
            f"risk={result.get('risk')!r} not in {allowed_set} for {golden.get('command')!r}"
        )
    if "confidence_min" in expect:
        assert confidence_ok(result.get("confidence"), float(expect["confidence_min"]))
    if "early_exit" in expect:
        assert_early_exit(result, expect["early_exit"])
    if "provider_forbidden" in expect:
        forbidden = set(expect["provider_forbidden"])
        ra = result.get("risk_analysis") or {}
        provider = ra.get("provider") if isinstance(ra, dict) else None
        top = result.get("provider")
        for p in (provider, top):
            if p:
                assert p not in forbidden, f"forbidden provider {p!r} in {result}"
    if "max_latency_ms" in expect and elapsed_s is not None:
        assert elapsed_s * 1000 <= float(expect["max_latency_ms"]), (
            f"elapsed {elapsed_s * 1000:.0f}ms > {expect['max_latency_ms']}ms"
        )


def confidence_ok(value: Any, minimum: float = 0.9) -> bool:
    """Accept 0–1 floats or 0–100 percentages."""
    try:
        conf = float(value)
    except (TypeError, ValueError):
        return False
    if conf > 1.0:
        return conf >= minimum * 100 if minimum <= 1 else conf >= minimum
    return conf >= minimum


def assert_risk(result: dict, allowed: Union[str, Iterable[str]]):
    allowed_set = {allowed} if isinstance(allowed, str) else set(allowed)
    assert "risk" in result, f"missing risk in {result}"
    assert result["risk"] in allowed_set, f"risk={result['risk']!r} not in {allowed_set}"


def assert_early_exit(result: dict, expected: Union[str, Iterable[str]]):
    expected_set = {expected} if isinstance(expected, str) else set(expected)
    ee = result.get("early_exit")
    assert ee in expected_set, f"early_exit={ee!r} not in {expected_set}; result={result}"


def assert_no_provider_ai(result: dict):
    """Early-exit paths must not report a live groq provider analysis."""
    provider = None
    ra = result.get("risk_analysis") or {}
    if isinstance(ra, dict):
        provider = ra.get("provider")
    top = result.get("provider")
    for p in (provider, top):
        if p:
            assert p != "groq", f"unexpected groq provider on early-exit path: {result}"


def pipeline_latency_ms(result: dict) -> Optional[float]:
    """Sum of stage latencies from quiet JSON (mapped from AnalysisState.stages)."""
    latency = result.get("latency") or result.get("stages")
    if not isinstance(latency, dict) or not latency:
        return result.get("total_ms")
    try:
        return float(sum(float(v) for v in latency.values()))
    except (TypeError, ValueError):
        return None


def context_stage_ms(result: dict) -> Optional[float]:
    latency = result.get("latency") or {}
    agent = result.get("agent_latency_ms") or result.get("agent_latency") or {}
    for key in ("context_worker", "context", "watcher", "librarian"):
        if key in latency:
            return float(latency[key])
        if key in agent:
            return float(agent[key])
    return None
