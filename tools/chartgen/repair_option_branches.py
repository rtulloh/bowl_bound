"""Apply the owner-directed Option SOP/BLP floor to existing generated cohorts.

Normalized PBP is not retained for the published cohorts. This bounded migration
preserves ordinary Option outcomes and every other chart cell, adding only the
missing low-mass branch cells with explicit virtual provenance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from bowl_bound.models import TeamChart
from bowl_bound.team_csv import (
    TEAM_FILES,
    load_team,
    provenance_to_csv,
    team_to_files,
)

from .option_floor import POLICY, add_branch_floor, branch_counts

PIN_GROUP = "generated_sha256"


def repair_chart(chart: TeamChart) -> tuple[TeamChart, dict[str, Any]]:
    """Add one SOP and one BLP if the Option column lacks either branch."""
    repaired, report = add_branch_floor(chart)
    return repaired, {
        **report,
        "before": branch_counts(chart),
        "after": branch_counts(repaired),
    }


def _catalog(manifest: dict[str, Any]) -> dict[str, str]:
    """Return generated team keys only; non-chart resources are ignored."""
    pins = manifest.get(PIN_GROUP)
    if not isinstance(pins, dict):
        raise ValueError("release manifest generated_sha256 must be a map")
    teams: dict[str, str] = {}
    for name in pins:
        parts = name.split("/")
        if len(parts) != 4 or parts[0] != "seasons":
            continue
        season, slug, section = parts[1], parts[2], parts[3]
        if section not in TEAM_FILES:
            continue
        key = f"{season}/{slug}"
        if key in teams:
            continue
        teams[key] = season
    for key, season in teams.items():
        sections = {name.split("/")[-1] for name in pins if name.startswith(f"seasons/{key}/")}
        if sections != set(TEAM_FILES):
            raise ValueError(f"incomplete generated team catalog: {key}")
        del season
    return teams


def repair_catalog(root: Path, *, write: bool = False) -> dict[str, Any]:
    """Repair every generated team; optionally rewrite files and the manifest."""
    manifest_path = root / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("release manifest must be an object")
    teams = _catalog(manifest)
    reports: dict[str, Any] = {}
    updated = dict(manifest[PIN_GROUP])
    for key in sorted(teams):
        season, slug = key.split("/")
        chart, metadata = load_team(root / "seasons" / season, slug)
        repaired, report = repair_chart(chart)
        changed = bool(report["changed"])
        reports[key] = {**report, "written": write and changed, "unchanged": not changed}
        if not write or not changed:
            continue
        files = team_to_files(repaired, metadata)
        for name, text in files.items():
            (root / "seasons" / season / slug / name).write_text(text, encoding="utf-8", newline="")
        provenance = provenance_to_csv(repaired, metadata)
        (root / "seasons" / season / "provenance" / f"{slug}.csv").write_text(
            provenance, encoding="utf-8", newline=""
        )
        for name in (*files, "provenance.csv"):
            relative = (
                f"seasons/{season}/provenance/{slug}.csv"
                if name == "provenance.csv"
                else f"seasons/{season}/{slug}/{name}"
            )
            updated[relative] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    if write and updated != manifest[PIN_GROUP]:
        manifest[PIN_GROUP] = updated
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
        )
        os.replace(temporary, manifest_path)
    return {
        "policy": POLICY,
        "write": write,
        "teams": reports,
        "changed_teams": sum(report["changed"] != [] for report in reports.values()),
    }


def main(argv: list[str] | None = None) -> int:
    """Run the migration explicitly; dry-run is the default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = repair_catalog(args.root, write=args.write)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Option branch repair failed: {error}", file=sys.stderr)
        return 1
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(
        f"Option branch floor: {report['changed_teams']} teams changed; "
        f"{'written' if args.write else 'dry run'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
