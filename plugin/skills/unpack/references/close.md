# Closing an item

## The memory entry (every item, closed or left open)

Every talk ends with one entry in memory, so any later chat knows what was agreed. Write it through the door (the
memory skill), with the subject `show` gives (`memory_subject`, `share <id>`) and the action it gives
(`memory_action`): `save` the first time; `change` when the item was talked about before, so the entry is replaced,
never doubled.

One short paragraph, the full talk stays in the item folder:

- what the item is, with its link;
- The person's perspective, one line;
- what was concluded;
- the purposes and where each went;
- the status: `closed`, or `open` with the next step; and the date.

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run memory/door.py save --subject "share 1234" --scope everywhere --kind lasting --source <the person, as the memory skill says> --text "Shared 2026-12-04: Example Browser, an open-source headless browser for agents (https://example.com/browser). They wanted to know if it can replace their current agent browser. Concluded: worth a trial on one project. Purposes: Look into (research note: how it compares), Try (memory). Status: closed."
```

For `change`, the same subject and text, without `--scope` and `--kind`. `"held"` in the door's answer means it
waits for the person: show them its `question`.

## The purposes and their homes

`talk.py list` gives each purpose's home (`homes`); Learn and Look into come from settings.

| Purpose | The person would say | Saved | Home |
|---|---|---|---|
| Remember | "keep this" | what it is, why it matters, the link | the memory entry above |
| Learn | "I want to understand this" | a study topic | named in `--next` (`homes.Learn`) |
| Look into | "find out more" | a research question | named in `--next` (`homes.Look into`) |
| Try | "I want to use this" | what to try, on which project | a memory line, subject `to try: <name>` |
| Liked | "I just like this" | what they liked and why | a memory line, subject `liked: <name>` |

Learn and Look into are not written anywhere else in the talk: `--next` names where they go and what to start
there, so it can be picked up from that place. Nothing is written outside the shares home and the memory.
