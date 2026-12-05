"""Session activity: when a session last began and when the person last wrote.

Hooks beat only for the events they serve, so they are judged by those
events, read from Claude Code's session transcripts (*.jsonl under the
transcriptDirs folders, laid out <folder>/<project>/<session>.jsonl):

- began: the newest transcript's creation time (macOS birth time, else its
  first line's timestamp): when a session last began (session_start).
- prompted: the newest "type": "user" line with a text prompt (not a tool
  result) in the most recently changed transcript, by its timestamp, read
  from the file's last 256 KB only: when the person last sent a message
  (search_on_prompt).
- compacted: the newest line flagged isCompactSummary in that same tail:
  when a session was last compacted (pre_compact, 0016).

For speed, only project folders changed since a given time are listed (a
folder changes when a session file is made in it), and the answer is cached
in <home>/health/.activity.json for at most activityCacheSeconds.
"""
import datetime
import json
import os
import time
from pathlib import Path

from files import replace_with_retry
import layout
import settings
import transcript

TRANSCRIPTS_ENV = 'SECOND_NATURE_TRANSCRIPT_DIRS'
CACHE = '.activity.json'
_HEALTH = layout.HEALTH


def transcript_dirs():
    """Returns the transcript folders: the env override, else transcriptDirs.

    Both hold folders joined by os.pathsep (':' on Mac and Linux, ';' on
    Windows).
    """
    joined = (os.environ.get(TRANSCRIPTS_ENV)
              or settings.read_setting('transcriptDirs'))
    return [str(Path(part).expanduser())
            for part in joined.split(os.pathsep) if part]


def _stamp(text):
    """Returns a transcript line's timestamp as epoch seconds, or None."""
    try:
        when = datetime.datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    return when.timestamp() if when.tzinfo is not None else None


def _transcripts(folders, since):
    """Yields (path, its stat) of each transcript in folders changed since.

    Args:
        folders: the transcript folders.
        since: epoch seconds; project folders last changed before are skipped.
    """
    for folder in folders:
        root = Path(folder)
        if not root.is_dir():
            continue
        places = [root] + [p for p in root.iterdir() if p.is_dir()]
        for place in places:
            try:
                if place != root and place.stat().st_mtime < since:
                    continue
                for path in place.glob('*.jsonl'):
                    yield path, path.stat()
            except OSError:
                continue  # removed while we looked


def _first_stamp(path):
    """Returns the first line's timestamp of a transcript, or None."""
    try:
        with path.open(encoding='utf-8', errors='replace') as handle:
            return _stamp(json.loads(handle.readline()).get('timestamp'))
    except (OSError, ValueError, AttributeError):
        return None


def _began(path, stat):
    """Returns when a transcript was made: birth time, else first line."""
    born = getattr(stat, 'st_birthtime', None)
    return born if born else _first_stamp(path)


def _last_times(path):
    """Returns (newest prompt, newest compaction summary) timestamps in a
    transcript's tail, each None when there is none."""
    try:
        lines = transcript.tail_lines(path)
    except OSError:
        return None, None
    prompted = compacted = None
    for line in reversed(lines):
        if prompted is None and transcript.is_typed(line):
            prompted = _stamp(line.get('timestamp'))
        if compacted is None and line.get('isCompactSummary'):
            compacted = _stamp(line.get('timestamp'))
        if prompted is not None and compacted is not None:
            break
    return prompted, compacted


def _scan(folders, since):
    """Returns (began, prompted, compacted), each epoch seconds or None
    (module doc)."""
    began = None
    newest, newest_change = None, None
    for path, stat in _transcripts(folders, since):
        born = _began(path, stat)
        if born is not None and (began is None or born > began):
            began = born
        if newest_change is None or stat.st_mtime > newest_change:
            newest, newest_change = path, stat.st_mtime
    return (began, *(_last_times(newest) if newest else (None, None)))


def _cached(path, folders, since):
    """Returns the cached (began, prompted, compacted) if good, else None.

    Good means younger than activityCacheSeconds, for the same folders, and
    made listing at least the folders asked for now. With
    activityCacheSeconds 0 the answer is never reused.
    """
    seconds = settings.read_setting('activityCacheSeconds')
    if seconds <= 0:
        return None
    try:
        kept = json.loads(path.read_text(encoding='utf-8'))
        fresh = time.time() - kept['made'] <= seconds
        if fresh and kept['folders'] == folders and kept['since'] <= since:
            return kept['began'], kept['prompted'], kept['compacted']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _keep(path, folders, since, found):
    """Caches (began, prompted, compacted), replacing the file in one
    step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    temporary.write_text(json.dumps({
        'made': time.time(), 'folders': folders, 'since': since,
        'began': found[0], 'prompted': found[1], 'compacted': found[2]}),
        encoding='utf-8')
    replace_with_retry(temporary, path)


def _as_time(epoch):
    """Returns epoch seconds as a local time with its offset, or None."""
    if epoch is None:
        return None
    return datetime.datetime.fromtimestamp(epoch).astimezone()


def latest(home, since):
    """Returns (began, prompted, compacted): when a session last began, the
    person last wrote, and a session was last compacted.

    Args:
        home: the memory home (its health folder holds the cache).
        since: a time; project folders not changed since then are not
            listed (the oldest heartbeat being judged).

    Returns:
        Three local times with offset, each None when there is none.
    """
    folders = transcript_dirs()
    since_epoch = since.timestamp()
    cache = home / _HEALTH / CACHE
    found = _cached(cache, folders, since_epoch)
    if found is None:
        found = _scan(folders, since_epoch)
        _keep(cache, folders, since_epoch, found)
    return tuple(_as_time(found[n]) for n in range(3))
