"""The person's answers: "yes <id>", "no <id>", "erase <id>", only as they typed
them.

The message hook, the one part that sees the person's own typed prompt, records
each answer in <home>/approvals/<id>.json: {"id", "answer" ("yes", "no" or
"erase", the one word that lets an erase run, decision 0015),
"said" (the prompt's first 200 characters), "session", "at"}. The door only
reads them: approve-core and confirm go ahead on a yes kept here, and commit
the answer with the change it allowed. The door never writes an answer.
"yes still-true <core file>" (decision 0014) is kept the same way in
<home>/approvals/still-true-<core file>.json.
"""
import json
import re

from files import replace_with_retry
import layout
from record import core
from record import ids

APPROVALS = layout.APPROVALS
YES = 'yes'
NO = 'no'
ERASE = 'erase'
_WORDS = {'yes': YES, 'approve': YES, 'approved': YES, 'no': NO,
          'erase': ERASE}
_STILL_TRUE = re.compile(r'\byes\s+still-true\s+([A-Za-z0-9][A-Za-z0-9._-]*)',
                         re.IGNORECASE)
_WORD = re.compile(r'[a-z]+')
# Not the person's own words: code fences, inline code, text in quotes, and
# lines starting "say:" or ">" (a pasted question or a quoted reply).
_FENCE = re.compile(r'```.*?(```|$)', re.DOTALL)
_QUOTED = re.compile(r'`[^`]*`|"[^"]*"|\u201c[^\u201d]*\u201d')
_NOT_HIS = re.compile(r'^\s*(say:|>).*$', re.MULTILINE | re.IGNORECASE)
_SAID_CHARS = 200


def path_for(home, ident):
    """Returns where the person's answer to ident is kept."""
    return home / APPROVALS / f'{ids.check(ident)}.json'


def still_true_path(home, name):
    """Returns where the person's "yes still-true <name>" is kept."""
    return home / APPROVALS / f'still-true-{core.file_name(name)}.json'


def own_words(prompt):
    """Returns prompt without what is not the person's own words.

    Code fences, inline code, text in quotes ("..." or \u201c...\u201d) and
    lines starting "say:" or ">" are blanked: pasting a question that
    holds "yes <id>" is never a yes.
    """
    text = _FENCE.sub(' ', prompt)
    text = _NOT_HIS.sub(' ', text)
    return _QUOTED.sub(' ', text)


def still_true_in(prompt):
    """Returns the core file names the person said "yes still-true <name>"
    to."""
    names = []
    for found in _STILL_TRUE.finditer(own_words(prompt)):
        name = found.group(1).rstrip('.')
        if name and name not in names:
            names.append(name)
    return names


def answers_in(prompt):
    """Returns [(id, "yes", "no" or "erase")] for each id the person answered.

    Only the person's own words count (own_words). An id takes the nearest
    answer word before it ("yes <id>"), else the first answer word after it; an
    id with no answer word is left out.
    """
    text = own_words(prompt).lower()
    words = [(_WORDS[m.group(0)], m.start())
             for m in _WORD.finditer(text) if m.group(0) in _WORDS]
    found = []
    for ident, start in ids.found_in(text):
        before = [word for word, at in words if at < start]
        after = [word for word, at in words if at > start]
        answer = before[-1] if before else (after[0] if after else None)
        if answer:
            found.append((ident, answer))
    return found


def record(home, ident, answer, said, session, at, action=None):
    """Keeps the person's answer to ident, replacing any earlier one, in one
    step.

    action names what the question asked them (a check's approve, block or
    retire, 0009): their yes counts only for that action. None for the rest.
    """
    path = _keep(path_for(home, ident), ident, answer, said, session, at)
    if action is not None:
        kept = json.loads(path.read_text(encoding='utf-8'))
        _write(path, dict(kept, action=action))
    return path


def record_still_true(home, name, said, session, at):
    """Keeps the person's "yes still-true <name>"; returns its path."""
    return _keep(still_true_path(home, name), f'still-true-{name}', YES,
                 said, session, at)


def _keep(path, ident, answer, said, session, at):
    """Writes one answer to path in one step; returns path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {'id': ident, 'answer': answer, 'said': said[:_SAID_CHARS],
            'session': session, 'at': at}
    _write(path, kept)
    return path


def _write(path, kept):
    """Replaces an answer file in one step."""
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + '\n',
                         encoding='utf-8')
    replace_with_retry(temporary, path)


def for_session(home, session):
    """Returns the person's kept answers given in session, oldest first.

    Each is the kept dict ({"id", "answer", "said", "session", "at"}).
    """
    found = []
    for path in sorted((home / APPROVALS).glob('*.json')):
        try:
            kept = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(kept, dict) and kept.get('session') == session:
            found.append(kept)
    return sorted(found, key=lambda kept: str(kept.get('at') or ''))


def answer_of(home, ident):
    """Returns the person's answer to ident: "yes", "no", "erase" or None."""
    return _answer_in(path_for(home, ident))


def said_of(home, ident):
    """Returns the person's kept answer to ident ({"answer", "said", "at", ...})
    or None."""
    try:
        kept = json.loads(path_for(home, ident).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return kept if isinstance(kept, dict) else None


def yes_for(home, ident, action):
    """Tells whether the person said yes to ident for exactly this action."""
    kept = said_of(home, ident) or {}
    return kept.get('answer') == YES and kept.get('action') == action


def still_true_of(home, name):
    """Tells whether the person said "yes still-true <name>"."""
    return _answer_in(still_true_path(home, name)) == YES


def _answer_in(path):
    """Returns the answer kept in path, or None."""
    try:
        kept = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    answer = kept.get('answer', YES) if isinstance(kept, dict) else None
    return answer if answer in (YES, NO, ERASE) else None
