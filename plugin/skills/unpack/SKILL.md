---
name: unpack
description: Holds the talk about things a person shared with their share bot on Telegram (links, videos, texts, photos, voice notes), one item at a time, starting from their own reason for sharing it, and closes each item by a fixed contract that saves the outcome to memory. Use when the person types /unpack, or asks to go through, discuss, catch up on or talk about what they shared or sent to the bot, even if they don't name the bot.
---

# Unpack: talk through what the person shared

A person shares something because they want something from it: to understand it, find out more, try it, keep it,
or just because they like it. Usually they say why in a voice note sent with the link. The talk turns each share into
that outcome, so their reason, not your own view of the item, sets the angle.

The items live in the shares home, one folder per item; a schedule may have prepared them already (`prep`). One
helper reads and marks them (JSON out):

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/hook.sh" run shares/talk.py list | show <id> | hold <id> ... | done <id> ... | end
```

## Start

Run `talk.py list`. Say in two or three lines what came since the last talk (`new_since_last_talk`, by kind) and
how many items are open in all. Nothing open: say so and stop. Then take the items oldest first, one at a time.

## The contract, for every item

**1. Open.** Run `talk.py show <id>`. Show what the item is in a few lines (title, link, the gist from `prep`;
for a share left open before, what `earlier_talks` concluded). Then say their perspective back in one line,
`You want: …`, from `reason` (their voice note) or their own text, and let them correct it. With no reason given,
say so and ask what they want from it. Stop there until they answer: a wrong reading spoils the whole talk.

**2. Discuss.** Follow their lead: answer their questions, look deeper when they ask, and offer a perspective they
may not have considered, one point at a time. When `prep` is missing or thin, look it up now (web fetch or search;
the `watch` skill for a video; a signed-in browser for pages behind a login) and give sources. Not being prepared
is fine; making things up is not.

**3. Close, only with their agreement.** When the talk on the item settles, propose how to close it and wait for
their yes. Never close an item silently. Two ways:

- **Close it**: agree the purposes (one or more of `homes` from `list`: Remember, Learn, Look into, Try, Liked),
  save each in its home (Remember, Try, Liked: memory entries; Learn, Look into: only named in `--next`), write
  the memory entry, then
  `talk.py done <id> --purposes "Learn|Remember" --note "<what was concluded>" [--next "<where Learn / Look into goes>"]`.
- **Leave it open**: they want to continue next time. Write the memory entry with status open and the next step,
  then `talk.py hold <id> --note "<where the talk got to>" --next "<the next step>"`.

Purposes, their homes and the exact memory entry are in [references/close.md](references/close.md); read it before
the first close.

`"ok": false` from the helper or the door means it did not happen: tell the person the error, never say it is saved.

## End

When the person stops or no item is left, run `talk.py end` and sum up: items closed, items left open, what was
saved where.
