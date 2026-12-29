# Bowl Bound 1.1.3 release notes

Release record for the immutable `v1.1.3` tag. Current player support is the
hosted browser edition or a source download with CLI play; native desktop
installers are retired and are not produced or attached for this release.
Historical release tags and their existing assets remain unchanged.

## What's new

- Retires native desktop installers and package builds, reducing packaging,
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
v1.14.0 release`), `5a547fb` (retire desktop installers), and Paydirt's
`docs/dev-notes/release-1.14.0-plan.md`. Adapted the release-preparation pattern
of aligning Python and frontend version metadata, preparing user-facing release
notes and keeping distribution browser/source-only. Deliberately did not reuse
Paydirt's NFL rules, chart content, or installer packaging; Bowl Bound retains
its own 181-team catalog, Pyodide browser bundle, reviewed runtime contract and
CLI.

## Validation and publication status

Pre-publication local validation is in progress. Exact-commit upstream checks,
hosted browser deployment, tag publication and fresh-source verification will
be recorded here after publication.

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
