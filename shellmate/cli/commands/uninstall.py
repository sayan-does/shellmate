"""`sm uninstall`: remove the shell hook, and say plainly what was and wasn't touched."""

import os

import click
from shellmate.environment.detector import detect_environment

SHELLMATE_DIR = os.path.expanduser("~/.shellmate")
HOOKS_DIR = os.path.join(SHELLMATE_DIR, "hooks")

# Comment lines that mark a hook block (the line after the comment is the hook itself).
_HOOK_COMMENTS = ("# ShellMate hook", "# ShellMate Autocomplete Integration")


def _get_rc_file(shell):
    home = os.path.expanduser("~")
    rc_map = {
        "bash": [os.path.join(home, ".bashrc"), os.path.join(home, ".bash_profile")],
        "zsh": [os.path.join(home, ".zshrc")],
        "powershell": [
            os.path.join(home, "Documents", "PowerShell", "Microsoft.PowerShell_profile.ps1"),
            os.path.join(home, "Documents", "WindowsPowerShell", "Microsoft.PowerShell_profile.ps1"),
        ],
    }
    return rc_map.get(shell, [])


def _read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.readlines()


def _strip_hook(lines):
    """Return (new_lines, removed_anything)."""
    out, removed, skip_next = [], False, False
    for line in lines:
        if any(c in line for c in _HOOK_COMMENTS):
            skip_next = removed = True
            continue
        if skip_next:
            skip_next = False
            continue
        if "shellmate" in line.lower() and ("source" in line or ". " in line) and HOOKS_DIR in line:
            removed = True
            continue
        out.append(line)
    return out, removed


def _files_with_hook(shell):
    hits = []
    for rc in _get_rc_file(shell):
        if os.path.exists(rc):
            try:
                if _strip_hook(_read(rc))[1]:
                    hits.append(rc)
            except OSError:
                pass
    return hits


def _remove_hook(shell):
    """Remove the hook from every profile that has it. Returns the files changed
    (a file with nothing to remove is not rewritten)."""
    changed = []
    for rc in _files_with_hook(shell):
        new_lines, _ = _strip_hook(_read(rc))
        try:
            with open(rc, "w", encoding="utf-8") as f:
                f.writelines(new_lines)
            changed.append(rc)
        except OSError:
            pass
    return changed


@click.command()
@click.option("--dry-run", is_flag=True, help="Show what would be removed without making changes")
def uninstall(dry_run):
    """Remove the ShellMate shell hook"""
    shell = detect_environment()["shell"]

    if dry_run:
        hits = _files_with_hook(shell)
        if not hits:
            click.echo("No ShellMate hook found - nothing to remove.")
        for rc in hits:
            click.echo(f"Would remove the ShellMate hook from: {rc}")
        return

    changed = _remove_hook(shell)
    if not changed:
        click.echo("No ShellMate hook found.")
        return
    click.echo(f"Removed the ShellMate hook from: {', '.join(changed)}")
    click.echo("Your settings and API keys were kept. To remove the program too: pip uninstall shellmate-cli")
