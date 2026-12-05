"""The folder a project fact belongs to, for the door.

A project fact is kept under its project key (decision 0028), the hash of
the repository's first commit, which names no folder. A fact's header keeps
the session that saved it, and Claude Code's transcript of that session
(<transcriptDirs>/<folder>/<session>.jsonl) records the folder it ran in;
when that folder still gives the key back, the door can be called there.
"""
import json
import os
from pathlib import Path

import sweeplist
# sweeplist puts plugin/memory on the path for this
import project  # noqa: E402  pylint: disable=wrong-import-order


def transcript_dirs():
    """The transcript folders (transcriptDirs, joined by os.pathsep)."""
    return [Path(os.path.expanduser(part))
            for part in str(sweeplist.get('transcriptDirs')).split(os.pathsep)
            if part.strip()]


def cwd_of_session(session):
    """The folder a session ran in, from its transcript, or None."""
    if not session or '/' in str(session):
        return None
    for top in transcript_dirs():
        for path in top.glob(f'*/{session}.jsonl'):
            try:
                with path.open(encoding='utf-8') as lines:
                    for raw in lines:
                        try:
                            cwd = json.loads(raw).get('cwd')
                        except (ValueError, AttributeError):
                            continue
                        if isinstance(cwd, str) and cwd:
                            return cwd
            except OSError:
                continue
    return None


def folder_for(key, session):
    """A folder of project key, from the saving session, or None."""
    cwd = cwd_of_session(session)
    if cwd and Path(cwd).is_dir() and project.project_key(cwd) == key:
        return cwd
    return None
