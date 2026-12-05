"""Ids for what the person answers or undoes: core proposals, held values,
writes.

An id is the second it was made and six random hex digits, such as
20261203-101500-a1b2c3: short enough for the person to type ("yes <id>", "undo
<id>"), and a message can be searched for ids without mistaking a word for one.
"""
import datetime
import re
import secrets

_ID = r'\d{8}-\d{6}-[0-9a-f]{6}'
_WHOLE = re.compile(f'^{_ID}$')
_ANYWHERE = re.compile(f'(?<![0-9a-f-]){_ID}(?![0-9a-f-])')


def new_id():
    """Returns a new id: the time now and six random hex digits."""
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    return f'{stamp}-{secrets.token_hex(3)}'


def check(ident):
    """Returns ident when it is an id.

    Raises:
        ValueError: ident is not an id, so it cannot name a file.
    """
    if not isinstance(ident, str) or not _WHOLE.match(ident):
        raise ValueError(f'"{ident}" is not an id')
    return ident


def found_in(text):
    """Returns each id written in text, in order, with where it starts."""
    return [(found.group(0), found.start())
            for found in _ANYWHERE.finditer(text)]
