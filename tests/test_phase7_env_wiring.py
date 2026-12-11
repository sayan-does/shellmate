"""Phase 7: environment badges on autocomplete / skip_context path."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shellmate.cli.parser import _extract_bracket_syntax
from shellmate.orchestration.analysis_graph import env_context_node, supervisor_router


def test_bracket_override_env_extraction():
    cleaned, queries, directives, overrides = _extract_bracket_syntax(
        "git reset --hard [@env=production]"
    )
    assert cleaned == "git reset --hard"
    assert overrides == {"env": "production"}
    assert queries == []
    assert directives == []


def test_supervisor_router_skip_when_no_context():
    assert supervisor_router({"needs_context": False}) == "skip_context"
    assert supervisor_router({"supervisor_fallback": True}) == "skip_context"
    assert supervisor_router({"needs_context": True}) == "context_worker"


def test_env_context_node_applies_overrides():
    async def _run():
        with patch(
            "shellmate.orchestration.analysis_graph._query_environment_agent",
            new=AsyncMock(
                return_value={
                    "type": "production",
                    "time": {"is_business_hours": False, "after_hours": True},
                    "_latency_ms": 2.0,
                }
            ),
        ) as mock_query:
            result = await env_context_node(
                {
                    "overrides": {"env": "production"},
                    "agent_latency": {},
                    "stages": {},
                }
            )
        mock_query.assert_awaited_once_with({"env": "production"})
        return result

    result = asyncio.run(_run())
    assert result["environment_context"]["type"] == "production"
    assert "_latency_ms" not in result["environment_context"]
    assert result["agent_latency"]["environment"] == 2.0


def test_skip_context_graph_routes_to_env_context():
    """Compiled graph must send skip_context through env_context, not straight to risk."""
    from shellmate.orchestration.analysis_graph import AnalysisGraph

    graph = AnalysisGraph()
    compiled = graph.build()
    g = compiled.get_graph()
    assert "env_context" in g.nodes
    env_to_risk = any(
        e.source == "env_context" and e.target == "risk_analyzer" for e in g.edges
    )
    assert env_to_risk, "env_context must edge into risk_analyzer"
    # Supervisor must be able to reach env_context (conditional skip_context path)
    assert any(e.target == "env_context" for e in g.edges), (
        "env_context must be reachable from supervisor skip_context path"
    )


def test_analyze_partial_parses_env_override_into_annotation():
    """Daemon /analyze-partial should surface PROD badge when [@env=production] is typed."""
    from shellmate.daemon.server import ShellMateDaemon

    daemon = ShellMateDaemon()

    async def _run():
        with patch(
            "shellmate.cache.semantic_cache.cache_lookup", return_value=None
        ), patch(
            "shellmate.rules.catastrophic_matcher.match_catastrophic",
            return_value={"matched": False},
        ), patch(
            "shellmate.cache.semantic_cache.cache_store"
        ), patch(
            "shellmate.orchestration.analysis_graph.get_analysis_graph"
        ) as mock_get_graph:
            mock_graph = MagicMock()
            mock_graph.analyze_command = AsyncMock(
                return_value={
                    "risk": "HIGH",
                    "environment_context": {
                        "type": "production",
                        "time": {"is_business_hours": True},
                    },
                    "chain_patterns": {},
                    "consequence_preview": {
                        "what_happens": "Rewrites remote history",
                        "reversible": False,
                        "severity": "warning",
                    },
                    "total_ms": 12,
                }
            )
            mock_get_graph.return_value = mock_graph

            result = await daemon._handle_analyze_partial(
                {"partial": "git push --force [@env=production]"}
            )
            kwargs = mock_graph.analyze_command.await_args.kwargs
            assert kwargs.get("overrides", {}).get("env") == "production"
            assert "[@env" not in (mock_graph.analyze_command.await_args.args[0] or "")
            assert kwargs.get("skip_context") is True
            return result

    result = asyncio.run(_run())
    # Redesign (docs/TUI_REDESIGN.md 4b): the environment is said in words, not as a badge.
    annotation = result.get("annotation", "")
    assert "production" in annotation.lower(), annotation
    assert "[PROD]" not in annotation
    assert annotation.startswith("[STOP]"), annotation
    assert result.get("env_type") == "production"
