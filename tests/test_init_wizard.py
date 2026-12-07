"""Init wizard unit tests — module API retained; public CLI surface removed (UX T1)."""

import os
from pathlib import Path

import pytest

import shellmate
import shellmate.cli.commands.init as init_mod
from shellmate.cli.parser import parse_argv, Action, ExitCode


def test_init_help_option_in_click_command():
    params = {p.name for p in init_mod.init.params}
    assert "skip_keys" in params
    assert "skip_blesh" in params
    assert "validate_only" in params
    assert "install_hooks" in params


def test_parser_rejects_init_subcommand():
    parsed = parse_argv(["init", "--validate"])
    assert parsed.exit_code == ExitCode.USAGE_ERROR
    assert "unknown command 'init'" in (parsed.error or "")
    assert not hasattr(Action, "INIT")


def test_parser_rejects_init_help():
    parsed = parse_argv(["init", "--help"])
    assert parsed.exit_code == ExitCode.USAGE_ERROR
    assert "unknown command 'init'" in (parsed.error or "")


def test_check_blesh_installed_false_when_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(
        init_mod.os.path,
        "expanduser",
        lambda p: str(tmp_path / p.replace("~/", "").replace("~\\", "").lstrip("~")),
    )
    assert init_mod._check_blesh_installed() is False


def test_install_powershell_hook_writes_profile(monkeypatch, tmp_path):
    docs = tmp_path / "Documents" / "PowerShell"
    docs.mkdir(parents=True)
    profile = docs / "Microsoft.PowerShell_profile.ps1"

    monkeypatch.setattr(init_mod, "_get_sm_path", lambda: os.path.dirname(shellmate.__file__))
    monkeypatch.setattr(
        init_mod,
        "_powershell_profile_paths",
        lambda: [str(profile), str(tmp_path / "Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1")],
    )

    assert init_mod._install_powershell_hook() is True
    text = profile.read_text(encoding="utf-8")
    assert "ShellMate Autocomplete Integration" in text
    assert "powershell_adapter.ps1" in text

    # Idempotent second run
    assert init_mod._install_powershell_hook() is True
    assert text.count("ShellMate Autocomplete") == profile.read_text(encoding="utf-8").count(
        "ShellMate Autocomplete"
    )


def test_install_bashrc_hook_writes_snippet(monkeypatch, tmp_path):
    home = tmp_path
    blesh = home / ".local" / "share" / "blesh"
    blesh.mkdir(parents=True)
    (blesh / "ble.sh").write_text("# ble", encoding="utf-8")
    bashrc = home / ".bashrc"
    bashrc.write_text("# existing\n", encoding="utf-8")

    monkeypatch.setattr(init_mod.os.path, "expanduser", lambda p: str(home / p.lstrip("~/").lstrip("~")))
    # expanduser("~") and expanduser("~/.bashrc") etc.
    def _expand(p: str) -> str:
        if p == "~":
            return str(home)
        if p.startswith("~/"):
            return str(home / p[2:])
        if p.startswith("~"):
            return str(home / p[1:].lstrip("/\\"))
        return p

    monkeypatch.setattr(init_mod.os.path, "expanduser", _expand)
    monkeypatch.setattr(init_mod, "_get_sm_path", lambda: os.path.dirname(shellmate.__file__))

    assert init_mod._install_autocomplete_hook() is True
    content = bashrc.read_text(encoding="utf-8")
    assert "ShellMate Autocomplete Integration" in content
    assert "ble_adapter.sh" in content


def test_validate_setup_reports_adapter(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(init_mod, "_is_windows_target", lambda: True)
    monkeypatch.setattr(init_mod, "_profile_integration_ok", lambda: True)
    monkeypatch.setattr(init_mod, "_adapter_exists", lambda: True)
    monkeypatch.setattr(init_mod, "load_env", lambda: {"GROQ_API_KEY": "x"})

    assert init_mod._validate_setup() is True
    out = capsys.readouterr().out
    assert "All checks passed" in out or "[OK]" in out


def test_validate_only_callback_skips_wizard(monkeypatch):
    called = {"validate": 0, "keys": 0}

    monkeypatch.setattr(init_mod, "_validate_setup", lambda: called.__setitem__("validate", called["validate"] + 1) or True)
    monkeypatch.setattr(init_mod, "_setup_api_keys", lambda: called.__setitem__("keys", called["keys"] + 1))

    init_mod.init.callback(
        skip_keys=True, skip_blesh=True, install_hooks=False, validate_only=True
    )
    assert called["validate"] == 1
    assert called["keys"] == 0


def test_install_hooks_flag_installs_on_windows_smoke(monkeypatch):
    calls = {"ps": 0}

    monkeypatch.setattr(init_mod, "_is_windows_target", lambda: True)
    monkeypatch.setattr(
        init_mod,
        "_install_powershell_hook",
        lambda: calls.__setitem__("ps", calls["ps"] + 1) or True,
    )
    monkeypatch.setattr(init_mod, "_validate_setup", lambda: True)
    monkeypatch.setattr(init_mod, "_echo", lambda *a, **k: None)

    init_mod.init.callback(
        skip_keys=True, skip_blesh=True, install_hooks=True, validate_only=False
    )
    assert calls["ps"] == 1


def test_cli_main_init_unknown(monkeypatch, capsys):
    """sm init is no longer a public CLI command."""
    import shellmate.cli.main as main_mod

    monkeypatch.setattr(main_mod.sys, "argv", ["sm", "init", "--help"])

    with pytest.raises(SystemExit) as exc:
        main_mod.main()
    assert exc.value.code == ExitCode.USAGE_ERROR.value
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert "unknown command 'init'" in out


def test_cli_main_init_validate_unknown(monkeypatch, capsys):
    import shellmate.cli.main as main_mod

    monkeypatch.setattr(main_mod.sys, "argv", ["sm", "init", "--validate"])

    with pytest.raises(SystemExit) as exc:
        main_mod.main()
    assert exc.value.code == ExitCode.USAGE_ERROR.value
    captured = capsys.readouterr()
    assert "unknown command 'init'" in captured.out + captured.err
