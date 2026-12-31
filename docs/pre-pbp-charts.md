# Pre-PBP chart generation

This workflow produces and checks historical Bowl Bound charts when no
play-by-play source is available. It is season-agnostic: every cohort is
described by a public-safe source pack, and production code does not branch on
season numbers. The engine remains the authority for gameplay; generated files
are only chart inputs.

## Source packs

A source pack is a JSON file under `tools/chartgen/sources/`. The loader
validates the pack before generation, auditing or calibration. Schema version 1
contains:

- `pack_id`, `season`, `conference` and `publication` metadata;
- `sources`: public URLs, capture dates and 64-hex SHA-256 digests, with
  `raw_published: false`; raw pages, PDFs and tables stay in ignored storage;
- `inputs`: optional repository-relative JSON payloads referenced by the pack
  (absolute paths, escaping paths and symlinks are rejected);
- `rules_profile`: the declared rules approximation used for the cohort;
- `generation`: deterministic seed, source filename, supplemental/sparse-special
  and reviewed-profile defense-expression policies, aggregate priors and audit
  settings;
- `calibration`: games per team, disjoint training and validation seeds (each
  panel must also be duplicate-free), thresholds and declared targets;
- `missingness`: explicit public-safe disclosures for unavailable or
  inconsistent source facts;
- `teams`: slug, metadata, evidence tiers, per-team special/PAT facts and either
  reviewed profile tokens or aggregate season statistics.

Every chart section declares one of four evidence tiers:

| Tier | Meaning |
| --- | --- |
| `reviewed-profile` | Exact reviewed chart tokens retained from a prior profile, not newly inferred from aggregates. |
| `public-team-aggregate` | Public team/opponent season aggregates quantized into chart cells. |
| `derived` | Deterministically derived from another section of the same chart, such as `B`/`QR`/`QT` from offense. |
| `named-prior` | An explicit modeled baseline used where the source has no team fact. |

Tiers describe provenance, not historical accuracy. Aggregate-only cohorts
cannot reconstruct original play-call, formation or placement frequencies.
Special-teams and PAT provenance record the finest available tier as
`<section prefix>-<evidence tier>`; a PAT outcome driven by a missing team PAT
record is labeled `modeled-era-prior` rather than declared evidence.

Special-team virtual-cell provenance also records a cell-level suffix.
`measured-season-aggregate` marks cells whose column is fitted to the team's
aggregate observations; `modeled-era-prior` marks an unsupported column filled
from the named era baseline; and `owner-baseline` marks owner-directed gameplay
floor rows such as the required field-goal block and fumble. These suffixes
describe the origin of individual cells within the surrounding section tier.

For aggregate charts, defensive special cells are scaled by the declared
opponent rate priors relative to their documented defaults: `breakaway_rate`
scales pass and run breakaways (`(B)`), `fumble_rate` scales run fumbles
(`F`), `touchdown_rate` scales run touchdowns (`(TD)`), `sack_rate` scales
quarterback-trapped cells (`QT`), and `scramble_rate` scales quarterback-run
cells (`QR`). Changing a declared rate therefore changes the allocation rather
than leaving the setting inert.

Aggregate defenses also derive continuous pass, run, takeaway and overall
strength scores from the same opponent rates and a reporting archetype
(`leaky`, `pass_liability`, `run_liability`, `opportunistic`, `stout`,
`coverage`, `run_stuffing`, `takeaway` or `balanced`). The label is for
reporting; chart expression uses the continuous scores. Coverage cells
(`BLACK`), interceptions (`INT 0`), sack/scramble tokens, breakaways and
fumbles scale with defensive strength and the declared rates. Weak pass
defenses select a `(N)` response block from `response_tiers`: the tiers are
ordered from weakest to strongest by `max_pass_strength`, each declares an
`inclusive` ceiling and the full dice rows to reserve, and the 1984 pack maps
pass strength at or below -0.25 to rows 4-5, at or below -0.14 to row 4, and
below -0.10 to row 5. Selected response rows are reserved across every
formation and pass play before other pass specials are placed; pass specials
prefer `defense_special_rows` and spill through `defense_pass_spill_rows`
when a response block consumes those rows. Each tier declares the
`value_bands` for its reserved rows: a rows 4-5 block uses a short row-4 band
and longer row-5 band, while a standalone row-4 or row-5 block uses the short
band. Values are scaled by completion yards against
`response_completion_yards_reference` through
`response_completion_yards_scale`, adjusted by per-play
`response_column_offsets` and deterministic per-formation/play
`response_jitter`, and clamped to `response_floor`/`response_ceiling`.
Strong run defenses keep their `(-1)`/`(-2)` run-loss cells, and rows 4-5
carry a wider big-play row fan than rows 1-3.

Each team also receives deterministic per-column offsets (one per formation and
play) centered to zero separately for rush and pass, so the team mean strength
is preserved while individual formations and plays show PBP-style strengths and
weak spots. Within each column, dice-row values fan around the column mean
using the defensive row probabilities, with a wider spread on rows 4-5. The
named knobs are `column_spread`, `column_spread_clip`,
`column_adjustment_limit`, `row_spread`, `row_big_play_spread` and
`row_value_limit`. Each generation receipt records the style scores, archetype,
expression counts and spread settings so the modeled intent can be inspected.

Formation offsets may include a `plays` mapping keyed by play number (`"1"`
through `"9"`) that overrides the family offset for that column. The 1984 pack
uses this for formation E (`Pass prevent (long)`): Screen and Sprint Out use
`+0.6`/`+0.4`, while Boot-leg and Drop Back use `-2.4`/`-2.8`, so E is leaky
against short passes and a genuine long-pass prevent. The 1972 reviewed
profile uses the separate reviewed-profile expression policy below instead of
aggregate formation offsets.

`defense_required_stop_per_play` is an opt-in policy knob (default `false`;
enabled in the 1984 pack). After chart expression, each formation/play column
is checked for a defensive priority stop: `BLACK`, `QT`, `INT*`, a fumble `F`
(with or without a signed distance), or a parenthesized/bracketed negative
`(-N)`/`[-N]`. Plain `-N` is additive in the Priority Chart and is not a stop.
If none exists, the floor injects `BLACK` for a pass column or the first
configured run-loss token (`(-1)`) for a rush column. Placement deterministically
alternates low-probability rows 5 and 4, then falls back through 3, 2, 1 while
skipping existing overrides; a column with no available row raises rather than
overwriting a response block or special. The receipt records
`defense_expression.stop_floor` and increments `BLACK`/`run_loss` counts. This
guarantees a non-zero priority stop chance without rewriting response blocks or
specials; 1984 injections range from 29 (Nebraska/Oklahoma State) to 48
(Colorado/Iowa State) cells.

Reviewed-profile charts can opt into the same expression concepts through
`generation.profile_defense_policy` and
`tools/chartgen/pre_pbp_profile.py`; an omitted policy is a no-op. The 1972
pack enables per-play formation offsets (`E` Screen `+1.0`, Sprint Out `+0.5`,
Boot-leg `-4.0`, Drop Back `-4.0`), centered within-column spread
(`column_spread=1.0`, clip `2.0`, `row_spread=0.7`,
`row_big_play_spread=1.5`, `row_value_limit=12`), tiered weak-pass response
blocks, and the priority-stop floor. Pass strength is cohort-standardized
weighted expected pass yardage computed from the raw reviewed defense, so the
bottom three pass defenses receive `(N)` blocks: pass strength at or below
`-0.9` gets rows 4-5, at or below `-0.75` gets row 4, and below `-0.6` gets row
5. No season-specific branches are involved; the policy is data in the pack.
The raw reviewed profile stays untouched, and each team receipt records
`profile_defense_expression` with pass strength, selected response rows,
response-cell count, stop-floor injections, spread settings and per-play
offsets. Non-empty defense cells whose token changes under the expression policy
append `-expression` to the section provenance label (for 1972,
`preserved-1972-defense-expression`); unchanged cells retain the base label
(`preserved-1972-defense`). Formation offsets and spread adjust non-empty
numeric tokens only: reviewed blank/no-change cells stay blank unless a
selected response block or the priority-stop floor intentionally replaces
them. For 1972 this changes only the eight defense CSVs and their provenance
rows; offense, special teams and team metadata remain byte-identical.

## Commands

Run from the repository root with the project virtual environment:

```sh
.venv/bin/python -m scripts.pre_pbp_charts generate \
  --pack tools/chartgen/sources/1984-source-pack.json --write --update-manifest
.venv/bin/python -m scripts.pre_pbp_charts audit \
  --pack tools/chartgen/sources/1984-source-pack.json
.venv/bin/python -m scripts.pre_pbp_charts calibrate \
  --pack tools/chartgen/sources/1984-source-pack.json \
  --output private-data/pre-pbp-calibration/1984 \
  --report release/calibration/1984-big-eight.json
```

`generate` is deterministic. Without `--write` it returns pins in memory;
`--write` writes the four chart files and provenance CSV per team plus an
ignored `seasons/<season>/generation-manifest.json` without changing the release
manifest, so unapproved cohorts can be generated locally. Only use
`--update-manifest` (which requires `--write`) after the owner records explicit
publication approval for that cohort; it adds or updates the exact pins in
`release/manifest.json` and requires the generated `seasons` root to be the
`seasons` directory beside that manifest. The owner approved the 1984 cohort on
2026-12-30, so its command above includes `--update-manifest`; unapproved
cohorts must omit it.

`audit` checks required features, run-first shape when requested, special-team
means and event floors, distinct team charts, sample isolation and the declared
offense-strength correlation. `calibrate` runs the real engine on balanced
generated schedules, writes every private game log under the chosen output
directory before raising on a failed game, and emits a public-safe report with
training and unused-validation panels. The
report's `source_identity` records the pack digest, resolved input payload
digests, the loaded chart/provenance/team-metadata catalog digest and the
hashed engine and pipeline code so a calibration cannot be mistaken for a
different chart candidate. Calibration fails when fewer than two simulated
teams are present, because the declared Spearman strength gates cannot be
evaluated.

The historical 1972 entry points remain compatible wrappers over the shared
pipeline:

- `tools.chartgen.rebuild_1972` delegates generation to `pre_pbp`;
- `scripts.audit_1972_charts` delegates auditing to `pre_pbp`;
- `scripts.calibrate_1972_charts` delegates calibration to `pre_pbp`.

The 1972 pack deterministically regenerates all 40 chart and provenance files.
The issue #379 reviewed-profile defense-expression policy changes the eight
defense CSVs and their provenance rows while leaving every other 1972 chart
byte unchanged; the refreshed pins are published in v1.1.4. The generic
pipeline contains no `if season == 1972` branches or fixed season constants.

## Audit boundary

The pre-PBP audit is a structural and coarse-strength gate. It is separate from
the full generated-chart qualification in `release/generated-chart-audit.json`:

- `scripts.pre_pbp_charts audit` checks a source pack's charts against that
  pack's declared evidence and priors;
- `scripts.audit_generated_charts --catalog-only` checks pinned catalog bytes,
  loading and universal chart invariants;
- the full `scripts.audit_generated_charts` qualification applies only to
  cohorts with reviewed schema 1-4 expectations. Aggregate pre-PBP cohorts
  must not be presented as having passed that independent source/truth review.

## Calibration limits

Calibration compares real-engine balanced-schedule results with each pack's
declared public targets. Training seeds select the setting; validation seeds
are unused and must stay disjoint. A passing panel supports relative strength
and scoring shape, not a replay of the historical schedule or a claim of exact
team-level fit. Public reports must show correlations, cohort mean absolute
errors, residuals, missingness and failed bounds; coefficients must not be
tuned merely to force standings.

## Publication

Only exact, reviewed files are eligible for public tracking. For each new
season, `.gitignore` must allowlist chart and provenance files individually and
`release/manifest.json` must pin the exact bytes. Raw source pages, PDFs,
private logs and generation manifests stay outside the release manifest.
Publication still requires the owner's explicit distribution approval.
