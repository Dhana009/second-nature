"""The one settings reader: the plugin's userConfig, passed or default.

Every setting is a userConfig entry in plugin/.claude-plugin/plugin.json
(decision 0034). Claude Code passes a stored value as the env variable
CLAUDE_PLUGIN_OPTION_<name>; otherwise the manifest's default applies. A value
that cannot be read counts as unset, so a bad value never breaks the memory.
"""
import json
import os
from pathlib import Path

MANIFEST = (Path(__file__).resolve().parent.parent / '.claude-plugin'
            / 'plugin.json')
OPTION_PREFIX = 'CLAUDE_PLUGIN_OPTION_'


def _passed(name):
    """Returns the raw value Claude Code passed for name, or None."""
    for key in (OPTION_PREFIX + name, OPTION_PREFIX + name.upper()):
        if key in os.environ:
            return os.environ[key]
    return None


def _parse(raw, default, least):
    """Turns a passed text into the default's type; None when unreadable.

    A number must be above 0, or at least least when the setting names a
    "min" in the manifest.
    """
    text = raw.strip()
    if isinstance(default, str):
        return text or None
    try:
        number = float(text)
    except ValueError:
        return None
    if not isinstance(default, float):
        number = int(number)
    allowed = number > 0 if least is None else number >= least
    return number if allowed else None


def is_set(name):
    """Tells whether Claude Code passed a readable value for name (the
    person changed the setting), rather than the manifest's default."""
    with MANIFEST.open(encoding='utf-8') as handle:
        entry = json.load(handle)['userConfig'][name]
    raw = _passed(name)
    return raw is not None and _parse(raw, entry['default'],
                                      entry.get('min')) is not None


def read_setting(name):
    """Returns one setting: the value Claude Code passed, else the default.

    Args:
        name: the userConfig key, such as 'linesPerMessage'.

    Returns:
        A string for a text setting; for a number, a whole number above 0,
        or a fraction above 0 when the default is a fraction (at least the
        manifest's "min" instead of above 0, when it names one).

    Raises:
        KeyError: the manifest has no such setting.
    """
    with MANIFEST.open(encoding='utf-8') as handle:
        entry = json.load(handle)['userConfig'][name]
    default = entry['default']
    raw = _passed(name)
    value = None if raw is None else _parse(raw, default, entry.get('min'))
    return default if value is None else value
