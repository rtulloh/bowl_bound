---
id: DATA-073
title: Field-goal charts contain zero-yard cells and omit block/fumble mishaps
status: resolved
priority: High
milestone: 34a
created-at: 2026-11-28
resolved-at: 2026-11-28
closed-at: null
tags:
- chart-generator
- field-goal
- data-quality
- reproduced
- tested
- awaiting-playtest
links: []
commits: [b993e9d]
---

## Description

Generated field-goal columns could emit a numeric zero for an unreachable distance row. Zero is not a distance or a mishap, so it became unconditional miss mass. No released chart had a block or fumble in the field-goal column. Owner direction (2026-11-28): every field-goal chart must have at least one `BK -7` and one `F - 7` as gameplay spice; additional mishap rows are allowed only when measured PBP support exceeds that floor; numeric zero must become explicit `NG`; no-PBP charts use the approved baseline without claiming measured rates.

## Resolution / verification

- Generator, CSV loader and release catalog audit reject a numeric-zero field goal and require at least one `BK -7` and one `F - 7` at location `-7` in every shipped field-goal column.
- PBP generation reserves the floor as exact 1/216 dice mass, prefers light rows, and adds mishap rows only when the measured requested mass exceeds the represented floor. Receipts record source evidence and requested/represented mass.
- A bounded migration repairs pinned 1972, 2002, 2007 and sample charts without changing non-field-goal cells, with tests for final counts, preserved source rows, both pin groups and filesystem idempotence.
- Sample recipe `sample-teams-v3` regenerates both public fictional bundles; manifest sample and generated pins are refreshed.
- Documentation records the explicit `NG` encoding, the owner-directed floor, sample v3 incompatibility and audit behavior.

## Comments

--- 2026-11-28 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.

--- 2026-11-28 — implementation checkpoint ---

The owner clarified the policy after the initial issue text: the block/fumble
floor is mandatory on **every** chart as gameplay spice, not an advised source
measurement. Multiple `BK`/`F` rows are permitted only when measured PBP support
exceeds that floor. This supersedes the earlier wording that treated a missing
mishap family as advisory and the "use observed rates including a true zero"
interpretation.

Public-safe structural evidence from this checkout:

- Pinned scan before migration: 0 `BK`, 0 `F`, and no `NG` in any shipped
  field-goal column; 1972 has no numeric zero, 2002 has 187, 2007 has 231
  (pinned teams only; broader local datasets have more).
- After migration: 181/181 shipped field-goal columns have exactly one `BK -7`
  and one `F -7`, zero numeric zeros, and 418 explicit `NG` rows. All non-
  field-goal CSV bytes are unchanged.
- Generator receipts distinguish `minimum-cell-floor` from
  `PBP-supported-above-floor`, use exact 1/216 dice mass and reject a non-
  positive requested mass.
- `sample-teams-v3` regenerates both fictional bundles. The v2 chart bytes and
  saves are not compatible.
- `scripts.audit_generated_charts --catalog-only` passes 179 generated teams and
  records the per-team field-goal summary.

Local source PBP was not available for 1972/2002/2007, so this is a bounded
structural migration, not fresh historical calibration. The full combined
cohort audit remains red on a pre-existing 1972 qualification-cohort gap and
stale 2002/2007 reviewed expectations. Those are recorded as open follow-ups;
no historical fit or source-truth claim is made here.

--- 2026-11-28 — validation ---

- Focused chartgen/loader/audit/repair/sample/release suites pass; the
  chartgen plus packaging/browser selection passed 1,246 tests.
- The full local Python gate passed with 7,173 tests in about 5.5 minutes at 10
  xdist workers, plus Ruff, format and `pip check`. The default remains serial;
  `--python-workers N` was added to `scripts/run_full_regression.py` with
  tests, because GitHub remains the authoritative full gate.
- Pre-migration full-suite run exposed three synthetic save-load failures:
  `tests/test_razzle_dazzle_coaching.py` wrote an away chart with every
  special-teams cell set to numeric zero, which the new strict loader correctly
  rejects. The fixture now uses explicit `NG` for field goals and preserves
  zero-yard kick/return cells.
- `scripts.audit_generated_charts --catalog-only` passes 179 generated teams.
  The full candidate audit still fails before field-goal checks on the
  pre-existing 33/55 2002 and matching 2007 conditional-depth expectation
  mismatch, and on the missing 1972 cohort qualification. This ticket does not
  rewrite unrelated reviewed source/depth expectations.

--- 2026-11-28 — season audit and release-gate review ---

Public-safe local season audit, 2007 cohort only (all 116 generated teams plus the
two published samples), 12 games per team, master seed 20311031:

- **708/708 games passed**, zero fallbacks, about 130k engine reports. Detailed
  logs remain under ignored `private-data/`.
- 2,818 field-goal attempts: 2,569 numeric, 218 `NG`, 10 `BK`, 21 `F`; every
  attempt resolved to one of those chart-cell classes and none was `other`.
- Outcome counts were 2,118 good, 669 missed, and 31 recovery/return results from
  mishap cells. Fourteen teams attempted ten or fewer field goals, so a
  zero-mishap team sample with this exposure is expected sampling, not a chart
  contract failure; the per-column floor remains the catalog check.
- The run exposed an engine-reporting defect: a blocked field goal that the
  defense returned was labeled `punt_return`, borrowing punt terminology. The
  engine now emits a distinct `blocked_kick_return` outcome from the same
  interception-return chart path; ordinary punt returns and kickoff returns keep
  their existing labels. Synthetic engine, season-summary, current-runtime and
  commentary suites cover the change.

Paydirt release-gate review (`/Users/rtulloh/work/paydirt`, HEAD `7959598`):
read `docs/chart-validation.md`, `docs/released-chart-regression.md`, the
chart-confidence charter, `scripts/run_chart_regression.py` and
`paydirt.chart_release_gate.required_regression_commands`. Adopted applicable
ideas: a public structural catalog gate before regression, exact pinned-byte
loading, exhaustive 216/36 mechanics checks, mutant/corruption rejection tests,
full-game reconciliation, explicit unsupported-claim limits, and an authoritative
upstream full regression. Deliberately not reused: Paydirt's NFL rules, private
chart/source data, strict historical-fit certificates and its command inventories
that depend on unavailable local PBP.

Bowl Bound already has the catalog gate, synthetic generation/decoder tests,
corruption tests and full-game season audit. DATA-073 adds the per-column FG-floor
contract to the catalog and semantic audit. The combined local candidate audit is
still red for the pre-existing 1972 qualification gap and 2002/2007 reviewed
expectation mismatch; this ticket does not claim source reproduction or historical
fit. Full regression remains authoritative on GitHub; local sharding is an opt-in
speedup only.

--- 2026-11-28 — review resolution and final local gate ---

All findings from the release review are addressed in the candidate:

- The CSV loader now enforces the shipped-chart contract, not just the catalog
  audit: numeric field-goal zero is rejected, one `BK` and one `F` are required,
  and every field-goal mishap location must be `-7`. The legacy-zero bypass is
  private to the bounded repair tool and is not available through the public
  loader.
- The reviewed defense expectations in `release/generated-chart-audit.json`
  were restored from HEAD. The candidate changes only nondefensive digests and
  source-review digests; a regression test keeps the run/fixed-pass/family/
  formation/anchor defense facts tied to the reviewed baseline.
- The 1972 provenance notes now state that rows 10 and 19 gained `F -7` and
  `BK -7`, that those rows are gameplay defaults rather than measured rates,
  and that 1972 had no numeric-zero-to-`NG` migration. The `NG` statement is
  scoped to the columns that actually contained numeric zeros.

Final local verification on the candidate tree:

- Focused chart generation, loader, audit, special-teams, season-runner, API,
  sample and release-gate suites: **1,591 passed** under
  `-n 8 --dist=loadgroup` in 4:54. The interrupted serial attempt had already
  passed 648 tests before being replaced by the supported sharded run.
- `ruff check .`: passed.
- `ruff format --check .`: 940 files already formatted.
- `pip check`: no broken requirements.
- `git diff --check`: clean.
- `scripts.audit_generated_charts --catalog-only`: **179 teams passed**,
  including the per-team field-goal floor and location checks.
- The 2007 full-season audit remains **708/708 games passed**, zero fallbacks,
  with the field-goal coverage and blocked-return labeling recorded above.

The full Python/frontend/browser regression remains authoritative on GitHub.
The combined local candidate audit still reports the pre-existing 1972
qualification gap and the reviewed 2002/2007 conditional-depth/defense
expectations; those unrelated baselines are deliberately not rebased here.

--- 2026-11-28 — resolved ---

Implementation commit `b993e9d` (`milestone 34a: enforce field-goal mishap
floor`). Local focused tests, lint, formatting, dependency check, catalog
audit and the 2007 season audit pass as recorded above. GitHub full regression
is the next gate; play-test confirmation is still required before closure.

--- 2026-11-28 — upstream regression repair ---

The first upstream run of `b993e9d` (`46225392288`) failed three shards. All
failures were test-fixture or legacy-save assumptions that predate the
mandatory floor; no production behavior was weakened.

- Synthetic PDF/CLI-export/view fixtures emitted an all-numeric field-goal
  column, so the strict loader rejected them. Their field-goal column now
  carries one `BK -7` and one `F -7`, and the API/table expectations assert
  those two red rows.
- `tests/test_razzle_dazzle_coaching.py` zeroed every away special-teams cell.
  It now keeps the required floor rows and forces explicit `NG` elsewhere.
- Four authentic pre-migration saves were committed before the floor, so their
  stored fingerprints describe the original uniform field-goal column. A new
  test helper `pre_floor_chart` reconstructs that documented pre-DATA-073 shape
  for fingerprint matching. Fixture bytes and save-validation logic are
  untouched; no hash is edited to bypass the check.
- The AI-024 late-snap rule (`v3`-`v9`) only fires on a field goal whose
  sampled estimate is exactly 3.0 points. With mandatory mishap mass that can
  never occur on a shipped chart, so the branch became unreachable and the
  coach preferred Hail Mary. Its regression test now uses an explicitly
  idealised in-memory chart to exercise the historical rule; current `v10+`
  uses the public range policy and is unchanged.

Verification: `ruff check .`, `ruff format --check .` and `git diff --check`
pass; the 14 affected focused files pass 496 tests; the full local Python
suite passes 7,205 tests at `-n 10`. GitHub remains the authoritative gate for
the repair commit.
