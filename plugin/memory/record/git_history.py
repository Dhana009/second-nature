"""Rewrites the memory home's whole git history through a function.

Used by erase (decision 0015): every commit is exported (git fast-export),
each file version and commit message is passed through scrub, and the
result is imported over the same branches (git fast-import --force). The
old commits then belong to no branch; the reflog is expired and unreachable
objects pruned, so no git object still holds what was scrubbed. The caller
holds the write lock and has committed the working files first, so the
newest commit's files are already scrubbed and match the folder.
"""
import re

import gitcmd

_DATA = b'data '
_MARK = b'mark :'
_MODIFY = re.compile(rb'^M \d+ :(\d+) (.+)$', re.MULTILINE)


def _blob_paths(stream):
    """Returns {blob mark: the file paths it is stored at} in a stream."""
    paths = {}
    for found in _MODIFY.finditer(stream):
        path = found.group(2).strip(b'"').decode('utf-8', 'replace')
        paths.setdefault(found.group(1).decode(), set()).add(path)
    return paths


_PATH_LINE = re.compile(rb'^(M \d+ (?::\d+|[0-9a-f]{40}) |D )(.+)$')


def _renamed(line, rename):
    """A fast-export M or D line with its path passed through rename."""
    found = _PATH_LINE.match(line)
    if rename is None or not found:
        return line
    path = found.group(2)
    quoted = path.startswith(b'"') and path.endswith(b'"')
    raw = path[1:-1] if quoted else path
    new = rename(raw.decode('utf-8', 'replace')).encode('utf-8')
    return found.group(1) + (b'"' + new + b'"' if quoted else new)


def _rewritten(stream, scrub, rename=None):
    """Returns a fast-export stream with every data block passed through scrub.

    A data block is 'data <n>' and n bytes: a file version (scrub is given
    the paths it is stored at) or a commit message (no paths). Everything
    else is kept as it is.
    """
    paths = _blob_paths(stream)
    out = []
    changes = []  # one commit's file lines, deletions put first on flush
    pos = 0
    mark = None
    while pos < len(stream):
        end = stream.find(b'\n', pos)
        end = len(stream) if end < 0 else end
        line = stream[pos:end]
        pos = end + 1
        if rename is not None and _PATH_LINE.match(line):
            # A rename can give a deleted path and a written one the same
            # name in one commit: delete first, so the written file stays.
            changes.append(_renamed(line, rename) + b'\n')
            continue
        if changes:
            out += sorted(changes, key=lambda c: not c.startswith(b'D '))
            changes = []
        if line.startswith((b'blob', b'commit', b'tag', b'reset')):
            mark = None
        elif line.startswith(_MARK):
            mark = line[len(_MARK):].decode()
        if not line.startswith(_DATA):
            out.append(_renamed(line, rename) + b'\n')
            continue
        size = int(line[len(_DATA):])
        body = scrub(stream[pos:pos + size], paths.get(mark, set()))
        pos += size
        out.append(_DATA + str(len(body)).encode() + b'\n' + body)
    out += sorted(changes, key=lambda c: not c.startswith(b'D '))
    return b''.join(out)


def rewrite(home, scrub, rename=None):
    """Rewrites every commit of home, passing each file and message to scrub.

    Args:
        home: the memory home (a git repository).
        scrub: takes bytes and the set of paths (relative to home) a file
            version is stored at (empty for a commit message), returns the
            bytes with what must go removed.
        rename: takes a file's path (relative to home) and returns the path
            it is stored at instead (a name that held what must go); None
            keeps every path.
    """
    stream = gitcmd.run_git_bytes(home, 'fast-export', '--all',
                                  '--signed-tags=strip')
    gitcmd.run_git_bytes(home, 'fast-import', '--force', '--quiet',
                         data=_rewritten(stream, scrub, rename))
    gitcmd.run_git(home, 'read-tree', 'HEAD')
    gitcmd.run_git(home, 'reflog', 'expire', '--expire=now', '--all')
    gitcmd.run_git(home, 'gc', '--quiet', '--prune=now')


def _cat(home, names):
    """Returns the contents of the named objects, in order (git cat-file)."""
    if not names:
        return []
    out = gitcmd.run_git_bytes(home, 'cat-file', '--batch',
                               data=''.join(f'{n}\n' for n in names).encode())
    found, pos = [], 0
    for _ in names:
        end = out.index(b'\n', pos)
        size = int(out[pos:end].split()[2])
        found.append(out[end + 1:end + 1 + size])
        pos = end + 1 + size + 1
    return found


def contents(home):
    """Returns every blob's content and every commit's message in the store.

    Only what files and messages hold: never file names (trees) or diff
    headers, so a date in a file name is never mistaken for a leftover.
    """
    listed = gitcmd.run_git(home, 'cat-file', '--batch-all-objects',
                            '--batch-check=%(objectname) %(objecttype)')
    pairs = [line.split() for line in listed.splitlines() if line.strip()]
    names = [name for name, kind in pairs if kind in ('blob', 'commit')]
    kinds = dict(pairs)
    found = []
    for name, data in zip(names, _cat(home, names)):
        if kinds[name] == 'commit':
            data = data.split(b'\n\n', 1)[-1]
        found.append(data)
    return found


def versions(home, relative):
    """Returns every version git keeps of one file, as bytes."""
    raw = gitcmd.run_git(home, 'log', '--all', '--format=', '--raw',
                         '--no-abbrev', '--', relative)
    names = []
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) > 3 and parts[0].startswith(':') and (
                set(parts[3]) != {'0'}) and parts[3] not in names:
            names.append(parts[3])
    return _cat(home, names)
