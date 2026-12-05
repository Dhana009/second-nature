"""What the per-message search showed: one line per message (piece 9).

<home>/sessions/.shown/<YYYY-MM-DD>.jsonl, one JSON line per message whose
strict search (the message hook's) gave results: {"at", "session",
"message", "shown": [{"subject", "kind", "scope", "text"}]}, the message and
each text cut at CHARS characters. The daily sweep reads it to ask the
person whether a line shown was useful or noise. Kept out of git with the
rest of sessions/ (the home's .gitignore); written only by the door's
search, and a write that fails never stops the search.
"""
import json

import layout

FOLDER = (layout.SESSIONS, '.shown')
CHARS = 300


def path_for(home, day):
    """The file of one day's records."""
    return home.joinpath(*FOLDER) / f'{day}.jsonl'


def _cut(text):
    flat = ' '.join(str(text or '').split())
    return flat if len(flat) <= CHARS else flat[:CHARS - 1] + '…'


def add(home, at, session, message, results):
    """Appends one message's record; at is an ISO time with offset."""
    path = path_for(home, str(at)[:10])
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {'at': at, 'session': session, 'message': _cut(message),
              'shown': [{'subject': r.get('subject'), 'kind': r.get('kind'),
                         'scope': r.get('scope'), 'text': _cut(r.get('text'))}
                        for r in results]}
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(record, ensure_ascii=False) + '\n')


def all_files(home):
    """Every day's record file."""
    return sorted(home.joinpath(*FOLDER).glob('*.jsonl'))


def rewrite(home, change):
    """Applies change to each message and shown text of every record (an
    erase scrubs them like the kept prompts); unreadable lines are kept."""
    for path in all_files(home):
        lines, changed = [], False
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                record = json.loads(line)
                record['message'] = change(record['message'])
                for shown in record['shown']:
                    shown['text'] = change(shown['text'])
                    shown['subject'] = change(shown['subject'] or '')
                new = json.dumps(record, ensure_ascii=False)
            except (ValueError, KeyError, TypeError, AttributeError):
                new = line
            changed = changed or new != line
            lines.append(new)
        if changed:
            path.write_text(''.join(f'{line}\n' for line in lines),
                            encoding='utf-8')


def numbered(home, day):
    """[(line number, record)] of one day's file, numbered by its raw
    lines (0 first), so a pointer stays right past an unreadable line."""
    try:
        lines = path_for(home, day).read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    found = []
    for number, line in enumerate(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and isinstance(record.get('shown'), list):
            found.append((number, record))
    return found


def record_at(home, day, number):
    """The record on raw line number of day's file, or None."""
    return dict(numbered(home, day)).get(number)


def for_day(home, day):
    """The records of one day, in order; unreadable lines are skipped."""
    try:
        lines = path_for(home, day).read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and isinstance(record.get('shown'), list):
            found.append(record)
    return found
