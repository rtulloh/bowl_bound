"""Compatibility entry point for rebuilding the 1972 Big Eight charts.

The shared pre-PBP pipeline in :mod:`tools.chartgen.pre_pbp` owns generation,
receipts and release pin updates. This module keeps the historical 1972 import
and CLI surface used by existing scripts and tests.

Run with ``python -m tools.chartgen.rebuild_1972`` from the repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from bowl_bound.models import SpecialTeamsColumn

from .pre_pbp import PrePbpSourcePack, _team_outputs, generate_pack, load_source_pack
from .sparse_special import SparseSpecialEvidence, SparseSpecialSource

SEASON = 1972
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PACK_PATH = Path("tools/chartgen/sources/1972-source-pack.json")
DEFAULT_ROOT = Path("seasons/1972")
DEFAULT_SOURCE = Path("tools/chartgen/sources/1972-special.json")
DEFAULT_PROFILE = Path("tools/chartgen/sources/1972-profile.json")


def load_source(path: Path = DEFAULT_SOURCE) -> tuple[SparseSpecialSource, dict[str, Any]]:
    """Load the public-safe 1972 evidence file into resolver records."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("season") != SEASON:
        raise ValueError("source file season must be 1972")
    teams: dict[str, SparseSpecialEvidence] = {}
    for key, value in payload["teams"].items():
        columns: dict[SpecialTeamsColumn, Mapping[str, Any]] = {
            SpecialTeamsColumn(column): {**record, "seed_owner": key}
            for column, record in value.get("columns", {}).items()
        }
        teams[key] = SparseSpecialEvidence(
            team=key,
            columns=columns,
            pat=value.get("pat"),
            variation_seed=value.get("variation_seed"),
        )
    return SparseSpecialSource(SEASON, teams, payload["baseline_id"]), payload


def load_profile(path: Path = DEFAULT_PROFILE) -> dict[str, Any]:
    """Load the checked-in public-safe 1972 football-facts profile."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("season") != SEASON or payload.get("schema_version") != 1:
        raise ValueError("1972 profile must be schema 1 for season 1972")
    teams = payload.get("teams")
    if not isinstance(teams, dict) or not teams:
        raise ValueError("1972 profile has no teams")
    return payload


def _load_pack() -> PrePbpSourcePack:
    return load_source_pack(PACK_PATH, repository_root=REPOSITORY_ROOT)


def _team_record(pack: PrePbpSourcePack, slug: str) -> tuple[str, Mapping[str, Any]]:
    for name, record in pack.teams.items():
        if record["slug"] == slug:
            return name, record
    raise ValueError(f"1972 profile is missing {slug}")


def _rebuild_team(
    root: Path,
    slug: str,
    source: SparseSpecialSource,
    profile: Mapping[str, Any],
) -> tuple[dict[str, str], str, str]:
    """Generate every section from committed 1972 facts and evidence."""
    pack = _load_pack()
    name, record = _team_record(pack, slug)
    outputs, receipt, provenance, _details = _team_outputs(
        pack,
        name,
        record,
        profile=profile,
        source=source,
    )
    return outputs, receipt, provenance


def rebuild(
    root: Path = DEFAULT_ROOT,
    source_path: Path = DEFAULT_SOURCE,
    *,
    profile_path: Path = DEFAULT_PROFILE,
    write: bool = False,
    update_manifest: bool = False,
) -> list[dict[str, Any]]:
    """Rebuild every 1972 team, optionally writing the results in place."""
    if Path(root).name != str(SEASON):
        raise ValueError("1972 rebuild root must be a seasons/1972 directory")
    manifest_root = Path(root).resolve().parents[1]
    source, _payload = load_source(source_path)
    profile = load_profile(profile_path)
    pack = _load_pack()
    captured: dict[str, dict[str, str]] = {}
    report = generate_pack(
        pack,
        seasons_root=Path(root).parent,
        repository_root=manifest_root,
        write=write,
        update_manifest=update_manifest,
        profile=profile,
        source=source,
        capture_outputs=captured,
    )
    receipts: list[dict[str, Any]] = []
    for team in report["teams"]:
        outputs = captured[team["slug"]]
        digest = hashlib.sha256(
            "".join(f"{name}:{text}" for name, text in sorted(outputs.items())).encode()
        ).hexdigest()
        receipts.append({"slug": team["slug"], "sha256": digest, "chart": team["receipt"]})
    return receipts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        help="Re-pin the rebuilt 1972 chart files in release/manifest.json",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        receipts = rebuild(
            args.root,
            args.source,
            profile_path=args.profile,
            write=args.write,
            update_manifest=args.update_manifest,
        )
    except ValueError as error:
        print(f"rebuild-1972: {error}", file=sys.stderr)
        return 1
    text = json.dumps({"season": SEASON, "teams": receipts}, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
