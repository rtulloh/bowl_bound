"""Calibrate the rebuilt 1972 charts against published team strength.

The shared pre-PBP calibrator in :mod:`tools.chartgen.pre_pbp` runs the
real-engine balanced schedules and writes private game logs. This compatibility
wrapper keeps the historical 1972 report shape and CLI.

Run with ``python -m scripts.calibrate_1972_charts`` from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from scripts.audit_1972_charts import load_conference_records
from scripts.run_local_season import DEFAULT_MASTER_SEED
from tools.chartgen.pre_pbp import CalibrationThresholds as PackCalibrationThresholds
from tools.chartgen.pre_pbp import (
    calibrate_pack,
    load_source_pack,
)
from tools.chartgen.pre_pbp import compare_standings as _compare_pack_standings
from tools.chartgen.rebuild_1972 import SEASON

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PACK_PATH = Path("tools/chartgen/sources/1972-source-pack.json")
DEFAULT_ROOT = Path("seasons")
DEFAULT_SCORING_SOURCE = Path("tools/chartgen/sources/1972-scoring.json")
DEFAULT_OUTPUT = Path("private-data/calibration-1972")
DEFAULT_GAMES_PER_TEAM = 14
DEFAULT_SEASONS = 8
DEFAULT_MIN_WIN_CORRELATION = 0.70
DEFAULT_MIN_POINTS_CORRELATION = 0.80


@dataclass(frozen=True)
class CalibrationThresholds:
    """Declared release-screening thresholds for this generated panel."""

    min_win_pct_spearman: float = DEFAULT_MIN_WIN_CORRELATION
    min_points_for_spearman: float = DEFAULT_MIN_POINTS_CORRELATION
    min_points_against_spearman: float = DEFAULT_MIN_POINTS_CORRELATION


def _pack_thresholds(thresholds: CalibrationThresholds) -> PackCalibrationThresholds:
    return PackCalibrationThresholds(
        min_win_pct_spearman=thresholds.min_win_pct_spearman,
        min_points_for_spearman=thresholds.min_points_for_spearman,
        min_points_against_spearman=thresholds.min_points_against_spearman,
    )


def _legacy_comparison(
    comparison: Mapping[str, Any], thresholds: CalibrationThresholds
) -> dict[str, Any]:
    result = dict(comparison)
    teams: dict[str, Any] = {}
    for name, team in comparison["teams"].items():
        adapted = dict(team)
        source = adapted.get("source")
        if isinstance(source, Mapping):
            adapted["source"] = _legacy_source(source)
        adapted["residual_pg"] = adapted.pop("residual_pf_pg", None)
        adapted["residual_pa_pg"] = adapted.get("residual_pa_pg")
        teams[name] = adapted
    result["teams"] = teams
    result["thresholds"] = asdict(thresholds)
    return result


def _legacy_source(record: Mapping[str, Any]) -> dict[str, float]:
    wins = int(record["conf_wins"])
    losses = int(record["conf_losses"])
    ties = int(record.get("conf_ties", 0))
    total = wins + losses + ties
    return {
        "conference_wins": float(wins),
        "conference_win_pct": (wins + 0.5 * ties) / total if total else 0.0,
        "points_for_pg": float(record["points_for_pg"]),
        "points_against_pg": float(record["points_against_pg"]),
        "srs": float(record["srs"]),
    }


def compare_standings(
    standings: Mapping[str, Mapping[str, int]],
    scoring: Mapping[str, Mapping[str, Any]],
    *,
    games_per_team: int,
    seasons: int,
    thresholds: CalibrationThresholds | None = None,
) -> dict[str, Any]:
    """Compare simulated team strength with the published 1972 facts."""
    declared = thresholds or CalibrationThresholds()
    comparison = _compare_pack_standings(
        standings,
        scoring,
        season=SEASON,
        games_per_team=games_per_team,
        seasons=seasons,
        thresholds=_pack_thresholds(declared),
    )
    return _legacy_comparison(comparison, declared)


def _source_identity(path: Path) -> dict[str, str]:
    return {
        "path": str(path),
        "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
    }


def calibrate(
    root: Path = DEFAULT_ROOT,
    *,
    scoring_path: Path = DEFAULT_SCORING_SOURCE,
    output_root: Path = DEFAULT_OUTPUT,
    games_per_team: int = DEFAULT_GAMES_PER_TEAM,
    seasons: int = DEFAULT_SEASONS,
    master_seed: int = DEFAULT_MASTER_SEED,
    thresholds: CalibrationThresholds | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    """Run the generated season panel and return a public-safe report."""
    if seasons < 1:
        raise ValueError("seasons must be positive")
    scoring_payload = json.loads(Path(scoring_path).read_text(encoding="utf-8"))
    if scoring_payload.get("season") != SEASON:
        raise ValueError("scoring source must describe 1972")
    scoring = scoring_payload.get("teams")
    if not isinstance(scoring, dict):
        raise ValueError("scoring source has no teams")
    records, _srs, scoring_source = load_conference_records(scoring_path)
    declared = thresholds or CalibrationThresholds()
    pack = load_source_pack(PACK_PATH, repository_root=REPOSITORY_ROOT)
    pack = replace(
        pack,
        input_payloads={**pack.input_payloads, "scoring": scoring_payload},
    )
    seeds = tuple(master_seed + index for index in range(seasons))
    calibration = calibrate_pack(
        pack,
        seasons_root=root,
        output_root=output_root,
        games_per_team=games_per_team,
        training_seeds=seeds,
        validation_seeds=(),
        thresholds=_pack_thresholds(declared),
        repository_root=REPOSITORY_ROOT,
        progress=progress,
    )
    panel_result = calibration["panels"]["training"]
    comparison = _legacy_comparison(panel_result["comparison"], declared)
    report = {
        "schema_version": 1,
        "season": SEASON,
        "games_per_team": games_per_team,
        "seasons": seasons,
        "teams": comparison["teams"],
        "correlations": comparison["correlations"],
        "mae": comparison["mae"],
        "thresholds": comparison["thresholds"],
        "passed": panel_result["passed"],
        "failures": panel_result["failures"],
        "interpretation": comparison["interpretation"],
        "source": scoring_source,
        "source_identity": _source_identity(scoring_path),
        "panel": {
            "master_seed": master_seed,
            "seeds": list(seeds),
            "games_per_team": games_per_team,
            "seasons": seasons,
            "games": panel_result["games"],
            "failed_games": panel_result["failed_games"],
            "coaching_policy": "baseline",
            "rules": "regulation, advanced_ii=false",
        },
        "private_logs": list(panel_result.get("private_logs", [])),
        "source_strength_scope": (
            "Conference record uses published post-reversion results; points per game "
            "and SRS are season totals from Sports Reference."
        ),
        "limits": (
            "The schedule is generated and balanced, not the 1972 slate. The panel "
            "measures relative chart strength and scoring shape. It does not prove "
            "historical play-call or game-level fit. Cell-level placement and the four "
            "teams without team-specific kicking evidence remain modeled."
        ),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--scoring", type=Path, default=DEFAULT_SCORING_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--games-per-team", type=int, default=DEFAULT_GAMES_PER_TEAM)
    parser.add_argument("--seasons", type=int, default=DEFAULT_SEASONS)
    parser.add_argument("--seed", type=int, default=DEFAULT_MASTER_SEED)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--progress", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = calibrate(
            args.root,
            scoring_path=args.scoring,
            output_root=args.output,
            games_per_team=args.games_per_team,
            seasons=args.seasons,
            master_seed=args.seed,
            progress=args.progress,
        )
    except (OSError, ValueError) as error:
        print(f"calibrate-1972: {error}", file=sys.stderr)
        return 1
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
