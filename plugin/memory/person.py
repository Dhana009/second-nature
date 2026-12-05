"""The person the memory belongs to: the words the plugin uses for them.

The plugin carries no one's name (piece 14). It says "the person", or the
setting personName when it is set. Words an older memory or program wrote
keep working: each new word below has its old word beside it, read the same.
"""
import functools

import settings

# --source for the person's own words (decision 0007); OLD_SOURCE is the
# word memories written before piece 14 hold, accepted the same everywhere.
SOURCE = 'person'
OLD_SOURCE = 'DJ'
# The setting of prompt prefixes that are not the person's own words, and
# its old name, still read when set (the new one wins when both are set).
NOT_PERSON_PREFIXES = 'notPersonPrefixes'
OLD_NOT_PERSON_PREFIXES = 'notDjPrefixes'


def is_person_source(source):
    """Tells whether a source names the person's own words (new or old)."""
    return source in (SOURCE, OLD_SOURCE)


@functools.cache
def not_person_setting():
    """Returns the name of the prefix setting to read: the new one, unless
    only the old one was set. Settings do not change while a program runs,
    so it is worked out once."""
    if (not settings.is_set(NOT_PERSON_PREFIXES)
            and settings.is_set(OLD_NOT_PERSON_PREFIXES)):
        return OLD_NOT_PERSON_PREFIXES
    return NOT_PERSON_PREFIXES


def name():
    """Returns personName when it is set, else 'the person'."""
    return str(settings.read_setting('personName')).strip() or 'the person'


def possessive():
    """Returns "the person's", or "<personName>'s"."""
    return name() + "'s"


def messages_heading():
    """Returns a new chat's messages heading."""
    return f"## {possessive()[0].upper()}{possessive()[1:]} messages"
