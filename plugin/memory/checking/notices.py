"""What session start tells about checks (0009 steps 2, 3 and 8).

Read only; the door changes nothing here.
- needs check: a repeated correction group (seen in checkAfterSessions
  sessions) with no check yet, not retired; told to the agent only, with
  the door command that drafts one.
- retire: a running check idle for retireAfterMonths, proposed to the person
  (say: yes <id>), unless they already said no.
- re-prove: a running check last proven on another model than this
  session's, with the command that proves it again.
"""
import settings
import system
import transcript
from catching import catches
from checking import idle
from checking import store
from rules import approvals

PREFIX = 'second-nature: '
_SAMPLE = 160
HOW = (f'{PREFIX}a check program reads Claude Code\'s hook JSON on stdin and '
       'prints {"fired": true|false, "why": "..."}; --kind code for a '
       'mechanical mistake, review for a judgement made by a second model '
       '(it never blocks), rule for a written rule (--file holds its text; '
       'it becomes a proposed core change); the mistake and fix files are '
       'hook JSON inputs it must fire on and must not fire on.')


def _brief(text):
    """Returns text on one line, cut to a short sample."""
    flat = ' '.join(str(text).split())
    return flat if len(flat) <= _SAMPLE else flat[:_SAMPLE - 1] + '…'


def needs_check(home, door, model=None):
    """Returns the lines asking the agent to draft a check, or []."""
    least = settings.read_setting('checkAfterSessions')
    handled = {meta.get('group') for meta in store.all_meta(home)
               if meta.get('stage') != store.RETIRED}
    lines = []
    for group in catches.groups(catches.read_all(home), least):
        if group['group'] in handled:
            continue
        ident, sessions = group['group'], len(group['sessions'])
        sample = _brief(group['samples'][0])
        command = (f'{system.program_command(door)} propose-check '
                   f'--group {ident} '
                   '--kind code|review|rule --moment pre-tool|stop --file '
                   '<check.py> --mistake-file <mistake.json> --fix-file '
                   '<fix.json>' + (f' --model {model}' if model else ''))
        lines.append(f'{PREFIX}A correction repeated in {sessions} '
                     f'sessions: "{sample}". Draft a check: {command}')
    return [HOW, *lines] if lines else []


def _sample(home, group):
    """Returns the first correction text of a group, briefly, or ''."""
    items = catches.by_group(catches.read_all(home)).get(group) or []
    return _brief(items[0]['text']) if items else ''


def retire(home, now):
    """Returns the lines proposing idle checks for retirement, or []."""
    months = settings.read_setting('retireAfterMonths')
    lines = []
    for meta in store.all_meta(home):
        if (not idle.is_idle(home, meta, now, months)
                or approvals.answer_of(home, meta['id']) == approvals.NO):
            continue
        since = idle.last_active(home, meta)
        ident, sample = meta['id'], _sample(home, meta.get('group'))
        lines.append(f'{PREFIX}check {ident} ("{sample}") has not fired '
                     f'since {since:%Y-%m-%d}, over {months} months: retire '
                     f'it? say: yes {ident} or no {ident}')
    return lines


def session_model(event):
    """Returns the session's model: the hook input's, else the transcript's
    newest reply's, else None."""
    model = event.get('model')
    if isinstance(model, dict):
        model = model.get('id')
    if isinstance(model, str) and model.strip():
        return model.strip()
    path = event.get('transcript_path')
    if not isinstance(path, str) or not path:
        return None
    try:
        return transcript.last_model(path)
    except OSError:
        return None


def reprove(home, door, model):
    """Returns the lines asking to prove again checks proven on another
    model, or []."""
    if not model:
        return []
    lines = []
    for meta in store.all_meta(home):
        ident, proven_on = meta['id'], meta.get('model')
        if (meta.get('stage') in store.LIVE and proven_on
                and proven_on != model):
            lines.append(f'{PREFIX}check {ident} was proven on '
                         f'{proven_on}; this session runs {model}. Prove it '
                         f'again: {system.program_command(door)} '
                         f'prove-check --id {ident} '
                         f'--model {model}')
    return lines
