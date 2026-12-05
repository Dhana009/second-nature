"""The person's typed messages in a Claude Code session transcript (*.jsonl).

A transcript has one JSON object per line. A message the person typed is a
"type": "user" line, not marked isMeta or isCompactSummary (text Claude Code
added itself), whose content is text: a string, or text blocks. A tool's
answer is also a "type": "user" line, and is not theirs.
"""
import json
import os

TAIL_BYTES = 256 * 1024


def is_typed(line):
    """Tells whether a transcript line is a message the person typed."""
    if (line.get('type') != 'user' or line.get('isMeta')
            or line.get('isCompactSummary')):
        return False
    content = (line.get('message') or {}).get('content')
    if isinstance(content, str):
        return bool(content.strip())
    return isinstance(content, list) and any(
        isinstance(part, dict) and part.get('type') == 'text'
        for part in content) and not any(
            isinstance(part, dict) and part.get('type') == 'tool_result'
            for part in content)


def typed_text(line):
    """Returns the text of a typed message exactly as the person typed it."""
    content = line['message']['content']
    if isinstance(content, str):
        return content
    return '\n'.join(part.get('text') or '' for part in content
                     if isinstance(part, dict) and part.get('type') == 'text')


def typed_texts(path):
    """Yields the person's typed messages in a transcript from its start,
    lazily.

    A caller that needs only the first ones stops early and reads no more.

    Raises:
        OSError: the file cannot be read.
    """
    with open(path, encoding='utf-8', errors='replace') as handle:
        for raw in handle:
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if isinstance(line, dict) and is_typed(line):
                yield typed_text(line)


def typed_messages(path):
    """Returns the person's typed messages in a transcript, in order.

    Returns:
        A list of {"text": the message as typed, "at": its timestamp}.
    """
    messages = []
    with open(path, encoding='utf-8', errors='replace') as handle:
        for raw in handle:
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if isinstance(line, dict) and is_typed(line):
                messages.append({'text': typed_text(line),
                                 'at': line.get('timestamp')})
    return messages


def tail_lines(path, size=TAIL_BYTES):
    """Returns the JSON objects in a transcript's last size bytes, in order.

    Raises:
        OSError: the file cannot be read.
    """
    with open(path, 'rb') as handle:
        end = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, end - size))
        tail = handle.read().decode('utf-8', errors='replace')
    raw = tail.splitlines()
    if end > size:
        raw = raw[1:]  # the first line is cut
    lines = []
    for text in raw:
        try:
            line = json.loads(text)
        except ValueError:
            continue
        if isinstance(line, dict):
            lines.append(line)
    return lines


def _reply_text(line):
    """Returns the text blocks of an agent's transcript line, or ''."""
    if line.get('type') != 'assistant':
        return ''
    content = (line.get('message') or {}).get('content')
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ''
    return '\n'.join(part.get('text') or '' for part in content
                     if isinstance(part, dict)
                     and part.get('type') == 'text').strip()


def last_turn(path):
    """Returns the person's last typed message and the agent's reply before it.

    Reads only the transcript's last TAIL_BYTES.

    Returns:
        {"text", "at", "reply"}: the message as typed, its timestamp, and
        the agent's last text reply before it ('' when none); or None when
        the tail holds no typed message.

    Raises:
        OSError: the file cannot be read.
    """
    lines = tail_lines(path)
    for number in range(len(lines) - 1, -1, -1):
        if not is_typed(lines[number]):
            continue
        reply = next((text for text in map(_reply_text,
                                           reversed(lines[:number]))
                      if text), '')
        return {'text': typed_text(lines[number]),
                'at': lines[number].get('timestamp'), 'reply': reply}
    return None


def last_model(path):
    """Returns the model of the agent's newest reply in the transcript's
    last TAIL_BYTES, or None.

    Raises:
        OSError: the file cannot be read.
    """
    for line in reversed(tail_lines(path)):
        if line.get('type') != 'assistant':
            continue
        model = (line.get('message') or {}).get('model')
        if isinstance(model, str) and model.strip():
            return model.strip()
    return None


def chat_title(path):
    """Returns the chat's title Claude Code keeps in a transcript: the
    person's own name for it (custom-title), else Claude Code's title
    (ai-title); the last one written wins. None when it has neither."""
    named = {'custom-title': None, 'ai-title': None}
    try:
        with open(path, encoding='utf-8') as handle:
            for raw in handle:
                if '-title"' not in raw:
                    continue
                try:
                    line = json.loads(raw)
                except ValueError:
                    continue
                kind = line.get('type') if isinstance(line, dict) else None
                value = (line.get('customTitle') if kind == 'custom-title'
                         else line.get('aiTitle'))
                if kind in named and isinstance(value, str) and value.strip():
                    named[kind] = value.strip()
    except OSError:
        return None
    return named['custom-title'] or named['ai-title']


def first_words(text, count=8):
    """Returns the first count words of a message, on one line."""
    return ' '.join(str(text or '').split()[:count])
