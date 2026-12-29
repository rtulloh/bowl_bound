# Bowl Bound 1.1.3 release notes

Release record for the immutable `v1.1.3` tag. Current player support is the
hosted browser edition or a source download with CLI play; native desktop
applications are retired and are not produced or attached for this release.
Historical release tags and their existing assets remain unchanged.

## What's new

- Retires native desktop applications and package builds, reducing packaging,
  launcher, documentation and release validation to browser and source/CLI
  support.
- Excludes explicit onside kicks and non-positive ordinary kickoff distances
  from kickoff, kickoff-return, special-team and recovery-fit chart inputs. The
  bounded 2007 migration corrects 70 non-positive `Kickoff` cells across 65
  generated teams, and the catalog audit rejects any recurrence.
- Binds current saves to semantic team metadata so corrected chart CSV data can
  resume when recorded commands and rolls replay to the same engine state.
  Legacy saves without metadata remain bound to exact chart bytes, and
  pre-fix Hail Mary and end-zone interception saves remain loadable.
- Corrects end-zone interception touchback choices, resolved Hail Mary catch
  locations and traces, end-zone recovery field markers, chart books opened in
  detached tabs or windows, and scoring-play visibility through the following
  kickoff.
- Enforces the owner-directed field-goal block/fumble floor and Option SOP/BLP
  branch floor, bounds implausible return-fumble locations, and rebuilds the
  1972 supplemental and special-teams columns with a documented calibration
  panel. Generated charts remain statistical estimates; historical fit remains
  incomplete.
- Refreshes the frontend dependency graph to remove the picomatch advisory,
  removes the expired audit waiver, makes dependency audit checks fail closed,
  and migrates all issue tracking to GitHub Issues.

## Paydirt reference

Reviewed the local Paydirt repository at `6a45295` (`v1.14.0: Prepare Paydirt
v1.14.0 release`), `5a547fb` (retire desktop packaging), and Paydirt's
`docs/dev-notes/release-1.14.0-plan.md`. Adapted the release-preparation pattern
of aligning Python and frontend version metadata, preparing user-facing release
notes and keeping distribution browser/source-only. Deliberately did not reuse
Paydirt's NFL rules, chart content, or native application packaging; Bowl Bound
retains its own 181-team catalog, Pyodide browser bundle, reviewed runtime
contract and CLI.

## Validation and publication status

Local pre-publication validation on the release tree:

- `engine_identity()` passed with `APPROVED_ENGINE_COMMIT` anchored to
  `b1b7203aceeec5792c4a872fb987aa585289363c` and reviewed contract SHA-256
  `88872a9b65dbae201616301d20ebcb1667140146cc17fb27f3b49a8459fff32e`. Only the
  `bowl_bound/__init__.py` version strings changed in the reviewed engine files.
- The local regression run passed 6,833 Python tests, Ruff check and format,
  `pip check`, 236 frontend tests and the production build. The full
  non-catalog generated-chart qualification audit remains blocked by pre-existing
  DATA-079 (stale private source baseline); the 179-team catalog-only audit
  passed.
- All 72 real-engine Playwright tests passed with
  `npm --prefix frontend run test:e2e`.
- Focused release metadata, launcher, runtime and retired-distribution guard
  tests passed.

## Browser staging and hosted verification

- Root and season-playtest bundles were built from release commit
  `1bd2553bbebc0f23fa09a509d8d4dafdb4f149b5`. `build_browser_bundle
  --include-release-teams` staged 1,082 assets and `--verify-root` verified all
  181 generated Option columns. Both deployed copies use `python.zip` SHA-256
  `35b62634b5fb7b84dff39669836cfa386dd348d2b8f4f07974192d7cafb8d2a8` and
  manifest SHA-256
  `ee28e210670a3595c80aa65090f1a282cd43767335b83ed2d9da934e27cab436`.
  The root game uses the default `bowl-bound-game-library`; the season playtest
  retains `bowl-bound-118-playtest`.
- A first static-browser E2E run hit the pre-existing random end-zone kickoff
  assertion flake in two worker tests: a pending kickoff return intentionally
  omits `data-testid="log-entry"`. A rerun passed all 3 static-browser tests.
- The staged Pages tree passed a full local static-server check for manifest and
  archive hashes, the 181-team catalog, generated-team game startup, save and
  reload, and season fixture startup, save, reload and resume.

## Publication receipts

- The immutable annotated tag `v1.1.3` (tag object
  `4fa432bea2fb79ba2cf702949f603017461ea60a`) resolves to
  `1bd2553bbebc0f23fa09a509d8d4dafdb4f149b5`.
- Tests run
  [52429774170](https://github.com/rtulloh/bowl_bound/actions/runs/52429774170)
  passed all 12 Python shards, combined coverage and the browser job on that
  exact commit. Dependency audit run
  [52429773882](https://github.com/rtulloh/bowl_bound/actions/runs/52429773882)
  also passed on that commit.
- The release is published at
  https://github.com/rtulloh/bowl_bound/releases/tag/v1.1.3 as regular Latest
  with no attached binary assets.
- Pages `gh-pages` commit
  `45188c24e2be85975c6e4b5f6472e0289b7ecb97` deploys the root game and season
  playtest. The initial Pages build stalled in `building`; a requested rebuild
  completed at 2026-12-29T02:30:34Z. Live manifests and archives at both hosted
  URLs matched the verified local hashes. Live-browser verification passed for
  the 181-team catalog, generated-team startup, save and reload, and season
  fixture save, reload and resume with no API requests or page/console errors.
- A fresh clone of the published `v1.1.3` tag installed into a new Python 3.15
  virtual environment. `python -m bowl_bound --list-teams` returned 181 teams
  (8 1972, 55 2002, 118 2007), and a seeded CLI game saved and loaded with the
  same clock and state. The checkout contained no private data, PDFs, saves or
  native package files.

Limitations:

- Generated charts remain statistical estimates with documented source and fit
  limits; this release does not certify historical accuracy.
- Browser campaigns and saves remain scoped to the current browser profile and
  site origin. Export backups before clearing site data or changing devices.
- Save compatibility depends on replaying recorded commands and rolls to the
  same engine state; incompatible or legacy chart content still requires the
  original chart catalog.
- The 2007 kickoff repair is a bounded cell repair because the retained
  generation snapshot is unavailable; it is not a full-cohort regeneration or
  recalibration.
