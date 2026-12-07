"""The whole user journey in ONE real PowerShell, printing what each step actually shows.

    python tests/journey/walkthrough.py

Throwaway home (your real config is never touched). `rm` is stubbed and PROVEN harmless
before anything dangerous is typed. The daemon is always stopped at the end. Windows only."""

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests.journey import term as T  # noqa: E402
from tests.journey.conftest import DAEMON_PORT, _port_listening  # noqa: E402
from tests.journey.flows import install_buffer_dump, install_rm_stub, read_buffer  # noqa: E402

SM = f'& "{sys.executable}" -m shellmate.cli.main'
ADAPTER = REPO / "shellmate" / "adapters" / "powershell_adapter.ps1"
STEP = [0]


def show(title, text):
    STEP[0] += 1
    lines = [l.rstrip() for l in text.splitlines() if l.strip()
             and "Write-Host" not in l and "<<DONE" not in l and not l.startswith("PS ")]
    print(f"\n=== {STEP[0]}. {title}")
    print("\n".join("    " + l for l in lines) if lines else "    (nothing)")


def main():
    if not T.available() or not T.find_pwsh():
        sys.exit("needs pywinpty, pyte and pwsh")
    if _port_listening():
        sys.exit(f"port {DAEMON_PORT} is in use (a real ShellMate daemon?); not touching it")

    tmp = Path(tempfile.mkdtemp())
    home = tmp / "home"
    for sub in ("AppData/Roaming", "AppData/Local", "Documents/PowerShell"):
        (home / sub).mkdir(parents=True)
    env = dict(USERPROFILE=str(home), HOME=str(home), APPDATA=str(home / "AppData/Roaming"),
               LOCALAPPDATA=str(home / "AppData/Local"), PYTHONPATH=str(REPO),
               GROQ_API_KEY=None, OPENROUTER_API_KEY=None, XAI_API_KEY=None,
               SM_NONINTERACTIVE=None, SM_SKIP_KEY_CHECK="1")
    t = T.Terminal.launch(env=env, cwd=str(REPO), name="walkthrough", cols=80, rows=30)
    ran = tmp / "rm-ran.marker"
    try:
        show("sm --help", t.run(f"{SM} --help"))
        show("sm status  (before anything)", t.run(f"{SM} status"))

        # sm install, as a person: skip the API key, say yes to Tab
        t.press("Ctrl+L"); time.sleep(0.4)
        t.paste(f"{SM} install"); t.press("Enter")
        assert t.wait_for_text("Add an API key now?", timeout=40)
        t.type("n"); t.press("Enter")
        assert t.wait_for_text("accept ShellMate suggestions", timeout=20)
        t.type("y"); t.press("Enter")
        assert t.wait_for_text("Done.", timeout=20)
        t.wait_for_idle(1.0, timeout=10)
        show("sm install  (answers: no key, Tab yes)", t.screen_text())

        show("sm status  (hook installed, Tab on)", t.run(f"{SM} status"))
        show("sm enable", t.run(f"{SM} enable", timeout=90))
        show("sm status  (running)", t.run(f"{SM} status"))

        # a fresh shell as the profile would load it (the throwaway home has no real $PROFILE)
        profile = next(home.rglob("*profile.ps1"))
        t.run_silent(f". '{profile}'", settle=4.0)
        install_rm_stub(t, ran)
        buf = tmp / "buf.txt"
        install_buffer_dump(t, buf)

        t.press("Ctrl+L"); time.sleep(0.4)
        t.type("Write-Output ('sm-'+'safe-'+(6*7))"); t.press("Enter"); time.sleep(2.5)
        show("a harmless command (should print its result, no warning)", t.screen_text())

        t.press("Ctrl+L"); time.sleep(0.4)
        t.type("rm -rf /"); t.press("Enter")
        t.wait_for_text("[STOP]", timeout=20); t.wait_for_idle(1.0, timeout=5)
        show("rm -rf /   first Enter (stub rm must NOT have run: ran=%s)" % ran.exists(), t.screen_text())
        assert not ran.exists(), "rm ran on the first Enter"
        t.press("Enter"); time.sleep(3)
        print(f"    second Enter let it through to the stub: {ran.exists()}")
        ran.unlink(missing_ok=True)

        t.press("Ctrl+L"); time.sleep(0.4)
        t.type("git push --f", delay=0.03); t.press("Tab"); t.wait_for_idle(1.5, timeout=10)
        t.press("Tab"); t.wait_for_text("[STOP]", timeout=25); t.wait_for_idle(1.0, timeout=5)
        show("Tab on:  git push --f  + Tab Tab", t.screen_text())
        print(f"    edit buffer now: {read_buffer(t, buf)!r}")
        t.press("Esc"); time.sleep(0.4); t.press("Ctrl+C")

        show("sm config set tab off", t.run(f"{SM} config set tab off"))
        t.press("Ctrl+L"); time.sleep(0.4)
        t.type("git pu", delay=0.03); t.press("Tab"); t.press("Tab"); time.sleep(3)
        print(f"    Tab off, 'git pu' + Tab Tab -> buffer {read_buffer(t, buf)!r} (must be unchanged)")
        t.press("Esc"); time.sleep(0.4); t.press("Ctrl+C")

        # a bare `sm config` on a keyboard with no key offers to add one; decline it
        t.press("Ctrl+L"); time.sleep(0.4)
        t.paste(f"{SM} config"); t.press("Enter")
        assert t.wait_for_text("Add an API key now?", timeout=40)
        t.type("n"); t.press("Enter"); t.wait_for_idle(1.0, timeout=10)
        show("sm config  (answered: not now)", t.screen_text())
        show("sm disable", t.run(f"{SM} disable"))
        show("sm uninstall", t.run(f"{SM} uninstall"))
        show("sm status  (after uninstall)", t.run(f"{SM} status"))
        show("sm frobnicate  (an error)", t.run(f"{SM} frobnicate"))
    finally:
        t.close()
        subprocess.run([sys.executable, "-m", "shellmate.cli.main", "disable"],
                       env={**os.environ, **{k: v for k, v in env.items() if v}}, capture_output=True, timeout=60)
        import psutil
        for p in psutil.process_iter(["name"]):
            try:
                if "python" in (p.info["name"] or "").lower() and p.environ().get("USERPROFILE") == str(home):
                    p.kill()
            except Exception:
                pass
    print("\nwalkthrough finished; daemon port free:", not _port_listening())


if __name__ == "__main__":
    main()
