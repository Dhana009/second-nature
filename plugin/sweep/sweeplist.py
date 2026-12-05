"""The sweep list on disk: <memoryHome>/.system/sweep/<day>.json, one a day.

A list holds the day's counts and its items. Each item says what it is, why
it is flagged and the recommended answer, and stays open until the person
answers it in /sweep; a skipped item stays open. A new day's list starts
with every item still open in the newest earlier list, so nothing waiting
is lost. An item's key names what it is about: an item whose key any list
already holds is not made again, so a question answered once is not asked
again. Lists are committed to the memory home's git under its write lock
(decision 0021), like every other memory file.
"""
import datetime
import json
import sys
from pathlib import Path

MEMORY = Path(__file__).resolve().parent.parent / 'memory'
if str(MEMORY) not in sys.path:
    sys.path.insert(0, str(MEMORY))
# pylint: disable=wrong-import-position
import home  # noqa: E402
import lock  # noqa: E402
import layout  # noqa: E402
import settings  # noqa: E402

FOLDER = layout.SWEEP
OPEN = 'open'
CLOSED = 'closed'
ON = 'on'


def get(name):
    """Returns one setting (plugin/memory/settings.py, decision 0034)."""
    return settings.read_setting(name)


def is_on(name):
    """Tells whether an on/off setting is on."""
    return str(get(name)).strip().lower() == ON


def now():
    """The local time now, to the second, with its offset."""
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def folder(memory):
    """The folder holding the sweep lists."""
    return memory / FOLDER


def path_for(memory, day):
    """The list file of one day."""
    return folder(memory) / f'{day}.json'


def days(memory):
    """Every day that has a list, oldest first."""
    found = []
    for path in folder(memory).glob('*.json'):
        try:
            datetime.date.fromisoformat(path.stem)
        except ValueError:
            continue
        found.append(path.stem)
    return sorted(found)


def load(memory, day):
    """The list of one day, or None when missing or unreadable."""
    try:
        data = json.loads(path_for(memory, day).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def newest(memory):
    """(day, list) of the newest list, or (None, None)."""
    for day in reversed(days(memory)):
        data = load(memory, day)
        if data is not None:
            return day, data
    return None, None


def open_items(data):
    """The items of a list still open."""
    return [item for item in (data or {}).get('items', [])
            if item.get('status') == OPEN]


def known_keys(memory):
    """Every item key any list holds, open or closed."""
    keys = set()
    for day in days(memory):
        for item in (load(memory, day) or {}).get('items', []):
            keys.add(item.get('key'))
    return keys


def render(data):
    """The file text of a list."""
    return json.dumps(data, ensure_ascii=False, indent=2) + '\n'


def save(memory, day, data, message):
    """Writes one day's list and commits it, under the home's write lock.

    The commit is skipped when the memory home is not a git folder yet.
    """
    path = path_for(memory, day)
    with lock.held(memory):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render(data), encoding='utf-8')
        if home.is_ready(memory):
            home.commit_all(memory, [path.relative_to(memory)], message)
    return path


def by_kind(items):
    """{kind: count} of items, in the order kinds first come."""
    counts = {}
    for item in items:
        counts[item['kind']] = counts.get(item['kind'], 0) + 1
    return counts


def kinds_text(items):
    """"3 rate, 2 fact" for items."""
    return ', '.join(f'{count} {kind}'
                     for kind, count in by_kind(items).items())
