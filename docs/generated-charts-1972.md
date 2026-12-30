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
regenerates all 40 pinned chart and provenance files byte-for-byte through
`scripts.pre_pbp_charts`.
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
