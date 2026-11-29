---
id: DATA-075
title: Generated 2002/2007 charts almost never encode Option-to-SOP/BLP branches
status: resolved
priority: High
milestone: 34b
created-at: 2026-11-28
resolved-at: 2026-11-29
closed-at: null
tags:
- chart-generator
- data-quality
- option
- provenance
links: []
commits:
- pending
---

## Description

GitHub issue: [#351](https://github.com/rtulloh/bowl_bound/issues/351).

The owner observed that the generated 2002/2007 PBP cohorts have almost no reachable SOP or BLP cells. A release-manifest inventory on 2026-11-29 found **zero of 55 generated 2002 offenses and one of 116 generated 2007 offenses** (Florida, with 3 SOP and 2 BLP cells) containing either token. The apparent 7-cell Miami chart is `seasons/2002/miami-florida`, a developer PDF-imported chart, not a generated release member; `seasons/2002/miami` is the generated Miami entry and has none. SOP/BLP are legal only in offensive play 5 (Option), where the chart redirects to Sprint Out (play 7) or Boot-leg (play 8). The generator computes option_rates from called_family == 5 and resolved_family 7/8, but most source games apparently do not expose the called family or the resolved branch. As a result Option charts behave as ordinary runs and the distinctive Bowl Bound branch is effectively missing. This ticket is related to, but narrower than, DATA-072 (#344): it tracks the Option branch specifically and its release-qualified presence in the generated cohorts.

Preserve the published 2002/2007 cohort and its reviewed defense expectations until a replacement cohort is prospectively qualified. Do not fabricate SOP/BLP rates from unrelated plays, modern priors or fictional sample bytes. Keep the PBP special-teams path unchanged. Historical fit claims must match the evidence actually used.

## Resolution / verification

- Audit the 2002 and 2007 source games for Option calls, resolved SOP/BLP branches, unknown called families and unknown resolved families; publish a concise per-season and per-team availability table plus the exact source fields used.
- Define and implement the smallest correct generator change so measurable Option-to-SOP/BLP rates are encoded in play 5 with legal row allocation, penalties, fumbles and ordinary numeric mass preserved; record requested and represented mass in the receipt.
- Declare and test the policy for teams whose source cannot distinguish the branch. Any prior or pooling must be named, bounded and visible; no silent default that makes every Option a run.
- Add synthetic tests that fail before the change for measurable SOP/BLP, true zero/unknown branch, interaction with penalties and fumbles, and no mass leakage outside play 5.
- Regenerate only the affected cohort through a reviewed candidate, run the mandatory chart calibration and scoped audits, and confirm every shipped Option column has coherent source-supported SOP/BLP or an explicitly disclosed absence.
- Run focused tests, lint/format, catalog audit, real-engine season smoke and the full upstream regression before committing or publishing replacement charts; record commit references and any remaining historical-fit limitations.

## Comments

--- 2026-11-28 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.

--- 2026-11-29 — PBP generator audit ---

An investigation-only audit (no production or chart changes) traced the
SOP/BLP funnel through `_family()`, the Option-rate calculation, and the
216-cell encoder. Raw 2002/2007 PBP snapshots are not retained in this
checkout, so the audit separates proven code behavior from source hypotheses.

Proven in code:

- SOP/BLP require a single event with `called_family == 5` **and**
  `resolved_family` 7 or 8. `_family()` emits that pair only for a pass
  narrative containing both an option phrase and a Sprint Out/Roll Out or
  Boot-leg phrase.
- An option-only pass is deliberately classified `ambiguous` and excluded from
  both the Option denominator and the branch numerator. A standalone Sprint
  Out or Boot-leg narrative becomes Play 7 or 8, not an Option call.
- The Option branch rate divides by **all** Option calls, including Option
  rushes that can never resolve to a pass branch. That dilutes the branch rate.
- A branch rate near or below the physical-cell threshold encodes as zero with
  no default inserted. The smallest single-row mass is 1/216, but
  `nearest_mass_rows()` normally rounds a requested probability at or below
  0.5/216 to zero, and earlier specials can consume the remaining mass-one
  rows. Florida's generated Option column has 3 SOP and 2 BLP cells (54/216
  physical mass); the other 55 generated 2002 and 115 generated 2007 offenses
  contain neither token.

Unused-but-preserved source fields include `pass_direction`, `rush_direction`,
`air_yards`, provider `type.text`/`type.id`, and `source_text`. Direction alone
is not proof of a designed Bowl Bound call. No committed source contract
currently identifies an explicit Option-to-Sprint/Boot-leg branch field.

Recommendation: do not add defaults or a silent league prior. Add a
public-safe generation receipt that reports the funnel (offensive events,
Option calls, Option rushes, resolved 7/8 branches, ambiguous option-only
passes, standalone Sprint/Boot-leg counts, requested rate and encoded mass) and
separates the Option-pass denominator from the all-Option denominator. Only
then consider a bounded corroboration rule if a raw-source audit finds an
explicit provider field. Any classifier or denominator change requires a new
prospective candidate and full calibration of the affected cohort.

--- 2026-11-29 — independent source and encoder audit ---

The release inventory is confirmed through the chart loader: **0/55**
generated 2002 offenses and **1/116** generated 2007 offenses contain SOP/BLP.
Florida is the only generated 2007 team, with rows 25 BLP, 30 SOP, 33 BLP, 36
SOP and 37 SOP. The two fictional sample teams also contain SOP/BLP and are not
part of this evidence.

The available public 2007 SportsDataverse asset is **not** a reproduction of
the frozen cohort source. It contains 131,573 raw rows and 131,454 imported
events, but zero narrative Option, Sprint-Out or Boot-leg markers and zero
`called_family == 5` events; Florida has zero of both. The public 2002 asset URL
returns HTTP 404, and no raw 2002 source is retained locally. The encoded 2002
absence is auditable; the per-team source funnel is not.

The receipt and encoder use different branch denominators. The receipt at
`tools/chartgen/generate.py:1035` divides by all own Option calls, while the
encoded Play 5 branch rate at `tools/chartgen/generate.py:1121` divides by the
Play 5 pool's `effective_weight`, which can include unidentified runs and
league fallback. `mechanics.option_SOP_BLP` at
`tools/chartgen/generate.py:1664` also reflects the receipt rate rather than
encoded cells. This can report SOP/BLP mechanics without a reachable cell.

Do not change the receipt's all-Option denominator for unconditional chart
mass: every Play 5 result is either an ordinary Option run or a pass branch.
Use that same denominator for encoded branch mass, and report the Option-pass
denominator only as a diagnostic. Leave detection conservative: direction,
generic provider labels and option-only prose are not proof of a designed
Sprint-Out or Boot-leg branch. Add failure-oriented synthetic tests for
measurable branch mass, a true zero, ambiguous prose, penalty/fumble
interaction, no leakage outside Play 5, and the 0.5/216 and 1/216 quantization
boundaries before implementing a denominator change.

--- 2026-11-29 — owner-directed gameplay floor implemented ---

The owner superseded the earlier no-default recommendation: every generated
Option column must include at least one SOP and one BLP as gameplay spice.
Additional branches are allowed when the source supports them. The floor is
explicitly not a historical rate, and source-supported existing cells are kept.

Implementation and evidence:

- `tools/chartgen/option_floor.py` adds one missing branch at a time, choosing
  only light ordinary `YARDS`/`NO_CHANGE` Play 5 rows and preserving penalties,
  fumbles and other special results. Fresh generation records the source and
  represented counts in an `option_floor` receipt.
- `tools/chartgen/repair_option_branches.py` is the bounded pinned-cohort
  migration. It changed 170 teams (55/55 in 2002 and 115/116 in 2007), 340
  offense/provenance files and their manifest hashes. Florida, all eight 1972
  teams and both samples were unchanged. No defense, special-teams or
  `team.yaml` file changed.
- The catalog audit now requires one reachable SOP and BLP in every generated
  Option column and passes all 179 pinned teams.
- Synthetic tests cover source-supported preservation, partial branches,
  penalty/fumble preservation, no changes outside Play 5, manifest re-pinning
  and filesystem idempotence.
- The unchanged 1972 control calibration passed 448 games with no failures and
  met all declared team-strength correlations: win pct 0.862, points for 0.929,
  points against 0.929 (thresholds 0.70/0.80/0.80).
- Real-engine local season smoke passed 6/6 games in each of 2002 and 2007 with
  zero coaching fallbacks; game traces contain reachable SOP/BLP results.
- The full reviewed-baseline chart audit remains a disclosed pre-existing
  limitation and was not rebased. Catalog integrity, focused tests, lint and
  upstream sharded regression are the release gates for this bounded change.

The floor does not qualify historical fit or claim measured branch frequency.
