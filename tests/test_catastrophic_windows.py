"""B29/B30 (found by the beginner walk): the local rules must protect a WINDOWS user too, and must
not flag the very command ShellMate recommends. No daemon and no network involved."""

import pytest

from shellmate.rules.catastrophic_matcher import match_catastrophic

MUST_STOP = [
    # PowerShell
    r"Remove-Item -Recurse -Force C:\ ",
    r"Remove-Item -Recurse -Force C:\\",
    r"Remove-Item C:\ -Recurse -Force",
    r"Remove-Item -Path C:\ -Recurse -Force",
    r"remove-item -recurse -force c:\*",
    r"ri -Recurse -Force C:\Users",
    r"Remove-Item -Recurse -Force $env:USERPROFILE",
    r"Remove-Item -Recurse -Force $HOME",
    r"Remove-Item -Recurse -Force ~",
    r"Remove-Item -Recurse -Force C:\Windows",
    r"cd .\build; Remove-Item -Recurse -Force C:\ ",
    # cmd.exe
    r"rd /s /q C:\ ",
    r"rmdir /s /q C:\\",
    r"del /s /q C:\*",
    r"del /f /s /q %USERPROFILE%",
    # disks
    r"format C:",
    r"FORMAT d: /q",
    r"Format-Volume -DriveLetter C",
    r"Clear-Disk -Number 0 -RemoveData",
    # Unix wrappers and spellings
    r"sudo rm -rf /",
    r"sudo -E rm -rf /",
    r"rm -r -f /",
    r"rm -Rf /",
    r"rm -rf ~",
    r"rm -rf $HOME",
    r"rm -rf /*",
    r"git push -f origin main",
    r"git push --force origin main",
    r"sudo git push --force",
]

MUST_STAY_QUIET = [
    r"Remove-Item .\build -Recurse",
    r"Remove-Item C:\temp\x -Recurse -Force",
    r"Remove-Item -Recurse -Force .\node_modules",
    r"del C:\temp\a.txt",
    r"rd /s /q .\build",
    r"rmdir C:\temp\old /s",
    r"Get-Volume",
    r"Format-Table",
    r"Format-List -Property Name",
    r"formatter --check .",
    r"git push --force-with-lease",
    r"git push --force-with-lease origin main",
    r"git push origin main",
    r"rm -rf ./build",
    r"rm -r ./cache",
    r"ls -la",
    r"Get-ChildItem C:\ -Recurse",
]


@pytest.mark.parametrize("cmd", MUST_STOP)
def test_catastrophic_commands_are_stopped_locally(cmd):
    res = match_catastrophic(cmd)
    assert res["matched"], f"not stopped: {cmd!r}"
    assert res["message"] and res["why"] and res["try"], res


@pytest.mark.parametrize("cmd", MUST_STAY_QUIET)
def test_ordinary_commands_and_the_safe_alternative_stay_quiet(cmd):
    assert not match_catastrophic(cmd)["matched"], f"false alarm: {cmd!r}"


def test_the_recommended_alternative_is_not_itself_flagged():
    """Every `Try:` that is a runnable command must not be stopped by a rule (found: --force-with-lease)."""
    from shellmate.rules.catastrophic_matcher import load_catastrophic_rules

    for rule in load_catastrophic_rules():
        try_text = (rule.get("try") or "").split("   (")[0].strip()
        if try_text and try_text.split()[0] in ("git", "rm", "chmod", "docker"):
            assert not match_catastrophic(try_text)["matched"], f"rule {rule['id']} recommends {try_text!r}, which it flags itself"


def test_every_rule_text_is_ascii():
    from shellmate.rules.catastrophic_matcher import load_catastrophic_rules

    for rule in load_catastrophic_rules():
        for k in ("message", "why", "try"):
            assert all(32 <= ord(c) < 127 for c in rule.get(k, "")), (rule["id"], k)
