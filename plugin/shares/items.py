"""Share items on disk: one folder per item, nothing deleted or overwritten.

An item lives in <shares home>/<yyyy-mm-dd>/<id>/ with item.json (what it
is), its file (a voice note, a photo) and, later, said.txt (a voice note's
text), prep.md (what Claude found), talked.json (the closed talk). Each of
these is written once: write_new never replaces a file that exists.
Marks that grow (prep and speech tries) are append-only logs.
"""
import datetime
import json
import os
from pathlib import Path

ITEM = 'item.json'
SAID = 'said.txt'
PREP = 'prep.md'
TALKED = 'talked.json'
PREP_TRIES = 'prep-tries.log'
SPEECH_TRIES = 'speech-tries.log'


def item_dir(home, when, item_id):
    """The folder of item item_id, dated by its local datetime when."""
    return Path(home) / when.strftime('%Y-%m-%d') / str(item_id)


def write_new(path, data):
    """Writes data (str or bytes) to path only when path does not exist.

    The file appears whole or not at all (written aside, then linked in);
    a file already there is never replaced, even by a second run at once.

    Returns:
        True when written, False when path was already there.
    """
    path = Path(path)
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    raw = data.encode('utf-8') if isinstance(data, str) else data
    temp.write_bytes(raw)
    try:
        os.link(temp, path)
    except FileExistsError:
        return False
    finally:
        temp.unlink()
    return True


def write_json_new(path, data):
    """write_new for a JSON object, readable by people (indented, UTF-8)."""
    return write_new(path, json.dumps(data, ensure_ascii=False, indent=2)
                     + '\n')


def read_json(path):
    """The JSON object in path, or None when missing or unreadable."""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def all_items(home):
    """Every saved item as (folder, item), oldest first by its date."""
    found = []
    for item_file in Path(home).glob(f'*/*/{ITEM}'):
        item = read_json(item_file)
        if item is not None:
            found.append((item_file.parent, item))
    found.sort(key=lambda pair: (pair[1].get('date', ''), pair[0].name))
    return found


def items_near(home, when):
    """The items dated on when's day or the day before, oldest first."""
    days = {when.strftime('%Y-%m-%d'),
            (when - datetime.timedelta(days=1)).strftime('%Y-%m-%d')}
    found = []
    for day in days:
        for item_file in (Path(home) / day).glob(f'*/{ITEM}'):
            item = read_json(item_file)
            if item is not None:
                found.append((item_file.parent, item))
    found.sort(key=lambda pair: (pair[1].get('date', ''), pair[0].name))
    return found


def find(home, item_id):
    """The folder of the item with this id, or None."""
    for folder in Path(home).glob(f'*/{item_id}'):
        if (folder / ITEM).exists():
            return folder
    return None


def tries(folder, log_name):
    """How many tries the append-only log log_name in folder records."""
    try:
        text = (Path(folder) / log_name).read_text(encoding='utf-8')
    except OSError:
        return 0
    return len([line for line in text.splitlines() if line.strip()])


def first_try_age_hours(folder, log_name):
    """Hours since the first try the log log_name in folder records, or 0."""
    try:
        first = (Path(folder) / log_name).read_text(encoding='utf-8').split()[0]
        then = datetime.datetime.fromisoformat(first)
    except (OSError, IndexError, ValueError):
        return 0
    now = datetime.datetime.now().astimezone()
    return (now - then).total_seconds() / 3600


def add_try(folder, log_name, note):
    """Appends one try, stamped now, to the log log_name in folder."""
    stamp = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    with (Path(folder) / log_name).open('a', encoding='utf-8') as handle:
        handle.write(f'{stamp} {note}\n')


def reason_text(home, folder):
    """The text of the voice notes that are this item's reason, joined."""
    texts = []
    for other_folder, other in all_items(home):
        if other.get('reason_of') == folder.name:
            said = other_folder / SAID
            if said.exists():
                texts.append(said.read_text(encoding='utf-8').strip())
            else:
                texts.append('(voice note not turned into text yet: '
                             f'{other_folder})')
    return '\n\n'.join(texts)
