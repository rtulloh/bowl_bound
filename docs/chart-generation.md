# Chart generator

The chart generator is public source under `tools/chartgen/`, with fictional
tests under `tests/chartgen/`. It is a development tool run from a source
checkout. The installed game reads its ordinary YAML/CSV outputs through the
existing chart loader; it does not depend on the generator or download data.

Use Python **3.12** from the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,web,generator]'
.venv/bin/python -m tools.chartgen --help
```

DuckDB is an optional development dependency for Parquet input. CSV and the core
API acquisition command use the Python standard library. Source snapshots,
historical candidates and detailed receipts go in ignored `private-data/` paths.
The generator's source code and tests are published with the repository under
its code license. Source-data and generated-chart distribution are separately
reviewed; neither a successful command nor the code license grants those rights.

## Acquire and normalize source

For a fresh ESPN core-v2 snapshot, including postseason games assigned to the
requested season:

```sh
.venv/bin/python -m scripts.acquire_chart_source \
  --season 2002 --output private-data/source-2002 --workers 4
```

The destination must be new. This checks each game listed in the season's
regular/postseason inventories, saves exact responses and checksums, and writes
`normalized.json`, `teams.json`, `coverage.json` and `acquisition.json`. Missing
play feeds are recorded as gaps. A complete acquisition receipt means the listed
games were checked; it does not certify complete or accurate play-by-play.
Review coverage before selecting a cohort. Copy the desired source-ID/display-name
pairs into a separate `selected-teams.json`; do not mistake every team mentioned
as an opponent for a complete team-season.

The conservative core adapter preserves unknown values. In older feeds,
`statYardage` on a punt/kickoff return describes the return, not gross kick
distance. Missing gross distances stay unknown. Constant zero starting
`yardsToEndzone` values are discarded. When home-team identity is known, the
adapter checks the end-coordinate orientation before converting `yardLine` to a
start distance. An interception spot is reconstructed only when its return and
the next consecutive snap corroborate it, using the existing location policy.
Missing type labels for field goals/PATs can be classified from explicit source
text; source text and original response bytes remain available for review.

Blocked punts keep statistical punt credit in `yards` and physical movement from
scrimmage to initial recovery in `blocked_kick_yards`. The latter supplies the
`BK` chart suffix consumed by the engine. Narrative parsing requires an explicit
initial kick distance and named field destination with no separate recovery clause.
An unspecified destination or separate recovery needs a reviewed, source-bound
adjudication of the initial recovery spot. Statistical zeros, final spots after an advance, and ordinary punt
distances cannot substitute. Unknown source locations remain unknown. When a team
has observed blocks but no known locations, fitting explicitly pools known physical
locations from other blocked punts in the supplied league source. The team's block
rate stays team-specific. No ordinary-punt pool or invented zero supplies the
conditional location distribution; generation stops when that blocked-punt pool is
also unknown. Receipts identify team/league pooling and count known, unknown and
modeled location samples separately. Sparse pooled support still needs statistical
review. Normalized schema 7 stores this field and explicit onside-kickoff
evidence; schemas 1–6 remain readable with unknown physical movement, without
reinterpreting their statistical yardage. Explicitly labeled onside kicks
(provider `kickoff_onside` or narrative `onside`/`on-side` text) are excluded from
ordinary kickoff, kickoff-return, special-team sample and recovery-fit inputs;
non-positive ordinary kickoff distances are excluded as well. Other existing
released charts require separate review before regeneration; the bounded 2007
onside-kick repair is recorded in the [generated-team guide](generated-charts.md).

The version-4 core adapter also links return-fumble recoveries recorded as the
first event of the next drive. It checks the previous drive's unique final
punt/kickoff return or interception, period, returning team and matching end/start yard line.
Named returners (the named interceptor for interceptions) must match, with at
most 30 elapsed seconds. An unnamed punt
marked "no return" requires the same clock and position; muff versus fumble
after possession remains unknown. These disclosed associations do not establish
independent source accuracy. Conflicting evidence stays unresolved.

The linked fumble and explicit recovery facts accompany the original kick or
interception event into return-chart fitting. An interception-return fumble
belongs to the intercepting team and does not become a primary rushing/passing
fumble for the throwing team. The separate recovery row retains its source text and
flags, with `no_play=True` marking the duplicated fitting observation; provenance
names both event IDs and the linking policy. Original optional observations and
unknown gross/return distances stay intact. A return-fumble sample containing
only positives alongside unknowns fails rather than becoming a 100% rate. The
provider's signed return total is not a fumble spot: generation bounds the emitted
`F` location to `return-fumble-backward-bounded-v1`, which never places a return
fumble more than 13 yards behind the catch point. This prevents an inconsistent
net-return aggregate (two exist in the reviewed 2002/2007 games) from resolving a
spurious end-zone safety; the special-teams evidence records the policy name and
outlier count, and the loader rejects unmarked return fumbles beyond the bound.
Existing version-1 through version-3 normalized snapshots remain readable; re-normalize retained
raw games to apply the new classification, or use the experiment below, which
calls the same enrichment before fitting.

For a rush, completion or sack split at a drive boundary, the adapter requires
the same clock and named carrier, a known primary gain, and identical end/start
team, yard line, down and distance. The recovery's advance never substitutes for
the original play's gain. A unique final action and first recovery row must be
in adjacent numbered drives, with no penalty flagged. The original recovery
row and optional observations remain retained. These positive associations do
not establish that other plays were observed nonfumbles.

For older feeds with fumbles recorded separately from rushes, completions and
sacks, inspect candidate primary/recovery links before changing normalization:

```sh
.venv/bin/python -m scripts.audit_espn_fumbles \
  --plays private-data/source-2002/raw \
  --output private-data/source-2002/fumble-audit.json
```

`--plays` points to retained per-game core play-response JSON files (each with an
`items` list). In the acquisition command's `raw/` directory, the diagnostic
selects only `plays-*.json`. A standalone directory of per-game JSON responses
is also supported. The report binds source hashes,
links only unique drive/sequence predecessors with matching clock, period,
possession and carrier, and lists unresolved recoveries. It leaves source bytes
unchanged, establishes no negative observations and never qualifies a release.
The report requires a new file under `private-data/`.

Processed cfbfastR fumble flags are narrative-derived annotations. Their explicit
false values do not independently establish complete historical observation.
Applying a row-local text rule to a separate-row feed can miss fumbles on primary
plays; linking positive rows alone also supplies no valid negative denominator.
See the [2002 investigation](dev-notes/data066-generator-recovery.md#upstream-fumble-flag-investigation)
for the current evidence and source-accounting limitations.

To compare a disclosed historical attribution experiment against the same input:

```sh
.venv/bin/python -m scripts.experiment_espn_fumbles \
  --source private-data/source-2002/normalized.json \
  --plays private-data/source-2002/raw \
  --teams private-data/selected-teams.json \
  --output private-data/fumble-experiment --generate
```

This writes two fitting views: strict source links, then an additional modeled
link when the same explicitly named carrier, primary action/gain, possession and
period agree but the clocks disagree. It borrows no recovery advances or NFL
position/gain thresholds. Both views explicitly model ordinary primary rows as
negative narrative incidence, except ambiguous predecessors, which stay unknown.
This denominator assumption is separate from positive attribution and does not
establish observed nonfumbles. Unsupported recovery rows remain in the input and
ledger but are omitted from fitting. Per-game reasons and per-team primary
coverage accompany the generation result in `experiment.json`. Source hashes are
checked; normalized input and released chart pins remain unchanged. These are
unqualified experiments, including any retained source disagreements, and do not
authorize distribution.
Both views also apply the generator's shared cross-drive return links;
the report lists special-teams and interception-return links separately from
primary rush/pass/sack links.

The separate `--model-return-denominator` option evaluates narrative-incidence
negatives for ordinary punt, kickoff and interception returns with known return
gain. It is off by default. Source flags, raw responses and their observations
are preserved; the temporary fitting view marks these assumptions as authored
and reports their event IDs separately. Returns that may precede an unresolved
recovery stay unknown, including ambiguous terminal records. Missing ordering
protects returns in the recovery's period, or the whole game when its period is
unknown. Penalties, tries, no-play rows and missing return gains are excluded.

An interception is not assigned a non-fumble flag by the primary-play model;
return absence requires this separate option. A source-adjudicated standalone
rush/completion/sack with a known gain and positive fumble is retained for
fitting even if its recovery row has no preceding primary link. The association
ledger still reports that unresolved link; it does not erase the independent
source correction. Reports distinguish retained standalone primary rows from
omitted recovery rows. These choices remain experimental and require source,
denominator-bias and whole-cohort review before release acceptance.

Alternatively, normalize an existing ESPN-derived CSV/Parquet snapshot:

```sh
.venv/bin/python -m tools.chartgen normalize \
  --input private-data/source.parquet \
  --source-url https://example.org/the-actual-source-snapshot \
  --output private-data/normalized.json
```

Use the actual source URL. The normalizer checks required fields and writes a
versioned, checksummed evidence file. Never substitute zeros or inferred designed
calls for missing observations.

## Generate a candidate

Supported execution seasons for this recovered play-by-play pipeline are 2002
and 2007. Pre-PBP cohorts such as 1972 and 1984 use the shared
[pre-PBP workflow](pre-pbp-charts.md) instead:

```sh
.venv/bin/python -m tools.chartgen generate \
  --source private-data/source-2002/normalized.json \
  --teams private-data/selected-teams.json --season 2002 \
  --output private-data/candidate-2002 --seed 1
```

`selected-teams.json` is a JSON object mapping stable source IDs to unique display
names. Output requires a new directory, so an earlier candidate is preserved.
The command freezes supplied evidence, generates the corrected tactical baseline,
applies the recovered budget allocator and standard exporter, finalizes conditional
depths, and checks the final files with the release budget/contrast checks and
ordinary loader. Baselines, exact file pins and detailed receipts are retained.
An allocation or evidence failure returns a nonzero exit code and a failure
receipt; a partial cohort cannot be reported complete.

The Python API `tools.chartgen.release_pipeline.generate_release_cohort` accepts
optional keyword arguments `profile=CalibrationProfile(...)` and
`defensive_profile=DefensiveProfile(...)` from `tools.chartgen.generate`.
Both default to neutral settings and are recorded in every team's baseline
generation receipt. For a controlled cohort experiment, set one bounded field
(such as `run_yards_scale`) for all selected teams, preserve the original output,
and regenerate into a new private directory. Passing source targets and event
rates remain independently fitted; the shared breakaway column can change how
passing gains are encoded when its rushing tail changes. Check actual passing
results as well as rushing in paired game panels.

Choose settings on fixed training fixtures/seeds, freeze that choice, then
compare the original and selected charts on unused simulation seeds with the
same engine, coaching policy and source targets. Report exposure, uncertainty,
per-team errors and other metrics. Unused simulation seeds do not constitute
held-out historical source data. A fitted profile does not grant source
qualification, historical-fit certification or publication approval.

The original 2007 model identity remains immutable:
`authored-bb-budget-aware-v1` / `bb-chartgen-budget-alpha-v1`, SHA-256
`a46aaf838a718e012a2ce90a4438e6de475a0d810f18ab7e92d87148603a9e5f`.
Its original contract explicitly limits execution scope to the published 2007
cohort. The 2002/2007 execution wrapper therefore has a distinct identity,
`authored-bb-cohort-v1` / `bb-chartgen-cohort-v1`, SHA-256
`73fe046d460fe946ece2ea7ccf766320f0119fa5e61ece50e427ce6b84622e55`.
It records the original algorithm as its parent and does not claim a new
historical fit or reuse the old cohort's approval.

### Field-goal encoding policy

The generator no longer lets an unreachable distance row keep the initializer
`0`. A field-goal row is either a positive numeric range justified by the
observed/local-distance curve or explicit `NG`. Zero is rejected by the CSV
loader and by the generated-chart audit.

Every field-goal column reserves one physical row of mass for `BK` and one for
`F`, encoded at `-7` so the existing recovery resolver gets a realistic spot.
The floor is owner-directed gameplay, not source evidence, and does not claim a
measured block or fumble rate. When PBP records the family, the observed rate
becomes exact 1/216 dice mass; the generator adds rows only while represented
mass is below that request and prefers light dice rows. The receipt records
both the source evidence and the requested/represented mass and error. Existing
source penalty or mishap rows are not traded away to satisfy the floor.

`tools/chartgen/repair_field_goals.py` applies the same contract to cohorts whose
normalized source is unavailable locally. It is a transparent structural
migration, not a fresh calibration: it preserves numeric ranges and all other
cells and marks owner-floor rows with explicit virtual provenance.

### Onside-kick exclusion policy

An explicit onside kick is a separate Bowl Bound procedure (fixed 12-yard travel
with recovery on a roll of 13–20), not an ordinary kickoff chart result. The ESPN
adapter reads the provider's `kickoff_onside` field and also detects explicit
`onside`/`on-side` narrative text. Onside kickoffs with no return, with a return
or with out-of-bounds handling never enter ordinary kickoff or kickoff-return
aggregates, special-team samples or recovery-fit inputs. The generator also
excludes non-positive ordinary kickoff distances so a missing/zero statistical
fallback cannot become a zero-yard kickoff cell.

`tools/chartgen/repair_onside_kickoffs.py` is the bounded migration for the pinned
2007 cohort. It replaces only non-positive `Kickoff` cells with clean-sample
ordinary kickoff values, preserves every other chart cell, writes
`[onside-kickoff-excluded-v1]` virtual provenance, and refreshes only the affected
`special.csv`, provenance and manifest pins. The catalog audit rejects any
non-positive numeric `Kickoff` row in a pinned generated chart.

### Option SOP/BLP encoding policy

The generator preserves every source-supported Option-to-Sprint-Out (`SOP`) and
Option-to-Boot-leg (`BLP`) result already present in Play 5. When source
evidence leaves either branch absent, `tools/chartgen/option_floor.py` adds one
low-mass branch cell so every generated Option column can reach both legal
Bowl Bound branches. This is an owner-directed gameplay floor, not a measured
historical rate.

The floor selects only ordinary `YARDS` or `NO_CHANGE` Option rows, preferring
the lightest exact dice faces. It never replaces an existing penalty, fumble or
other special result. Source-supported branches and any additional
source-supported cells above the minimum are retained. Generation records the
policy, source counts, changed rows and represented mass in the `option_floor`
receipt, and `mechanics.option_SOP_BLP` reflects reachable chart cells rather
than a receipt-only rate.

`tools/chartgen/repair_option_branches.py` applies the same contract to pinned
cohorts whose normalized source is unavailable locally. It rewrites only Play 5
cells and provenance, refreshes manifest pins and is idempotent. The catalog
audit rejects any generated Option column missing either branch. The migrated
2002/2007 rows and unchanged 1972/sample/defense cells are recorded in
[the generated-team guide](generated-charts.md#option-sopblp-floor).

Successful generation is followed by independent source/coverage, statistical,
game-panel and distribution review. The candidate receipt explicitly leaves
historical fit unverified and publication unauthorized. Follow the
[generated-chart audit workflow](generated-chart-audits.md) before changing any
release chart pins. Private PDF-imported Ohio State/Miami charts remain excluded.

## Mandatory calibration and acceptance

For copyable setup, generation, paired-panel, frozen-selection and reproduction
commands, follow the [human-run calibration recipe](chart-calibration.md).

Calibration is part of chart-generation work, including a new or regenerated
cohort and changes to normalization, fitting, allocation, profiles or the
simulation context used to qualify it. Plan and perform it in the same work;
do not wait for a separate owner request. A successful exporter, ordinary load
or structural audit does not establish statistical precision.

A **bounded chart fix** is not regeneration or recalibration. When the change
touches only a few named teams or cells (for example a targeted repair that
preserves every other chart and proves the exact diff scope), do not rerun the
full-cohort qualification: run the catalog-only audit plus targeted
loader/generator tests, and update only the touched teams' audit expectations.
Full calibration and the full qualification audit apply when the cohort, source
normalization, fitting, allocation, profiles or simulation context change, or
when many charts are regenerated. See
[release-audit scope](generated-chart-audits.md#release-audit-scope).

The following steps apply to regeneration and recalibration:

1. Freeze the source and its coverage/unknown-value policies, generator and engine
   identities, coaching configuration, cohort, fixture panel and seed families.
   Declare the metrics, denominators, tolerances, sample size, finite experiment
   and timebox before tuning. Keep independent historical observations separate
   from authored priors and model assumptions.
2. Measure the neutral/current baseline. Review pooled and individual-team
   non-sack rushing yards/attempt, passing efficiency, completions, sacks,
   turnovers, special teams and other affected metrics. Reconcile accounting,
   scoring, pace and play selection before attributing residuals to coefficients.
3. Make one justified change at a time and regenerate the complete selected
   cohort into a new private directory. Preserve every candidate, failed result
   and exact profile. Do not tune away an engine/coaching defect, change source
   facts or acceptance bounds, select favorable teams/seeds, or transfer an old
   cohort's exception. A neutral profile can be the valid selected setting.
4. Freeze the selected profile before evaluating unused simulation seeds. Compare
   baseline and candidate on matched fixtures under the same runtime and coaching
   policy; report exposure, variation, team-level errors and regressions outside
   the tuned metric. Stop when the declared acceptance is met. If the bounded
   experiment does not qualify a setting, retain the failed bounds and report
   the cohort as unqualified rather than silently extending the search.
5. Independently reproduce the exact selected files. Complete the source and
   chart audits, real-engine game-panel reconciliation, scoring/clock/statistics,
   structured traces, replay and legal-coaching checks, plus the applicable full
   regression and packaging checks. A pilot or favorable pooled average cannot
   replace these checks or conceal individual-team misses.
6. Record the exact commands, source/code/chart hashes, full profiles, sample and
   seed policy, baseline/candidate measurements, uncertainty and all remaining
   limits in the ticket and milestone notes, with a public-safe summary. Keep raw
   historical sources, per-play evidence and detailed audits private. Calibration
   does not grant source rights or distribution permission. Unused simulation
   seeds are not held-out historical data; historical fit stays UNVERIFIED unless
   its separate evidence establishes otherwise. Changed source, profiles or
   runtime context invalidate the affected prior qualification.

For the selected 2002 example, see the
[measured results and limitations](generated-charts.md#generated-2002-cohort).
Its shared 1.15 rushing setting is cohort-specific evidence, not a default for
future seasons. Documentation-only edits do not require a fresh numerical run
and must not claim one.

For the aggregate 1984 cohort, see the
[1984 limits](generated-charts.md#generated-1984-big-eight-cohort) and the
[pre-PBP workflow](pre-pbp-charts.md).

## Validation and research tools

```sh
.venv/bin/python -m pytest tests/chartgen -q
.venv/bin/python -m scripts.audit_generated_charts \
  --report private-data/current-release-audit.json
```

The recovered research modules also retain deterministic cohort preparation,
simulation, refinement and source-evidence checks. Their research runner is
`tools/chartgen/research_runner.py`, separate from the application's maintained
local-season runner. Research receipts bind the current engine source inventory,
loaded definitions and an explicit coaching configuration. Changing that context
requires review and a new contract, rather than bypassing the compatibility
check or reusing old simulation evidence.
