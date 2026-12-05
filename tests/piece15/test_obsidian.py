"""Piece 15: Obsidian's vault list and process, per system (cross-platform 3.2, 3.3)."""
from pathlib import Path

import pytest

import home
from p15help import WINDOWS, fake_program


def test_the_mac_list_is_unchanged_even_with_xdg_set(monkeypatch, as_system):
    """Guards: the owner's Mac looking somewhere new for obsidian.json (an
    XDG folder first) and adding his vault to the wrong list."""
    as_system('mac')
    monkeypatch.setenv('XDG_CONFIG_HOME', '/elsewhere')
    assert home.obsidian_places() == [
        Path.home() / 'Library/Application Support/obsidian/obsidian.json',
        Path.home() / '.config/obsidian/obsidian.json']


def test_linux_and_windows_look_in_obsidians_own_folder(monkeypatch, as_system):
    """Guards: on Linux or Windows the memory home is never added to Obsidian
    because the list is looked for in the Mac's folder."""
    as_system('linux')
    monkeypatch.setenv('XDG_CONFIG_HOME', '/xdg')
    assert home.obsidian_places()[0] == Path('/xdg/obsidian/obsidian.json')
    as_system('windows')
    monkeypatch.setenv('APPDATA', '/appdata')
    assert home.obsidian_places() == [Path('/appdata/Obsidian/obsidian.json')]


@pytest.mark.skipif(WINDOWS, reason='a fake tasklist is an sh script')
def test_windows_sees_obsidian_running_by_tasklist(tmp_path, monkeypatch, as_system):
    """Guards: on Windows (no pgrep) the vault list is written while Obsidian
    is open, which Obsidian then overwrites."""
    as_system('windows')
    bin_dir = tmp_path / 'bin'
    fake_program(bin_dir, 'tasklist', 'echo \'"Obsidian.exe","4242","Console","1","200,000 K"\'')
    monkeypatch.setenv('PATH', str(bin_dir) + ':/usr/bin:/bin')
    assert home.obsidian_running() is True
    fake_program(bin_dir, 'tasklist', 'echo "INFO: No tasks are running which match the specified criteria."')
    assert home.obsidian_running() is False
