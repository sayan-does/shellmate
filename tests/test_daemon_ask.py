"""B27: the daemon's `/ask` command: a `[?question]` typed after a command gets an answer
laid out for the shell (preview_lines), or one short line saying what is missing."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shellmate.daemon.server import ShellMateDaemon


def _ask(graph_result=None, graph_error=None, message=None):
    daemon = ShellMateDaemon.__new__(ShellMateDaemon)

    async def _run():
        with patch("shellmate.orchestration.analysis_graph.get_analysis_graph") as get_graph:
            graph = MagicMock()
            if graph_error:
                graph.analyze_command = AsyncMock(side_effect=graph_error)
            else:
                graph.analyze_command = AsyncMock(return_value=graph_result)
            get_graph.return_value = graph
            res = await daemon._handle_ask(message or {"ask_command": "rm -rf ./build",
                                                       "queries": ["why is this dangerous"], "width": 80})
            return res, graph

    return asyncio.run(_run())


def test_answer_is_laid_out_and_the_command_is_not_analyzed_with_the_question_in_it():
    res, graph = _ask({"query_responses": {"why is this dangerous": "It deletes the build folder for good."}})
    texts = [l["text"] for l in res["preview_lines"]]
    assert texts[0] == "Q: why is this dangerous" and texts[1].startswith("A: It deletes the build folder")
    args, kwargs = graph.analyze_command.await_args
    assert args[0] == "rm -rf ./build" and kwargs["user_queries"] == ["why is this dangerous"]
    assert res["answered"] is True


def test_no_key_means_one_short_actionable_block_not_a_traceback():
    res, _ = _ask({"query_responses": {}})
    texts = " ".join(l["text"] for l in res["preview_lines"])
    assert "API key" in texts and "sm config key" in texts and res["answered"] is False


def test_an_error_or_timeout_is_a_calm_line():
    res, _ = _ask(graph_error=RuntimeError("boom"))
    texts = " ".join(l["text"] for l in res["preview_lines"])
    assert "boom" not in texts and "try again" in texts.lower() and res["answered"] is False


def test_several_questions_are_all_answered_in_order():
    res, _ = _ask(
        {"query_responses": {"q one": "answer one", "q two": "answer two"}},
        message={"ask_command": "ls", "queries": ["q one", "q two"], "width": 80},
    )
    texts = [l["text"] for l in res["preview_lines"]]
    assert texts.index("Q: q one") < texts.index("Q: q two")
    assert any(t.startswith("A: answer one") for t in texts) and any(t.startswith("A: answer two") for t in texts)
