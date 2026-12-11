"""B22: shell adapters must be LF on every checkout. On Windows with core.autocrlf=true the
working copy of ble_adapter.sh became CRLF and bash failed to parse it ("syntax error near
unexpected token `$'{\r''"), and a wheel built from such a checkout would ship a broken script."""
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_gitattributes_pins_shell_scripts_to_lf():
    f = ROOT / ".gitattributes"
    assert f.is_file(), ".gitattributes is missing"
    text = f.read_text(encoding="utf-8")
    for pattern in ("*.sh", "*.zsh"):
        assert any(l.split()[:1] == [pattern] and "eol=lf" in l for l in text.splitlines()), pattern


def test_the_adapter_scripts_in_the_working_copy_have_no_carriage_returns():
    for name in ("ble_adapter.sh", "bash_adapter.sh", "zsh_adapter.zsh"):
        data = (ROOT / "shellmate" / "adapters" / name).read_bytes()
        assert b"\r" not in data, f"{name} has CRLF line endings"
