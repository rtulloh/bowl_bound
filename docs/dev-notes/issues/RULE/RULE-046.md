---
id: RULE-046
title: Own-end-zone interception offers no touchback until after Return is chosen
status: open
priority: High
milestone: '46'
created-at: 2026-11-29
resolved-at: null
closed-at: null
tags:
- reproduced
links: []
commits: []
---

## Description

GitHub issue: [#358](https://github.com/rtulloh/bowl_bound/issues/358).

Owner play test: an interception caught in the defender's own end zone offered only Return the interception / Declare the pass incomplete, so a touchback was reachable only after electing Return and then answering a second prompt.

## Resolution / verification

- Own-end-zone catches offer a direct touchback needing no return roll.
- Return from the own end zone resolves in one step, counting catch depth and falling back to a touchback on a failed escape.
- Field interceptions and nested return-fumble end-zone recovery keep their existing choices; old m33-v1 saves replay their recorded two-step tape.

## Comments

--- 2026-11-29 16:30 ---
Opened from an owner play test and fixed in the same session; see the commit for evidence.

--- 2026-11-29 17:30 ---
Related save-compat follow-up filed under UI-074: an m33-v1 save paused on this own-end-zone catch still replays its two-step tape, and a completed pre-fix Hail Mary now also loads via the legacy distance projection.

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
