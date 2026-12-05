"""Piece 15 fixtures; shared helpers live in p15help.py."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p15help  # noqa: E402,F401  pylint: disable=wrong-import-position,unused-import


@pytest.fixture
def as_system(monkeypatch):
    """Judges as the given system (SECOND_NATURE_SYSTEM)."""
    def choose(name):
        monkeypatch.setenv('SECOND_NATURE_SYSTEM', name)
    return choose
