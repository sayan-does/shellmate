"""B18: pressing Enter on a risky command the LOCAL rules do not know (e.g. `rm -rf ./build`).

The Enter handler asks the running daemon, but only for a short, fixed time: an answer that
arrives in time with a [STOP] block gates the command (second Enter confirms); a slow or
missing daemon must never make Enter wait. A fake daemon makes the timing deterministic.
`rm` is stubbed (see install_rm_stub): nothing here can delete anything."""

import json
import socket
import threading
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.flows import install_rm_stub

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")

STOP = [
    {"text": "[STOP] Deletes the build folder and everything in it.", "role": "caution"},
    {"text": "       Why: -rf skips every confirmation.", "role": "dim"},
    {"text": "       Try: rm -ri ./build   (asks before each delete)", "role": "suggestion"},
    {"text": "       Press Enter again only if you are sure.", "role": "caution"},
]


class FakeDaemon:
    """Answers /analyze-partial like the real daemon would; `slow` partials get a 3 s delay."""

    def __init__(self):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.asked = []
        self._stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self._stop:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        try:
            req = json.loads(c.recv(65536).decode("utf-8"))
            partial = req.get("partial", "")
            self.asked.append(partial)
            if "slowcmd" in partial:
                time.sleep(3)
            lines = STOP if "./build" in partial else []
            c.sendall(json.dumps({"status": "ok", "preview_lines": lines}).encode("utf-8"))
        except Exception:
            pass
        finally:
            c.close()

    def close(self):
        self._stop = True
        self.srv.close()


@pytest.fixture
def fake():
    d = FakeDaemon()
    yield d
    d.close()


def _launch(user_env, port, name):
    return T.Terminal.launch(adapter=ADAPTER, env={**user_env, "SM_DAEMON_PORT": str(port)},
                             cwd=str(REPO), name=name, settle=5.0)


def test_a_stop_answer_from_the_daemon_gates_the_command(user_env, fake, tmp_path):
    t = _launch(user_env, fake.port, "j51-stop")
    try:
        ran = tmp_path / "rm-ran.marker"
        install_rm_stub(t, ran)
        t.type("rm -rf ./build", delay=0.02)
        t.press("Enter")
        assert t.wait_for_text("[STOP] Deletes the build folder", timeout=10), t.screen_text()
        time.sleep(1.0)
        assert not ran.exists(), "the command ran on the FIRST Enter"
        t.press("Enter")
        assert t.wait_until(ran.exists, timeout=10), "the second Enter did not run the command"
        assert any("./build" in a for a in fake.asked)
    finally:
        t.close()


def test_a_slow_daemon_never_makes_enter_wait(user_env, fake, tmp_path):
    t = _launch(user_env, fake.port, "j51-slow")
    try:
        marker = tmp_path / "slow.marker"
        t.type(f"Set-Content -Path '{marker}' -Value slowcmd", delay=0.01)
        start = time.time()
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=6), "the command never ran"
        took = time.time() - start
        assert took < 2.5, f"Enter waited {took:.1f}s for a 3 s daemon"
    finally:
        t.close()


def test_a_missing_daemon_is_silent_and_instant(user_env, tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()                                   # nothing listens on this port
    t = _launch(user_env, port, "j51-none")
    try:
        marker = tmp_path / "none.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ok", delay=0.01)
        start = time.time()
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=6)
        assert time.time() - start < 2.5
        assert "[STOP]" not in t.screen_text()
    finally:
        t.close()
