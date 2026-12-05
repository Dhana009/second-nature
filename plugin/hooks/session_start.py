"""SessionStart hook: stale jobs, the whole core, then what the person should
see.

Claude Code runs this at every session start (hooks/hooks.json). It first
writes its own heartbeat, so it never reports itself stale while running.
A line for each stale job and each broken check comes first (decisions 0011,
0009); then the header line, the standing rule "If memory disagrees with
what you see, trust what you see and say so." (0014), the core in full,
never cut (0006), one line naming the memory skill and the door's save
command (piece 5d), and the current skills, name and first line each (0031);
after a compaction only (source "compact"), what the person said in this session
before it (compact_block, 0016); then the core warning when the core is
past its warning mark (0013), the latest weekly health line the first time
a session starts after it was made
(0011), the core files not confirmed for stillTrueMonths, once a month
(0014), the questions waiting for the person, at most questionsPerDay a day,
each with how to answer (0008), the sweep's line when a sweep list waits, once a
day (piece 9, sweep/startup.py), the verdict of each skill whose trial
ended, once (the door's skill-trials, 0031), the checks idle for
retireAfterMonths,
proposed for retirement (0009 step 8); for the agent only, each repeated
correction with no check yet, with the door command that drafts one (0009
step 3), and each check proven on another model than this session's, with
the command that proves it again (0009 step 8); and what the previous
session in this project wrote, each with how to undo it (0007). All but the
core and the agent-only lines are also shown to the person as the hook's
systemMessage (0025). They come after the core so that, with nothing stale,
the first line is still the core header (piece 2's contract). A failure
prints one 'second-nature: ' line. After the run the heartbeat is written
again, with ok false when it failed. First of all it leaves second-nature's
session note (session_notes.py, 0037), so Unfold's message hook stays quiet
in this session; a note that cannot be written is one 'second-nature: '
line at the end and never stops the start.
"""
import datetime
import json
import sys

import door_call

sys.path.insert(0, str(door_call.MEMORY))
import compact_block  # pylint: disable=wrong-import-position
import home  # pylint: disable=wrong-import-position
import session_notes  # pylint: disable=wrong-import-position
import settings  # pylint: disable=wrong-import-position
from checking import notices  # pylint: disable=wrong-import-position
from health import weekly  # pylint: disable=wrong-import-position
from record import skills  # pylint: disable=wrong-import-position
from rules import still_true  # pylint: disable=wrong-import-position
from rules import waiting  # pylint: disable=wrong-import-position

JOB = 'session_start'
EVENT = 'SessionStart'
HEADER = 'second-nature core:'
# Decision 0014: one sentence that makes the agent trust what it sees.
STANDING_RULE = ('If memory disagrees with what you see, trust what you see '
                 'and say so.')
# Contract, piece 5d: one short line so the agent knows the memory and its
# door before any search; under 300 characters even with a 170-character
# door path, and nothing a shell would read as a pipe.
MEMORY_LINE = ('second-nature memory: use the memory skill. {door} '
               'save --subject S --text T --scope project --kind lasting '
               '--source person')
# Contract, piece 5f: the line shown when the compaction block fails.
COMPACT_FAILED = 'second-nature: the compaction block could not be built'
_BRIEF = 100


def _brief(text):
    """Returns text on one line, cut to a short preview."""
    flat = ' '.join(str(text).split())
    return flat if len(flat) <= _BRIEF else flat[:_BRIEF - 1] + '…'


def question_lines(listed):
    """Returns today's questions for the person, at most questionsPerDay a
    day."""
    shown = waiting.pick_today(home.find_home(), listed['waiting'],
                               settings.read_setting('questionsPerDay'),
                               datetime.date.today().isoformat())
    if not shown:
        return []
    return ['second-nature: waiting for your answer:',
            *('- ' + item['question'] for item in shown)]


def _write_line(write, for_agent):
    """Returns one write of the last session, with how to undo it.

    For the agent the line also gives the door command that undoes it.
    """
    action, subject, ident = write['action'], write['subject'], write['id']
    text = _brief(write['text'])
    line = f'- {action} "{subject}": {text} (say: undo {ident})'
    shown = write.get('line')
    if shown:
        line = f'- {shown}: {text} (say: undo {ident})'
    if for_agent:
        line += (f'; when the person says it, run: {door_call.DOOR_COMMAND} '
                 f'undo --id {ident}')
    return line


def previous_lines(listed, for_agent):
    """Returns what the previous session here wrote, with how to undo."""
    if not listed['writes']:
        return []
    return ['second-nature: the last session here wrote '
            '(say: undo <id> to remove one):',
            *(_write_line(w, for_agent) for w in listed['writes'])]


def skill_lines():
    """Returns the current skills, name and first line each (0031)."""
    found = skills.current(home.find_home())
    if not found:
        return []
    return [f'second-nature skills (read one in full: '
            f'{door_call.DOOR_COMMAND} get-skill --name <name>):',
            *(f'- {name}: {_brief(skills.first_line(text))}'
              for name, text in found)]


def still_true_lines():
    """Returns the monthly "still true?" list of old core files (0014)."""
    months = settings.read_setting('stillTrueMonths')
    found = still_true.take_monthly(home.find_home(), months,
                                    datetime.datetime.now().astimezone())
    if not found:
        return []
    return [f'second-nature: still true? These core files were last '
            f'confirmed over {months} months ago:',
            *(f'- {name} (last confirmed {day}); say: yes still-true {name}'
              for name, day in found)]


def compact_lines(event):
    """Returns, after a compaction only, what the person said in this session
    (0016).

    Claude Code runs session start with source "compact" after every
    compaction, manual or automatic; any other start gets no such block.
    """
    if event.get('source') != 'compact':
        return []
    session = door_call.session_of(event) or 'unknown'
    # The block is built in its own guard: whatever fails in it (a damaged
    # write record, an unreadable file), the core and the rest of the start
    # still load (0006, 0016); one line says what went wrong.
    try:
        return compact_block.lines(home.find_home(), session,
                                   settings.read_setting('compactChars'))
    except Exception as error:  # pylint: disable=broad-exception-caught
        reason = ' '.join(f'{type(error).__name__}: {error}'.split())
        return [f'{COMPACT_FAILED} ({reason})']


def note_line(event):
    """Leaves second-nature's session note (0037); returns '' when it was
    written, else the one line saying it was not."""
    session = door_call.session_of(event)
    try:
        with settings.MANIFEST.open(encoding='utf-8') as handle:
            version = str(json.load(handle)['version'])
        session_notes.write_own(session, version)
    except (OSError, ValueError, KeyError) as error:
        reason = ' '.join(f'{type(error).__name__}: {error}'.split())
        return (f'{door_call.FAILED}the session note for Unfold could not be '
                f'written ({reason}); with Unfold on, both may add lines')
    return ''


def sweep_lines(event):
    """Returns the sweep's start-up line (piece 9), at most once a day and
    never after a compaction; a failure is one line, never a stop."""
    try:
        sys.path.insert(0, str(door_call.MEMORY.parent / 'sweep'))
        import startup  # pylint: disable=import-outside-toplevel
        return startup.lines(home.find_home(), event.get('source'))
    except Exception as error:  # pylint: disable=broad-exception-caught
        reason = ' '.join(f'{type(error).__name__}: {error}'.split())
        return [f'{door_call.FAILED}the sweep line failed ({reason})']


def obsidian_lines():
    """Tries again to add the memory home to Obsidian's vault list (only
    while Obsidian is closed); until it is listed, the one manual step."""
    answer = door_call.call_door('obsidian-list')
    return [answer['line']] if answer.get('line') else []


def start_output(event):
    """Returns (context, message for the person) for session start."""
    unnoted = note_line(event)
    unwritten = door_call.beat(JOB)
    health = door_call.call_door('health')
    loaded = door_call.call_door('core')
    args = ['list', '--previous']
    if isinstance(event.get('cwd'), str):
        args += ['--cwd', event['cwd']]
    listed = door_call.call_door(*args)
    stale = list(health.get('lines') or [])
    core_lines = [HEADER, STANDING_RULE] + (
        [loaded['text']] if loaded['text'] else []) + [
            MEMORY_LINE.format(door=door_call.DOOR_COMMAND)] + skill_lines()
    core_lines += compact_lines(event)
    shown = [loaded['warning']] if loaded.get('warning') else []
    week = weekly.take_unshown(home.find_home())
    shown += [week] if week else []
    shown += still_true_lines()
    shown += question_lines(listed)
    shown += sweep_lines(event)
    shown += obsidian_lines()
    memory, model = home.find_home(), notices.session_model(event)
    shown += door_call.call_door('skill-trials')['lines']
    shown += notices.retire(memory, datetime.datetime.now().astimezone())
    agent_only = (notices.needs_check(memory, door_call.DOOR, model)
                  + notices.reprove(memory, door_call.DOOR, model))
    tail = [line for line in (unnoted, unwritten) if line]
    context = (stale + core_lines + shown + agent_only
               + previous_lines(listed, True) + tail)
    return '\n'.join(context), '\n'.join(
        stale + shown + previous_lines(listed, False) + tail)


if __name__ == '__main__':
    sys.exit(door_call.run_hook(JOB, EVENT, start_output))
