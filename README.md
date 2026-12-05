# second-nature

A memory for Claude Code: what you teach the agent becomes second nature to it.

Claude starts every session with an empty context. second-nature keeps what you taught, decided or corrected as plain
Markdown notes under git on your own computer, and hands the right part back at the right moment. The plugin ships
no notes: your memory starts empty and stays yours.

Works on macOS, Linux and Windows (Windows through Git for Windows, which Claude Code uses for hooks).

## Install

In Claude Code:

```
/plugin marketplace add Dhana009/second-nature
/plugin install second-nature@second-nature
```

At the first session after installing, the plugin installs its own Python into its data folder by itself (about a
minute; nothing else on the computer changes). Then run:

```
/second-nature:setup
```

It shows what is ready, makes your memory folder (`~/Second Nature` by default), and says what the computer is
missing. Anything outside the plugin's own folder (git, Obsidian, a speech tool, nightly jobs) is installed only after
you say yes.

## How it works

| Part | Holds | When Claude sees it |
|---|---|---|
| Rules | The few rules that apply to every reply | In full, at every session start and after a compaction |
| Facts | Things to know, for one project or for everywhere | Searched with every message; only matching lines are added |
| Chats | Your messages of each session, with a 3-line summary written each night | Searched when relevant |
| Skills | How to do one kind of job | Listed at session start; read in full when the job matches |

- Every read and write goes through one program (`plugin/memory/door.py`), and the memory folder is a git repository,
  so every change is kept and can be undone.
- Your rules change only after your own typed yes.
- Ask Claude to remember, change, forget or erase something in plain words; the memory skill does it through the door.
- `/sweep` is a short daily check: rate what memory showed, confirm new facts, turn repeated corrections into rules.

## Read your memory in Obsidian (optional)

The memory folder is an Obsidian vault: a Home page, one folder per project with its facts, chats and a hub note,
an Everywhere folder and your Rules. Setup offers to install Obsidian and adds the folder to its vault list. Memory
works fully without it. Use Obsidian to read; ask Claude to change things, so every change is recorded.

## Settings

All settings are in the plugin's options (`/plugin`, then second-nature): where memory lives (`memoryHome`), your
name if you want it shown instead of "the person" (`personName`), the nightly chat summaries (`chatSummary`,
`chatSummaryPerDay`) and more. Each option says what it does.

## Licence

MIT. Two files reuse code from plugboard; see `plugin/NOTICE-plugboard.md`.
