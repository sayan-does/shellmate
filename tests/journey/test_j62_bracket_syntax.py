"""B27: `[?question]`, `[!directive]`, `[@key=value]` typed after a command (the README promises
them). A question is ANSWERED and the command is NOT run (it goes back into the buffer without the
brackets); directives/overrides are stripped and the command runs. A fake daemon keeps it
deterministic; the live answer is tested in test_j52_live_ai."""

import json
import socket
import threading
import time
from pathlib import Path

import pytest

from tests.journey import term as T
from tests.journey.flows import install_buffer_dump, read_buffer

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]

REPO = Path(__file__).resolve().parents[2]
ADAPTER = str(REPO / "shellmate" / "adapters" / "powershell_adapter.ps1")


class FakeDaemon:
    def __init__(self):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.requests = []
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
            self.requests.append(req)
            if req.get("command") == "/ask":
                q = req["queries"][0]
                lines = [{"text": f"Q: {q}", "role": "dim"},
                         {"text": "A: It deletes the build folder and cannot be undone.", "role": "answer"}]
                c.sendall(json.dumps({"status": "ok", "answered": True, "preview_lines": lines}).encode("utf-8"))
            else:
                c.sendall(json.dumps({"status": "ok", "preview_lines": []}).encode("utf-8"))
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


@pytest.fixture
def user_env(user_env):  # noqa: F811
    user_env.pop("SHELL", None)
    return user_env


def _launch(env, port, name, tmp_path):
    t = T.Terminal.launch(adapter=ADAPTER, env={**env, "SM_DAEMON_PORT": str(port)}, cwd=str(REPO), name=name, settle=5.0)
    t.buf = tmp_path / "buffer.txt"
    install_buffer_dump(t, t.buf)
    return t


def test_a_question_is_answered_and_the_command_is_not_run(user_env, fake, tmp_path):
    t = _launch(user_env, fake.port, "j62-q", tmp_path)
    try:
        marker = tmp_path / "ran.marker"
        cmd = f"Set-Content -Path '{marker}' -Value ran"
        t.type(f"{cmd} [?why is this dangerous]", delay=0.01)
        t.press("Enter")
        assert t.wait_for_text("A: It deletes the build folder", timeout=15), t.screen_text()
        assert "Q: why is this dangerous" in t.screen_text()
        time.sleep(1.0)
        assert not marker.exists(), "a question must not run the command"
        # the command is back in the buffer WITHOUT the brackets, ready to run when the user decides
        assert read_buffer(t, t.buf) == cmd
        assert fake.requests and fake.requests[-1]["command"] == "/ask"
        assert fake.requests[-1]["queries"] == ["why is this dangerous"]
        assert fake.requests[-1]["ask_command"] == cmd
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=10), "the cleaned command did not run on the next Enter"
    finally:
        t.close()


@pytest.mark.parametrize("suffix", ["[!force]", "[@env=production]", "[!force] [@env=staging]"])
def test_directives_and_overrides_are_stripped_and_the_command_runs(user_env, fake, tmp_path, suffix):
    t = _launch(user_env, fake.port, "j62-d", tmp_path)
    try:
        marker = tmp_path / "ran.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ran {suffix}", delay=0.01)
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=15), t.screen_text()
        assert not any(r.get("command") == "/ask" for r in fake.requests)
    finally:
        t.close()


def test_an_override_still_reaches_the_daemon_so_the_analysis_can_honor_it(user_env, fake, tmp_path):
    """The shell strips the brackets from what RUNS, but the daemon is the one that honors
    `[@env=production]`, so the analysis request must still carry it."""
    t = _launch(user_env, fake.port, "j62-o", tmp_path)
    try:
        marker = tmp_path / "ran.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ran [@env=production]", delay=0.01)
        t.press("Enter")
        assert t.wait_until(marker.exists, timeout=15), t.screen_text()
        partials = [r.get("partial", "") for r in fake.requests if r.get("command") == "/analyze-partial"]
        assert any("[@env=production]" in p for p in partials), partials
    finally:
        t.close()


def test_a_glob_in_the_middle_of_a_command_is_left_alone(user_env, fake, tmp_path):
    t = _launch(user_env, fake.port, "j62-g", tmp_path)
    try:
        t.type("Write-Output [!a]xyz [?]", delay=0.01)      # trailing `[?]` has no question: nothing to ask
        t.press("Enter")
        time.sleep(2.0)
        out = t.screen_text()
        assert "[!a]xyz" in out, out
        assert not any(r.get("command") == "/ask" for r in fake.requests)
    finally:
        t.close()


def test_without_a_running_daemon_a_question_says_how_to_start_it(user_env, tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()                                         # nothing listens here
    t = _launch(user_env, port, "j62-none", tmp_path)
    try:
        marker = tmp_path / "ran.marker"
        t.type(f"Set-Content -Path '{marker}' -Value ran [?what does this do]", delay=0.01)
        t.press("Enter")
        assert t.wait_for_text("sm enable", timeout=15), t.screen_text()
        time.sleep(0.8)
        assert not marker.exists()
    finally:
        t.close()
