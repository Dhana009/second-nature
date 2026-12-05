"""UserPromptSubmit hook: the person's answers, then the memory search (0006,
0007).

Claude Code runs this with every message (hooks/hooks.json), with the prompt the
person typed. It keeps the prompt in <home>/sessions/<session>/prompts.jsonl,
the only writer of that file, so save-skill --from-person can check that a quote
is the person's real words (0031). Then each "yes <id>" or "no <id>" naming an
item that waits for them is recorded as their answer (the only place an answer
is ever taken from); a fact question, or a skill proposed for retirement after
its trial (0031), is then settled through the door at once, and a core change is
left for the agent to apply with approve-core. A check waiting for the person (a
draft, a code check at warn, an idle one; checking/asking.py) takes their yes or
no the same way, kept with the action it was asked for, and the agent is given
the door command their yes lets run: approve-check, promote-check or
retire-check (0009); the door takes that yes for that action only. A waiting
erase takes only "erase <id>" (or "no <id>"), never "yes" (0015); the agent is
given the door's erase command. "yes still-true <core file>" is recorded and the
core file confirmed at once (0014). Then it searches the shown entries of
"everywhere" plus this project (from the hook's cwd) with the prompt and adds at
most linesPerMessage lines, each with its text, subject, scope, date and source,
how many older values it hides, any conflict, which the header then tells the
agent to name (0008, 0026), and any path the entry names that changed since it
was saved (0014). The search is strict and capped (0035): an entry must hold
minMatchWords of the prompt's content words and score at least
relativeScore of the best of its kind (a fact of the best fact, an
episode of the best episode); facts first, then episodes, whose lines say
"(the person's words, <date>)". A fact's text is never cut; only an episode line
is cut at lineChars, with "…" and the door command that shows it whole.
The block, header included, holds at most promptChars characters: a line
that does not fit is left out whole, and the last line says how many
matches were left out. Nothing to say prints nothing; a failure
prints one 'second-nature: ' line. A missing or broken search index is
never rebuilt here (0035): the search says so, and the hook prints one
'second-nature: ' line that memory search is off until it is rebuilt.
When Unfold's session note for this session says it is on (0019, 0037),
Unfold's own ranked ideas are asked for beside the memory search
(unfold_search.py). Memory and knowledge each keep their own lines (0038):
memory's section is exactly the block above, unchanged by Unfold; after it
come the knowledge header and at most knowledgeLines "- knowledge: " lines,
in Unfold's order, each holding minMatchWords of the prompt's content words
by the memory search's word rules (record/query.py) and cut at lineChars;
then Unfold's hint as one line. When Unfold's search fails, memory's
section, plus one line saying Unfold's search failed. With no note,
nothing changes.
The hook's heartbeat is 'search_on_prompt'.
"""
import datetime
import sys

import door_call
import session_notes
import unfold_search

sys.path.insert(0, str(door_call.MEMORY))
import home  # pylint: disable=wrong-import-position
import person  # pylint: disable=wrong-import-position
import settings  # pylint: disable=wrong-import-position
from checking import asking  # pylint: disable=wrong-import-position
from record import core  # pylint: disable=wrong-import-position
from record import episodes  # pylint: disable=wrong-import-position
from record import index  # pylint: disable=wrong-import-position
from record import prompts  # pylint: disable=wrong-import-position
from record import query  # pylint: disable=wrong-import-position
from rules import approvals  # pylint: disable=wrong-import-position
from rules import waiting  # pylint: disable=wrong-import-position

JOB = 'search_on_prompt'
EVENT = 'UserPromptSubmit'
HEADER = ('second-nature memory (current entries; check what you can see '
          'before trusting them):')
HEADER_CONFLICT = ('second-nature memory (current entries; check what you '
                   'can see before trusting them; a line marked conflict '
                   'disagrees with another entry: name that conflict in your '
                   'reply):')
CUT = '…'
KNOWLEDGE_HEADER = ('Unfold knowledge (fixed notes, not memory; open an '
                    'idea\'s file before acting on it):')
KNOWLEDGE_MARK = '- knowledge: '
UNFOLD_FAILED = "second-nature: Unfold's search failed ({})"
UNFOLD_HINT = 'second-nature: Unfold: {}'
# The line the person sees when Unfold's ideas were added (Unfold's decision
# 0030; 0041 here): Unfold's own hook stays quiet while second-nature is on, so
# this hook shows it, in Unfold's own words.
UNFOLD_ADDED = 'Unfold · added {} idea{}: {}'


# How many of an episode message's first words the line's door command
# searches for, to show the whole message.
_WHOLE_WORDS = 8


def _episode_line(entry, date):
    """Returns an episode's line: the person's words of that date (0035). A
    message longer than lineChars is cut after lineChars characters, with "…"
    and the door command that shows it whole."""
    text = ' '.join(str(entry['text']).split())
    most = settings.read_setting('lineChars')
    if len(text) <= most:
        return f"- {text} ({person.possessive()} words, {date})"
    words = ' '.join(query.plain_words(text)[:_WHOLE_WORDS])
    return (f"- {text[:most].rstrip()}{CUT} ({person.possessive()} words, "
            f'{date}; whole: '
            f'{door_call.DOOR_COMMAND} search --episodes --all-time '
            f'--query "{words}")')


def line_for(entry):
    """Returns one memory line for one search result.

    A fact's text is never cut (0035: a rule cut short is followed less);
    its line gives its subject, scope, date and source. An episode's line
    says it is the person's words of that date.
    """
    date = str(entry['created'])[:10]
    if entry.get('kind') == episodes.KIND:
        return _episode_line(entry, date)
    text = ' '.join(str(entry['text']).split())
    subject, scope, source = entry['subject'], entry['scope'], entry['source']
    line = f'- {text} ({subject}; {scope}; {date}; from {source})'
    hidden, conflict = entry.get('hidden'), entry.get('conflict')
    if hidden:
        line += f' ({hidden} older value(s) hidden)'
    if entry.get('status') == 'needs confirmation':
        line += ' (needs confirmation)'
    if conflict:
        line += f' conflict: {conflict}'
    recheck = entry.get('recheck')
    if recheck:
        line += f' (needs re-check: {recheck})'
    return line


def answer_lines(event):
    """Records the person's answers in their prompt; returns a line for each."""
    prompt = event.get('prompt')
    if not isinstance(prompt, str):
        return []
    memory = home.find_home()
    session = str(event.get('session_id') or 'unknown')
    moment = datetime.datetime.now().astimezone()
    now = moment.isoformat(timespec='seconds')
    lines = []
    for ident, answer in approvals.answers_in(prompt):
        check_action = asking.action_for(memory, ident, moment)
        if check_action:
            if answer != approvals.ERASE:
                approvals.record(memory, ident, answer, prompt, session, now,
                                 action=check_action)
                lines.append(_check_line(ident, answer, check_action))
            continue
        if not waiting.is_waiting(memory, ident):
            continue
        is_erase = ((waiting.load(memory, ident) or {}).get('kind')
                    == waiting.ERASE)
        if is_erase and answer == approvals.YES:
            lines.append(f'second-nature: {ident} is an erase; only the '
                         f'person\'s own word erases: they type '
                         f'"erase {ident}".')
            continue
        if answer == approvals.ERASE and not is_erase:
            continue
        approvals.record(memory, ident, answer, prompt, session, now)
        lines.append(_settle(memory, ident, answer, session))
    for name in approvals.still_true_in(prompt):
        if core.path_for(memory, name).exists():
            approvals.record_still_true(memory, name, prompt, session, now)
            door_call.call_door('confirm-core', '--file', name)
            lines.append(f'second-nature: the person confirmed the core '
                         f'file {name} is still true.')
    return lines


def _check_line(ident, answer, action):
    """Returns the line about the person's answer to a check (0009): a yes is
    applied by the agent with the door command the line gives."""
    what = asking.ASKED[action]
    if answer != approvals.YES:
        return (f'second-nature: the person said no to {what} check '
                f'{ident}; it stays as it is.')
    return (f'second-nature: the person said yes to {what} check '
            f'{ident}; apply it now: {door_call.DOOR_COMMAND} {action} '
            f'--id {ident}')


def _settle(memory, ident, answer, session):
    """Settles a fact question at once; returns the line about the answer.

    A core change, a move out of the core or a promotion to every project
    (0043) is left for the agent to apply with the door command the line
    gives (decision 0007).
    """
    kind = (waiting.load(memory, ident) or {}).get('kind')
    if kind == waiting.ERASE:
        if answer != approvals.ERASE:
            return (f'second-nature: the person said no to erase '
                    f'{ident}; nothing is erased.')
        return (f'second-nature: the person typed erase {ident}; run it now: '
                f'{door_call.DOOR_COMMAND} erase --id {ident}')
    if kind == waiting.RETIRE_SKILL:
        door_call.call_door('confirm', '--id', ident, '--session', session)
        done = ('the skill is retired' if answer == approvals.YES
                else 'the skill is kept')
        return f'second-nature: the person said {answer} to {ident}; {done}.'
    if kind in waiting.FACT_KINDS:
        door_call.call_door('confirm', '--id', ident, '--session', session)
        done = ('the new value is current' if answer == approvals.YES
                else 'the fact stays as it was')
        return f'second-nature: the person said {answer} to {ident}; {done}.'
    what, action = {
        waiting.MOVE_OUT: ('move out of the core', 'move-out'),
        waiting.PROMOTE: ('promotion to every project', 'promote'),
    }.get(kind, ('core change', 'approve-core'))
    if answer != approvals.YES:
        return (f'second-nature: the person said no to {what} {ident}; '
                'it is not applied.')
    return (f'second-nature: the person said yes to {what} {ident}; '
            f'apply it now: {door_call.DOOR_COMMAND} {action} --id {ident}')


def search_lines(event):
    """Returns the header and one line per result, or [] for none; with no
    search index, the one line saying memory search is off (0035)."""
    prompt = event.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip():
        return []
    args = ['search', '--strict', '--query', prompt,
            '--limit', str(settings.read_setting('linesPerMessage'))]
    if isinstance(event.get('cwd'), str):
        args += ['--cwd', event['cwd']]
    if event.get('session_id'):
        args += ['--session', str(event['session_id'])]
    try:
        results = door_call.call_door(*args)['results']
    except door_call.DoorFailed as failed:
        if failed.error == index.MISSING_ERROR:
            return [index.OFF_LINE]
        raise
    if not results:
        return []
    header = (HEADER_CONFLICT if any(r.get('conflict') for r in results)
              else HEADER)
    return capped(header, [line_for(r) for r in results])


def knowledge_line(line):
    """Returns one of Unfold's lines on one line, marked, cut at lineChars
    characters with "…"."""
    text = ' '.join(line.split())
    most = settings.read_setting('lineChars')
    if len(text) > most:
        text = text[:most].rstrip() + CUT
    return KNOWLEDGE_MARK + text


def _idea_words(line):
    """Returns the part of one of Unfold's lines the minimum match reads:
    its title and description, the text after the first " | ", never the
    bank path every idea of a bank shares (0038, review round 1)."""
    _, mark, rest = line.partition(' | ')
    return rest if mark else line


def knowledge_section(prompt, ideas):
    """Returns the knowledge section (0038): its header and at most
    knowledgeLines of Unfold's lines, in Unfold's order, each whose title
    and description hold minMatchWords of the prompt's content words; []
    when none passes."""
    words = query.content_words(prompt)
    passing = [idea for idea in ideas
               if query.holds_enough(words, _idea_words(idea))]
    passing = passing[:settings.read_setting('knowledgeLines')]
    if not passing:
        return []
    return [KNOWLEDGE_HEADER, *(knowledge_line(idea) for idea in passing)]


def both_lines(event, pending):
    """Returns the block when Unfold is on (0019, 0037, 0038).

    Memory's section is exactly second-nature's block alone; the knowledge
    section follows it; then Unfold's hint as one line. When Unfold's search
    fails: memory's section, then one line saying so.
    """
    memory = search_lines(event)
    try:
        ideas, hint = unfold_search.result(pending)
    except unfold_search.UnfoldFailed as failed:
        return memory + [UNFOLD_FAILED.format(failed)]
    hint = ' '.join(hint.split())
    return (memory + knowledge_section(event.get('prompt') or '', ideas)
            + ([UNFOLD_HINT.format(hint)] if hint else []))


def left_out_line(count):
    """Returns the block's last line: how many matches did not fit."""
    plural = 'es' if count != 1 else ''
    return (f'second-nature: {count} more match{plural} left out to keep '
            'this short; search the door to see them.')


def _fitting(lines, room):
    """Returns the lines that fit in room characters, each with its line
    break, in order; a line that does not fit is left out whole."""
    kept = []
    for line in lines:
        if len(line) + 1 <= room:
            kept.append(line)
            room -= len(line) + 1
    return kept


def capped(header, lines):
    """Returns the header and the lines that fit in promptChars characters
    (header and line breaks included), in order, then one line saying how
    many were left out, when any were (0035); [] when nothing fits."""
    limit = settings.read_setting('promptChars')
    kept = _fitting(lines, limit - len(header))
    if len(kept) < len(lines):
        last = left_out_line(len(lines))
        kept = _fitting(lines, limit - len(header) - len(last) - 1)
        tail = [left_out_line(len(lines) - len(kept))]
    else:
        tail = []
    block = [header, *kept, *tail]
    return block if len('\n'.join(block)) <= limit else []


def keep_prompt(event):
    """Keeps the prompt the person typed in this session's prompts (0031)."""
    prompt = event.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip():
        return
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    prompts.add(home.find_home(), str(event.get('session_id') or 'unknown'),
                prompt, now)


def knowledge_status(event, block):
    """Returns the person's status line for the knowledge lines in block (0041):
    "Unfold · added N ideas: <titles>", or '' when none was added or
    Unfold's session note says showReads false (a note without it: on)."""
    ideas = [line[len(KNOWLEDGE_MARK):] for line in block
             if line.startswith(KNOWLEDGE_MARK)]
    if not ideas:
        return ''
    try:
        note = session_notes.read(door_call.session_of(event),
                                  session_notes.UNFOLD) or {}
    except (OSError, ValueError):
        note = {}
    if note.get('showReads') is False:
        return ''
    titles = [idea.split(' | ')[1] if idea.count(' | ') >= 2 else idea
              for idea in ideas]
    plural = '' if len(ideas) == 1 else 's'
    return UNFOLD_ADDED.format(len(ideas), plural, ', '.join(titles))


def search_output(event):
    """Returns (context, message for the person) for one message.

    The context is the memory lines (with Unfold's when its session note
    says so), then a line for each answer the person gave. The message for the
    person is the "Unfold · added" status line when Unfold's ideas were added
    (0041), else ''. Unfold is asked first, so its search runs beside the rest.
    """
    pending = unfold_search.start(event)
    keep_prompt(event)
    answered = answer_lines(event)
    block = (search_lines(event) if pending is None
             else both_lines(event, pending))
    return '\n'.join(block + answered), knowledge_status(event, block)


if __name__ == '__main__':
    sys.exit(door_call.run_hook(JOB, EVENT, search_output))
