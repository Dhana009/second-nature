"""Shared test setup: puts tests/ on the path for notes.py (layout 1 helpers),
and gives the whole test run its own HOME.

Guards: a test's door makes a new memory home and adds it to the real
Obsidian vault list (~/Library/Application Support/obsidian/obsidian.json),
with a dated backup each time. Found 2026-12-05: test runs had added 357
temporary homes and 1,975 backups to the owner's real list. With HOME a
temporary folder from the start of the run (before any fixture, module
ones included), the door finds no obsidian.json and writes nothing there.
"""
import os
import tempfile
from pathlib import Path


def pytest_configure(config):
    """HOME is a temporary folder for the whole run; git keeps working
    (name and email from a temporary global config)."""
    del config
    home = Path(tempfile.mkdtemp(prefix='second-nature-test-home-'))
    (home / '.gitconfig').write_text(
        '[user]\n\tname = Test\n\temail = test@example.invalid\n'
        '[init]\n\tdefaultBranch = main\n', encoding='utf-8')
    os.environ['HOME'] = str(home)
