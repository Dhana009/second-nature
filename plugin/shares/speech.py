"""Voice notes to text on this Mac.

FluidAudio's command-line tool (fluidaudiocli, built by install_speech.sh)
with FluidVoice's Parakeet model; when it is missing, Whisper (mlx_whisper).
ffmpeg first turns Telegram's .oga into 16 kHz mono wav.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import config

NOISE = ('E5RT', 'zero shape error')
# The warning ends in "zero shape error." with the text glued right after it.
WARNING = re.compile(r'E5RT.*?zero shape error\.?', re.DOTALL)


def _run(command, timeout):
    command = [str(part) for part in command]
    try:
        return subprocess.run(command, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except subprocess.TimeoutExpired:  # a failed try, not a crash
        return subprocess.CompletedProcess(command, 124, '', 'timed out')


def to_wav(source, target):
    """Turns any audio file into 16 kHz mono wav; True when it worked."""
    done = _run([config.get('ffmpegCommand'), '-loglevel', 'error', '-y',
                 '-i', source, '-ar', '16000', '-ac', '1', target],
                config.get('speechTimeoutSeconds'))
    return done.returncode == 0 and Path(target).exists()


def clean(output):
    """Keeps only the spoken text of fluidaudiocli's output.

    The tool prints log lines and a harmless "E5RT ... zero shape error."
    warning, with the text glued right after it on the same line; the text
    follows a line ending in 'Transcription:' when the
    tool prints one, else it is every line that is not a warning or a log.
    """
    lines = [line.rstrip() for line in WARNING.sub('\n', output).splitlines()]
    for number, line in enumerate(lines):
        if line.strip().lower().endswith('transcription:'):
            lines = lines[number + 1:]
            break
    kept = []
    for line in lines:
        text = line.strip()
        if not text or any(noise in text for noise in NOISE):
            continue
        if text.startswith('[') or text.lower().startswith(
                ('info:', 'debug:', 'warning:', 'error:')):
            continue
        kept.append(text)
    return ' '.join(kept).strip()


def _fluidaudio(wav):
    cli = config.fluidaudio_cli()
    if not cli.exists():
        return None
    done = _run([cli, 'transcribe', wav, '--model-version',
                 config.get('speechModelVersion')],
                config.get('speechTimeoutSeconds'))
    if done.returncode != 0:
        print(f'fluidaudiocli failed: {done.stderr[-300:]}', file=sys.stderr)
        return None
    return clean(done.stdout) or clean(done.stderr) or None


def _whisper(wav, folder):
    try:
        done = _run([config.get('whisperCommand'), wav, '--model',
                     config.get('whisperModel'), '--output-dir', folder,
                     '--output-format', 'txt'],
                    config.get('speechTimeoutSeconds'))
    except OSError:
        return None
    out = Path(folder) / (Path(wav).stem + '.txt')
    if done.returncode != 0 or not out.exists():
        return None
    return out.read_text(encoding='utf-8').strip() or None


def transcribe(audio):
    """The text of one audio file, or None when no tool could read it."""
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / 'note.wav'
        try:
            if not to_wav(audio, wav):
                return None
        except OSError:
            return None
        return _fluidaudio(wav) or _whisper(wav, folder)
