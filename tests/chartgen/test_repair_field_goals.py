"""Bounded migration covers old FG columns without inventing source evidence."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from bowl_bound.models import (
    ChartColor,
    NormalizedCell,
    PenaltyCode,
    PenaltyData,
    PenaltyTeam,
    ResultKind,
    SpecialTeamsColumn,
)
from bowl_bound.team_csv import load_team
from tests.synthetic_teams import metadata, team_chart, write_team, yards
from tests.test_models import provenance
from tools.chartgen.repair_field_goals import POLICY, repair_catalog, repair_chart


def _fg(chart):
    return [r for r in chart.special_teams if r.column is SpecialTeamsColumn.FIELD_GOAL]


def _legacy_chart():
    chart = team_chart("Fictional Kick Repair", season=2007)
    records = []
    for record in chart.special_teams:
        if record.column is not SpecialTeamsColumn.FIELD_GOAL:
            records.append(record)
        elif record.roll == 10:
            records.append(replace(record, cell=yards(0)))
        else:
            records.append(replace(record, cell=yards(30)))
    return replace(chart, special_teams=tuple(records))


def _mishap(kind: ResultKind, text: str, color: ChartColor = ChartColor.RED) -> NormalizedCell:
    return NormalizedCell(
        kind,
        replace(provenance(), original_text=text, rgb_color=(255, 0, 0)),
        yards=-7,
        chart_color=color,
    )


def test_repair_converts_legacy_zero_and_adds_one_mishap_each() -> None:
    chart, report = repair_chart(_legacy_chart())
    fg = _fg(chart)
    assert not any(c.cell.kind is ResultKind.YARDS and c.cell.yards == 0 for c in fg)
    assert sum(c.cell.kind is ResultKind.NO_GOOD_FIELD_GOAL for c in fg) == 1
    assert sum(c.cell.kind is ResultKind.BLOCKED_KICK for c in fg) == 1
    assert sum(c.cell.kind is ResultKind.FUMBLE for c in fg) == 1
    assert {c.cell.yards for c in fg if c.cell.kind is ResultKind.BLOCKED_KICK} == {-7}
    assert {c.cell.yards for c in fg if c.cell.kind is ResultKind.FUMBLE} == {-7}
    mishaps = [c for c in fg if c.cell.kind in {ResultKind.BLOCKED_KICK, ResultKind.FUMBLE}]
    assert all(POLICY in c.cell.provenance.original_text for c in mishaps)
    assert report["policy"] == POLICY
    assert len(report["changed"]) == 3
    assert report["numeric_zero_rows"] == 0
    assert report["block_rows"] == 1
    assert report["fumble_rows"] == 1
    assert report["no_good_rows"] == 1


def test_repair_preserves_existing_numeric_ranges_and_is_idempotent() -> None:
    before = _legacy_chart()
    repaired, _ = repair_chart(before)
    second, report = repair_chart(repaired)
    assert second == repaired
    assert report["changed"] == []
    before_ranges = {
        r.roll: r.cell.yards
        for r in before.special_teams
        if r.column is SpecialTeamsColumn.FIELD_GOAL
        and r.cell.kind is ResultKind.YARDS
        and r.cell.yards
    }
    after_ranges = {
        r.roll: r.cell.yards
        for r in repaired.special_teams
        if r.column is SpecialTeamsColumn.FIELD_GOAL and r.cell.kind is ResultKind.YARDS
    }
    for row in (30, 35, 39):
        if row in before_ranges:
            assert after_ranges[row] == before_ranges[row]


def test_repair_keeps_existing_source_mishap_rows() -> None:
    original = _legacy_chart()
    records = []
    for record in original.special_teams:
        if record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 12:
            records.append(replace(record, cell=_mishap(ResultKind.BLOCKED_KICK, "source BK -7")))
        else:
            records.append(record)
    chart = replace(original, special_teams=tuple(records))
    repaired, report = repair_chart(chart)
    fg = _fg(repaired)
    assert sum(r.cell.kind is ResultKind.BLOCKED_KICK for r in fg) == 1
    assert (
        next(r for r in fg if r.cell.kind is ResultKind.BLOCKED_KICK).cell.provenance.original_text
        == "source BK -7"
    )
    assert report["changed"]


def test_repair_preserves_multiple_source_mishap_rows_without_additions() -> None:
    original = _legacy_chart()
    records = []
    for record in original.special_teams:
        if record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 12:
            records.append(replace(record, cell=_mishap(ResultKind.BLOCKED_KICK, "source BK -7")))
        elif record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 13:
            records.append(replace(record, cell=_mishap(ResultKind.BLOCKED_KICK, "source BK -7")))
        elif record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 14:
            records.append(replace(record, cell=_mishap(ResultKind.FUMBLE, "source F - 7")))
        else:
            records.append(record)
    chart = replace(original, special_teams=tuple(records))
    repaired, report = repair_chart(chart)
    fg = _fg(repaired)
    assert sum(r.cell.kind is ResultKind.BLOCKED_KICK for r in fg) == 2
    assert sum(r.cell.kind is ResultKind.FUMBLE for r in fg) == 1
    assert report["block_rows"] == 2
    assert report["fumble_rows"] == 1
    assert {change["reason"] for change in report["changed"]} == {"numeric-zero"}


def test_repair_preserves_source_penalty_rows() -> None:
    original = _legacy_chart()
    penalty = NormalizedCell(
        ResultKind.PENALTY,
        replace(provenance(), original_text="OFF 5", rgb_color=(0, 255, 0)),
        penalty=PenaltyData(PenaltyTeam.OFFENSE, PenaltyCode.FIXED, 5),
        chart_color=ChartColor.GREEN,
    )
    records = [
        replace(record, cell=penalty)
        if record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 11
        else record
        for record in original.special_teams
    ]
    chart = replace(original, special_teams=tuple(records))
    repaired, report = repair_chart(chart)
    kept = [r for r in _fg(repaired) if r.cell.kind is ResultKind.PENALTY]
    assert len(kept) == 1 and kept[0].roll == 11
    assert report["block_rows"] == 1 and report["fumble_rows"] == 1


def _manifest(root: Path, keys: dict[str, str]) -> None:
    (root / "release").mkdir(parents=True, exist_ok=True)
    pins: dict[str, dict[str, str]] = {"generated_sha256": {}, "sample_sha256": {}}
    for key, group in keys.items():
        season, slug = key.split("/")
        for name in ("offense.csv", "defense.csv", "special.csv", "team.yaml"):
            relative = f"seasons/{key}/{name}"
            pins[group][relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
        relative = f"seasons/{season}/provenance/{slug}.csv"
        pins[group][relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    (root / "release" / "manifest.json").write_text(json.dumps(pins), encoding="utf-8")


def _seed(root: Path) -> dict[str, str]:
    generated = team_chart("Generated Legacy", season=2007)
    sample = team_chart("Sample Legacy", season=2007)
    legacy_generated = replace(
        generated,
        special_teams=tuple(
            replace(r, cell=yards(0)) if r.column is SpecialTeamsColumn.FIELD_GOAL else r
            for r in generated.special_teams
        ),
    )
    legacy_sample = replace(
        sample,
        special_teams=tuple(
            replace(r, cell=yards(25)) if r.column is SpecialTeamsColumn.FIELD_GOAL else r
            for r in sample.special_teams
        ),
    )
    keys = {
        write_team(root / "seasons", legacy_generated, metadata()): "generated_sha256",
        write_team(root / "seasons", legacy_sample, metadata()): "sample_sha256",
    }
    _manifest(root, keys)
    return keys


def _saved(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted((root / "seasons").rglob("*"))
        if path.is_file()
    }


def test_repair_catalog_loads_legacy_zero_and_updates_the_generated_pins(tmp_path: Path) -> None:
    keys = _seed(tmp_path)
    generated = next(key for key, group in keys.items() if group == "generated_sha256")
    report = repair_catalog(tmp_path, write=True, seasons={2007})
    assert report["teams"][generated]["block_rows"] == 1
    assert report["teams"][generated]["fumble_rows"] == 1
    assert report["teams"][generated]["numeric_zero_rows"] == 0
    assert report["teams"][generated]["written"] is True
    chart, _ = load_team(tmp_path / "seasons/2007", generated.split("/")[1])
    assert sum(r.cell.kind is ResultKind.BLOCKED_KICK for r in _fg(chart)) == 1
    manifest = json.loads((tmp_path / "release/manifest.json").read_text())
    for name, digest in manifest["generated_sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    sample = next(key for key, group in keys.items() if group == "sample_sha256")
    old_pin = json.loads((tmp_path / "release/manifest.json").read_text())["sample_sha256"][
        f"seasons/{sample}/special.csv"
    ]
    assert report["teams"][sample]["pin_group"] == "sample_sha256"
    assert (
        old_pin
        == hashlib.sha256((tmp_path / f"seasons/{sample}/special.csv").read_bytes()).hexdigest()
    )


def test_repair_catalog_updates_sample_pins_and_is_filesystem_idempotent(tmp_path: Path) -> None:
    keys = _seed(tmp_path)
    sample = next(key for key, group in keys.items() if group == "sample_sha256")
    first = repair_catalog(tmp_path, write=True, seasons={2007})
    assert first["teams"][sample]["pin_group"] == "sample_sha256"
    assert first["teams"][sample]["block_rows"] == 1
    manifest = json.loads((tmp_path / "release/manifest.json").read_text())
    for name, digest in manifest["sample_sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    before = _saved(tmp_path)
    pins = (tmp_path / "release/manifest.json").read_bytes()
    second = repair_catalog(tmp_path, write=True, seasons={2007})
    assert all(team["unchanged"] for team in second["teams"].values())
    assert _saved(tmp_path) == before
    assert (tmp_path / "release/manifest.json").read_bytes() == pins


def test_repair_catalog_ignores_non_chart_manifest_resources(tmp_path: Path) -> None:
    keys = _seed(tmp_path)
    manifest_path = tmp_path / "release/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["generated_sha256"]["docs/readme.md"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest))
    report = repair_catalog(tmp_path, seasons={2007})
    assert set(report["teams"]) == set(keys)


def test_repair_catalog_rejects_a_team_pinned_in_both_groups(tmp_path: Path) -> None:
    keys = _seed(tmp_path)
    key = next(iter(keys))
    manifest_path = tmp_path / "release/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    season, slug = key.split("/")
    moved = {
        name: digest
        for name, digest in manifest["generated_sha256"].items()
        if name.startswith(f"seasons/{key}/") or name == f"seasons/{season}/provenance/{slug}.csv"
    }
    manifest["sample_sha256"].update(moved)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="exactly one pin group"):
        repair_catalog(tmp_path, seasons={2007})
