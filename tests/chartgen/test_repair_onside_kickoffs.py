"""Bounded onside-kick repair replaces only non-positive 2007 Kickoff cells."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from bowl_bound.models import SpecialTeamsColumn, TeamChart
from bowl_bound.team_csv import load_team, provenance_to_csv, team_from_files, team_to_files
from tests.synthetic_teams import metadata, team_chart, write_team
from tests.test_models import provenance
from tools.chartgen import repair_onside_kickoffs
from tools.chartgen.repair_onside_kickoffs import POLICY, repair_catalog, repair_chart


def _kickoff(value: int):
    return replace(
        team_chart("Fictional Kickoff Repair", season=2007).special_teams[0].cell,
        yards=value,
        chart_color=None,
        provenance=replace(provenance(), original_text=str(value), rgb_color=(0, 255, 0)),
    )


def _chart(*, zeros: tuple[int, ...] = (13, 35), value: int = 60) -> TeamChart:
    chart = team_chart("Fictional Kickoff Repair", season=2007)
    records = []
    for record in chart.special_teams:
        if record.column is SpecialTeamsColumn.KICKOFF:
            record = replace(
                record,
                cell=_kickoff(0 if record.roll in zeros else value),
            )
        records.append(record)
    return replace(chart, special_teams=tuple(records))


def _kickoffs(chart: TeamChart) -> dict[int, object]:
    return {
        record.roll: record.cell
        for record in chart.special_teams
        if record.column is SpecialTeamsColumn.KICKOFF
    }


def test_repair_replaces_only_zero_kickoff_cells() -> None:
    chart = _chart()
    repaired, report = repair_chart(chart, {13: 27, 35: 35})

    assert report["changed"] == [
        {"column": "kickoff", "roll": 13, "from": 0, "to": 27},
        {"column": "kickoff", "roll": 35, "from": 0, "to": 35},
    ]
    cells = _kickoffs(repaired)
    assert cells[13].yards == 27
    assert cells[35].yards == 35
    assert cells[13].chart_color.value == "green"
    assert cells[13].provenance == replace(
        chart.special_teams[0].cell.provenance,
        original_text=f"27 [{POLICY}]",
        rgb_color=(0, 255, 0),
    )
    before = {
        (r.column, r.roll): r.cell
        for r in chart.special_teams
        if r.column is not SpecialTeamsColumn.KICKOFF or r.roll not in {13, 35}
    }
    after = {
        (r.column, r.roll): r.cell
        for r in repaired.special_teams
        if r.column is not SpecialTeamsColumn.KICKOFF or r.roll not in {13, 35}
    }
    assert after == before


def test_repair_is_idempotent_and_refuses_unmapped_zero_cells() -> None:
    chart = _chart()
    repaired, _ = repair_chart(chart, {13: 27, 35: 35})
    again, report = repair_chart(repaired, {13: 27, 35: 35})
    assert again == repaired
    assert report["changed"] == []

    with pytest.raises(ValueError, match="unmapped zero kickoff"):
        repair_chart(chart, {13: 27})


def test_repaired_kickoff_column_round_trips_through_the_strict_loader() -> None:
    chart = _chart()
    repaired, _ = repair_chart(chart, {13: 27, 35: 35})
    meta = metadata()
    loaded, _ = team_from_files(team_to_files(repaired, meta), provenance_to_csv(repaired, meta))
    assert [cell.yards for cell in _kickoffs(loaded).values() if cell.yards == 0] == []


def test_repair_catalog_updates_only_scoped_kickoff_pins_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = write_team(tmp_path / "seasons", _chart())
    unrelated = write_team(tmp_path / "seasons", team_chart("Fictional Unrelated", season=2007))
    monkeypatch.setattr(
        repair_onside_kickoffs,
        "REPAIR_VALUES",
        {"fictional-kickoff-repair": {13: 27, 35: 35}},
    )
    pins = {}
    before = {}
    for path in sorted((tmp_path / "seasons").rglob("*")):
        if path.is_file():
            relative = path.relative_to(tmp_path).as_posix()
            before[relative] = path.read_bytes()
            pins[relative] = hashlib.sha256(before[relative]).hexdigest()
    manifest_path = tmp_path / "release" / "manifest.json"
    manifest_path.parent.mkdir()
    manifest_path.write_text(json.dumps({"generated_sha256": pins}))

    result = repair_catalog(tmp_path, write=True)

    assert result["policy"] == POLICY
    assert result["teams"][key]["changed"]
    for relative, content in before.items():
        changed = (tmp_path / relative).read_bytes() != content
        assert changed == (
            relative
            in {
                f"seasons/2007/{key.split('/')[1]}/special.csv",
                f"seasons/2007/provenance/{key.split('/')[1]}.csv",
            }
        )
    manifest = json.loads(manifest_path.read_text())
    for relative, digest in manifest["generated_sha256"].items():
        assert hashlib.sha256((tmp_path / relative).read_bytes()).hexdigest() == digest
    assert (
        manifest["generated_sha256"][f"seasons/{unrelated}/special.csv"]
        == pins[f"seasons/{unrelated}/special.csv"]
    )
    loaded, _ = load_team(tmp_path / "seasons/2007", "fictional-kickoff-repair")
    assert 0 not in {cell.yards for cell in _kickoffs(loaded).values()}

    after_manifest = manifest_path.read_bytes()
    again = repair_catalog(tmp_path, write=True)
    assert again["teams"][key]["changed"] == []
    assert manifest_path.read_bytes() == after_manifest


def test_configured_2007_repairs_are_positive_and_in_roll_range() -> None:
    assert len(repair_onside_kickoffs.REPAIR_VALUES) == 65
    for slug, rows in repair_onside_kickoffs.REPAIR_VALUES.items():
        assert slug and rows
        for roll, value in rows.items():
            assert 10 <= roll <= 39
            assert type(value) is int and value > 0
