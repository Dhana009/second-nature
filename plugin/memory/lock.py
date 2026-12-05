"""The one write lock of the memory home: <home>/.system/.lock (0021).

Every write to the record holds it for the whole write, commit and index
update, so sessions writing at once lose nothing. The door takes it for
each action; the run_checks hook takes it to keep a check's fire.

Mac and Linux use fcntl.flock; Windows has no fcntl and uses msvcrt.locking
on the first byte of the same file (piece 15). Both are released when the
process dies.
"""
import contextlib
import sys
import time

import layout

if sys.platform.startswith('win'):
    import msvcrt  # pylint: disable=import-error
    fcntl = None  # pylint: disable=invalid-name
else:
    import fcntl
    msvcrt = None  # pylint: disable=invalid-name

LOCK_NAME = layout.LOCK
# The lock of the layout before layout 1 (<home>/.lock), which a door of an
# older release still takes; the migration holds it too (migrate.py).
OLD_LOCK_NAME = '.lock'
# msvcrt's own blocking lock gives up after 10 tries a second apart
# (docs.python.org/3/library/msvcrt.html); the wait here never gives up.
_WAIT_SECONDS = 0.05


def take(handle, wait=True):
    """Takes the exclusive lock on an open file.

    Raises:
        OSError: wait is False and another process holds it.
    """
    if fcntl is not None:
        fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        return
    while True:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            if not wait:
                raise
            time.sleep(_WAIT_SECONDS)


def give_back(handle):
    """Releases the lock take() took."""
    if fcntl is not None:
        fcntl.flock(handle, fcntl.LOCK_UN)
        return
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def held(home_dir, name=LOCK_NAME):
    """Holds the exclusive write lock on <home>/.system/.lock (or name)
    while inside."""
    (home_dir / name).parent.mkdir(parents=True, exist_ok=True)
    with open(home_dir / name, 'a', encoding='utf-8') as handle:
        take(handle)
        try:
            yield
        finally:
            give_back(handle)
