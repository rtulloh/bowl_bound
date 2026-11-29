"""Owner-directed SOP/BLP floor preserves source-supported Option evidence."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from bowl_bound.models import ChartColor, NormalizedCell, Play, ResultKind
from bowl_bound.normalization import CELL_LEGEND
from bowl_bound.team_csv import load_team
from tests.synthetic_teams import _with_legend_color, team_chart, write_team
from tests.test_models import provenance
from tools.chartgen.generate import offensive_weights
from tools.chartgen.option_floor import POLICY, add_branch_floor, branch_counts
from tools.chartgen.repair_option_branches import repair_catalog


def _option(chart):
    return [r for r in chart.offense if r.play is Play.FIVE]


def _branch(kind: ResultKind) -> NormalizedCell:
    token = "SOP" if kind is ResultKind.SPRINT_OUT_PASS else "BLP"
    return _with_legend_color(
        NormalizedCell(
            kind,
            replace(
                provenance(),
                original_text=token,
                rgb_color=CELL_LEGEND[ChartColor.WHITE].rgb_color,
            ),
        )
    )


def test_floor_adds_one_light_sop_and_blp_without_touching_other_plays() -> None:
    chart = team_chart("Option Floor", season=2007)
    repaired, report = add_branch_floor(chart)
    option = _option(repaired)
    weights = offensive_weights()
    sop = [r for r in option if r.cell.kind is ResultKind.SPRINT_OUT_PASS]
    blp = [r for r in option if r.cell.kind is ResultKind.BOOTLEG_PASS]
    assert len(sop) == 1 and len(blp) == 1
    assert {r.roll for r in sop}.isdisjoint({r.roll for r in blp})
    assert all(weights[r.roll] <= 2 for r in (*sop, *blp))
    assert all(POLICY in r.cell.provenance.original_text for r in (*sop, *blp))
    assert len(report["changed"]) == 2
    assert [r for r in repaired.offense if r.play is not Play.FIVE] == [
        r for r in chart.offense if r.play is not Play.FIVE
    ]


def test_floor_is_idempotent_and_preserves_existing_branch_cells() -> None:
    chart = team_chart("Existing Branch", season=2007)
    source = tuple(
        replace(r, cell=_branch(ResultKind.SPRINT_OUT_PASS))
        if r.play is Play.FIVE and r.roll == 10
        else replace(r, cell=_branch(ResultKind.BOOTLEG_PASS))
        if r.play is Play.FIVE and r.roll == 11
        else r
        for r in chart.offense
    )
    chart = replace(chart, offense=source)
    repaired, report = add_branch_floor(chart)
    assert repaired == chart
    assert report["changed"] == []
    assert branch_counts(repaired) == {"SOP": 1, "BLP": 1}


def test_floor_adds_only_the_missing_branch() -> None:
    chart = team_chart("Partial Branch", season=2007)
    source = tuple(
        replace(r, cell=_branch(ResultKind.SPRINT_OUT_PASS))
        if r.play is Play.FIVE and r.roll == 12
        else r
        for r in chart.offense
    )
    repaired, report = add_branch_floor(replace(chart, offense=source))
    assert branch_counts(repaired) == {"SOP": 1, "BLP": 1}
    assert len(report["changed"]) == 1
    assert report["changed"][0]["branch"] == "BLP"


def test_floor_preserves_penalty_and_fumble_rows_outside_play_five() -> None:
    chart = team_chart("Preserve Specials", season=2007)
    repaired, _ = add_branch_floor(chart)
    for play in (Play.ONE, Play.NINE):
        assert [r for r in repaired.offense if r.play is play] == [
            r for r in chart.offense if r.play is play
        ]


def test_floor_never_replaces_existing_play_five_special_rows() -> None:
    from bowl_bound.models import PenaltyCode, PenaltyData, PenaltyTeam

    chart = team_chart("Preserve Option Specials", season=2007)
    specials = {
        10: _with_legend_color(
            NormalizedCell(
                ResultKind.FUMBLE,
                replace(provenance(), original_text="F"),
                yards=-3,
            )
        ),
        11: _with_legend_color(
            NormalizedCell(
                ResultKind.PENALTY,
                replace(provenance(), original_text="OFF 5"),
                penalty=PenaltyData(PenaltyTeam.OFFENSE, PenaltyCode.FIVE_YARDS),
            )
        ),
    }
    source = tuple(
        replace(r, cell=specials[r.roll]) if r.play is Play.FIVE and r.roll in specials else r
        for r in chart.offense
    )
    repaired, report = add_branch_floor(replace(chart, offense=source))
    changed = {entry["row"] for entry in report["changed"]}
    assert changed.isdisjoint(specials)
    preserved = {r.roll: r.cell for r in repaired.offense if r.play is Play.FIVE}
    assert preserved[10].kind is ResultKind.FUMBLE
    assert preserved[11].kind is ResultKind.PENALTY
    assert branch_counts(repaired) == {"SOP": 1, "BLP": 1}


def _pin(root: Path, key: str) -> None:
    (root / "release").mkdir(parents=True, exist_ok=True)
    season, slug = key.split("/")
    pins = {}
    for name in ("offense.csv", "defense.csv", "special.csv", "team.yaml"):
        relative = f"seasons/{key}/{name}"
        pins[relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    relative = f"seasons/{season}/provenance/{slug}.csv"
    pins[relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    (root / "release/manifest.json").write_text(
        json.dumps({"generated_sha256": pins}), encoding="utf-8"
    )


def test_catalog_repair_rewrites_only_missing_branch_teams_and_repins(tmp_path: Path) -> None:
    key = write_team(tmp_path / "seasons", team_chart("Catalog Legacy", season=2007))
    _pin(tmp_path, key)
    before = (tmp_path / "seasons/2007/catalog-legacy/defense.csv").read_bytes()
    report = repair_catalog(tmp_path, write=True)
    assert report["changed_teams"] == 1
    assert report["teams"][key]["after"] == {"SOP": 1, "BLP": 1}
    chart, _ = load_team(tmp_path / "seasons/2007", "catalog-legacy")
    assert branch_counts(chart) == {"SOP": 1, "BLP": 1}
    assert (tmp_path / "seasons/2007/catalog-legacy/defense.csv").read_bytes() == before
    manifest = json.loads((tmp_path / "release/manifest.json").read_text())
    for name, digest in manifest["generated_sha256"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest


def test_repair_is_filesystem_idempotent(tmp_path: Path) -> None:
    key = write_team(tmp_path / "seasons", team_chart("Catalog Stable", season=2007))
    _pin(tmp_path, key)
    repair_catalog(tmp_path, write=True)
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    report = repair_catalog(tmp_path, write=True)
    after = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert report["changed_teams"] == 0
    assert after == before
