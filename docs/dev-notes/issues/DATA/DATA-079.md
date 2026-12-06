---
id: DATA-079
title: Full generated-chart qualification audit is stale across the 2002/2007 cohorts
status: open
priority: High
milestone: '46'
created-at: 2026-12-06
resolved-at: null
closed-at: null
tags:
- reproduced
links: []
commits: []
---

## Description

Owner: a small chart fix should not force a full-cohort audit; a full audit/re-qualification is only needed for regeneration or recalibration that touches many charts.

Finding (public-safe): the full local gate `python -m scripts.audit_generated_charts` fails at HEAD with 'Private source qualification is stale for this candidate catalog'. Attribution since the last reviewed baseline export 29a4043:
- No 2002/2007 defense.csv bytes changed, yet run_semantics_sha256 and fixed_pass_semantics_sha256 differ for all 55+116 teams, and nondefensive_semantics_sha256 differs for the same cohort. So most of the drift is not chart-induced.
- nondefensive drift is attributable to the Option SOP/BLP floor (497e01c, 115 offense files) plus the DATA-078 bounded repair (96d17ea, 2 special files). anchor_mass differs for 1 team.
- candidate_sha256 drift also includes frontend-only manifest edits (c9e57fc, 96d17ea), so the binding hash moves without chart changes.
- 1972 still matches; 2002 baseline expectations match but candidate_sha256 does not; 2007 mismatches both.

Because CI only runs --catalog-only, main stays green while the full qualification baseline is quietly stale. See docs/generated-chart-audits.md and DATA-073/DATA-078 reviews for the do-not-blindly-rebase precedent.

## Acceptance criteria

- Explain why defense budget hashes drift with byte-identical `defense.csv`
  (auditor normalization vs tooling/environment identity) before rebasing anything.
- Ship one reviewed multi-cohort re-qualification once the explanation is
  established; bind a fresh `source_review` (candidate + baseline hashes) in a
  single reviewed pass, not per-team edits.
- Make `candidate_sha256` binding immune to frontend/non-chart manifest churn so a
  UI-only pin does not invalidate qualification.
- Add a regression proving byte-identical `defense.csv` yields unchanged defense
  budget hashes.
- Update `docs/generated-chart-audits.md`, `docs/chart-generation.md` and
  `AGENTS.md` so scope-based release criteria are explicit: bounded chart fixes
  need catalog-only plus targeted checks; regeneration/recalibration across the
  cohort needs the full qualification audit.
- Pass catalog audit, focused tests, Ruff/format, and upstream full regression.

## Resolution / verification

Not yet fixed; see acceptance criteria and comments.

## Comments

--- 2026-12-06 00:00 ---
Created from the DATA-078 review discussion. Keep evidence public-safe.

--- 2026-12-06 — attribution evidence ---

Observed at HEAD (`b4bf2c7`) and confirmed with `_budget_record` against
`release/generated-chart-audit.json`:

- Full audit result: `Generated chart audit failed: Private source qualification
  is stale for this candidate catalog`.
- `seasons/2002/**/defense.csv` and `seasons/2007/**/defense.csv` have zero byte
  changes since the baseline export `29a4043`, yet `run_semantics_sha256` and
  `fixed_pass_semantics_sha256` differ for all 55 (2002) + 116 (2007) teams. The
  drift is therefore not explained by chart bytes.
- `nondefensive_semantics_sha256` differs for the same cohorts: 55/55 in 2002,
  113/116 in 2007. The Option SOP/BLP floor `497e01c` rewrote 115 offense files
  across 2002/2007; DATA-078 `96d17ea` rewrote 2 special files. `anchor_mass`
  differs for 1 team.
- `candidate_sha256` also moves for frontend-only manifest edits (`c9e57fc`,
  `96d17ea`), so the binding qualification hash is sensitive to non-chart churn.
- Per-cohort `source_review`: 1972 matches candidate and baseline expectations;
  2002 matches baseline expectations but not `candidate_sha256`; 2007 mismatches
  both.
- CI runs only `--catalog-only`, so `main` is green while the full qualification
  baseline is stale. Do not blindly rebase (DATA-073/DATA-078 precedent).
