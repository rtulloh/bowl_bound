# Team catalog: generated teams, fictional samples and private imports

These two fictional Bowl Bound teams are **public and redistributable**, with
complete chart files, fictional commentary rosters and synthetic provenance checked into this repository:

- `2007/cedar-valley/`: run-oriented Cedar Valley
- `2007/harbor-tech/`: pass-oriented Harbor Tech
- Each team's `roster.json` and `roster-sources.md`: original fictional names and CC0 provenance
- `2007/provenance/cedar-valley.csv` and `harbor-tech.csv`: synthetic chart source evidence

All original sample content is dedicated under [CC0-1.0](SAMPLE-LICENSE.md). The
teams contain no historical charts, PDFs or player data. They use the supported
2007 rules profile, not an unsupported current-year profile.

The ordinary web backend discovers these teams automatically with
`.venv/bin/python -m backend --seasons seasons`. A fresh checkout needs no import
step. To restore missing chart files or generate a separate chart catalog, run
`.venv/bin/python -m bowl_bound.sample_teams [--seasons /path/to/catalog]`.
This chart recipe does not generate roster files; reuse the two published
fictional rosters when copying the samples. Conflicting owner edits are never
overwritten. Do not restart a running server
without saving its games first.

Alpha 6 also explicitly tracks 116 generated 2007 statistical teams under
[CC BY 4.0](GENERATED-LICENSE.md). Their 464 chart files and 116 generated virtual
provenance CSVs are individually hash-pinned in `release/manifest.json`; no
historical rosters are included. Alpha 8 corrects the neutral defensive-formation
profile with disclosed experimental yardage tradeoffs while preserving source,
nondefensive and OOB facts. Read [generation and limitations](../docs/generated-charts.md).
Private imported charts, other seasons, historical/other rosters, source PDFs,
saves and detailed game records remain private and ignored. See [the sample guide](../docs/sample-teams.md) for tests and outcome coverage.

The release manifest pins **179 generated teams** across 1972, 2002 and 2007
plus the two fictional samples, for **181 playable teams**:

- 116 generated 2007 teams under CC BY 4.0, without historical rosters;
- 55 generated 2002 teams with reviewed commentary rosters and source notes;
- eight generated 1972 Big Eight teams with reviewed commentary rosters and
  source notes.

The local source checkout may also contain eight 1984 Big Eight aggregate
approximations with declared source hashes, missingness and calibration
evidence, but no historical rosters or verified 1984 schedule template. They
are not listed in `release/manifest.json` and are not included in release or
browser bundles; publication remains pending the owner's explicit approval.

See [generation and limits](../docs/generated-charts.md) and the source-checkout
[pre-PBP workflow](../docs/pre-pbp-charts.md). These are statistical
reconstructions, not charts imported from PDFs or complete historical
schedules. Only the exact manifest files are eligible for public tracking;
other local historical resources stay ignored.
