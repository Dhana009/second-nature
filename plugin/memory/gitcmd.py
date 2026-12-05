"""Runs git as a program, cut off from any git setting the caller inherits."""
import os
import subprocess

# Variables that would point git at another repository than the one asked.
_INHERITED = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')

# The memory home's commits are made by the door; the caller's own
# GIT_AUTHOR_* and GIT_COMMITTER_* variables still win over these.
_IDENTITY = ('-c', 'user.name=second-nature door',
             '-c', 'user.email=door@second-nature.invalid',
             '-c', 'commit.gpgsign=false')


class GitError(Exception):
    """A git command failed."""


def run_git_bytes(cwd, *args, data=None):
    """Runs one git command in cwd with data (bytes) on stdin; its stdout.

    Raises:
        GitError: git exited with a non-zero code.
    """
    env = {k: v for k, v in os.environ.items() if k not in _INHERITED}
    done = subprocess.run(['git', *_IDENTITY, *args], cwd=cwd, env=env,
                          input=data, capture_output=True, check=False)
    if done.returncode != 0:
        error = done.stderr.decode('utf-8', 'replace').strip()
        raise GitError(f'git {args[0]} failed: {error}')
    return done.stdout


def run_git(cwd, *args):
    """Runs one git command in cwd and returns its stdout.

    Args:
        cwd: the folder git runs in.
        *args: the git command and its options.

    Returns:
        What git printed on stdout.

    Raises:
        GitError: git exited with a non-zero code.
    """
    env = {k: v for k, v in os.environ.items() if k not in _INHERITED}
    done = subprocess.run(['git', *_IDENTITY, *args], cwd=cwd, env=env,
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise GitError(f'git {args[0]} failed: {done.stderr.strip()}')
    return done.stdout
