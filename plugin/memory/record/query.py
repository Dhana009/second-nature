"""What the message hook's search uses: content words and how many must match.

Decision 0035, the strict search of the person's prompt (the door's own search
--query keeps every word instead, as before; plain_words):
- Content words: the prompt's words, lower-cased, split as SQLite FTS5
  splits them, without the setting stopWords ('|'-joined; the catcher reads
  the same setting). Only stop words are dropped: a 2-letter word such as
  "CI" or "PR" counts. A word with an apostrophe is left out whole when it
  is a stop word ("don't"), else only its part before the apostrophe counts
  ("kestrel's" gives "kestrel"). A prompt with no content word searches
  nothing.
- A word common in this memory (held by more than commonWordShare of the
  index's rows, and by more rows than the search weighs for one message,
  so a small memory keeps its words) never finds anything: every group of
  words the query asks for holds at least one word that is not common, so
  a prompt of only common words adds nothing. Beside a rarer word it still
  counts toward the minimum match.
- The query uses at most maxQueryWords words, the rarest in the index
  (fewest rows holding them); a word no row holds cannot match and is not
  used, though it still counts as one of the prompt's content words.
- An entry is found only when it holds at least minMatchWords different
  content words, or all of them when the prompt has fewer.
- An idea of Unfold's is shown beside the memory only when its line holds
  minMatchWords of the prompt's content words, by the same rules (0038).
- Episodes of the last episodeSearchMonths are searched; facts have no age
  limit (search --all-time also searches older episodes).
"""
import calendar
import datetime
import re

import settings

_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_TOKEN = re.compile(r'[^\W_]+')
_QUOTES = str.maketrans({'\u2019': "'", '\u2018': "'"})


def _plain(text):
    """Returns text in lower case with curly apostrophes made straight."""
    return str(text).lower().translate(_QUOTES)


def _stop_words():
    """Returns the setting stopWords as a set of lower-case words."""
    return frozenset(_plain(part).strip() for part in
                     str(settings.read_setting('stopWords')).split('|')
                     if part.strip())


def plain_words(text):
    """Returns every word of text as FTS5 splits it, lower-cased, once."""
    return list(dict.fromkeys(_TOKEN.findall(_plain(text))))


def content_words(text):
    """Returns the content words of text, each once, in the order they come."""
    stop = _stop_words()
    found = []
    for word in _WORD.findall(_plain(text)):
        if word in stop:
            continue
        word = word.split("'")[0]
        if word not in stop and word not in found:
            found.append(word)
    return found


def needed(words):
    """Returns how many different content words an entry must hold."""
    return min(int(settings.read_setting('minMatchWords')), len(words))


def holds_enough(words, text):
    """Returns whether text holds at least needed(words) different words of
    words (the prompt's content words), as FTS5 splits text; never for a
    prompt with no content word. Unfold's ideas are kept by it (0038)."""
    if not words:
        return False
    found = set(plain_words(text))
    return sum(1 for word in words if word in found) >= needed(words)


def chosen(words, held, rows, least):
    """Returns the hook's query: (its words, rarest first; the ones that are
    not common; how many different words an entry must hold).

    Args:
        words: the prompt's content words.
        held: how many index rows hold each word (missing: none).
        rows: how many rows the index holds.
        least: a word held by this many rows or fewer is never common.
    """
    share = float(settings.read_setting('commonWordShare'))
    common = max(share * rows, least)
    usable = rarest(words, held)
    rare = [word for word in usable if held[word] <= common]
    return usable, rare, needed(words)


def rarest(words, held):
    """Returns at most maxQueryWords of words, the rarest first: those held
    by the fewest index rows (held: rows per word; missing: none). A word no
    row holds cannot match and is left out. The message search and forget's
    after-check both choose their words here."""
    most = int(settings.read_setting('maxQueryWords'))
    return sorted((word for word in words if held.get(word, 0)),
                  key=lambda word: held[word])[:most]


def episodes_since(today):
    """Returns the first day (YYYY-MM-DD) of the episodes searched: today,
    episodeSearchMonths months back (the month's last day when shorter)."""
    months = int(settings.read_setting('episodeSearchMonths'))
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    month += 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day).isoformat()
