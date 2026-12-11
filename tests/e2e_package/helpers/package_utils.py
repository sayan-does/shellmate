"""Build wheel, install into venv, and invoke the packaged `sm` CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from tests.e2e.helpers.daemon_utils import (
    kill_stale_daemons,
    query_daemon_status,
    wait_for_daemon_ready,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class InstalledEnv:
    """A fresh venv with shellmate-cli wheel installed."""

    venv_dir: Path
    sm: Path
    shellmate: Path
    python: Path
    wheel_path: Path

    def run_sm(
        self,
        *args: str,
        timeout: float = 60,
        env: Optional[dict] = None,
        cwd: Optional[str] = None,
        input_text: Optional[str] = None,
    ) -> subprocess.CompletedProcess:
        return run_sm(self, *args, timeout=timeout, env=env, cwd=cwd, input_text=input_text)

    def run_shellmate(
        self,
        *args: str,
        timeout: float = 60,
        env: Optional[dict] = None,
        cwd: Optional[str] = None,
    ) -> subprocess.CompletedProcess:
        merged = _merge_env(env)
        workdir = cwd or merged.get("SM_TEST_CWD") or None
        return subprocess.run(
            [str(self.shellmate), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=merged,
            cwd=workdir,
        )

    def run_python(
        self,
        code: str,
        *,
        timeout: float = 60,
        env: Optional[dict] = None,
        cwd: Optional[str] = None,
    ) -> subprocess.CompletedProcess:
        merged = _merge_env(env)
        return subprocess.run(
            [str(self.python), "-c", code],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=merged,
            cwd=cwd,
        )

    def analyze(
        self,
        command: str,
        *,
        timeout: float = 45,
        env: Optional[dict] = None,
    ) -> dict:
        """Analyze a command via the installed package IPC client."""
        code = (
            "import asyncio, json\n"
            "from shellmate.ipc.client import ShellMateClient\n"
            f"print(json.dumps(asyncio.run(ShellMateClient().send_command({command!r}))))"
        )
        result = self.run_python(code, timeout=timeout, env=env)
        if result.returncode != 0:
            raise AssertionError(
                f"analyze failed: rc={result.returncode} stderr={result.stderr!r} stdout={result.stdout!r}"
            )
        try:
            return json.loads(result.stdout.strip())
        except json.JSONDecodeError as exc:
            raise AssertionError(f"Invalid analyze JSON: {result.stdout!r}") from exc


def _merge_env(env: Optional[dict]) -> dict:
    merged = os.environ.copy()
    merged.pop("PYTHONPATH", None)
    # A new user's shell is PowerShell (no $SHELL; Git Bash leaks one and makes `sm install` pick bash),
    # and a test must never inherit the developer's real API keys.
    if os.name == "nt":
        merged.pop("SHELL", None)
    for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY"):
        merged.pop(k, None)
    merged.setdefault("PYTHONUTF8", "1")
    merged.setdefault("PYTHONIOENCODING", "utf-8")
    if env:
        merged.update({k: v for k, v in env.items() if v is not None})
    merged.pop("PYTHONPATH", None)
    return merged


def install_hooks(
    installed: InstalledEnv,
    env: Optional[dict] = None,
) -> subprocess.CompletedProcess:
    """Run `sm install` and decline the post-install credential wizard."""
    return run_sm(installed, "install", env=env, input_text="n\n")


def combined_output(result: subprocess.CompletedProcess) -> str:
    return (result.stdout or "") + (result.stderr or "")


def build_wheel(repo_root: Path | None = None, out_dir: Path | None = None) -> Path:
    """Build a wheel and return the newest .whl path."""
    root = repo_root or REPO_ROOT
    dist = out_dir or (root / "dist")
    dist.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "-o", str(dist)],
        cwd=str(root),
        check=True,
        capture_output=True,
        text=True,
    )
    wheels = sorted(dist.glob("shellmate_cli-*.whl"), key=lambda p: p.stat().st_mtime)
    if not wheels:
        wheels = sorted(dist.glob("*.whl"), key=lambda p: p.stat().st_mtime)
    if not wheels:
        raise FileNotFoundError(f"No wheel produced in {dist}")
    return wheels[-1]


def create_installed_env(
    base_dir: Path,
    *,
    repo_root: Path | None = None,
    wheel_path: Path | None = None,
) -> InstalledEnv:
    """Create venv, pip install wheel, return InstalledEnv."""
    venv_dir = base_dir / "package_venv"
    use_uv = False
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True, capture_output=True, env=_merge_env(None))
    except subprocess.CalledProcessError:
        # Debian/Ubuntu without python3-venv (ensurepip missing): use uv, as a new user with uv would.
        import shutil

        if not shutil.which("uv"):
            raise
        shutil.rmtree(venv_dir, ignore_errors=True)
        subprocess.run(["uv", "venv", str(venv_dir), "-q"], check=True, env=_merge_env(None))
        use_uv = True

    if sys.platform == "win32":
        python = venv_dir / "Scripts" / "python.exe"
        sm = venv_dir / "Scripts" / "sm.exe"
        shellmate = venv_dir / "Scripts" / "shellmate.exe"
    else:
        python = venv_dir / "bin" / "python"
        sm = venv_dir / "bin" / "sm"
        shellmate = venv_dir / "bin" / "shellmate"

    wheel = wheel_path or build_wheel(repo_root)
    if use_uv:
        subprocess.run(["uv", "pip", "install", "-q", "--python", str(python), str(wheel)], check=True, capture_output=True, env=_merge_env(None))
    else:
        subprocess.run(
            [str(python), "-m", "pip", "install", "--upgrade", "pip"],
            check=True,
            capture_output=True,
            env=_merge_env(None),
        )
        subprocess.run(
            [str(python), "-m", "pip", "install", str(wheel)],
            check=True,
            capture_output=True,
            env=_merge_env(None),
        )

    if not sm.exists():
        raise FileNotFoundError(f"sm entry point missing after install: {sm}")

    return InstalledEnv(
        venv_dir=venv_dir,
        sm=sm,
        shellmate=shellmate,
        python=python,
        wheel_path=wheel,
    )


def run_sm(
    installed: InstalledEnv,
    *args: str,
    timeout: float = 60,
    env: Optional[dict] = None,
    cwd: Optional[str] = None,
    input_text: Optional[str] = None,
) -> subprocess.CompletedProcess:
    """Run packaged `sm` without PYTHONPATH to the dev tree."""
    merged = _merge_env(env)
    workdir = cwd or merged.get("SM_TEST_CWD") or None
    return subprocess.run(
        [str(installed.sm), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=merged,
        cwd=workdir,
        input=input_text,
    )


def seed_enable_prerequisites(home: Path) -> None:
    """Create minimal ble.sh or PS adapter so `sm enable` can proceed."""
    if sys.platform == "win32":
        adapter_dir = home / ".shellmate" / "adapters"
        adapter_dir.mkdir(parents=True, exist_ok=True)
        (adapter_dir / "powershell_adapter.ps1").write_text("# ShellMate e2e stub\n", encoding="utf-8")
    else:
        blesh = home / ".local" / "share" / "blesh"
        blesh.mkdir(parents=True, exist_ok=True)
        (blesh / "ble.sh").write_text("# ShellMate e2e stub\n", encoding="utf-8")


def home_env(home: Path, base: Optional[dict] = None) -> dict:
    """Env overrides pointing HOME/USERPROFILE at an isolated directory."""
    merged = dict(base or {})
    home_str = str(home)
    merged["HOME"] = home_str
    merged["USERPROFILE"] = home_str
    return merged


class PackageDaemonController:
    """Daemon lifecycle using the installed `sm` binary."""

    def __init__(self, installed: InstalledEnv, session_dir: Path, env: Optional[dict] = None):
        self.installed = installed
        self.session_dir = session_dir
        self.env = env or {}
        self._enabled = False

    def enable(self, timeout: float = 60.0) -> subprocess.CompletedProcess:
        self.installed.run_sm("disable", timeout=30, env=self.env)
        kill_stale_daemons()
        time.sleep(0.5)
        result = self.installed.run_sm("enable", timeout=timeout, env=self.env)
        try:
            wait_for_daemon_ready(timeout=min(35.0, timeout))
        except TimeoutError:
            self.installed.run_sm("disable", timeout=30, env=self.env)
            kill_stale_daemons()
            time.sleep(1.0)
            result = self.installed.run_sm("enable", timeout=timeout, env=self.env)
            wait_for_daemon_ready(timeout=min(35.0, timeout))
        self._enabled = True
        return result

    def disable(self) -> subprocess.CompletedProcess:
        result = self.installed.run_sm("disable", timeout=30, env=self.env)
        kill_stale_daemons()
        self._enabled = False
        return result

    def status(self) -> str:
        result = self.installed.run_sm("status", timeout=15, env=self.env)
        return (result.stdout or "") + (result.stderr or "")

    def ipc_status(self) -> Optional[dict]:
        return query_daemon_status()

    def analyze(self, command: str, timeout: float = 45.0) -> Any:
        result = self.installed.analyze(command, timeout=timeout, env=self.env)
        if not result:
            raise AssertionError("Empty analyze result from installed package")
        return result
