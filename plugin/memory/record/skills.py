"""Skill files: how to do a recurring job, written by agents (decision 0031).

<home>/skills/<name>.md, in the fact file format (header, text, '## History'
with one JSON line per older value) with its own header: name, source, the
task that succeeded or the person's word, session, created, status ('trial' at
first; at trial_until 'kept' or 'retire proposed' by the person's correction
counts, rules/skill_trial.py; 'retired' once undone or retired on the person's
yes) and trial_until (created + skillTrialDays). A skill on trial, kept, or
proposed for retirement is a current skill.
"""
import re

import layout
from record import facts

SKILLS_FOLDER = layout.SKILLS
TRIAL = 'trial'
KEPT = 'kept'
# The trial ended with more matching corrections; the person's yes retires it.
RETIRE_PROPOSED = 'retire proposed'
RETIRED = facts.RETIRED
# The statuses of a skill listed at session start and given by get-skill.
CURRENT = (TRIAL, KEPT, RETIRE_PROPOSED)
FIELDS = ('name', 'source', 'task', 'from_person', 'session', 'created',
          'status', 'trial_until')
# The quote field of skills written before piece 14, read as from_person.
OLD_QUOTE_FIELD = 'from_dj'
_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]*$')


def check_name(name):
    """Returns name when it is a plain skill name.

    Raises:
        ValueError: the name holds capitals, spaces, folders or odd marks.
    """
    if not _NAME.match(name or '') or len(name) > 80:
        raise ValueError(f'"{name}" is not a skill name: use a-z, 0-9, '
                         '".", "_" and "-"')
    return name


def path_for(home, name):
    """Returns the file of skill name."""
    return home / SKILLS_FOLDER / f'{check_name(name)}.md'


def write(path, header, text, history=()):
    """Writes one skill file."""
    facts.write(path, header, text, history, FIELDS)


def read_full(path):
    """Reads one skill file: (header, text, history).

    A skill written before piece 14 names its quote from_dj; it is read as
    from_person (OLD_QUOTE_FIELD).
    """
    header, text, history = facts.read_full(path)
    if OLD_QUOTE_FIELD in header:
        old = header.pop(OLD_QUOTE_FIELD)
        if header.get('from_person') is None:
            header['from_person'] = old
    return header, text, history


def replaced(old, header, text, date, write_id):
    """Returns the skill after a new text replaces it; the old one is kept.

    The old text and its whole header go into history, marked with the
    write that replaced them, so undo can bring them back.
    """
    old_header, old_text, older = old
    kept = {'value': old_text, 'status': f'replaced {date}',
            'write': write_id, 'header': old_header}
    return header, text, [*older, kept]


def undone(old, write_id, date):
    """Returns the skill after write write_id is taken back.

    The text that write replaced is current again; a skill that write
    created is retired (kept, no longer listed).
    """
    header, text, older = old
    prior = next((e for e in older if e.get('write') == write_id), None)
    if prior is None:
        return dict(header, status=RETIRED), text, older
    rest = [e for e in older if e is not prior]
    gone = {'value': text, 'status': f'undone {date}', 'header': header}
    return prior['header'], prior['value'], [*rest, gone]


def current(home):
    """Returns [(name, text)] of every current skill, by name."""
    found = []
    for path in sorted((home / SKILLS_FOLDER).glob('*.md')):
        header, text, _ = read_full(path)
        if header.get('status') in CURRENT:
            found.append((header.get('name') or path.stem, text))
    return found


def first_line(text):
    """Returns the first line of a skill that holds words."""
    return next((line.strip() for line in text.splitlines()
                 if line.strip()), '')
