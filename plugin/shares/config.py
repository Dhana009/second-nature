"""The share inbox's settings and folders, read in one place.

Every value comes from the plugin's userConfig (plugin/memory/settings.py,
decision 0034). Run as `python3 config.py <setting>` to print one setting,
paths expanded, for the shell scripts; `python3 config.py shares-home`
prints the shares home.
"""
import os
import sys
from pathlib import Path

MEMORY = Path(__file__).resolve().parent.parent / 'memory'
if str(MEMORY) not in sys.path:
    sys.path.insert(0, str(MEMORY))
# pylint: disable=wrong-import-position
import home  # noqa: E402
import layout  # noqa: E402
import settings  # noqa: E402

SHARES_ENV = 'SECOND_NATURE_SHARES_HOME'


def get(name):
    """Returns one setting, as settings.read_setting gives it."""
    return settings.read_setting(name)


def path(name):
    """Returns a path setting with ~ expanded."""
    return Path(os.path.expanduser(str(get(name))))


def shares_home():
    """The shares home: SECOND_NATURE_SHARES_HOME, the setting, else
    <memoryHome>/shares."""
    chosen = os.environ.get(SHARES_ENV) or get('sharesHome')
    if chosen:
        return Path(os.path.expanduser(chosen)).resolve()
    return home.find_home() / layout.SHARES


def fluidaudio_cli():
    """The fluidaudiocli program install_speech.sh builds."""
    return path('speechToolsDir') / '.build' / 'release' / 'fluidaudiocli'


def main(argv):
    """Prints the setting named by argv[0] (or the shares home)."""
    if not argv:
        print('usage: config.py <setting>|shares-home|fluidaudio-cli',
              file=sys.stderr)
        return 2
    if argv[0] == 'shares-home':
        print(shares_home())
    elif argv[0] == 'fluidaudio-cli':
        print(fluidaudio_cli())
    else:
        value = get(argv[0])
        print(os.path.expanduser(value) if isinstance(value, str) else value)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
