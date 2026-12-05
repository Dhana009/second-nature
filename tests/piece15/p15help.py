"""Shared helpers for piece 15 (Mac, Linux and Windows), imported by name
(p15help) so they never clash with another folder's conftest."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'plugin'
HOOK = PLUGIN / 'scripts' / 'hook.sh'
for folder in ('memory', 'jobs', 'scripts', 'watchdog'):
    if str(PLUGIN / folder) not in sys.path:
        sys.path.insert(0, str(PLUGIN / folder))

WINDOWS = sys.platform.startswith('win')



def fake_program(folder, name, body):
    """Writes an executable sh script named name in folder."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text('#!/bin/sh\n' + body + '\n', encoding='utf-8')
    path.chmod(0o755)
    return path

