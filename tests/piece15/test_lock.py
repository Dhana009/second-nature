"""Piece 15: the write lock on Mac, Linux and Windows (cross-platform 3.1)."""
import subprocess
import sys
import textwrap

import pytest

import lock

WRITER = textwrap.dedent('''
    import sys
    from pathlib import Path
    sys.path.insert(0, sys.argv[1])
    import lock
    home = Path(sys.argv[2])
    for _ in range(40):
        with lock.held(home):
            path = home / 'count.txt'
            value = int(path.read_text() or '0') if path.exists() else 0
            path.write_text(str(value + 1))
''')


def test_two_writers_at_once_lose_nothing(tmp_path):
    """Guards: two sessions writing to the memory at the same moment, on any
    system (msvcrt on Windows, fcntl elsewhere), and one write is lost."""
    from p15help import PLUGIN  # pylint: disable=import-outside-toplevel
    script = tmp_path / 'writer.py'
    script.write_text(WRITER, encoding='utf-8')
    runs = [subprocess.Popen([sys.executable, str(script),
                              str(PLUGIN / 'memory'), str(tmp_path)])
            for _ in range(2)]
    assert [run.wait(timeout=120) for run in runs] == [0, 0]
    assert (tmp_path / 'count.txt').read_text() == '80'


def test_a_held_lock_refuses_a_no_wait_taker(tmp_path):
    """Guards: the share collector starting while another run holds its lock
    runs twice at once instead of skipping (collect.py's no-wait lock)."""
    path = tmp_path / '.collect.lock'
    holder = subprocess.Popen(
        [sys.executable, '-c', textwrap.dedent(f'''
            import sys, time
            sys.path.insert(0, {str(lock.__file__.rsplit("lock.py", 1)[0])!r})
            import lock
            with open({str(path)!r}, 'w') as handle:
                lock.take(handle)
                print('held', flush=True)
                time.sleep(5)
        ''')], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == 'held'
    with open(path, 'w', encoding='utf-8') as handle:
        with pytest.raises(OSError):
            lock.take(handle, wait=False)
    holder.wait(timeout=30)
