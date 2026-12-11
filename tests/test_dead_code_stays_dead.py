"""Phase 5.2 step 6: the user approved deleting the orphaned modules; they must stay gone.

(History:

These modules have no live caller: nothing the CLI, the daemon or the adapters run imports
them (an import-graph walk, ignoring package __init__ re-exports and tests). They are kept
only because deleting code needs the user's say-so. This test pins that they stay orphaned,
so nobody quietly wires old code back into a live path. When deletion is approved, change
ORPHANED to REMOVED and assert `find_spec(...) is None`.)"""

import ast
import importlib.util
import pathlib

import pytest

ORPHANED = [
    "shellmate.cli.commands.init",
    "shellmate.cli.commands.migrate",
    "shellmate.cli.commands.configure",
    "shellmate.ui.scenes.enable",
    "shellmate.ui.scenes.stages",
    "shellmate.ui.scenes.status",
    "shellmate.ui.banner",
    "shellmate.ui.status",
    "shellmate.ui.analysis",
    "shellmate.ui.runtime.live_scene",
    "shellmate.ui.runtime.motion_policy",
    "shellmate.daemon.startup_ui",
]

LIVE = [
    "shellmate.ui.scenes.help",
    "shellmate.ui.runtime.console_factory",
    "shellmate.ui.runtime.tokens",
    "shellmate.ui.annotations",
    "shellmate.ui.colors",
    "shellmate.cli.summary",
]

ROOT = pathlib.Path(__file__).resolve().parents[1] / "shellmate"


def _imported_names(path: pathlib.Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            names.add(n.module)
            names.update(f"{n.module}.{a.name}" for a in n.names)
    return names


@pytest.mark.parametrize("name", ORPHANED)
def test_removed_module_stays_removed(name):
    assert importlib.util.find_spec(name) is None, f"{name} is back: it was deleted as dead code"


@pytest.mark.parametrize("name", ORPHANED)
def test_nothing_imports_a_removed_module(name):
    for f in ROOT.rglob("*.py"):
        assert name not in _imported_names(f), f"{f} imports the removed module {name}"


@pytest.mark.parametrize("name", LIVE)
def test_the_live_modules_exist(name):
    assert importlib.util.find_spec(name) is not None, name


def test_importing_the_cli_packages_works():
    import shellmate.cli.commands  # noqa: F401
    import shellmate.ui  # noqa: F401
    import shellmate.ui.scenes  # noqa: F401
    import shellmate.ui.runtime  # noqa: F401
