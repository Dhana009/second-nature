"""Re-checking an entry against the paths it names, each time it is used.

Decision 0014: age catches no stale entry; checking against the real system
does. An entry whose text names a path (one starting with '/' or '~/', or a
relative path that exists under the project's root) is checkable. When a
named path is missing, or was modified after the entry's last_checked, the
entry needs a re-check and what the agent sees wins. Commands and settings
are not checked: no decision names how.
"""
import datetime
import re
from pathlib import Path

NOTE = ' changed since this was saved; trust what you see'
# A run of characters that can be a path: no spaces, quotes or brackets.
_TOKEN = re.compile(r'[^\s"\'`<>()\[\]{},;]+')
_TRAILING = '.:!?'
# A file modified in the same second as the check counts as unchanged:
# last_checked is kept to the second.
_SLACK_SECONDS = 1


def paths_in(text, root):
    """Returns the paths an entry's text names, in order, each once.

    Args:
        text: the entry's text.
        root: the project's top folder, or None outside a project.
    """
    found = []
    for token in _TOKEN.findall(text):
        token = token.rstrip(_TRAILING)
        if token.startswith('~/') or (token.startswith('/')
                                      and len(token) > 1):
            path = Path(token).expanduser()
        elif root and ('/' in token or '.' in token) and ':' not in token:
            path = Path(root) / token
            if not path.exists():
                continue
        else:
            continue
        if path not in found:
            found.append(path)
    return found


def changed(paths, last_checked):
    """Returns the paths missing or modified after last_checked.

    Args:
        paths: the paths an entry names.
        last_checked: the entry's last_checked, an ISO time with offset.
    """
    try:
        checked = datetime.datetime.fromisoformat(str(last_checked))
        since = checked.timestamp() + _SLACK_SECONDS
    except ValueError:
        since = None
    found = []
    for path in paths:
        try:
            modified = path.stat().st_mtime
        except OSError:
            found.append(path)
            continue
        if since is None or modified >= since:
            found.append(path)
    return found


def note(paths):
    """Returns the re-check note the agent is given for changed paths."""
    return ', '.join(str(p) for p in paths) + NOTE
