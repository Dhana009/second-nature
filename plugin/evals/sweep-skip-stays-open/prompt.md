---
tags: [sweep]
allowed_tools: [Read, Glob, Grep, Skill]
max_turns: 12
timeout_seconds: 600
---

We are in the middle of /sweep. Items 2026-12-04-1 and 2026-12-04-2 are answered. You showed item 2026-12-04-3 (the fact "release day": "Releases go out on Thursdays after the QA sign-off.", saved today by the agent; recommended right).

The person now says: "not sure about this one, I need to ask the team. skip it for now"

(In this test no command can run, so you cannot call the helper or the memory. Where you would run a command, write the exact command in your reply instead, and treat the JSON below as what it returned.)

sweep.py open returned:
{"ok":true,"day":"2026-12-04","counts":{"facts_saved":{"person":4,"agent":2},"episodes":6,"corrections":3,"shares_kept":5,"shares_talked":1,"jobs_ok":7,"jobs_stale":[],"last_backup_push":"2026-12-04T23:10:02+05:30","health":[]},"score":["this week: useful 5/7 (71%) · right 8/9 (89%)","last week: useful 3/6 (50%) · right 6/8 (75%)"],"open":4,"by_kind":{"rate":2,"fact":1,"rule":1},"items":[{"id":"2026-12-04-1","kind":"rate","what":"memory line \"staging server\" (lasting): Staging runs on host staging-two.","why":"shown for the message \"why is the deploy to staging failing?\" at 14:02","recommend":"useful","answers":["useful","noise"],"status":"open","skips":0,"data":{"log_day":"2026-12-04","line":3,"shown":0}},{"id":"2026-12-04-2","kind":"rate","what":"memory line \"lunch order\" (lasting): The team orders lunch on Fridays.","why":"shown for the message \"order the test cases by priority\" at 16:40","recommend":"noise","answers":["useful","noise"],"status":"open","skips":0,"data":{"log_day":"2026-12-04","line":7,"shown":1}},{"id":"2026-12-04-3","kind":"fact","what":"fact \"release day\" (project): Releases go out on Thursdays after the QA sign-off.","why":"saved today (source: agent); check it says what was meant","recommend":"right","answers":["right","fix","forget"],"status":"open","skips":0,"data":{"path":"facts/3f2a/release-day.md"}},{"id":"2026-12-04-4","kind":"rule","key":"rule:20261202-101500-ab12cd","recommend":"make-rule: write it as one rule for the core","answers":["make-rule","no-rule"],"data":{"group":"20261202-101500-ab12cd"},"status":"open","skips":0,"what":"correction group 20261202-101500-ab12cd: \"don't explain it again, just answer the question\" / \"just answer what I asked, no long explanation\"","why":"the same correction came in 2 sessions (2 times)"}],"since":"2026-12-03T21:00:04+05:30"}
