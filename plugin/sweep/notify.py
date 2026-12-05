"""The one Telegram note that a sweep list is ready: information only.

Sent with the share bot (sharesEnvFile, sharesTelegramApi) to each person
access.json allows, when sweepNotify is on, at most once a day (the day is
kept in <home>/health/.sweep-notified.json, out of git). No buttons; no
answer is read. The token is never printed: Bot hides it in every error.
"""
import datetime
import json
import os
import sys
from pathlib import Path

import sweeplist

SHARES = Path(__file__).resolve().parent.parent / 'shares'
if str(SHARES) not in sys.path:
    sys.path.insert(0, str(SHARES))
# pylint: disable=wrong-import-position
import telegram  # noqa: E402

STATE = (sweeplist.layout.HEALTH, '.sweep-notified.json')
TEXT = '🧹 memory sweep ready: {count} items ({kinds}). Type /sweep in Claude.'


def _state(memory):
    return memory.joinpath(*STATE)


def sent_on(memory):
    """The day the last note was sent, or None."""
    try:
        return json.loads(_state(memory).read_text(encoding='utf-8'))['day']
    except (OSError, ValueError, KeyError, TypeError):
        return None


def text_for(items):
    """The note's one line for the open items."""
    return TEXT.format(count=len(items), kinds=sweeplist.kinds_text(items))


def send(memory, items, today=None):
    """Sends the note for items when allowed; returns what happened."""
    today = today or datetime.date.today().isoformat()
    if not sweeplist.is_on('sweepNotify'):
        return {'sent': False, 'why': 'sweepNotify is off'}
    if not items:
        return {'sent': False, 'why': 'no open items'}
    if sent_on(memory) == today:
        return {'sent': False, 'why': 'already sent today'}
    env_file = os.path.expanduser(str(sweeplist.get('sharesEnvFile')))
    token = telegram.read_token(env_file)
    people = sorted(telegram.allowed_senders(env_file))
    if not token or not people:
        return {'sent': False, 'why': 'no bot token or no allowed person'}
    bot = telegram.Bot(token, str(sweeplist.get('sharesTelegramApi')))
    try:
        for person in people:
            bot.call('sendMessage', chat_id=int(person),
                     text=text_for(items))
    except (telegram.TelegramError, ValueError) as error:
        return {'sent': False, 'why': f'Telegram: {error}'}
    path = _state(memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'day': today}) + '\n', encoding='utf-8')
    return {'sent': True, 'to': len(people)}
