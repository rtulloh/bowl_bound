# Milestone 34b — Recent-season chart expansion

Status: planned. Owner requested a separate ticket on 2026-11-05 to generate
more recent college seasons, probably working backward from 2025. Track
[DATA-037](https://github.com/rtulloh/bowl_bound/issues/100); this does not expand the current Alpha 6
chart-release cohort or complete M34a calibration.

## Sequence and acceptance

Start with 2025, then 2024, 2023 and earlier years. Report source coverage gaps
and per-team exclusions instead of silently changing the order or quality gates.
Reuse the reviewed individual-play generation methodology, preserving source
hashes, terms/attribution review, generator configuration and accepted output
provenance. Keep raw caches, private reference charts and detailed audit evidence
outside publication and ordinary public tests.

Benchmark charts may be unavailable. Establish confidence from supported
real-season evidence, explicit source-fitted versus held-out comparisons, finite
chart diagnostics and deterministic multi-seed full-game/season audits. Reconcile
scoring, clock, statistics, traces and strict save/replay; report outliers and
limitations without claiming historical calibration from completed games alone.
Use year-appropriate team identities, conference/schedule/postseason metadata and
supported engine rules; expose approximations instead of inheriting 2007 BCS
behavior silently. Review each season before separately approving its release.

## Paydirt consultation

Reviewed local `tests/run_full_season.py` before this planning pass. Adapt its
seeded real-engine/CLI exercise, reconciled period/final/scoring totals and clear
statement that a generated schedule or postseason is a regression simulation.
Do not reuse 1983 NFL membership, schedule, tiebreakers, bracket, team data or
runtime imports. Bowl Bound's own generation contracts, college season metadata
and approved engine policies remain authoritative. No production behavior or
new-year charts are implemented by this planning ticket.

## Paydirt v1.14.0 consultation (2026-12-26)

Reviewed local Paydirt tag `v1.14.0` (`6a45295`), its release issue list
(#266 and #303-#307) and the corresponding chart-generation notes. Paydirt's
generated 2025 charts are explicitly diagnostic (`fit_accepted: false`), and
the release records full source-certified qualification as open. They are not
Bowl Bound inputs, benchmarks or evidence that a 2025 cohort is qualified.

Adapted findings:

- distinguish blocked-kick/punt muffs from credited fumbles and preserve
  ordered compound fumble chains (`DATA-080`, `DATA-081`);
- add a shared fail-closed gate for exact team/season inventory, schedule/week
  coverage, official team totals and league offense/defense reconciliation
  (`DATA-082`);
- add a repeatable advisory season-ranking receipt with raw and
  opponent-adjusted profiles, repeated-season distributions, pace-inclusive
  volume diagnostics and verified projection-code provenance (`DATA-083`).

Deliberately not reused: Paydirt's NFL rules, 2024-2026 NFL dynamic kickoffs and
onside policy, both-possession NFL overtime, private source/chart data,
coefficients, thresholds and runtime dependency. Bowl Bound 2025 support still
needs its own approved college rules profile plus removal of the hardcoded
2002/2007 acquisition/generation and 2023 engine-season caps tracked in
DATA-037. No new-year chart or production behavior was added by this audit.
