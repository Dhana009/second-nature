---
name: setup
description: Shows whether second-nature is installed and ready, installs its own Python now, makes the memory home, says exactly what the computer is missing and offers to install it (Git for Windows, git, Obsidian), and writes the scheduled jobs on request. Use when the person types /second-nature:setup, asks whether second-nature is installed, set up or ready, asks to set up, install, check or fix second-nature or Obsidian for their memory, or when a second-nature line says it is installing, missing, not ready or failed.
---

# Setup: is second-nature ready?

second-nature installs its own Python (uv, then Python 3.12) into its own data folder by itself at the first
session after it is installed or updated, as search-once does; that touches nothing else on the computer, so it needs
no yes. Anything outside that folder (git, Obsidian, a speech tool, scheduled jobs) is installed only after a clear yes. Until then its hooks use a working Python of the computer when there is one. This skill shows
where that stands and fixes what it can, at any time, not only the first: run it whenever something is missing or a
second-nature line points here. Tell the person each result in plain words, one short line each; never only "restart".

In every command below, keep both paths in double quotes (they can hold spaces):
`HOOK` means `CLAUDE_PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}" CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh"`.

## 1. Find the shell

- **macOS, Linux, or Windows with Git Bash** (the Bash tool works): go to step 2.
- **Windows without Git Bash** (no Bash tool, only PowerShell; or `bash` is not found): second-nature's hooks run
  in Git Bash, which comes with Git for Windows. Check with PowerShell: `Get-Command git -ErrorAction SilentlyContinue`.
  - If Git is missing, tell the person in one line, then ask whether to install it now. On yes, run in PowerShell:
    `winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements`.
    If `winget` is not there, give the link https://git-scm.com/download/win (all default options are fine).
  - Then tell them: close Claude Code fully and open it again (it finds Git Bash only when it starts), and type
    `/second-nature:setup` once more. Stop here.

## 2. Report

Run `HOOK report`. Its last block starts with one of:

| First word | What to tell the person | What to do next |
|---|---|---|
| `ready:` | ready, then each line below it (step 5) | step 4, then step 5 |
| `installing:` | which step of 2 it is on and for how long; usually under 2 minutes in all | wait about 30 seconds, run the report again, until it says ready or failed |
| `not installed yet:` | it has not started | step 3 |
| `failed:` | the step that failed and the log's last lines, in plain words | step 3 once; if it fails again, give them the log path it printed |

## 3. Install now

Run `HOOK setup`. It installs in the foreground (under 2 minutes), printing each step, then the report; read its
last block as in step 2. Common causes when it fails: no internet, or a firewall blocking github.com (uv and Python
come from there); say which.

## 4. The memory home

If the report has `missing: memory home`, run `HOOK home`. It prints `memory home: <path>` (made, or already
there) or `refused: <why>` (the folder is someone else's, for example another vault: nothing was written). Tell the
person the path, or why, in one line.

## 5. What the computer lacks

Each line after `ready:` is `ok:`, `missing:` (needed) or `optional:` (works without it), then the part and
what it is for. Say only the lines that are not `ok:`, one at a time, each with the offer below; never install
anything outside second-nature's own folder without a clear yes, and never ask again in the same session after a no.

- `missing: git`: the line names the fix for this system; offer to run it (on a Mac `xcode-select --install` opens
  Apple's own installer; on Linux the package line may need the person's password, so they run it themselves with
  `! <command>`).
- `optional: Obsidian`: memory works without it. Tell them what it gives: their memory as linked notes they can read
  and a graph of how it connects. Run `HOOK run scripts/setup.py obsidian`; it prints the install command for this
  system (Mac: Homebrew; Windows: winget; Linux: Flatpak) or the download page. Ask: "Do you want me to install
  Obsidian?" On yes, run that command (or give the page). Then ask them to open Obsidian once and close it, and run
  `HOOK run scripts/setup.py add-vault`: it adds the memory home to Obsidian's list only while Obsidian is closed,
  and otherwise says the one manual step. Tell them the line it prints.
- `optional: Obsidian vault list` (Obsidian is installed): run `HOOK run scripts/setup.py add-vault` as above.
- `optional: scheduled jobs`: the nightly sweep and the share inbox run on a timer (on Linux and Windows the
  watchdog too, which tells them when a memory job stopped; on a Mac the watchdog stays a step they do by hand). Ask whether to write them. On yes, run `HOOK run jobs/write_jobs.py`: it writes the job files,
  never loads, changes or replaces one, and prints the command that loads them. Give them that command to run
  themselves; never run it for them.
- `optional: ffmpeg and a speech tool`, `optional: claude`, `optional: notifications`: say what each is for, in one
  line; nothing to install now.
