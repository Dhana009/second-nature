"""Which system this is, and how to name the running Python (piece 15,
docs/design/cross-platform.md).

name() is 'mac', 'linux' or 'windows'. SECOND_NATURE_SYSTEM overrides it, for
tests only, so each system's way can be checked on any machine.
"""
import os
import shutil
import sys
from pathlib import Path

SYSTEM_ENV = 'SECOND_NATURE_SYSTEM'
MAC, LINUX, WINDOWS = 'mac', 'linux', 'windows'


def name():
    """Returns 'mac', 'linux' or 'windows'."""
    chosen = os.environ.get(SYSTEM_ENV)
    if chosen in (MAC, LINUX, WINDOWS):
        return chosen
    if sys.platform == 'darwin':
        return MAC
    if sys.platform.startswith(('win', 'cygwin', 'msys')):
        return WINDOWS
    return LINUX


def python_command():
    """The running Python as a command word: quoted, with '/' (Windows
    paths too), so a line the agent runs in its Bash tool works anywhere."""
    return f'"{Path(sys.executable).as_posix()}"'


def program_command(program):
    """The command line that runs a plugin program with this Python."""
    return f'{python_command()} "{Path(program).as_posix()}"'



def claude_program(value):
    """The claude program for an unattended run: the setting, expanded, when
    that file exists; else claude on the PATH (claude.exe or claude.cmd on
    Windows); else the setting as it is, so the run fails and says so."""
    chosen = os.path.expanduser(str(value))
    if os.path.exists(chosen):
        return chosen
    return shutil.which('claude') or chosen
