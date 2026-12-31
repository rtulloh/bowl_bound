# AGENTS.md — Bowl Bound Development Guide

This guide is adapted from Paydirt's development guidance for the Bowl Bound project. It replaces Paydirt-specific NFL, Excel-import, release, and full-season requirements with Bowl Bound-specific rules, PDF-import, and privacy requirements.

## Project overview

Bowl Bound is a Python implementation of the Bowl Bound college-football board game. Its game engine is the authoritative source for all football decisions. The web application displays engine-provided state and outcomes; it must not interpret chart values or reimplement rules.

The project is intentionally separate from Paydirt. Reuse selected ideas or components only after verifying they fit Bowl Bound. Do not add a runtime dependency on the Paydirt repository.

The canonical roadmap is [docs/dev-notes/project-plan.md](docs/dev-notes/project-plan.md). Work in independently testable milestones, and stop for review and a commit at every completed milestone.

## Required workflow

### Consult Paydirt before every phase or milestone

At the start of every phase or milestone, consult the local Paydirt repository
for relevant implementation, architecture, tests, documentation and lessons learned
before planning or implementing the work. Record the references reviewed and the
applicable findings in the Bowl Bound phase/milestone notes, including what will
be adapted or deliberately not reused and why. If Paydirt is unavailable or has
no relevant material, document that limitation explicitly rather than skipping
this step silently.

Treat Paydirt as design input, not Bowl Bound authority: verify every reused idea
against Bowl Bound rules, architecture and privacy requirements. Do not inherit
NFL behavior, copy private team data or add a runtime dependency on Paydirt.

### Use EverythingMemory as the project knowledge store

Consult EverythingMemory before planning or changing work that may have prior
decisions, findings or validation history. Record durable decisions,
implementation and calibration outcomes, open risks and verification identities
as concise records, and link evolving facts to earlier records instead of
relying on chat history. Keep private charts, raw historical source data,
credentials and ignored local audits out of memory; cite public-safe paths and
digests only.

### Test-first behavior changes

For every bug fix and new behavior:

1. Write self-contained tests first, using synthetic charts and fixtures.
2. Run the tests against the unchanged implementation and demonstrate the expected failure where meaningful.
3. Implement the smallest correct change.
4. Run focused tests and relevant cumulative regressions.
5. Explain every changed expectation; never weaken assertions or add skips merely to pass.

For documentation, metadata, scaffolding, or initial file creation, run applicable existing checks without inventing artificial behavioral tests.

If a meaningful regression cannot be written, explain the limitation and obtain approval before changing production behavior.

### Calibrate chart generation as part of the work

Calibration and measured precision validation are required parts of chart-generation
work. Include them when adding or regenerating a cohort, or changing its source
normalization, fitting, allocation, profiles or simulation context. Do not treat
successful generation, loadability or the structural chart audit as completion,
or defer calibration until the owner requests it.

A bounded chart fix is not regeneration or recalibration. When a change touches
only a few named teams or cells and proves every other chart byte is unchanged,
skip full calibration and the full qualification audit: run the catalog-only
audit, targeted loader/generator tests and per-team expectation updates for the
touched teams only. Full calibration and the full qualification audit are
required for cohort regeneration/recalibration or changes to source
normalization, fitting, allocation, profiles or simulation context. See
[release-audit scope](docs/generated-chart-audits.md#release-audit-scope).

For regeneration and recalibration, the required regime is:

- Measure the neutral/current baseline against source statistics. Declare the
  metrics, tolerances, sample size and bounded experiment before tuning; inspect
  both pooled and individual-team rushing, passing and other affected outcomes.
- Diagnose residuals, change only justified model parameters, and preserve prior
  candidates and failed measurements. A neutral setting can qualify; calibration
  does not require changing a coefficient. Never change football rules, source
  facts, targets or tolerances merely to improve fit.
- Freeze the selected setting, then compare baseline and candidate on matched
  fixtures with unused simulation seeds and the same engine/coaching context.
  Validate the complete selected cohort, source/event accounting, scoring, clock,
  statistics, traces, replay and legal coaching. A passing screening pilot alone
  does not qualify the cohort.
- Independently reproduce the selected chart hashes and run the applicable full
  regression gate. Record profiles, source/code identities, commands, samples,
  uncertainty, team-level misses and limitations in the ticket and milestone
  notes; keep detailed historical evidence private.
- Report failed bounds and unverified historical fit explicitly. Unused simulation
  seeds are not held-out historical data, and previous release exceptions do not
  qualify a new cohort. If no setting qualifies, report that result rather than
  calling the charts release-ready. Revalidate affected evidence after changes.

Follow the [mandatory calibration workflow](docs/chart-generation.md#mandatory-calibration-and-acceptance).
The [human-run recipe](docs/chart-calibration.md) supplies copyable commands and
examples using the public tools, without private agent scripts or AI assistance.
Documentation-only changes require the applicable documentation checks, without
regenerating charts or claiming fresh calibration.

### Commit message prefixes

Every Git commit subject must start with the release or milestone identifier
followed by `: ` and a concise description:

- For work assigned to a release, use its exact target tag, for example
  `v1.0.0: validate release artifacts`.
- For work without an assigned release tag, use its canonical milestone
  identifier, for example `milestone 45: measure short-yardage coaching impact`
  or `milestone 34a: validate generated chart outcomes`.

When both are known, prefer the release tag and record the milestone in the
commit body. Apply this convention to every commit, including intermediate
changes, fixes, documentation, merges and reverts.

### Milestone commits

Each project-plan milestone must end with:

- documented acceptance criteria satisfied,
- a focused test run,
- applicable cumulative checks,
- documentation updates, and
- a dedicated commit using the release or milestone prefix required above.

Do not mix unrelated work into a milestone commit. Do not start the next milestone until the current milestone is reviewed and committed.

### Independent code review

For nontrivial changes, request a separate read-only Codex review after author
self-review and focused validation, and before the milestone is considered
complete. Use the installed review profiles from the repository root:

- `codex --profile review-kimi review --uncommitted` (preferred for multi-file,
  behavior-changing, or ongoing branch work),
- `codex --profile review-mistral review --uncommitted` (routine, small,
  documentation or test-only diffs),
- `codex --profile review-opus review --uncommitted` (only when deep
  architecture, statistical modeling, or ambiguous debugging justifies the
  cost).

Use `--base main` for a branch review or `--commit <sha>` for a specific commit.
Prefer a reviewer model different from the implementing model. Give the
reviewer a bounded, read-only prompt: read `AGENTS.md` first, inspect the
changed files, callers and relevant tests, do not edit files, and return only
severity-ranked actionable findings with `file:line`, failure scenario and
recommended fix; if none are found, state that and list residual risks or
validation gaps.

Triage every finding against the code and tests. Fix confirmed defects with a
failing-first regression, rerun affected checks, and repeat the review after
substantial revisions. Record accepted findings, rejected suggestions and
residual risks in the milestone or change summary. Reviews supplement
test-first development, local validation, CI and owner review; they do not
replace them. Never include private charts, raw historical source data,
credentials, ignored local audits or private logs in a review prompt or diff.

### Issue tracking

Create or update a [GitHub issue](https://github.com/rtulloh/bowl_bound/issues)
for every reported problem when it is reported, even if it is fixed immediately
during the same work session. Do not leave quick fixes untracked.

Track all new and existing work in
[GitHub Issues](https://github.com/rtulloh/bowl_bound/issues), following
[issue tracking guidance](docs/issue-tracking.md). Use the
[BowlBound planning project](https://github.com/users/rtulloh/projects/2) for
release planning and prioritization; Project 1 belongs to Paydirt. Do not create
local tickets under `docs/dev-notes/issues` or regenerate a local index. Assign
exactly one priority label (`priority:high`, `priority:medium` or `priority:low`)
and a canonical project-plan milestone. Keep evidence synthetic/public-safe.
Review assigned issues during milestone acceptance; record tested commits and
validation before marking implementation complete, and required play-test
confirmation before closing. Preserve migrated legacy IDs for traceability.

## Privacy, team data, and source provenance

Historical team PDFs, converted team data, detailed import reports, game saves, and local play/audit logs are private by default.

- Keep private material in ignored paths such as private-data/. Converted historical team files live under seasons/<season>/<team>/team.yaml with CSV charts and remain ignored/unpackaged. Only the original fictional Cedar Valley and Harbor Tech bundles under seasons/2007/ and their synthetic provenance are narrowly allowlisted as public CC0 sample content. With explicit owner approval on 2026-10-29 (DEV-042), this includes exactly those two teams' original fictional roster.json and roster-sources.md files; all other rosters remain private and excluded.
- Never commit, publish, or export historical charts without separately established rights and explicit current approval. The owner directed on 2026-10-26 that Ohio State and Miami remain unpublished in game/release packaging; preserve local charts but exclude them from GitHub release artifacts and runtime bundles (see docs/ATTRIBUTION.md and DEV-012). Release packaging must use an exact sample allowlist, never copy the entire local seasons/ tree.
- Public unit tests use only synthetic charts and fixtures.
- Local import verification may use OSU/Miami data, but must live outside ordinary test collection and must not make CI depend on private files.
- Preserve PDF source provenance: source hash, filename, page, position, original text, and background color.
- Never silently convert an ambiguous or missing PDF cell into a zero-yard result.

On 2026-11-05 the owner explicitly authorizes Alpha 6 distribution of the reviewed
116-team generated 2007 statistical cohort. This narrow exception covers exactly
the 464 chart files and 116 generated virtual-cell provenance CSVs pinned in
`release/manifest.json`, under the source attribution and scope recorded in
`docs/generated-charts.md`. It relies on SportsDataverse's published CC BY 4.0
data-release grant for these generated statistical transformations, not its MIT
software license or a blanket clearance of upstream content. Source narratives,
private PDF/imported benchmark charts, historical rosters, logos, caches and detailed
audits remain excluded. Generated 2007 Ohio State/Miami outputs are distinct from
the private 2002 imported charts excluded above. Do not copy the seasons tree or
broaden the exact manifest without separate review and approval.

The PDF importer is a development tool, not a runtime engine dependency. Initially support only documented digitally generated layouts; fail clearly on unsupported scans or layouts.

On 2026-11-17 the owner explicitly directs committing and pushing the selected
55-team generated 2002 cohort and its reviewed commentary rosters. This narrow
exception covers exactly the 275 generated chart/provenance files and 110
roster/source-note files individually pinned in `release/manifest.json`.
Use the validated shared `run_yards_scale=1.15` outputs; the published 2007
cohort stays unchanged. The 2002 inputs have a separate factual-statistics
lineage, not the 2007 SportsDataverse grant; retain the scoped attribution and
limits in `docs/ATTRIBUTION.md` and `seasons/GENERATED-LICENSE.md`.
Original PDF-imported charts, source narratives, PDFs, logos, acquisition
caches, saves and detailed audits remain excluded. This approval grants no
wildcard exception for other seasons, rosters or files.

On 2026-12-30 the owner explicitly authorizes committing, pushing and releasing
the updated 1972 Big Eight defense chart expression and the eight-team 1984
Big Eight aggregate cohort for player testing. This narrow exception covers
exactly the 40 1972 and 40 1984 generated chart/provenance files pinned in
`release/manifest.json`. Retain the 1984 aggregate-source, modeling and license
limits in `docs/ATTRIBUTION.md`, `docs/generated-charts.md` and
`seasons/GENERATED-LICENSE.md`. The 1984 generation manifest, raw Sports
Reference pages, historical rosters and detailed audits remain excluded. This
approval grants no wildcard exception for other seasons, rosters or files.

## Architecture principles

### Engine is source of truth

1. All Bowl Bound rules, state transitions, timing, scoring, statistics, penalties, and overtime behavior live in the engine.
2. The API adapts engine state; it does not decide game behavior.
3. The frontend displays labels, legal actions, results, and traces provided by the backend.
4. Commentary and result descriptions originate in the engine.
5. AI selects from legal engine actions but never duplicates rule enforcement.

Avoid these anti-patterns:

- Parsing prose in the UI to determine football results.
- Recalculating field position, possession, down, distance, or score in the UI.
- Interpreting raw chart colors or strings outside importer/chart-normalization code.
- Giving the AI hidden state or chart behavior different from human-controlled play.
- Subclassing a large Paydirt engine and scattering Bowl Bound exceptions through inherited NFL behavior.

### Separation of chart processing from rules

- **Importer:** PDF geometry, text, colors, source evidence.
- **Chart model:** normalized semantic cell facts and validation.
- **Engine:** dice, priority resolution, supplemental outcomes, rules, state, and statistics.
- **Presentation:** display only.

A cell's PDF color is converted to an explicit fact at import time. The engine consumes the fact, not PDF rendering information.

## Bowl Bound implementation rules

- Use Bowl Bound exact dice distributions: enumerate all 216 offensive and 36 defensive combinations in tests.
- Preserve both the called play and resolved play classification, especially for Option to SOP/BLP, B, QR, and QT branches.
- Keep chart traces structured and complete: show consulted rolls/cells without inventing rolls that did not occur.
- Implement penalties, timing, optional rules, and overtime from an explicitly approved Bowl Bound rules profile. Do not inherit NFL behavior by default.
- Retain imported source tokens such as DEF5X in provenance; apply Bowl Bound interpretations through named rules policies.
- Treat advanced options as separate, documented, testable milestones. Unsupported options must remain unavailable rather than partially simulated.

## Style and organization

- Python 3.10+ and full type hints for function parameters and returns.
- Use dataclasses for simple data models; use enums for bounded rule concepts.
- Classes use PascalCase; functions and variables use snake_case; constants use SCREAMING_SNAKE_CASE.
- Use relative package imports.
- Prefer specific exceptions and actionable error messages; never use bare except.
- Use Google-style docstrings for public classes/functions where behavior is not obvious.
- Keep tests under tests/, mirroring production modules where practical.
- Keep maintained guidance under docs/; development notes and investigations belong only in docs/dev-notes/.
- Keep README.md concise and link to detailed canonical documents.

## Validation expectations

Until project tooling is created, document the exact commands run in each commit summary. The future full regression gate will include, as applicable:

- Python unit and integration tests with coverage of at least 75% (`pytest --cov`; branch coverage, enforced by `fail_under` in pyproject.toml),
- linting and formatting checks,
- importer synthetic-fixture tests,
- backend/API tests,
- frontend unit tests and production build,
- browser tests using the real engine,
- deterministic complete-game simulations, and
- AI play-selection audits.

A completed game is not sufficient evidence by itself. Reconcile scoring, state transitions, clock behavior, statistics, and structured traces. AI validation must review call distributions, repetition in comparable situations, and legal-decision fallbacks, not merely final scores.

Before any push, run the established full regression gate for the project. Do not hide skips or warnings; report them clearly.

## Documentation maintenance

Update documentation in the same change as any modification to gameplay, chart semantics, importer format, API contract, AI/coaching, controls, dependencies, packaging, or installation. If no documentation update is needed, state why in the change summary.

When changing documentation links or structure, update references and verify examples against synthetic data or authorized public materials.

## Releases and publication

- Do not add a GitHub remote or publish project material without explicit approval.
- Review tracked files and history for private charts, PDFs, reports, and saves before publication.
- Preserve release tags as immutable history; increment rather than delete/reuse a tag.
- Use synthetic demonstration teams if historical team-chart distribution rights remain unresolved.

### Verify published browser and source releases

After publishing a release, verify the actual hosted browser bundle and the
published source tag. Require matching manifest and archive digests, the
released manifest's exact team catalog in the browser game and season playtest,
game startup, real engine/save checks, error-free browser logs and normal page
reload. Verify that a fresh source download of the published tag can set up its
Python environment, run the CLI with the exact catalog, and save/load a
synthetic game. Current player support is the hosted browser edition or a source
download with CLI play; historical release tags and their existing assets remain
unchanged.

Keep success/failure receipts, logs and browser evidence. Record unavailable
targets as gaps. Never silently waive a failed check, rebuild in place of testing
published bytes, or delete/reuse a release tag to repair it. See
[release validation guidance](docs/dev-notes/release-builds.md).
