"""Playwright-style driver for a real terminal (ConPTY + pyte).

Runs a real interactive shell inside a Windows pseudo-console, sends real
keystrokes, and mirrors the VT output into a pyte screen so tests assert on the
*rendered* screen (ghost text, colours, annotations drawn below the prompt).

    term = Terminal.launch(adapter=ADAPTER_PATH, env=iso_env)
    term.type("git pu")
    term.press("Tab")
    term.wait_for_text("git push", timeout=10)
    term.screenshot("tab-accept")
    term.close()

Layer 1 of the journey harness (headless). See RALPH_PROMPT.md Phase 2a.
"""

from __future__ import annotations

import html
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, Optional

ARTIFACT_ROOT = Path(__file__).parent / "artifacts"

KEYS = {
    "Enter": "\r",
    "Tab": "\t",
    "Esc": "\x1b",
    "Escape": "\x1b",
    "Backspace": "\x7f",
    "Up": "\x1b[A",
    "Down": "\x1b[B",
    "Right": "\x1b[C",
    "Left": "\x1b[D",
    "Home": "\x1b[H",
    "End": "\x1b[F",
    "Delete": "\x1b[3~",
    "Ctrl+C": "\x03",
    "Ctrl+D": "\x04",
    "Ctrl+L": "\x0c",
    "Ctrl+A": "\x01",
    "Ctrl+E": "\x05",
    "Ctrl+U": "\x15",
    "Ctrl+Space": "\x00",
    "Shift+Tab": "\x1b[Z",
    "F12": "\x1b[24~",
}

# Secrets are blanked out of every saved screenshot.
_SECRET_RE = re.compile(r"(gsk_|sk-or-|xai-|sk-)[A-Za-z0-9_\-]{8,}")


def available() -> bool:
    try:
        import pyte  # noqa: F401
        import winpty  # noqa: F401
    except Exception:
        return False
    return True


def find_pwsh() -> Optional[str]:
    import shutil

    return shutil.which("pwsh")


class TerminalError(AssertionError):
    pass


class Terminal:
    """A live interactive shell with a rendered-screen mirror."""

    def __init__(self, proc, cols: int, rows: int, name: str = "term"):
        import pyte

        self._proc = proc
        self.cols, self.rows = cols, rows
        self.name = name
        self._screen = pyte.Screen(cols, rows)
        self._stream = pyte.Stream(self._screen)
        self._lock = threading.Lock()
        self._alive = True
        self._last_output = time.monotonic()
        self._shot_n = 0
        self.pid = getattr(proc, "pid", None)
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()

    # ------------------------------------------------------------------ launch
    @classmethod
    def launch(
        cls,
        shell: str = "pwsh",
        *,
        adapter: Optional[str] = None,
        env: Optional[dict] = None,
        cwd: Optional[str] = None,
        cols: int = 120,
        rows: int = 40,
        name: str = "term",
        settle: float = 3.0,
        load_profile: bool = False,
        argv: Optional[list] = None,
    ) -> "Terminal":
        """Start `shell` in a ConPTY. If `adapter` is given, dot-source it the
        way a user's $PROFILE does (after PSReadLine is live)."""
        from winpty import PtyProcess

        if shell != "pwsh" and not argv:
            raise NotImplementedError(
                f"shell={shell!r}: only pwsh runs live on Windows; bash/zsh/ble.sh "
                "adapters are covered by static tests (Linux-only live checks)."
            )
        exe = find_pwsh() if not argv else argv[0]
        if not exe:
            raise TerminalError("pwsh not found on PATH")

        full_env = dict(os.environ)
        # A tester's own provider keys must never leak into a fresh-user terminal; a test that
        # needs one passes it explicitly in `env`.
        for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY"):
            full_env.pop(k, None)
        for k, v in (env or {}).items():
            if v is None:
                full_env.pop(k, None)  # None = unset (e.g. SHELL leaking from Git Bash)
            else:
                full_env[k] = v
        full_env.pop("SHELL", None)  # a PowerShell user has no $SHELL
        # -NoProfile: the test, not the user's profile, decides what loads.
        proc = PtyProcess.spawn(
            list(argv) if argv else [exe] + ([] if load_profile else ["-NoProfile"]) + ["-NoLogo", "-NoExit"],
            dimensions=(rows, cols),
            cwd=cwd,
            env=full_env,
        )
        term = cls(proc, cols, rows, name=name)
        if argv:
            return term          # a non-PowerShell shell: the caller waits for its own prompt
        if not term.wait_for_text("PS ", timeout=20):
            time.sleep(1.0)
        if adapter:
            term.run_silent(f". '{adapter}'", settle=settle)
        return term

    # ------------------------------------------------------------------- pump
    def _pump(self):
        while self._alive:
            try:
                data = self._proc.read(4096)
            except EOFError:
                break
            except Exception:
                break
            if not data:
                time.sleep(0.01)
                continue
            with self._lock:
                self._stream.feed(data)
                self._last_output = time.monotonic()

    # ------------------------------------------------------------------ input
    def type(self, text: str, delay: float = 0.02):
        """Type like a person: one character at a time with a small delay."""
        for ch in text:
            self._proc.write(ch)
            if delay:
                time.sleep(delay)

    def paste(self, text: str):
        self._proc.write(text)

    def press(self, *keys: str, delay: float = 0.15):
        """press("Tab"), press("Ctrl+C"), press("Right", "Right")."""
        for k in keys:
            seq = KEYS.get(k)
            if seq is None:
                if len(k) == 1:
                    seq = k
                else:
                    raise TerminalError(f"unknown key {k!r}; known: {sorted(KEYS)}")
            self._proc.write(seq)
            time.sleep(delay)

    def run_silent(self, command: str, settle: float = 1.0):
        """Run a command line and wait for it to settle (setup, not under test)."""
        self.paste(command)
        time.sleep(0.2)
        self.press("Enter")
        time.sleep(settle)
        self.wait_for_idle(0.4, timeout=15)

    _run_n = 0

    def run(self, command: str, timeout: float = 60.0) -> str:
        """Run a command line and return the screen once it has FINISHED.

        Waits for a sentinel printed after the command, so slow-starting commands
        are not mistaken for 'no output yet' (quiet-time waits are unreliable)."""
        Terminal._run_n += 1
        token = f"DONE{Terminal._run_n}"
        self.press("Ctrl+L")
        time.sleep(0.3)
        # the echoed command line contains "'<<'+'DONE1'+'>>'", never the literal "<<DONE1>>"
        self.paste(f"{command}; Write-Host ('<<'+'{token}'+'>>')")
        self.press("Enter")
        if not self.wait_for_text(f"<<{token}>>", timeout):
            self.screenshot("FAILED-run-timeout")
            raise TerminalError(f"command did not finish in {timeout}s: {command}\n" + self.redacted_text())
        self.wait_for_idle(0.3, timeout=5)
        return self.screen_text()

    def clear_line(self):
        self.press("Esc")

    # -------------------------------------------------------------- inspection
    def screen_text(self) -> str:
        with self._lock:
            return "\n".join(line.rstrip() for line in self._screen.display)

    def lines(self) -> list:
        return self.screen_text().split("\n")

    def line(self, n: int) -> str:
        return self.lines()[n]

    def cursor(self) -> tuple:
        with self._lock:
            return (self._screen.cursor.y, self._screen.cursor.x)

    def find(self, needle: str) -> Optional[tuple]:
        """(row, col) of the first occurrence of needle on screen."""
        for r, ln in enumerate(self.lines()):
            c = ln.find(needle)
            if c >= 0:
                return (r, c)
        return None

    def cell_style(self, row: int, col: int) -> dict:
        """Colour/attributes of one rendered cell: {char, fg, bg, bold, ...}."""
        with self._lock:
            ch = self._screen.buffer[row][col]
            return {
                "char": ch.data,
                "fg": ch.fg,
                "bg": ch.bg,
                "bold": ch.bold,
                "italics": ch.italics,
                "reverse": ch.reverse,
            }

    def find_last(self, needle: str) -> Optional[tuple]:
        """(row, col) of the LAST occurrence (output, not the echoed command line)."""
        for r in range(len(self.lines()) - 1, -1, -1):
            c = self.lines()[r].rfind(needle)
            if c >= 0:
                return (r, c)
        return None

    def style_of(self, needle: str) -> Optional[dict]:
        """Style of the first character of the last `needle` on screen.

        Waits for the screen to go quiet first so a mid-redraw read can't race."""
        self.wait_for_idle(0.3, timeout=5)
        pos = self.find_last(needle)
        return self.cell_style(*pos) if pos else None

    # ---------------------------------------------------------------- waiting
    def wait_for_text(self, needle: str, timeout: float = 5.0) -> bool:
        return self.wait_until(lambda: needle in self.screen_text(), timeout)

    def wait_until(self, predicate: Callable[[], bool], timeout: float = 5.0, every: float = 0.05) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(every)
        return predicate()

    def wait_for_idle(self, quiet: float = 0.5, timeout: float = 10.0) -> bool:
        """True once no output arrived for `quiet` seconds."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if time.monotonic() - self._last_output >= quiet:
                return True
            time.sleep(0.05)
        return False

    def expect_text(self, needle: str, timeout: float = 5.0):
        """Assert needle appears; on failure the message carries the screen."""
        if not self.wait_for_text(needle, timeout):
            self.screenshot("FAILED-expect_text")
            raise TerminalError(
                f"expected {needle!r} on screen within {timeout}s. Screen:\n"
                + self.redacted_text()
            )

    def expect_no_text(self, needle: str, settle: float = 1.0):
        time.sleep(settle)
        if needle in self.screen_text():
            self.screenshot("FAILED-expect_no_text")
            raise TerminalError(
                f"did not expect {needle!r} on screen. Screen:\n" + self.redacted_text()
            )

    def has_stray_escape(self) -> bool:
        return "\x1b" in self.screen_text()

    # ------------------------------------------------------------- screenshots
    def redacted_text(self) -> str:
        return _SECRET_RE.sub("[REDACTED]", self.screen_text())

    def screenshot(self, label: str = "shot", test: Optional[str] = None) -> Path:
        """Save the rendered screen as .txt and coloured .html. Secrets redacted."""
        self._shot_n += 1
        d = ARTIFACT_ROOT / (test or self.name)
        d.mkdir(parents=True, exist_ok=True)
        stem = f"{self._shot_n:02d}-{re.sub(r'[^A-Za-z0-9_-]+', '_', label)}"
        (d / f"{stem}.txt").write_text(self.redacted_text(), encoding="utf-8")
        (d / f"{stem}.html").write_text(self._to_html(), encoding="utf-8")
        return d / f"{stem}.txt"

    _COLORS = {
        "black": "#1e1e1e", "red": "#e06c75", "green": "#98c379", "brown": "#e5c07b",
        "blue": "#61afef", "magenta": "#c678dd", "cyan": "#56b6c2", "white": "#dcdfe4",
        "brightblack": "#7f848e", "brightred": "#ff7b86", "brightgreen": "#b5e890",
        "brightbrown": "#ffd68a", "brightblue": "#7ec0ff", "brightmagenta": "#e39bff",
        "brightcyan": "#7fd6e0", "brightwhite": "#ffffff",
    }

    def _css(self, c: str) -> Optional[str]:
        if c == "default":
            return None
        if c in self._COLORS:
            return self._COLORS[c]
        if re.fullmatch(r"[0-9a-fA-F]{6}", c):
            return "#" + c
        return None

    def _to_html(self) -> str:
        rows = []
        with self._lock:
            for y in range(self.rows):
                spans = []
                for x in range(self.cols):
                    ch = self._screen.buffer[y][x]
                    st = []
                    fg, bg = self._css(ch.fg), self._css(ch.bg)
                    if fg:
                        st.append(f"color:{fg}")
                    if bg:
                        st.append(f"background:{bg}")
                    if ch.bold:
                        st.append("font-weight:bold")
                    spans.append(f'<span style="{";".join(st)}">{html.escape(ch.data)}</span>')
                rows.append("".join(spans).rstrip())
        body = _SECRET_RE.sub("[REDACTED]", "\n".join(rows))
        return (
            "<!doctype html><meta charset=utf-8><title>terminal</title>"
            "<body style='background:#1e1e1e;color:#dcdfe4;margin:12px'>"
            f"<pre style='font:14px Consolas,monospace'>{body}</pre>"
        )

    # --------------------------------------------------------------- lifecycle
    def child_pids(self) -> list:
        """PIDs of processes descended from the shell (python daemons etc.)."""
        if not self.pid:
            return []
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"Get-CimInstance Win32_Process -Filter \"ParentProcessId={self.pid}\" "
                 "| Select-Object -ExpandProperty ProcessId"],
                capture_output=True, text=True, timeout=10,
            ).stdout.split()
            return [int(x) for x in out if x.isdigit()]
        except Exception:
            return []

    def close(self):
        """Kill the shell and its whole process tree; no orphans left behind."""
        self._alive = False
        pid = self.pid
        try:
            self._proc.close(force=True)
        except Exception:
            pass
        if pid:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, timeout=15,
            )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
