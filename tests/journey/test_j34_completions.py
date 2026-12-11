"""B19: completions are FULL-LINE replacements that extend what the user typed.

The Tab handlers replace the whole edit buffer with the chosen completion, so a bare
flag like '--force' (for 'git push --f') would wipe the command."""

import pytest

from shellmate.ipc.ps_client import _local_completions

pytestmark = pytest.mark.journey

INPUTS = [
    "git pu", "git ", "git push --f", "git commit --am", "git push -", "git status --v",
    "docker ru", "docker run --r", "docker ", "kubectl ge", "kubectl get --n", "npm ru", "npm ",
    "git push origin --f", "git push --force --a",
]


@pytest.mark.parametrize("typed", INPUTS)
def test_every_completion_extends_what_was_typed(typed):
    for c in _local_completions(typed):
        assert c.startswith(typed), f"{typed!r} -> {c!r} would replace the line with something that drops what you typed"
        assert c != typed


def test_flag_completion_keeps_the_command():
    assert _local_completions("git push --f") == ["git push --force"]
    assert "docker run --rm" in _local_completions("docker run --r")


def test_subcommand_completion_still_works():
    got = _local_completions("git pu")
    assert "git push" in got and "git pull" in got
