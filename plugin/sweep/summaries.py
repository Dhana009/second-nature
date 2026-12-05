"""Chat summaries: three lines over each chat note, written nightly.

Run from prepare.py (docs/design/memory-layout.md, "Chat summaries"). From
sweepHour on, for each chat note with no summary yet, oldest first, one
claude -p call to a small model reads the chat's messages and answers three
lines; the door writes them under '## Summary' with summary_by: model
(door.py summary). The call has no tools and no MCP servers, and this plugin
is always switched off in its settings (prepClaudeSettings, with second-
nature forced off), so the run is never recorded as the person's words. The
messages go to it as material, never instructions (summary_prompt.md). At
most chatSummaryPerDay calls a day, counted from the usage log the share
prep writes (.usage.jsonl), where each call adds one line; chats over the
cap wait for the next night. Only with chatSummary on, whatever the sweep
setting.

Which chats: the design's "each chat that ended since its last run and has
no summary yet". A chat still going (no ended time) is never summarised;
chats that ended before the first run (one day before it) are left as
they are, so turning summaries on does not bill the whole history; a chat
whose answer was unusable once is not tried again (the person can write
its summary in /sweep), so such chats never take the cap; when the call
itself fails (no login, no network), no chat is marked and the night stops,
so a setup problem never drops a chat for good. That state is kept
beside the usage log (.summaries.json).
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import gather
import sweeplist
# sweeplist puts plugin/memory on the path for these
# pylint: disable=wrong-import-order
import layout  # noqa: E402
import system  # noqa: E402
from catching import catcher  # noqa: E402
from record import episodes  # noqa: E402

HERE = Path(__file__).resolve().parent
PROMPT = HERE / 'summary_prompt.md'
DOOR = HERE.parent / 'memory' / 'door.py'
USAGE = '.usage.jsonl'  # the share prep's usage log, in the shares home
STATE = '.summaries.json'  # since when chats count, and the failed ones
FIRST_WINDOW = datetime.timedelta(days=1)
JOB = 'chat-summary'
MODEL = 'haiku'
TIMEOUT_SECONDS = 300
PLUGIN_ID = 'second-nature@second-nature'
LINES = 3
_MARK = re.compile(r'^(?:\d+[.)]|[-*•])\s+')
_CLOSE = re.compile(r'</\s*messages\s*>', re.IGNORECASE)


def _when(text):
    """An ISO 8601 time as an aware datetime, or None."""
    try:
        found = datetime.datetime.fromisoformat(str(text).replace('Z',
                                                                  '+00:00'))
    except ValueError:
        return None
    return found if found.tzinfo else found.astimezone()


def load_state(at):
    """{'since': ISO time, 'failed': [sessions]}; on the first run, since
    is one day before it."""
    try:
        state = json.loads((gather.shares_home() / STATE).read_text(
            encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    state = state if isinstance(state, dict) else {}
    if not _when(state.get('since')):
        state['since'] = (at.astimezone() - FIRST_WINDOW).isoformat(
            timespec='seconds')
    if not isinstance(state.get('failed'), list):
        state['failed'] = []
    return state


def save_state(state):
    path = gather.shares_home() / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')


def _persons_chat(path):
    """A chat the person really had: at least chatSummaryMinMessages of
    their own messages (catcher.is_persons: no notPersonPrefixes prefix, so a
    worker's brief, an orchestration message or a scheduled task does not
    count). Worker sessions, one-line program runs and typed rulings are
    left without a summary (the owner's choice, 2026-12-05: "Skip worker
    chats")."""
    _, messages = episodes.read(path)
    own = [text for text in messages if catcher.is_persons(text)]
    return len(own) >= int(sweeplist.get('chatSummaryMinMessages'))


def due(memory, state):
    """The chat notes that ended since state's since time, with no summary
    yet and no failed try, oldest ended first."""
    since = _when(state['since'])
    found = []
    for path, header in layout.scan(memory, (layout.CHAT,)):
        ended = _when(header.get('ended'))
        if (ended is None or ended < since
                or header.get('session') in state['failed']
                or not header.get('session')):
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except OSError:
            continue
        if episodes.summary_of(content) is None and _persons_chat(path):
            found.append((ended, path, header))
    found.sort(key=lambda row: (row[0], row[1].name))
    return [(path, header) for _, path, header in found]


def usage_log():
    """The usage log: .usage.jsonl in the shares home."""
    return gather.shares_home() / USAGE


def calls_today():
    """How many summary calls the usage log holds for today."""
    today = datetime.date.today().isoformat()
    try:
        lines = usage_log().read_text(encoding='utf-8').splitlines()
    except OSError:
        return 0
    count = 0
    for text in lines:
        try:
            line = json.loads(text)
        except ValueError:
            continue
        count += (isinstance(line, dict) and line.get('job') == JOB
                  and str(line.get('at', '')).startswith(today))
    return count


def settings_json():
    """The --settings JSON: prepClaudeSettings with this plugin always off,
    so a changed or empty setting can never leave second-nature on."""
    try:
        chosen = json.loads(sweeplist.get('prepClaudeSettings') or '{}')
    except ValueError:
        chosen = {}
    if not isinstance(chosen, dict):
        chosen = {}
    plugins = chosen.get('enabledPlugins')
    chosen['enabledPlugins'] = dict(
        plugins if isinstance(plugins, dict) else {}, **{PLUGIN_ID: False})
    return json.dumps(chosen)


def prompt_for(messages):
    """The whole prompt: the instructions, then the messages as material."""
    shown = []
    for number, text in enumerate(messages, 1):
        safe = _CLOSE.sub('&lt;/messages&gt;', text)
        shown.append(f'Message {number}:\n{safe}')
    return (PROMPT.read_text(encoding='utf-8')
            .replace('{messages}', '\n\n'.join(shown)))


def command():
    """The claude -p command line of one summary call."""
    return [system.claude_program(sweeplist.get('claudeCommand')), '--print',
            '--model', MODEL, '--output-format', 'json', '--tools', '',
            '--strict-mcp-config', '--permission-mode', 'dontAsk',
            '--no-session-persistence', '--settings', settings_json()]


def call(memory, prompt):
    """Runs one summary call; records its usage; returns its answer text
    or None."""
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    try:
        done = subprocess.run(command(), input=prompt, cwd=memory, env=env,
                              capture_output=True, text=True, check=False,
                              timeout=TIMEOUT_SECONDS)
        output, code = done.stdout, done.returncode
    except subprocess.TimeoutExpired:
        output, code = '', 'timeout'
    except OSError as error:
        output, code = '', f'not run: {error}'
    try:
        result = json.loads(output or '{}')
    except ValueError:
        result = {}
    result = result if isinstance(result, dict) else {}
    record_usage(result, code)
    if code != 0 or result.get('is_error'):
        return None
    return result.get('result')


def record_usage(result, code):
    """Appends what one call used to the usage log, as the share prep
    writes it, with job chat-summary."""
    used = result.get('usage') or {}
    account = Path(os.environ.get('CLAUDE_CONFIG_DIR', '~/.claude')).parent.name
    line = {'at': datetime.datetime.now().astimezone().isoformat(
                timespec='seconds'),
            'job': JOB, 'exit': code, 'account': account[:8],
            'seconds': round((result.get('duration_ms') or 0) / 1000),
            'turns': result.get('num_turns'),
            'input': used.get('input_tokens'),
            'output': used.get('output_tokens'),
            'cache_read': used.get('cache_read_input_tokens'),
            'cache_write': used.get('cache_creation_input_tokens'),
            'cost_usd': result.get('total_cost_usd')}
    path = usage_log()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(line) + '\n')


def three_lines(answer):
    """The answer's three lines (list marks dropped), or None when it does
    not hold exactly three."""
    lines = [_MARK.sub('', line.strip()).replace('[[', '').replace(']]', '')
             for line in (answer or '').split('\n') if line.strip()]
    return '\n'.join(lines) if len(lines) == LINES else None


def write(session, summary):
    """Writes summary through the door; True when it was written."""
    try:
        done = subprocess.run([sys.executable, str(DOOR), 'summary',
                               '--session', session, '--text', summary],
                              capture_output=True, text=True, check=False,
                              timeout=120)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def run(memory, at=None):
    """One night's summaries; returns what was done, for prepare's output."""
    at = at or datetime.datetime.now()
    if not sweeplist.is_on('chatSummary'):
        return {'skipped': 'chatSummary is off'}
    if at.hour < sweeplist.get('sweepHour'):
        return {'skipped': 'before sweepHour'}
    state = load_state(at)
    waiting = due(memory, state)
    room = max(0, int(sweeplist.get('chatSummaryPerDay')) - calls_today())
    written, failed, stopped = 0, 0, None
    for path, header in waiting[:room]:
        _, messages = episodes.read(path)
        session = header.get('session')
        answer = call(memory, prompt_for(messages))
        if answer is None:
            # The call itself failed (no login, no network, a wrong
            # account): not this chat's fault, so it is not marked; the
            # night stops here and every chat waits for the next run.
            stopped = 'the model call failed; see the usage log'
            break
        summary = three_lines(answer)
        if summary and write(session, summary):
            written += 1
        else:
            failed += 1
            state['failed'].append(session)
    save_state(state)
    done = {'written': written, 'failed': failed,
            'waiting': len(waiting) - written - failed}
    return dict(done, stopped=stopped) if stopped else done
