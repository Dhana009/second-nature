"""Finds and sets up the memory home: a private git folder of plain files,
which is also an Obsidian vault (layout 1, docs/design/memory-layout.md,
"Setup for a new person").
"""
import datetime
import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import gitcmd
import layout
import settings
import system

HOME_ENV = 'SECOND_NATURE_HOME'
# The home before layout 1: kept when the setting was never changed and it
# already holds a memory home, so an existing person's memory does not move.
LEGACY_HOME = '~/.second-nature'
# Kept out of the record: the derived index (decision 0010), the lock file,
# the heartbeats (decision 0011) and the person's prompts of each session, kept
# by the message hook for save-skill --from-person (0031; episodes keep them).
IGNORED = layout.IGNORED
NEW = 'new'
LAYOUT = 'layout'
LEGACY = 'legacy'
REFUSED = 'refused'
# Files a folder may hold and still count as empty.
# layout.SYSTEM too: a hook's heartbeat can make <home>/.system/ before the
# door makes the home at the first session ever (found in piece 15); a folder
# holding only it is still a new home, not someone else's.
_NOISE = ('.DS_Store', 'Thumbs.db', 'desktop.ini', layout.SYSTEM)
# Obsidian's process name: 'Obsidian' on macOS, 'obsidian' on Linux,
# Obsidian.exe on Windows.
OBSIDIAN_PROCESSES = ('Obsidian', 'obsidian')
OBSIDIAN_WINDOWS_PROCESS = 'Obsidian.exe'
# The Mac's list, in this order (unchanged by piece 15). Obsidian's help
# names the settings folder per system (obsidian.md/help, "How Obsidian
# stores data"); that obsidian.json is in it on Linux and Windows is a
# guess: when it is not found, nothing is written (cross-platform 3.3).
OBSIDIAN_CONFIGS = ('Library/Application Support/obsidian/obsidian.json',
                    '.config/obsidian/obsidian.json')
OBSIDIAN_LISTED = f'{layout.HEALTH}/.obsidian-listed.json'
# The manual step is told once, at first use.
MANUAL_STEP_SHOWN = f'{layout.HEALTH}/.obsidian-step-told.json'
# Setup done on this machine (out of git, so a clone is set up again).
SET_UP = f'{layout.HEALTH}/.set-up.json'
MANUAL_STEP = ('second-nature: to read your memory in Obsidian, open '
               'Obsidian, choose "Open folder as vault", pick {home} and '
               'open Home.md.')


def is_memory_home(folder):
    """Tells whether folder holds a memory home (layout 1, or before it)."""
    return kind_of(folder)[0] in (LAYOUT, LEGACY)


def find_home():
    """Returns the memory home's path: SECOND_NATURE_HOME, else the setting.

    When the setting was never changed and ~/.second-nature already holds a
    memory home, that one is used; else the default (~/Second Nature).
    """
    chosen = os.environ.get(HOME_ENV)
    if not chosen:
        chosen = settings.read_setting('memoryHome')
        legacy = Path(LEGACY_HOME).expanduser()
        if not settings.is_set('memoryHome') and is_memory_home(legacy):
            chosen = str(legacy)
    return Path(chosen).expanduser().resolve()


def inside_vault(folder):
    """The folder above folder that is an Obsidian vault, or None."""
    for parent in Path(folder).resolve().parents:
        if (parent / layout.OBSIDIAN).is_dir():
            return parent
    return None


def _old_home(folder):
    """Tells whether folder is a memory home made before layout 1: it has
    facts/ and core/ (the design's definition)."""
    return (folder / 'facts').is_dir() and (folder / 'core').is_dir()


def kind_of(folder):
    """(kind, why) of a folder as a memory home: NEW (missing or empty),
    LAYOUT (on layout 1), LEGACY (today's home, to migrate), or REFUSED
    (another vault, any other non-empty folder, or inside a vault)."""
    folder = Path(folder)
    above = inside_vault(folder)
    if above is not None:
        return REFUSED, (f'{folder} is inside the Obsidian vault {above}: '
                         'choose an empty folder for the memory home')
    if not folder.exists() or all(p.name in _NOISE for p in folder.iterdir()):
        return NEW, None
    if layout.is_home(folder):
        return LAYOUT, None
    if _old_home(folder):
        return LEGACY, None
    what = ('an Obsidian vault' if (folder / layout.OBSIDIAN).is_dir()
            else 'a folder that is not empty')
    return REFUSED, (f'{folder} is {what}: second-nature writes nothing '
                     'there; choose an empty folder for the memory home')


def is_ready(home):
    """Tells whether home is already set up as a memory home on layout 1."""
    return (home / '.git').exists() and layout.is_home(home)


def create(home):
    """Makes home a memory home on layout 1: a git repository whose
    .gitignore keeps out IGNORED, .system/layout.json, Facts.base, the
    Everywhere and Rules hubs and .obsidian/'s three files.

    The caller holds the write lock; the caller writes Home.md and the
    hubs (memory_map) and commits them.

    Args:
        home: the memory home folder; it exists already and is empty.

    Returns:
        The files written, relative to home.
    """
    gitcmd.run_git(home, '-c', 'init.defaultBranch=main', 'init', '-q')
    (home / '.gitignore').write_text('\n'.join(IGNORED) + '\n',
                                     encoding='utf-8')
    written = [home / '.gitignore', layout.write_layout(home)]
    written += layout.add_absent(home)
    return [p.relative_to(home) for p in written]


def add_missing(home):
    """Makes a home on layout 1 that has no git (a copied folder) a git
    repository, adding only what is missing: git itself, a .gitignore when
    there is none, and the absent starter files. Overwrites nothing (not
    .gitignore, not layout.json). Returns the files added."""
    gitcmd.run_git(home, '-c', 'init.defaultBranch=main', 'init', '-q')
    added = []
    ignore = home / '.gitignore'
    if not ignore.exists():
        ignore.write_text('\n'.join(IGNORED) + '\n', encoding='utf-8')
        added.append(ignore)
    return added + layout.add_absent(home)


def commit(home, relative_path, message):
    """Commits one file of the memory home.

    Args:
        home: the memory home folder.
        relative_path: the file, relative to home.
        message: the commit message.
    """
    commit_all(home, [relative_path], message)


def _known(home, relative):
    """Tells whether a path is on disk or tracked by the home's git."""
    return ((home / relative).exists()
            or bool(gitcmd.run_git(home, 'ls-files', '--', relative).strip()))


def commit_all(home, relative_paths, message):
    """Commits files of the memory home in one commit, removals included.

    A path that is neither on disk nor tracked (a file never committed and
    now gone) has nothing to commit and is left out.

    Args:
        home: the memory home folder.
        relative_paths: the files, relative to home.
        message: the commit message.
    """
    paths = sorted({str(p) for p in relative_paths if _known(home, str(p))})
    if not paths:
        return
    gitcmd.run_git(home, 'add', '-A', '--', *paths)
    # A plain commit of what is staged: only the door stages files in the
    # home, under its write lock, so the staged files are these paths
    # (plus, at most, those of a door commit that was killed between its
    # add and its commit, which belong in the history too). A commit
    # naming paths rebuilds the whole tree three times, which on a large
    # memory made forget miss its 1 s (0035, piece 5f).
    if gitcmd.run_git(home, 'diff', '--cached', '--name-only').strip():
        gitcmd.run_git(home, 'commit', '-q', '-m', message)


# Obsidian's vault list ----------------------------------------------------

def obsidian_places():
    """The places Obsidian's vault list may be, on this system, in order."""
    kind = system.name()
    if kind == system.WINDOWS:
        appdata = os.environ.get('APPDATA')
        base = Path(appdata) if appdata else Path.home() / 'AppData' / 'Roaming'
        return [base / 'Obsidian' / 'obsidian.json']
    if kind == system.LINUX:
        places = []
        xdg = os.environ.get('XDG_CONFIG_HOME')
        if xdg:
            places.append(Path(xdg) / 'obsidian' / 'obsidian.json')
        places.append(Path.home() / '.config' / 'obsidian' / 'obsidian.json')
        return places
    return [Path.home() / place for place in OBSIDIAN_CONFIGS]


def obsidian_config():
    """Obsidian's vault list (obsidian.json in its settings folder): the
    first that exists, else the first place it would be."""
    places = obsidian_places()
    return next((p for p in places if p.is_file()), places[0])


def _obsidian_running_windows():
    """Tells whether Obsidian.exe runs now (tasklist, a Windows built-in)."""
    try:
        done = subprocess.run(
            ['tasklist', '/FI', f'IMAGENAME eq {OBSIDIAN_WINDOWS_PROCESS}',
             '/NH', '/FO', 'CSV'], capture_output=True, text=True,
            check=False, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return True  # unsure: do not write
    if done.returncode != 0:
        return True
    return f'"{OBSIDIAN_WINDOWS_PROCESS}"'.lower() in done.stdout.lower()


def obsidian_running():
    """Tells whether Obsidian runs now (by its process name: pgrep -x on
    macOS or Linux, which matches case and all; tasklist on Windows)."""
    if system.name() == system.WINDOWS:
        return _obsidian_running_windows()
    for name in OBSIDIAN_PROCESSES:
        try:
            done = subprocess.run(['pgrep', '-x', name], capture_output=True,
                                  check=False, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return True  # unsure: do not write
        if done.returncode == 0:
            return True
    return False


def _vaults(config):
    """The parsed list, or None when it is missing or unreadable."""
    try:
        data = json.loads(config.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get('vaults'), dict):
        return None
    return data


def add_to_obsidian(home):
    """Adds home to Obsidian's vault list, once, only while Obsidian is
    closed: a dated backup first, the list read again, one entry added,
    no other entry changed, written in one step (a temporary file renamed
    over it). Returns (done, why): done when home is listed now; else why
    not (running, missing, unreadable), to try at the next session start.
    """
    marker = home / OBSIDIAN_LISTED
    if marker.exists():
        return True, 'listed'
    config = obsidian_config()
    if _vaults(config) is None:
        return False, 'missing' if not config.exists() else 'unreadable'
    if obsidian_running():
        return False, 'running'
    data = _vaults(config)
    if any(isinstance(v, dict) and v.get('path') == str(home)
           for v in data['vaults'].values()):
        _mark_listed(marker)
        return True, 'listed'
    stamp = datetime.datetime.now().strftime('%Y-%m-%d-%H%M%S')
    shutil.copy2(config, config.with_name(f'{config.name}.{stamp}.bak'))
    data = _vaults(config)
    if data is None or obsidian_running():
        return False, 'running' if data is not None else 'unreadable'
    ident = secrets.token_hex(8)
    while ident in data['vaults']:
        ident = secrets.token_hex(8)
    data['vaults'][ident] = {'path': str(home), 'ts': int(time.time() * 1000)}
    temporary = config.with_name(f'.{config.name}.{os.getpid()}.tmp')
    temporary.write_text(json.dumps(data), encoding='utf-8')
    os.replace(temporary, config)
    _mark_listed(marker)
    return True, 'added'


def _mark_listed(marker):
    """Keeps that the vault was listed, so it is never added again."""
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({'at': datetime.datetime.now().astimezone()
                                  .isoformat(timespec='seconds')}) + '\n',
                      encoding='utf-8')
