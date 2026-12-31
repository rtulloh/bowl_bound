"""Synthetic checks for the 1972 season-strength calibration scorer."""

from scripts.calibrate_1972_charts import CalibrationThresholds, compare_standings

SCORING = {
    "Alpha": {
        "conf_wins": 6,
        "conf_losses": 1,
        "conf_ties": 0,
        "points_for_pg": 34.0,
        "points_against_pg": 12.0,
        "srs": 24.0,
    },
    "Beta": {
        "conf_wins": 4,
        "conf_losses": 2,
        "conf_ties": 1,
        "points_for_pg": 26.0,
        "points_against_pg": 18.0,
        "srs": 12.0,
    },
    "Gamma": {
        "conf_wins": 2,
        "conf_losses": 5,
        "conf_ties": 0,
        "points_for_pg": 18.0,
        "points_against_pg": 27.0,
        "srs": 2.0,
    },
    "Delta": {
        "conf_wins": 1,
        "conf_losses": 6,
        "conf_ties": 0,
        "points_for_pg": 12.0,
        "points_against_pg": 35.0,
        "srs": -6.0,
    },
}


def standings(reverse=False):
    values = {
        "Alpha": (8, 6, 0, 238, 84),
        "Beta": (6, 7, 1, 182, 126),
        "Gamma": (4, 9, 1, 126, 189),
        "Delta": (2, 12, 0, 84, 238),
    }
    if reverse:
        ordered = list(values)
        values = {ordered[index]: values[ordered[-1 - index]] for index in range(len(ordered))}
    return {
        name: {
            "wins": values[name][0],
            "losses": values[name][1],
            "ties": values[name][2],
            "points_for": values[name][3],
            "points_against": values[name][4],
        }
        for name in values
    }


def test_compare_standings_accepts_ordered_simulation() -> None:
    report = compare_standings(standings(), SCORING, games_per_team=14, seasons=1)

    assert report["passed"], report["failures"]
    assert report["correlations"] == {
        "win_pct": 1.0,
        "points_for_pg": 1.0,
        "points_against_pg": 1.0,
    }
    assert report["teams"]["Beta"]["sim"]["ties"] == 1
    assert report["teams"]["Beta"]["sim"]["win_pct"] == (6 + 0.5) / 14
    assert report["teams"]["Beta"]["source"] == {
        "conference_wins": 4.0,
        "conference_win_pct": (4 + 0.5) / 7,
        "points_for_pg": 26.0,
        "points_against_pg": 18.0,
        "srs": 12.0,
    }


def test_compare_standings_rejects_reversed_strength() -> None:
    reversed_standings = standings(reverse=True)
    report = compare_standings(reversed_standings, SCORING, games_per_team=14, seasons=1)

    assert not report["passed"]
    assert any("win_pct" in failure for failure in report["failures"])


def test_compare_standings_requires_every_source_team() -> None:
    report = compare_standings(
        standings(), {**SCORING, "Epsilon": SCORING["Delta"]}, games_per_team=14, seasons=1
    )

    assert not report["passed"]
    assert any("Epsilon" in failure for failure in report["failures"])


def test_thresholds_can_be_declared_for_a_scoped_panel() -> None:
    thresholds = CalibrationThresholds(0.50, 0.50, 0.50)
    report = compare_standings(
        standings(), SCORING, games_per_team=14, seasons=1, thresholds=thresholds
    )

    assert report["passed"]
    assert report["thresholds"]["min_win_pct_spearman"] == 0.50


def test_real_engine_smoke_writes_private_logs_and_public_summary(tmp_path) -> None:
    from pathlib import Path

    from scripts.calibrate_1972_charts import calibrate

    report = calibrate(
        Path("seasons"),
        output_root=tmp_path,
        games_per_team=2,
        seasons=1,
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0),
    )

    assert report["panel"]["games"] == 8
    assert report["panel"]["failed_games"] == 0
    assert len(list(tmp_path.rglob("*.json.gz"))) == 8
    assert report["source_identity"]["sha256"]
    assert "not the 1972 slate" in report["limits"]
    assert "private_logs" not in report
