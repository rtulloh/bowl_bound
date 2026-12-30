"""Scoped structural and strength audit for the rebuilt 1972 charts.

The shared pre-PBP auditor in :mod:`tools.chartgen.pre_pbp` owns the generic
checks. This compatibility wrapper keeps the historical 1972 report fields and
import surface used by the rebuild and calibration scripts.

Run with ``python -m scripts.audit_1972_charts`` from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from tools.chartgen.pre_pbp import audit_pack, load_source_pack
from tools.chartgen.rebuild_1972 import SEASON, load_source

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PACK_PATH = Path("tools/chartgen/sources/1972-source-pack.json")
DEFAULT_ROOT = Path("seasons/1972")
DEFAULT_SCORING_SOURCE = Path("tools/chartgen/sources/1972-scoring.json")
MIN_STRENGTH_CORRELATION = 0.70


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
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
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


def audit(
    root: Path = DEFAULT_ROOT,
    source_path: Path | None = None,
    *,
    scoring_path: Path = DEFAULT_SCORING_SOURCE,
) -> dict[str, Any]:
    """Return a pass/fail report for the eight rebuilt 1972 teams."""
    if Path(root).name != str(SEASON):
        raise ValueError("1972 audit root must be a seasons/1972 directory")
    pack = load_source_pack(PACK_PATH, repository_root=REPOSITORY_ROOT)
    scoring_payload = json.loads(Path(scoring_path).read_text(encoding="utf-8"))
    if scoring_payload.get("season") != SEASON:
        raise ValueError("1972 scoring source must describe season 1972")
    conference, srs, scoring_source = load_conference_records(scoring_path)
    pack = replace(
        pack,
        input_payloads={**pack.input_payloads, "scoring": scoring_payload},
    )
    source = None
    if source_path is not None:
        source, _payload = load_source(source_path)
    report = audit_pack(
        pack,
        seasons_root=Path(root).parent,
        repository_root=REPOSITORY_ROOT,
        source=source,
    )
    for team in report["teams"]:
        name = team["name"]
        team["conference_record"] = conference[name]
        team["srs"] = srs[name]
    report.update(
        schema_version=2,
        season=SEASON,
        strength_basis="net mass-weighted offense yardage vs conference win percentage",
        strength_source=scoring_source,
        scope=(
            "1972 rebuilt charts; all required features, run-first shape, measured "
            "special marginals, floor, distinctness, spacing, strength and sample isolation"
        ),
        limits=(
            "Cell-level placement and supplemental allocation are modeled, not historical. "
            "Offense/defense football facts come from the reviewed 1972 token profile; "
            "conference win percentage is a coarse external strength check, not a fit target."
        ),
        catalog_sha256=hashlib.sha256(
            json.dumps(
                {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted(Path(root).rglob("*.csv"))
                },
                sort_keys=True,
            ).encode()
        ).hexdigest(),
    )
    return report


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
