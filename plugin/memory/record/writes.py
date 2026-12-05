"""Each session's memory writes, so the person can see and undo them (0007).

One file per write: <home>/writes/<session>/<id>.json, holding the id, the
action (saved, replaced, held, promoted, forgotten, or skill for a skill
saved), the subject, the text, the fact or skill file (relative to the
home), the session, when, and whether it was undone.
It is committed in the same commit as the write itself.
"""
import json
import re

import layout
from record import ids

WRITES_FOLDER = layout.WRITES
SAVED = 'saved'
REPLACED = 'replaced'
HELD = 'held'
PROMOTED = 'promoted'
FORGOTTEN = 'forgotten'
SKILL = 'skill'


def _folder(home, session):
    """Returns the folder holding one session's writes."""
    name = re.sub(r'[^A-Za-z0-9_-]+', '-', session).strip('-') or 'unknown'
    return home / WRITES_FOLDER / name


def new(home, session, entry):
    """Writes one write's record; returns its path.

    Args:
        home: the memory home.
        session: the session that wrote.
        entry: the record: id, action, subject, text, path, at, and what
            undo needs.
    """
    path = _folder(home, session) / (ids.check(entry['id']) + '.json')
    record = dict(entry, session=session, undone=None)
    save(path, record)
    return path


def save(path, record):
    """Writes a write's record to path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n',
                    encoding='utf-8')


def load(home, ident):
    """Returns (record, its path) for write ident, or (None, None)."""
    for path in (home / WRITES_FOLDER).glob(f'*/{ids.check(ident)}.json'):
        return json.loads(path.read_text(encoding='utf-8')), path
    return None, None


def for_path(home, relative):
    """Returns the paths of every write record, any session, about a file."""
    found = []
    for path in sorted((home / WRITES_FOLDER).glob('*/*.json')):
        record = json.loads(path.read_text(encoding='utf-8'))
        if record.get('path') == relative:
            found.append(path)
    return found


def for_session(home, session):
    """Returns one session's writes not undone, oldest first."""
    folder = _folder(home, session)
    records = [json.loads(path.read_text(encoding='utf-8'))
               for path in folder.glob('*.json')]
    return sorted((r for r in records if not r.get('undone')),
                  key=lambda r: (r.get('at') or '', r['id']))
