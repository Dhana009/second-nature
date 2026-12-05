"""The session notes each plugin leaves for the other (decision 0037).

At session start each plugin writes a note saying it is on in this session,
so the other can see it at each message without reading Claude Code's
settings. This file is the one home of where the notes live,
<TMPDIR>/claude-plugin-notes/<session_id>/<plugin>.json (TMPDIR from the
environment, else Python's tempfile.gettempdir()), and of their form; the
session-start hook writes second-nature's note with it and the message hook
reads Unfold's with it.
"""
import json
import os
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'memory'))
from files import replace_with_retry  # noqa: E402  pylint: disable=wrong-import-position

FOLDER = 'claude-plugin-notes'
OWN = 'second-nature'
UNFOLD = 'unfold'


def folder(session):
    """Returns this session's notes folder, or None for no usable session.

    A session id that is not a plain name (empty, '.', '..' or holding a
    path separator) has no folder, so a note is never written elsewhere.
    """
    session = str(session or '')
    if (not session or session in ('.', '..')
            or any(mark in session for mark in ('/', '\\', os.sep))):
        return None
    base = os.environ.get('TMPDIR') or tempfile.gettempdir()
    return Path(base) / FOLDER / session


def write_own(session, version):
    """Writes second-nature.json for this session, whole or not at all.

    Raises:
        OSError: the folder or the note could not be written.
        ValueError: the session id is not usable as a folder name.
    """
    where = folder(session)
    if where is None:
        raise ValueError(f'no usable session id ({session!r})')
    where.mkdir(parents=True, exist_ok=True)
    temp = where / f'.{OWN}.json.{os.getpid()}'
    temp.write_text(json.dumps({'plugin': OWN, 'version': version}),
                    encoding='utf-8')
    replace_with_retry(temp, where / f'{OWN}.json')


def read(session, plugin):
    """Returns a plugin's note for this session as a dict; None for none.

    Raises:
        OSError: the note is there but cannot be read.
        ValueError: the note is there but is not a JSON object.
    """
    where = folder(session)
    if where is None:
        return None
    path = where / f'{plugin}.json'
    if not path.is_file():
        return None
    note = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(note, dict):
        raise ValueError(f'{path.name} is not a JSON object')
    return note
