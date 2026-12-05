"""The few Telegram Bot API calls the share collector makes, and the token.

The token is read from the env file (sharesEnvFile) and is never printed:
every error message has it replaced by '<token>'.
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

TOKEN_KEY = 'TELEGRAM_BOT_TOKEN'
TIMEOUT_SECONDS = 60


class TelegramError(Exception):
    """A Bot API call failed; the message never holds the token."""


def read_token(env_file):
    """The bot token in env_file (KEY=VALUE lines), or None."""
    try:
        lines = Path(env_file).read_text(encoding='utf-8').splitlines()
    except OSError:
        return None
    for line in lines:
        key, _, value = line.strip().partition('=')
        if key.strip() == TOKEN_KEY:
            return value.strip().strip('"').strip("'") or None
    return None


def allowed_senders(env_file):
    """The user ids access.json beside env_file allows.

    Empty (no one is allowed) when access.json is missing or unreadable.
    """
    access = Path(env_file).parent / 'access.json'
    try:
        allow = json.loads(access.read_text(encoding='utf-8'))['allowFrom']
    except (OSError, ValueError, KeyError, TypeError):
        return set()
    return {str(sender) for sender in allow}


class Bot:
    """One bot, reached at the Bot API address api."""

    def __init__(self, token, api):
        self._token = token
        self._api = api.rstrip('/')

    def _hide(self, text):
        return str(text).replace(self._token, '<token>')

    def _open(self, url, body=None):
        request = urllib.request.Request(url, data=body)
        if body is not None:
            request.add_header('Content-Type', 'application/json')
        try:
            with urllib.request.urlopen(request,
                                        timeout=TIMEOUT_SECONDS) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode('utf-8', 'replace')[:300]
            raise TelegramError(self._hide(f'HTTP {error.code}: {detail}')) \
                from None
        except (urllib.error.URLError, OSError) as error:
            raise TelegramError(self._hide(error)) from None

    def call(self, method, **params):
        """Calls one Bot API method and returns its result."""
        raw = self._open(f'{self._api}/bot{self._token}/{method}',
                         json.dumps(params).encode('utf-8'))
        try:
            answer = json.loads(raw)
        except ValueError:
            raise TelegramError(f'{method}: not JSON') from None
        if not answer.get('ok'):
            raise TelegramError(self._hide(
                f"{method}: {answer.get('description', 'failed')}"))
        return answer.get('result')

    def download(self, file_id):
        """The bytes of a file the bot received."""
        file_path = self.call('getFile', file_id=file_id)['file_path']
        return self._open(f'{self._api}/file/bot{self._token}/{file_path}')
