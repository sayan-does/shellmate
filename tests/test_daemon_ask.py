"""B27: the daemon's `/ask` command: a `[?question]` typed after a command gets an answer
laid out for the shell (preview_lines), or one short line saying what is missing."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shellmate.daemon.server import ShellMateDaemon


def _ask(graph_result=None, graph_error=None, message=None, providers=("Groq",)):
    daemon = ShellMateDaemon.__new__(ShellMateDaemon)

    async def _run():
        with patch("shellmate.cli.summary.ai_providers", return_value=list(providers)),              patch("shellmate.orchestration.analysis_graph.get_analysis_graph") as get_graph:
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


def test_without_any_provider_key_it_answers_at_once_and_never_calls_the_graph():
    """Found live (iteration 2): with no key the graph waited for providers that cannot answer, so the
    shell hung until the 25 s timeout. The daemon must say what is missing immediately."""
    res, graph = _ask({"query_responses": {"q": "never used"}}, providers=())
    graph.analyze_command.assert_not_awaited()
    texts = " ".join(l["text"] for l in res["preview_lines"])
    assert "API key" in texts and "sm config key" in texts and res["answered"] is False


FALLBACK_TEXT = ("This command is MEDIUM risk because:\n   Workflow broken: Destructive command after sudo su\n"
                 "   Primary reason: AI analysis unavailable: GROQ_API_KEY is invalid or unauthorized (401). Update it with: sm config")


def test_the_fallback_verdict_is_never_presented_as_an_answer_and_a_rejected_key_is_named():
    """Found with a mistyped key: the AI-unavailable fallback text came back as `A: ...`, including
    claims about commands that were never typed. A question needs a real answer or an honest 'no'."""
    res, _ = _ask({"query_responses": {"why is this dangerous": FALLBACK_TEXT}})
    texts = " ".join(l["text"] for l in res["preview_lines"])
    assert res["answered"] is False
    assert "A:" not in texts and "sudo su" not in texts and "MEDIUM risk" not in texts, texts
    assert "key" in texts.lower() and "sm config key" in texts, texts


def test_any_fallback_marked_result_is_not_an_answer_even_without_the_magic_words():
    res, _ = _ask({"provider": "fallback", "query_responses": {"q": "Looks fine to me."}},
                  message={"ask_command": "ls", "queries": ["q"], "width": 80})
    assert res["answered"] is False
    assert "A:" not in " ".join(l["text"] for l in res["preview_lines"])


def test_a_real_answer_still_comes_through_when_the_ai_worked():
    res, _ = _ask({"provider": "groq", "query_responses": {"q": "It lists files and changes nothing."}},
                  message={"ask_command": "ls", "queries": ["q"], "width": 80})
    assert res["answered"] is True
    assert any(l["text"].startswith("A: It lists files") for l in res["preview_lines"])
