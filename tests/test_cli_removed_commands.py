"""`sm init` and friends are not commands any more: they must be rejected cleanly."""

import pytest

import shellmate.cli.main as main_mod
from shellmate.cli.parser import ExitCode, parse_argv


@pytest.mark.parametrize("argv", [["init"], ["init", "--help"], ["init", "--validate"], ["migrate-to-autocomplete"], ["analyze", "ls"]])
def test_parser_rejects_removed_commands(argv):
    parsed = parse_argv(argv)
    assert parsed.exit_code == ExitCode.USAGE_ERROR
    assert "unknown command" in (parsed.error or "")


@pytest.mark.parametrize("argv", [["init", "--help"], ["init", "--validate"]])
def test_cli_main_says_so_in_one_line(monkeypatch, capsys, argv):
    monkeypatch.setattr(main_mod.sys, "argv", ["sm", *argv])
    with pytest.raises(SystemExit) as exc:
        main_mod.main()
    assert exc.value.code == ExitCode.USAGE_ERROR.value
    captured = capsys.readouterr()
    assert "unknown command 'init'" in captured.out + captured.err
