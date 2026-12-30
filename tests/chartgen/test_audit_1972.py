"""The scoped 1972 audit accepts the rebuild and rejects clone regressions."""

import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from bowl_bound.team_csv import load_team, provenance_to_csv, team_to_files
from scripts.audit_1972_charts import audit

ROOT = Path("seasons/1972")


def test_rebuilt_cohort_passes_the_scoped_audit() -> None:
    report = audit(ROOT)
    assert report["passed"], report["failures"]
    assert len(report["teams"]) == 8
    assert report["strength_correlation"] >= 0.70
    assert set(report["features_required"]) <= set(report["teams"][0]["features"])
    for team in report["teams"]:
        masses = team["run_first_numeric_mass"]
        assert masses["rush"] > masses["pass"], team["name"]


def test_audit_preserves_legacy_1972_report_fields() -> None:
    report = audit(ROOT)
    assert report["strength_basis"] == (
        "net mass-weighted offense yardage vs conference win percentage"
    )
    assert report["teams"][0]["field_goal_rows"]
    assert (
        report["catalog_sha256"]
        == hashlib.sha256(
            json.dumps(
                {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted(ROOT.rglob("*.csv"))
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
    )


def test_audit_detects_a_cloned_special_column(tmp_path: Path) -> None:
    season = tmp_path / "1972"
    season.mkdir()
    for folder in sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name != "provenance"):
        target = season / folder.name
        target.mkdir()
        for name in ("offense.csv", "defense.csv", "special.csv", "team.yaml"):
            (target / name).write_bytes((folder / name).read_bytes())
    provenance = season / "provenance"
    provenance.mkdir()
    source = ROOT / "provenance"
    for path in source.glob("*.csv"):
        (provenance / path.name).write_bytes(path.read_bytes())

    # Clone one team's special CSV onto another team and swap only the
    # special/special-provenance rows, so the loader accepts the bytes and only
    # the distinctness rule can catch the regression.
    donor = ROOT / "colorado"
    (season / "nebraska" / "special.csv").write_bytes((donor / "special.csv").read_bytes())
    donor_rows = (source / "colorado.csv").read_text().splitlines()
    target_rows = (provenance / "nebraska.csv").read_text().splitlines()
    donor_special = [row for row in donor_rows if row.split(",")[0] in {"special_teams", "pat"}]
    merged = [row for row in target_rows if row.split(",")[0] not in {"special_teams", "pat"}]
    (provenance / "nebraska.csv").write_text("\n".join([*merged, *donor_special]) + "\n")

    report = audit(season)
    assert not report["passed"]
    assert any("special column" in failure for failure in report["failures"])


def test_audit_detects_a_modern_pass_heavy_offense(tmp_path: Path) -> None:
    season = tmp_path / "1972"
    shutil.copytree(ROOT, season)
    offense = season / "colorado" / "offense.csv"
    rows = offense.read_text().splitlines()
    header, data = rows[0].split(","), [row.split(",") for row in rows[1:]]
    rush = [
        header.index(name)
        for name in header
        if name in {"Line Plunge", "Counter", "End Reverse", "Draw", "Option"}
    ]
    passing = [
        header.index(name)
        for name in header
        if name in {"Screen", "Sprint Out", "Boot-leg", "Drop Back"}
    ]
    for row in data:
        for index in rush:
            if row[index].isdigit() and int(row[index]) > 0:
                row[index] = "0"
        for index in passing:
            if row[index].isdigit() and int(row[index]) > 0:
                row[index] = "99"
    offense.write_text("\n".join([",".join(header), *(",".join(row) for row in data)]) + "\n")

    report = audit(season)
    assert not report["passed"]
    assert any("run-first offense shape" in failure for failure in report["failures"])


def test_audit_detects_a_strength_order_reversal(tmp_path: Path) -> None:
    season = tmp_path / "1972"
    shutil.copytree(ROOT, season)
    strong_chart, metadata = load_team(season, "oklahoma")
    weak_chart = replace(strong_chart, name="Kansas State")
    folder = season / "kansas-state"
    for name, text in team_to_files(weak_chart, metadata).items():
        (folder / name).write_text(text)
    (season / "provenance" / "kansas-state.csv").write_text(provenance_to_csv(weak_chart, metadata))

    report = audit(season)
    assert not report["passed"]
    assert any("strength correlation" in failure for failure in report["failures"])


def test_audit_uses_the_published_post_reversion_standings() -> None:
    from scripts.audit_1972_charts import load_conference_records

    records, _srs, source = load_conference_records()
    assert records["Nebraska"] == (5, 1)
    assert records["Oklahoma"] == (6, 1)
    assert records["Colorado"] == (4, 3)
    assert records["Iowa State"] == (2, 4)
    assert "sports-reference.com" in source
    report = audit(ROOT)
    assert {team["name"]: tuple(team["conference_record"]) for team in report["teams"]} == records


def test_audit_rejects_a_root_that_is_not_the_1972_season(tmp_path: Path) -> None:
    other_season = tmp_path / "2007"
    other_season.mkdir()
    with pytest.raises(ValueError, match="1972 audit root must be a seasons/1972 directory"):
        audit(other_season)
