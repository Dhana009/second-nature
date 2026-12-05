"""How a fact's value changes, keeping every old value (decision 0008).

Nothing is overwritten. A replaced, refused, withdrawn or undone value moves
into the file's history marked with what happened and the date, with its
own source, session and creation time; a value held as unsure waits there,
marked 'waiting' with its id, until the person answers. These functions only
work out the new (header, text, history); the door writes and commits them.
"""
import person
from record import facts

REPLACED = 'replaced'
WAITING = 'waiting'
REFUSED = 'refused'
WITHDRAWN = 'withdrawn'
UNDONE = 'undone'
RETIRED = 'retired'
_KEPT = ('source', 'session', 'created', 'kind')


def must_hold(old_header, new_source, unsure):
    """Tells whether a new value waits for the person instead of replacing.

    It waits when the agent is unsure the subjects match, or when the person
    said the current value and someone else says the new one.
    """
    return bool(unsure) or (person.is_person_source(old_header.get('source'))
                            and not person.is_person_source(new_source))


def _entry(header, text, status, date, write_id=None):
    """Returns the history entry keeping a value and where it came from."""
    entry = {'value': text, 'status': f'{status} {date}'}
    entry.update({field: header.get(field) for field in _KEPT})
    if write_id:
        entry['write'] = write_id
    return entry


def replaced(old, new_header, new_text, date, write_id):
    """Returns the fact after new_text replaces the current value.

    Args:
        old: (header, text, history) as the file holds them now.
        new_header: the new value's header.
        new_text: the new value.
        date: today, YYYY-MM-DD.
        write_id: the write that replaces, so undo can find the old value.
    """
    header, text, history = old
    status = RETIRED if header.get('status') == facts.RETIRED else REPLACED
    kept = _entry(header, text, status, date, write_id)
    # A core conflict still stands for the new value; any other mark (a
    # retired entry, one that needed a re-check) is cleared by a new value.
    status = (facts.NEEDS_CONFIRMATION
              if header.get('status') == facts.NEEDS_CONFIRMATION
              else facts.CURRENT)
    new = dict(new_header, subject=header['subject'], scope=header['scope'],
               project=header['project'], status=status)
    return new, new_text, [*history, kept]


def held(old, new_header, new_text, ident):
    """Returns the fact with new_text waiting for the person; current value
    stays."""
    header, text, history = old
    entry = {'value': new_text, 'status': WAITING, 'id': ident}
    entry.update({field: new_header.get(field) for field in _KEPT})
    return header, text, [*history, entry]


def waiting_value(history, ident):
    """Returns the value held as ident, or None."""
    for entry in history:
        if entry.get('status') == WAITING and entry.get('id') == ident:
            return entry
    return None


def apply_held(old, ident, date, write_id, last_checked):
    """Returns the fact after the person's yes: the held value replaces the
    current."""
    header, text, history = old
    entry = waiting_value(history, ident)
    rest = [e for e in history if e is not entry]
    new_header = dict(header, last_checked=last_checked,
                      **{field: entry.get(field) for field in _KEPT})
    return replaced((header, text, rest), new_header, entry['value'], date,
                    write_id)


def drop_held(old, ident, status, date):
    """Returns the fact after a held value is refused or withdrawn."""
    header, text, history = old
    marked = [dict(e, status=f'{status} {date}')
              if e.get('status') == WAITING and e.get('id') == ident else e
              for e in history]
    return header, text, marked


def undo_replace(old, write_id, date):
    """Returns the fact with the value write_id replaced current again.

    The value being taken back moves into history as undone.

    Raises:
        ValueError: the replaced value is not in the history.
    """
    header, text, history = old
    entry = next((e for e in history if e.get('write') == write_id
                  and str(e.get('status')).startswith(REPLACED)), None)
    if entry is None:
        raise ValueError('the replaced value is not in the history')
    rest = [e for e in history if e is not entry]
    back = dict(header, **{field: entry.get(field) for field in _KEPT})
    return back, entry['value'], [*rest, _entry(header, text, UNDONE, date)]


def retire(old, status=facts.RETIRED):
    """Returns the fact retired: kept whole, hidden from search and get."""
    header, text, history = old
    return dict(header, status=status), text, history
