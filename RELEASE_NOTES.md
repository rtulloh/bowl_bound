# Bowl Bound release notes

Supported play is the hosted [browser edition](https://rtulloh.github.io/bowl_bound/)
or a [source download with CLI play](docs/installation.md). Historical release
tags and their existing assets remain unchanged.

## 1.1.4 — pre-PBP charts for 1972 and 1984

The release manifest now pins **187 generated teams** across 1972, 1984, 2002
and 2007 plus the two original fictional samples, for **189 playable teams**.
The hosted browser edition and source download include the new selected charts.

- Updates the eight 1972 Big Eight defensive charts and their provenance rows
  with the reviewed-profile expression policy: stronger pass-defenses gain
  coverage and takeaways, weak pass-defenses gain explicit completion responses,
  and every formation/play column has a defensive priority-stop opportunity.
  All 40 1972 pins regenerate deterministically; offense, special teams and team
  metadata remain byte-identical.
- Adds eight 1984 Big Eight aggregate approximations (Colorado, Iowa State,
  Kansas, Kansas State, Missouri, Nebraska, Oklahoma and Oklahoma State) as 40
  manifest-pinned chart/provenance files. These are disclosed public-aggregate
  approximations with declared source hashes, missingness and calibrated
  defensive archetypes, not play-by-play reconstructions. No verified 1984
  schedule template or historical rosters are included.
- Aligns the local full-regression runner with CI's catalog-only generated-chart
  audit. The full schema qualification audit remains a separate command and
  still has a pre-existing baseline limitation.

Both 1972 and 1984 cohorts pass their structural audits and declared real-engine
calibration panels. See the [1972 guide](docs/generated-charts-1972.md), the
[1984 cohort limits](docs/generated-charts.md#generated-1984-big-eight-cohort),
and the source-checkout `docs/pre-pbp-charts.md` workflow.

## 1.1.3 — browser/source support and chart/save fixes

Current player support is the hosted [browser edition](https://rtulloh.github.io/bowl_bound/)
or a [source download with CLI play](docs/installation.md). Native desktop
applications and package builds have been retired. Historical release tags and
their existing assets remain unchanged.

- Excludes explicit onside kicks and non-positive distances from ordinary
  kickoff and kickoff-return chart samples. The bounded 2007 repair corrects 70
  invalid `Kickoff` cells across 65 generated teams, and the generated-chart
  catalog audit rejects non-positive kickoff rows.
- Adds chart-update save compatibility: current saves can resume against
  corrected chart CSV data when the recorded commands replay to the same engine
  state, while legacy saves remain bound to their original chart content.
  Pre-fix Hail Mary and end-zone interception saves remain loadable.
- Corrects end-zone interception choices, resolved Hail Mary catch locations
  and traces, and end-zone recovery field markers. Chart books open in new
  tabs or windows now load from the owning window's browser store, and the
  scoring spotlight remains visible through the following kickoff.
- Applies the owner-directed field-goal block/fumble floor and Option SOP/BLP
  branch floor across generated charts, repairs implausible return-fumble
  locations, and rebuilds the 1972 supplemental and special-teams columns with
  an expanded calibration panel. Generated charts remain statistical estimates;
  historical fit remains incomplete.
- Refreshes frontend dependencies to remove the picomatch advisory, removes the
  expired audit waiver, and makes the dependency audit fail closed on any
  reported finding. Bug and feature tracking now uses GitHub Issues.

Keep backups when upgrading. Browser campaigns and saves stay in the current
browser profile and site origin. Report problems using the
[reporting guide](docs/reporting-bugs.md).

## 1.1.2 — browser-first play and catalog updates

The hosted [browser edition](https://rtulloh.github.io/bowl_bound/) is the
recommended way to play and requires no installation. The hosted catalog
includes 179 generated teams across 1972, 2002 and 2007 plus the two original
fictional samples, for 181 playable teams. This release adds eight generated
1972 Big Eight teams. A locally built static browser bundle includes the full
release catalog only when staged with `--include-release-teams`.

The browser edition adds season play. Choose a historical schedule or build a
custom conference league, play and resume fixtures, and review standings,
rankings and team statistics. Campaigns and their saves stay in the current
browser profile and site origin. [Try the season playtest](https://rtulloh.github.io/bowl_bound/season-playtest/)
and see [season controls](docs/web-game.md#play-a-season).

The 2002 and 2007 generated charts were recalibrated for this release. Charts
remain statistical estimates with documented source and fit limits; they are not
certified historical reproductions. The eight new 1972 teams came through the
matched playtest comparison, and historical fit remains incomplete.

Keep earlier versions and saves when upgrading; generated chart changes give
saves new chart identities.

## 1.1.1 — release maintenance

This historical release focused on local browser packaging and security
review. Current player support is the hosted browser edition or a source
download with CLI play, as described in [installation](docs/installation.md).
The immutable v1.1.1 tag and its historical assets remain unchanged.

## 1.1.0 — Calibrated 2002 teams and cross-season play

- Adds 55 generated 2002 teams with reviewed commentary rosters, alongside the
  existing 116 generated 2007 teams and two fictional samples.
- Adds explicit cross-season team selection using the home team's season rules.
- Publishes the Python 3.12 chart generator and a human-run calibration recipe.
  The selected 2002 charts use the validated shared rushing scale of 1.15.
- Retains exact catalog packaging, save/replay checks and browser/source release validation.

Generated charts remain statistical estimates with documented source and model
limits; calibration does not certify historical accuracy. Existing 2007 charts
are unchanged. Keep earlier versions and saves when upgrading: saves depend on
their chart identities. The known picomatch
build-tool vulnerability has a specific temporary audit waiver through December
17, 2026; it remains unfixed. See [generated chart scope](docs/generated-charts.md),
[calibration guidance](https://github.com/rtulloh/bowl_bound/blob/main/docs/chart-calibration.md) and
[installation instructions](docs/installation.md).

## 1.0.1 — Release validation

Adds automated validation of the published team catalog, browser/source release
identity, rendered team selection, game startup, game/save behavior and clean
shutdown.

This maintenance release keeps the 1.0.0 charts, football rules, save schema and
default port 8001. See the [installation guide](docs/installation.md).

## 1.0.0 — Passing-chart corrections and simultaneous play

- Corrects interception catch depths across the 116 generated 2007 teams using
  separate models for Screen, Sprint Out, Boot-leg and Drop Back.
- Preserves interception frequencies, other chart outcomes and the original
  fictional sample teams. The visual viewer displays the corrected chart data.
- Moves Bowl Bound's default web address to **http://127.0.0.1:8001**, allowing
  it to run alongside Paydirt on port 8000. Explicit port overrides still work.
- Strengthens automated chart checks and game/save/replay validation.

Generated charts remain statistical estimates for community feedback. When the
source does not identify the designed passing play, catch-depth distributions
are explicitly modeled assumptions. This release does not certify historical
team balance or complete independent causal/clock accounting. See
[generation and testing limits](docs/generated-charts.md).

Football rules and save schema are unchanged. Generated charts have new content
identities: older generated-team saves may require their original chart catalog.
Keep backups and retain the earlier version for those games. Follow the
[installation guide](docs/installation.md).

## 0.1.0-alpha.9 — Revised generated pass defenses

- Reworks generated pass-defense responses with explicit tactical opportunities
  and source-supported interception-depth variation.
- Preserves existing event budgets. Zero-budget mechanisms stay dormant; scarce
  budgets show limited contrasts instead of manufactured outcomes.
- Adds versioned release audits for these budgets, preserved chart facts, actual
  priority outcomes and the exact files loaded by the game and browser bundles.
- Retains the 116 generated 2007 teams, two fictional samples and visual chart viewer.

This is an experimental community-testing release. Historical formations are
unobserved; tactical roles and short/long depth priors are authored assumptions.
Source completeness and historical calibration remain in progress. Additional
seasons and refinements to rare defensive breakaway placement are follow-up work.
Read [generation and limitations](docs/generated-charts.md).

Football rules and save schema are unchanged. Revised generated charts have new
content/provenance identities, so older saves may require their original catalog.
Keep save backups. Original fictional sample bundles remain unchanged.

## 0.1.0-alpha.8 — Visual charts and generated defensive tradeoffs

- Adds the web chart viewer described below: both matchup teams, offense,
  defense, Special Teams and Priority, with independent tabs/windows.
- Corrects the generated neutral A–F profile with original experimental
  formation/play yardage tradeoffs. These authored tactical assumptions are
  separate from measured team strength, not observed historical formation data.
- Preserves the same 116 generated teams plus two fictional samples, all
  nondefensive charts, printed response allocations and corrected OOB evidence.
- Requires a fresh exact-probability, priority-resolved tactical and preserved-
  baseline audit in CI and staged browser bundles. Stored green reports cannot
  bypass recomputation.

This remains a community-testing alpha. Current paired diagnostic games average
3.79 pure rushing yards per attempt versus 4.77 in the supplied conditioned
source, sacks 7.19% of dropbacks versus 5.75%, and interceptions 3.97% of attempts
versus 3.22%; primary fumbles are 2.21% of eligible snaps versus 1.48% known
source incidence. These balance gaps mostly predate this correction; sparse two-game
team exposures under AI/schedule mixtures different from the historical season
do not establish historical accuracy. Independent official season totals remain unverified. Read
[generation and limitations](docs/generated-charts.md).

Save schema and football rules are unchanged, but saves require identical chart
bytes. Earlier generated-team saves may require their original chart catalog.
Original fictional sample charts and rosters are unchanged. Alpha 7's immutable
tag and unpublished draft remain preserved; Alpha 8 carries the corrected catalog.

## 0.1.0-alpha.7 — Visual charts

- Adds a Charts button with both matchup teams' actual loaded offense,
  defense and Special Teams charts, readable labels, colors and explicit zeroes.
- Uses Running Plays / Option / Passing Plays bands, large defense formation
  letters, boxed dice totals and a separate supplemental B/QR/QT block.
- Shows all offensive totals 10–39 and all six defensive formation groups
  together on a wide page; smaller windows and phones support scrolling.
- Adds the shared Priority reference with operation definitions and the
  approved defensive Breakaway extension. Chart reading help starts closed.
- Shows loaded kicks, returns, field goals and GOOD/NG extra points with
  context-specific Special Teams help.
- Opens independent chart views in a new browser tab or separate window, so
  charts can stay on another display while the game continues.
- Chart viewing consumes no dice, selects no play and changes no game/save state.

Retains Alpha 6's exact 118-team catalog and generated-chart attribution.
Football rules, save schema and the `bowl-bound-m33-v1` profile remain unchanged.
Keep save backups and follow the [installation guide](docs/installation.md).
Detached chart links belong to the current running game; reopen from the active
game after restarting the server. Browser settings may control separate windows.

## 0.1.0-alpha.6 — Generated 2007 teams

- Adds 116 generated 2007 college teams, retaining the two original fictional
  samples: 118 playable teams in the web and source CLI games.
- Pins every packaged chart and its generated virtual-cell provenance; browser
  acceptance checks the exact catalog and a snap plus save/load for every team.
- Corrects inflated generated out-of-bounds markers and their late-half clock
  effects while preserving all non-OOB chart facts. Missing source mentions remain
  unknown; estimated marker rates reflect lower-bound narrative incidence.
- Fixes computer analysis aborts after a penalty moves a two-point try from the
  original two-yard spot.
- Retains Alpha 5's coaching, halftime/final summaries and playability fixes.

The new charts are statistical estimates from individual SportsDataverse/cfbfastR
ESPN-derived events, with pooled/inferred families where source calls are unknown.
They carry [CC BY 4.0 attribution and modification notices](seasons/GENERATED-LICENSE.md).
See [generation provenance, coverage and limits](docs/generated-charts.md).
No historical player rosters, private imported PDF charts or raw source data are
included. Generated teams use generic player-role commentary.

These charts are released for community feedback; historical calibration remains
in progress. Older retained baseline-coaching season runs do not establish current
Hard-AI accuracy. Recent seasons are separate work. Save schema and
`bowl-bound-m33-v1` profile are unchanged; matching chart content remains
required. Keep save backups. QB Sneak ball-carrier commentary remains a known
minor issue. This remains alpha software; follow the
[installation guide](docs/installation.md).

## 0.1.0-alpha.5 — Fifth alpha

- Adds a shared public fourth-down policy and clearer decision guidance for
  human and computer coaches.
- Corrects late-half computer field-goal and punt selection, improves
  Razzle-Dazzle choices, and keeps surprise calls uncommon.
- Resolves fumble outcomes before penalty choices and improves pre-play timeout
  controls without exposing the computer's committed call.
- Adds clearer halftime presentation and two-point commentary, and displays the
  same scoring and team-statistics boxes at the end of a terminal game.
- Clarifies pending interception locations, result choices, save guidance, and
  Hail Mary labels.

Includes only the existing original fictional Cedar Valley and Harbor Tech
sample teams. Generated season charts are separate work and are not included.
The existing save schema is retained; Milestone 33 uses the
`bowl-bound-m33-v1` engine profile. Keep copies of saves before upgrading.

Known follow-up: QB Sneak commentary can name the wrong ball carrier; its
football result is unaffected.
This is alpha software. Back up saves and report reproducible issues.

## 0.1.0-alpha.4 — Fourth alpha

- Adds engine-offered QB Sneak, Razzle-Dazzle (RZDZ), onside kickoffs,
  intentional delay, elected safeties, and in-bounds/out-of-bounds declarations.
- Improves computer coaching for clock management, penalties, play variety, and
  fourth-down decisions, including chart-aware punt and field-goal choices.
- Refines browser and terminal play controls, modifier indicators, and penalty
  prompts; fixes return scoring, penalty enforcement, and older-save compatibility.
- Updates imported team metadata and chart validation for defense markers while
  preserving source tokens. Use the matching source checkout for the optional
  PDF extractor; the hosted browser edition does not import PDFs itself. See the
  [import guide](docs/importing-teams.md). You can find
  [a few free sample Bowl Bound charts at Mays Football](https://maysfootball.com/stuff.htm)
  to import for your personal use, subject to the source's terms.
- Preserves the required game and coaching modules for source and browser play.

Advanced II defensive calls remain deferred for eventual user-selectable options.
Historical charts and PDFs are not bundled. This remains alpha software; keep
save backups and follow the [installation guide](docs/installation.md).

## 0.1.0-alpha.3 — Third alpha

- Advances quarter and game transitions through normal plays; there is no separate
  clock-runoff action. Use a kneeldown when you want to run down the clock.
- Supports timeout requests with the `T` suffix when the engine offers a timeout.
- Corrects second-half kickoff order and keeps older saved games loadable.
## 0.1.0-alpha.2 — Second alpha

A follow-up prerelease of the Bowl Bound college-football strategy game for
community testing, with the latest reviewed documentation and issue inventory.

### Changes since alpha 1

- Publishes the current reviewed source and issue inventory after the milestone 25
  draft/current-alpha code review.
- Records importer safety, launcher, release-manifest, documentation and frontend
  test-hygiene follow-up tickets without changing game rules or save compatibility.
- Updates player-facing version, installation and release guidance for alpha 2.
- Retains the alpha 1 fictional sample rosters and announcer-style engine
  commentary; no private or historical team charts are added.

### Included

- Local browser game with regulation play, season-appropriate overtime,
  penalties, special teams, scoring and team statistics.
- Human-versus-computer play and local two-sided manual control.
- Easy, Medium (default) and Hard coaching; difficulty never changes dice odds.
- Save/resume, including pending decisions, with matching team charts.
- Play logs and recorded dice/chart audits, with natural engine-generated
  play-by-play shared by browser and terminal.
- Original fictional Cedar Valley and Harbor Tech sample teams, including
  fictional rosters for illustrative commentary names, not individual-player statistics.
- A source-download terminal game and optional PDF chart extractor.

### Known limitations

- Alpha software: keep save backups and expect issues. There is no automatic save.
- This is a local game, not an authenticated Internet multiplayer service.
- Season profiles cover 1940–2023. Not every optional rule or PDF layout is
  supported. Scanned charts, advanced kick options, alternate/hybrid timing,
  IB/OOB declarations and some end-zone recovery/return-foul branches are
  unavailable. Unsupported controls stay disabled.
- Historical charts, PDFs and rosters are not included. Importing your own teams
  requires the separate Python extractor and permission to use the source material.
- Historical release tags and their assets remain unchanged. Current player
  support is the hosted browser edition or the source download and CLI.

### Getting started and feedback

See [installation](docs/installation.md), [how to play](docs/playing.md), and
[importing teams](docs/importing-teams.md). Report problems to
**bowlboundsupport@gmail.com**, including the game version, short description,
reproduction steps and relevant reviewed logs if available.
The [bug-report guide](docs/reporting-bugs.md) includes a template and privacy
checklist. Please do not send private charts or source PDFs.
