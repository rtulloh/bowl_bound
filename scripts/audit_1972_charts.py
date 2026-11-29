"""Audit the rebuilt 1972 charts against source facts and player-facing rules.

This scoped gate checks the eight rebuilt teams for the DATA-074 contract:
feature coverage, run-first shape, measured special-team marginals, field-goal
mishap floors, team strength ordering, chart distinctness, distributed negative
outcomes, and no overlap with the fictional sample-team charts.

Run with ``python -m scripts.audit_1972_charts`` from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bowl_bound.models import ResultKind, SpecialTeamsColumn, SupplementalColumn
from bowl_bound.team_csv import load_team
from tools.chartgen.rebuild_1972 import SEASON, load_source
from tools.chartgen.sparse_special import _outcome_class, _weights

DEFAULT_ROOT = Path("seasons/1972")
MAX_BOTTOM_NEGATIVE = 5
MAX_BAD_RUN = 3
MEAN_TOLERANCE = 1.5
MIN_STRENGTH_CORRELATION = 0.60
RUSH_PLAYS = frozenset(range(1, 6))
PASS_PLAYS = frozenset(range(6, 10))
DEFAULT_SCORING_SOURCE = Path("tools/chartgen/sources/1972-scoring.json")
OFFENSE_FEATURES = {
    "numeric",
    "no_gain",
    "penalty",
    "block",
    "fumble",
    "interception",
    "touchdown",
    "SOP",
    "BLP",
    "QT",
    "QR",
    "B",
}
REQUIRED_FEATURES = OFFENSE_FEATURES | {"block", "touchdown", "QR-reference"}
SAMPLE_SLUGS = ("cedar-valley", "harbor-tech")


def _cell_kind(cell) -> str:
    if cell.kind is ResultKind.YARDS:
        return str(cell.yards)
    if cell.kind is ResultKind.PENALTY:
        return "penalty"
    return cell.kind.value


def _tokens(chart, column: SpecialTeamsColumn) -> dict[int, str]:
    return {
        cell.roll: _cell_kind(cell.cell) for cell in chart.special_teams if cell.column is column
    }


def _supplemental_tokens(chart, column: SupplementalColumn) -> dict[int, str]:
    return {
        cell.roll: _cell_kind(cell.cell) for cell in chart.supplemental if cell.column is column
    }


def _nested_bad_run(tokens: dict[int, str]) -> tuple[int, int]:
    classes = [_outcome_class(tokens[row]) for row in range(10, 40)]
    worst = run = 1
    for previous, current in zip(classes, classes[1:], strict=False):
        if previous == "bad" and current == "bad":
            run += 1
            worst = max(worst, run)
        else:
            run = 1
    return worst, sum(value == "bad" for value in classes[-10:])


def _numeric_by_mass(tokens: dict[int, str]) -> tuple[float | None, int]:
    weights = _weights()
    total = mass = 0
    for row, token in tokens.items():
        if token.lstrip("+-").isdigit():
            total += int(token) * weights[row]
            mass += weights[row]
    return (total / mass if mass else None), mass


def _positive_numeric_mass(chart, plays: frozenset[int]) -> int:
    """Return dice mass on positive numeric cells for one offensive family."""
    weights = _weights()
    return sum(
        weights[cell.roll]
        for cell in chart.offense
        if int(cell.play) in plays
        and cell.cell.kind is ResultKind.YARDS
        and (cell.cell.yards or 0) > 0
    )


def _numeric_yardage_mass(chart) -> int:
    """Return mass-weighted net yardage across all ordinary offense cells."""
    weights = _weights()
    return sum(
        weights[cell.roll] * (cell.cell.yards or 0)
        for cell in chart.offense
        if cell.cell.kind is ResultKind.YARDS
    )


def _played_offense_features(chart) -> set[str]:
    """Return the player-facing feature classes present in the play columns."""
    features: set[str] = set()
    for record in chart.offense:
        cell = record.cell
        if cell.kind is ResultKind.YARDS:
            features.add("numeric" if cell.yards else "no_gain")
        else:
            features.add(cell.kind.value)
            if cell.kind is ResultKind.QUARTERBACK_RUN:
                features.add("QR-reference")
    for record in chart.supplemental:
        if record.column is SupplementalColumn.BREAKAWAY:
            features.add("B")
        elif record.column is SupplementalColumn.QUARTERBACK_TRAPPED:
            features.add("QT")
        elif record.column is SupplementalColumn.QUARTERBACK_RUN:
            features.add("QR")
    for record in chart.special_teams:
        if record.cell.kind is ResultKind.BLOCKED_KICK:
            features.add("block")
        elif record.cell.kind is ResultKind.TOUCHDOWN:
            features.add("touchdown")
    return features


def _rank(values: list[float]) -> list[int]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0] * len(values)
    cursor = 0
    while cursor < len(order):
        stop = cursor + 1
        while stop < len(order) and values[order[stop]] == values[order[cursor]]:
            stop += 1
        average = (cursor + stop - 1) / 2 + 1
        for index in order[cursor:stop]:
            ranks[index] = average
        cursor = stop
    return ranks


def _spearman(xs: list[float], ys: list[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("correlation needs at least two paired values")
    rx, ry = _rank(xs), _rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    numerator = sum((x - mx) * (y - my) for x, y in zip(rx, ry, strict=True))
    denominator = (sum((x - mx) ** 2 for x in rx) * sum((y - my) ** 2 for y in ry)) ** 0.5
    if denominator == 0:
        raise ValueError("correlation is undefined for a constant series")
    return numerator / denominator


def load_conference_records(
    path: Path = DEFAULT_SCORING_SOURCE,
) -> tuple[dict[str, tuple[int, int]], dict[str, float], str]:
    """Read the published 1972 standings and scoring facts.

    Sports Reference is the external authority for this coarse strength check.
    The conference record uses the published post-reversion values, not an
    inferred bowl or poll ranking.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("season") != SEASON:
        raise ValueError("1972 scoring source must describe season 1972")
    teams = payload.get("teams")
    if not isinstance(teams, dict) or not teams:
        raise ValueError("1972 scoring source has no teams")
    records: dict[str, tuple[int, int]] = {}
    srs: dict[str, float] = {}
    for name, value in teams.items():
        try:
            wins = int(value["conf_wins"])
            losses = int(value["conf_losses"])
            rating = float(value["srs"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"1972 scoring source is invalid for {name}") from error
        if wins < 0 or losses < 0 or wins + losses > 9:
            raise ValueError(f"1972 conference record is invalid for {name}")
        records[name] = (wins, losses)
        srs[name] = rating
    return records, srs, str(payload.get("source") or "")


def scoring_signal(records: Mapping[str, tuple[int, int]], name: str, *, basis: str) -> float:
    """Return one declared external strength value for the audit."""
    wins, losses = records[name]
    if basis == "wins":
        return float(wins)
    if basis == "win_pct":
        total = wins + losses
        return wins / total if total else 0.0
    raise ValueError("unknown 1972 strength basis")


def _sample_hashes(root: Path) -> dict[str, set[bytes]]:
    """Hash fictional sample CSVs and committed chart/provenance play files."""
    season = root.parent
    files: set[bytes] = set()
    for slug in SAMPLE_SLUGS:
        folder = season / "2007" / slug
        if not folder.is_dir():
            continue
        for name in ("offense.csv", "defense.csv", "special.csv"):
            files.add((folder / name).read_bytes())
        provenance = season / "2007" / "provenance" / f"{slug}.csv"
        if provenance.is_file():
            files.add(provenance.read_bytes())
    return {"bytes": files}


def audit(
    root: Path = DEFAULT_ROOT,
    source_path: Path | None = None,
    *,
    scoring_path: Path = DEFAULT_SCORING_SOURCE,
) -> dict[str, Any]:
    """Return a pass/fail report for the eight rebuilt 1972 teams."""
    source, _payload = load_source(source_path) if source_path else load_source()
    conference, srs, scoring_source = load_conference_records(scoring_path)
    special_blobs: dict[str, set[tuple[str, ...]]] = {}
    supplemental_blobs: dict[str, set[tuple[str, ...]]] = {}
    failures: list[str] = []
    teams: list[dict[str, Any]] = []
    sample = _sample_hashes(root)
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and p.name != "provenance"):
        chart, metadata = load_team(root, folder.name)
        specials: dict[str, dict[int, str]] = {}
        supplemental: dict[str, dict[int, str]] = {}
        for column in SpecialTeamsColumn:
            tokens = _tokens(chart, column)
            specials[column.value] = tokens
            special_blobs.setdefault(column.value, set()).add(
                tuple(tokens[r] for r in range(10, 40))
            )
            worst, bottom = _nested_bad_run(tokens)
            if worst > MAX_BAD_RUN and column is not SpecialTeamsColumn.FIELD_GOAL:
                failures.append(f"{folder.name}/{column.value}: bad run {worst}")
            if bottom > MAX_BOTTOM_NEGATIVE:
                failures.append(f"{folder.name}/{column.value}: {bottom} bottom negatives")
        for column in SupplementalColumn:
            tokens = _supplemental_tokens(chart, column)
            supplemental[column.value] = tokens
            supplemental_blobs.setdefault(column.value, set()).add(
                tuple(tokens[r] for r in range(10, 40))
            )
            worst, _ = _nested_bad_run(tokens)
            if worst > MAX_BAD_RUN and column is not SupplementalColumn.QUARTERBACK_TRAPPED:
                failures.append(f"{folder.name}/{column.value}: bad run {worst}")

        rush_mass = _positive_numeric_mass(chart, RUSH_PLAYS)
        pass_mass = _positive_numeric_mass(chart, PASS_PLAYS)
        if rush_mass <= pass_mass:
            failures.append(
                f"{folder.name}: lost run-first offense shape "
                f"({rush_mass} rush vs {pass_mass} pass)"
            )

        field_goal = [
            cell.cell
            for cell in chart.special_teams
            if cell.column is SpecialTeamsColumn.FIELD_GOAL
        ]
        if not any(c.kind is ResultKind.BLOCKED_KICK and c.yards == -7 for c in field_goal):
            failures.append(f"{folder.name}: missing BK -7")
        if not any(c.kind is ResultKind.FUMBLE and c.yards == -7 for c in field_goal):
            failures.append(f"{folder.name}: missing F -7")
        if any(c.kind is ResultKind.YARDS and c.yards == 0 for c in field_goal):
            failures.append(f"{folder.name}: numeric zero field goal")

        features = _played_offense_features(chart)
        missing = REQUIRED_FEATURES - features
        if missing:
            failures.append(f"{folder.name}: missing features {sorted(missing)}")
        for name in ("offense.csv", "defense.csv", "special.csv"):
            if (folder / name).read_bytes() in sample["bytes"]:
                failures.append(f"{folder.name}/{name}: fictional sample bytes")
        if (root / "provenance" / f"{folder.name}.csv").read_bytes() in sample["bytes"]:
            failures.append(f"{folder.name}/provenance.csv: fictional sample bytes")

        evidence = source.teams.get(chart.name)
        marginals: dict[str, Any] = {}
        if evidence is not None:
            for column, record in evidence.columns.items():
                if record.get("count") is not None and record.get("total_yards") is not None:
                    requested = record["total_yards"] / record["count"]
                elif record.get("average") is not None:
                    requested = float(record["average"])
                else:
                    requested = None
                if requested is None:
                    continue
                represented, _mass = _numeric_by_mass(specials[column.value])
                marginals[column.value] = {
                    "requested": requested,
                    "represented": represented,
                }
                if represented is None:
                    failures.append(f"{folder.name}/{column.value}: no numeric mass")
                elif abs(represented - requested) > MEAN_TOLERANCE:
                    failures.append(
                        f"{folder.name}/{column.value}: mean {represented:.2f} vs {requested:.2f}"
                    )
            pat = evidence.pat
            if pat is not None and pat.get("made") is not None:
                misses = sum(not outcome.good for outcome in chart.pat_outcomes)
                mass = sum(
                    _weights()[row]
                    for row in range(10, 40)
                    if not chart.pat_outcomes[row - 10].good
                )
                requested = pat["made"] / pat["attempts"]
                represented = 1 - mass / 216
                marginals["pat"] = {"requested": requested, "represented": represented}
                if misses and abs(represented - requested) > 0.05:
                    failures.append(f"{folder.name}/pat: {represented:.3f} vs {requested:.3f}")

        receipt = {
            "slug": folder.name,
            "name": chart.name,
            "source_sha256": metadata.source_sha256,
            "marginals": marginals,
            "run_first_numeric_mass": {"rush": rush_mass, "pass": pass_mass},
            "net_offense_yardage_mass": _numeric_yardage_mass(chart),
            "field_goal_rows": Counter(_cell_kind(cell) for cell in field_goal).most_common(4),
            "features": sorted(features),
            "conference_record": conference[chart.name],
            "srs": srs[chart.name],
        }
        teams.append(receipt)

    for column, blobs in special_blobs.items():
        if len(blobs) != len(teams):
            failures.append(f"special column {column}: {len(blobs)} unique of {len(teams)} teams")
    for column, blobs in supplemental_blobs.items():
        if len(blobs) != len(teams):
            failures.append(
                f"supplemental column {column}: {len(blobs)} unique of {len(teams)} teams"
            )
    correlation: float | None = None
    if set(conference) != {team["name"] for team in teams}:
        failures.append("conference records do not match the 1972 cohort")
    else:
        correlation = _spearman(
            [team["net_offense_yardage_mass"] for team in teams],
            [scoring_signal(conference, team["name"], basis="win_pct") for team in teams],
        )
        if correlation < MIN_STRENGTH_CORRELATION:
            failures.append(
                f"offense strength correlation {correlation:.3f} is below "
                f"{MIN_STRENGTH_CORRELATION:.2f}"
            )
    return {
        "schema_version": 2,
        "season": SEASON,
        "passed": not failures,
        "teams": teams,
        "failures": failures,
        "features_required": sorted(REQUIRED_FEATURES),
        "strength_correlation": correlation,
        "strength_basis": "net mass-weighted offense yardage vs conference win percentage",
        "strength_source": scoring_source,
        "scope": (
            "1972 rebuilt charts; all required features, run-first shape, measured "
            "special marginals, floor, distinctness, spacing, strength and sample isolation"
        ),
        "limits": (
            "Cell-level placement and supplemental allocation are modeled, not historical. "
            "Offense/defense football facts come from the reviewed 1972 token profile; "
            "conference win percentage is a coarse external strength check, not a fit target."
        ),
        "catalog_sha256": hashlib.sha256(
            json.dumps(
                {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted(root.rglob("*.csv"))
                },
                sort_keys=True,
            ).encode()
        ).hexdigest(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit(args.root)
    except ValueError as error:
        print(f"audit-1972: {error}", file=sys.stderr)
        return 1
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
