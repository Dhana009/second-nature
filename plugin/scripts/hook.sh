#!/bin/sh
# second-nature's hooks, by the search-once pattern (docs/design/cross-platform.md): every hook runs through this one
# sh script, on Mac, Linux, and Windows in Git Bash. It installs a pinned uv and uv's own Python into the plugin's data
# folder (${CLAUDE_PLUGIN_DATA}) whenever deps/uv.txt differs from the installed copy. Needs only sh, curl and tar
# (unzip or PowerShell on Windows); no sudo, nothing outside the data folder.
# contract 1
#   hook.sh status            SessionStart (sync): one line while not ready; silent when ready.
#   hook.sh install           SessionStart (async): the install, when uv.txt changed or nothing is installed.
#   hook.sh setup             the install now, in the foreground, printing each step, then the report.
#   hook.sh report            the state; its last block starts not installed yet: / installing: / ready: / failed:.
#   hook.sh home              makes the memory home when it is missing (door.py core); prints "memory home: <path>"
#                             (exit 0) or "refused: <why>" (exit 6).
#   hook.sh run <path> ...    runs a program under the plugin root with the plugin's Python or, until the install is
#                             ready, a machine Python that is surely real; never blocks a session (exit 0 when none).
# Each install step is written to ${CLAUDE_PLUGIN_DATA}/install.state, so the state is known at any moment.
root=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}
data=${CLAUDE_PLUGIN_DATA:-}
uvfile="$root/deps/uv.txt"
export PYTHONUTF8=1  # a Windows console is not UTF-8; the hooks print · and —
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) system=windows; exe=.exe; python="$data/venv/Scripts/python.exe" ;;
  Darwin) system=mac; exe=""; python="$data/venv/bin/python" ;;
  *) system=linux; exe=""; python="$data/venv/bin/python" ;;
esac
[ -n "${SECOND_NATURE_SYSTEM:-}" ] && system=$SECOND_NATURE_SYSTEM  # tests only: judge the stand-ins as that system
uv="$data/bin/uv$exe"
state="$data/install.state"
STEPS=2

ready() {
  [ -n "$data" ] && [ -x "$python" ] && cmp -s "$uvfile" "$data/uv.txt"
}

real_python() {  # real_python <path>: 0 when it is a Python with sqlite3, never a stand-in (design 1.3)
  case "$1" in
    */WindowsApps/*) return 1 ;;  # the Microsoft Store's stand-ins
  esac
  if [ "$system" = mac ] && [ "$1" = /usr/bin/python3 ]; then
    xcode-select -p >/dev/null 2>&1 || return 1  # without the Command Line Tools it is the stand-in (a dialog)
  fi
  "$1" -c "import sqlite3" >/dev/null 2>&1
}

machine_python() {  # prints the first real machine Python, or nothing
  case "$system" in windows) names="python3 python" ;; *) names="python3" ;; esac
  for name in $names; do
    found=$(command -v "$name" 2>/dev/null) || continue
    real_python "$found" && { echo "$found"; return 0; }
  done
  return 1
}

chosen_python() {  # the plugin's Python when ready, else a real machine Python
  if ready; then echo "$python"; else machine_python; fi
}

step() {  # step <n> <what>: the current step, for the report and the log
  echo "step $1 $(date +%s) $2" > "$state"
  echo "step $1 of $STEPS: $2"
}

uv_target() {
  case "$(uname -m)" in arm64|aarch64) arch=aarch64 ;; x86_64|amd64) arch=x86_64 ;; *) return 1 ;; esac
  case "$(uname -s)" in
    Darwin) echo "$arch-apple-darwin" ;;
    Linux) echo "$arch-unknown-linux-gnu" ;;
    MINGW*|MSYS*|CYGWIN*) echo "$arch-pc-windows-msvc" ;;
    *) return 1 ;;
  esac
}

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi
}

unzip_to() {  # unzip_to <zip> <folder>: unzip, or PowerShell's Expand-Archive on a Windows without unzip
  if command -v unzip >/dev/null 2>&1; then
    unzip -o -q "$1" -d "$2"
  else
    powershell.exe -NoProfile -Command "Expand-Archive -Force -LiteralPath '$(cygpath -w "$1")' -DestinationPath '$(cygpath -w "$2")'"
  fi
}

get_uv() {
  version=$(sed -n 's/^version //p' "$uvfile")
  if [ -x "$uv" ] && [ "$(cat "$data/bin/uv.version" 2>/dev/null)" = "$version" ]; then return 0; fi
  target=$(uv_target) || { echo "no uv release for $(uname -s) $(uname -m)"; return 1; }
  want=$(sed -n "s/^$target //p" "$uvfile")
  case "$target" in *windows*) archive=uv.zip; ext=zip ;; *) archive=uv.tar.gz; ext=tar.gz ;; esac
  rm -rf "$data/tmp"
  mkdir -p "$data/bin" "$data/tmp"
  curl -fsSL --proto =https -o "$data/tmp/$archive" \
    "https://github.com/astral-sh/uv/releases/download/$version/uv-$target.$ext" || { echo "uv download failed"; return 1; }
  if [ "$(sha256_of "$data/tmp/$archive")" != "$want" ]; then
    echo "refused: the uv download is not the tested file (sha256 differs)"
    rm -rf "$data/tmp"
    return 1
  fi
  if [ "$archive" = uv.zip ]; then
    unzip_to "$data/tmp/uv.zip" "$data/tmp/uv-$target"
  else
    tar -xzf "$data/tmp/uv.tar.gz" -C "$data/tmp"
  fi
  mv "$data/tmp/uv-$target/uv$exe" "$uv" && echo "$version" > "$data/bin/uv.version" || { echo "uv unpack failed"; rm -rf "$data/tmp"; return 1; }
  rm -rf "$data/tmp"
}

install() {
  ready && return 0
  mkdir -p "$data"
  # Only ever delete in second-nature's own data folder: it holds the marker, or an earlier install's log, or nothing.
  if [ ! -e "$data/.second-nature" ] && ! grep -q '^install ' "$data/install.log" 2>/dev/null \
     && [ -n "$(ls -A "$data" 2>/dev/null)" ]; then
    echo "second-nature: $data is not empty and is not the plugin's data folder; installing nothing there"; return 0
  fi
  touch "$data/.second-nature"
  # One install at a time; a lock older than an hour is from a dead install, taken over by rmdir + mkdir (one winner).
  if ! mkdir "$data/installing" 2>/dev/null; then
    [ -n "$(find "$data/installing" -maxdepth 0 -mmin +60 2>/dev/null)" ] &&
      rmdir "$data/installing" 2>/dev/null && mkdir "$data/installing" 2>/dev/null || return 0
  fi
  trap 'rmdir "$data/installing" 2>/dev/null' EXIT; trap 'exit 1' HUP INT TERM
  want_python=$(sed -n 's/^python //p' "$uvfile")
  started=$(date +%s)
  {
    echo "install $(date '+%Y-%m-%d %H:%M:%S')"
    step 1 "uv, the installer (checked by its sha256)" && get_uv &&
    # a venv of the right Python is kept, never wiped: another session may be using it
    step 2 "Python $want_python, the plugin's own" &&
    { [ "$("$python" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)" = "$want_python" ] ||
      UV_PYTHON_INSTALL_DIR="$data/python" UV_CACHE_DIR="$data/cache" UV_PYTHON_PREFERENCE=only-managed \
        "$uv" venv --quiet --clear --python "$want_python" "$data/venv"; } &&
    "$python" -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE t USING fts5(x)')" &&
    cp "$uvfile" "$data/uv.txt" &&
    echo "done $(date '+%Y-%m-%d %H:%M') $(( $(date +%s) - started ))" > "$state" && echo "done" ||
    { echo "failed $(sed -n 's/^step [0-9]* [0-9]* //p' "$state" 2>/dev/null)" > "$state"; echo "failed"; }
    rm -rf "$data/cache"
  } > "$data/install.log" 2>&1
  rmdir "$data/installing" 2>/dev/null
}

report() {
  if ready; then
    took=$(sed -n 's/^done \([^ ]* [^ ]*\) \([0-9]*\)$/installed \1, in \2 s/p' "$state" 2>/dev/null)
    [ -n "$took" ] && took=" ($took)"
    echo "ready: second-nature's own Python is installed$took; $("$python" --version 2>&1)."
    "$python" "$root/scripts/setup.py" check | sed 's/^/  /'
  elif [ -d "$data/installing" ]; then
    set -- $(cat "$state" 2>/dev/null)
    if [ "$1" = step ]; then
      shift; n=$1; since=$2; shift 2
      echo "installing: step $n of $STEPS, $*, for $(( $(date +%s) - since )) s so far. Usually under 2 minutes in all."
    else
      echo "installing: starting."
    fi
  elif grep -q '^failed' "$state" 2>/dev/null; then
    echo "failed: $(sed -n 's/^failed //p' "$state" 2>/dev/null). The end of the install log ($data/install.log):"
    grep -v '^step ' "$data/install.log" 2>/dev/null | tail -6 | sed 's/^/  /'
  else
    echo "not installed yet: it starts by itself at the next session, or now with /second-nature:setup."
  fi
}

finished() {  # for the background hook: one message when the install ends, shown to the person and to Claude
  case "$(sed -n '1s/ .*//p' "$state" 2>/dev/null)" in
    done) text="second-nature: its own Python is installed and ready ($(sed -n 's/^done [^ ]* [^ ]* \([0-9]*\)$/\1 s/p' "$state"))." ;;
    failed) text="second-nature: installing its own Python failed at: $(sed -n 's/^failed //p' "$state"). Type /second-nature:setup to see why and fix it." ;;
    *) return 0 ;;
  esac
  printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' "$text" "$text"
}

if [ "$1" = run ]; then
  shift
  program="$1"
  shift
  if py=$(chosen_python); then
    exec "$py" "$root/$program" "$@"
  fi
  echo "second-nature: no working Python found yet; type /second-nature:setup to install it."
  exit 0
fi

if [ -z "$data" ]; then
  case "$1" in install|setup|report|home) echo "second-nature: CLAUDE_PLUGIN_DATA is not set; run this from Claude Code (/second-nature:setup)" ;; esac
  exit 0
fi

case "$1" in
  status)
    ready && exit 0
    if [ -d "$data/installing" ]; then
      echo "second-nature: installing its own Python in the background (under 2 minutes). Type /second-nature:setup to see progress."
    elif grep -q '^failed' "$state" 2>/dev/null; then
      echo "second-nature: the last install of its own Python failed; it tries again now. Type /second-nature:setup to see why or fix it."
    else
      echo "second-nature: its own Python installs in the background now (under 2 minutes, once). Type /second-nature:setup to see progress."
    fi ;;
  install)
    ready && exit 0
    install
    finished ;;
  setup)
    if ! ready; then
      echo "installing second-nature's own Python now (under 2 minutes)..."
      install
      grep -E '^step |^done|^failed|refused' "$data/install.log" 2>/dev/null | sed 's/^/  /'
    fi
    report ;;
  report) report ;;
  home)
    py=$(chosen_python) || { echo "refused: no working Python yet; run /second-nature:setup first"; exit 6; }
    "$py" "$root/scripts/setup.py" home
    exit $? ;;
esac
exit 0
