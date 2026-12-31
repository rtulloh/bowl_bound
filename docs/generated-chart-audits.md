# Generated-chart release audits

Upstream CI and browser bundle staging validate the exact pinned chart and
provenance files and load every selected team through the runtime chart codec.
A fresh catalog check runs before the longer CI regression and again against
the selected browser inputs. It does not use private source qualification
records.

The catalog check enforces the field-goal contract on every pinned
team: no numeric zero range, at least one `BK` and one `F`, and both mishap
locations at `-7`. It fails closed with the team key. The semantic chart audit
performs the same checks before a candidate can claim structural readiness; the
generator and CSV loader reject a numeric zero as well.

The catalog check also rejects a numeric zero or negative `Kickoff` distance in
every pinned generated chart. This prevents onside-kick or missing-distance
contamination from re-entering ordinary kickoff columns. Non-numeric kickoff
results such as `OFF` and `F` remain legal.

```sh
python -m scripts.audit_generated_charts --catalog-only --report private-data/release-audit/catalog.json
```

## Release-audit scope

Choose the audit by the size and nature of the change, so a bounded chart fix
does not inherit the cost of a full-cohort re-qualification.

| Change | Required audit |
| --- | --- |
| Docs, frontend/UI, engine rules that leave chart bytes unchanged | Catalog-only |
| **Bounded chart fix**: a few named teams or cells, or a targeted migration/repair that preserves every other chart, with an explicit diff scope | Catalog-only `--catalog-only`, plus targeted loader/generator tests and per-team audit-expectation updates for the touched teams only |
| **Regeneration or recalibration** that changes the cohort, or source/normalization/fitting/allocation/profile/simulation-context changes | Full qualification audit |

A bounded chart fix must state the exact teams/cells touched and prove every
other chart byte is unchanged. Updating only those teams' expectations is correct;
rebasing unrelated teams' expectations is not a substitute for an audit.

The 2007 onside-kick repair is a bounded chart fix: 70 non-positive `Kickoff`
cells across 65 generated teams changed to clean-sample ordinary kickoff values.
The exact touched teams and cells are listed in
[the generated-team guide](generated-charts.md#onside-kick-exclusion); every other
chart byte is unchanged. The available 2007 source has the same raw identity as
the published cohort, but the retained generation snapshot is unavailable, so
this repair does not claim a full-cohort regeneration or historical recalibration.
The tracked full-qualification expectations in `release/generated-chart-audit.json`
remain blocked by the pre-existing DATA-079 audit gap and were not rebased by this
bounded repair.

Run the full qualification audit for regeneration or recalibration:

```sh
python -m scripts.audit_generated_charts --report private-data/release-audit/charts.json
```

The full audit requires reviewed expectations in
`release/generated-chart-audit.json`. Missing, stale or unsupported
qualification fails the full audit. A build can compile and package a valid
catalog while that independent historical and gameplay review is pending.
Neither audit consumes a prior pass report.

## Pre-PBP source-pack audits

Cohorts generated from public aggregates or reviewed profiles use a separate
structural gate:

```sh
.venv/bin/python -m scripts.pre_pbp_charts audit \
  --pack tools/chartgen/sources/1984-source-pack.json
```

This audit checks required chart features, run-first shape when declared,
special-team marginals and event floors, distinct team charts, sample isolation
and the pack's coarse strength correlation. It records the pack identity and
`catalog_sha256`; it does not assert play-by-play truth or exact historical
fit. The 1972 `scripts.audit_1972_charts` entry point is a compatibility
wrapper over this gate.

The `--catalog-only` generated-chart audit runs on the combined pinned catalog,
so pre-PBP and PBP cohorts share byte-integrity, loading and universal floor
checks. It is the generated-chart step in CI and `scripts/run_full_regression.py`.
The full schema 1-4 qualification in `release/generated-chart-audit.json` remains
specific to cohorts with an independently reviewed model/source contract. The
published 1984 Big Eight aggregate cohort is covered by the pre-PBP structural
audit and the catalog-only gate, not by a full schema 1-4 qualification; its
source and modeling limits are recorded in
[the generated-team guide](generated-charts.md#generated-1984-big-eight-cohort).
The full qualification remains a separate local review command; it stays
blocked by the pre-existing DATA-079 audit gap and has no reviewed 1984
qualification.

## What the local qualification audit proves

- Exact defensive probability mass comes from all 36 physical red/green pairs,
  not equally weighted displayed rows. Different-looking rows can have the same
  distribution: row 1 has mass 12/36, as do rows 2 and 5 together.
- The selected original `authored-bb-yardage-v1` model has the reviewed policy
  hash. The audit recomputes that hash from its complete coefficient table.
  It is an experimental gameplay model, separate from observed team strength.
- Subtracting those declared numeric adjustments reconstructs the accepted
  baseline's complete normalized defensive facts. Blank versus explicit numeric
  zero, numeric priority, sign/color, nonnumeric responses and OOB facts are
  preserved. Nonnumeric response changes cannot hide behind plausible means.
- Offense, supplemental, special-teams, PAT, recovery and team metadata retain
  their accepted baseline file hashes. Existing corrected OOB facts remain pinned.
  A reviewed field-goal migration deliberately renews only the affected special
  and provenance hashes; it does not silently rebase any other baseline fact.
- The actual priority resolver gives the declared directional benefits and costs
  for ordinary gain controls 4, 10 and 18. Every formation pair needs counterplay
  across offensive calls. The A anchor may retain equal pass columns; universal
  cell or column uniqueness is not required.
- Every distinct frozen offensive cell retains its exact primary result-class,
  operation, pending and OOB distribution against each formation. Pending B/QR/QT,
  Option, penalties and recoveries remain explicit primary categories; the audit
  does not treat them as completed zero-yard plays. Directional scores are numeric
  primary contribution, **not** full expected yardage or turnover utility.
- Candidate, expectation, policy, auditor and actually imported engine identities
  are recorded. The engine identity covers the exact approved runtime module
  inventory, so source and browser stages identify the same core while
  development audit tools remain unpackaged. Every loaded project module must
  originate from the auditor's source tree; candidate runtime selection and all
  core bytes must match. A foreign imported engine or different candidate core
  is rejected.

Browser release preparation repeats the catalog check against the selected
inputs before staging and verifies the resulting bundle with `--verify-root`.
Audit expectations and detailed reports are not packaged, and the release asset
count does not expand to include private evidence.

## Source qualification stays separate

Public CI does not possess private raw PBP. It cannot independently establish
historical truth, reconstruct missing formations or validate an OOB denominator
from a hash alone. Every report explicitly states `source_truth_revalidated: false`.
The source/OOB evidence review must happen locally against frozen source inputs,
including the DATA-039 positive/unknown-support accounting. Its independently
reviewed report hashes bind the public expectation file to the exact candidate and
baseline. They do not replace those private checks or establish historical accuracy.

Before publication, independently review full current-engine games, AI-selected
formation/call mixtures, per-team source-fit effects, coaching/fallbacks, timing,
scoring, statistics, structured traces and strict save/replay. Renew those reviews
when relevant source/model/engine inputs change. An equal-formation average or a
completed season alone is insufficient. Protected-cell, Option and supplemental
full-resolution synthetic regressions remain required alongside this primary gate.

After qualification, export compact baseline expectations from the already accepted
public baseline and the new candidate:

```sh
python -m scripts.audit_generated_charts \
  --root /absolute/path/to/candidate \
  --baseline-root /absolute/path/to/accepted-baseline \
  --qualification /absolute/path/to/private-data/qualification-summary.json
```

The qualification input contains `model_identity` with `origin`, `sha256`,
`authored_experimental`, `tool_version`, and conditioned `source_sha256`, plus
`normalized_source_sha256`, `source_review_sha256` and `oob_review_sha256`. The
builder validates both pinned catalogs and equal team inventories, derives the
candidate/baseline hashes and baseline semantic expectations, and writes the
audit-only file. It does not issue a successful audit or qualify source truth.
Run the audit command afterward against the actual candidate. Keep detailed
source reports in ignored storage; publish only approved aggregate provenance.

The legacy schema deliberately supports only its reviewed numeric model. A different
policy, source contract or cohort transformation requires an explicit versioned
audit change, synthetic failures first, independent review and renewed acceptance.


## Budget-aware experimental schema 2

Schema 2 admits the exact reviewed `authored-bb-budget-aware-v1` model and
`bb-chartgen-budget-alpha-v1` producer identity. Schema 1 retains its original
coefficient, response-coordinate and primary-class checks; selecting schema 2 is
not a way to relabel a stale schema-1 candidate. Both versions require the exact
candidate catalog, baseline expectation, source-review and actual runtime pins.
The accepted frozen-input correction is also applied: parse detached allowlisted
bytes and reject original input changes before returning a green result.

The new model intentionally redistributes ordinary/INC/INT/QT pass facts. Its
paired baseline expectations preserve exact run/Option semantics, fixed pass
whole cells, original normal/non-OOB call INC/INT/QT totals, formation INT totals
and the explicit A INT/QT anchors. Fixed variable family mass counts in those
budgets. Numeric support must remain. The audit independently checks signed
non-reversal relative to the revised A, preserved run counterplay and every
actual offensive cell's exact 216-by-36 primary denominator. Pending outcomes
remain distinct categories. It records stripes diagnostically without imposing
a universal appearance threshold or requiring unique rows/columns.

Role reports distinguish dormant, limited and exactly requested attainment. They
retain absolute residuals, including overshoot; equality does not establish a
strict benefit. The gate does not rerun the production optimizer or establish
mutable numeric/depth fit. Independent local candidate review binds the actual
objects to the reviewed joint family/partition/numeric-mean/edit objective,
conditional source-CDF/balance stages and residuals. Real-engine terminal/game
checks remain separate. `optimizer_optimality_revalidated` is false and
`source_fit` is `UNVERIFIED`.

Generated evidence may be truthfully rebased to one virtual logical source per
team. The ordinary team loader must preserve all semantic coordinates, PAT,
recovery and gameplay metadata; source IDs, provenance and YAML bytes may change.
Schema 2 therefore checks nondefensive gameplay semantically rather than requiring
old YAML/provenance bytes. All five exported team/provenance files remain pinned.
No private preview decoder, detailed multi-source ancestry, private reference
chart or generator dependency is required by the runtime/public gate.

The owner permits a transparent experimental update of the existing 2007 cohort.
Exact historical formations/results, optional B placement and disclosed source
micro-reconciliation remain follow-ups, not automatic alpha rejection. This does
not waive actual identity/denominator, probability, legal codec, engine state,
privacy/packaging or build failures, and it does not claim historical accuracy.
The release owner runs the established full gate and approves publication.

## Conditional-depth schema 3

Schema 3 composes the accepted budget-aware checks with
`authored-bb-call-depth-v1`. Passing INT catch depths may change; every slot's
kind, priority and flags, event budgets and all nondepth football facts remain
protected. Reports explicitly identify preservation except for passing INT
depths rather than claiming those whole cells are unchanged.

The gate independently enumerates the finite conditional allocation for all
28 offensive/defensive passing columns per team. It requires declared support,
weights and canonical ordering, rejects missing/unknown policies and retains
zero-budget columns. Generated provenance and metadata are refreshed and pinned
to the actual ordinary files. The local audit applies this schema before release acceptance.

Qualifying designed-call/catch-depth observations are absent in this cohort,
so these conditional shapes are authored assumptions. Neither a passing
schema-three report nor successful game/replay checks establish historical
conditional fit or complete causal/clock coverage.

## Multiple independently reviewed cohorts: schema 4

A release containing independently qualified seasons can wrap their complete
existing expectation objects under `cohorts`, keyed by four-digit season, with
outer `schema_version: 4`. These are the only two outer fields. Every generated
season in the manifest must appear exactly once; each nested object remains a
complete schema 1, 2 or 3 qualification with its original model identity, source
review, baseline expectations and any conditional-depth policy. Nested envelopes
and unknown schemas are rejected.

The auditor partitions the actual generated file pins and loaded team inventory
by season, then runs the unchanged qualification checks against each partition.
A missing, overlapping, stale or changed cohort cannot borrow another cohort's
success or source grant. The combined report retains separate cohort reports and
digests alongside the complete candidate/engine identities. Source truth remains
unverified by public CI. The exporter still produces one cohort's qualification;
compose the reviewed objects without rewriting earlier review metadata.

The local audit applies this combined qualification to the actual selected bytes. This envelope adds no historical team, roster or source
permission by itself and does not expand the runtime manifest.
