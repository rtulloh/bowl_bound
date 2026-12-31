# Issue #379: pre-PBP defensive archetype expression prototype

Date: 2026-12-29. Branch: `issue-379-pre-pbp-charts`.

## Scope

Prototype for the owner's request to make pre-PBP (1972/1984) defensive charts
show recognizable team strengths and weaknesses instead of mostly `0`, `N` and
`-N` cells. The initial prototype used the 1984 Big Eight pack while 1972
remained byte-identical. The owner later approved the 1984 cohort and the 1972
defense-expression rollout for v1.1.4 publication; see Publication closure.

## Design

- `tools/chartgen/pre_pbp_aggregate.py` derives continuous pass, run, takeaway
  and overall defensive strength scores from opponent aggregates against named
  priors, plus a reporting archetype (`leaky`, `pass_liability`,
  `run_liability`, `opportunistic`, `stout`, `coverage`, `run_stuffing`,
  `takeaway`, `balanced`).
- `_plan_defense_expression` uses the continuous scores, not the label:
  coverage (`BLACK`), interceptions (`INT 0`), sack/scramble tokens,
  breakaways and fumbles scale with strength; weak pass defenses gain positive
  completion responses `(N)` on deep rows; strong run defenses gain `(-1)`/
  `(-2)` run-loss cells.
- `_centered_column_offsets` draws deterministic per-formation/play offsets
  centered to zero separately for rush and pass, so the team mean strength is
  preserved while columns gain PBP-like weak spots and strengths.
  `_spread_defense_rows` fans each column's dice rows around the column mean
  using defensive row probabilities, with a wider fan on rows 4-5. Defaults:
  `column_spread=1.6`, `column_spread_clip=3.4`,
  `column_adjustment_limit=6.0`, `row_spread=0.85`,
  `row_big_play_spread=1.9`, `row_value_limit=8`.
- `tools/chartgen/pre_pbp.py` records `defense_style` and
  `defense_expression` (strength scores, archetype, counts and spread summary)
  in each generation receipt.
- Pack knobs live under `generation.aggregate_priors.defense` and
  `generation.aggregate_policy` in `tools/chartgen/sources/1984-source-pack.json`.

1984 archetypes: Colorado `leaky`; Iowa State `pass_liability`; Kansas,
Kansas State and Missouri `balanced`; Nebraska and Oklahoma State
`opportunistic`; Oklahoma `run_stuffing`.

## Calibration comparison

Commands:

```sh
.venv/bin/python -m scripts.pre_pbp_charts generate \
  --pack tools/chartgen/sources/1984-source-pack.json --write
.venv/bin/python -m scripts.pre_pbp_charts audit \
  --pack tools/chartgen/sources/1984-source-pack.json
.venv/bin/python -m scripts.pre_pbp_charts calibrate \
  --pack tools/chartgen/sources/1984-source-pack.json \
  --output private-data/pre-pbp-calibration/1984 \
  --report release/calibration/1984-big-eight.json
```

Both panels pass the declared thresholds (Spearman 0.70 win%, 0.80 PF/PA).

| Panel | Metric | Baseline | Archetype | Archetype + spread |
| --- | --- | --- | --- | --- |
| Training (448 games) | Spearman PA / PF / win% | 1.000 / 0.905 / 0.873 | 0.929 / 0.905 / 0.946 | 0.952 / 0.905 / 0.909 |
| Training | MAE PA / PF | 3.13 / 4.15 | 4.00 / 4.66 | 4.04 / 4.43 |
| Validation (224 games) | Spearman PA / PF / win% | 0.929 / 0.952 / 0.946 | 0.976 / 0.952 / 0.873 | 0.922 / 0.905 / 0.909 |
| Validation | MAE PA / PF | 4.62 / 5.29 | 4.01 / 4.51 | 3.88 / 4.45 |

The spread candidate keeps pooled MAE slightly better than the archetype-only
candidate and tracks actual overall win percentages with Spearman 0.952 in
both panels. Projected records from the training panel: Nebraska 10.9-1.1
(actual 10-2), Oklahoma State 10.2-1.8 (10-2), Oklahoma 8.8-3.2 (9-2-1),
Missouri 5.0-6.0 (3-7-1), Kansas 4.8-6.2 (5-6), Kansas State 3.5-7.5 (3-7-1),
Iowa State 2.8-8.2 (2-7-2) and Colorado 0.6-10.4 (1-10).

Defensive residuals (training/validation): Nebraska PA +3.9/+3.9, Oklahoma
+2.5/+2.7, Oklahoma State +1.0/+1.2, Iowa State +4.3/+4.9, Kansas +2.9/+2.2,
Kansas State +3.9/+5.2, Missouri +2.2/+1.2, Colorado +11.5/+9.8. Weak teams
still slightly over-concede in the balanced schedule; Colorado is the largest
outlier and is also projected slightly below its actual 1-10 record.

## Chart shape after spread

The correction to an earlier parsing error (the `Sub` column had been counted)
gives the 2007 benchmark as negative 39-173 (median 87.5), positive 18-165
(median 85), blanks 0-79 (median 61) and `BLACK` 1-34 (median 7).

| Cohort | Negative | Positive | Blank |
| --- | --- | --- | --- |
| 2007 (118 teams) | 39-173 | 18-165 | 0-79 |
| Archetype-only Nebraska | 237 | 0 | 2 |
| Archetype-only Colorado | 0 | 230 | 11 |
| Spread Nebraska | 193 | 16 | 30 |
| Spread Oklahoma | 190 | 39 | 22 |
| Spread Oklahoma State | 165 | 31 | 44 |
| Spread Colorado | 28 | 183 | 30 |
| Spread Iowa State | 103 | 98 | 52 |
| Spread Kansas | 73 | 138 | 47 |
| Spread Kansas State | 63 | 155 | 35 |
| Spread Missouri | 65 | 135 | 52 |

Across-column means for the spread candidate span roughly -6.3..+1.3
(Nebraska) and -2.0..+4.7 (Colorado), close to the 2007 benchmark range
(-5.5..+1 for Ohio State). Mean drift from disabling spread is under 0.12
yards per team. Repetition dropped as well: the dominant rows 1-3 numeric
pattern occurs at most 5 times per 1984 chart, versus 10-16 times in 2007
charts, and each 1984 chart has 18-21 distinct column means.

## Tiered PBP-style response blocks

The first spread candidate had only 36 parenthesized cells across the 1984
cohort (28 pass `(N)` and 8 run losses), so weak pass defenses still had sparse
coverage signals. The second prototype maps continuous pass strength to full
deep-row `(N)` blocks using pack knobs only (no season branches):

- `pass_strength <= -0.25`: rows 4 and 5 (48 cells; Colorado `-0.322`).
- `-0.25 < pass_strength <= -0.14`: row 4 (24 cells; Iowa State `-0.161`).
- `-0.14 < pass_strength < -0.10`: row 5 (24 cells; Missouri `-0.138`).
- `pass_strength >= -0.10`: no response block (Kansas, Kansas State,
  Nebraska, Oklahoma, Oklahoma State).

Selected response rows are reserved across all formations and pass plays
before other pass specials are allocated. Remaining pass specials prefer rows
5/4 through `defense_special_rows` and spill through
`defense_pass_spill_rows` (`3, 2, 1`) when a response block consumes those
rows. Each tier declares its own `value_bands`: a rows 4-5 block uses 6-12 on
row 4 and 16-22 on row 5, while a standalone row-4 or row-5 block uses the
short 6-12 band. Values scale by completion yards against
`response_completion_yards_reference` (`14.0`), add per-play
`response_column_offsets` (Screen `-1.5`, Sprint Out `-0.5`, Boot-leg `+0.5`,
Drop Back `+1.5`) and deterministic per-formation/play `response_jitter`
(`0.75`), and clamp to `response_floor`/`response_ceiling` (`4`/`28`). Run-loss
responses and the 1972 reviewed profile are unchanged.

The regenerated 1984 cohort contains 96 pass `(N)` cells (4.44% of pass
cells) plus the existing 8 run-loss cells (104 total parenthesized cells,
4.81%), with 3 of 8 teams showing a visible pass block: Colorado rows 4-5,
Iowa State row 4, Missouri row 5. Generated row-4 response values span 7-11,
Colorado's row-5 values span 16-20, and Missouri's standalone row-5 values
span 8-12, preserving the short/long PBP-shaped split and strength ordering
while keeping all other pass specials and run outcomes intact.

A chart-shape audit against the 2007 benchmark found standalone row-5 teams
use short values (5-13), not the long band; Missouri previously received
19-22 despite being less weak than Colorado, which inverted the intended
severity. Tiers now own their bands and standalone row-5 tiers use the short
band. Regression: `test_pass_response_bands_depend_on_selected_row_set`.

### Calibration after tiering

Both declared panels pass (Spearman floors 0.70 win%, 0.80 PF/PA):

| Panel | Metric | Previous spread | Tiered `(N)` blocks |
| --- | --- | --- | --- |
| Training (448 games) | Spearman PA / PF / win% | 0.952 / 0.905 / 0.909 | 0.905 / 0.952 / 0.909 |
| Training | MAE PA / PF | 4.04 / 4.43 | 3.80 / 4.70 |
| Validation (224 games) | Spearman PA / PF / win% | 0.922 / 0.905 / 0.909 | 0.929 / 0.905 / 0.909 |
| Validation | MAE PA / PF | 3.88 / 4.45 | 3.49 / 4.55 |

Training projected records: Colorado 0.8-11.1-0.1 (actual 1-10-0), Iowa State
2.7-9.1-0.2 (2-7-2), Kansas 5.0-6.8-0.2 (5-6-0), Kansas State 3.3-8.4-0.3
(3-7-1), Missouri 5.8-5.9-0.3 (3-7-1), Nebraska 10.8-1.0-0.2 (10-2-0),
Oklahoma 8.7-3.2-0.1 (9-2-1) and Oklahoma State 10.1-1.7-0.2 (10-2-0).
Colorado remains the largest defensive residual (`+7.8` PA training,
`+8.3` validation); the tiered response block improves PA MAE and keeps both
panels above the declared strength thresholds, while PF ordering remains
above the 0.80 floor.

## Long-pass prevent and stop floor

Review of the regenerated 1984 charts found formation E (`Pass prevent
(long)`) did not prevent long passes: K-State Boot-leg was `3,2,2,3,1` with no
defensive stop, and Drop Back had only one. D therefore looked like the better
pass defense despite its short-pass label. Missouri and Oklahoma had a similar
row-5 inversion, while Nebraska was already consistently strong. The expression
had only family-level formation offsets, so every formation shared the same
Screen-to-Drop-Back slope.

Two season-agnostic knobs address this without changing 1972:

- `formation_family_offsets.<formation>.plays` overrides the family offset for
  a play number. The 1984 pack sets E Screen/Sprint Out to `+0.6`/`+0.4` and
  Boot-leg/Drop Back to `-2.4`/`-2.8`, keeping family offsets `rush=-0.4` and
  `pass=+0.4`. Before the floor, K-State E Boot-leg is `.,-1,-1,1,-2` and Drop
  Back `-4,-3,-4,-3,-3`, versus Screen `2,4,4,4,8`; E is leaky on short passes
  and a real long-pass prevent. After the floor, Boot-leg is
  `.,-1,-1,1,BLACK`, Drop Back `-4,-3,-4,BLACK,-3`, and Screen
  `2,4,4,4,BLACK`. The same slope applies cohort-wide (for example Oklahoma E
  Boot-leg `-6,-5,-6,BLACK,-3` and Nebraska E Drop Back
  `-6,-6,-5,-5,BLACK`).
- `defense_required_stop_per_play` defaults to `false` and is enabled in the
  1984 pack. After chart expression, every formation/play column is checked
  for a defensive priority stop: `BLACK`, `QT`, `INT*`, a fumble `F` (bare or
  with signed distance) or a parenthesized/bracketed negative `(-N)`/`[-N]`.
  Plain `-N` is additive in the Priority Chart and is not a stop. If none
  exists, the floor injects `BLACK` for pass or the first configured run-loss
  token (`(-1)`) for rush. Placement deterministically alternates low-probability
  rows 5 and 4, falls back through 3, 2, 1, skips existing overrides, and raises
  if no unoverridden row remains. The 1984 cohort injects 29
  (Nebraska/Oklahoma State) to 48 (Colorado/Iowa State) cells, 44 for K-State,
  so every formation/play column has a non-zero priority stop chance without
  overwriting response blocks or specials. Receipts record `stop_floor` and
  increment `BLACK`/`run_loss` counts.

The five failing-first regressions are
`test_formation_play_offsets_override_pass_family_offset`,
`test_1984_formations_always_have_a_defensive_stop_per_play`,
`test_kansas_state_e_prevents_long_passes`,
`test_defense_stop_tokens_match_priority_chart_semantics` and
`test_stop_floor_rejects_columns_with_no_available_row`. The response-allocation
and run-strength tests now disable the floor so they continue to isolate their
original behavior. Focused run: `test_pre_pbp.py` passed all 86 tests.

### Calibration after E offsets and stop floor

The prior tiered-response report was preserved locally under ignored
`private-data/pre-pbp-calibration/1984-history/` before rerunning the declared
commands. The first stop-floor candidate used plain `-1` for rush stops; an
independent side review found that plain `-N` is additive rather than a
Priority Chart stop, so that failed intermediate was preserved as
`first-stop-floor-additive-negatives.json` and replaced with `(-1)`. Both final
panels pass every declared threshold (Spearman floors 0.70 win%, 0.80 PF/PA).
Seeds are the pack-declared training seeds `20311051`-`20311058` (8 seeds, 448
games) and validation seeds `20311061`-`20311064` (4 seeds, 224 games), 14
games per team.

| Panel | Metric | Tiered `(N)` blocks | Additive-negative floor | Priority stops |
| --- | --- | --- | --- | --- |
| Training (448 games) | Spearman PA / PF / win% | 0.905 / 0.952 / 0.909 | 0.905 / 0.905 / 0.909 | 0.905 / 0.905 / 0.909 |
| Training | MAE PA / PF | 3.80 / 4.70 | 1.93 / 3.15 | 1.62 / 2.81 |
| Validation (224 games) | Spearman PA / PF / win% | 0.929 / 0.905 / 0.909 | 0.905 / 0.929 / 0.982 | 0.905 / 0.929 / 0.909 |
| Validation | MAE PA / PF | 3.49 / 4.55 | 2.62 / 3.06 | 1.66 / 3.01 |

PA MAE improves by 2.18 training and 1.83 validation versus the tiered block,
and another 0.31/0.96 versus the failed additive-negative intermediate. PF
training Spearman drops from 0.952 to 0.905 but remains above the 0.80 floor.
Largest PA residuals are Iowa State `+3.22`, Nebraska `+3.22`, Kansas State
`+1.29` and Colorado `+1.03` training, and Iowa State `+3.83`, Nebraska
`+3.53` and Oklahoma State `+2.20` validation. PF residuals are Oklahoma State
`+5.11`/`+5.00`, Oklahoma `+2.99`/`+1.05`, Nebraska `+2.41`/`+2.74` and
Colorado `-4.14`/`-2.64` (training/validation). Twelve-game-equivalent training
projections: Colorado 1.2-10.8-0.0 (actual 1-10-0), Iowa State 2.6-9.4-0.0
(2-7-2), Kansas 5.5-6.3-0.2 (5-6-0), Kansas State 3.3-8.7-0.0 (3-7-1),
Missouri 5.4-6.3-0.3 (3-7-1), Nebraska 10.3-1.6-0.1 (10-2-0), Oklahoma
8.8-3.0-0.2 (9-2-1) and Oklahoma State 10.6-1.4-0.0 (10-2-0).

The public report is `release/calibration/1984-big-eight.json`; at this
prototype stage its source identity bound pack `84698bfd`, catalog `8563829e`
and aggregate code `b73b464c` (later regenerated; see Publication closure).
The balanced generated schedule measures relative strength and scoring shape,
not exact historical schedule fit; unused validation seeds are not held-out
historical data. At this initial stage the 1972 reviewed profile remained
byte-identical and did not enable the stop floor or play overrides.

## Independent review

`codex --profile review-kimi review --uncommitted` returned one P2 finding:
`scripts/audit_1972_charts.py` did not validate that the supplied root was the
`1972` season directory, so a path such as `seasons/2007` silently audited the
sibling `1972` directory. Fixed by validating the root basename (matching
`tools/chartgen/rebuild_1972.py`) and added the failing-first regression
`test_audit_rejects_a_root_that_is_not_the_1972_season`. Focused validation
after the fix: 75 tests passed across `test_pre_pbp`, `test_pre_pbp_replay`,
`test_rebuild_1972`, `test_audit_1972` and `test_calibrate_1972`; 1972 byte
parity remains intact. The cumulative `tests/chartgen` suite also passed
(1,305 tests) and `tests/test_release_player_docs.py` passed with the doc
updates.

A follow-up `review-kimi` pass returned two P2 findings, both fixed with
failing-first regressions:

1. `_load_input_payloads` accepted absolute or `..`-escaping `inputs` paths,
   allowing a source pack to read JSON outside `repository_root`. Absolute
   paths are now rejected and resolved paths must remain beneath the resolved
   repository root; symlink rejection is unchanged. Regression:
   `test_source_pack_rejects_input_paths_outside_the_repository_root`.
2. Aggregate PAT provenance used the section `pat_tier` even when a team had
   no measured `special.pat` record, so modeled-era-prior misses were labeled
   as declared evidence. Aggregate PAT provenance now combines the section
   prefix with the actual PAT evidence tier (for example
   `pre-pbp-1984-pat-measured-season-aggregate` or
   `pre-pbp-1984-pat-modeled-era-prior`). Regression:
   `test_aggregate_pat_provenance_tracks_actual_evidence_tier`.

The reviewed-profile `1972` path intentionally keeps its frozen `sparse-pat`
label so the pinned 1972 charts and provenance remain byte-for-byte
unchanged; its provenance label is not an evidence-tier claim. Focused
validation after both fixes: 81 tests passed (including 1972 byte parity),
the 1984 structural audit passed, and ruff lint/format are clean.

A second `review-kimi` pass returned three P2 findings, all fixed with
failing-first regressions:

1. Calibration reports identified only the pack JSON, so changing external
   `inputs` or chart/provenance bytes could leave the report identity unchanged.
   `source_identity` now also records resolved input payload digests, the
   loaded chart/provenance `catalog_sha256` and hashed engine/pipeline code.
   Regression: `test_calibration_identity_binds_pack_inputs_catalog_and_code`.
2. Calibration accepted duplicate seeds within one panel, which would replay
   the same schedule while inflating declared games. Pack validation and CLI
   overrides now reject duplicate training or validation seeds. Regressions:
   `test_source_pack_rejects_duplicate_calibration_seeds` and
   `test_calibration_rejects_duplicate_seed_overrides`.
3. The aggregate recovery range rejected `last_row=39` and stopped the
   probabilistic path at row 38 even though `TeamChart` permits roll 39. The
   recovery range now includes row 39; the 1984 cohort (probability 0.45) is
   unchanged. Regression: `test_recovery_range_can_include_roll_39`.

Focused validation after the second review fixes: 87 tests passed across
`test_pre_pbp`, `test_pre_pbp_replay`, `test_rebuild_1972`,
`test_audit_1972` and `test_calibrate_1972`; the 1984 structural audit passed;
ruff lint/format are clean.

A third `review-kimi` pass returned one P2 finding: a single-team source pack
could pass calibration with an empty `correlations` object because the
`len(present) >= 2` guard skipped every declared Spearman gate. Unavailable
strength correlations are now recorded as a calibration failure. Regression:
`test_compare_standings_fails_when_strength_correlations_are_unavailable`.

A fourth `review-kimi` pass returned two P2 findings, both addressed:

1. `rebuild_1972.rebuild` passed the main checkout repository root to
   `generate_pack`, so `--root <staged>/seasons/1972 --update-manifest` could
   overwrite the main `release/manifest.json` instead of the manifest beside
   the selected root. The manifest root is now derived from the selected
   `1972` root while pack inputs still load from the main checkout. Regression:
   `test_rebuild_updates_manifest_beside_custom_root`.
2. The checked-in 1984 calibration report predated the single-team
   Spearman-unavailable fix, so its recorded `pre_pbp.py` hash was stale.
   Regenerated the report after the final code changes; its `source_identity`
   now matches the current engine/pipeline files and the local 1984 catalog.

A fifth `review-kimi` pass returned two P2 findings, both fixed with
failing-first regressions:

1. `_validate_teams` accepted distinct team names that canonicalize to the same
   slug (for example `A B` and `A-B`), so generation could silently overwrite
   one team's files. Duplicate canonical slugs are now rejected before
   generation. Regression: `test_source_pack_rejects_colliding_team_slugs`.
2. The `defense` prior block declared `sack_rate`, `scramble_rate`,
   `breakaway_rate`, `fumble_rate` and `touchdown_rate` without reading them.
   They now scale the corresponding special-cell counts (`QT`, `QR`, `(B)`,
   `F`, `(TD)`) relative to their documented defaults. The 1984 pack uses the
   defaults, so its chart bytes are unchanged. Regression:
   `test_defense_rate_priors_drive_special_expression`.

A sixth `review-kimi` pass returned one P1 and three P2 findings, all fixed
with failing-first regressions:

1. (P1) The aggregate recovery range accepted `last_row=39` / probability 1.0
   (`range(10, 40)`), but `bowl_bound.team_csv.team_from_files` rejected a
   recovered maximum of 39 even though `TeamChart` and the engine permit it.
   The CSV loader now accepts `max(rec) <= 39`, matching the model; the
   runtime contract hash for `bowl_bound/team_csv.py` and its reviewed contract
   digest were updated. Regression:
   `test_full_recovery_range_round_trips_through_generated_chart_loader`.
2. (P2) Pass and run defensive plans share the `(B)` token, so the run count
   overwrote the pass count in `defense_expression.counts`. Counts now
   accumulate across families so the receipt matches chart cells. Regression:
   `test_defense_expression_counts_report_total_breakaways`.
3. (P2) Calibration `source_identity.code` omitted `tools/chartgen/generate.py`,
   which supplies dice weights and row allocation. Code identity now hashes all
   `bowl_bound/*.py` and `tools/chartgen/*.py` modules plus
   `scripts/run_local_season.py`.
4. (P2) The calibration catalog digest covered only `*.csv`, omitting each
   selected team's `team.yaml` metadata. The digest now includes `team.yaml`.
   Regression: `test_catalog_digest_includes_team_metadata`.

Focused validation after the sixth review fixes: 104 tests passed across
`test_pre_pbp`, `test_pre_pbp_replay`, `test_rebuild_1972`,
`test_audit_1972`, `test_calibrate_1972` and `test_release_player_docs`; 26
`test_current_runtime` tests passed; 1984 chart bytes remained unchanged; the
1984 structural audit passed; ruff lint/format are clean.

A seventh `review-kimi` pass returned two conditional P2 findings, both fixed
with failing-first regressions:

1. `generate_pack` could write charts under an arbitrary external
   `seasons_root` while `update_manifest=True` updated the selected repository
   root's `release/manifest.json` with pins for absent `seasons/...` files.
   Manifest updates now require the resolved `seasons_root` to equal the
   `seasons` directory beside the manifest repository. Regression:
   `test_release_manifest_update_rejects_seasons_root_outside_manifest_repository`.
2. `_run_panel` raised on a failed or unverified game before writing its game
   log, so `run_games` kept only a generic failure and discarded engine
   diagnostics. The panel now persists every game log before raising on
   save/replay verification failures while retaining the existing error
   messages. Regression:
   `test_calibration_panel_persists_failed_game_log_before_raising`.
3. `_run_panel` named run directories with a six-digit timestamp modulo and
   `exist_ok=False`, so rerunning calibration into an existing output root
   could fail with `FileExistsError`. Colliding names now get a numeric suffix.
   Regression:
   `test_calibration_panel_reuses_output_root_without_directory_collision`.

Focused validation after the seventh review fixes: 107 tests passed across
`test_pre_pbp`, `test_pre_pbp_replay`, `test_rebuild_1972`,
`test_audit_1972`, `test_calibrate_1972` and `test_release_player_docs`; ruff
lint/format are clean. The 1984 calibration report was regenerated after the
final code changes.

An eighth `review-kimi` pass found no actionable defects. It independently
verified that 1972 release pins regenerate byte-for-byte, both cohorts
round-trip through the chart loader, focused checks and ruff pass, and the
calibration identity matches current inputs and code. Its stated residual gap
was that the read-only review sandbox could not run full pytest; that gap is
covered by the focused and cumulative runs recorded here.

Cumulative validation after the seventh review fixes: `pytest tests/chartgen
tests/test_browser_bundle.py tests/test_release_player_docs.py` passed all
1,346 tests; `pytest tests/chartgen/test_current_runtime.py` passed all 26
tests; the 1984 calibration report passes (448 training, 224 validation games)
with zero code-identity mismatches; the 1984 structural audit passes; 1972
release pins regenerate byte-for-byte; and no 1984 pins entered
`release/manifest.json` before publication approval.

### Tiered response review

`codex --profile review-kimi review --uncommitted` returned one P1 after the
tiered prototype: the checked-in calibration report still carried the
pre-tier pack/code/catalog identities. The full training and validation panels
were rerun against the final standalone-row-5 band correction; the report now
records pack `3f02db4a`, catalog `9ec5c493` and aggregate code `eb74337c`.
A follow-up `review-kimi` pass found no actionable defects. Its read-only
sandbox could not create temporary directories for its pytest invocation; the
same focused and cumulative tests are run directly in this workspace.

Cumulative validation for the tiered response candidate: `pytest tests/chartgen
tests/test_browser_bundle.py tests/test_release_player_docs.py` passed all
1,350 tests (including 1972 byte parity); `pytest
tests/chartgen/test_current_runtime.py` passed all 26 tests; ruff lint/format
are clean; the 1984 structural audit passes; and the final calibration report
passes both panels with matching pack, code and catalog identities.

### Stop-floor review

A read-only side review of the stop-floor implementation found three defects,
all fixed with failing-first regressions before the final review:

1. (P1) Plain `-1` was treated as a defensive stop, but plain `-N` is additive
   in the Priority Chart. The floor now injects and recognizes only true stops
   (`BLACK`, `QT`, `INT*`, fumble `F`, parenthesized/bracketed negative values);
   the failed additive-negative candidate is preserved locally in
   `private-data/pre-pbp-calibration/1984-history/`.
2. (P2) The fallback could overwrite existing response/special overrides and
   left stale summary counts. It now raises when no unoverridden row remains
   and increments `BLACK`/`run_loss` counts for injected cells.
3. (P3) Signed and no-space fumble tokens (`F-2`, `F+0`, `F-DS`) were missed by
   stop detection. All documented zero-space fumble forms are now recognized.

The final `codex --profile review-kimi review --uncommitted` pass on the E
offsets, stop floor and tiered response candidate returned no actionable
defects. It independently verified the 86 focused tests and the updated
calibration identities. Final cumulative validation passed all 1,355 tests in
`tests/chartgen`, `tests/test_browser_bundle.py` and
`tests/test_release_player_docs.py`; `tests/chartgen/test_current_runtime.py`
passed all 26 tests; ruff check/format are clean; the 1984 structural audit
passes; all 40 `seasons/1972` release manifest pins regenerate byte-for-byte
with zero mismatches; and no 1984 pin entered `release/manifest.json` at this
pre-approval stage. Residual
risks remain the balanced-schedule limitation, unused seeds not being held-out
historical data, the pending owner visual/play-test review of 1984, and the
deferred 1972 rollout.

### 1972 reviewed-profile rollout

After the owner approved the 1984 visual direction on 2026-12-30, the same
season-agnostic concepts were applied to the reviewed-profile 1972 pack through
`tools/chartgen/pre_pbp_profile.py` and
`generation.profile_defense_policy`:

- Per-play E offsets: Screen `+1.0`, Sprint Out `+0.5`, Boot-leg and Drop Back
  `-4.0`.
- Centered spread defaults: `column_spread=1.0`, `column_spread_clip=2.0`,
  `row_spread=0.7`, `row_big_play_spread=1.5`, `row_value_limit=12`.
- Cohort-standardized expected pass strength from the raw profile selects
  response tiers: `<= -0.9` rows 4-5, `<= -0.75` row 4, `< -0.6` row 5. For
  1972 that is Kansas State rows 4-5, Kansas row 4 and Iowa State row 5;
  Nebraska and Oklahoma remain without pass response blocks.
- The priority-stop floor is enabled with `(-1)`/`(-2)` run tokens and 46
  injections per team, guaranteeing a true stop in all 54 formation/play
  columns. An omitted policy remains a byte-for-byte no-op, and the raw
  `1972-profile.json` is untouched.

Chart shape changes for the eight-team cohort:

| Metric | Baseline profile | Expression candidate |
| --- | --- | --- |
| Priority-stop cells | 64 total (8 per team) | 432 total (54 per team) |
| Formation/play columns with a stop | 8 / 54 | 54 / 54 |
| Distinct columns per team | 27-33 | 52-54 |
| Positive `(N)` response cells | 0 | 82 |
| Blank/no-change cells | 306 | 408 |

Non-empty defense cells whose token changes under the policy serialize with
`[preserved-1972-defense-expression]`; cells retained from the raw reviewed
profile keep `[preserved-1972-defense]`. Malformed reviewed-profile defenses
are reported as `SourcePackError` rather than leaking a raw `ValueError`. The
compatibility calibration wrapper now omits local `private_logs` paths from its
public report while still writing logs under `--output`, matching
`scripts.pre_pbp_charts`.

The 82 response cells are Kansas State 41, Kansas 21 and Iowa State 20. Using
the defensive row weights and counting `(N)` as an N-yard completion, the
candidate expected pass yardage order (lower is stronger) is preserved:
Nebraska -4.66, Oklahoma -3.22, Oklahoma State -0.56, Colorado +0.79,
Missouri +1.39, Iowa State +1.81, Kansas +2.58 and Kansas State +3.01. For
Kansas State E, Screen starts `7,5` and Sprint Out `9,8` before stops/responses,
while Boot-leg and Drop Back are negative with `INT 0`/`BLACK` on row 5.

The failing-first tests in `tests/chartgen/test_pre_pbp_profile.py` now cover
stop coverage, weak-pass response tiers, spread, invalid policy settings,
changed-cell provenance, invalid reviewed-profile defense errors and exact
formation/row/play key sets. Independent review of the implementation found
two P2 defects, both fixed with failing-first regressions: transformed
non-empty cells now use `[preserved-1972-defense-expression]`, and
`_profile_grid` rejects unexpected formation, row or play keys instead of
silently dropping them. A follow-up review raised two additional items. At this
pre-approval stage the stale 1972 release pins were intentional and the parity
assertion remained deselected; the owner later approved refreshing them. Blank
no-change cells were flagged for offsets/spread handling;
this is retained as deliberate policy because applying random spread to
reviewed blanks would overwrite intentional no-change facts, while selected
response blocks and the stop floor may still replace them. The behavior is
documented and locked by
`test_1972_profile_expression_preserves_blank_no_change_cells`. Focused
validation (128 tests across `test_pre_pbp`,
`test_pre_pbp_replay`, `test_pre_pbp_profile`, `test_rebuild_1972`,
`test_audit_1972`, `test_calibrate_1972` and `test_release_player_docs`)
passes with the intentional release-pin parity assertion deselected; that
assertion remained red until the owner approved refreshing
`release/manifest.json`. Only the eight defense CSVs and their provenance
CSVs changed; offense, special teams and team metadata remain byte-identical.

The generic structural audit passes with offense-strength correlation 0.731.
The declared real-engine calibration uses the pack seeds and 14 games per
team; both panels exceed the 0.70 win% and 0.80 PA/PF Spearman floors:

| Panel | Metric | Baseline profile | Expression candidate |
| --- | --- | --- | --- |
| Training (448 games) | Spearman PA / PF / win% | 0.929 / 0.929 / 0.862 | 0.857 / 0.929 / 0.766 |
| Training | MAE PA / PF | 4.67 / 3.14 | 4.33 / 4.02 |
| Validation (224 games) | Spearman PA / PF / win% | 0.929 / 0.833 / 0.922 | 0.929 / 0.881 / 0.826 |
| Validation | MAE PA / PF | 4.41 / 3.78 | 3.74 / 4.24 |

PA MAE improves in both panels while PF MAE increases modestly. Residuals
remain visible in the candidate: Oklahoma concedes +10.73/+10.59 points against
its 6.2 source target and Kansas State -8.38/-7.25 against its 37.0 target
(training/validation), so the balanced panel still overstates Kansas State's
defense relative to its actual scoring defense while Kansas (+5.48/+3.66)
remains below source strength. The candidate report records pack
`bc6f0b3ec148`, catalog `fcbc6c5d` and current pipeline code identity; the
public-safe report is `release/calibration/1972-big-eight.json`, and the
compatibility wrapper report is `release/calibration/1972-strength.json`.

## Publication closure

- On 2026-12-30 the owner approved publication of the exact eight-team 1984
  Big Eight aggregate cohort and the refreshed 1972 defense-expression charts.
  The 1984 pack now records `approved_for_release=true`; `.gitignore` allows
  exactly the 40 1984 chart/provenance files, and `release/manifest.json` pins
  both cohorts (935 generated files / 187 generated teams / 189 playable teams).
  The 1984 generation manifest and raw Sports Reference pages remain excluded.
- The local full-regression runner now invokes the CI-equivalent
  `scripts.audit_generated_charts --catalog-only` catalog gate. The full schema
  1-4 qualification remains a separate command, is still blocked by the
  pre-existing DATA-079 gap, and has no reviewed 1984 aggregate qualification.
- Open follow-ups: keep the selected spread defaults unless playtesting shows a
  need to tune `column_spread`/`row_spread` (Colorado remains the largest
  defensive residual); revisit pass-special formation ordering/interleaving;
  monitor Kansas State's over-strong simulated defense residual; and add a
  verified 1984 schedule template only if a defensible schedule source is
  reviewed. No 1984 season template is advertised.
