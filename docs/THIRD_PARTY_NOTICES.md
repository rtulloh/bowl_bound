# Third-party notices

Original Bowl Bound code and player documentation are provided under the
[MIT License](../LICENSE), Copyright (c) 2026 rtulloh. This project is an
independent, unofficial adaptation and does not claim affiliation with or
endorsement by any board-game publisher, school or league.

## Paydirt adaptations

Portions of the field/scoreboard/play-selection/coin presentation and frontend
configuration were adapted from Paydirt, Copyright (c) 2026 rtulloh, MIT-licensed.
The full MIT copyright/permission/warranty notice is included in LICENSE and
applies to these adapted portions. Paydirt is not a runtime requirement.

## Fictional samples and third-party charts

The original Cedar Valley and Harbor Tech chart/provenance bundles are
[CC0-1.0](../seasons/SAMPLE-LICENSE.md). No historical chart, PDF, roster or
board-game rulebook is licensed by this code notice. A user’s ownership of a
chart does not automatically grant redistribution rights.

## Generated statistical charts

The 116 generated 2007 teams are statistical transformations of ESPN-derived
individual-play data supplied through SportsDataverse/cfbfastR. SportsDataverse
labels its data-release store CC BY 4.0. The generated content retains credit,
license and modification notices under [CC BY 4.0](../seasons/GENERATED-LICENSE.md).
The 55 generated 2002 teams use separately retained ESPN-derived inputs and
official-gamebook corrections; the eight 1972 and eight 1984 Big Eight teams use
reviewed profiles or public Sports Reference aggregate facts. The published 1984
cohort is a disclosed aggregate approximation, not play-by-play reconstruction. See
[generation provenance and limits](generated-charts.md). This narrow scope does not assert rights
to source narratives, private benchmark charts, historical rosters or logos,
or endorsement by the data providers or schools.

## Runtime dependencies

The software uses Python and libraries including PyYAML, FastAPI, Starlette,
Pydantic, Uvicorn and their dependencies. The web interface uses React and React
DOM. These retain their respective licenses. Python dependency versions are
declared in `pyproject.toml`; frontend dependency versions are pinned in
`frontend/package-lock.json`; the hosted browser runtime's Python packages and
Pyodide files are pinned with hashes in `scripts/build_browser_bundle.py`. This
summary does not replace those notices.
