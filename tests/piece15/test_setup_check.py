"""Piece 15: what /second-nature:setup checks and offers (cross-platform 2)."""
import json

import pytest

import setup
from p15help import WINDOWS, fake_program


def test_check_marks_needed_and_optional_parts(monkeypatch, capsys):
    """Guards: setup says "ready" while the memory home is missing, or calls
    an optional extra (Obsidian, jobs) a failure."""
    monkeypatch.setattr(setup, 'PARTS', (
        ('Python', 'runs', True, lambda: True),
        ('memory home', 'where', True, lambda: False),
        ('Obsidian', 'notes', False, lambda: False)))
    assert setup.check() == 6
    assert capsys.readouterr().out.splitlines() == [
        'ok: Python · runs', 'missing: memory home · where', 'optional: Obsidian · notes']
    monkeypatch.setattr(setup, 'PARTS', (('Obsidian', 'notes', False, lambda: False),))
    assert setup.check() == 0


@pytest.mark.skipif(WINDOWS, reason='fake programs are sh scripts')
@pytest.mark.parametrize('kind, program, command', [
    ('mac', 'brew', 'brew install --cask obsidian'),
    ('windows', 'winget', 'winget install --id Obsidian.Obsidian -e --source winget '
                          '--accept-package-agreements --accept-source-agreements'),
    ('linux', 'flatpak', 'flatpak install -y flathub md.obsidian.Obsidian'),
])
def test_obsidian_is_offered_the_standard_way_per_system(tmp_path, monkeypatch, as_system,
                                                         kind, program, command):
    """Guards: setup offers an install command that does not exist on this
    system, or none where the standard one is there."""
    as_system(kind)
    fake_program(tmp_path, program, 'exit 0')
    monkeypatch.setenv('PATH', str(tmp_path))
    assert setup.obsidian_install_command() == command
    monkeypatch.setenv('PATH', str(tmp_path / 'none'))
    assert setup.obsidian_install_command() is None


@pytest.mark.skipif(WINDOWS, reason='fake programs are sh scripts')
def test_obsidian_installed_is_found_per_system(tmp_path, monkeypatch, as_system):
    """Guards: setup offers to install Obsidian to a person who already has
    it (on Linux on the PATH, on Windows in its own install folder)."""
    as_system('linux')
    monkeypatch.setenv('PATH', str(tmp_path / 'none'))
    assert setup.obsidian_app() is None
    fake_program(tmp_path / 'bin', 'obsidian', 'exit 0')
    monkeypatch.setenv('PATH', str(tmp_path / 'bin'))
    assert setup.obsidian_app() == str(tmp_path / 'bin' / 'obsidian')
    as_system('windows')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    assert setup.obsidian_app() is None
    exe = tmp_path / 'local' / 'Programs' / 'Obsidian' / 'Obsidian.exe'
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b'')
    assert setup.obsidian_app() == str(exe)


def test_add_vault_writes_nothing_when_the_list_is_not_found(tmp_path, monkeypatch, capsys, as_system):
    """Guards: on a system where obsidian.json is not where we guessed,
    setup writes a vault list file Obsidian never made."""
    as_system('linux')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'xdg'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('SECOND_NATURE_HOME', str(tmp_path / 'mem'))
    assert setup.add_vault() == 6
    assert 'Open folder as vault' in capsys.readouterr().out
    assert not (tmp_path / 'xdg').exists() and not (tmp_path / '.config').exists()


def test_vault_list_check_needs_the_memory_home_in_the_list(tmp_path, monkeypatch):
    """Guards: a person who already has Obsidian is told the memory home is
    listed because Obsidian's list exists, so setup never adds it.

    Given a list holding another vault, the check says no; once the memory
    home is in the list, it says yes."""
    memory = tmp_path / 'memory'
    memory.mkdir()
    config = tmp_path / 'obsidian.json'
    config.write_text('{"vaults": {"a": {"path": "/somewhere/else"}}}')
    monkeypatch.setattr(setup.home, 'obsidian_config', lambda: config)
    monkeypatch.setattr(setup.home, 'find_home', lambda: memory)
    assert setup.home_listed() is False
    config.write_text(json.dumps({'vaults': {'a': {'path': str(memory)}}}))
    assert setup.home_listed() is True
