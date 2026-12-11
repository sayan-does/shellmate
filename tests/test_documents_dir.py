"""B31: PowerShell loads its profile from the user's REAL Documents folder, which is often redirected to
OneDrive. Writing the hook to ~/Documents then means PowerShell never loads it, and `sm status` would
still say "installed". These tests never touch the real profile."""
import os
from unittest.mock import patch

import pytest

import importlib

install = importlib.import_module("shellmate.cli.commands.install")      # the package re-exports the click
uninstall = importlib.import_module("shellmate.cli.commands.uninstall")  # Commands under the same names

PROFILE_ID = "5E6C858F-0E22-4760-9AFE-EA3317B67173"
DOCUMENTS_ID = "FDD39AD0-238F-46AF-ADB4-6C85480369C7"


def _fake_known_folder(profile, documents):
    table = {PROFILE_ID: profile, DOCUMENTS_ID: documents}
    return lambda folder_id: table.get(folder_id.strip("{}").upper())


def test_a_redirected_documents_folder_is_used(tmp_path):
    home = str(tmp_path / "u")
    onedrive_docs = str(tmp_path / "u" / "OneDrive" / "Documents")
    with patch.object(install.sys, "platform", "win32"), \
         patch("os.path.expanduser", return_value=home), \
         patch.object(install, "_windows_known_folder", _fake_known_folder(home, onedrive_docs)):
        paths = install._get_rc_file("powershell")
    assert paths == [
        os.path.join(onedrive_docs, "PowerShell", "Microsoft.PowerShell_profile.ps1"),
        os.path.join(onedrive_docs, "WindowsPowerShell", "Microsoft.PowerShell_profile.ps1"),
    ]


def test_uninstall_looks_in_the_same_place_as_install(tmp_path):
    home = str(tmp_path / "u")
    onedrive_docs = str(tmp_path / "u" / "OneDrive" / "Documents")
    with patch.object(install.sys, "platform", "win32"), \
         patch.object(uninstall.sys, "platform", "win32"), \
         patch("os.path.expanduser", return_value=home), \
         patch.object(install, "_windows_known_folder", _fake_known_folder(home, onedrive_docs)):
        assert uninstall._get_rc_file("powershell") == install._get_rc_file("powershell")


def test_a_fake_home_never_reaches_the_real_profile(tmp_path):
    """Tests (and `HOME=` overrides) point the home elsewhere: the real Documents must NOT be used."""
    fake_home = str(tmp_path / "fake")
    real_profile = str(tmp_path / "real-user")
    real_docs = str(tmp_path / "real-user" / "OneDrive" / "Documents")
    with patch.object(install.sys, "platform", "win32"), \
         patch("os.path.expanduser", return_value=fake_home), \
         patch.object(install, "_windows_known_folder", _fake_known_folder(real_profile, real_docs)):
        paths = install._get_rc_file("powershell")
    assert all(p.startswith(fake_home) for p in paths), paths
    assert not any(real_docs in p for p in paths)


def test_when_the_api_says_nothing_the_plain_documents_folder_is_used(tmp_path):
    home = str(tmp_path / "u")
    with patch.object(install.sys, "platform", "win32"), \
         patch("os.path.expanduser", return_value=home), \
         patch.object(install, "_windows_known_folder", lambda folder_id: None):
        assert install._get_rc_file("powershell")[0] == os.path.join(home, "Documents", "PowerShell", "Microsoft.PowerShell_profile.ps1")


def test_non_windows_never_calls_the_windows_api(tmp_path):
    with patch.object(install.sys, "platform", "linux"), \
         patch.object(install, "_windows_known_folder", side_effect=AssertionError("must not be called")):
        assert install._get_rc_file("bash")
        install._documents_dir()


@pytest.mark.skipif(os.name != "nt", reason="the real API only exists on Windows")
def test_the_real_api_returns_an_existing_folder_for_the_real_user():
    from shellmate.cli.commands.install import _windows_known_folder

    docs = _windows_known_folder(DOCUMENTS_ID)
    assert docs and os.path.isdir(docs), docs
