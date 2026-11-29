"""Rebuild the eight 1972 Big Eight charts from public-safe historical facts.

Offense and defense football cells come from the checked-in token profile,
supplemental B/QR/QT columns are derived from each team's own offense, and
special teams plus PAT use the sparse-evidence resolver. ``team.yaml`` metadata
is preserved byte-for-byte. Every generated cell receives deterministic virtual
provenance naming its derivation tier.

Run with ``python -m tools.chartgen.rebuild_1972`` from the repository root.
The source facts live in ``tools/chartgen/sources/1972-special.json``.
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

from bowl_bound.models import (
    BoundingBox,
    Defense,
    DefensiveCell,
    NormalizedCell,
    OffensiveCell,
    PatOutcome,
    Play,
    Provenance,
    SpecialTeamsColumn,
    SupplementalCell,
    SupplementalColumn,
)
from bowl_bound.normalization import CELL_LEGEND, chart_color_for_csv_token
from bowl_bound.team_csv import (
    TEAM_FILES,
    parse_cell,
    provenance_to_csv,
    team_from_files,
    team_to_files,
)

from .historical_supplemental import derive_supplemental
from .sparse_special import (
    SparseSpecialEvidence,
    SparseSpecialSource,
    build_sparse_special,
)

SEASON = 1972
DEFAULT_ROOT = Path("seasons/1972")
DEFAULT_SOURCE = Path("tools/chartgen/sources/1972-special.json")
DEFAULT_PROFILE = Path("tools/chartgen/sources/1972-profile.json")


def load_source(path: Path = DEFAULT_SOURCE) -> tuple[SparseSpecialSource, dict[str, Any]]:
    """Load the public-safe 1972 evidence file into resolver records."""
    payload = json.loads(path.read_text(encoding="utf-8"))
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


def _regen_provenance(
    label: str,
    row: int,
    column: int,
    token: str,
    *,
    source_hash: str,
    filename: str,
    tier: str,
) -> Provenance:
    """Build generated provenance that keeps the team's existing source identity.

    The bundle loader requires one source identity per file set, so rebuilt
    cells retain the team's source hash and filename and ``team.yaml`` stays
    byte-identical. The evidence text records the real derivation tier.
    """
    color = chart_color_for_csv_token(token)
    return Provenance(
        source_hash,
        filename,
        1,
        BoundingBox(column, row, column + 1, row + 1),
        f"{token} [{tier}]" if token else "",
        CELL_LEGEND[color].rgb_color,
    )


def _json_text(value: Mapping[str, Any]) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def load_profile(path: Path = DEFAULT_PROFILE) -> dict[str, Any]:
    """Load the checked-in public-safe 1972 football-facts profile."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("season") != SEASON or payload.get("schema_version") != 1:
        raise ValueError("1972 profile must be schema 1 for season 1972")
    teams = payload.get("teams")
    if not isinstance(teams, dict) or not teams:
        raise ValueError("1972 profile has no teams")
    return payload


def _profile_cell(
    token: str,
    *,
    section: str,
    row: int,
    column: str,
    source_hash: str,
    filename: str,
) -> NormalizedCell:
    """Parse one profile token with generated, deterministic evidence."""
    return parse_cell(
        token,
        _regen_provenance(
            column,
            row,
            int(column) if column.isdigit() else 1,
            token,
            source_hash=source_hash,
            filename=filename,
            tier=f"preserved-1972-{section}",
        ),
    )


def _rebuild_team(
    root: Path,
    slug: str,
    source: SparseSpecialSource,
    profile: Mapping[str, Any],
) -> tuple[dict[str, str], str, str]:
    """Generate every section from committed 1972 facts and evidence."""
    folder = root / slug
    files = {name: (folder / name).read_text(encoding="utf-8") for name in TEAM_FILES}
    provenance_text = (root / "provenance" / f"{slug}.csv").read_text(encoding="utf-8")
    chart, metadata = team_from_files(files, provenance_text)
    source_hash = metadata.source_sha256
    filename = chart.special_teams[0].cell.provenance.filename
    name = chart.name
    record = next((value for value in profile["teams"].values() if value.get("slug") == slug), None)
    if record is None or record.get("slug") != slug:
        raise ValueError(f"1972 profile is missing {slug}")

    offense = []
    for play in Play:
        tokens = record["offense"].get(str(play.value))
        if not isinstance(tokens, Mapping) or set(tokens) != {str(row) for row in range(10, 40)}:
            raise ValueError(f"1972 profile offense is incomplete: {slug}/{play.value}")
        for row in range(10, 40):
            offense.append(
                OffensiveCell(
                    play,
                    row,
                    _profile_cell(
                        tokens[str(row)],
                        section="offense",
                        row=row,
                        column=str(play.value),
                        source_hash=source_hash,
                        filename=filename,
                    ),
                )
            )

    defense = []
    for formation in Defense:
        rows = record["defense"].get(formation.value)
        if not isinstance(rows, Mapping) or set(rows) != {str(row) for row in range(1, 6)}:
            raise ValueError(f"1972 profile defense is incomplete: {slug}/{formation.value}")
        for row in range(1, 6):
            tokens = rows[str(row)]
            if not isinstance(tokens, Mapping) or set(tokens) != {str(play.value) for play in Play}:
                raise ValueError(
                    f"1972 profile defense is incomplete: {slug}/{formation.value}/{row}"
                )
            for play in Play:
                defense.append(
                    DefensiveCell(
                        formation,
                        play,
                        row,
                        _profile_cell(
                            tokens[str(play.value)],
                            section="defense",
                            row=row,
                            column=str(play.value),
                            source_hash=source_hash,
                            filename=filename,
                        ),
                    )
                )

    recovery = record.get("recovery")
    if not isinstance(recovery, Mapping):
        raise ValueError(f"1972 profile recovery is missing: {slug}")
    first, last = recovery.get("first"), recovery.get("last")
    if (
        not isinstance(first, int)
        or not isinstance(last, int)
        or first != 10
        or not 10 <= last < 39
    ):
        raise ValueError(f"1972 profile recovery is invalid: {slug}")
    base = replace(
        chart,
        offense=tuple(sorted(offense, key=lambda c: (c.play.value, c.roll))),
        defense=tuple(sorted(defense, key=lambda c: (c.defense.value, c.play.value, c.roll))),
        recovery_range=range(first, last + 1),
    )
    offense_csv = team_to_files(base, metadata)["offense.csv"]
    supplemental = derive_supplemental(offense_csv, team=name, season=SEASON, seed=SEASON)

    def supplemental_cell(token: str, row: int, column: SupplementalColumn) -> NormalizedCell:
        return _profile_cell(
            token,
            section="supplemental",
            row=row,
            column=column.value,
            source_hash=source_hash,
            filename=filename,
        )

    def special_cell(token: str, row: int, column: SpecialTeamsColumn) -> NormalizedCell:
        return _profile_cell(
            token,
            section="special_teams",
            row=row,
            column=column.value,
            source_hash=source_hash,
            filename=filename,
        )

    def pat_outcome(row: int, good: bool) -> PatOutcome:
        return PatOutcome(
            row,
            good,
            _regen_provenance(
                "pat",
                row,
                30,
                "" if good else "NG",
                source_hash=source_hash,
                filename=filename,
                tier="sparse-pat",
            ),
        )

    sparse, report = build_sparse_special(
        source,
        name,
        seed=SEASON,
        cell_factory=special_cell,
        pat_factory=pat_outcome,
    )
    rebuilt = replace(
        base,
        supplemental=tuple(
            SupplementalCell(column, row, supplemental_cell(tokens[row], row, column))
            for column, tokens in supplemental.columns.items()
            for row in range(10, 40)
        ),
        special_teams=tuple(sorted(sparse.cells, key=lambda c: (c.column.value, c.roll))),
        pat_outcomes=sparse.pat,
    )
    output = team_to_files(rebuilt, metadata)
    new_provenance = provenance_to_csv(rebuilt, metadata)
    receipts = {
        "profile": {"slug": slug, "offense_from_profile": True, "defense_from_profile": True},
        "sparse_special": {key: dict(value) for key, value in report.columns.items()},
        "pat": dict(report.pat),
        "supplemental": {
            key: (dict(value) if isinstance(value, Mapping) else value)
            for key, value in supplemental.receipt.items()
        },
    }
    return output, _json_text(receipts), new_provenance


def _update_pins(season_root: Path, slugs: list[str]) -> list[str]:
    """Re-pin only the rebuilt 1972 chart and provenance files."""
    if season_root.name != str(SEASON):
        raise ValueError("1972 rebuild root must be a seasons/1972 directory")
    repository = season_root.parent.parent
    manifest_path = repository / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = dict(manifest["generated_sha256"])
    changed: list[str] = []
    for slug in slugs:
        for relative in (
            *(f"seasons/1972/{slug}/{name}" for name in ("offense.csv", "special.csv")),
            f"seasons/1972/provenance/{slug}.csv",
        ):
            if relative not in pins:
                raise ValueError(f"release manifest is missing a 1972 pin: {relative}")
            digest = hashlib.sha256((repository / relative).read_bytes()).hexdigest()
            if pins[relative] != digest:
                pins[relative] = digest
                changed.append(relative)
    manifest["generated_sha256"] = pins
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )
    return changed


def rebuild(
    root: Path = DEFAULT_ROOT,
    source_path: Path = DEFAULT_SOURCE,
    *,
    profile_path: Path = DEFAULT_PROFILE,
    write: bool = False,
    update_manifest: bool = False,
) -> list[dict[str, Any]]:
    """Rebuild every 1972 team, optionally writing the results in place."""
    source, _payload = load_source(source_path)
    profile = load_profile(profile_path)
    receipts: list[dict[str, Any]] = []
    slugs: list[str] = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and p.name != "provenance"):
        output, receipt, provenance = _rebuild_team(root, folder.name, source, profile)
        slugs.append(folder.name)
        digest = hashlib.sha256(
            "".join(f"{name}:{text}" for name, text in sorted(output.items())).encode()
        ).hexdigest()
        receipts.append({"slug": folder.name, "sha256": digest, "chart": json.loads(receipt)})
        if write:
            for name, text in output.items():
                (folder / name).write_text(text, encoding="utf-8", newline="")
            (root / "provenance" / f"{folder.name}.csv").write_text(
                provenance, encoding="utf-8", newline=""
            )
    if update_manifest:
        if not write:
            raise ValueError("updating release pins requires --write")
        _update_pins(root, slugs)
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
        help="Re-pin only the rebuilt 1972 OFFENSE/SPECIAL/provenance files",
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
