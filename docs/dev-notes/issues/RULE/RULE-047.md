---
id: RULE-047
title: Current-profile save re-prompts end-zone touchback after an interception Return
  and logs the catch as incomplete
status: open
priority: High
milestone: '46'
created-at: 2026-11-29
resolved-at: null
closed-at: null
tags:
- reproduced
links:
- UI-075
- DATA-078
commits: []
---

## Description

GitHub issue: [#363](https://github.com/rtulloh/bowl_bound/issues/363).

Owner exported a current-profile game save (Alabama vs LSU, 2007; engine profile `bowl-bound-m33-v2`) captured at an end-zone recovery prompt. Loading the checkpoint through `loads_game` shows the last logged play as `Alabama: Drop Back vs E Pass prevent (long) - incomplete pass` even though the pending decision is LSU's end-zone Return/Touchback from a Hail Mary interception. The session reports `legacy_end_zone_interception=True` on an m33-v2 save, so the legacy end-zone interception compatibility path is active for a current save. As a result choosing `interception:return` does not resolve in one step; it creates a second `end_zone:return`/`end_zone:touchback` prompt.

Synthetic Hail Mary end-zone catches (UI-074) still resolve in one step, so the exact trigger in this save is not yet isolated. Candidate causes: the Hail Mary flag on a legacy/late-arriving decision, an older command prefix in the current save, or the save-compat engine-profile branch marking a current save legacy.

## Resolution / verification

- - Isolate why this m33-v2 save loads with the legacy end-zone interception path active; confirm from the exported checkpoint and a minimal synthetic fixture.
- A current-profile save (or genuinely pre-fix save) either resolves the end-zone catch in one Return step or shows exactly one Return/Touchback prompt, never both.
- The play log classifies the resolved end-zone interception as an interception, not an incomplete pass.
- New regression covers the exported shape; existing Hail Mary, interception, save and legacy-compat suites stay green.
- Old saves continue to load; any new compatibility projection is documented like UI-074.

## Comments

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
