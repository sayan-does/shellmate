"""Reusable user flows for journey tests (so a prompt change is fixed in ONE place)."""

import sys
import time

SM = f'"{sys.executable}" -m shellmate.cli.main'


def interactive_install(t, keys: str = "n", tab: str = "n"):
    """Run `sm install` in terminal `t` as a person would: answer the API-key question
    (`keys`) and the Tab-autocomplete question (`tab`). Asserts both prompts appear."""
    t.paste(f"& {SM} install")
    t.press("Enter")
    assert t.wait_for_text("configure API keys now", timeout=40), t.screen_text()
    t.type(keys)
    t.press("Enter")
    assert t.wait_for_text("accept ShellMate suggestions", timeout=20), t.screen_text()
    t.type(tab)
    t.press("Enter")
    t.wait_for_idle(1.0, timeout=20)
    time.sleep(0.5)


def install_rm_stub(t, marker):
    """Make `rm` harmless in terminal `t` and PROVE it before anything dangerous is typed.

    PowerShell resolves aliases BEFORE functions, so `function rm {...}` does nothing:
    `rm` stays Remove-Item. The ALIAS itself has to be replaced. The stub only writes
    `marker`, so a test can tell whether `rm` ran."""
    t.run_silent(
        f"function global:SMStubRm {{ Set-Content -Path '{marker}' -Value ran }}; "
        "Set-Alias -Name rm -Value SMStubRm -Scope Global -Force -Option AllScope",
        settle=1.5,
    )
    t.run("rm stub-proof", timeout=30)
    assert marker.exists(), "the rm stub is NOT in effect; refusing to type anything dangerous"
    marker.unlink()


def install_buffer_dump(t, path):
    """Bind F12 to write PSReadLine's exact edit buffer to `path` (the rendered picture is
    not trustworthy for edit-line state). Use read_buffer(t, path) afterwards."""
    t.run_silent(
        "Set-PSReadLineKeyHandler -Key F12 -ScriptBlock { $l=$null;$c=$null; "
        "[Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$l,[ref]$c); "
        f"Set-Content -LiteralPath '{path}' -Value $l -NoNewline }}",
        settle=1.0,
    )


def read_buffer(t, path) -> str:
    if path.exists():
        path.unlink()
    t.press("F12")
    t.wait_until(path.exists, timeout=5)
    time.sleep(0.2)
    return path.read_text(encoding="utf-8") if path.exists() else "<no buffer dump>"
