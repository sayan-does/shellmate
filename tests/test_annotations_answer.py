"""B27: the layout of an answer to a `[?question]` typed after a command. Computed once in Python
(like the [STOP] block) so both shells only print it."""

from shellmate.ui.annotations import format_answer_lines, format_no_answer_lines


def _texts(lines):
    return [l["text"] for l in lines]


def test_question_then_answer_with_roles():
    lines = format_answer_lines("why is this dangerous", "It deletes every file under the folder and cannot be undone.", width=80)
    assert lines[0] == {"text": "Q: why is this dangerous", "role": "dim"}
    assert lines[1]["text"].startswith("A: It deletes") and lines[1]["role"] == "answer"
    assert all(l["role"] == "answer" for l in lines[1:])


def test_long_answers_wrap_with_a_hanging_indent_within_the_width():
    answer = "word " * 60
    lines = format_answer_lines("q", answer, width=50)
    assert all(len(t) <= 50 for t in _texts(lines)), _texts(lines)
    assert all(t.startswith("   ") for t in _texts(lines)[2:]), "continuation lines must be indented under the A:"


def test_ascii_only_and_no_confirm_line():
    lines = format_answer_lines("what does – this do", "It lists files — safely ✓", width=80)
    assert all(all(32 <= ord(c) < 127 for c in t) for t in _texts(lines)), _texts(lines)
    assert not any("Press Enter again" in t for t in _texts(lines)), "an answer is not a [STOP]"


def test_empty_answer_gives_nothing():
    assert format_answer_lines("q", "   ", width=80) == []


def test_no_answer_lines_say_what_to_do_in_one_short_block():
    lines = format_no_answer_lines("needs an API key", "sm config key", width=80)
    t = _texts(lines)
    assert len(t) <= 2 and "needs an API key" in t[0] and "sm config key" in " ".join(t)
    assert all(l["role"] in ("warning", "dim") for l in lines)
