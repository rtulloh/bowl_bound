---
id: DATA-078
title: Return fumble locations use net return yards, producing impossible cells
status: resolved
priority: High
milestone: '46'
created-at: 2026-11-29
resolved-at: 2026-11-30
closed-at: null
tags:
- reproduced
- resolved
links:
- RULE-047
commits:
- 96d17ea
---

## Description

GitHub issue: [#364](https://github.com/rtulloh/bowl_bound/issues/364).

Owner play test: LSU punted to Alabama; the Alabama punt-return roll 17 cell is `F - 54`, and the engine resolved the returner 54 yards backwards into his own end zone for a safety (`Alabama returns -54 yards from own 38. safety.`). The safety is a legal Bowl Bound outcome for an end-zone recovery, but `F - 54` is not a plausible fumble spot: it places the fumble 54 yards behind the catch.

Evidence:
- `seasons/2007/alabama/special.csv` Punt Return column contains `F - 54` twice (rolls 15 and 17).
- Every other 2007 punt-return fumble cell is within ~12 yards; 2002 within ~13 (max Colorado `F - 13`).
- `tools/chartgen/generate.py::_fumble_locations` derives the fumble location from `event.yards`; for return/punt/kickoff rows that value is the returner's `return_yards` (signed net return), not a fumble spot. A negative net return becomes a nonsensical backward fumble location.

This is a data-generation/modeling defect, not an engine rule bug: the engine correctly applied an end-zone recovery to the location it was given. The fix belongs in chart generation (and any affected cohort regeneration), not in the engine's safety/recovery logic.

## Resolution / verification

- Document the intended semantic for F locations in kickoff/punt/interception-return columns (explicit fumble spot vs. a documented, bounded proxy), and confirm a fair catch/return decision reads sensibly for a defender pinned deep.
- Stop emitting net-return-yardage values as return-column F locations when they are implausible (e.g. `F - 54`); either use an explicitly located fumble spot or a bounded proxy.
- Identify every affected cell across 2002 and 2007 and quantify the outliers.
- Regenerate affected cohorts under the calibration workflow and re-pin the manifest; the engine's end-zone recovery/safety behavior is unchanged.
- Add a generator regression that fails on backward/implausible return fumble locations.

## Comments

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.

--- 2026-11-30 — bounded repair and verification ---

Root cause confirmed as a chart-generation/data defect, not an engine rule bug:
the engine correctly applied recovery to the location it was given.

- Generator: `tools/chartgen/generate.py` now emits return-column `F` locations
  through `tools/chartgen/return_locations.py`, clamping to
  `return-fumble-backward-bounded-v1` (`RETURN_FUMBLE_BACKWARD_LIMIT = 13`,
  `bowl_bound/models.py`). Special-teams evidence records the policy name and the
  outlier count.
- Loader: `team_from_files`/`load_team` reject newly encoded kickoff-, punt- and
  interception-return fumbles backwards of the bound with
  `special.csv row N: return fumble location`; a migration-only flag allows the
  repair tool to read the two legacy cells.
- Bounded repair: `tools/chartgen/repair_return_fumbles.py` changed exactly three
  cells — 2007 alabama punt-return rolls 15 and 17 (`-54 -> -13`) and 2007
  kansas-state kickoff-return roll 13 (`-32 -> -13`). Every other chart byte and
  every other team pin is unchanged; provenance carries the policy marker.
- Audit: only `2007/alabama` and `2007/kansas-state` `nondefensive_semantics_sha256`
  were updated. No unrelated defense expectations were rebased.
- Cross-check: a scan of the reviewed 2002/2007 games found only these two
  implausible backward return fumbles; all others are within -13, and forward
  outliers are plausible long returns and were left intact.
- Reviewed generator runtime re-pinned for `models.py`, `team_csv.py`,
  `generate.py` and the new `return_locations.py`; `engine_identity()` passes.
- Tests: new loader and repair-tool regressions plus the generator bound test;
  `--catalog-only` catalog audit and Ruff/format checks pass.
