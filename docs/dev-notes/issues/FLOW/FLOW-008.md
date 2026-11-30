---
id: FLOW-008
title: Paydirt overtime/play-log fixes do not reproduce in Bowl Bound
status: open
priority: Low
milestone: '46'
created-at: 2026-11-30
resolved-at: null
closed-at: null
tags:
- investigated
- no-change-required
links: []
commits: []
---

## Description

Paydirt shipped two overtime fixes on 2026-11-29 and the owner asked whether Bowl Bound shares either defect. This ticket records the cross-check against Paydirt `main` (HEAD `f6c6bf6`) and its uncommitted overtime worktree, so the investigation is visible instead of living only in a session.

Findings:

- Paydirt `formatPeriod` bug does NOT apply. Paydirt stored overtime as engine quarter 5, 6, ... and the web play log rendered `Q{quarter}`, so overtime plays read `Q5`/`Q6`. Bowl Bound never bumps `Clock.quarter` into overtime: `_begin_overtime` keeps `_clock` at Q4 0:00 and a separate `OvertimeState.round_number` drives the label. The screen clock, play-log timing, and period scores all use `OT{round_number}` (`regulation.py` `ClockView(4, 0, f"OT{ot.round_number}", "Untimed", ...)`, `_after` period key, `final_recap`). Verified live: an OT1 play shows `clock.quarter_label == "OT1"`.
- Paydirt multi-overtime save guard does NOT apply as a bug. Paydirt validated `1 <= quarter <= 5`, which broke period 2+ (`quarter == 6`). Bowl Bound saves a command/dice journal and replays it on load; `Clock` is never raised past 4 in OT, so the guard never sees an OT quarter. Verified: a round-3 overtime `RegulationGame` reaches `OT3` and a `SavedGame` journal round-trips through `dumps_game`/`loads_game` at round 3 with the period intact.
- Paydirt overtime-start play-log label bug has a partial BB analog handled correctly. Paydirt recorded the overtime-start history entry with the pre-transition (expired Q4) period. Bowl Bound's `PlayReport.state_before` carries no period at all, and the opening overtime choice generates no play report, so there is no stale Q4 entry to mislabel. The play log is period-correct at the 4th-quarter to overtime boundary.

Conclusion: no Bowl Bound behavior change is required for the Paydirt overtime/play-log defects. Bowl Bound already models overtime with an explicit round counter and labels it `OT{n}` everywhere the web UI shows a period. This ticket is the audit trail; reopen only if a future change reintroduces a raw engine quarter in an overtime label or a save guard.

## Resolution / verification

- Document the Paydirt overtime/play-log defects and why each does or does not affect Bowl Bound, with file/method references.
- Demonstrate the Bowl Bound overtime period label is OT{n} in the live engine view and in a saved-and-loaded multi-overtime game.
- Record that no Bowl Bound production change is made; the ticket is evidence only unless a regression reappears.

## Comments

--- 2026-11-30 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
