"""When two shown entries disagree: the more specific wins, said aloud (0026).

- This project over everywhere: when a subject has a shown project entry and
  a shown everywhere entry with different text, the project entry is given,
  with the note naming the everywhere text it beat.
- The core over a fact: a fact whose subject is a core file's name (case and
  punctuation ignored) is overruled by the core: it carries the note, and is
  marked needs confirmation when saved (the door asks the person).
"""
import re

from record import core
from record import facts

PROJECT_WINS = "this project's entry wins over the everywhere entry: "
CORE_WINS = 'the core wins over this fact'


def _plain(name):
    """Returns a name without case or punctuation, for comparing."""
    return re.sub(r'[^a-z0-9]', '', name.lower())


def core_file_for(home, subject):
    """Returns the core file whose name is subject, or None."""
    wanted = _plain(subject)
    return next((name for name in core.names(home)
                 if _plain(name) == wanted), None)


def shown_entry(path):
    """Returns a fact file as a result, or None when it is not shown."""
    if path is None:
        return None
    header, text, history = facts.read_full(path)
    if header.get('status') not in facts.SHOWN:
        return None
    return facts.as_result(header, text, history)


def _project_note(home, entry, project):
    """Returns the everywhere text a project entry beats, or None."""
    if project is None or entry.get('kind') != facts.LASTING:
        return None
    other = shown_entry(facts.find(home, facts.EVERYWHERE, None,
                                   entry['subject']))
    if other is None or other['text'] == entry['text']:
        return None
    return PROJECT_WINS + other['text']


def settle(home, entry, project):
    """Returns the entry to give for one result, with its conflict note.

    An everywhere entry whose subject has a shown project entry gives way
    to it. The note, when there is one, is in "conflict".
    """
    if entry.get('scope') == facts.EVERYWHERE and project and (
            entry.get('kind') == facts.LASTING):
        local = shown_entry(facts.find(home, facts.PROJECT, project,
                                       entry['subject']))
        entry = local or entry
    notes = []
    if entry.get('scope') == facts.PROJECT:
        notes.append(_project_note(home, entry, project))
    if core_file_for(home, entry['subject']):
        notes.append(CORE_WINS)
    notes = [note for note in notes if note]
    return dict(entry, conflict='; '.join(notes)) if notes else entry


def settle_all(home, results, project, limit):
    """Returns search results settled: one per subject and kind, noted."""
    given, seen = [], set()
    for entry in results:
        if entry.get('kind') not in (facts.LASTING, facts.ONE_OFF):
            given.append(entry)
            continue
        entry = settle(home, entry, project)
        key = (entry['subject'], entry['kind'])
        if key not in seen:
            seen.add(key)
            given.append(entry)
    return given[:limit]
