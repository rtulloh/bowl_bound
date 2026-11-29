"""Deterministically repair released field-goal columns without fabricating evidence.

This is a bounded migration for already-encoded cohorts whose normalized PBP is
not available in the checkout. It preserves numeric thresholds and every other
chart cell. Owner-approved block/fumble floor cells carry explicit virtual
provenance so they are never mistaken for source observations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from bowl_bound.models import (
    BoundingBox,
    ChartColor,
    NormalizedCell,
    Priority,
    Provenance,
    ResultKind,
    SpecialTeamsCell,
    SpecialTeamsColumn,
    TeamChart,
)
from bowl_bound.normalization import CELL_LEGEND
from bowl_bound.team_csv import (
    PROVENANCE_DIR,
    TEAM_FILES,
    load_team,
    provenance_to_csv,
    team_to_files,
)
from tools.chartgen.generate import FIELD_GOAL_MISHAP_LOCATION, offensive_weights

POLICY = "owner-requested-bk-f-floor-v1"
FLOOR_RGB = {
    ResultKind.BLOCKED_KICK: CELL_LEGEND[ChartColor.RED].rgb_color,
    ResultKind.FUMBLE: CELL_LEGEND[ChartColor.RED].rgb_color,
}
TOKEN = {
    ResultKind.BLOCKED_KICK: "BK -7",
    ResultKind.FUMBLE: "F - 7",
}
PIN_GROUPS = ("generated_sha256", "sample_sha256")
_CHART = re.compile(
    r"seasons/(\d{4})/([a-z0-9][a-z0-9-]*)/(offense\.csv|defense\.csv|special\.csv|team\.yaml)"
)
_PROVENANCE = re.compile(r"seasons/(\d{4})/provenance/([a-z0-9][a-z0-9-]*)\.csv")


def _owner_provenance(evidence: Provenance, kind: ResultKind, row: int) -> Provenance:
    return replace(
        evidence,
        page=row,
        bounding_box=BoundingBox(0.0, 0.0, 1.0, 1.0),
        original_text=f"{TOKEN[kind]} [{POLICY}]",
        rgb_color=FLOOR_RGB[kind],
    )


def _field_goal_counts(chart: TeamChart) -> dict[str, int]:
    cells = [row.cell for row in chart.special_teams if row.column is SpecialTeamsColumn.FIELD_GOAL]
    return {
        "block_rows": sum(cell.kind is ResultKind.BLOCKED_KICK for cell in cells),
        "fumble_rows": sum(cell.kind is ResultKind.FUMBLE for cell in cells),
        "no_good_rows": sum(cell.kind is ResultKind.NO_GOOD_FIELD_GOAL for cell in cells),
        "numeric_zero_rows": sum(
            cell.kind is ResultKind.YARDS and cell.yards == 0 for cell in cells
        ),
    }


def repair_chart(chart: TeamChart) -> tuple[TeamChart, dict[str, Any]]:
    """Apply the FG contract while retaining every existing numeric range."""
    weights = offensive_weights()
    field_goals = [
        row for row in chart.special_teams if row.column is SpecialTeamsColumn.FIELD_GOAL
    ]
    by_kind: dict[ResultKind, list[SpecialTeamsCell]] = {
        ResultKind.BLOCKED_KICK: [],
        ResultKind.FUMBLE: [],
    }
    for row in field_goals:
        if row.cell.kind in by_kind:
            by_kind[row.cell.kind].append(row)
    zero_rows = [
        row for row in field_goals if row.cell.kind is ResultKind.YARDS and row.cell.yards == 0
    ]
    numeric = sorted(
        (
            row
            for row in field_goals
            if row.cell.kind
            not in {
                ResultKind.BLOCKED_KICK,
                ResultKind.FUMBLE,
                ResultKind.NO_GOOD_FIELD_GOAL,
                ResultKind.PENALTY,
            }
            and row not in zero_rows
        ),
        key=lambda row: (weights[row.roll], row.roll),
    )
    # Prefer replacing a genuine numeric range. An all-zero legacy column has
    # no range to preserve, so its lightest rows supply the floor directly.
    available = numeric or sorted(zero_rows, key=lambda row: (weights[row.roll], row.roll))
    additions: dict[int, NormalizedCell] = {}
    for kind in (ResultKind.BLOCKED_KICK, ResultKind.FUMBLE):
        if by_kind[kind]:
            continue
        if not available:
            raise ValueError("field-goal mishap floor has no numeric row")
        row = available.pop(0)
        additions[row.roll] = replace(
            row.cell,
            kind=kind,
            yards=FIELD_GOAL_MISHAP_LOCATION,
            variable=None,
            variable_multiplier=None,
            priority=Priority.NORMAL,
            out_of_bounds=False,
            chart_color=ChartColor.RED,
            provenance=_owner_provenance(row.cell.provenance, kind, row.roll),
        )
    changed = []
    result = []
    for row in chart.special_teams:
        if row.column is not SpecialTeamsColumn.FIELD_GOAL:
            result.append(row)
            continue
        if row.roll in additions:
            cell = additions[row.roll]
            changed.append({"row": row.roll, "kind": cell.kind.value, "reason": "floor"})
            result.append(replace(row, cell=cell))
        elif row in zero_rows:
            cell = replace(
                row.cell,
                kind=ResultKind.NO_GOOD_FIELD_GOAL,
                yards=None,
                chart_color=ChartColor.RED,
                provenance=replace(
                    row.cell.provenance,
                    original_text="NG",
                    rgb_color=CELL_LEGEND[ChartColor.RED].rgb_color,
                ),
            )
            changed.append({"row": row.roll, "kind": cell.kind.value, "reason": "numeric-zero"})
            result.append(replace(row, cell=cell))
        else:
            result.append(row)
    repaired = replace(chart, special_teams=tuple(result))
    return repaired, {
        "policy": POLICY,
        "changed": changed,
        **_field_goal_counts(repaired),
    }


def _field_goal_hashes(chart: TeamChart) -> dict[int, str]:
    return {
        row.roll: hashlib.sha256(f"{row.cell.kind.value}:{row.cell.yards}".encode()).hexdigest()
        for row in chart.special_teams
        if row.column is SpecialTeamsColumn.FIELD_GOAL
    }


def _catalog(manifest: dict[str, Any]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Return ``key -> sections`` for each pin group using strict chart paths."""
    groups: dict[str, set[str]] = {}
    sections: dict[str, dict[str, set[str]]] = {}
    for group in PIN_GROUPS:
        pins = manifest.get(group)
        if pins is None:
            continue
        if not isinstance(pins, dict):
            raise ValueError(f"release manifest {group} must be a map")
        teams: dict[str, set[str]] = {}
        for name in pins:
            chart = _CHART.fullmatch(name)
            provenance = _PROVENANCE.fullmatch(name)
            if chart:
                season, slug, section = chart.groups()
            elif provenance:
                season, slug = provenance.groups()
                section = "provenance.csv"
            else:
                continue
            teams.setdefault(f"{season}/{slug}", set()).add(section)
        sections[group] = teams
        groups[group] = set(teams)
    expected = {*TEAM_FILES, "provenance.csv"}
    for group, teams in sections.items():
        incomplete = {key for key, value in teams.items() if value != expected}
        if incomplete:
            raise ValueError(f"incomplete {group} team catalog: {sorted(incomplete)[0]}")
    return groups, sections


def _team_pin_group(key: str, groups: dict[str, set[str]]) -> str:
    owners = [group for group, teams in groups.items() if key in teams]
    if len(owners) != 1:
        raise ValueError(f"team must belong to exactly one pin group: {key}")
    return owners[0]


def repair_catalog(
    root: Path,
    *,
    write: bool = False,
    seasons: set[int] | None = None,
) -> dict[str, Any]:
    """Repair every selected generated or sample team and optionally write files."""
    manifest_path = root / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("release manifest must be an object")
    groups, _ = _catalog(manifest)
    teams = sorted(set().union(*groups.values()))
    reports = {}
    updated: dict[str, dict[str, str]] = {group: dict(manifest.get(group, {})) for group in groups}
    for key in teams:
        season_text, slug = key.split("/")
        season = int(season_text)
        if seasons is not None and season not in seasons:
            continue
        chart, metadata = load_team(
            root / "seasons" / season_text,
            slug,
            _allow_legacy_field_goal_zero=True,
        )
        repaired, report = repair_chart(chart)
        group = _team_pin_group(key, groups)
        if _field_goal_hashes(chart) == _field_goal_hashes(repaired):
            reports[key] = {
                **report,
                "pin_group": group,
                "written": False,
                "unchanged": True,
            }
            continue
        files = team_to_files(repaired, metadata)
        provenance = provenance_to_csv(repaired, metadata)
        reports[key] = {**report, "pin_group": group, "written": write}
        if not write:
            continue
        for name, text in files.items():
            destination = root / "seasons" / season_text / slug / name
            destination.write_text(text, encoding="utf-8", newline="")
        provenance_path = root / "seasons" / season_text / PROVENANCE_DIR / f"{slug}.csv"
        provenance_path.write_text(provenance, encoding="utf-8", newline="")
        for name in (*files, "provenance.csv"):
            relative = (
                f"seasons/{season_text}/provenance/{slug}.csv"
                if name == "provenance.csv"
                else f"seasons/{season_text}/{slug}/{name}"
            )
            updated[group][relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    if write:
        if any(updated[group] != manifest.get(group, {}) for group in updated):
            for group, pins in updated.items():
                manifest[group] = pins
            temporary = manifest_path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
            )
            os.replace(temporary, manifest_path)
    return {
        "policy": POLICY,
        "write": write,
        "seasons": sorted(seasons) if seasons is not None else None,
        "teams": reports,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--season", type=int, action="append")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        result = repair_catalog(
            args.root, write=args.write, seasons=set(args.season) if args.season else None
        )
    except (OSError, ValueError, KeyError) as error:
        print(f"Field-goal repair failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    changed = sum(not value.get("unchanged") for value in result["teams"].values())
    print(f"Field-goal repair: {len(result['teams'])} teams, {changed} changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
