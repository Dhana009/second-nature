"""Heartbeats: each job's "last worked at", and whether it is stale (0011).

Every job writes <home>/health/<job>.json after each run, also when the run
failed (ok false, with the error in plain words). Heartbeats are kept out of
the home's git (home.IGNORED). The hooks, the door, the status line and the
watchdog all read and write them here, so a job whose door fails still
leaves its heartbeat, and every reader judges staleness by the same rules:

- A hook beats only for the event it serves, so it is stale only when that
  event happened more than hookStaleMinutes after its heartbeat (activity.py):
  session_start when a session began, search_on_prompt when the person sent a
  message. catch_on_stop (the end-of-turn catch) and run_checks (the
  checks, before each tool call and at each turn's end) beat when a turn
  ends, so each is stale only when the person's newest message is older than
  hookStaleMinutes and its heartbeat is older than that message. A session
  that only goes on never makes any of them stale. session_start or
  search_on_prompt with no heartbeat is judged from the oldest heartbeat of
  any job (when second-nature was first seen running); with no heartbeat
  at all, nothing is.
  catch_on_stop or run_checks with no heartbeat is a job never seen: not
  stale.
- pre_compact (the hook before a compaction, 0016) is judged only when a
  compaction happened: stale when the newest compaction summary in the
  newest transcript is more than hookStaleMinutes newer than its heartbeat.
  With no compaction it is never stale; with no heartbeat it is a job never
  seen.
- The watchdog runs on its own every 15 minutes: stale when its heartbeat is
  older than hookStaleMinutes.
- The weekly run: stale 7 days + weeklyStaleHours after its last run.
"""
import datetime
import json
import os
import tempfile

from files import replace_with_retry
import layout
import settings
from health import activity

HEALTH_FOLDER = layout.HEALTH
WEEKLY = 'weekly'
SESSION_START = 'session_start'
SEARCH_ON_PROMPT = 'search_on_prompt'
CATCH_ON_STOP = 'catch_on_stop'
RUN_CHECKS = 'run_checks'
PRE_COMPACT = 'pre_compact'
# The hooks that beat during or at the end of a turn: judged by the person's
# newest prompt (module doc).
TURN_JOBS = (CATCH_ON_STOP, RUN_CHECKS)
HOOK_JOBS = (SESSION_START, SEARCH_ON_PROMPT, *TURN_JOBS)
# The hooks judged stale even with no heartbeat at all (piece 3). The
# end-of-turn catch came later (piece 5a): with no heartbeat it is a job
# never seen, so it is not stale and the hooks the person already had stay as
# judged.
MISSING_IS_STALE = (SESSION_START, SEARCH_ON_PROMPT)
PREFIX = 'second-nature: '
WEEK = datetime.timedelta(days=7)


def now():
    """Returns the local time now, to the second, with its offset."""
    return datetime.datetime.now().astimezone().replace(microsecond=0)


def parse_time(text):
    """Returns the time a heartbeat holds, or None when it has none."""
    try:
        when = datetime.datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def write(home, job, ok, error=None):
    """Writes one job's heartbeat: the time now, ok, and the error if not ok.

    The file is replaced in one step, so a reader never sees half of it.

    Args:
        home: the memory home.
        job: the job's name, such as 'session_start'.
        ok: whether this run worked.
        error: what failed, in plain words, when ok is False.
    """
    folder = home / HEALTH_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    beat = {'job': job, 'last_worked_at': now().isoformat(), 'ok': bool(ok)}
    if not ok:
        beat['error'] = ' '.join(str(error or 'failed').split())
    handle, temporary = tempfile.mkstemp(dir=folder, prefix='.',
                                         suffix='.json')
    with os.fdopen(handle, 'w', encoding='utf-8') as out:
        json.dump(beat, out, ensure_ascii=False)
    replace_with_retry(temporary, folder / f'{job}.json')


def limit(job):
    """Returns how old a job's heartbeat may get before it is stale.

    The weekly job is due every 7 days and may be weeklyStaleHours late;
    every other job may be hookStaleMinutes old.
    """
    if job == WEEKLY:
        return WEEK + datetime.timedelta(
            hours=settings.read_setting('weeklyStaleHours'))
    return datetime.timedelta(minutes=settings.read_setting('hookStaleMinutes'))


def describe_limit(job):
    """Returns a job's stale limit in plain words."""
    if job == WEEKLY:
        hours = settings.read_setting('weeklyStaleHours')
        return f'7 days + {hours} hours'
    minutes = settings.read_setting('hookStaleMinutes')
    return f'{minutes} minutes'


def _read(path):
    """Returns one heartbeat file as a dict; an unreadable one has no time."""
    try:
        beat = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        beat = None
    if not isinstance(beat, dict):
        return {'job': path.stem, 'last_worked_at': None, 'ok': False,
                'error': 'the heartbeat file cannot be read'}
    return {'job': path.stem, 'last_worked_at': beat.get('last_worked_at'),
            'ok': beat.get('ok') is True, 'error': beat.get('error')}


def _event_time(job, events):
    """Returns the time of the newest event a hook serves (module doc)."""
    began, prompted = events[:2]
    return began if job == SESSION_START else prompted


def _is_stale(job, when, at, events):
    """Tells whether a job whose heartbeat says when is stale (module doc)."""
    if when is None:
        return True  # a heartbeat that cannot be read
    if job == PRE_COMPACT:
        compacted = events[2]
        return compacted is not None and compacted - when > limit(job)
    if job in TURN_JOBS:
        # It beats at the turn's end: stale only when the person's newest prompt
        # is older than the limit and the heartbeat older than that prompt (the
        # turn ended long ago without it), never during a running turn.
        prompted = events[1]
        return (prompted is not None and at - prompted > limit(job)
                and when < prompted)
    if job in HOOK_JOBS:
        happened = _event_time(job, events)
        return happened is not None and happened - when > limit(job)
    return at - when > limit(job)


def _never_seen(job, first_seen, events):
    """Returns the stale entry of a hook with no heartbeat, or None.

    Stale only when its event happened more than its limit after
    second-nature was first seen running (the oldest heartbeat).
    """
    happened = _event_time(job, events)
    if happened is None or happened - first_seen <= limit(job):
        return None
    event = ('a session began' if job == SESSION_START
             else 'the person sent a message')
    return {'job': job, 'last_worked_at': None, 'ok': False, 'stale': True,
            'error': f'no heartbeat, though {event} at '
                     f'{happened:%Y-%m-%d %H:%M}'}


def judge(home, at=None):
    """Reads every heartbeat and marks each stale or not (module doc).

    Args:
        home: the memory home.
        at: the time to judge at; now when None.

    Returns:
        A list, by job name, of dicts with job, last_worked_at, ok and stale
        (and error when the job last failed). A heartbeat with no readable
        time is stale; a hook with no heartbeat is listed only when stale.
    """
    at = at or now()
    judged = {}
    for path in sorted((home / HEALTH_FOLDER).glob('*.json')):
        if path.name.startswith('.'):
            continue  # the watchdog's state, caches and files being written
        beat = _read(path)
        judged[beat['job']] = beat
    times = {job: parse_time(beat['last_worked_at'])
             for job, beat in judged.items()}
    known = [when for when in times.values() if when is not None]
    first_seen = min(known) if known else None
    hooks = [times.get(job) or first_seen for job in HOOK_JOBS]
    hooks = [when for when in hooks if when is not None]
    events = activity.latest(home, min(hooks)) if hooks else (None,) * 3
    for job, beat in judged.items():
        beat['stale'] = _is_stale(job, times[job], at, events)
        if not beat['error']:
            del beat['error']
    for job in MISSING_IS_STALE:
        if job not in judged and first_seen is not None:
            missing = _never_seen(job, first_seen, events)
            if missing:
                judged[job] = missing
    return [judged[job] for job in sorted(judged)]


def weekly_due(home, at=None):
    """Tells whether the weekly run is due.

    It is due with no weekly heartbeat, a failed or unreadable one, or one
    older than 7 days.
    """
    path = home / HEALTH_FOLDER / f'{WEEKLY}.json'
    if not path.exists():
        return True
    beat = _read(path)
    when = parse_time(beat['last_worked_at'])
    return when is None or not beat['ok'] or (at or now()) - when > WEEK


def stale_line(beat):
    """Returns the plain line that tells the person a job has stopped."""
    when = parse_time(beat['last_worked_at'])
    job = beat['job']
    if when is None and beat.get('error', '').startswith('no heartbeat'):
        error = beat['error']
        return (f'{PREFIX}{job} has never worked: {error} '
                f'(limit {describe_limit(job)})')
    since = (when.astimezone().strftime('%Y-%m-%d %H:%M') if when
             else 'an unreadable time')
    return (f'{PREFIX}{job} has not worked since {since} '
            f'(limit {describe_limit(job)})')
