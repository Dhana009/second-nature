"""Questions waiting for the person, and which of them to ask them today (0008,
0026).

A fact value held as unsure and a fact the core overrules each wait as
<home>/waiting/<id>.json: {"id", "kind" ("held" or "conflict"), "path" (the
fact file, relative to the home), "subject", "question", "created"}; a core
file to move out of the core waits the same way, with kind "move-out" and
"file" instead of "path" and "subject"; an erase the person asked for (0015)
waits with kind "erase" until they type "erase <id>"; a skill whose trial ended
with more matching corrections waits with kind "retire-skill" and "path"
the skill file (0031); a subject saved in promoteAfterProjects projects
waits with kind "promote", "subject", "projects" and "text" until the person
says yes (then the door's promote --id saves it everywhere) or no (then it
stays, answered, so the subject is never asked again; 0043). A core
change waits as its proposal (core_change). Once the person has answered, an
item no longer waits for them. At most questionsPerDay are shown a day at
session start: those already shown today first, then new ones; which were
shown is kept in <home>/health/.asked.json.
"""
import json

from files import replace_with_retry
import layout
from record import core
from record import ids
from rules import approvals
from rules import core_change

WAITING_FOLDER = layout.WAITING
HELD = 'held'
CONFLICT = 'conflict'
MOVE_OUT = 'move-out'
ERASE = 'erase'
RETIRE_SKILL = 'retire-skill'
PROMOTE = 'promote'
FACT_KINDS = (HELD, CONFLICT)
# The questions the door's confirm settles once the person has answered.
CONFIRMED_KINDS = (HELD, CONFLICT, RETIRE_SKILL)
_ASKED = (layout.HEALTH, '.asked.json')


def path_for(home, ident):
    """Returns where waiting question ident is kept."""
    return home / WAITING_FOLDER / f'{ids.check(ident)}.json'


def how_to_answer(ident):
    """Returns the words the person types to answer ident."""
    return f'say: yes {ident} or no {ident}'


def how_to_erase(ident):
    """Returns the words the person types to let an erase run."""
    return f'say: erase {ident}'


def add(home, item):
    """Keeps one question for the person; item holds id, kind, path, subject,
    question and created. Returns its path."""
    path = path_for(home, item['id'])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(item, ensure_ascii=False, indent=2) + '\n',
                    encoding='utf-8')
    return path


def load(home, ident):
    """Returns waiting question ident as a dict, or None."""
    path = path_for(home, ident)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def for_fact(home, relative):
    """Returns the questions waiting about one fact file."""
    found = []
    for path in sorted((home / WAITING_FOLDER).glob('*.json')):
        item = json.loads(path.read_text(encoding='utf-8'))
        if item.get('path') == relative:
            found.append(item)
    return found


def promote_asked(home, subject):
    """Tells whether the person was already asked to promote subject (0043): the
    question still waits, or they said no to it."""
    for path in (home / WAITING_FOLDER).glob('*.json'):
        item = json.loads(path.read_text(encoding='utf-8'))
        if item.get('kind') == PROMOTE and item.get('subject') == subject:
            return True
    return False


def _core_question(home, proposal):
    """Returns the question the person sees for a core change proposal.

    A rewrite (0042) says it replaces the whole file and shows the file's
    current text beside the new one, so the person sees what goes.
    """
    ident, name = proposal['id'], proposal['file']
    text, source = proposal['text'], proposal['source']
    if not core_change.is_rewrite(proposal):
        return (f'Add to the core file "{name}": "{text}" (from '
                f'{source})? {how_to_answer(ident)}')
    path = core.path_for(home, name)
    current = core.text_of(path)
    return (f'Rewrite the core file "{name}": the new text replaces the '
            f'whole file. Now: "{current.strip()}". New: "{text.strip()}" '
            f'(from {source})? {how_to_answer(ident)}')


def is_waiting(home, ident):
    """Tells whether ident is a question or core change the person can
    answer."""
    return (path_for(home, ident).exists()
            or core_change.proposal_path(home, ident).exists())


def unanswered(home):
    """Returns every item waiting for the person's answer, oldest first.

    Returns:
        A list of {"id", "question"}: held values, conflicts, core changes.
    """
    items = []
    for path in (home / WAITING_FOLDER).glob('*.json'):
        item = json.loads(path.read_text(encoding='utf-8'))
        items.append({'id': item['id'], 'question': item['question']})
    for proposal in core_change.waiting(home):
        items.append({'id': proposal['id'],
                      'question': _core_question(home, proposal)})
    return sorted((i for i in items
                   if approvals.answer_of(home, i['id']) is None),
                  key=lambda i: i['id'])


def pick_today(home, items, limit, today):
    """Returns the items to show the person now: at most limit distinct a day.

    Items already shown today come first, then new ones until limit ids
    were shown today. Which were shown is written back.

    Args:
        home: the memory home.
        items: unanswered items, oldest first.
        limit: questionsPerDay.
        today: the date, YYYY-MM-DD.
    """
    state = home.joinpath(*_ASKED)
    try:
        asked = json.loads(state.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        asked = {}
    shown = list(asked.get('ids') or []) if asked.get('date') == today else []
    for item in items:
        if len(shown) >= limit:
            break
        if item['id'] not in shown:
            shown.append(item['id'])
    state.parent.mkdir(parents=True, exist_ok=True)
    temporary = state.with_name(state.name + '.tmp')
    temporary.write_text(json.dumps({'date': today, 'ids': shown}),
                         encoding='utf-8')
    replace_with_retry(temporary, state)
    return [item for item in items if item['id'] in shown]
