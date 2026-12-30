"""Generic pre-PBP chart generation, audit and calibration CLI.

Every season is described by a public-safe source pack; this module contains no
season-specific branches. Run from the repository root:

    python -m scripts.pre_pbp_charts generate \
      --pack tools/chartgen/sources/1972-source-pack.json --write
    python -m scripts.pre_pbp_charts audit --pack tools/chartgen/sources/1972-source-pack.json
    python -m scripts.pre_pbp_charts calibrate --pack tools/chartgen/sources/1972-source-pack.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.chartgen.pre_pbp import (
    CalibrationThresholds,
    PrePbpSourcePack,
    SourcePackError,
    audit_pack,
    calibrate_pack,
    generate_pack,
    load_source_pack,
    pack_calibration_thresholds,
)


def _thresholds(args: argparse.Namespace, pack: PrePbpSourcePack) -> CalibrationThresholds | None:
    overrides = {
        "min_win_pct_spearman": args.min_win_pct_spearman,
        "min_points_for_spearman": args.min_points_for_spearman,
        "min_points_against_spearman": args.min_points_against_spearman,
        "max_points_for_mae": args.max_points_for_mae,
        "max_points_against_mae": args.max_points_against_mae,
    }
    if all(value is None for value in overrides.values()):
        return None
    declared = pack_calibration_thresholds(pack)
    return CalibrationThresholds(
        **{
            name: getattr(declared, name) if value is None else value
            for name, value in overrides.items()
        }
    )


def _public_calibration_report(report: dict[str, Any]) -> dict[str, Any]:
    public = dict(report)
    panels: dict[str, Any] = {}
    for label, panel in report["panels"].items():
        panels[label] = {key: value for key, value in panel.items() if key != "private_logs"}
    public["panels"] = panels
    return public


def _write_report(path: Path | None, report: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _add_pack_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--pack", type=Path, required=True, help="Public-safe source pack JSON")
    parser.add_argument("--seasons-root", type=Path, default=Path("seasons"))
    parser.add_argument("--repository-root", type=Path, default=Path("."))
    parser.add_argument("--report", type=Path, help="Write the public-safe JSON report here")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="Generate deterministic chart outputs")
    _add_pack_options(generate)
    generate.add_argument("--write", action="store_true", help="Write charts and provenance")
    generate.add_argument(
        "--update-manifest",
        action="store_true",
        help="Update release/manifest.json pins (requires --write)",
    )

    audit = subparsers.add_parser("audit", help="Run the structural and strength audit")
    _add_pack_options(audit)

    calibrate = subparsers.add_parser("calibrate", help="Run training and validation panels")
    _add_pack_options(calibrate)
    calibrate.add_argument(
        "--output",
        type=Path,
        default=Path("private-data/pre-pbp-calibration"),
        help="Private game-log output directory",
    )
    calibrate.add_argument("--games-per-team", type=int)
    calibrate.add_argument("--training-seeds", type=int, nargs="+")
    calibrate.add_argument("--validation-seeds", type=int, nargs="+")
    calibrate.add_argument("--min-win-pct-spearman", type=float)
    calibrate.add_argument("--min-points-for-spearman", type=float)
    calibrate.add_argument("--min-points-against-spearman", type=float)
    calibrate.add_argument("--max-points-for-mae", type=float)
    calibrate.add_argument("--max-points-against-mae", type=float)
    calibrate.add_argument("--progress", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        pack = load_source_pack(args.pack, repository_root=args.repository_root)
        if args.command == "generate":
            report = generate_pack(
                pack,
                seasons_root=args.seasons_root,
                repository_root=args.repository_root,
                write=args.write,
                update_manifest=args.update_manifest,
            )
            _write_report(args.report, report)
            print(json.dumps(report, indent=2, sort_keys=True) + "\n", end="")
            return 0
        if args.command == "audit":
            report = audit_pack(
                pack,
                seasons_root=args.seasons_root,
                repository_root=args.repository_root,
            )
            _write_report(args.report, report)
            print(json.dumps(report, indent=2, sort_keys=True) + "\n", end="")
            return 0 if report["passed"] else 1
        if args.command == "calibrate":
            report = calibrate_pack(
                pack,
                seasons_root=args.seasons_root,
                output_root=args.output,
                games_per_team=args.games_per_team,
                training_seeds=args.training_seeds,
                validation_seeds=args.validation_seeds,
                thresholds=_thresholds(args, pack),
                repository_root=args.repository_root,
                progress=args.progress,
            )
            public = _public_calibration_report(report)
            _write_report(args.report, public)
            print(json.dumps(public, indent=2, sort_keys=True, allow_nan=False) + "\n", end="")
            return 0 if report["passed"] else 1
    except (OSError, ValueError, SourcePackError) as error:
        print(f"pre-pbp: {error}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
