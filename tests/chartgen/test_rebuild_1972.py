"""1972 supplemental derivation and profile rebuild preserve the run-first shape."""

import csv
import hashlib
import io
import json
import shutil
from pathlib import Path

import pytest

from bowl_bound.models import ResultKind, SpecialTeamsColumn, SupplementalColumn
from bowl_bound.team_csv import team_from_files
from tools.chartgen import pre_pbp, rebuild_1972
from tools.chartgen.historical_supplemental import derive_supplemental
from tools.chartgen.rebuild_1972 import _rebuild_team, load_profile, load_source

RUSH = ("Line Plunge", "Counter", "End Reverse", "Draw", "Option")
PASS = ("Screen", "Sprint Out", "Boot-leg", "Drop Back")


def _synthetic_offense(*, shift: int = 0) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["#", *RUSH, *PASS, "B", "QT", "Fumble", "QR"])
    for index, roll in enumerate(range(10, 40)):
        rushes = [((index * 3 + column) % 9) + 1 + shift for column in range(5)]
        passes = [
            (index + column) % 3 - 1 if (index + column) % 4 else 12 + column + shift
            for column in range(4)
        ]
        writer.writerow([roll, *rushes, *passes, "42", "-6", "R", "7"])
    return out.getvalue()


def _rows(text: str) -> dict[int, dict[str, str]]:
    return {int(row["#"]): row for row in csv.DictReader(io.StringIO(text))}


def test_supplemental_columns_are_team_specific_and_present() -> None:
    first = derive_supplemental(_synthetic_offense(), team="A", season=1972)
    second = derive_supplemental(_synthetic_offense(shift=1), team="B", season=1972)
    for column in SupplementalColumn:
        assert sorted(first.columns[column].values()) != sorted(second.columns[column].values())
        assert set(first.columns[column]) == set(range(10, 40))


def test_breakaway_keeps_run_first_tail_and_has_required_features() -> None:
    derivation = derive_supplemental(_synthetic_offense(), team="A", season=1972)
    tokens = derivation.columns[SupplementalColumn.BREAKAWAY]
    assert any(value == "TD" for value in tokens.values())
    assert sum(value.startswith("F") for value in tokens.values()) == 1
    assert any(value.startswith("OFF") for value in tokens.values())
    numeric = [int(v) for v in tokens.values() if v.lstrip("+-").isdigit()]
    assert min(numeric) >= 1
    assert derivation.receipt["B"]["spacing"]["worst_bad_run"] <= 3


def test_trapped_column_is_losses_not_zeros() -> None:
    derivation = derive_supplemental(_synthetic_offense(), team="A", season=1972)
    tokens = derivation.columns[SupplementalColumn.QUARTERBACK_TRAPPED]
    numeric = [int(v) for v in tokens.values() if v.lstrip("+-").isdigit()]
    assert numeric and all(value < 0 for value in numeric)
    assert any(value.startswith("DEF") for value in tokens.values())


def test_rebuild_uses_profile_and_produces_the_full_chart(tmp_path: Path) -> None:
    root = Path("seasons/1972")
    folder = root / "colorado"
    source, _ = load_source()
    profile = load_profile()
    output, receipt_text, provenance = _rebuild_team(root, "colorado", source, profile)
    receipt = json.loads(receipt_text)
    expected = profile["teams"]["Colorado"]
    offense = _rows(output["offense.csv"])
    assert output["team.yaml"] == (folder / "team.yaml").read_text()
    for play_id, play in enumerate(
        (
            "Line Plunge",
            "Counter",
            "End Reverse",
            "Draw",
            "Option",
            "Screen",
            "Sprint Out",
            "Boot-leg",
            "Drop Back",
        ),
        start=1,
    ):
        for roll in range(10, 40):
            assert offense[roll][play] == expected["offense"][str(play_id)][str(roll)]
    assert receipt["profile"]["offense_from_profile"] is True
    assert receipt["profile"]["defense_from_profile"] is True
    chart, _ = team_from_files(output, provenance)
    assert chart.recovery_range == range(10, 26)
    assert len(chart.offense) == 9 * 30
    assert len(chart.defense) == 6 * 9 * 5
    assert len(chart.supplemental) == 3 * 30
    assert len(chart.special_teams) == 6 * 30
    assert len(chart.pat_outcomes) == 30
    assert "preserved-1972-offense" in provenance
    assert "preserved-1972-defense" in provenance
    assert "team-offense-csv" in str(receipt["supplemental"])


def test_rebuild_generates_each_team_once_and_matches_receipt_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs_by_slug: dict[str, dict[str, str]] = {}
    generation_calls = 0
    original_outputs = pre_pbp._team_outputs

    def counting_outputs(pack, name, record, *, profile=None, source=None):
        nonlocal generation_calls
        generation_calls += 1
        result = original_outputs(pack, name, record, profile=profile, source=source)
        outputs_by_slug[record["slug"]] = result[0]
        return result

    pack_loads = 0
    original_load_pack = rebuild_1972._load_pack

    def counting_load_pack():
        nonlocal pack_loads
        pack_loads += 1
        return original_load_pack()

    monkeypatch.setattr(pre_pbp, "_team_outputs", counting_outputs)
    monkeypatch.setattr(rebuild_1972, "_load_pack", counting_load_pack)

    receipts = {
        record["slug"]: record for record in rebuild_1972.rebuild(tmp_path / "seasons" / "1972")
    }

    assert len(outputs_by_slug) == len(receipts) == 8
    assert generation_calls == 8
    assert pack_loads == 1
    for slug, record in receipts.items():
        expected = hashlib.sha256(
            "".join(
                f"{name}:{text}" for name, text in sorted(outputs_by_slug[slug].items())
            ).encode()
        ).hexdigest()
        assert record["sha256"] == expected


def test_rebuild_rejects_an_incomplete_profile(tmp_path: Path) -> None:
    source, _ = load_source()
    profile = load_profile()
    roster = dict(profile["teams"]["Colorado"])
    roster["offense"] = dict(roster["offense"])
    roster["offense"]["1"] = dict(roster["offense"]["1"])
    del roster["offense"]["1"]["39"]
    profile["teams"] = {**profile["teams"], "Colorado": roster}
    with pytest.raises(ValueError, match="offense is incomplete"):
        _rebuild_team(Path("seasons/1972"), "colorado", source, profile)


def test_rebuilt_team_loads_with_floor_and_preserved_source_identity(tmp_path: Path) -> None:
    root = Path("seasons/1972")
    source, _ = load_source()
    output, _, provenance = _rebuild_team(root, "iowa-state", source, load_profile())
    chart, metadata = team_from_files(output, provenance)
    assert (
        metadata.source_sha256
        == (root / "iowa-state" / "team.yaml")
        .read_text()
        .split("source_sha256: ")[1]
        .split("\n")[0]
    )
    field_goal = [c.cell for c in chart.special_teams if c.column is SpecialTeamsColumn.FIELD_GOAL]
    assert any(cell.kind is ResultKind.BLOCKED_KICK for cell in field_goal)
    assert any(cell.kind is ResultKind.FUMBLE for cell in field_goal)
    assert not any(cell.kind is ResultKind.YARDS and cell.yards == 0 for cell in field_goal)
    assert any(cell.cell.kind is ResultKind.PENALTY for cell in chart.special_teams)


def test_rebuild_updates_manifest_beside_custom_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_main = tmp_path / "main"
    shutil.copytree(
        Path(__file__).resolve().parents[2] / "tools/chartgen/sources",
        fake_main / "tools/chartgen/sources",
    )
    (fake_main / "release").mkdir(parents=True)
    main_manifest = fake_main / "release/manifest.json"
    main_manifest.write_text('{"generated_sha256": {}}\n', encoding="utf-8")
    monkeypatch.setattr(rebuild_1972, "REPOSITORY_ROOT", fake_main)

    repository = tmp_path / "staged"
    root = repository / "seasons" / "1972"
    (repository / "release").mkdir(parents=True)
    manifest = repository / "release/manifest.json"
    manifest.write_text('{"generated_sha256": {}, "runtime": []}\n', encoding="utf-8")

    rebuild_1972.rebuild(root, write=True, update_manifest=True)

    staged = json.loads(manifest.read_text(encoding="utf-8"))
    assert all(key.startswith("seasons/1972/") for key in staged["generated_sha256"])
    assert len(staged["generated_sha256"]) == 40
    assert main_manifest.read_text(encoding="utf-8") == '{"generated_sha256": {}}\n'
