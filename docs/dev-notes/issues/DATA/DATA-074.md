---
id: DATA-074
title: 1972 special-teams charts inherit fictional sample bytes
status: resolved
priority: High
milestone: 34a
created-at: 2026-11-28
resolved-at: 2026-11-29
closed-at: null
tags:
- reproduced
- provenance
- release-blocker
links: []
commits:
- 29a4043
---

## Description

All eight pinned 1972 Big Eight special.csv files are byte-identical to the fictional Cedar Valley sample before and after DATA-073. Kickoffs, punt distances, return gains, interception returns, PAT outcomes and the field-goal ladder therefore describe fake sample behavior, not 1972 team evidence. The published 1972 documentation says the special-team results were inherited from Cedar Valley, but the release catalog and playable teams do not identify that inherited data as fictional baseline behavior.

## Resolution / verification

- Quarantine the eight 1972 special.csv files from the release manifest and browser/installer cohort until actual 1972 special-teams evidence is available, or rebuild each column from source-supported 1972 evidence with reviewed provenance and calibration. Add a catalog regression that rejects identical historical special-team columns whose origin is the fictional sample. Update generated-charts documentation and release attribution, then rerun the catalog audit and applicable regression gate.

## Comments

--- 2026-11-28 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
--- 2026-11-28 — owner scope and proposed direction ---

Owner direction: do not change the 1972 season charts right now. The immediate
work is to design a better general model for special-teams charts when detailed
play-by-play is unavailable.

Source-feasibility finding: Sports Reference's own coverage page states that
complete team/player special-teams statistics begin in 1976/1977; its 1972
season pages provide offensive statistics but not a complete special-teams
table. NCAA archived statistical rankings begin in 1987. School media guides,
season-statistics PDFs and newspaper box scores can contain punting, return,
field-goal and PAT totals, but coverage is uneven and often requires
transcription. Modern bulk PBP sources do not cover 1972.

Candidate solution: introduce an explicit special-teams evidence ladder rather
than inheriting a fictional sample:

1. `measured-pbp` — individual-play source; current generator path.
2. `measured-game-logs` — per-game box-score/special-teams totals; aggregate
   marginals with explicit game and attempt counts.
3. `measured-season-aggregate` — team-season totals; fit team marginals but use
   a pooled era/conference distribution for within-column shape.
4. `modeled-era-prior` — no team-specific special-teams evidence; a transparent
   shared baseline tied to real historical league data, never the fictional
   sample bytes.
5. `owner-floor-only` — only the owner-directed BK/F spice floor is added to an
   otherwise documented baseline.

The generator should separate two things: team marginals (FG%, punt average,
return average, PAT%) and cell-level allocation. Sparse data can support the
former without pretending to support the latter. A hierarchical/partial-pooling
model can combine team aggregates with era/league shape priors, then quantize to
the 216 offensive dice mass and record both requested and represented marginals,
uncertainty and source mode in the receipt.

Validation should include a degradation test: take seasons with full PBP,
discard the play-level detail, reconstruct special-teams charts from aggregates,
and compare them to the PBP-built charts and engine outcomes. That measures how
much information the sparse model actually preserves before applying it to
pre-1977 seasons.

The catalog audit should also reject a historical team's special-teams bytes
matching the fictional sample, and should require an explicit shared-baseline
identifier when unrelated historical teams intentionally share special-teams
columns. This prevents the current failure from recurring silently.

--- 2026-11-28 20:45 — Kansas–Missouri clipping confirms the missing 28th game ---

Located the conference game missing from the 27-game observed set used for the
1972 offense/defense inputs: **Kansas 28, Missouri 17** on 1972-11-25 at Columbia,
Missouri. Source: *The Des Moines Register*, 1972-11-26, “Kansas’ Passes Stun
Missouri” (AP):
<https://www.newspapers.com/article/the-des-moines-register-kansas-passes-s/181959713/>.
The clipping is cited by the 1972 Kansas and Missouri Wikipedia schedule tables.
The article opens “BOWL-BOUND TIGERS UPSET, 28-17” — an era term for a team
targeted for a bowl, not evidence for or against this project.

Confirmed team statistics (Kansas / Missouri): first downs 15/14; rushes-yards
43-129 / 48-97; passing yards 259/211; return yards 76/0; passes 16-36-1 /
12-32-4; punts-average 9-27 / 6-31; fumbles-lost 2-1 / 5-3; penalties-yards
7-95 / 2-32; attendance 46,000. Scoring: MU Hill 30 FG; KU Foster 40 pass from
Jaynes (kick failed); KU Helmbacher 27 FG; MU Bastable 67 pass from Cherry (Hill
kick); KU Nelloms 8 run (Helmbacher kick); MU Bastable 15 pass from Link (Hill
kick); KU B. Adams 20 pass from Jaynes (two-point pass failed); KU Jaynes 1 run
(kick failed).

Evidence value: partial `measured-game-logs`. This game supplies real punt
counts and averages (Kansas 9 punts at 27.0; Missouri 6 at 31.0) plus made field
goals and PAT outcomes, in addition to the offensive totals already observed. It
does **not** supply field-goal attempts or misses, blocked kicks, blocked punts,
or any explicit special-teams mishap classification. “Kick failed” and “pass
failed” cannot be read as blocked kicks: the two-point conversion was legal in
college football from 1958, so a “pass failed” entry is a failed two-point try. A
generic failed kick could be a miss or a block and the article does not
distinguish them.

Consequence for the 1972 rebuild: this closes the game-count gap. An eight-team
round robin is 28 conference games; adding this one makes the observed set
complete at 28/28, with every school now at 7 observed games. It still leaves
the eight special-team columns without measured cell-level evidence, so the
sparse-evidence ladder above remains the right model. This is still not
`measured-pbp`. No charts or manifests were changed. The raw scan stays outside
the repository.

--- 2026-11-28 21:10 — 1972 kicking/special-teams source inventory ---

Owner constraint: the special-teams charts do not need to be exact, but every
represented fact must come from real 1972 evidence or an explicitly labeled
era/league prior. No fictional Cedar Valley bytes and no undisclosed authored
numbers presented as measured.

What the chart handler needs, by column (`SpecialTeamsColumn`, verified against
`tools/chartgen/generate.py:1488-1650`):

| Column | Handler input today | 1972 reconstruction need |
| --- | --- | --- |
| `kickoff` | ordinary kick distance sample + touchback/OOB flags | kickoff distance / touchback / OOB |
| `kickoff_return` | ordinary return-yard sample + fumbles + locations | return gains, returns, fumbles |
| `punt` | ordinary punt-distance sample + blocked rate/locations | gross punt distance, blocks |
| `punt_return` | ordinary return-yard sample + fumbles + locations | return gains, returns, fair catches |
| `interception_return` | ordinary return-yard sample + fumbles + locations | INT return gains |
| `field_goal` | per-attempt distance + made/missed + block/fumble | FG makes/attempts, distance mix |
| `extra point` | per-attempt made/missed (`pat_sample`) | PAT makes/attempts |

Observed sources and what each actually carries:

1. **Colorado 1972 season report** (works, PDF, 1 page):
   <https://cu_ftp.sidearmsports.com/custompages/www.cubuffs.com/fls/600/football/season_stats/1972.pdf>
   - Kicking: `PAT Kicks 35-36` / `19-20`; `2-Pt. PAT 1-2` / `2-4`;
     `Field Goals 15-34` / `5-16`; `Punts/Average 43/39.3` / `62/35.0`.
   - Returns: `Punt Returns 34-442` / `19-277`; `Interceptions 21-350` /
     `8-74`; `Misc. (Fum/Blk. FG) 2-17` / `2-41`; `Kickoff Returns 28-416
     (14.9)` / `42-885 (21.1)`; `Total Return Yards 809` / `390`.
   - Per player: `F. Lima ... EP-A 35-36, FG-A 15-34`; `M. Wedman 16 punts,
     635 yds, 39.7 gross, 35.6 net`; `J. Stearns 26 punts, 1038 yds, 39.9
     gross, 31.8 net`; plus a `1/16` team punt line.
   - `BLOCKED KICKS` prints on the same row as an adjacent player column. Text
     extraction renders it as `21`, which cannot be split reliably into CU/opp
     without a rendered-page check. Do **not** cite a Colorado block count until
     that is resolved by eye.
   - This is the only source found that supports a full kicking block for a 1972
     Big Eight team. It is a team/opponent season aggregate, not per-game data.

2. **Iowa State 2026 media guide** (works, PDF, 209 pages), pp. 78-79:
   <https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/isuni.sidearmsports.com/documents/2026/7/7/2026_FB_MediaGuide.pdf?timestamp=20260806083714>
   - 1972 kicking record entries: Tom Goedjen **29 FG attempts, season** (the
     1972 school record at the time); 1972 entries also appear in career FG
     made/attempted and PAT made/attempted lists.
   - Punting: only a top-10 season-average list; no 1972 entry, no punt counts.
   - Kickoff return: Willie Jones 1972, **26.06 average**. Punt return: John
     Schweizer 1970-72 career average only; no 1972 season line.
   - This gives an attempt count and return average, not a makes/misses split or
     a distance mix. Leaderboard entries are not full season tables.

3. **SoonerStats 1972 OU** (works, HTML):
   <https://soonerstats.com/football/seasons/stats-team.cfm?seasonid=1972>
   - Team game table has a `Punts` column that is permanently `- 0.0`, and no
     field-goal, PAT, kicking or return-distance columns. Per-game box scores are
     offense-only. There are no season punting/kicking/field-goal/pat sub-pages
     (all 404).
   - The record book does have `blocked-kicks-oklahoma`, which lists one 1972
     blocked punt (Derland Moore, vs. Texas, returned by Lucious Selmon for TD).
     Punting-season is a top-N leaderboard, not a 1972 season table.

4. **Kansas–Missouri, 1972-11-25** (clipping, see prior comment): per-game punt
   counts/averages (KU 9/27.0, MU 6/31.0), made FGs (Hill 30, Helmbacher 27) and
   PAT results. No FG attempts, misses, blocks or punt distances.

5. **Blocked by access:** NCAA National Collegiate Sports Services archive
   (403, and no Wayback snapshot for the checked URL); Sports Reference (403;
   its own coverage note starts complete special-teams stats in 1976/77); school
   schedule pages for KU/OU (box-score links resolve to 2026 games); Missouri
   document links (HTML redirects); Kansas State media guide (HTML, not PDF);
   Nebraska 1972 schedule (no 1972 box/stats links exposed).

Coverage summary: Colorado = full kicking block + returns. Iowa State = FG
attempts + kickoff-return average. Kansas/Missouri = one measured game's punts
and kicking results. Nebraska, Oklahoma, Oklahoma State, Kansas State = no
kicking evidence found beyond an OU blocked-punt log entry. The offense/defense
28-game observation set still exists only as generated CSV output, not as
committed source rows.

Consequence: the 1972 cohort cannot be rebuilt as `measured-pbp`. It can support
`measured-season-aggregate` for Colorado, a partial aggregate for Iowa State, and
`measured-game-logs` for KU/MU. Everything else must be an explicit shared
baseline or the owner BK/F floor. Cell-level placement (which dice rows carry a
block, a fumble, a long return) is not observable from any 1972 source found and
must stay modeled, not be presented as measured.

--- 2026-11-28 21:20 — proposed generic special-teams evidence handler ---

The current handler is PBP-only: every branch in `generate.py` either consumes
`Event` rows from a normalized individual-play source or raises. There is no
way to express "this column is a real season aggregate" or "this column is a
labeled baseline". That is why the 1972 cohort shipped sample bytes: the only
workable path was to copy a template.

Proposed design: make the special-teams handler take a per-column **evidence
record** instead of reading `Event` rows directly, and add a resolver that fills
each record from whatever tier the source provides. Proposed record:

```python
class SpecialTeamsEvidence(BaseModel-ish dataclass):
    column: SpecialTeamsColumn
    tier: Literal["measured-pbp", "measured-game-logs",
                  "measured-season-aggregate", "modeled-era-prior"]
    # marginal facts actually observed
    count: int | None            # attempts / returns / punts
    total_yards: int | None      # for averages
    made: int | None             # FG/PAT
    blocked: int | None
    per_game_series: list[...] | None
    # shape support
    distance_samples: list[int] | None
    return_samples: list[int] | None
    # provenance
    sources: list[SourceRef]     # url, document, page/row, retrieved date
    shape_prior: str | None      # named era/league prior id, None if measured
    notes: list[str]
```

Resolver rules, one per column:

1. **Field goal**
   - `measured-pbp`: unchanged — per-attempt distance curve.
   - `measured-season-aggregate` (Colorado): write a distance **shape** from a
     named 1972-era prior, then calibrate the curve so that total represented
     mass matches `made/attempts` (15/34), and truncate/extend the maximum
     distance to whatever the source supports. Do not invent a per-distance
     histogram; record `shape_prior` in the receipt.
   - `owner floor`: always add the BK -7 and F -7 rows; if `blocked` is known and
     above the floor, raise the represented block mass and record both the
     source rate and the represented mass.
   - If only attempts are known (Iowa State 29), the make rate must come from a
     prior; mark the column `partially modeled`, never "measured".

2. **Extra point**: `made/attempts` (Colorado 35/36) maps directly to the 30-row
   PAT table. This column needs only a make rate, so a season aggregate is
   sufficient evidence. Add 2-point conversion as a separate recorded fact, not
   folded into the PAT miss rate, because 1972 two-point tries were real attempts,
   not botched kicks.

3. **Punt**: `count` and `total_yards` give the team gross average. Use them to
   anchor the mean of the punt-distance column; take the within-column shape
   from `measured-pbp` of a comparable era if one exists, otherwise a named
   `modeled-era-prior`. Blocked-punt mass comes only from explicit block evidence
   (e.g. the OU log entry); otherwise use zero measured blocks plus the documented
   default, clearly labeled.

4. **Punt return / kickoff return / interception return**: the handler needs
   return **count and total yards** per team, which Colorado provides. Encode the
   mean, use the era prior for the spread, and record the sample size. A
   single game's numbers (KU 76 return yards, MU 0 — which mixes punt and INT
   returns) must not be treated as a season marginal.

5. **Kickoff**: no 1972 source found gives kickoff distance, touchbacks or OOB.
   This column must be `modeled-era-prior` with an explicit shared-baseline id.
   A generic kickoff-distance prior keyed by season is the honest option; the
   current authored bytes are not.

6. **Unmeasured teams**: any team with no evidence for a column gets the shared
   `modeled-era-prior`, never a sibling team's bytes and never Cedar Valley.

Cross-cutting requirements the handler and audit must enforce:

- **Per-column, per-team tier in the receipt.** The generated receipt should
  record, for every team and column, the tier, the source list, the observed
  counts, the requested vs represented mass, and any `shape_prior` id. A column
  that claims `measured-*` without a source ref is a hard failure.
- **No cross-team byte reuse.** Audit rejects a historical team's special column
  matching another team's special column unless both declare the same explicit
  shared `shape_prior` id. This is what prevents the Cedar Valley failure from
  recurring.
- **No silent inheritance.** If the handler falls back from `measured-*` to
  `modeled-era-prior` (e.g. an aggregate with no shape support), it must write
  the downgrade into the receipt and emit a warning; it must not silently
  present prior shape as measured.
- **Marginal-first calibration.** Validate the represented column marginals
  (FG%, PAT%, punt average, return average) against the observed aggregates with
  declared tolerances; do not require cell-level agreement that the sources
  cannot support.
- **Degradation test.** Using a season with full PBP, drop the play-level detail
  and feed only aggregates through the new resolver; the rebuilt chart must fall
  within the declared marginal tolerances of the PBP-built chart and must report
  the lower tier. This is the evidence that the sparse model is honest before it
  is applied to 1972.
- **Loading guard.** The CSV loader/catalog audit should reject a historical
  special column that is byte-identical to the fictional sample or to another
  unrelated historical team's column, unless an explicit shared-baseline id is
  present in the team provenance.

Implementation shape: extract the current `for column in SpecialTeamsColumn` body
into `_special_teams_column(column, evidence, ...)`, keep the PBP branches as the
`measured-pbp` implementation, and add small per-tier adapters that produce the
same `values`/`specials`/`locations` inputs. That keeps the engine, audit and
CSV writer unchanged and confines the change to the generator plus the audit
rule.

Owner decisions resolved the two open questions: use the checked-in
`bb-1972-special-baseline-v1` prior for unmeasured facts, and keep
`measured-season-aggregate`/`measured-game-logs` columns when the receipt and
docs disclose the modeled within-column shape. The original charts remain fair
game for replacement.

--- 2026-11-28 — implementation candidate ---

The candidate replaces only the cloned supplemental and special/PAT sections of
the eight 1972 teams. The offense play columns, defense and `team.yaml` remain
byte-preserved; the published charts therefore keep the original run-first 1972
passing shape rather than inheriting a modern pass distribution. The rehearsal
also treats the Kansas–Missouri 1972-11-25 game as the 28th observed conference
game, while the preserved offense bytes remain the source of their original
encoding.

Tools:

- `tools/chartgen/rebuild_1972.py` performs the selective migration and re-pins
  only the changed 1972 offense/special/provenance files.
- `tools/chartgen/historical_supplemental.py` derives `B`/`QR`/`QT` from the
  team's own offense, using a run-first breakaway tail (21 rushing / 7 passing
  values), rush-derived QR, and pass-loss-derived QT.
- `tools/chartgen/sparse_special.py` implements the evidence ladder, measured
  marginals, named shared prior, owner baseline spice, penalty rows and
  player-facing spacing. The existing PBP generator path is unchanged.
- `tools/chartgen/sources/1972-special.json` records public source facts and the
  per-team evidence tier.
- `scripts/audit_1972_charts.py` checks measured marginals, the BK/F floor,
  per-column distinctness, spacing, all required feature classes, and the
  run-first offense shape. It rejects cloned special columns and a modern
  pass-heavy offense.

Measured/rebuilt marginals (source requested → represented):

- Colorado punt 39.30 → 38.96 yards; punt return 13.0 → 13.09; kickoff return
  14.86 → 15.43; interception return 16.67 → 15.19; PAT 0.9722 → 0.9722.
- Iowa State kickoff return 26.06 → 25.65 (average-only, partially modeled).
- Kansas punt 27.0 → 26.96 and Missouri punt 31.0 → 30.96 (one measured game
  each, partially modeled).
- Colorado field goals 15/34 and Iowa State attempts-only 29 are fitted to the
  named attempt-distance prior; the latter is marked partially modeled.

Acceptance limits: cell-level placement is modeled, not measured. Nebraska,
Oklahoma, Oklahoma State and Kansas State have no team-specific kicking
evidence in the checked sources and therefore use the explicit shared baseline.
The charts remain an experimental reconstruction, not a claim of complete
historical special-teams accuracy. The committed charts are regenerated only
after the scoped audit and catalog gates pass.

Paydirt review before implementation (`/Users/rtulloh/work/paydirt`, HEAD
`7959598`): reviewed its chart allocation/qualification and historical-season
guidance. Adapted the applicable ideas of marginal-first validation, exact
finite-cell mass accounting, explicit modeled-prior receipts, degradation and
clone-rejection controls, and an authoritative upstream regression gate.
Deliberately did not reuse Paydirt's NFL rules, private chart/source material,
or command inventory; Bowl Bound remains the rules authority. This ticket's
PBP branch is unchanged and the sparse branch is explicit about its lower tier.

--- 2026-11-29 — final local verification ---

- Scoped 1972 audit: **8/8 teams passed**, zero failures; all required feature
  classes present, run-first numeric mass on every team, distinct special and
  supplemental columns, BK/F floors, and no fictional-sample byte overlap.
  Strength check is net mass-weighted offense yardage versus the Big Eight
  conference record, Spearman **0.663** (declared minimum 0.60). It is a coarse
  external sanity check, not a historical fit target.
- Published catalog audit: **179 teams passed**, including pinned bytes, strict
  loading, and the field-goal floor.
- Focused chartgen/audit/loader/release suites: **107 passed** in 11.34 s
  before the final expectation-record refresh, then **107 passed** in 12.16 s
  after it. The new regression asserts the eight 1972 audit records exactly
  equal the shipped chart facts and that the 171 reviewed 2002/2007 defense
  facts remain unchanged.
- Real-engine 1972 season smoke: **8/8 games passed**, 0 failed, with 34 field-goal
  attempts reconciled (`BK 0`, `F 1`, `NG 0`, numeric 33). The sample is a
  deterministic playability check, not a historical schedule calibration.
- `ruff check .`, `ruff format --check .`, `git diff --check`: passed.
- Local browser preview refreshed from the final candidate bytes. The preview
  confirms `QR` on Nebraska row 18 (`Drop Back`) as a normal unfilled cell with
  printed `QR`, forwarded to supplemental QR row 18 value `9`.

The combined full candidate audit still stops earlier on the pre-existing
`2002/alabama` reviewed-baseline mismatch (`INT 0` and `DATA-072` defense
semantics). That is outside DATA-074 and was not rebased or papered over here;
GitHub full regression remains authoritative. Historical fit remains
**UNVERIFIED**: cell-level placement and the four teams without team-specific
kicking evidence use the disclosed shared baseline.

--- 2026-11-29 — reviewed runtime identity re-pin ---

- The first DATA-074 push (`2b9ae68`) failed GitHub's shared pre-regression
  `engine_identity()` check before any shard ran. The two generator files edited
  by `29a4043` (`tools/chartgen/generate.py` and
  `tools/chartgen/sparse_special.py`) had final bytes different from the
  contract pins written earlier in that commit, so
  `reviewed research attested source differs` was a genuine stale-pin failure.
- Re-pinned both tool files in
  `tools/chartgen/research-runtime-contract.json`, updated
  `REVIEWED_CONTRACT_SHA256` in `tools/chartgen/current_runtime.py`, and left
  every engine and unrelated runtime pin untouched. The contract digest is now
  `a6eeced78db9f9877cfb841011e2300fadd6a451bbc2b263304377c8a3f6f79b`.
- The exact CI preflight
  `.venv/bin/python -c "from tools.chartgen.refine import engine_identity; engine_identity()"`
  passes locally. Focused runtime/1972 tests: **36 passed**. `ruff check .`,
  `ruff format --check .` and `git diff --check` pass. No chart bytes changed.

--- 2026-11-29 — real-engine strength calibration ---

- Fixed the scoped audit's hard-coded conference table. It now reads
  `tools/chartgen/sources/1972-scoring.json`, which records Sports Reference's
  published post-reversion records (Nebraska 5-1-1, Oklahoma 6-1-0, Colorado
  4-3, Oklahoma State 4-3, Missouri 3-4, Iowa State 2-4-1, Kansas 2-5,
  Kansas State 1-6). The audit's offense-yardship Spearman rises from the
  previously miscompared **0.663** to **0.731**, above its declared 0.70 floor.
- Added `scripts.calibrate_1972_charts`, a committed real-engine calibration
  tool. It plays a generated, balanced 14-games-per-team schedule for eight
  seasons (448 games, master seed 20311031 through 20311038) with baseline
  coaching and regulation rules, then compares simulated win percentage,
  points for and points against with the published 1972 facts. Measured:
  win percentage Spearman **0.862** (floor 0.70), points for **0.929**
  (floor 0.80), points against **0.929** (floor 0.80). All 448 games passed.
- Team-level residuals are disclosed rather than tuned away. The largest
  misses are Nebraska at 30.8 simulated points per game versus 41.8 published
  and 14.4 allowed versus 8.1, and Missouri at 15.1 versus 18.3. Iowa State's
  simulated win percentage (0.607) overstates its published 0.357; the offense
  still lands near its source scoring (26.2 versus 26.6). These are reported
  as limitations of the historical reconstruction and the generated schedule.
- The calibration run is a strength sanity check, not a historical-slate fit.
  It uses the real engine and coaching, but not the actual 1972 opponents or
  game dates. Detailed per-game logs remain under ignored `private-data/`; the
  committed report contains only aggregate metrics and declared thresholds.

- Paydirt review for this calibration phase (local `/Users/rtulloh/work/paydirt`,
  HEAD `749f1a7`): reviewed `docs/chart-calibration.md`,
  `paydirt/chart_allocation_gate.py`, `paydirt/chart_tactics_audit.py`, and
  `paydirt/chart_release_gate.py`. Adapted the applicable principles: a frozen
  evidence identity, independent physical-mass checks rather than trusting the
  generator's selector, declared strength ordering, real-engine observation,
  and a gate that refuses to certify from a screening pilot. Deliberately did
  not reuse Paydirt's NFL rules, profiles, team data, private audits, or its
  release-gate command inventory; Bowl Bound's engine, chart model and public
  data policy remain authoritative.
