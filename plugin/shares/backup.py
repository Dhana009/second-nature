"""Puts the shares into the memory home's git history, so its backup keeps them.

The shares home lives inside the memory home by default; the memory home is
a git folder backed up to a private repository (decision 0044). Telegram
keeps a bot's messages only about 24 hours and nothing is ever deleted
here, so the shares must be in that history too. Committed under the memory
home's one write lock (decision 0021), only the shares folder.
"""
# config puts plugin/memory on the path for the imports below
import config  # noqa: F401  pylint: disable=unused-import
# pylint: disable=wrong-import-order
import gitcmd
import home
import lock

IGNORED = ('.collect.lock', '.*.tmp')


def commit_shares(shares_home):
    """Commits every new or changed file of the shares home.

    Does nothing when the shares home is outside the memory home or the
    memory home is not set up yet. Returns how many files were committed.
    """
    memory = home.find_home()
    try:
        relative = shares_home.resolve().relative_to(memory)
    except ValueError:
        return 0
    if not home.is_ready(memory):
        return 0
    ignore = shares_home / '.gitignore'
    if not ignore.exists():
        ignore.write_text('\n'.join(IGNORED) + '\n', encoding='utf-8')
    with lock.held(memory):
        changed = gitcmd.run_git(memory, 'status', '--porcelain',
                                 '--untracked-files=all', '--',
                                 str(relative)).splitlines()
        if not changed:
            return 0
        home.commit_all(memory, [relative],
                        f'Shares: {len(changed)} files kept')
    return len(changed)
