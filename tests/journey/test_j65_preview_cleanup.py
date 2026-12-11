"""B28 (found by the beginner walk): after a [STOP] block, abandoning the line with Ctrl+C or Esc left the
block's text beside the NEXT prompt (e.g. `PS D:\proj> git push   -ri for interactive deletion.`), because
PSReadLine puts the new prompt on the row where the block's first line was and does not clear to the end."""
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


@pytest.fixture
def ps(user_env, tmp_path):
    env = dict(user_env)
    env.pop("SHELL", None)
    t = T.Terminal.launch(adapter=ADAPTER, env=env, cwd=str(REPO), name="j65", settle=5.0)
    install_rm_stub(t, tmp_path / "rm.marker")
    t.marker = tmp_path / "rm.marker"
    yield t
    t.close()


def _last_prompt_line(t):
    return [l for l in t.lines() if l.startswith("PS ")][-1].rstrip()


@pytest.mark.parametrize("abandon", ["Ctrl+C", "Esc"])
def test_abandoning_a_stopped_line_leaves_no_stale_text_beside_the_prompt(ps, abandon):
    ps.type("rm -rf /", delay=0.02)
    ps.press("Enter")
    assert ps.wait_for_text("[STOP]", timeout=20), ps.screen_text()
    ps.press(abandon)
    time.sleep(1.5)
    if abandon == "Esc":
        ps.press("Enter")          # Esc clears the line; Enter then gives a fresh prompt
        time.sleep(1.0)
    last = _last_prompt_line(ps)
    assert last == f"PS {REPO}>", f"stale text beside the prompt after {abandon}: {last!r}\n" + ps.screen_text()
    assert not ps.marker.exists(), "the abandoned command must not run"
