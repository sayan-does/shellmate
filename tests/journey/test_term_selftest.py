"""Self-test for the terminal driver. If these fail, no journey test can be trusted."""

import pytest

from tests.journey import term as T

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not T.available() or not T.find_pwsh(), reason="needs pywinpty, pyte and pwsh"),
]


@pytest.fixture
def pw():
    t = T.Terminal.launch(name="selftest")
    try:
        yield t
    finally:
        t.close()


def test_type_echo_enter(pw):
    pw.type("Write-Output 'sm-selftest-ok'")
    pw.press("Enter")
    pw.expect_text("sm-selftest-ok", timeout=10)


def test_typed_text_appears_before_enter(pw):
    pw.type("hello-world")
    assert pw.wait_for_text("hello-world", 5)
    pw.press("Ctrl+C")


def test_ansi_color_is_resolved_by_screen_emulator(pw):
    pw.paste("[Console]::Write([char]27 + '[91mRED' + 'TEXT' + [char]27 + '[0m')")
    pw.press("Enter")
    pw.expect_text("REDTEXT", timeout=10)
    st = pw.style_of("REDTEXT")
    assert st and st["fg"] in ("brightred", "red", "ff5555", "e06c75", "ff0000"), st
    assert not pw.has_stray_escape()


def test_screenshot_writes_txt_and_html_and_redacts_secrets(pw):
    pw.paste("Write-Output 'key=gsk_ABCDEFGH12345678'")
    pw.press("Enter")
    pw.expect_text("key=", timeout=10)
    txt = pw.screenshot("redact")
    assert txt.exists() and txt.with_suffix(".html").exists()
    body = txt.read_text(encoding="utf-8")
    assert "gsk_ABCDEFGH12345678" not in body and "[REDACTED]" in body


def test_expect_text_failure_reports_screen(pw):
    with pytest.raises(T.TerminalError) as e:
        pw.expect_text("this-never-appears", timeout=1)
    assert "Screen:" in str(e.value)


def test_close_leaves_no_orphan_shell():
    t = T.Terminal.launch(name="selftest-close")
    pid = t.pid
    t.close()
    import subprocess, time
    time.sleep(1)
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    assert str(pid) not in out
