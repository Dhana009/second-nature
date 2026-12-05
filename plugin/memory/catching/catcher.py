"""The one rule that catches the person's corrections and groups them (0030,
0009).

The end-of-turn hook (hooks/catch_on_stop.py, through the door's catch) and
count-before both use this module, so "before" and "after" are counted by
the same rule. Code only, no model.

- Only the person's own words: a prompt that starts (after spaces) with a prefix
  of the setting notPersonPrefixes is not theirs, and no prompt of a worker
  session is: a session whose first prompt starts with workerSessionPrefix
  (prompts with another notPersonPrefixes prefix before it do not count as its
  first).
- A prompt of the person's is a correction when a phrase of
  correctionStartMarkers opens it or one of its clauses within its first 60
  characters (at the start, or after . , ! ? ; : a dash or a line break; the
  filler words of _FILLERS and a leading [link] may come before it), or when a
  phrase of correctionStrongMarkers is anywhere in it. Markers are '|'-joined,
  case is ignored, and they match whole words: "stop" is not found in "stopped".
- Its content words are its lower-case words of 3+ letters, minus the
  setting stopWords (joined by '|').
- A new correction joins the earliest group whose first correction's
  content words overlap its own by Jaccard >= correctionMatchThreshold;
  else it starts a group of its own.
"""
import re

import person
import settings

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")
_MIN_LETTERS = 3
# The contract fixes where a start marker may stand: in the first 60
# characters, opening the prompt or a clause, after these filler words.
_START_CHARS = 60
_FILLERS = ('okay', 'ok', 'see', 'so', 'hey', 'and')
_CLAUSE_START = r'(?:^|(?<=[.,!?;:\n\u2013\u2014-]))'
_QUOTES = str.maketrans({'\u2019': "'", '\u2018': "'"})


def _plain(text):
    """Returns text in lower case with curly apostrophes made straight."""
    return str(text).lower().translate(_QUOTES)


def _parts(name):
    """Returns a '|'-joined text setting as a list of its non-empty parts."""
    return [part.strip() for part in str(settings.read_setting(name)).split('|')
            if part.strip()]


def _listed(name):
    """Returns a '|'-joined text setting as a list of lower-case parts."""
    return [_plain(part) for part in _parts(name)]


def _phrases(name):
    """Returns the markers of a setting as one pattern alternative."""
    return '|'.join(r'\s+'.join(re.escape(word) for word in marker.split())
                    for marker in _listed(name))


def _patterns():
    """Returns (the start-marker pattern, the strong-marker pattern).

    Either is None when its setting lists no marker.
    """
    start, strong = (_phrases('correctionStartMarkers'),
                     _phrases('correctionStrongMarkers'))
    fillers = '|'.join(_FILLERS)
    opening = (f"{_CLAUSE_START}\\s*(?:\\[[^\\]]*\\]\\s*)?"
               f"(?:(?:{fillers})(?![a-z'])[\\s,]*)*")
    return (re.compile(f"{opening}(?:{start})(?![a-z'])") if start else None,
            re.compile(f"(?<![a-z'])(?:{strong})(?![a-z'])") if strong
            else None)


def is_persons(text):
    """Tells whether a prompt is the person's own words: no notPersonPrefixes
    prefix."""
    return isinstance(text, str) and not text.lstrip().startswith(
        tuple(_parts(person.not_person_setting())))


def is_worker_session(prompts):
    """Tells whether a session's prompts, oldest first, are a worker's.

    Its first prompt starts with workerSessionPrefix; prompts with another
    notPersonPrefixes prefix before it are not its first.
    """
    worker = str(settings.read_setting('workerSessionPrefix')).strip()
    for text in prompts:
        if not isinstance(text, str):
            continue
        if worker and text.lstrip().startswith(worker):
            return True
        if is_persons(text):
            return False
    return False


def is_correction(text):
    """Tells whether a prompt of the person's is a correction (module doc)."""
    if not isinstance(text, str):
        return False
    start, strong = _patterns()
    plain = _plain(text)
    return bool((start and start.search(plain[:_START_CHARS]))
                or (strong and strong.search(plain)))


def overlap(first, second):
    """Returns the Jaccard overlap of two sets of words; 0 when both empty."""
    union = first | second
    return len(first & second) / len(union) if union else 0.0


class Grouper:
    """Puts corrections into groups of "the same correction" (module doc).

    Feed it the corrections in the order they came: seed() for each group
    already known (with its first correction), then place() for each new one.
    """

    def __init__(self):
        self._stop = frozenset(_listed('stopWords'))
        self._threshold = float(
            settings.read_setting('correctionMatchThreshold'))
        self._firsts = []

    def words(self, text):
        """Returns the content words of a correction (module doc)."""
        return frozenset(
            word for word in _WORD.findall(_plain(text))
            if len(word.replace("'", '')) >= _MIN_LETTERS
            and word not in self._stop)

    def seed(self, group, text):
        """Makes a group known by the text of its first correction."""
        self._firsts.append((group, self.words(text)))

    def place(self, ident, text):
        """Returns the group a new correction joins; ident when it is new."""
        words = self.words(text)
        for group, first in self._firsts:
            if overlap(words, first) >= self._threshold:
                return group
        self._firsts.append((ident, words))
        return ident
