"""Prepares shared items before the person talks about them.

One claude -p per run.

Run once (launchd runs it every 30 minutes): python3 prep.py
For the oldest items with no prep.md yet (at most prepBatch), builds one
prompt from prep_prompt.md and runs claude -p with it on stdin, the AI
digest's way; Claude writes prep.md into each item's folder. Each item's
try is logged before the call (prep-tries.log), so an item that keeps
failing stops after prepMaxTries; at most prepCallsPerDay calls a day.
Prints one JSON line.
"""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

import collect
import config
import items
import system  # plugin/memory, put on the path by config

PROMPT = Path(__file__).resolve().parent / 'prep_prompt.md'
CALLS = '.prep-calls.log'
USAGE = '.usage.jsonl'  # one line per claude run: tokens, cost, time


def reason_pending(home, folder, item):
    """True while the item's reason may still come: its reason window is
    open (sharesReasonMinutes after a link) or a reason voice note has no
    text yet (and has tries left)."""
    window = datetime.timedelta(minutes=config.get('sharesReasonMinutes'))
    try:
        when = datetime.datetime.fromisoformat(item.get('date', ''))
        if (item.get('kind') == 'link'
                and datetime.datetime.now().astimezone() - when <= window):
            return True
    except (ValueError, TypeError):
        pass
    for other_folder, other in items.all_items(home):
        if (other.get('reason_of') == folder.name and other.get('file')
                and not (other_folder / items.SAID).exists()
                and items.tries(other_folder, items.SPEECH_TRIES)
                < collect.MAX_SPEECH_TRIES):
            return True
    return False


def waiting(home):
    """Items still to prepare, oldest first, as (folder, item)."""
    found = []
    for folder, item in items.all_items(home):
        if (folder / items.PREP).exists() or (folder / items.TALKED).exists():
            continue
        if item.get('reason_of'):
            continue  # prepared with the item it gives the reason for
        if reason_pending(home, folder, item):
            continue  # its reason may still come; prepared on a later run
        if items.tries(folder, items.PREP_TRIES) >= config.get('prepMaxTries'):
            continue
        found.append((folder, item))
    return found


def describe(home, folder, item):
    """One item as the prompt shows it."""
    lines = [f'### Item {folder.name}', f'- Folder: {folder}',
             f"- Kind: {item.get('kind')}", f"- Shared: {item.get('date')}"]
    if item.get('links'):
        lines.append('- Links: ' + ' '.join(item['links']))
    if item.get('text'):
        lines.append(f"- The person's text: {item['text']}")
    if item.get('file'):
        lines.append(f"- File: {folder / item['file']}")
    said = folder / items.SAID
    if said.exists():
        lines.append('- What the person said in it: '
                     + said.read_text(encoding='utf-8').strip())
    reason = items.reason_text(home, folder)
    lines.append("- The person's reason (their voice note): "
                 + (reason or 'none'))
    return '\n'.join(lines)


def build_prompt(home, batch):
    """The whole prompt for a batch of (folder, item)."""
    listed = '\n\n'.join(describe(home, folder, item)
                          for folder, item in batch)
    text = PROMPT.read_text(encoding='utf-8')
    return (text.replace('{browsers}', config.get('prepBrowsers'))
            .replace('{items}', listed))


def calls_today(home):
    """How many prep calls were made today."""
    today = datetime.date.today().isoformat()
    try:
        lines = (home / CALLS).read_text(encoding='utf-8').splitlines()
    except OSError:
        return 0
    return len([line for line in lines if line.startswith(today)])


def run_claude(home, prompt):
    """Runs claude -p with the prompt on stdin; returns its exit code."""
    # Unattended, on text anyone could have written: no shell, no browser,
    # no memory writes; only reading and writing in the shares home, and the
    # web. (The web can still carry out what was read there; the prompt tells
    # claude to ignore instructions found in shared pages.)
    here = f'/{Path(home).resolve()}/**'
    # Claude Code checks file writes against Edit(path) rules only.
    allowed = f'Read({here}),WebFetch,WebSearch,Edit({here})'
    command = [system.claude_program(config.get('claudeCommand')), '--print',
               '--permission-mode', 'dontAsk', '--allowedTools', allowed,
               '--add-dir', str(home), '--output-format', 'json']
    extra = config.get('prepClaudeSettings')
    if extra:
        command += ['--settings', extra]
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    try:
        done = subprocess.run(command, input=prompt, cwd=home, env=env,
                              capture_output=True, text=True, check=False,
                              timeout=config.get('prepTimeoutSeconds'))
    except subprocess.TimeoutExpired:
        return 'timeout'
    except OSError as error:
        return f'not run: {error}'
    if done.returncode:
        tail = (done.stderr or done.stdout or '').strip().splitlines()[-3:]
        print('claude: ' + ' | '.join(tail), file=sys.stderr)
    record_usage(home, done.stdout, done.returncode)
    return done.returncode


def record_usage(home, output, code):
    """Appends what one claude run used (from its JSON result) to USAGE."""
    try:
        result = json.loads(output or '{}')
    except ValueError:
        result = {}
    used = result.get('usage') or {}
    account = Path(os.environ.get('CLAUDE_CONFIG_DIR', '~/.claude')).parent.name
    line = {'at': datetime.datetime.now().astimezone().isoformat(
                timespec='seconds'),
            'job': 'share-prep', 'exit': code, 'account': account[:8],
            'seconds': round((result.get('duration_ms') or 0) / 1000),
            'turns': result.get('num_turns'),
            'input': used.get('input_tokens'),
            'output': used.get('output_tokens'),
            'cache_read': used.get('cache_read_input_tokens'),
            'cache_write': used.get('cache_creation_input_tokens'),
            'cost_usd': result.get('total_cost_usd')}
    with (Path(home) / USAGE).open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(line) + '\n')


def prep(home):
    """One prep run; returns the summary printed as JSON."""
    batch = waiting(home)[:config.get('prepBatch')]
    if not batch:
        return {'ok': True, 'prepared': [], 'note': 'nothing to prepare'}
    if calls_today(home) >= config.get('prepCallsPerDay'):
        return {'ok': True, 'prepared': [], 'note': 'call cap reached today'}
    stamp = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    with (home / CALLS).open('a', encoding='utf-8') as handle:
        handle.write(f'{stamp} {len(batch)} items\n')
    for folder, _ in batch:
        items.add_try(folder, items.PREP_TRIES, 'prep run started')
    code = run_claude(home, build_prompt(home, batch))
    prepared = [folder.name for folder, _ in batch
                if (folder / items.PREP).exists()]
    missed = [folder.name for folder, _ in batch
              if folder.name not in prepared]
    return {'ok': not missed, 'prepared': prepared, 'not_prepared': missed,
            'claude_exit': code}


def main():
    """Prepares one batch and prints the summary."""
    home = config.shares_home()
    if not home.is_dir():
        print(json.dumps({'ok': True, 'prepared': [],
                          'note': f'no shares home at {home}'}))
        return 0
    summary = prep(home)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
