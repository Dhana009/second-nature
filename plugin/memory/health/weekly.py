"""The weekly health line: results, not activity (decision 0011).

One plain line: the core's size against its limit, the facts waiting for
The person's confirmation, and the checks that fired and repeated this week. The
latest line is kept in <home>/health/.weekly-line.json until a session start
has shown it once.
"""
import datetime
import json

from files import replace_with_retry
import layout
from checking import measure
from rules import waiting

KEPT = '.weekly-line.json'
_HEALTH = layout.HEALTH


def facts_waiting(home):
    """Returns how many fact questions wait for the person's answer (0008,
    0026)."""
    return sum(1 for item in waiting.unanswered(home)
               if (waiting.load(home, item['id']) or {}).get('kind')
               in waiting.FACT_KINDS)


def checks_this_week(home):
    """Returns (checks that fired, repeats) in the last 7 days (0009).

    A repeat is a correction caught again in a group that has a check.
    """
    return measure.this_week(home, datetime.datetime.now().astimezone())


def _write(path, kept):
    """Replaces the kept-line file in one step."""
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(kept, ensure_ascii=False),
                         encoding='utf-8')
    replace_with_retry(temporary, path)


def keep(home, text):
    """Keeps the latest weekly line, not yet shown at any session start."""
    path = home / _HEALTH / KEPT
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, {'line': text, 'shown': False})


def take_unshown(home):
    """Returns the latest weekly line once, then '' until a newer one."""
    path = home / _HEALTH / KEPT
    try:
        kept = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    if not isinstance(kept, dict) or kept.get('shown') or not kept.get('line'):
        return ''
    _write(path, dict(kept, shown=True))
    return str(kept['line'])


def line(home, chars, limit, percent):
    """Returns the weekly health line."""
    fired, repeats = checks_this_week(home)
    return (f'second-nature weekly: core {chars} of {limit} characters '
            f'({percent}%); {facts_waiting(home)} facts waiting for the '
            'person; '
            f'{fired} checks fired, {repeats} repeats this week')
