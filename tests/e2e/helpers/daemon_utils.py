"""Daemon control helpers for e2e tests."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional


REPO_ROOT = Path(__file__).resolve().parents[3]


def _sm_cmd(*args: str) -> list[str]:
    """Build sm invocation via the workspace package."""
    return [sys.executable, "-m", "shellmate.cli.main", *args]


def run_sm(
    *args: str,
    timeout: float = 60,
    env: Optional[dict] = None,
    cwd: Optional[str] = None,
) -> subprocess.CompletedProcess:
    merged = os.environ.copy()
    if env:
        merged.update({k: v for k, v in env.items() if v is not None})
    # Ensure package imports resolve from workspace root
    root = str(REPO_ROOT)
    merged["PYTHONPATH"] = root + os.pathsep + merged.get("PYTHONPATH", "")
    workdir = cwd or merged.get("SM_TEST_CWD") or None
    return subprocess.run(
        _sm_cmd(*args),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=merged,
        cwd=workdir if workdir else None,
    )


def kill_stale_daemons(port: int = 9823) -> None:
    """Force-kill leftover ShellMate daemon processes holding the IPC port."""
    if sys.platform == "win32":
        try:
            out = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout or ""
            pids = set()
            for line in out.splitlines():
                if f":{port}" in line and "LISTENING" in line.upper():
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        pids.add(parts[-1])
            for pid in pids:
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    capture_output=True,
                    timeout=5,
                )
        except Exception:
            pass
        # Best-effort: wmic is faster/simpler than Get-CimInstance for leftovers
        try:
            wmic = subprocess.run(
                ["wmic", "process", "where", "CommandLine like '%run_daemon%'", "get", "ProcessId"],
                capture_output=True,
                text=True,
                timeout=8,
            )
            for line in (wmic.stdout or "").splitlines():
                pid = line.strip()
                if pid.isdigit():
                    subprocess.run(
                        ["taskkill", "/F", "/PID", pid],
                        capture_output=True,
                        timeout=5,
                    )
        except Exception:
            pass
    else:
        try:
            subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True, timeout=5)
        except Exception:
            pass
        try:
            subprocess.run(["pkill", "-f", "run_daemon"], capture_output=True, timeout=5)
        except Exception:
            pass
    time.sleep(0.5)


def query_daemon_status(host: str = "127.0.0.1", port: int = 9823, timeout: float = 2.0) -> Optional[dict]:
    """Query daemon /status over TCP; return data dict or None."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, port))
        s.sendall(json.dumps({"command": "/status", "request_id": "e2e"}).encode("utf-8"))
        data = s.recv(65536)
        s.close()
        result = json.loads(data.decode("utf-8"))
        if isinstance(result, dict) and result.get("status") == "ok":
            return result.get("data", {})
    except Exception:
        return None
    return None


def wait_for_daemon_ready(timeout: float = 20.0, host: str = "127.0.0.1", port: int = 9823) -> dict:
    """Poll until startup_stage == ready. Raises TimeoutError."""
    start = time.time()
    last: Optional[dict] = None
    while time.time() - start < timeout:
        last = query_daemon_status(host, port)
        if last and last.get("startup_stage") == "ready":
            return last
        time.sleep(0.4)
    raise TimeoutError(f"Daemon not ready within {timeout}s; last={last}")


class DaemonController:
    """Manages daemon lifecycle for a single test."""

    def __init__(self, session_dir: Path, env: Optional[dict] = None):
        self.session_dir = session_dir
        self.env = env or {}
        self._enabled = False
        self._repo_root = str(REPO_ROOT)

    def _analyze_cwd(self) -> Optional[str]:
        """CWD for analyze only (mock project). Enable/disable use repo root."""
        return self.env.get("SM_TEST_CWD") or None

    def enable(self, timeout: float = 60.0) -> subprocess.CompletedProcess:
        # Enable/disable always from repo root so daemon imports/bind stay stable
        # even if the test process chdir'd into a mock project.
        run_sm("disable", timeout=30, env=self.env, cwd=self._repo_root)
        kill_stale_daemons()
        time.sleep(0.5)
        result = run_sm("enable", timeout=timeout, env=self.env, cwd=self._repo_root)
        try:
            wait_for_daemon_ready(timeout=min(35.0, timeout))
        except TimeoutError:
            run_sm("disable", timeout=30, env=self.env, cwd=self._repo_root)
            kill_stale_daemons()
            time.sleep(1.0)
            result = run_sm("enable", timeout=timeout, env=self.env, cwd=self._repo_root)
            try:
                wait_for_daemon_ready(timeout=min(35.0, timeout))
            except TimeoutError as exc:
                kill_stale_daemons()
                out = ((result.stdout or "") + (result.stderr or ""))[:800]
                raise TimeoutError(
                    f"Daemon not ready after retry; enable_out={out!r}; {exc}"
                ) from exc
        self._enabled = True
        return result

    def disable(self) -> subprocess.CompletedProcess:
        result = run_sm("disable", timeout=30, env=self.env, cwd=self._repo_root)
        kill_stale_daemons()
        self._enabled = False
        return result

    def status(self) -> str:
        result = run_sm("status", timeout=15, env=self.env, cwd=self._repo_root)
        return (result.stdout or "") + (result.stderr or "")

    def ipc_status(self) -> Optional[dict]:
        return query_daemon_status()

    def analyze(self, command: str, timeout: float = 45.0, quiet: bool = True) -> Any:
        # CLI analyze (-a) was removed (UX T1); call the IPC client directly (B7: this helper
        # used to import the deleted shellmate.cli.commands.analyze and failed ~40 e2e tests).
        import asyncio

        from shellmate.ipc.client import ShellMateClient

        result = asyncio.run(ShellMateClient().send_command(command, timeout=timeout))
        if not quiet:
            return json.dumps(result) if isinstance(result, dict) else str(result)
        if not result:
            raise AssertionError("Empty analyze result from IPC client")
        return result
