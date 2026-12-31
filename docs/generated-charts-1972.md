# 1972 Big Eight generated charts and commentary rosters

This selection covers Colorado, Iowa State, Kansas, Kansas State,
Missouri, Nebraska, Oklahoma and Oklahoma State for 1972. It comprises eight
team metadata files, 24 offense, defense and special-teams chart CSVs, eight
generated cell provenance CSVs and eight commentary roster JSON files.

Bowl Bound independently authored the chart model and encoded its results as
gameplay tables. The offense play columns preserve the original run-first 1972
shape built from team and opponent totals for the 28-game Big Eight round robin,
with all eight schools at seven observed conference games. That source remains
the basis for the preserved rushing and passing columns; the supplemental
update did not replace those football facts with a modern pass mix or with
fictional sample bytes. `scripts.calibrate_1972_charts` replays a generated, balanced panel with
the real engine and baseline coaching and checks that the charts preserve the
published relative team strength; it is a strength sanity check, not a replay of
the 1972 schedule.

Credit the NCAA and its historical National Collegiate Sports Services game
reports, Colorado Athletics, Iowa State Athletics, the Kansas–Missouri
1972-11-25 newspaper account, and the SoonerStats 1972 team game log. Modern
chart reviews informed presentation and model structure. Historical fit remains
incomplete, and cell-level placement is modeled rather than measured.

Issue #379 adds an opt-in reviewed-profile defense-expression policy to the
1972 source pack without changing the raw profile JSON or any offense,
special-teams or team-metadata bytes. The policy applies E formation play
offsets, centered per-column and row spread, tiered `(N)` response blocks for
the three weakest pass defenses (Kansas State rows 4-5, Kansas row 4 and Iowa
State row 5), and a priority-stop floor. Cohort-wide priority stops increase
from 64 to 432 (54 per team, covering all 54 formation/play columns), distinct
columns per team increase from 27-33 to 52-54, and 82 positive `(N)` response
cells appear. Expected pass yardage ordering remains Nebraska (-4.66), Oklahoma
(-3.22), Oklahoma State (-0.56), Colorado (+0.79), Missouri (+1.39), Iowa State
(+1.81), Kansas (+2.58) and Kansas State (+3.01). Kansas State E is now leaky
on Screen and Sprint Out while Boot-leg and Drop Back are negative or stopped.

The supplemental update rebuilt the `B`/`QR`/`QT` columns and the special-teams
and PAT outcomes from real 1972 evidence plus the named
`bb-1972-special-baseline-v1` prior. `scripts.audit_1972_charts` reads the
published post-reversion standings from
`tools/chartgen/sources/1972-scoring.json`; the scorer checks net mass-weighted
offense yardage against conference win percentage.
`scripts.calibrate_1972_charts` provides the stronger real-engine check and
emits a public-safe summary. These three entry points are compatibility
wrappers over the shared pre-PBP pipeline (`docs/pre-pbp-charts.md` in the
source checkout); the reviewed `tools/chartgen/sources/1972-source-pack.json`
deterministically regenerates all 40 chart and provenance files through
`scripts.pre_pbp_charts`. The eight defense/provenance pairs reflect the #379
expression policy; after owner review and publication approval, the refreshed
v1.1.4 manifest pins are published.
`tools.chartgen.historical_supplemental` derives B/QR/QT from each team's
own encoded offense, and `tools.chartgen.sparse_special` fits the special-team
and PAT columns. Colorado supplies season kicking and return aggregates; Iowa
State supplies field-goal attempts and a kickoff-return average; Kansas and
Missouri supply one game's punting averages. A column is marked
`measured-season-aggregate` or `measured-game-logs` only when its marginal has a
source. Missing team evidence uses the explicit shared prior, and average-only
or attempts-only records are reported as partially modeled.

The field-goal floor remains in every column: one owner-directed `BK -7` and
one `F - 7`. The supplemental baseline also adds the declared spice rows (one
punt block, one kickoff fumble, one return fumble, one return touchdown, and a
procedure penalty where applicable). These are gameplay defaults, not measured
1972 block, fumble, touchdown, or penalty rates. A measured source can increase
the represented mishap mass; it never removes the floor. Generated cell
provenance records the chart token, virtual coordinates, and derivation tier.
Non-empty reviewed-profile defense cells whose token changes under the #379
expression policy are labeled `[preserved-1972-defense-expression]`; cells
retained from the raw reviewed profile keep `[preserved-1972-defense]`.

The 1972 structural audit passes with an offense-strength correlation of
0.731. The declared real-engine calibration passes both panels using matched
seeds and 14 games per team: training (448 games) has PA/PF/win% Spearman
0.857/0.929/0.766 with PA/PF MAE 4.33/4.02, and unused validation (224 games)
has 0.929/0.881/0.826 with PA/PF MAE 3.74/4.24. All values exceed the declared
0.80 PA/PF and 0.70 win% floors. The public-safe report is
`release/calibration/1972-big-eight.json`; the compatibility wrapper report is
`release/calibration/1972-strength.json`. Residuals remain visible: Oklahoma
concedes roughly 10.7 points per game above its 6.2 source target and Kansas
State concedes roughly 7-8 points below its 37.0 source target, so the balanced
schedule remains a relative-strength check rather than an exact 1972 replay.
[NCAA archive example](https://web1.ncaa.org/app_data/statsPDFArchive/MFB1/1972/521.00_H_434.00_19721007_17_16.pdf) · [Colorado season report](https://cu_ftp.sidearmsports.com/custompages/www.cubuffs.com/fls/600/football/season_stats/1972.pdf) · [Iowa State media guide](https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/isuni.sidearmsports.com/documents/2026/7/7/2026_FB_MediaGuide.pdf?timestamp=20260806083714) · [SoonerStats game log](https://soonerstats.com/football/seasons/stats-team.cfm?seasonid=1972).

The roster JSON files contain factual player names, position groups and a
small number of documented quarterback selections for commentary. The lists
vary in coverage by school. Credit each school's athletics records and
contemporary game evidence, including the Florida State–Kansas information
packet, the original student and regional press coverage, the Sugar Bowl,
HuskerMax, SoonerStats and Sports Reference as a secondary cross-check.
[Colorado roster](https://cubuffs.com/sports/football/roster/1972) ·
[Kansas position chart](https://www.nolefan.org/ref/f1972_09_30_sid.pdf) ·
[Kansas State records](https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/kstate.sidearmsports.com/documents/2015/7/1/559439f0e4b08c7b69830bc2.pdf?timestamp=20170818071520) ·
[Missouri roster](https://mutigers.com/sports/football/roster/season/1972) ·
[Nebraska roster](https://huskers.com/sports/football/roster/season/1972) ·
[Oklahoma roster index](https://www.soonerstats.com/football/players/roster.cfm?seasonid=1972) ·
[Oklahoma State guide](https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/okstate.com/documents/2025/7/8/2025_Oklahoma_State_Football_Media_Guide_-_compressed.pdf?timestamp=20250710062125).

The distribution basis is the reuse of historical facts and Bowl
Bound's independently authored model and encoding. Any project grant applies
only to rights the project holds. The 2007 SportsDataverse data grant does
not cover this selection. Source scans, PDFs, downloaded HTML, OCR, narratives,
raw tables, private benchmark charts, photos, logos, and development records
are outside its scope. The teams, source organizations and game publishers
do not sponsor or endorse these charts.
[U.S. Copyright Office guidance](https://www.copyright.gov/help/faq/faq-general.html) ·
[Cedar Valley license](https://github.com/rtulloh/bowl_bound/blob/main/seasons/SAMPLE-LICENSE.md).

The release manifest pins the exact chart, roster and team provenance files selected for browser and source releases.
