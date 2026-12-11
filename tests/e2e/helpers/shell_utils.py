"""Shell spawning helpers for e2e tests."""

from __future__ import annotations

import subprocess
import sys

import pytest


class ShellRunner:
    def __init__(self):
        self.platform = sys.platform

    def run_powershell(self, script: str, timeout: float = 10):
        return subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def run_bash(self, script: str, timeout: float = 10):
        if self.platform == "win32":
            pytest.skip("Bash tests require Linux")
        return subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def run_with_adapter(self, command: str, adapter_path, timeout: float = 20):
        if self.platform == "win32":
            script = f". '{adapter_path}'\n{command}"
            return self.run_powershell(script, timeout)
        script = f"source '{adapter_path}'\n{command}"
        return self.run_bash(script, timeout)
