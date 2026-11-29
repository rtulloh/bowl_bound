"""Calibrate the rebuilt 1972 charts against published team strength.

The script plays deterministic, generated round-robin seasons with the real
engine and baseline coaching. It then compares simulated win percentage and
points per game against the Sports Reference 1972 Big Eight summary. The
generated schedule is intentionally not the historical schedule, so this is a
team-strength sanity check, not a reconstruction of the 1972 season.

Detailed game logs are private. A public-safe report contains only aggregate
metrics, declared thresholds and limitations.

Run with ``python -m scripts.calibrate_1972_charts`` from the repository root.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from bowl_bound.team_catalog import TeamCatalog
from scripts.audit_1972_charts import _spearman, load_conference_records
from scripts.run_local_season import (
    DEFAULT_MASTER_SEED,
    _play_one,
    _summary,
    build_schedule,
    run_games,
)

DEFAULT_ROOT = Path("seasons")
DEFAULT_SCORING_SOURCE = Path("tools/chartgen/sources/1972-scoring.json")
DEFAULT_OUTPUT = Path("private-data/calibration-1972")
SEASON = 1972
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


def _team_strength(record: Mapping[str, Any]) -> dict[str, float]:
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


def _simulated_strength(
    record: Mapping[str, int], *, games_per_team: int, seasons: int
) -> dict[str, float]:
    total_games = games_per_team * seasons
    wins = int(record["wins"])
    losses = int(record["losses"])
    ties = int(record["ties"])
    played = wins + losses + ties
    if played != total_games:
        raise ValueError(f"standings game count {played} differs from {total_games}")
    return {
        "games": played,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "win_pct": (wins + 0.5 * ties) / played if played else 0.0,
        "points_for_pg": record["points_for"] / played if played else 0.0,
        "points_against_pg": record["points_against"] / played if played else 0.0,
    }


def compare_standings(
    standings: Mapping[str, Mapping[str, int]],
    scoring: Mapping[str, Mapping[str, Any]],
    *,
    games_per_team: int,
    seasons: int,
    thresholds: CalibrationThresholds | None = None,
) -> dict[str, Any]:
    """Compare simulated team strength with the published 1972 facts.

    ``standings`` accepts the local-season summary shape, including the
    ``season/slug`` team identifiers. Source names map through ``scoring``.
    """
    thresholds = thresholds or CalibrationThresholds()
    failures: list[str] = []
    names = list(scoring)
    simulated: dict[str, dict[str, float]] = {}
    normalized: dict[str, Mapping[str, int]] = {}
    for key, record in standings.items():
        slug = key.split("/", 1)[1] if "/" in key else key
        name = next(
            (
                candidate
                for candidate in names
                if candidate.casefold().replace(" ", "-") == slug.casefold()
            ),
            None,
        )
        if name is None:
            name = next(
                (candidate for candidate in names if candidate.casefold() == key.casefold()),
                None,
            )
        if name is None:
            failures.append(f"unknown simulated team: {key}")
            continue
        if name in simulated:
            failures.append(f"duplicate simulated team: {name}")
            continue
        try:
            simulated[name] = _simulated_strength(
                record, games_per_team=games_per_team, seasons=seasons
            )
        except ValueError as error:
            failures.append(f"{name}: {error}")
        normalized[name] = record

    present = [name for name in names if name in simulated]
    missing = sorted(set(names) - set(present))
    if missing:
        failures.append(f"missing simulated teams: {', '.join(missing)}")

    source = {name: _team_strength(scoring[name]) for name in names}
    metrics: dict[str, dict[str, float]] = {}
    if len(present) >= 2:
        for metric, source_key, minimum in (
            ("win_pct", "conference_win_pct", thresholds.min_win_pct_spearman),
            ("points_for_pg", "points_for_pg", thresholds.min_points_for_spearman),
            ("points_against_pg", "points_against_pg", thresholds.min_points_against_spearman),
        ):
            value = _spearman(
                [simulated[name][metric] for name in present],
                [source[name][source_key] for name in present],
            )
            metrics[metric] = value
            if value < minimum:
                failures.append(f"{metric} Spearman {value:.3f} is below {minimum:.2f}")

    teams = {
        name: {
            "source": source[name],
            "sim": simulated.get(name),
            "residual_pg": (
                simulated[name]["points_for_pg"] - source[name]["points_for_pg"]
                if name in simulated
                else None
            ),
            "residual_pa_pg": (
                simulated[name]["points_against_pg"] - source[name]["points_against_pg"]
                if name in simulated
                else None
            ),
        }
        for name in names
    }
    return {
        "schema_version": 1,
        "season": SEASON,
        "games_per_team": games_per_team,
        "seasons": seasons,
        "teams": teams,
        "correlations": metrics,
        "thresholds": asdict(thresholds),
        "passed": not failures,
        "failures": failures,
        "interpretation": (
            "Generated balanced schedules with baseline coaching; a coarse "
            "team-strength sanity check, not a historical schedule fit."
        ),
    }


def _selected_entries(root: Path) -> tuple[TeamCatalog, tuple[Any, ...]]:
    catalog = TeamCatalog(root)
    if catalog.problems:
        raise ValueError(f"local catalog has unreadable teams: {catalog.problems[0]}")
    entries = tuple(entry for entry in catalog.teams() if entry.season == SEASON)
    if not entries:
        raise ValueError("no readable 1972 teams")
    return catalog, entries


def _source_identity(path: Path) -> dict[str, str]:
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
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
    scoring_payload = json.loads(scoring_path.read_text(encoding="utf-8"))
    if scoring_payload.get("season") != SEASON:
        raise ValueError("scoring source must describe 1972")
    scoring = scoring_payload.get("teams")
    if not isinstance(scoring, dict):
        raise ValueError("scoring source has no teams")
    records, _srs, scoring_source = load_conference_records(scoring_path)
    catalog, entries = _selected_entries(root)
    if {entry.name for entry in entries} != set(records):
        raise ValueError("1972 chart catalog and scoring source disagree")

    teams = {entry.key: catalog.load_with_metadata(entry.key) for entry in entries}
    totals: dict[str, dict[str, int]] = defaultdict(
        lambda: {"wins": 0, "losses": 0, "ties": 0, "points_for": 0, "points_against": 0}
    )
    run_dirs: list[str] = []
    games_total = failed_total = 0
    for index in range(seasons):
        seed = master_seed + index
        specs = build_schedule(entries, games_per_team=games_per_team, master_seed=seed)
        run_dir = output_root / f"seed-{seed}-{time.time_ns() % 1_000_000:06d}"
        run_dir.mkdir(parents=True, exist_ok=False)

        def play(spec, directory=run_dir):
            result = _play_one(spec, teams)
            with gzip.open(
                directory / f"game-{spec.season}-{spec.number:04d}.json.gz",
                "wt",
                encoding="utf-8",
            ) as output:
                json.dump(result, output, sort_keys=True)
                output.write("\n")
            return result

        def show(done: int, total: int, result: dict[str, Any], label=seed) -> None:
            if progress:
                status = result.get("status", "failed")
                print(f"[seed {label}] {done}/{total} {status}", flush=True)

        season_results = run_games(specs, play, show)
        summary = _summary(season_results)
        if summary["failed"]:
            raise ValueError(f"seed {seed} has {summary['failed']} failed games")
        games_total += summary["games"]
        failed_total += summary["failed"]
        for key, record in summary["standings"].items():
            totals[key]["wins"] += record["wins"]
            totals[key]["losses"] += record["losses"]
            totals[key]["ties"] += record["ties"]
            totals[key]["points_for"] += record["points_for"]
            totals[key]["points_against"] += record["points_against"]
        run_dirs.append(str(run_dir))

    report = compare_standings(
        totals,
        scoring,
        games_per_team=games_per_team,
        seasons=seasons,
        thresholds=thresholds,
    )
    report.update(
        source=scoring_source,
        source_identity=_source_identity(scoring_path),
        panel={
            "master_seed": master_seed,
            "seeds": [master_seed + index for index in range(seasons)],
            "games_per_team": games_per_team,
            "seasons": seasons,
            "games": games_total,
            "failed_games": failed_total,
            "coaching_policy": "baseline",
            "rules": "regulation, advanced_ii=false",
        },
        private_logs=run_dirs,
        source_strength_scope=(
            "Conference record uses published post-reversion results; points per game "
            "and SRS are season totals from Sports Reference."
        ),
        limits=(
            "The schedule is generated and balanced, not the 1972 slate. The panel "
            "measures relative chart strength and scoring shape. It does not prove "
            "historical play-call or game-level fit. Cell-level placement and the four "
            "teams without team-specific kicking evidence remain modeled."
        ),
    )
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
