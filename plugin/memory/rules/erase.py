"""What erasing a fact removes, and the check that it is gone (decision 0015).

An erase removes exactly the fact's text: its current value and each of
its history values, matched whole (also as each is written inside JSON).
In an episode, a line holding a value becomes '[erased]', so the person's other
words stay; in any other file and in the git history, the value itself
becomes '[erased]'. The person may have typed the secret in other words, so in
the person's message lines of the episode of the session that saved the entry
(in the folder and in its history) and in that session's kept prompts, each
distinctive token of the values also becomes '[erased]': a word of at least
six characters holding both a letter and a digit, not a date or time, that
no other current memory (fact, core file, skill) holds. Nothing else is
touched (no header field, no file name), so every other memory, date and
header stays byte for byte.
"""
import json
import re

import layout
from record import episodes

ERASED = '[erased]'
SHORTEST = 4
_TOKEN_CHARS = 6
# A date or a time is never a token: the person's dates are not the secret.
_DATE_OR_TIME = re.compile(r'\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}')
_ONLY_STAMP = re.compile(r'^[\d\-:./T+]+$')
_PUNCTUATION = '.,;:!?"\'()[]{}<>'
# Not scrubbed as files: git's store (rewritten through git), the index
# (rebuilt from the files) and the lock.
_SKIPPED = ('.git', layout.INDEX, layout.LOCK)
_OBJECTS = ('.git', 'objects')


def pieces(values):
    """Returns every piece of text to remove for these values, longest first.

    Raises:
        ValueError: a value is too short to look for safely.
    """
    found = set()
    for value in values:
        value = str(value).strip()
        if len(value) < SHORTEST:
            raise ValueError(f'a value of under {SHORTEST} characters cannot '
                             'be erased safely: change it instead')
        found.add(value)
        for ascii_only in (False, True):
            found.add(json.dumps(value, ensure_ascii=ascii_only)[1:-1])
    return sorted(found, key=lambda p: (-len(p), p))


def _distinctive(word):
    """Tells whether a word can be a secret: letters and digits, no date."""
    return (len(word) >= _TOKEN_CHARS
            and any(c.isalpha() for c in word)
            and any(c.isdigit() for c in word)
            and not _DATE_OR_TIME.search(word)
            and not _ONLY_STAMP.match(word))


def tokens(values, others):
    """Returns the distinctive tokens of values, longest first.

    Args:
        values: the erased entry's values.
        others: the texts of every other current memory.
    """
    found = set()
    for value in values:
        for word in str(value).split():
            word = word.strip(_PUNCTUATION)
            if _distinctive(word) and not any(word in other
                                              for other in others):
                found.add(word)
    return sorted(found, key=lambda t: (-len(t), t))


def scrub(data, found):
    """Returns bytes with each piece replaced by '[erased]'."""
    for piece in found:
        data = data.replace(piece.encode('utf-8'), ERASED.encode('utf-8'))
    return data


def _scrub_text(text, found):
    """Returns text with each piece replaced by '[erased]'."""
    for piece in found:
        text = text.replace(piece, ERASED)
    return text


def scrub_prompt(prompt, exact, toks):
    """Returns one kept prompt of the saving session with pieces erased."""
    return _scrub_text(prompt, list(exact) + list(toks))


def saving_episode(content, exact, toks, whole_lines):
    """Returns the saving session's episode with the values and tokens gone.

    Args:
        content: the episode file's text.
        exact: the values; a line holding one becomes '[erased]' when
            whole_lines (the file now), else only the value does (history).
        toks: the distinctive tokens, erased in the person's message lines only.
        whole_lines: True for the file in the folder.
    """
    content = (erase_lines(content, exact) if whole_lines
               else _scrub_text(content, exact))
    content = scrub_front(content, toks)
    return episodes.map_messages(content,
                                 lambda line: _scrub_text(line, toks))


def scrub_name(name, found):
    """Returns a file name with each piece replaced by 'erased' (a name
    holds no brackets: Obsidian refuses them)."""
    for piece in found:
        name = name.replace(piece, 'erased')
    return name


def scrub_front(content, toks):
    """Returns a note with the tokens gone from its front matter too (a
    chat's title is made from the person's first words)."""
    if not content.startswith('---\n'):
        return content
    end = content.find('\n---\n', 4)
    if end < 0:
        return content
    return _scrub_text(content[:end], toks) + content[end:]


def tokens_in_messages(content, toks):
    """Tells whether a token is still in one of the person's message lines."""
    found = []
    episodes.map_messages(content, lambda line: found.append(
        any(t in line for t in toks)) or line)
    return any(found)


def erase_lines(text, found):
    """Returns a chat's text with each line holding a piece '[erased]'; in
    its front matter only the piece itself goes, so the note stays whole."""
    front = ''
    if text.startswith('---\n') and text.find('\n---\n', 4) >= 0:
        end = text.find('\n---\n', 4) + len('\n---\n')
        front, text = _scrub_text(text[:end], found), text[end:]
    lines = text.split('\n')
    return front + '\n'.join(ERASED if any(p in line for p in found)
                             else line for line in lines)


def _skipped(relative):
    """Tells whether a file (relative, as text) is git's, the index or the
    lock."""
    return any(relative == s or relative.startswith(s + '/')
               for s in _SKIPPED)


def files(home):
    """Returns the files an erase scrubs: all but git's, the index, the lock
    and a temporary episode file a killed door left (never an episode)."""
    return sorted(p for p in home.rglob('*')
                  if p.is_file()
                  and not _skipped(p.relative_to(home).as_posix())
                  and not episodes.is_temporary(home, p))


def left_in_files(home, found):
    """Returns every file still holding a piece, relative to home.

    Every file counts, git's own files and the index included, except the
    objects in git's store, which are checked through git itself, and a
    temporary episode file a killed door left (never read, 0023).
    """
    left = []
    for path in sorted(home.rglob('*')):
        relative = path.relative_to(home)
        if (relative.parts[:2] == _OBJECTS or not path.is_file()
                or episodes.is_temporary(home, path)):
            continue
        if holds(path.read_bytes(), found):
            left.append(str(relative))
    return left


def holds(data, found):
    """Tells whether bytes hold any piece."""
    return any(piece.encode('utf-8') in data for piece in found)
