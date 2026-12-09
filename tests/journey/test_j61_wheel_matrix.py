"""T1 of the fresh-install loop: what CI does, locally, on every Python version CI uses.

Builds the wheel into a temp dir (never the stale repo `dist/`), `twine check`s it, installs it
into a brand-new venv per Python version and runs the same smoke lines as `.github/workflows/ci.yml`.
Versions that uv cannot provide are skipped with the reason, not hidden."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.journey,
    pytest.mark.skipif(not shutil.which("uv"), reason="needs uv"),
]

REPO = Path(__file__).resolve().parents[2]
BIN = "Scripts" if sys.platform == "win32" else "bin"
EXE = ".exe" if sys.platform == "win32" else ""
PACKAGED = [
    "adapters/ble_adapter.sh",
    "adapters/powershell_adapter.ps1",
    "adapters/powershell_predictor.ps1",
    "rules/catastrophic.yaml",
    "rules/definitions/filesystem.yaml",
    "agents/chain_patterns.yaml",
]


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    r = _run(["uv", "build", "--out-dir", str(out), str(REPO)], timeout=900)   # sdist + wheel, like `python -m build`
    assert r.returncode == 0, r.stdout + r.stderr
    wheels = list(out.glob("*.whl"))
    assert len(wheels) == 1, list(out.iterdir())
    return out, wheels[0]


def test_distribution_metadata_passes_twine_check(wheel, tmp_path):
    out, _ = wheel
    venv = tmp_path / "twine-venv"
    assert _run(["uv", "venv", str(venv), "-q"], timeout=180).returncode == 0
    py = venv / BIN / f"python{EXE}"
    assert _run(["uv", "pip", "install", "-q", "--python", str(py), "twine"], timeout=600).returncode == 0
    dists = [p for p in out.iterdir() if p.suffix == ".whl" or p.name.endswith(".tar.gz")]   # uv adds a .gitignore
    assert dists, list(out.iterdir())
    r = _run([str(py), "-m", "twine", "check", *map(str, dists)], timeout=120)
    assert r.returncode == 0 and "FAILED" not in r.stdout + r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("version", ["3.10", "3.11", "3.12"])
def test_wheel_installs_and_passes_the_ci_smoke_lines(wheel, tmp_path, version):
    _, whl = wheel
    venv = tmp_path / f"venv-{version}"
    r = _run(["uv", "venv", str(venv), "--python", version, "-q"], timeout=600)
    if r.returncode != 0:
        pytest.skip(f"uv cannot provide Python {version} here: {(r.stderr or r.stdout).strip()[-200:]}")
    py = venv / BIN / f"python{EXE}"
    r = _run(["uv", "pip", "install", "-q", "--python", str(py), str(whl)], timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr

    sm = venv / BIN / f"sm{EXE}"
    assert sm.exists(), "the `sm` entry point was not installed"
    cwd = str(tmp_path)  # NOT the repo: nothing may be imported from a checkout
    out = _run([str(sm), "--help"], cwd=cwd, timeout=60)
    assert out.returncode == 0 and "Traceback" not in out.stderr, out.stdout + out.stderr
    ver = _run([str(sm), "--version"], cwd=cwd, timeout=60)
    assert ver.returncode == 0 and ver.stdout.strip().startswith("ShellMate v"), ver.stdout + ver.stderr

    code = (
        "from shellmate.cli.main import main; "
        "from shellmate.cache.semantic_cache import cache_lookup, cache_store; "
        "from importlib.resources import files; import shellmate, os; "
        f"missing=[p for p in {PACKAGED!r} if not files('shellmate').joinpath(p).is_file()]; "
        "assert not missing, missing; "
        "assert 'site-packages' in os.path.dirname(shellmate.__file__), shellmate.__file__; "
        "print('SMOKE_OK')"
    )
    r = _run([str(py), "-c", code], cwd=cwd, timeout=120)
    assert "SMOKE_OK" in r.stdout, r.stdout + r.stderr

    # LF only in the shipped shell scripts (a CRLF adapter breaks bash)
    pkg = _run([str(py), "-c", "import shellmate, os; print(os.path.dirname(shellmate.__file__))"], cwd=cwd).stdout.strip()
    for name in ("adapters/ble_adapter.sh", "adapters/bash_adapter.sh", "adapters/zsh_adapter.zsh"):
        p = Path(pkg) / name
        if p.exists():
            assert b"\r" not in p.read_bytes(), f"{name} has CRLF line endings in the wheel"
