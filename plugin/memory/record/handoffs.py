"""say-it-once's handoff for a session, when that plugin is installed (0016).

say-it-once (a separate plugin) writes a handoff before a compaction: the file
<sayItOnceHandoffs>/<session id>.md. The door only reads it, to keep its text
in the session's episode under "## Handoff (say-it-once)", marked as the
agent's words, never as the person's (0023). Without say-it-once there is no
such file and nothing changes.
"""
from pathlib import Path

import settings


def folder():
    """Returns say-it-once's handoff folder (setting sayItOnceHandoffs)."""
    return Path(settings.read_setting('sayItOnceHandoffs')).expanduser()


def read(session):
    """Returns the handoff text say-it-once wrote for session, or None.

    A session id that is not a plain file name never names a file, so no
    path outside the handoff folder is read.
    """
    if not session or session in ('.', '..') or any(
            mark in session for mark in ('/', '\\', '\0')):
        return None
    try:
        text = (folder() / f'{session}.md').read_text(encoding='utf-8',
                                                     errors='replace')
    except OSError:
        return None
    return text if text.strip() else None
