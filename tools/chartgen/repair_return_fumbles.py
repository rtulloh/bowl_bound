"""Bounded repair for implausible return-fumble locations in released charts.

Two reviewed 2007 source aggregates encode a short return as a large negative net
yardage; the generator now bounds such values and the loader rejects new ones. This
tool applies the same bound to the already-published alabama and kansas-state
charts, preserving every other cell and every other team's pins.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from bowl_bound.models import (
    RETURN_FUMBLE_BACKWARD_LIMIT,
    ChartColor,
    ResultKind,
    SpecialTeamsColumn,
    TeamChart,
)
from bowl_bound.normalization import CELL_LEGEND
from bowl_bound.team_csv import (
    PROVENANCE_DIR,
    load_team,
    provenance_to_csv,
    team_to_files,
)
from tools.chartgen.return_locations import (
    RETURN_FUMBLE_LOCATION_POLICY,
    bound_return_fumble_location,
)

SCOPE = (("2007", "alabama"), ("2007", "kansas-state"))
_RETURN_COLUMNS = (
    SpecialTeamsColumn.KICKOFF_RETURN,
    SpecialTeamsColumn.PUNT_RETURN,
    SpecialTeamsColumn.INTERCEPTION_RETURN,
)


def repair_chart(chart: TeamChart) -> tuple[TeamChart, dict[str, Any]]:
    """Clamp implausible return-fumble locations, recording every change."""
    changed: list[dict[str, Any]] = []
    records = []
    for row in chart.special_teams:
        cell = row.cell
        if (
            row.column in _RETURN_COLUMNS
            and cell.kind is ResultKind.FUMBLE
            and cell.yards is not None
            and cell.yards < -RETURN_FUMBLE_BACKWARD_LIMIT
        ):
            location = bound_return_fumble_location(cell.yards)
            changed.append(
                {
                    "column": row.column.value,
                    "roll": row.roll,
                    "from": cell.yards,
                    "to": location,
                }
            )
            cell = replace(
                cell,
                yards=location,
                chart_color=ChartColor.RED,
                provenance=replace(
                    cell.provenance,
                    original_text=f"F - {-location} [{RETURN_FUMBLE_LOCATION_POLICY}]",
                    rgb_color=CELL_LEGEND[ChartColor.RED].rgb_color,
                ),
            )
        records.append(replace(row, cell=cell))
    return replace(chart, special_teams=tuple(records)), {
        "policy": RETURN_FUMBLE_LOCATION_POLICY,
        "changed": changed,
    }


def repair_catalog(root: Path, *, write: bool = False) -> dict[str, Any]:
    """Repair the fixed, owner-scoped team list and refresh only its pins."""
    manifest_path = root / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("generated_sha256"), dict):
        raise ValueError("release manifest generated pins must be an object")
    pins = dict(manifest["generated_sha256"])
    reports = {}
    for season_text, slug in SCOPE:
        chart, metadata = load_team(
            root / "seasons" / season_text,
            slug,
            _allow_implausible_return_fumble=True,
        )
        repaired, report = repair_chart(chart)
        key = f"{season_text}/{slug}"
        reports[key] = {**report, "written": write and bool(report["changed"])}
        if not write or not report["changed"]:
            continue
        for name, text in team_to_files(repaired, metadata).items():
            (root / "seasons" / season_text / slug / name).write_text(
                text, encoding="utf-8", newline=""
            )
        (root / "seasons" / season_text / PROVENANCE_DIR / f"{slug}.csv").write_text(
            provenance_to_csv(repaired, metadata), encoding="utf-8", newline=""
        )
        for relative in (
            f"seasons/{season_text}/{slug}/special.csv",
            f"seasons/{season_text}/provenance/{slug}.csv",
        ):
            pins[relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    if write and reports:
        manifest["generated_sha256"] = pins
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, manifest_path)
    return {"policy": RETURN_FUMBLE_LOCATION_POLICY, "write": write, "teams": reports}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        result = repair_catalog(args.root, write=args.write)
    except (OSError, ValueError, KeyError) as error:
        print(f"Return-fumble repair failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    changed = sum(len(value["changed"]) for value in result["teams"].values())
    print(f"Return-fumble repair: {len(result['teams'])} teams, {changed} cells changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
