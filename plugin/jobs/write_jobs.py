"""Writes second-nature's scheduled jobs for this system; never loads them
(docs/design/cross-platform.md 3.4, piece 15).

    <plugin Python> write_jobs.py [--dest FOLDER] [--check]

One rule on every system: a job file already there stays exactly as it is
(it may be the person's own, or carry their edits), and nothing is loaded,
unloaded or overwritten. New jobs run the Python that runs this script (the
plugin's own, when setup runs it). After writing, it prints the one command
that loads them, for the person to run.

- Mac: the share collector, the share prep and the sweep, from the launchd
  templates in shares/launchd (as shares/install_launchd.sh writes them),
  into ~/Library/LaunchAgents. The watchdog stays a hand step on the Mac
  (watchdog/README.md).
- Linux: a systemd user .service and .timer per job (all four) in
  ~/.config/systemd/user; the crontab lines when there is no systemd.
- Windows: one Task Scheduler XML per job (all four) in
  %LOCALAPPDATA%/second-nature/jobs.

--check prints, per job, "there: <file>" or "missing: <file>", and exits 0
when every job file of this system is there, else 6.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'memory'))
import system  # noqa: E402  pylint: disable=wrong-import-position

PLUGIN = Path(__file__).resolve().parent.parent
TEMPLATES = PLUGIN / 'shares' / 'launchd'
# name, program under the plugin root, every n minutes, log name, extra env.
JOBS = (
    ('watchdog', 'watchdog/watchdog.py', 15, 'watchdog', {}),
    ('sweep-prepare', 'sweep/prepare.py', 30, 'sweep',
     {'CLAUDE_PLUGIN_OPTION_sweep': 'on',
      'CLAUDE_PLUGIN_OPTION_sweepNotify': 'off'}),
    ('shares-prep', 'shares/prep.py', 30, 'shares', {}),
    ('shares-collect', 'shares/collect.py', 5, 'shares', {}),
)
MAC_JOBS = ('sweep-prepare', 'shares-prep', 'shares-collect')
# launchd's and systemd's PATH lack ~/.local/bin and Homebrew: claude and
# ffmpeg live there.
MAC_PATH = ('{home}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'
            ':/usr/sbin:/sbin')
LINUX_PATH = '{home}/.local/bin:/usr/local/bin:/usr/bin:/bin'
START = '2026-01-01T00:00:00'


def _python():
    return Path(sys.executable).as_posix()


def default_dest(kind):
    """Where this system's job files go."""
    if kind == system.MAC:
        return Path.home() / 'Library' / 'LaunchAgents'
    if kind == system.LINUX:
        return Path.home() / '.config' / 'systemd' / 'user'
    base = (os.environ.get('LOCALAPPDATA')
            or str(Path.home() / 'AppData' / 'Local'))
    return Path(base) / 'second-nature' / 'jobs'


def _log_folder(kind):
    if kind == system.WINDOWS:
        base = (os.environ.get('LOCALAPPDATA')
            or str(Path.home() / 'AppData' / 'Local'))
        return Path(base) / 'second-nature' / 'logs'
    return Path.home() / 'Library' / 'Logs'


def mac_files(dest):
    """{job file: its text} for the Mac's three jobs."""
    home = Path.home().as_posix()
    out = {}
    for name in MAC_JOBS:
        template = TEMPLATES / f'com.second-nature.{name}.plist'
        text = (template.read_text(encoding='utf-8')
                .replace('__PLUGIN_ROOT__', PLUGIN.as_posix())
                .replace('__HOME__', home)
                .replace('__PATH__', MAC_PATH.format(home=home))
                .replace('__PYTHON__', _python()))
        out[dest / template.name] = text
    return out


def linux_files(dest):
    """{job file: its text}: a systemd user .service and .timer per job.

    OnBootSec starts the first run; OnUnitActiveSec repeats it. Persistent=
    is left out: it applies only to OnCalendar timers (systemd.timer(5))."""
    home = Path.home().as_posix()
    out = {}
    for name, program, every, _, env in JOBS:
        lines = [f'Environment=PATH={LINUX_PATH.format(home=home)}']
        lines += [f'Environment={key}={value}' for key, value in env.items()]
        out[dest / f'second-nature-{name}.service'] = (
            '[Unit]\n'
            f'Description=second-nature {name}\n\n'
            '[Service]\n'
            'Type=oneshot\n'
            f'ExecStart="{_python()}" "{(PLUGIN / program).as_posix()}"\n'
            + ''.join(line + '\n' for line in lines) +
            'Nice=10\n')
        out[dest / f'second-nature-{name}.timer'] = (
            '[Unit]\n'
            f'Description=second-nature {name}, every {every} minutes\n\n'
            '[Timer]\n'
            'OnBootSec=2min\n'
            f'OnUnitActiveSec={every}min\n\n'
            '[Install]\n'
            'WantedBy=timers.target\n')
    return out


def _xml(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def windows_files(dest):
    """{job file: its text}: one Task Scheduler XML per job, repeating every
    n minutes; cmd.exe sets the job's settings and appends to its log."""
    logs = _log_folder(system.WINDOWS)
    out = {}
    for name, program, every, log, env in JOBS:
        sets = ''.join(f'set "{key}={value}" && ' for key, value in env.items())
        script = str(PLUGIN / program).replace('/', '\\')
        python = str(Path(sys.executable)).replace('/', '\\')
        log_file = str(logs / f'second-nature-{log}.log').replace('/', '\\')
        arguments = f'/c "{sets}"{python}" "{script}" >> "{log_file}" 2>&1"'
        out[dest / f'second-nature-{name}.xml'] = f'''\
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>second-nature {name}, every {every} minutes</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{START}</StartBoundary>
      <Enabled>true</Enabled>
      <Repetition>
        <Interval>PT{every}M</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
    </TimeTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>cmd.exe</Command>
      <Arguments>{_xml(arguments)}</Arguments>
    </Exec>
  </Actions>
</Task>
'''
    return out


def files_for(kind, dest):
    """{job file: its text} for this system."""
    return {system.MAC: mac_files, system.LINUX: linux_files,
            system.WINDOWS: windows_files}[kind](dest)


def load_lines(kind, written):
    """The commands that load what was written; setup never runs them."""
    if kind == system.MAC:
        return [f'launchctl bootstrap gui/$(id -u) "{p}"' for p in written
                if p.suffix == '.plist']
    if kind == system.LINUX:
        timers = ' '.join(p.name for p in written if p.suffix == '.timer')
        return ([f'systemctl --user daemon-reload && '
                 f'systemctl --user enable --now {timers}']
                if timers else [])
    return [f'schtasks /Create /TN {p.stem} /XML "{p}"' for p in written]


def _has_systemd():
    try:
        done = subprocess.run(['systemctl', '--user', '--version'],
                              capture_output=True, check=False, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def cron_lines():
    """crontab lines for a Linux without systemd."""
    return [f'*/{every} * * * * "{_python()}" "{(PLUGIN / program).as_posix()}"'
            for _, program, every, _, _ in JOBS]


def write(kind, dest):
    """Writes every missing job file; returns (written, skipped)."""
    written, skipped = [], []
    for path, text in files_for(kind, dest).items():
        if path.exists():
            skipped.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        encoding = 'utf-16' if kind == system.WINDOWS else 'utf-8'
        path.write_text(text, encoding=encoding)
        written.append(path)
    if kind == system.WINDOWS:
        _log_folder(kind).mkdir(parents=True, exist_ok=True)
    return written, skipped


def check(kind, dest):
    """Prints there:/missing: per job file; True when all are there."""
    every = True
    for path in files_for(kind, dest):
        there = path.exists()
        every = every and there
        print(f"{'there' if there else 'missing'}: {path.as_posix()}")
    return every


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__.split('\n', maxsplit=1)[0])
    parser.add_argument(
        '--dest', help="folder for the job files (default: this system's)")
    parser.add_argument('--check', action='store_true',
                        help='only say which job files are there')
    args = parser.parse_args(argv)
    kind = system.name()
    dest = Path(args.dest) if args.dest else default_dest(kind)
    if args.check:
        return 0 if check(kind, dest) else 6
    if kind == system.LINUX and not args.dest and not _has_systemd():
        print('no systemd here: add these lines with crontab -e')
        print('\n'.join(cron_lines()))
        return 0
    written, skipped = write(kind, dest)
    for path in skipped:
        print(f'skipped (already there, kept as it is): {path.as_posix()}')
    for path in written:
        print(f'written (not loaded): {path.as_posix()}')
    lines = load_lines(kind, written)
    if lines:
        print('to load them, run:')
        print('\n'.join(f'  {line}' for line in lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())
