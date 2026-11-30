"""Bounded return-fumble repair clamps provider aggregates without touching other cells."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from bowl_bound.models import (
    RETURN_FUMBLE_BACKWARD_LIMIT,
    ChartColor,
    NormalizedCell,
    ResultKind,
    SpecialTeamsColumn,
)
from bowl_bound.team_csv import load_team, provenance_to_csv, team_from_files, team_to_files
from tests.synthetic_teams import metadata, team_chart, write_team
from tests.test_models import provenance
from tools.chartgen.repair_return_fumbles import (
    SCOPE,
    repair_catalog,
    repair_chart,
)


def _return_fumble(chart, column=SpecialTeamsColumn.PUNT_RETURN, roll=12, yards=-54):
    cell = NormalizedCell(
        ResultKind.FUMBLE,
        replace(provenance(), original_text=f"F - {-yards}", rgb_color=(255, 0, 0)),
        yards=yards,
        chart_color=ChartColor.RED,
    )
    return replace(
        chart,
        special_teams=tuple(
            replace(r, cell=cell) if r.column is column and r.roll == roll else r
            for r in chart.special_teams
        ),
    )


def _special(chart):
    return {
        (r.column, r.roll): r.cell
        for r in chart.special_teams
        if r.column is SpecialTeamsColumn.PUNT_RETURN
    }


def test_repair_clamps_only_implausible_backward_locations() -> None:
    chart = _return_fumble(team_chart("Fictional Return Repair", season=2007))
    repaired, report = repair_chart(chart)
    assert report["changed"] == [
        {"column": "punt_return", "roll": 12, "from": -54, "to": -RETURN_FUMBLE_BACKWARD_LIMIT}
    ]
    cells = _special(repaired)
    assert cells[SpecialTeamsColumn.PUNT_RETURN, 12].yards == -RETURN_FUMBLE_BACKWARD_LIMIT
    assert "return-fumble-backward-bounded-v1" in (
        cells[SpecialTeamsColumn.PUNT_RETURN, 12].provenance.original_text
    )
    assert cells[SpecialTeamsColumn.PUNT_RETURN, 12].chart_color is ChartColor.RED
    others = [
        (r.column, r.roll)
        for r in repaired.special_teams
        if r.column is not SpecialTeamsColumn.PUNT_RETURN or r.roll != 12
    ]
    before = {
        (r.column, r.roll): r.cell
        for r in chart.special_teams
        if r.column is not SpecialTeamsColumn.PUNT_RETURN or r.roll != 12
    }
    after = {
        (r.column, r.roll): r.cell
        for r in repaired.special_teams
        if r.column is not SpecialTeamsColumn.PUNT_RETURN or r.roll != 12
    }
    assert others
    assert after == before


def test_repair_leaves_plausible_backward_locations_unchanged() -> None:
    chart = _return_fumble(
        team_chart("Fictional Return Repair", season=2007), yards=-RETURN_FUMBLE_BACKWARD_LIMIT
    )
    repaired, report = repair_chart(chart)
    assert report["changed"] == []
    assert repaired == chart


def test_repaired_team_round_trips_through_the_strict_loader() -> None:
    chart = _return_fumble(team_chart("Fictional Return Repair", season=2007))
    repaired, _ = repair_chart(chart)
    meta = metadata()
    loaded, _ = team_from_files(team_to_files(repaired, meta), provenance_to_csv(repaired, meta))
    fumbles = {
        r.cell.yards
        for r in loaded.special_teams
        if r.column is SpecialTeamsColumn.PUNT_RETURN and r.cell.kind is ResultKind.FUMBLE
    }
    assert fumbles == {-RETURN_FUMBLE_BACKWARD_LIMIT}


def test_repair_catalog_updates_only_the_scoped_pins(tmp_path: Path) -> None:
    repairs = []
    for season_text, slug in SCOPE:
        chart = _return_fumble(team_chart(slug.title(), season=int(season_text)), roll=12)
        key = write_team(tmp_path / "seasons", chart)
        assert key == f"{season_text}/{slug}"
        repairs.append((key, chart))
    unrelated = write_team(tmp_path / "seasons", team_chart("Fictional Unrelated", season=2007))
    pins = {}
    for path in sorted((tmp_path / "seasons").rglob("*")):
        if path.is_file():
            pins[path.relative_to(tmp_path).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    (tmp_path / "release").mkdir()
    (tmp_path / "release" / "manifest.json").write_text(json.dumps({"generated_sha256": pins}))
    unrelated_pin = pins[f"seasons/{unrelated}/special.csv"]

    result = repair_catalog(tmp_path, write=True)

    assert all(len(value["changed"]) == 1 for value in result["teams"].values())
    manifest = json.loads((tmp_path / "release" / "manifest.json").read_text())
    for name, digest in manifest["generated_sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    assert manifest["generated_sha256"][f"seasons/{unrelated}/special.csv"] == unrelated_pin
    chart, _ = load_team(tmp_path / "seasons/2007", "alabama")
    fumbles = {
        r.cell.yards
        for r in chart.special_teams
        if r.column is SpecialTeamsColumn.PUNT_RETURN and r.cell.kind is ResultKind.FUMBLE
    }
    assert fumbles == {-RETURN_FUMBLE_BACKWARD_LIMIT}

    again = repair_catalog(tmp_path, write=True)
    assert all(value["changed"] == [] for value in again["teams"].values())
