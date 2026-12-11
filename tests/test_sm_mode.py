"""CLI surface after UX redesign T1 — SM_MODE intercept guard removed."""

import pytest

from shellmate.cli.parser import ExitCode


def _run_main(monkeypatch, argv, capsys):
    import shellmate.cli.main as main_mod

    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit) as exc:
        main_mod.main()
    captured = capsys.readouterr()
    return exc.value.code, captured.out + captured.err


def test_sm_mode_env_ignored(monkeypatch, capsys):
    """SM_MODE no longer gates CLI; version works regardless."""
    monkeypatch.setenv("SM_MODE", "intercept")
    code, out = _run_main(monkeypatch, ["sm", "--version"], capsys)
    assert code == ExitCode.SUCCESS.value
    assert "ShellMate" in out


def test_sm_mode_invalid_ignored(monkeypatch, capsys):
    monkeypatch.setenv("SM_MODE", "something-else")
    code, out = _run_main(monkeypatch, ["sm", "--version"], capsys)
    assert code == ExitCode.SUCCESS.value
    assert "ShellMate" in out


def test_sm_mode_autocomplete_allows_version(monkeypatch, capsys):
    monkeypatch.setenv("SM_MODE", "autocomplete")
    code, out = _run_main(monkeypatch, ["sm", "--version"], capsys)
    assert code == ExitCode.SUCCESS.value
    assert "ShellMate" in out


def test_sm_mode_default_is_autocomplete(monkeypatch, capsys):
    monkeypatch.delenv("SM_MODE", raising=False)
    code, out = _run_main(monkeypatch, ["sm", "--version"], capsys)
    assert code == ExitCode.SUCCESS.value
    assert "ShellMate" in out


def test_enable_module_imports_and_is_not_shadowed_by_its_function():
    """Regression: `import ...commands.enable` must give the MODULE, with a callable `enable`.

    (Earlier this also asserted the module exposed `click`; the redesigned enable prints with
    rich and no longer uses click, which is an implementation detail, not the regression.)"""
    import importlib

    enable_mod = importlib.import_module("cli.commands.enable")
    assert hasattr(enable_mod, "__file__"), "got the function instead of the module"
    assert callable(enable_mod.enable)
