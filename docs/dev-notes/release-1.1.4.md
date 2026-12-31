# Bowl Bound 1.1.4 release notes

Release record for the immutable `v1.1.4` tag. Current player support is the
hosted browser edition or a source download with CLI play. Historical release
tags and their existing assets remain unchanged.

## What's new

- Refines the eight 1972 Big Eight defensive charts and their provenance rows
  with the opt-in reviewed-profile expression policy: E formation pass-play
  offsets, centered column/row spread, tiered `(N)` response blocks for weak
  pass defenses, and a priority-stop floor in every formation/play column.
  Offense, special teams and team metadata remain byte-identical.
- Publishes the eight-team 1984 Big Eight aggregate approximation (Colorado,
  Iowa State, Kansas, Kansas State, Missouri, Nebraska, Oklahoma and Oklahoma
  State) as 40 manifest-pinned chart and provenance files. These are disclosed
  public-aggregate approximations, not play-by-play reconstructions, and no
  verified 1984 schedule template or historical rosters are included.
- Refreshes the release catalog to 187 generated teams and 189 playable teams
  including the two fictional samples.
- Aligns the local full-regression runner with CI's catalog-only generated-chart
  audit, while keeping the full schema qualification audit as a separate
  command.
- Bumps Python, frontend and display metadata to 1.1.4.

## Paydirt reference

The local Paydirt checkout at `/Users/rtulloh/Downloads/paydirt` was unavailable
for this phase. `/Users/rtulloh/Downloads/paydirt.old` has no usable Git history
or maintained release note, so no fresh Paydirt-specific implementation was
reused. Bowl Bound retained its own pre-PBP source-pack pipeline, reviewed
runtime contract, Pyodide browser bundle and CLI; the prior Paydirt release
patterns recorded in `docs/dev-notes/release-1.1.3.md` remain the relevant
reference.

## Reviewed runtime identity

- `engine_identity()` passes with `APPROVED_ENGINE_COMMIT` anchored to
  preparation commit `eb6340d015f15dca0262475ac1e523222b87bc01` and reviewed
  contract SHA-256
  `9eab994ce9ebb2e770b3c6ce4da86e4781f5379350f72481f2bc8e95cdd5cadf`.
- Compared with v1.1.3, the pinned engine/runtime source changes are the 1.1.4
  version strings in `bowl_bound/__init__.py`, the `team_csv.py` recovery-range
  endpoint allowing row 39, and the shared pre-PBP `sparse_special.py` policy
  support. All other pinned engine and runtime files match the reviewed bytes.
- No pinned engine/runtime source changes were made after the preparation
  commit.

## Local pre-publication validation

- Structural audits pass for both cohorts: 1972 strength correlation `0.731`
  and 1984 strength correlation `0.752`, with no failures.
- Catalog-only generated-chart audit passes all 187 generated teams.
- 1972 Big Eight calibration (matched seeds, 448 training / 224 validation
  games): training PA/PF/win% Spearman `0.857/0.929/0.766` with PA/PF MAE
  `4.33/4.02`; validation `0.929/0.881/0.826` with MAE `3.74/4.24`. The public
  report binds pack `bc6f0b3e`, catalog `fcbc6c5d` and the current 103-file code
  identity.
- 1972 compatibility strength panel (448 games): PA/PF/win% Spearman
  `0.857/0.929/0.766` with PA/PF MAE `4.33/4.02`; the public report omits
  private log paths and binds `1972-scoring.json` SHA-256 `3c6ca80f`.
- 1984 Big Eight calibration (matched seeds, 448 training / 224 validation
  games): training PA/PF/win% Spearman `0.905/0.905/0.909` with PA/PF MAE
  `1.62/2.81`; validation `0.905/0.929/0.909` with MAE `1.66/3.01`. The public
  report binds pack `c7a04cd7`, catalog `8563829e` and the same 103-file code
  identity.
- Full local regression passed 6,962 Python tests, Ruff check/format, `pip
  check`, 236 frontend tests, the frontend production build, the 187-team
  catalog audit and 72 real-engine Playwright tests. The Python suite used four
  xdist workers with `--dist=loadgroup`; the runner reported 8 passed, 0 failed
  and 2 intentionally skipped install steps in 752.4 seconds.
- The separate frontend dependency audit passes the current zero-vulnerability
  policy.
- Independent read-only review with `review-kimi --base main` found no
  actionable defects. Residual risk remains the documented pre-existing full
  qualification audit gap and the calibration limitations below.
- The full non-catalog generated-chart qualification audit remains a separate
  local command and is still blocked by the pre-existing DATA-079 stale
  baseline gap; the catalog-only gate is the CI-equivalent check.

## Browser staging and publication

- Root and season-playtest bundles were built from release commit `c8f1ae5`
  with pinned Node 24.22.1 / npm 11.19.1. Both were verified against all 189
  generated Option columns. Static-browser E2E passed 3/3 for each bundle, and
  the staged deployed-path check passed for generated-team startup, save and
  reload and for season fixture startup, save, reload and resume with zero API
  requests or page/console errors. The root game uses
  `bowl-bound-game-library`; the season playtest retains
  `bowl-bound-118-playtest`.
- Both deployed copies use `python.zip` SHA-256
  `1c88454289b7d465b96815ef01129012f869c58aa2291601baeaefe8d4dacedb` and
  `manifest.json` SHA-256
  `0966a82860799c42edbe590fa15009f4c58b9b90e2096b69479c3a9a1df05833`.

## Publication receipts

- The immutable annotated tag `v1.1.4` (tag object
  `f255e9eaab32796afc9657bb7216b9ebef63b252`) resolves to
  `c8f1ae541dde47680055283454f23412672299fb`, and `main` was fast-forwarded
  through that release commit.
- Tests run
  [52890474436](https://github.com/rtulloh/bowl_bound/actions/runs/52890474436)
  passed all 12 Python shards, combined coverage and the browser job on the
  exact release commit. Dependency audit run
  [52890474486](https://github.com/rtulloh/bowl_bound/actions/runs/52890474486)
  also passed on that commit.
- The release is published at
  https://github.com/rtulloh/bowl_bound/releases/tag/v1.1.4 as regular Latest
  with no attached binary assets; the direct release URL returned HTTP 200.
- Pages `gh-pages` commit
  `8cafd8e4c8db4f046db7782ed67a18c38b83d39d` deploys the root game and season
  playtest; the Pages build for that commit completed at
  2026-12-31T03:28:42Z. Live manifests and archives at both hosted URLs matched
  the verified local hashes. Live-browser verification passed generated-team
  startup, save and reload at the root (1984 Kansas State versus 1972 Kansas
  State) and season fixture save, reload and resume in the season playtest,
  with zero API requests or page/console errors.
- A fresh clone of the published `v1.1.4` tag installed into a new Python 3.15
  virtual environment. `python -m bowl_bound --list-teams` returned 189 teams
  (8 1972, 8 1984, 55 2002, 118 2007), and a seeded CLI game between
  1984 Kansas State and 1972 Kansas State saved with mode `600` and loaded with
  the same clock and state (`Q1 15:00`, `1st and 10 @ own 40`). The checkout
  contained no private data, PDFs or saves.

## Limitations

- Generated charts remain statistical estimates with documented source and fit
  limits; this release does not certify historical accuracy.
- The 1984 cohort is a balanced-schedule aggregate approximation, not the
  historical schedule and not a play-by-play reconstruction.
- Kansas State's simulated defense remains over-strong relative to its scoring
  residual, and Colorado remains the largest 1984 defensive residual.
- Unused simulation seeds are not held-out historical data.
- Browser campaigns and saves remain scoped to the current browser profile and
  site origin; incompatible chart changes still require the original chart
  catalog.
