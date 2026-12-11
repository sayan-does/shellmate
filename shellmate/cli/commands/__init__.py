"""CLI commands for ShellMate"""
from shellmate.cli.commands.enable import enable as enable_command
from shellmate.cli.commands.disable import disable as disable_command
from shellmate.cli.commands.status import status as status_command
from shellmate.cli.commands.config import config as config_command
from shellmate.cli.commands.install import install
from shellmate.cli.commands.uninstall import uninstall

# Do not bind `enable` etc. on this package: that shadows the submodules and breaks
# `import cli.commands.enable`. They are imported under aliases.

__all__ = [
    "enable_command",
    "disable_command",
    "status_command",
    "config_command",
    "install",
    "uninstall",
]
