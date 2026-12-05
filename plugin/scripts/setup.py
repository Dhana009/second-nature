"""What /second-nature:setup checks and does, with the plugin's own Python
(docs/design/cross-platform.md 2, piece 15). hook.sh runs it.

    <python> setup.py check        one line per part: ok: / missing: /
                                   optional:,
                                   then "<name> · <what it is for>"; exit 0 when
                                   every required part is ok, else 6
    <python> setup.py home         makes the memory home when it is missing
                                   (the door's core action makes it); prints
                                   "memory home: <path>" (exit 0) or
                                   "refused: <why>" (exit 6)
    <python> setup.py obsidian     whether the Obsidian app is installed, and
                                   the command that installs it on this system
    <python> setup.py add-vault    adds the memory home to Obsidian's vault
                                   list,
                                   by the existing rule (only while Obsidian is
                                   closed; nothing written when the list is not
                                   found)

Nothing here installs anything: the skill runs an install command only after
the person's yes.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
MEMORY = PLUGIN / 'memory'
DOOR = MEMORY / 'door.py'
sys.path.insert(0, str(MEMORY))
sys.path.insert(0, str(PLUGIN / 'jobs'))
import home  # noqa: E402  pylint: disable=wrong-import-position
import settings  # noqa: E402  pylint: disable=wrong-import-position
import system  # noqa: E402  pylint: disable=wrong-import-position
import write_jobs  # noqa: E402  pylint: disable=wrong-import-position

OBSIDIAN_PAGE = 'https://obsidian.md/download'
_SECONDS = 20


def _runs(command):
    """True when the command runs and exits 0 (never through a shell)."""
    try:
        done = subprocess.run(command, capture_output=True, check=False,
                              timeout=_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def python_ok():
    """The running Python has sqlite3 with FTS5."""
    try:
        import sqlite3  # pylint: disable=import-outside-toplevel
        sqlite3.connect(':memory:').execute(
            'CREATE VIRTUAL TABLE t USING fts5(x)')
    except Exception:  # pylint: disable=broad-except
        return False
    return True


def git_ok():
    """git runs. On a Mac only after xcode-select -p: without the Command
    Line Tools, /usr/bin/git is a stand-in that opens an install dialog."""
    if system.name() == system.MAC and not _runs(['xcode-select', '-p']):
        return False
    return bool(shutil.which('git')) and _runs(['git', '--version'])


def git_fix():
    """What the person can do when git is missing."""
    kind = system.name()
    if kind == system.MAC:
        return 'xcode-select --install (the Command Line Tools bring git)'
    if kind == system.WINDOWS:
        return ('winget install --id Git.Git -e --source winget '
                '(Git for Windows)')
    return "the system's package manager, for example: sudo apt install git"


def home_ok():
    """The memory home exists and is one."""
    try:
        return home.is_memory_home(home.find_home())
    except Exception:  # pylint: disable=broad-except
        return False


def home_listed():
    """The memory home is one of the vaults in Obsidian's list (not only
    that the list exists)."""
    try:
        data = home._vaults(home.obsidian_config())  # pylint: disable=protected-access
        if data is None:
            return False
        def same(path):
            return os.path.normcase(os.path.realpath(str(path)))
        wanted = same(home.find_home())
        return any(same(v.get('path', '')) == wanted
                   for v in data['vaults'].values() if isinstance(v, dict))
    except Exception:  # pylint: disable=broad-except
        return False


def obsidian_app():
    """Where the Obsidian app is installed, or None."""
    kind = system.name()
    if kind == system.MAC:
        for place in (Path('/Applications/Obsidian.app'),
                      Path.home() / 'Applications' / 'Obsidian.app'):
            if place.exists():
                return str(place)
        if shutil.which('mdfind'):
            try:
                done = subprocess.run(
                    ['mdfind', "kMDItemCFBundleIdentifier == 'md.obsidian'"],
                    capture_output=True, text=True, check=False,
                    timeout=_SECONDS)
                found = done.stdout.strip().splitlines()
                if found:
                    return found[0]
            except (OSError, subprocess.SubprocessError):
                pass
        return None
    if kind == system.WINDOWS:
        base = (os.environ.get('LOCALAPPDATA')
                or str(Path.home() / 'AppData' / 'Local'))
        place = Path(base) / 'Programs' / 'Obsidian' / 'Obsidian.exe'
        return str(place) if place.exists() else None
    found = shutil.which('obsidian')
    if found:
        return found
    if shutil.which('flatpak') and _runs(
            ['flatpak', 'info', 'md.obsidian.Obsidian']):
        return 'flatpak md.obsidian.Obsidian'
    if shutil.which('snap') and _runs(['snap', 'list', 'obsidian']):
        return 'snap obsidian'
    return None


def obsidian_install_command():
    """The standard install command on this system, or None when only the
    download page is left."""
    kind = system.name()
    if kind == system.MAC and shutil.which('brew'):
        return 'brew install --cask obsidian'
    if kind == system.WINDOWS and shutil.which('winget'):
        return ('winget install --id Obsidian.Obsidian -e --source winget '
                '--accept-package-agreements --accept-source-agreements')
    if kind == system.LINUX and shutil.which('flatpak'):
        return 'flatpak install -y flathub md.obsidian.Obsidian'
    return None


def jobs_ok():
    """Every job file of this system is there (shares/launchd on a Mac,
    systemd units on Linux, Task Scheduler files on Windows)."""
    kind = system.name()
    dest = write_jobs.default_dest(kind)
    return all(path.exists() for path in write_jobs.files_for(kind, dest))


def speech_ok():
    """ffmpeg and one speech tool are there."""
    ffmpeg = shutil.which(str(settings.read_setting('ffmpegCommand')))
    whisper = shutil.which(str(settings.read_setting('whisperCommand')))
    tools = Path(os.path.expanduser(
        str(settings.read_setting('speechToolsDir'))))
    fluid = (tools / '.build' / 'release' / 'fluidaudiocli').exists()
    return bool(ffmpeg) and (fluid or bool(whisper))


def claude_ok():
    """The claude program the nightly jobs run is there."""
    program = system.claude_program(settings.read_setting('claudeCommand'))
    return Path(program).exists()


def notify_ok():
    """The watchdog has a notify command on this system."""
    sys.path.insert(0, str(PLUGIN / 'watchdog'))
    import watchdog  # noqa: E402  pylint: disable=import-outside-toplevel,import-error
    command = watchdog.notify_command()
    return bool(command) and bool(shutil.which(command[0]))


# name, what it is for, required, the check
PARTS = (
    ('Python', 'runs every part (sqlite3 with FTS5)', True, python_ok),
    ('git', 'the memory home is a git folder', True, git_ok),
    ('memory home', 'where the memory lives', True, home_ok),
    ('Obsidian', 'read the memory as linked notes and a graph', False,
     lambda: obsidian_app() is not None),
    ('Obsidian vault list', 'the memory home listed in Obsidian', False,
     home_listed),
    ('scheduled jobs', 'the watchdog, the nightly sweep, the share inbox',
     False, jobs_ok),
    ('ffmpeg and a speech tool', 'voice notes in the share inbox', False,
     speech_ok),
    ('claude', 'nightly chat summaries and share prep', False, claude_ok),
    ('notifications', 'the watchdog telling you a job stopped', False,
     notify_ok),
)


def check():
    """Prints one line per part; 0 when the required parts are ok, else 6."""
    bad = False
    for name, what, required, test in PARTS:
        try:
            ok = test()
        except Exception:  # pylint: disable=broad-except
            ok = False
        word = 'ok' if ok else ('missing' if required else 'optional')
        line = f'{word}: {name} · {what}'
        if not ok and name == 'git':
            line += f' (fix: {git_fix()})'
        print(line)
        bad = bad or (required and not ok)
    return 6 if bad else 0


def make_home():
    """Makes the memory home by the door's core action; prints where."""
    try:
        done = subprocess.run([sys.executable, str(DOOR), 'core'],
                              capture_output=True, text=True, check=False,
                              timeout=60)
        answer = json.loads(done.stdout or '{}')
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        print(f'refused: the door did not answer ({error})')
        return 6
    if not isinstance(answer, dict) or answer.get('ok') is not True:
        why = answer.get('error') if isinstance(answer, dict) else None
        said = (done.stderr or 'the door said no').strip()[-300:]
        print(f'refused: {why or said}')
        return 6
    print(f'memory home: {Path(home.find_home()).as_posix()}')
    return 0


def obsidian():
    """Says whether Obsidian is installed, and how to install it."""
    found = obsidian_app()
    if found:
        print(f'installed: Obsidian ({found})')
        return 0
    command = obsidian_install_command()
    if command:
        print(f'missing: Obsidian · install with: {command}')
    else:
        print(f'missing: Obsidian · download it from {OBSIDIAN_PAGE}')
    return 6


def add_vault():
    """Adds the memory home to Obsidian's list by home.add_to_obsidian."""
    where = home.find_home()
    done, why = home.add_to_obsidian(where)
    if done:
        print(f'listed: {Path(where).as_posix()} is in Obsidian\'s vault list')
        return 0
    if why == 'running':
        print('not yet: Obsidian is open; close it and run this again')
    else:
        print(home.MANUAL_STEP.format(home=Path(where).as_posix()))
    return 6


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    command = argv[0] if argv else 'check'
    actions = {'check': check, 'home': make_home, 'obsidian': obsidian,
               'add-vault': add_vault}
    return actions.get(command, check)()


if __name__ == '__main__':
    sys.exit(main())
