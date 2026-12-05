"""Piece 15: replacing a file another process holds open (cross-platform 3.5)."""
import os

import pytest

import files


def test_windows_tries_again_while_the_file_is_held(tmp_path, monkeypatch, as_system):
    """Guards: on Windows a heartbeat or notes write fails outright because
    another hook of the same session has the file open for a moment."""
    as_system('windows')
    monkeypatch.setattr(files, 'PAUSE_SECONDS', 0)
    calls = []
    real = os.replace

    def flaky(source, target):
        calls.append(target)
        if len(calls) < 3:
            raise PermissionError('in use')
        real(source, target)
    monkeypatch.setattr(files.os, 'replace', flaky)
    source, target = tmp_path / 'a.tmp', tmp_path / 'a.json'
    source.write_text('new', encoding='utf-8')
    files.replace_with_retry(source, target)
    assert target.read_text(encoding='utf-8') == 'new' and len(calls) == 3


def test_mac_and_linux_do_not_hide_a_failure(tmp_path, monkeypatch, as_system):
    """Guards: on Mac or Linux a real write failure is retried and hidden
    instead of surfacing at once, as it did before piece 15."""
    as_system('linux')
    calls = []

    def failing(source, target):
        calls.append(target)
        raise PermissionError('denied')
    monkeypatch.setattr(files.os, 'replace', failing)
    with pytest.raises(PermissionError):
        files.replace_with_retry(tmp_path / 'a', tmp_path / 'b')
    assert len(calls) == 1
