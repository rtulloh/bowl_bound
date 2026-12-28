"""Shared manifest allowlist and hash validation for public browser staging."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

SAMPLES = frozenset(
    ["seasons/SAMPLE-LICENSE.md"]
    + [
        f"seasons/2007/{team}/{name}"
        for team in ("cedar-valley", "harbor-tech")
        for name in (
            "team.yaml",
            "offense.csv",
            "defense.csv",
            "special.csv",
            "roster.json",
            "roster-sources.md",
        )
    ]
    + [f"seasons/2007/provenance/{team}.csv" for team in ("cedar-valley", "harbor-tech")]
)
PUBLIC_FILES = frozenset(
    {
        "LICENSE",
        "README.md",
        "RELEASE_NOTES.md",
        "start.sh",
        "start.bat",
        "docs/README.md",
        "docs/installation.md",
        "docs/web-game.md",
        "docs/playing.md",
        "docs/importing-teams.md",
        "docs/python-setup.md",
        "docs/troubleshooting.md",
        "docs/reporting-bugs.md",
        "docs/versioning.md",
        "docs/THIRD_PARTY_NOTICES.md",
        "docs/generated-charts.md",
        "docs/generated-charts-1972.md",
        "docs/generated-chart-audits.md",
        "seasons/GENERATED-LICENSE.md",
    }
)
FRONTEND_CONFIG = frozenset(
    {
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/.npmrc",
        "frontend/index.html",
        "frontend/vite.config.js",
        "frontend/tailwind.config.js",
        "frontend/postcss.config.js",
    }
)


class ReleaseError(ValueError):
    """Release inputs are unsafe, inconsistent, incomplete or stale."""


def _plain(path: Path) -> Path:
    path = path.absolute()
    if ".." in path.parts:
        raise ReleaseError("Paths must not contain parent traversal")
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ReleaseError("Release paths must not use symlinks")
    return path


def _name(name: str) -> str:
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or path.as_posix() != name
        or any(part in {".", ".."} for part in path.parts)
        or any(c in name for c in "\\:*?[]\x00")
    ):
        raise ReleaseError("Manifest must contain exact safe relative file paths")
    return name


def _read(root: Path, name: str) -> bytes:
    path = _plain(root / _name(name))
    if not path.is_file():
        raise ReleaseError(f"Missing release input: {name}")
    return path.read_bytes()


def _json(root: Path, name: str) -> dict[str, Any]:
    try:
        data = json.loads(_read(root, name))
    except (json.JSONDecodeError, UnicodeError) as error:
        raise ReleaseError(f"Invalid JSON: {name}") from error
    if not isinstance(data, dict):
        raise ReleaseError(f"Expected JSON object: {name}")
    return data


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(root: Path) -> dict[str, Any]:
    data = _json(root, "release/manifest.json")
    required = {"runtime", "frontend", "sample_sha256"}
    if not required <= set(data) <= required | {"generated_sha256", "roster_sha256"}:
        raise ReleaseError("Unknown or missing manifest fields")
    generated = data.get("generated_sha256", {})
    if not isinstance(generated, dict):
        raise ReleaseError("Generated team hashes must be an exact file map")
    bundles: dict[str, set[str]] = {}
    for name in generated:
        if not isinstance(name, str) or name in SAMPLES:
            raise ReleaseError("Not an approved generated team file category")
        chart = re.fullmatch(
            r"(seasons/\d{4}/[a-z0-9][a-z0-9-]*)/(team.yaml|offense.csv|defense.csv|special.csv)",
            name,
        )
        provenance = re.fullmatch(r"(seasons/\d{4})/provenance/([a-z0-9][a-z0-9-]*)\.csv", name)
        if chart:
            team, filename = chart.groups()
        elif provenance:
            team = "/".join(provenance.groups())
            filename = "provenance.csv"
        else:
            raise ReleaseError("Not an approved generated team file category")
        bundles.setdefault(team, set()).add(filename)
    if any(
        files != {"team.yaml", "offense.csv", "defense.csv", "special.csv", "provenance.csv"}
        for files in bundles.values()
    ):
        raise ReleaseError("Every generated team must select its complete charts and provenance")
    rosters = data.get("roster_sha256", {})
    if not isinstance(rosters, dict):
        raise ReleaseError("Reviewed roster hashes must be an exact file map")
    roster_bundles: dict[str, set[str]] = {}
    for name in rosters:
        match = (
            re.fullmatch(
                r"(seasons/\d{4}/[a-z0-9][a-z0-9-]*)/(roster\.json|roster-sources\.md)",
                name,
            )
            if isinstance(name, str)
            else None
        )
        if match is None or name in SAMPLES or match[1] not in bundles:
            raise ReleaseError("Roster must belong to an exactly selected generated team")
        roster_bundles.setdefault(match[1], set()).add(match[2])
    if any(files != {"roster.json", "roster-sources.md"} for files in roster_bundles.values()):
        raise ReleaseError("Every reviewed roster requires its complete provenance pair")
    seen: set[str] = set()
    for group in ("runtime", "frontend"):
        if not isinstance(data[group], list) or not data[group]:
            raise ReleaseError("Manifest file groups must be nonempty lists")
        for name in data[group]:
            if not isinstance(name, str):
                raise ReleaseError("Manifest paths must be strings")
            _name(name)
            if name in seen:
                raise ReleaseError("Duplicate manifest file")
            seen.add(name)
            path = PurePosixPath(name)
            if group == "runtime":
                allowed = (
                    name in PUBLIC_FILES
                    or name in SAMPLES
                    or name in generated
                    or name in rosters
                    or (
                        len(path.parts) == 2
                        and path.parts[0] in {"bowl_bound", "backend"}
                        and path.suffix == ".py"
                    )
                )
            else:
                allowed = name in FRONTEND_CONFIG or (
                    path.parts[:2] == ("frontend", "src")
                    and "test" not in path.parts
                    and ".test." not in name
                    and ".spec." not in name
                    and path.suffix in {".js", ".jsx", ".css"}
                )
            if not allowed:
                raise ReleaseError(f"Not an approved release file category: {name}")
            selected_path = _plain(root / name)
            if not selected_path.is_file():
                raise ReleaseError(f"Missing release input: {name}")
    hashes = data["sample_sha256"]
    if not isinstance(hashes, dict) or set(hashes) != set(data["runtime"]) & SAMPLES:
        raise ReleaseError("Every selected sample must have a pinned hash")
    for name, digest in hashes.items():
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ReleaseError("Invalid sample hash")
        if _sha(_read(root, name)) != digest:
            raise ReleaseError(f"Public sample hash mismatch: {name}")
    if not set(generated) <= set(data["runtime"]):
        raise ReleaseError("Every pinned generated team file must be selected")
    for name, digest in generated.items():
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ReleaseError("Invalid generated team hash")
        if _sha(_read(root, name)) != digest:
            raise ReleaseError(f"Generated team hash mismatch: {name}")
    if not set(rosters) <= set(data["runtime"]):
        raise ReleaseError("Every pinned reviewed roster file must be selected")
    for name, digest in rosters.items():
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ReleaseError("Invalid reviewed roster hash")
        if _sha(_read(root, name)) != digest:
            raise ReleaseError(f"Reviewed roster hash mismatch: {name}")
    if roster_bundles:
        from bowl_bound.roster import RosterFormatError, load_roster

        for team in roster_bundles:
            _, season, slug = team.split("/")
            try:
                roster = load_roster(root / "seasons" / season, slug)
            except RosterFormatError as error:
                raise ReleaseError(f"Invalid reviewed roster: {team}") from error
            if roster is None or not any(roster.players.values()):
                raise ReleaseError(f"Reviewed roster contains no players: {team}")
    return data
