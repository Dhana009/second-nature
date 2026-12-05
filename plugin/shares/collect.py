"""Collects new messages from the second-nature Telegram bot, then exits.

Run once (launchd runs it every 5 minutes): python3 collect.py [--no-react]
Each message becomes one item folder in the shares home (items.py): its
item.json, its file (a voice note, a photo) and, for a voice note, said.txt.
An item already saved is skipped; nothing is deleted or overwritten. After
saving, a reaction (the sharesReaction setting) goes on the person's
message; the bot
never sends text. A voice note right after a link (within
sharesReasonMinutes) or replying to it is that link's reason (reason_of).
Prints one JSON line: what was saved. The token is never printed.
"""
import argparse
import datetime
import json
import re
import sys

import backup
import config
import items
import lock as memory_lock  # plugin/memory, put on the path by config
import speech
import telegram

STATE = '.collector.json'
LOCK = '.collect.lock'
MAX_SPEECH_TRIES = 3
DOWNLOAD_TRIES = 'download-tries.log'
URL = re.compile(r'https?://\S+')
FILE_KINDS = (('voice', 'voice.oga'), ('audio', 'audio'),
              ('video_note', 'video.mp4'), ('video', 'video.mp4'),
              ('document', 'document'))
SPOKEN = ('voice', 'audio')


def _kind(message, links):
    """voice, audio, photo, video, document, link, text or other."""
    for key, _ in FILE_KINDS:
        if key in message:
            return 'video' if key == 'video_note' else key
    if 'photo' in message:
        return 'photo'
    if links:
        return 'link'
    return 'text' if message.get('text') else 'other'


def _links(message):
    """Every link in the message's text or caption, in order, once each."""
    text = message.get('text') or message.get('caption') or ''
    found = []
    for entity in (message.get('entities') or
                   message.get('caption_entities') or []):
        if entity.get('type') == 'text_link':
            found.append(entity.get('url'))
        elif entity.get('type') == 'url':
            start, length = entity['offset'], entity['length']
            # offsets count UTF-16 units
            raw = text.encode('utf-16-le')
            found.append(raw[start * 2:(start + length) * 2]
                         .decode('utf-16-le'))
    found += URL.findall(text)
    return [link for number, link in enumerate(found)
            if link and link not in found[:number]]


def _file(message, kind):
    """(file_id, file name to save as) of the message's file, or None."""
    if 'photo' in message:
        return message['photo'][-1]['file_id'], 'photo.jpg'
    for key, name in FILE_KINDS:
        if key in message:
            part = message[key]
            if key in ('audio', 'document'):
                original = part.get('file_name') or ''
                suffix = original.rsplit('.', 1)[-1] if '.' in original \
                    else 'bin'
                name = (f'{kind}.{suffix}' if key == 'audio'
                        else f"document-{original or 'file.bin'}")
            return part['file_id'], name.replace('/', '_')
    return None


def _reason_of(home, item, when):
    """The id of the link this voice note gives the reason for, or None."""
    nearby = items.items_near(home, when)
    reply = item.get('reply_to')
    chat = item['telegram']['chat_id']
    if reply is not None:
        for folder, other in nearby:
            ids = other.get('telegram', {})
            if ids.get('message_id') == reply and ids.get('chat_id') == chat:
                return folder.name
    earlier = [(folder, other) for folder, other in nearby
               if other.get('telegram', {}).get('chat_id') == chat
               and other.get('kind') == 'link'
               and other.get('date', '') <= item['date']
               and folder.name != str(item['update_id'])]
    if not earlier:
        return None
    folder, last = earlier[-1]
    window = datetime.timedelta(minutes=config.get('sharesReasonMinutes'))
    then = datetime.datetime.fromisoformat(last['date'])
    if when - then <= window:
        return folder.name
    return None


def save_message(bot, home, update):
    """Saves one update's message as an item; returns its folder or None.

    None when the folder already holds item.json (saved before).
    """
    message = update['message']
    when = datetime.datetime.fromtimestamp(message['date']).astimezone()
    folder = items.item_dir(home, when, update['update_id'])
    if (folder / items.ITEM).exists():
        return None
    links = _links(message)
    kind = _kind(message, links)
    item = {
        'update_id': update['update_id'],
        'date': when.isoformat(timespec='seconds'),
        'kind': kind,
        'text': message.get('text') or message.get('caption') or '',
        'links': links,
        'reply_to': (message.get('reply_to_message') or {}).get(
            'message_id'),
        'telegram': {'message_id': message['message_id'],
                     'chat_id': message['chat']['id'],
                     'from_id': (message.get('from') or {}).get('id')},
    }
    attached = _file(message, kind)
    if attached:
        file_id, name = attached
        try:
            if not (folder / name).exists():
                items.write_new(folder / name, bot.download(file_id))
            item['file'] = name
        except telegram.TelegramError as error:
            # getFile's refusal of files over 20 MB is final: keep the item
            # without the file. Any other error stops the run, so the message
            # is read again next time. Once sharesDownloadGiveUpHours have
            # passed since the first failure, the item is kept without the
            # file: a short outage never loses a file, and one bad file cannot
            # block the messages after it for good.
            if 'too big' not in str(error).lower():
                folder.mkdir(parents=True, exist_ok=True)
                items.add_try(folder, DOWNLOAD_TRIES, str(error))
                give_up = float(config.get('sharesDownloadGiveUpHours'))
                if items.first_try_age_hours(folder, DOWNLOAD_TRIES) < give_up:
                    raise
            item['file_error'] = str(error)
            print(f'file not saved: {error}', file=sys.stderr)
    if kind in SPOKEN:
        item['reason_of'] = _reason_of(home, item, when)
    folder.mkdir(parents=True, exist_ok=True)
    items.write_json_new(folder / items.ITEM, item)
    return folder


def _react(bot, folder):
    emoji = config.get('sharesReaction')
    if not emoji:
        return
    ids = items.read_json(folder / items.ITEM)['telegram']
    try:
        bot.call('setMessageReaction', chat_id=ids['chat_id'],
                 message_id=ids['message_id'],
                 reaction=[{'type': 'emoji', 'emoji': emoji}])
    except telegram.TelegramError as error:
        print(f'reaction failed: {error}', file=sys.stderr)


def transcribe_waiting(home):
    """Writes said.txt for every voice item that has none yet.

    A note that failed MAX_SPEECH_TRIES times is left alone.
    Returns how many notes were turned into text.
    """
    done = 0
    for folder, item in items.all_items(home):
        if item.get('kind') not in SPOKEN or not item.get('file'):
            continue
        if (folder / items.SAID).exists():
            continue
        if items.tries(folder, items.SPEECH_TRIES) >= MAX_SPEECH_TRIES:
            continue
        text = speech.transcribe(folder / item['file'])
        if text:
            items.write_new(folder / items.SAID, text + '\n')
            done += 1
        else:
            items.add_try(folder, items.SPEECH_TRIES, 'no text')
    return done


def _allowed(message, senders):
    return str((message.get('from') or {}).get('id')) in senders


def collect(home, react=True):
    """One collection run; returns the summary printed as JSON."""
    env_file = config.path('sharesEnvFile')
    token = telegram.read_token(env_file)
    if not token:
        return {'ok': False, 'error': f'no TELEGRAM_BOT_TOKEN in {env_file}'}
    senders = telegram.allowed_senders(env_file)
    if not senders:  # before getUpdates, so no message is read and dropped
        return {'ok': False, 'error': 'no allowFrom list in access.json '
                f'beside {env_file}: nobody is allowed, nothing is kept'}
    bot = telegram.Bot(token, config.get('sharesTelegramApi'))
    state = items.read_json(home / STATE) or {}
    params = {'timeout': 0, 'allowed_updates': ['message']}
    if state.get('offset'):
        params['offset'] = state['offset']
    summary = {'ok': True, 'saved': [], 'already_saved': 0, 'not_allowed': 0}
    try:
        updates = bot.call('getUpdates', **params)
        for update in updates:
            message = update.get('message')
            if message and not _allowed(message, senders):
                summary['not_allowed'] += 1
            elif message:
                folder = save_message(bot, home, update)
                if folder is None:
                    summary['already_saved'] += 1
                else:
                    summary['saved'].append(
                        f'{folder.parent.name}/{folder.name}')
                    if react:
                        _react(bot, folder)
            state['offset'] = update['update_id'] + 1
            (home / STATE).write_text(json.dumps(state), encoding='utf-8')
    except telegram.TelegramError as error:
        summary.update(ok=False, error=str(error))
    summary['transcribed'] = transcribe_waiting(home)
    # prep.md and the talks written since the last run go in with them
    try:
        summary['committed'] = backup.commit_shares(home)
    except backup.gitcmd.GitError as error:
        summary.update(ok=False, backup_error=str(error))
    return summary


def main(argv=None):
    """Runs one collection unless another run holds the lock."""
    parser = argparse.ArgumentParser(
        description=__doc__.split('\n', maxsplit=1)[0])
    parser.add_argument('--no-react', action='store_true',
                        help='save only; put no reaction on the messages')
    args = parser.parse_args(argv)
    home = config.shares_home()
    home.mkdir(parents=True, exist_ok=True)
    with (home / LOCK).open('w') as lock:
        try:
            memory_lock.take(lock, wait=False)
        except OSError:
            print(json.dumps({'ok': True, 'skipped': 'another run is on'}))
            return 0
        summary = collect(home, react=not args.no_react)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
