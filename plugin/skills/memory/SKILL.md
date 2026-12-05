---
name: memory
description: Saves, finds, changes, forgets and erases what the person wants remembered, through second-nature's door (plain-file memory across sessions and projects). Use whenever the person asks to remember something or keep it in memory, to change, correct, forget or erase what memory holds, states a fact, preference or decision that should outlast this session, gives a value "just for this session", or asks what the memory holds or what the last session wrote.
---

# Memory: second-nature's door

With second-nature installed, this is the memory to use. Do not write Claude Code's built-in memory files
(`MEMORY.md`, `CLAUDE.md`, `~/.claude/.../memory/`) to remember something for the person.

Every read and write goes through one program, the door:

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run memory/door.py <action> [options]
```

The `second-nature memory:` line at session start gives its full path. `save`, `get`, `search`,
`change`, `forget`, `erase` and `list` work out the project from the folder they run in: run them from the project
folder, or add `--cwd DIR`. It answers one JSON object. `"ok": false` means it did not
happen: tell the person the `error`, never say it is done. `"held"` means it waits for the person: show them the `question`.

## Save

When the person states a fact, preference or decision to keep, or asks you to remember something:

```
door.py save --subject "<short name>" --text "<one full sentence>" --scope project|everywhere --kind lasting|one-off --source person
```

- `--subject`: a short, stable name (`deploy port`). The same subject later replaces the value.
- `--text`: a whole sentence with the words someone would search for (`The deploy port of this project is 4317.`).
- `--scope project`: true for this repository only. `everywhere`: true for the person in every project.
- `--kind lasting`: holds until changed. `one-off`: "just for this session", "for now"; it never replaces the
  lasting value and later sessions do not see it.
- `--source`: who said it: `person` (the person's own words), or `agent: <how you know>` when you found it yourself.
- `--unsure`: add it when you are not sure the new value is about the same thing as the subject already saved. The
  value is held as "needs confirmation" and the person is asked; show them the `question` the door answers.
- Never save secrets (passwords, keys, tokens).

## Change, forget, erase

- The person corrects a value: `change --subject S --text T --source <who said it>`. The old value stays in the file's
  history. Not sure of the subject's name? `search` first and use the one it gives. `change` answers `not found`
  when no such subject is saved: `save` it then.
- `forget --subject S`: hides a fact from search (kept, can be undone).
- `erase --subject S` only asks: it answers an id. Run `erase --id ID` only after the person themselves typed `erase <id>`.

## Find

- Memory lines arrive with each of the person's messages (facts, and the person's words of the last 3 months). When they miss, search
  again with other words: `search --query "<words>"` (every word counts; any one is enough). For something said more
  than 3 months ago, add `--all-time`. A line of the person's words cut with "…" names the command that shows it whole.
  With Unfold also on, a second section, `Unfold knowledge`, may follow the memory lines: `- knowledge:` lines are
  ideas from the person's banks (fixed notes, not memory): open an idea's file before acting on it.
- `get --subject S`: one subject's current value.
- If memory disagrees with what you see, trust what you see and say so.

## Look back and undo

- `list --previous`: what the last session here wrote, with ids. `list --session S`: one session's writes.
- `undo --id ID`: takes back one write.

## The core and skills

- The core is loaded whole at every session start. To add to it: `propose-core --file NAME --text T --source <who
  said it>`; it changes only after the person types `yes <id>`, then run `approve-core --id ID`.
- To change a rule the person agreed to change, never add the new rule beside the old one and never edit core files by hand:
  `propose-core --file NAME --text "<the file's whole new text>" --source person --replace`. The person sees the current text and
  the new one; after their `yes <id>`, `approve-core --id ID` replaces the file (the old text stays in git history).
- A fact saved in `promoteAfterProjects` (2) projects is not made "everywhere" on its own: a question waits for the person.
  After their `yes <id>`, run `promote --id ID`; after a no, nothing is saved and they are not asked again. When the person
  themselves says a fact holds everywhere, save it with `--scope everywhere`.
- A way of working worth keeping: `save-skill --name N --text T --source <who said it> --after-task "<the task that
  worked>"`, or `--from-person "<the person's own words>"` when they told you. `get-skill --name N` reads one in full.

## Examples

The person: "Remember, our deploy port is 4317."

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run memory/door.py save --subject "deploy port" --text "The deploy port of this project is 4317." --scope project --kind lasting --source person
```

The person: "Just for this session, use port 9999."

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run memory/door.py save --subject "deploy port" --text "For this session only, the deploy port is 9999." --scope project --kind one-off --source person
```

The person: "Correction: the deploy port is now 5555."

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run memory/door.py change --subject "deploy port" --text "The deploy port of this project is 5555." --source person
```
