"""Layer 2: drive a REAL, VISIBLE Windows Terminal window with real OS keystrokes.

Takes keyboard focus while running. Safety rules:
  * opens its OWN new window with a unique title (never types into your terminals)
  * before every keystroke batch it verifies that window is the foreground window and
    aborts (without typing) if not -- so a click elsewhere can't redirect keys
  * screenshots are saved under tests/journey/artifacts/visible/ (look at them!)
"""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Optional

ART = Path(__file__).parent / "artifacts" / "visible"


class VisibleError(AssertionError):
    pass


def available() -> bool:
    # Opt-in only. In this environment every `wt.exe` launch raised a Windows UAC
    # consent prompt (4 attempts = 4 pending consent.exe) and opened no window, so
    # this layer is disabled unless the user sets SM_VISIBLE_OK=1. See PROGRESS.md.
    if os.environ.get("SM_VISIBLE_OK") != "1":
        return False
    try:
        import PIL  # noqa: F401
        import pywinauto  # noqa: F401
    except Exception:
        return False
    import shutil

    return bool(shutil.which("wt") and shutil.which("pwsh"))


class VisibleTerminal:
    def __init__(self, title: str, hwnd: int):
        from pywinauto import Desktop

        self.title = title
        self.hwnd = hwnd
        self.win = Desktop(backend="win32").window(handle=hwnd)
        self._n = 0

    # ------------------------------------------------------------------ launch
    @classmethod
    def launch(cls, *, env: Optional[dict] = None, cwd: Optional[str] = None,
               startup: str = "", timeout: float = 30.0) -> "VisibleTerminal":
        from pywinauto import Desktop

        title = f"ShellMate-E2E-{uuid.uuid4().hex[:8]}"
        full_env = dict(os.environ)
        for k, v in (env or {}).items():
            if v is None:
                full_env.pop(k, None)
            else:
                full_env[k] = v
        full_env.pop("SHELL", None)
        args = ["wt", "-w", "new", "new-tab", "--title", title, "--suppressApplicationTitle"]
        if cwd:
            args += ["-d", cwd]
        args += ["pwsh", "-NoProfile", "-NoLogo", "-NoExit"]
        if startup:
            args += ["-Command", startup]
        subprocess.Popen(args, env=full_env)
        deadline = time.time() + timeout
        while time.time() < deadline:
            for w in Desktop(backend="win32").windows():
                try:
                    if title in (w.window_text() or ""):
                        t = cls(title, w.handle)
                        time.sleep(2.0)
                        return t
                except Exception:
                    continue
            time.sleep(0.5)
        raise VisibleError(f"Windows Terminal window {title!r} did not appear in {timeout}s")

    @classmethod
    def attach(cls, title: str = "ShellMate-E2E", timeout: float = 15.0) -> "VisibleTerminal":
        """Attach to a tab the USER opened (`wt -w 0 new-tab --title ShellMate-E2E pwsh`).

        That tab lives in the user's existing window next to their other tabs, so
        every keystroke batch is guarded: the window title must equal our tab's
        title (a Windows Terminal window shows its ACTIVE tab's title)."""
        from pywinauto import Desktop

        deadline = time.time() + timeout
        while time.time() < deadline:
            for w in Desktop(backend="win32").windows():
                try:
                    if w.class_name() == "CASCADIA_HOSTING_WINDOW_CLASS" and title in (w.window_text() or ""):
                        return cls(title, w.handle)
                except Exception:
                    continue
            time.sleep(0.5)
        raise VisibleError(
            f"no Windows Terminal window with active tab titled {title!r}; open it with: "
            f"wt -w 0 new-tab --title {title} pwsh   (and keep that tab selected)"
        )

    def _active_tab_is_ours(self) -> bool:
        try:
            return self.title in (self.win.window_text() or "")
        except Exception:
            return False

    # ------------------------------------------------------------------- focus
    def _foreground(self) -> int:
        import ctypes

        return ctypes.windll.user32.GetForegroundWindow()

    def focus(self):
        try:
            self.win.set_focus()
        except Exception:
            pass
        time.sleep(0.3)
        if self._foreground() != self.hwnd:
            raise VisibleError("test window is not in the foreground; refusing to send keys")
        if not self._active_tab_is_ours():
            raise VisibleError(
                f"active tab is not {self.title!r} (window title: {self.win.window_text()!r}); "
                "refusing to send keys into another tab"
            )

    # ------------------------------------------------------------------- input
    def type(self, text: str, pause: float = 0.03):
        """Real keystrokes. Characters are escaped so pywinauto sends them literally."""
        from pywinauto.keyboard import send_keys

        self.focus()
        esc = "".join("{" + c + "}" if c in "+^%~(){}[]" else c for c in text)
        send_keys(esc, with_spaces=True, pause=pause)

    def press(self, key: str):
        """key like 'ENTER', 'TAB', 'RIGHT', '^c' (pywinauto key syntax)."""
        from pywinauto.keyboard import send_keys

        self.focus()
        send_keys("{%s}" % key if key.isalpha() and len(key) > 1 else key)
        time.sleep(0.15)

    # -------------------------------------------------------------- screenshot
    def screenshot(self, label: str) -> Path:
        """Save a PNG of the whole window. Open it and LOOK at it."""
        ART.mkdir(parents=True, exist_ok=True)
        self._n += 1
        path = ART / f"{self._n:02d}-{label}.png"
        self.focus()
        img = self.win.capture_as_image()
        img.save(path)
        return path

    # ---------------------------------------------------------------- lifecycle
    def close(self):
        try:
            self.win.close()
        except Exception:
            pass
        time.sleep(0.5)
        # make sure the window is gone
        try:
            from pywinauto import Desktop

            if any(w.handle == self.hwnd for w in Desktop(backend="win32").windows()):
                subprocess.run(["taskkill", "/FI", f"WINDOWTITLE eq {self.title}*", "/T", "/F"],
                               capture_output=True, timeout=15)
        except Exception:
            pass
