"""Bounded repair for onside-kick contamination in the published 2007 charts.

The available 2007 re-import has the same raw source identity as the published
cohort, but it is not byte-for-byte equivalent to the retained generation
snapshot. This migration therefore preserves every non-zero Kickoff cell and
every other chart cell, replacing only non-positive Kickoff values with the
ordinary kickoff value produced by the clean source sample for that row.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from bowl_bound.models import ChartColor, ResultKind, SpecialTeamsColumn, TeamChart
from bowl_bound.normalization import CELL_LEGEND
from bowl_bound.team_csv import load_team, provenance_to_csv, team_to_files

POLICY = "onside-kickoff-excluded-v1"
SEASON = "2007"
SOURCE = {
    "season": 2007,
    "raw_sha256": "90cde6da98b6ede560cd32a5da755cfa813001ca4b5c5219c9f6e68093996ae1",
    "normalized_events_sha256": "659694e1d99920575baf1e8b1de67d1ad826a5a3c2d007f50cf909e15a0dffd3",
    "seed": 19,
    "selection": "ordinary kickoffs excluding explicit onside kicks and non-positive distances",
    "limitation": "retained 2007 snapshot unavailable; only non-positive Kickoff cells repaired",
}
REPAIR_VALUES: dict[str, dict[int, int]] = {
    "air-force": {13: 15},
    "akron": {13: 33},
    "alabama": {13: 27},
    "arizona": {13: 32},
    "arizona-state": {13: 29},
    "ball-state": {13: 29},
    "boston-college": {13: 24},
    "bowling-green": {13: 36},
    "california": {13: 28},
    "cincinnati": {13: 35},
    "clemson": {13: 37},
    "colorado": {13: 35},
    "colorado-state": {13: 14},
    "eastern-michigan": {13: 22, 35: 35},
    "florida-international": {13: 33},
    "florida-state": {13: 14},
    "fresno-state": {13: 35},
    "georgia": {13: 30},
    "houston": {13: 15},
    "idaho": {13: 9},
    "indiana": {13: 41},
    "kansas-state": {13: 8},
    "kentucky": {13: 3},
    "louisiana-tech": {13: 31},
    "louisville": {13: 37},
    "marshall": {13: 37},
    "maryland": {13: 9},
    "memphis": {13: 8},
    "miami-oh": {13: 25},
    "michigan": {13: 27},
    "minnesota": {13: 42},
    "mississippi-state": {13: 35},
    "navy": {13: 9},
    "nebraska": {13: 11},
    "nevada": {13: 10},
    "new-mexico-state": {13: 16},
    "north-carolina": {13: 12},
    "north-texas": {13: 6},
    "northwestern": {13: 26},
    "oklahoma": {13: 54},
    "ole-miss": {13: 19},
    "penn-state": {13: 35},
    "pittsburgh": {13: 41, 35: 48},
    "purdue": {13: 32},
    "rice": {13: 32},
    "san-jose-state": {13: 21},
    "south-carolina": {13: 42, 35: 48},
    "southern-miss": {13: 20, 35: 55},
    "syracuse": {13: 27},
    "temple": {13: 21},
    "texas": {13: 24},
    "texas-a-m": {13: 10},
    "texas-tech": {13: 20},
    "toledo": {13: 28},
    "tulane": {13: 35},
    "tulsa": {13: 27},
    "ucf": {13: 9},
    "ul-monroe": {13: 13},
    "unlv": {13: 37},
    "utah-state": {13: 45, 35: 50},
    "vanderbilt": {13: 32},
    "virginia-tech": {13: 45},
    "washington": {13: 14},
    "washington-state": {13: 14},
    "wyoming": {13: 10},
}


def _replacement_cell(cell: Any, row: int, value: int) -> Any:
    if cell.provenance is None:
        raise ValueError(f"kickoff row {row} has no provenance")
    return replace(
        cell,
        yards=value,
        chart_color=ChartColor.GREEN,
        provenance=replace(
            cell.provenance,
            original_text=f"{value} [{POLICY}]",
            rgb_color=CELL_LEGEND[ChartColor.GREEN].rgb_color,
        ),
    )


def repair_chart(
    chart: TeamChart, replacements: Mapping[int, int]
) -> tuple[TeamChart, dict[str, Any]]:
    """Replace only non-positive Kickoff rows for one team."""
    changed: list[dict[str, Any]] = []
    unresolved: list[int] = []
    records = []
    for record in chart.special_teams:
        if record.column is not SpecialTeamsColumn.KICKOFF:
            records.append(record)
            continue
        cell = record.cell
        if cell.kind is ResultKind.YARDS and cell.yards == 0:
            value = replacements.get(record.roll)
            if value is None:
                unresolved.append(record.roll)
                records.append(record)
                continue
            if type(value) is not int or value <= 0:
                raise ValueError(f"kickoff row {record.roll} replacement must be positive")
            records.append(record)
            records[-1] = replace(record, cell=_replacement_cell(cell, record.roll, value))
            changed.append({"column": "kickoff", "roll": record.roll, "from": 0, "to": value})
        else:
            records.append(record)
    if unresolved:
        raise ValueError(
            "unmapped zero kickoff cell(s): " + ", ".join(str(row) for row in unresolved)
        )
    repaired = replace(chart, special_teams=tuple(records))
    return repaired, {"policy": POLICY, "changed": changed}


def repair_catalog(
    root: Path, *, write: bool = False, values: Mapping[str, Mapping[int, int]] | None = None
) -> dict[str, Any]:
    """Repair the fixed 2007 scope and refresh only its special/provenance pins."""
    manifest_path = root / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("generated_sha256"), dict):
        raise ValueError("release manifest generated pins must be an object")
    pins = dict(manifest["generated_sha256"])
    scope = REPAIR_VALUES if values is None else values
    reports: dict[str, Any] = {}
    for slug in sorted(scope):
        key = f"{SEASON}/{slug}"
        special_pin = f"seasons/{SEASON}/{slug}/special.csv"
        provenance_pin = f"seasons/{SEASON}/provenance/{slug}.csv"
        if special_pin not in pins or provenance_pin not in pins:
            raise ValueError(f"missing generated catalog pins for {key}")
        chart, metadata = load_team(root / "seasons" / SEASON, slug)
        repaired, report = repair_chart(chart, scope[slug])
        reports[key] = {**report, "written": write and bool(report["changed"])}
        if not write or not report["changed"]:
            continue
        files = team_to_files(repaired, metadata)
        (root / special_pin).write_text(files["special.csv"], encoding="utf-8", newline="")
        (root / provenance_pin).write_text(
            provenance_to_csv(repaired, metadata), encoding="utf-8", newline=""
        )
        pins[special_pin] = hashlib.sha256((root / special_pin).read_bytes()).hexdigest()
        pins[provenance_pin] = hashlib.sha256((root / provenance_pin).read_bytes()).hexdigest()
    if write and pins != manifest["generated_sha256"]:
        manifest["generated_sha256"] = pins
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
        )
        os.replace(temporary, manifest_path)
    changed_cells = sum(len(value["changed"]) for value in reports.values())
    return {
        "policy": POLICY,
        "source": SOURCE,
        "write": write,
        "changed_cells": changed_cells,
        "changed_teams": sum(bool(value["changed"]) for value in reports.values()),
        "teams": reports,
    }


def main(argv: list[str] | None = None) -> int:
    """Run the bounded migration; dry-run is the default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        result = repair_catalog(args.root, write=args.write)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Onside-kick repair failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        f"Onside-kick repair: {result['changed_teams']} teams, "
        f"{result['changed_cells']} Kickoff cells changed"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
