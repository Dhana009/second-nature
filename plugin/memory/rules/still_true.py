"""The monthly "still true?" list of core files (decision 0014).

A core file cannot be checked against anything, so the person is asked. A core
file's last confirmation is its last change in the home's git, or the person's
yes to "still true?" (confirm-core), whichever is newer; confirmations are kept
in <home>/core/.confirmed.json ({name: ISO time}), committed by the door.
Files not confirmed for stillTrueMonths are listed at session start at most
once a month; <home>/health/.still-true.json keeps the month last listed.
Age alone never hides or deletes anything.
"""
import datetime
import json

from files import replace_with_retry
import layout
import gitcmd
from record import core

CONFIRMED = '.confirmed.json'
_STATE = (layout.HEALTH, '.still-true.json')


def confirmed_path(home):
    """Returns the file keeping the person's still-true confirmations."""
    return home / layout.CORE_MACHINE / CONFIRMED


def _confirmations(home):
    """Returns {core file name: when the person last confirmed it, epoch
    seconds}."""
    try:
        kept = json.loads(confirmed_path(home).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    found = {}
    for name, when in (kept.items() if isinstance(kept, dict) else ()):
        try:
            found[name] = datetime.datetime.fromisoformat(when).timestamp()
        except (TypeError, ValueError):
            continue
    return found


_MARK = '\x01'


def _last_changes(home):
    """Returns {path: epoch seconds of its last commit} for the core folder.

    One git call for every file: the log lists newest commits first, so the
    first time a path is seen is its last change.
    """
    out = gitcmd.run_git(home, '-c', 'core.quotepath=off', 'log',
                         f'--format={_MARK}%ct', '--name-only', '--',
                         layout.RULES)
    found = {}
    stamp = 0.0
    for line in out.splitlines():
        if line.startswith(_MARK):
            stamp = float(line[len(_MARK):])
        elif line.strip():
            found.setdefault(line.strip(), stamp)
    return found


def last_confirmed_all(home, names):
    """Returns {name: when it was last confirmed, epoch seconds} for names.

    A file's last confirmation is its last commit (or its modification time
    when it was never committed) or the person's yes, whichever is newer.
    """
    changes = _last_changes(home)
    confirmed = _confirmations(home)
    found = {}
    for name in names:
        path = core.path_for(home, name)
        changed = changes.get(path.relative_to(home).as_posix())
        if changed is None:
            changed = path.stat().st_mtime
        found[name] = max(changed, confirmed.get(name, 0.0))
    return found


def months_before(now, months):
    """Returns the moment months calendar months before now."""
    total = now.year * 12 + now.month - 1 - months
    year, month = divmod(total, 12)
    day = min(now.day, 28)
    return now.replace(year=year, month=month + 1, day=day)


def due(home, months, now):
    """Returns [(name, last confirmed as a date)] not confirmed for months.

    Args:
        home: the memory home.
        months: stillTrueMonths.
        now: an aware datetime.
    """
    cutoff = months_before(now, months).timestamp()
    found = []
    names = core.names(home)
    for name, when in last_confirmed_all(home, names).items():
        if when < cutoff:
            day = datetime.datetime.fromtimestamp(when).date().isoformat()
            found.append((name, day))
    return found


def take_monthly(home, months, now):
    """Returns the files to ask about now: those due, once a month.

    Nothing is listed when the list was already shown this month; when
    something is listed, the month is kept.
    """
    state = home.joinpath(*_STATE)
    month = now.strftime('%Y-%m')
    try:
        shown = json.loads(state.read_text(encoding='utf-8')).get('month')
    except (OSError, ValueError, AttributeError):
        shown = None
    if shown == month:
        return []
    found = due(home, months, now)
    if found:
        state.parent.mkdir(parents=True, exist_ok=True)
        temporary = state.with_name(state.name + '.tmp')
        temporary.write_text(json.dumps({'month': month}), encoding='utf-8')
        replace_with_retry(temporary, state)
    return found


def confirm(home, name, at):
    """Keeps the person's confirmation that core file name is still true; its
    path."""
    path = confirmed_path(home)
    try:
        kept = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        kept = {}
    kept = dict(kept if isinstance(kept, dict) else {}, **{name: at})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept, ensure_ascii=False, indent=2,
                               sort_keys=True) + '\n', encoding='utf-8')
    return path
