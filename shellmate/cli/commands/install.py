import os
import shutil
import sys
from importlib.resources import as_file, files as _pkg_files
from pathlib import Path

import click
from shellmate.environment.detector import detect_environment


def _get_adapter_src(filename: str) -> Path:
    """Return path to a bundled adapter file inside the installed package."""
    ref = _pkg_files("shellmate").joinpath(f"adapters/{filename}")
    # importlib.resources may return a non-Path on older Python — make it concrete
    with as_file(ref) as p:
        return Path(p)


def _get_shellmate_dir() -> Path:
    """~/.shellmate on Unix, %USERPROFILE%\\.shellmate on Windows."""
    return Path.home() / ".shellmate"


def _install_adapter(filename: str) -> Path:
    """Copy adapter from package to ~/.shellmate/adapters/ and return dest path."""
    dest_dir = _get_shellmate_dir() / "adapters"
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = _get_adapter_src(filename)
    dest = dest_dir / filename
    shutil.copy2(src, dest)
    dest.chmod(0o755)
    return dest


def _adapter_filename_for_shell(shell: str):
    """Unix shells use ble_adapter.sh; Windows uses powershell_adapter.ps1."""
    if shell == "powershell":
        return "powershell_adapter.ps1"
    if shell in ("bash", "zsh"):
        return "ble_adapter.sh"
    return None


_FOLDERID_PROFILE = "5E6C858F-0E22-4760-9AFE-EA3317B67173"
_FOLDERID_DOCUMENTS = "FDD39AD0-238F-46AF-ADB4-6C85480369C7"


def _windows_known_folder(folder_id: str):
    """The real path of a Windows known folder (None when it cannot be asked)."""
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID(folder_id.strip("{}"))
        guid = _GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
            return None
        value = out.value
        ctypes.windll.ole32.CoTaskMemFree(out)
        return value
    except Exception:
        return None


def _documents_dir() -> str:
    """Where PowerShell looks for its profile: the user's real Documents folder.

    It is often redirected (OneDrive "known folder move"), and then `~/Documents` is a folder PowerShell
    never reads: the hook would be written there and silently never load (B31). The redirect is only
    trusted when `~` really is the signed-in user's profile; a test or a `HOME=` override points the
    home elsewhere, and must never reach the real profile.
    """
    home = os.path.expanduser("~")
    plain = os.path.join(home, "Documents")
    if sys.platform != "win32":
        return plain
    profile = _windows_known_folder(_FOLDERID_PROFILE)
    docs = _windows_known_folder(_FOLDERID_DOCUMENTS)
    if profile and docs and os.path.normcase(os.path.normpath(profile)) == os.path.normcase(os.path.normpath(home)):
        return docs
    return plain


def _get_rc_file(shell):
    home = os.path.expanduser("~")
    docs = _documents_dir() if shell == "powershell" else None
    rc_map = {
        "bash": [os.path.join(home, ".bashrc"), os.path.join(home, ".bash_profile")],
        "zsh": [os.path.join(home, ".zshrc")],
        "powershell": [
            os.path.join(docs or home, "PowerShell", "Microsoft.PowerShell_profile.ps1"),
            os.path.join(docs or home, "WindowsPowerShell", "Microsoft.PowerShell_profile.ps1"),
        ],
    }
    return rc_map.get(shell, [])


_LEGACY_PS_MARKER = "\\.shellmate\\adapters\\powershell_adapter.ps1"


def _source_line(shell: str, filename: str) -> str:
    if shell == "powershell":
        # Source the adapter from the installed package, NOT from a copy: the adapter
        # finds its helpers (ipc/ps_client.py, rules/catastrophic_matcher.py) relative to
        # its own location, and a lone copied file in ~/.shellmate has none of them (B1).
        # Guarded so a removed/moved package cannot break shell startup.
        path = str(_get_adapter_src(filename)).replace("'", "''")
        return f"if (Test-Path '{path}') {{ . '{path}' }}\n"
    return f'source "$HOME/.shellmate/adapters/{filename}"\n'


def _strip_legacy_powershell_hook(content: str) -> str:
    """Drop the old `. "$env:USERPROFILE\\.shellmate\\adapters\\..."` line (and its
    `# ShellMate hook` comment) written by earlier versions, so it doesn't load twice."""
    out, lines = [], content.splitlines(keepends=True)
    for line in lines:
        if _LEGACY_PS_MARKER in line:
            if out and out[-1].strip() == "# ShellMate hook":
                out.pop()
            continue
        out.append(line)
    return "".join(out)


def _write_hook(shell, *, dry_run=False):
    """Put the hook line in every profile for `shell`.

    Returns (error, added, present): `error` is None on success; `added` / `present` are the
    files that got the hook / already had it. With dry_run nothing is written (`added` is
    what WOULD be added)."""
    adapter_name = _adapter_filename_for_shell(shell)
    if not adapter_name:
        return f"no profile is known for {shell}", [], []

    try:
        if shell == "powershell":
            _get_adapter_src(adapter_name)  # sourced in place, not copied (B1)
        elif not dry_run:
            _install_adapter(adapter_name)
    except (FileNotFoundError, OSError, ModuleNotFoundError) as e:
        return f"the adapter file is missing ({e})", [], []

    rc_files = _get_rc_file(shell)
    if not rc_files:
        return f"no profile is known for {shell}", [], []

    source_line = _source_line(shell, adapter_name)
    added, present, failed = [], [], []

    for rc_file in rc_files:
        try:
            if os.path.exists(rc_file):
                with open(rc_file, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                if shell == "powershell":
                    stripped = _strip_legacy_powershell_hook(content)  # migrate an old-style line
                    if stripped != content and not dry_run:
                        content = stripped
                        with open(rc_file, "w", encoding="utf-8") as f:
                            f.write(content)
                if source_line.strip() in content:
                    present.append(rc_file)
                    continue
                if not dry_run:
                    with open(rc_file, "a", encoding="utf-8") as f:
                        f.write(f"\n# ShellMate hook\n{source_line}")
                added.append(rc_file)
            else:
                if not dry_run:
                    os.makedirs(os.path.dirname(rc_file), exist_ok=True)
                    with open(rc_file, "w", encoding="utf-8") as f:
                        f.write(f"# ShellMate hook\n{source_line}")
                added.append(rc_file)
        except OSError:
            failed.append(rc_file)

    if not added and not present:
        return "could not write to " + ", ".join(failed or rc_files), [], []
    return None, added, present


def _prompt_tab_autocomplete():
    """One yes/no question, default No. Only when a person is there to answer."""
    from shellmate.cli.commands.config import _is_interactive

    if not _is_interactive():
        return  # scripted install: keep the default (off)
    from shellmate.config.settings import set_tab_autocomplete

    click.echo("Tab is optional. When on, pressing Tab accepts a ShellMate suggestion;")
    click.echo("when off, Tab keeps your shell's own completion.")
    on = click.confirm("Press Tab to accept ShellMate suggestions?", default=False)
    set_tab_autocomplete(on)
    click.echo("Tab accepts: " + ("on" if on else "off") + "  (change any time: sm config set tab on|off)")


def _offer_api_key():
    """Ask once (people only); the same guided entry as `sm config key`."""
    from shellmate.cli.commands.config import _guided_key_entry, _is_interactive

    if not _is_interactive():
        click.echo("AI advice is off until you add a key: sm config key")
        return
    if click.confirm("Add an API key now?", default=False):
        _guided_key_entry()
    else:
        click.echo("No problem. Add one any time: sm config key")


@click.command()
@click.option("--dry-run", is_flag=True, help="Show what would be changed without changing anything")
def install(dry_run):
    """Set up your shell"""
    from shellmate.cli.main import print_error_panel

    shell = detect_environment()["shell"]
    label = {"powershell": "PowerShell", "bash": "bash", "zsh": "zsh"}.get(shell, shell)

    click.echo(f"Setting up ShellMate for {label}...")
    error, added, present = _write_hook(shell, dry_run=dry_run)
    if error:
        print_error_panel(error, "use PowerShell, bash or zsh")
        raise SystemExit(1)

    for rc in present:
        click.echo(f"  Hook already in {rc}")
    for rc in added:
        click.echo(f"  Would add the ShellMate hook to: {rc}" if dry_run else f"  Hook added to {rc}")
    if dry_run:
        return

    _offer_api_key()
    _prompt_tab_autocomplete()
    click.echo(f"Done. Open a new {label} window (or reload your profile), then run: sm enable")


_HOOK_MARKERS = ("powershell_adapter.ps1", "ble_adapter.sh", "# ShellMate hook", "ShellMate Autocomplete")


def hook_status():
    """(installed: bool, shell_label: str) for the shell the user is in right now."""
    shell = detect_environment()["shell"]
    label = {"powershell": "PowerShell", "bash": "bash", "zsh": "zsh"}.get(shell, shell)
    for rc in _get_rc_file(shell):
        try:
            with open(rc, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if any(m in text for m in _HOOK_MARKERS):
            return True, label
    return False, label
