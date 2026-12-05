"""Changing the core: proposals, and which files to move out when full.

Decision 0013: a core change is first a proposal in <home>/core/.proposals/;
approving it appends its text to the core file. Decision 0042: a proposal
with mode "replace" holds the whole new text of the file instead, and
approving it replaces the file's text. When the core would pass
coreLimit, the change waits, and the files whose last change in the home's
git is oldest are proposed for moving out, enough of them to make room.
The door holds the write lock and commits.
"""
import json

import layout
import gitcmd
from record import core
from record import ids

PROPOSALS = '.proposals'
# Kept with the core's other machine files in .system/core/.
MACHINE = layout.CORE_MACHINE
ADD = 'add'
REPLACE = 'replace'


def proposal_path(home, ident):
    """Returns where proposal ident is kept.

    Raises:
        ValueError: ident is not a proposal id.
    """
    return home / MACHINE / PROPOSALS / f'{ids.check(ident)}.json'


def propose(home, name, text, source, session, created, mode=ADD):
    """Writes a proposal to change core file name: ADD appends text,
    REPLACE makes text the file's whole text (0042).

    Returns:
        (its id, its path).
    """
    ident = ids.new_id()
    path = proposal_path(home, ident)
    path.parent.mkdir(parents=True, exist_ok=True)
    proposal = {'id': ident, 'file': name, 'text': text, 'source': source,
                'session': session, 'created': created, 'mode': mode}
    if mode == REPLACE:
        # The text the rewrite starts from; approving it refuses when the
        # file has changed since, so no other change is wiped silently.
        old = core.path_for(home, name)
        proposal['base'] = core.text_of(old)
    path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n',
                    encoding='utf-8')
    return ident, path


def load(home, ident):
    """Returns proposal ident as a dict, or None when there is none."""
    path = proposal_path(home, ident)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def waiting(home):
    """Returns every proposal still waiting, oldest first."""
    folder = home / MACHINE / PROPOSALS
    return [json.loads(path.read_text(encoding='utf-8'))
            for path in sorted(folder.glob('*.json'))]


def is_rewrite(proposal):
    """Tells whether a proposal replaces its file's whole text (0042)."""
    return proposal.get('mode') == REPLACE


def changed(old, proposal):
    """Returns a core file's text once proposal is applied to old."""
    if is_rewrite(proposal):
        return proposal['text']
    return appended(old, proposal['text'])


def appended(old, text):
    """Returns a core file's text with text added on lines of its own."""
    if old and not old.endswith('\n'):
        old += '\n'
    return old + text + ('' if text.endswith('\n') else '\n')


def _last_change(home, name):
    """Returns when core file name last changed: in git, else on disk."""
    path = core.path_for(home, name)
    relative = str(path.relative_to(home))
    stamp = gitcmd.run_git(home, 'log', '-1', '--format=%ct', '--',
                           relative).strip()
    return float(stamp) if stamp else path.stat().st_mtime


def to_move(home, texts, keep, limit):
    """Returns the core files to move out so the core fits its limit.

    Args:
        home: the memory home.
        texts: every core file's text by name, as it would be.
        keep: the file being changed; it is never proposed.
        limit: the core's limit in characters.

    Returns:
        Names, the oldest last change first, just enough of them.
    """
    left = dict(texts)
    others = [name for name in texts
              if name != keep and core.path_for(home, name).exists()]
    others.sort(key=lambda name: (_last_change(home, name), name))
    moved = []
    for name in others:
        if len(core.joined(left)) <= limit:
            break
        del left[name]
        moved.append(name)
    return moved
