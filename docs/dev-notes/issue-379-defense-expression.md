# Issue #379: pre-PBP defensive archetype expression prototype

Date: 2026-12-29. Branch: `issue-379-pre-pbp-charts`.

## Scope

Prototype for the owner's request to make pre-PBP (1972/1984) defensive charts
show recognizable team strengths and weaknesses instead of mostly `0`, `N` and
`-N` cells. The 1984 Big Eight pack is the experiment cohort; 1972 remains
byte-identical and the local 1984 cohort is not approved for release.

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
release pins regenerate byte-for-byte; and no 1984 pins enter
`release/manifest.json`.

## Open decisions

- Keep these spread defaults or tune `column_spread`/`row_spread` further
  after visual review; Colorado remains the largest defensive residual.
- Approve or reject the local 1984 cohort later; it must not enter
  `release/manifest.json` without explicit publication approval.
