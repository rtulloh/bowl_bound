"""Calibration panels must request and enforce save/replay verification."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from scripts.run_local_season import GameSpec
from tools.chartgen.pre_pbp import SourcePackError, _run_panel


def _spec() -> GameSpec:
    return GameSpec(number=1, season=1984, away_id="1984/colorado", home_id="1984/nebraska", seed=7)


def test_calibration_panel_requests_replay_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[bool] = []

    def fake_build_schedule(entries, *, games_per_team, master_seed):
        return [_spec()]

    def fake_play_one(spec, teams, *, verify_replay=False):
        calls.append(verify_replay)
        return {"status": "failed"}

    monkeypatch.setattr("scripts.run_local_season.build_schedule", fake_build_schedule)
    monkeypatch.setattr("scripts.run_local_season._play_one", fake_play_one)

    with pytest.raises(SourcePackError, match="failed games"):
        _run_panel([], {}, seeds=[7], games_per_team=1, output_root=tmp_path)

    assert calls == [True]


def test_calibration_panel_rejects_passed_game_without_replay_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_build_schedule(entries, *, games_per_team, master_seed):
        return [_spec()]

    def fake_play_one(spec, teams, *, verify_replay=False):
        return {
            "status": "passed",
            "save_replay": {
                "requested": verify_replay,
                "checkpoint_verified": False,
                "final_replay_verified": False,
            },
        }

    def fake_run_games(specs, play, progress=None):
        return [play(spec) for spec in specs]

    monkeypatch.setattr("scripts.run_local_season.build_schedule", fake_build_schedule)
    monkeypatch.setattr("scripts.run_local_season._play_one", fake_play_one)
    monkeypatch.setattr("scripts.run_local_season.run_games", fake_run_games)

    with pytest.raises(SourcePackError, match="save/replay verification"):
        _run_panel([], {}, seeds=[7], games_per_team=1, output_root=tmp_path)


def test_calibration_panel_persists_failed_game_log_before_raising(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_build_schedule(entries, *, games_per_team, master_seed):
        return [_spec()]

    def fake_play_one(spec, teams, *, verify_replay=False):
        return {"status": "failed", "error_detail": "forced failure"}

    monkeypatch.setattr("scripts.run_local_season.build_schedule", fake_build_schedule)
    monkeypatch.setattr("scripts.run_local_season._play_one", fake_play_one)

    with pytest.raises(SourcePackError, match="failed games"):
        _run_panel([], {}, seeds=[7], games_per_team=1, output_root=tmp_path)

    logs = list(tmp_path.glob("seed-7-*/game-1984-0001.json.gz"))
    assert len(logs) == 1
    with gzip.open(logs[0], "rt", encoding="utf-8") as source:
        assert json.load(source)["error_detail"] == "forced failure"


def test_calibration_panel_reuses_output_root_without_directory_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_build_schedule(entries, *, games_per_team, master_seed):
        return [_spec()]

    def fake_play_one(spec, teams, *, verify_replay=False):
        return {
            "status": "passed",
            "teams": {"home": spec.home_id, "away": spec.away_id},
            "final": {"home_score": 0, "away_score": 0},
            "coaching_calls": [],
            "engine_log": [],
            "save_replay": {
                "requested": True,
                "checkpoint_verified": True,
                "final_replay_verified": True,
            },
        }

    monkeypatch.setattr("scripts.run_local_season.build_schedule", fake_build_schedule)
    monkeypatch.setattr("scripts.run_local_season._play_one", fake_play_one)
    monkeypatch.setattr("tools.chartgen.pre_pbp.time.time_ns", lambda: 123456789)

    first = _run_panel([], {}, seeds=[7], games_per_team=1, output_root=tmp_path)
    second = _run_panel([], {}, seeds=[7], games_per_team=1, output_root=tmp_path)

    assert first[2] != second[2]
    assert len(list(tmp_path.rglob("*.json.gz"))) == 2
