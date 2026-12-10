"""T7: the beginner walk. NOT a test: it records what a brand-new user SEES, screen by screen,
on a fresh install (freshly built wheel, new venv, empty HOME with a space in the name, minimal PATH),
with real keystrokes in a real PowerShell. `git` and `rm` are stubbed (a stub prints a line when it
would have run), so nothing destructive can happen.

    python tests/journey/beginner_walk.py [out.txt]

Read the transcript as a beginner would: unclear wording, jargon, silent waits, dead ends."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.journey import term as T                                    # noqa: E402
from tests.journey.test_j60_clean_room import _clean_env, _venv, BIN   # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "ralph" / "E2E_WALK.txt"
LOG = []


def say(text=""):
    LOG.append(text)
    print(text, flush=True)


_PREV = {}


def snap(t, title, wait=2.5):
    """Print what is NEW on the screen since the previous snapshot of this terminal."""
    import difflib

    t.wait_for_idle(1.0, timeout=30)
    time.sleep(wait)
    lines = [l.rstrip() for l in t.lines()]
    while lines and not lines[-1]:
        lines.pop()
    lines = [l for l in lines if l.strip()]
    prev = _PREV.get(id(t), [])
    new = []
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(a=prev, b=lines, autojunk=False).get_opcodes():
        if op in ("insert", "replace"):
            new += lines[b0:b1]
    _PREV[id(t)] = lines
    say("")
    say(f"----- {title} -----")
    say(chr(10).join(new) if new else "(nothing new on screen)")


def key(t, text, *, enter=True, delay=0.03):
    t.type(text, delay=delay)
    if enter:
        t.press("Enter")


def main():
    work = Path(tempfile.mkdtemp(prefix="sm-walk-"))
    say("BEGINNER WALK (fresh install, real keystrokes)")
    say("1. building the package and a brand-new virtual environment ...")
    out = work / "dist"
    assert subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out), str(REPO)], capture_output=True).returncode == 0
    wheel = next(out.glob("*.whl"))
    _venv(work / "venv", wheel)
    home, env = _clean_env(work, [work / "venv" / BIN])
    env.pop("SHELL", None)
    marker_git = Path(env["TEMP"]) / "git-ran.txt"
    marker_rm = Path(env["TEMP"]) / "rm-ran.txt"

    # ---- window 1: install -------------------------------------------------------------------
    t = T.Terminal.launch(env=env, cwd=str(home), name="walk-1", settle=4.0)
    try:
        key(t, "sm --help"); snap(t, "sm --help")
        key(t, "sm install")
        assert t.wait_for_text("Add an API key now?", timeout=60)
        snap(t, "sm install: first question", wait=0.5)
        t.press("Enter")                                  # a beginner just presses Enter
        assert t.wait_for_text("accept ShellMate suggestions", timeout=30)
        snap(t, "sm install: second question (Enter = default)", wait=0.5)
        t.press("Enter")
        snap(t, "sm install: done")
    finally:
        t.close()

    # ---- window 2: a NEW window, as the message says -----------------------------------------
    t = T.Terminal.launch(env=env, cwd=str(home), name="walk-2", load_profile=True, settle=7.0)
    try:
        snap(t, "new PowerShell window opens (profile loads ShellMate)", wait=3)
        key(t, "sm enable"); snap(t, "sm enable", wait=4)
        key(t, "sm status"); snap(t, "sm status", wait=2)

        # make `git` and `rm` harmless; a stub says so when the command would have run
        key(t, f"function global:git {{ 'STUB: git would have run now' | Add-Content '{marker_git}'; Write-Output ('[stub] git ' + ($args -join ' ') + ' would run now') }}")
        key(t, f"function global:SMStubRm {{ Set-Content '{marker_rm}' ran; Write-Output '[stub] rm would run now' }}; Set-Alias rm SMStubRm -Scope Global -Force -Option AllScope")
        time.sleep(1.5)
        t.press("Ctrl+L") if False else None

        key(t, "Get-Date -Format yyyy"); snap(t, "a safe command (Get-Date): ShellMate should be silent")
        key(t, "git status"); snap(t, "git status (safe)")

        key(t, "rm -rf /"); snap(t, "rm -rf /   (first Enter)")
        t.press("Enter"); snap(t, "rm -rf /   (second Enter = I am sure)")

        key(t, "git push --force origin main"); snap(t, "git push --force origin main  (first Enter)")
        t.press("Ctrl+C"); snap(t, "... I changed my mind: Ctrl+C", wait=1)

        key(t, "git reset --hard"); snap(t, "git reset --hard (first Enter)")
        t.press("Ctrl+C")

        key(t, "rm -rf ./build"); snap(t, "rm -rf ./build  (risky but not on the local list; no AI key)")
        t.press("Ctrl+C")

        key(t, "Remove-Item -Recurse -Force C:\\Temp\\nothing-here", enter=False)
        snap(t, "typing a PowerShell delete (not pressing Enter yet)", wait=1)
        t.press("Ctrl+C")

        t.type("git pu", delay=0.08); snap(t, "typing `git pu` (ghost text?)", wait=2)
        t.press("Tab"); snap(t, "Tab with the setting OFF (default)", wait=2)
        t.press("Ctrl+C")

        key(t, "sm config set tab on"); snap(t, "sm config set tab on", wait=2)
        t.type("git pu", delay=0.08); time.sleep(1.5)
        t.press("Tab"); snap(t, "Tab with the setting ON (one press accepts?)", wait=3)
        t.press("Ctrl+C")

        key(t, "rm -rf ./build [?why is this dangerous]"); snap(t, "a question without an API key", wait=4)
        t.press("Ctrl+C")
        key(t, "git status [?what does this do]"); snap(t, "another question (safe command)", wait=4)
        t.press("Ctrl+C")

        key(t, "sm config"); snap(t, "sm config", wait=2)
        key(t, "sm disable"); snap(t, "sm disable", wait=3)
        key(t, "rm -rf /"); snap(t, "rm -rf / with ShellMate STOPPED (local rules still protect?)", wait=3)
        t.press("Ctrl+C")
        key(t, "sm nonsense"); snap(t, "a typo: sm nonsense", wait=2)
    finally:
        t.close()

    t = T.Terminal.launch(env=env, cwd=str(home), name="walk-3", settle=4.0)
    try:
        key(t, "sm uninstall"); snap(t, "sm uninstall", wait=3)
        key(t, "sm install"); t.wait_for_text("Add an API key now?", timeout=60)
        t.press("Enter"); t.wait_for_text("accept ShellMate suggestions", timeout=30); t.press("Enter")
        snap(t, "sm install again after uninstall", wait=3)
    finally:
        t.close()

    say("\nSTUBS THAT RAN (a stub only runs when the command was NOT stopped, or was confirmed):")
    say(f"  git stub ran: {marker_git.exists()}   rm stub ran: {marker_rm.exists()}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(LOG), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
