"""Works out the project key of a folder (decision 0028), and its root.

A project is the git repository: its key is the hash of the repository's
first commit, so every worktree and clone of it has the same key.
"""
from pathlib import Path

import gitcmd


def root(cwd):
    """Returns the top folder of the git repository holding cwd, or None."""
    if not Path(cwd).is_dir():
        return None
    try:
        top = gitcmd.run_git(cwd, 'rev-parse', '--show-toplevel').strip()
    except gitcmd.GitError:
        return None
    return Path(top) if top else None


def repo_name(cwd):
    """Returns the name of the repository's own folder on disk, or None.

    A worktree names the repository it belongs to (the folder holding its
    common git folder), so every worktree of a project gives one name.
    """
    if not Path(cwd).is_dir():
        return None
    try:
        common = gitcmd.run_git(cwd, 'rev-parse', '--path-format=absolute',
                                '--git-common-dir').strip()
    except gitcmd.GitError:
        return None
    if not common:
        return None
    common = Path(common)
    return (common.parent if common.name == '.git' else common).name


def project_key(cwd):
    """Returns the project key of the folder cwd, or None.

    Args:
        cwd: any folder.

    Returns:
        The first commit's hash (the first in sorted order if the repository
        has several roots), or None when cwd is not in a git repository or
        the repository has no commit yet.
    """
    if not Path(cwd).is_dir():
        return None
    try:
        roots = gitcmd.run_git(cwd, 'rev-list', '--max-parents=0', 'HEAD')
    except gitcmd.GitError:
        return None
    roots = sorted(roots.split())
    return roots[0] if roots else None
