---
id: DATA-077
title: Supply optional per-team offensive personality for coaching play selection
status: open
priority: Medium
milestone: '21'
created-at: 2026-11-29
resolved-at: null
closed-at: null
tags:
- coaching
- team-data
- schema
links:
- AI-041
commits: []
---

## Description

GitHub issue: [#354](https://github.com/rtulloh/bowl_bound/issues/354).

Team chart files carry no offensive personality or play-selection tendency. The only non-rating team attribute is `defense_chart_markers` (W/FBO/SPBO/XWC), and `power_rating` is the fixed local placeholder 200.0 for every generated team (team_csv.py:27, documented as local-only-placeholder).

The charts encode per-play outcome distributions with a fixed 216 faces per column, so they cannot represent play-calling volume. Across 118 generated 2007 teams, chart run share spans only 57.5%-73.7% (mean 67.4%, stdev 2.57%), and the top of that range is not the run-heavy programs (Florida International, Washington, Arkansas State, Army, Kent State). Pass-heaviness is partly recoverable; run-heaviness is not recoverable at all. This loses a defining historical attribute, for example 2007 Navy at 61.8 carries per game versus 2007 Texas Tech at 246 carries for the season.

Related: AI-041 tracks the coaching defect that currently tries to infer tendency from chart efficiency instead of declared data.

## Chart edition survey

Bowl Bound chart vocabulary is stable across every edition we can inspect, so this gap
is about missing volume data, not about play names or chart schema:

- Mays (`maysfootball.com`) publishes 2004 through 2025 sets covering all FBS teams and
  states the charts are "fully compatible with all previous versions" of the Avalon Hill
  and Sports Illustrated games. Every set inspected keeps the same labels: columns 1-9
  Line Plunge, Counter, End Reverse, Draw, Option, Screen, Sprint Out, Boot-leg, Drop
  Back; supplemental QT/QR/B; the fumble row; and the kickoff, punt, return and
  field-goal sheets.
- Later editions change cell notation, not plays. Legacy compound forms such as `F+4`,
  `F-2` and `19*` in 2005 samples give way to uniform `INC`, `INT n`, `TD`, `F+n`, `PI n`,
  `OFF5`/`OFF10` and `DEF5`/`DEF5X`/`DEF15`. Black cells for incompletions and white
  blanks for no gain are used consistently, and our normalization already encodes both
  (white blank maps to `NO_CHANGE`, black to `INCOMPLETE`).
- Scheme change appears only as column shape. A 1972 chart is run-heavy; a 2025 Miami
  chart carries most of its mass in the passing columns and leaves parts of Plunge,
  End Reverse and Boot-leg black. No era requires additional chart columns.
- Data Driven Football is the Paydirt/NFL-format line and publishes no college charts. It
  is a methodological reference for chartmaking, not a Bowl Bound edition lineage.
- Grey Dog Software's *Bowl Bound College Football* is an unrelated video game. Its
  missing shotgun and spread playbooks are that engine's limitation, not evidence that
  chart vocabulary changed.

Consequence: volume and tempo cannot be recovered by adding play columns. They must come
from declared team data, which is what this ticket proposes.

## Resolution / verification

- Add an optional, versioned team personality record with a bounded vocabulary (for example run/pass lean, option reliance, tempo) and a documented provenance policy.
- Legacy team files load unchanged; a missing record means no declared tendency rather than a fabricated neutral or a silently inferred value.
- Validation rejects out-of-vocabulary values, inconsistent combinations and missing provenance; round-trip load/save tests cover teams with and without the record.
- Coaching consumes a declared tendency only when present; behavior without a record is unchanged; update docs/coaching.md and docs/team-bundle.md. Committed tests use synthetic fixtures only and no private historical data.

## Comments

--- 2026-11-29 00:00 ---
Created with scripts/create_issue.py. Keep evidence public-safe.
