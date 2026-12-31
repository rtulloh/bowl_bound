# Release preparation and browser/source verification

This is maintainer guidance, not player release notes. No command below creates
a GitHub remote, tag or public release. Current player support is the hosted
browser edition or a source download with CLI play. Historical release tags and
their existing assets remain immutable. Historical milestone, release and
ticket notes are preserved as evidence and may describe the retired local
distribution.

## Running the full regression locally

Create the project environment once, then run the gate from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,web,pdf]'
.venv/bin/python scripts/run_full_regression.py
# Alternative module invocation:
.venv/bin/python -m scripts.run_full_regression
```

Before the expensive hosted Python regression, CI verifies the reviewed generator
runtime identity. Version bumps also change a pinned engine metadata file;
review and update its immutable source contract explicitly, following
[runtime identity guidance](#reviewed-chart-generator-identity).
Failure is not waived or treated as successful qualification.

The runner performs the same checks as `.github/workflows/tests.yml`: Python
tests/lint/format/dependency checks, frontend install/tests/build, generated
chart catalog audit (`--catalog-only`), and real-engine Playwright tests. Run
the full qualification audit separately when charts or their model change. It prints each command, elapsed
time, and a final pass/fail/skipped table. It stops at the first failure by
default; use `--keep-going` to collect all failures. `--report PATH` writes a JSON
summary, and `--skip-frontend`, `--skip-e2e`, `--skip-chart-audit`,
`--skip-python` and `--no-install` provide intentional partial runs.
`--python-workers N` runs only the Python-test step under xdist with
`--dist=loadgroup`, preserving the shared-state groups. It is an opt-in local
speedup; the default stays serial and the hosted GitHub workflow remains the
authoritative full gate. On the current M5 development host, the full Python
suite measured about 29 minutes serial and about 5-6 minutes at 6-10 workers.

Dependency vulnerability auditing runs separately in
`.github/workflows/dependency-audit.yml` (**Dependency audit**). It retains the
complete npm JSON for 14 days and uses `scripts.check_frontend_audit.py` to reject
every reported vulnerability and any malformed, incomplete or contradictory
audit response. The expired DEV-087 waiver was removed on 2026-12-28 after the
frontend dependency refresh produced a zero-finding graph. The local full-regression
runner excludes this separate check; run
`.venv/bin/python -m scripts.check_frontend_audit --report /tmp/bowl-bound-npm-audit.json`
independently. Require its successful exact-commit hosted result before publishing
this release. See [dependency security](dependency-security.md) for the current
policy and historical waiver evidence.
Local Python tests run without coverage for speed. Run `pytest --cov` as part
of individual changes; the upstream CI gate enforces the 75% `fail_under`
threshold.

The hosted Python command uses four `pytest-xdist==3.8.0` workers with
`--dist=loadgroup` and retains combined branch coverage and the same 75% floor.
Only the wheel-building tests share the `checkout_wheel` group, because they
write shared checkout build state. Independent generator cases run across workers.
The development pins are pytest 9.1.1 and xdist 3.8.0: pytest 9.2.0 currently
breaks group scheduling ([upstream report](https://github.com/pytest-dev/pytest-xdist/issues/1407)).
The source job retains its 240-minute bound and prints its 25 slowest tests; that
bound is not a performance acceptance target. Run the same Python coverage
command locally:

```sh
.venv/bin/python -m pytest --cov --cov-report=term-missing -n 4 --dist=loadgroup --durations=25 -q
```

The local runner above keeps its serial, no-coverage default. To diagnose slow
Python cases without rerunning other groups, use the explicit command above;
that diagnostic alone does not replace the complete regression gate. See the
[xdist scheduler](https://pytest-xdist.readthedocs.io/en/stable/distribution.html)
and [combined coverage](https://pytest-cov.readthedocs.io/en/latest/xdist.html)
documentation for the upstream execution model.

`--python PATH` selects the project interpreter (default `.venv/bin/python`).
`npm ci` and `npx playwright install --with-deps chromium` need network access
on a cold machine; the remaining checks run against local dependencies. The
generated chart audit and browser fixtures are written under temporary
directories and are removed when the run ends.

## Stage and verify the browser bundle

The browser edition is a static Vite build plus the pinned Python/Pyodide archive
described in [browser-only Bowl Bound](../web-game.md). Use the Node/npm versions
pinned by the workflow and `frontend/package.json`:

```sh
npm --prefix frontend ci --ignore-scripts
npm --prefix frontend run build:browser
.venv/bin/python -m scripts.build_browser_bundle \
  --include-release-teams --output frontend/dist-browser/browser
.venv/bin/python -m scripts.build_browser_bundle \
  --verify-root frontend/dist-browser/browser
```

For a sample-only local build, omit `--include-release-teams`. A release bundle
selects exactly the charts, provenance and reviewed rosters pinned in
`release/manifest.json`. `scripts/release_package.py` validates the manifest
allowlist, symlink safety, complete team groups, exact sample hashes and all
listed input files before staging. Private charts, PDFs, detailed audits, saves,
node_modules and development tooling must never enter the bundle.

`scripts/build_browser_bundle.py` downloads and hash-checks the pinned Pyodide
runtime when no local runtime directory is supplied, then writes
`browser/manifest.json`, `browser/python.zip` and the runtime files. The
`--verify-root` pass rechecks the archive manifest, every pinned team hash and
the generated Option-column floor (each generated team needs SOP and BLP in
Play 5). Run the browser E2E suites against the staged site before publication:

```sh
npm --prefix frontend run test:e2e:browser
```

The hosted game and season playtest each load their own `browser/python.zip` and
`browser/manifest.json`. Rebuild with `--include-release-teams`, replace both
deployed copies when the frontend or pinned Python archive changes, and compare
the deployed archive digest with the verified local receipt. Preserve the
directory structure when deploying under a subpath.

## Source download and CLI release checks

The source tag must contain the complete checkout, the generated and fictional
team catalog pinned by `release/manifest.json`, and the public documentation.
From a fresh checkout of the published tag, verify that the documented setup can
create a virtual environment, install the package, list both fictional samples
and every pinned generated team, start a synthetic CLI game, and save/load it.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m bowl_bound --list-teams
.venv/bin/python -m bowl_bound --play -d medium --compact
```

Source downloads and the hosted browser edition use the same engine, rules and
team files. Do not rebuild or replace an already published tag to repair a
failed check; increment the release instead.

## Verify public release visibility

After publishing, verify both the direct release URL and the rendered repository
Releases panel. When the owner expects the new release featured there, check
that `gh api repos/rtulloh/bowl_bound/releases/latest --jq .tag_name` returns its
tag. Keep the tag and its verified asset inventory immutable when correcting
visibility flags. Verify the deployed browser page loads the same manifest and
archive hashes that were tested locally, and keep success/failure receipts and
browser evidence in ignored storage.

## Reviewed chart-generator identity

The generator pins exact reviewed engine source bytes, including
`bowl_bound/__init__.py`. A release version bump therefore needs an explicit
review of `tools/chartgen/research-runtime-contract.json` and its authority pins
in `tools/chartgen/current_runtime.py`. Compare every pinned engine and runtime
file with the immutable reviewed commit; do not automatically accept new hashes
or remove metadata files from verification to make a build pass. Record the
source diff and new contract digest in the release ticket. Preserve earlier
receipts under their original source identity.

Before a long calibration or release regression, run this quick integrity check:

```sh
.venv/bin/python -c "from tools.chartgen.refine import engine_identity; engine_identity()"
```

A version-only update does not establish fresh calibration or authorize reuse of
receipts under another identity. Any actual engine, simulation, source or fitting
change needs the affected validation described in the
[calibration workflow](../chart-calibration.md). GitHub checks the reviewed identity
before starting the expensive regression and still runs the complete suite.

## Source gate timing (DEV-083)

Track the 30-minute upstream target in [GitHub issue #203](https://github.com/rtulloh/bowl_bound/issues/203).
The successful comparison run [44964372883](https://github.com/rtulloh/bowl_bound/actions/runs/44964372883)
took 2h 32m 37s, including 2h 25m 35s for 7,117 Python tests. The largest
individual durations were 56m 57s for coordinate probes and 39m 54s for the
training seal. Compare workflow wall time and individual job durations, including
runner queueing and setup.

Paydirt’s `.github/workflows/test.yml` separates browser games and Python coverage.
Bowl Bound adapts that job layout with its own browser harness, dependencies,
and exact-commit source gate. Every pytest node belongs to one of twelve
shards. Tests sharing an xdist group are placed on the same shard and worker.
The coordinate reproducibility cases share a shard and run on separate
workers. Each generates its own charts and engine evidence, and the last
finisher compares their complete results.
All shard coverage files are required before the combined branch-coverage check
enforces the project’s 75% minimum. The generated-chart catalog and real-engine
browser checks remain required for workflow success.

The refinement integration tests use local function events on Python 3.12 and
newer to observe the same seal, batch and readiness assertions without profiling
unrelated engine calls. Older Python versions use the standard profile callback.
