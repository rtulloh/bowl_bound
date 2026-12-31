"""Shared pre-PBP chart generation, audit and calibration pipeline.

Pre-PBP seasons use public aggregates, reviewed profiles and named priors
instead of play-by-play observations.  This module is season-agnostic: a source
pack supplies evidence tiers, priors, generation settings, calibration targets
and publication metadata.  Compatibility entry points for reviewed seasons
delegate here instead of maintaining separate generation code.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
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
    ResultKind,
    SpecialTeamsCell,
    SpecialTeamsColumn,
    SupplementalCell,
    SupplementalColumn,
    TeamChart,
)
from bowl_bound.normalization import CELL_LEGEND, chart_color_for_csv_token
from bowl_bound.team_catalog import TeamCatalog
from bowl_bound.team_csv import (
    TeamFileMetadata,
    parse_cell,
    provenance_to_csv,
    team_folder_name,
    team_to_files,
)

from .historical_supplemental import SupplementalPolicy, derive_supplemental
from .pre_pbp_profile import express_profile_defense
from .sparse_special import (
    SparseSpecialEvidence,
    SparseSpecialPolicy,
    SparseSpecialSource,
    _cell_provenance_tier,
    _outcome_class,
    _weights,
    build_sparse_special,
)

SCHEMA_VERSION = 1
EVIDENCE_TIERS = frozenset({"reviewed-profile", "public-team-aggregate", "derived", "named-prior"})
EVIDENCE_SECTIONS = ("offense", "defense", "supplemental", "special_teams", "pat")
REQUIRED_FEATURES = frozenset(
    {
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
        "QR-reference",
    }
)
RUSH_PLAYS = frozenset(range(1, 6))
PASS_PLAYS = frozenset(range(6, 10))
SAMPLE_SLUGS = ("cedar-valley", "harbor-tech")
MAX_BOTTOM_NEGATIVE = 5
MAX_BAD_RUN = 3
MEAN_TOLERANCE = 1.5


class SourcePackError(ValueError):
    """A pre-PBP source pack is malformed, unsafe or internally inconsistent."""


@dataclass(frozen=True)
class PrePbpSourcePack:
    """Validated, public-safe input for one pre-PBP season."""

    schema_version: int
    pack_id: str
    season: int
    conference: str
    sources: tuple[dict[str, Any], ...]
    teams: Mapping[str, Mapping[str, Any]]
    calibration: Mapping[str, Any]
    missingness: tuple[Any, ...]
    rules_profile: Mapping[str, Any]
    publication: Mapping[str, Any]
    generation: Mapping[str, Any]
    inputs: Mapping[str, Any]
    input_payloads: Mapping[str, Any]
    path: Path
    repository_root: Path

    @property
    def aggregate_priors(self) -> Mapping[str, Any]:
        value = self.generation.get("aggregate_priors", {})
        return value if isinstance(value, Mapping) else {}

    @property
    def aggregate_policy(self) -> Mapping[str, Any]:
        value = self.generation.get("aggregate_policy", {})
        return value if isinstance(value, Mapping) else {}

    @property
    def audit_policy(self) -> Mapping[str, Any]:
        value = self.generation.get("audit", {})
        return value if isinstance(value, Mapping) else {}

    @property
    def generation_seed(self) -> int:
        value = self.generation.get("generation_seed", self.season)
        if type(value) is not int:
            raise SourcePackError("generation_seed must be an integer")
        return value


@dataclass(frozen=True)
class CalibrationThresholds:
    """Declared screening thresholds for a generated calibration panel."""

    min_win_pct_spearman: float = 0.70
    min_points_for_spearman: float = 0.80
    min_points_against_spearman: float = 0.80
    max_points_for_mae: float | None = None
    max_points_against_mae: float | None = None

    def __post_init__(self) -> None:
        for label, value in (
            ("min_win_pct_spearman", self.min_win_pct_spearman),
            ("min_points_for_spearman", self.min_points_for_spearman),
            ("min_points_against_spearman", self.min_points_against_spearman),
        ):
            if (
                type(value) not in (int, float)
                or not math.isfinite(float(value))
                or not -1.0 <= float(value) <= 1.0
            ):
                raise ValueError(f"calibration threshold {label} must be finite within [-1, 1]")
        for label, value in (
            ("max_points_for_mae", self.max_points_for_mae),
            ("max_points_against_mae", self.max_points_against_mae),
        ):
            if value is None:
                continue
            if type(value) not in (int, float) or not math.isfinite(float(value)):
                raise ValueError(f"calibration threshold {label} must be finite")
            if float(value) < 0:
                raise ValueError(f"calibration threshold {label} must be non-negative")


def _finite_calibration_target(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise SourcePackError(f"calibration target {label} must be finite")
    return float(value)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SourcePackError(f"{label} must be a mapping")
    return value


def _require_nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SourcePackError(f"{label} must be a nonempty string")
    return value


def _record_source_filename(pack: PrePbpSourcePack, record: Mapping[str, Any]) -> str:
    metadata = record.get("metadata")
    if isinstance(metadata, Mapping) and metadata.get("source_filename") is not None:
        return _require_nonempty_string(
            metadata.get("source_filename"), "team metadata source_filename"
        )
    return _require_nonempty_string(
        record.get(
            "source_filename",
            pack.generation.get("source_filename", f"generated-pre-pbp-{pack.season}-v1.json"),
        ),
        "team source_filename",
    )


def _resolve_repository_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _validate_sources(value: Any) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, (list, tuple)) or not value:
        raise SourcePackError("source pack requires a nonempty sources list")
    result: list[dict[str, Any]] = []
    for index, raw in enumerate(value):
        source = dict(_require_mapping(raw, f"sources[{index}]"))
        _require_nonempty_string(source.get("id"), f"sources[{index}].id")
        url = _require_nonempty_string(source.get("url"), f"sources[{index}].url")
        if not url.startswith("https://"):
            raise SourcePackError(f"sources[{index}].url must use https")
        _require_nonempty_string(source.get("capture_date"), f"sources[{index}].capture_date")
        if not _is_sha(source.get("sha256")):
            raise SourcePackError(f"sources[{index}].sha256 must be a 64-hex digest")
        if source.get("raw_published") is not False:
            raise SourcePackError(f"sources[{index}].raw_published must be false")
        result.append(source)
    return tuple(result)


def _validate_source_references(value: Any, declared: set[str], label: str) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_label = f"{label}.{key}"
            if key == "sources":
                if not isinstance(child, (list, tuple)) or any(
                    type(ref) is not str or not ref.strip() for ref in child
                ):
                    raise SourcePackError(f"{child_label} must be a list of source ids")
                unknown = sorted({ref for ref in child if ref not in declared})
                if unknown:
                    raise SourcePackError(
                        f"{child_label} has undeclared source reference: {unknown[0]}"
                    )
            else:
                _validate_source_references(child, declared, child_label)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _validate_source_references(child, declared, f"{label}[{index}]")


def _validate_teams(value: Any, declared_sources: set[str]) -> dict[str, dict[str, Any]]:
    teams = _require_mapping(value, "teams")
    if not teams:
        raise SourcePackError("source pack requires at least one team")
    result: dict[str, dict[str, Any]] = {}
    seen_slugs: dict[str, str] = {}
    for raw_name, raw_record in teams.items():
        name = _require_nonempty_string(raw_name, "team name")
        record = dict(_require_mapping(raw_record, f"teams[{name}]"))
        slug = _require_nonempty_string(record.get("slug"), f"teams[{name}].slug")
        try:
            canonical = team_folder_name(name)
        except ValueError as error:
            raise SourcePackError(f"teams[{name}] has an invalid team name") from error
        if slug != canonical:
            raise SourcePackError(f"teams[{name}].slug must equal {canonical}")
        if slug in seen_slugs:
            raise SourcePackError(f"teams[{name}].slug collides with teams[{seen_slugs[slug]}]")
        seen_slugs[slug] = name
        evidence = _require_mapping(record.get("evidence"), f"teams[{name}].evidence")
        if set(evidence) != set(EVIDENCE_SECTIONS):
            raise SourcePackError(f"teams[{name}].evidence must define {EVIDENCE_SECTIONS}")
        for section in EVIDENCE_SECTIONS:
            entry = _require_mapping(evidence[section], f"teams[{name}].evidence.{section}")
            tier = entry.get("tier")
            if tier not in EVIDENCE_TIERS:
                raise SourcePackError(
                    f"teams[{name}].evidence.{section} has an unsupported evidence tier"
                )
            if tier != "named-prior":
                refs = entry.get("sources")
                if (
                    not isinstance(refs, list)
                    or not refs
                    or any(type(ref) is not str or not ref.strip() for ref in refs)
                ):
                    raise SourcePackError(
                        f"teams[{name}].evidence.{section} requires source references"
                    )
        if "aggregate" in record:
            _require_mapping(record["aggregate"], f"teams[{name}].aggregate")
        _validate_source_references(record, declared_sources, f"teams[{name}]")
        result[name] = record
    return result


def _validate_calibration(value: Any) -> dict[str, Any]:
    calibration = dict(_require_mapping(value, "calibration"))
    for field in ("training_seeds", "validation_seeds"):
        seeds = calibration.get(field)
        if not isinstance(seeds, list) or not seeds or any(type(seed) is not int for seed in seeds):
            raise SourcePackError(f"calibration.{field} must be a nonempty integer list")
        if len(seeds) != len(set(seeds)):
            raise SourcePackError(f"calibration.{field} must not contain duplicates")
    training = set(calibration["training_seeds"])
    validation = set(calibration["validation_seeds"])
    if not training.isdisjoint(validation):
        raise SourcePackError("training and validation seeds must be disjoint")
    return calibration


def _input_identity(pack: PrePbpSourcePack) -> dict[str, dict[str, str]]:
    identity: dict[str, dict[str, str]] = {}
    for key, raw_path in sorted(pack.inputs.items()):
        path = _resolve_repository_path(pack.repository_root, str(raw_path))
        identity[str(key)] = {
            "path": str(raw_path),
            "sha256": _sha256_bytes(path.read_bytes()),
        }
    return identity


def _catalog_sha256(season_dir: Path, slugs: set[str]) -> str:
    catalog_files: dict[str, str] = {}
    for path in sorted(season_dir.rglob("*.csv")):
        relative = path.relative_to(season_dir)
        slug = (
            relative.stem
            if len(relative.parts) == 2 and relative.parts[0] == "provenance"
            else relative.parts[0]
        )
        if slug in slugs:
            catalog_files[relative.as_posix()] = _sha256_bytes(path.read_bytes())
    for slug in sorted(slugs):
        team_metadata = season_dir / slug / "team.yaml"
        if team_metadata.is_file():
            catalog_files[f"{slug}/team.yaml"] = _sha256_bytes(team_metadata.read_bytes())
    return _sha256_text(json.dumps(catalog_files, sort_keys=True))


def _code_identity() -> dict[str, str]:
    root = Path(__file__).resolve().parents[2]
    names = sorted(
        path.relative_to(root).as_posix()
        for pattern in ("bowl_bound/*.py", "tools/chartgen/*.py")
        for path in root.glob(pattern)
    )
    names.append("scripts/run_local_season.py")
    return {name: _sha256_bytes((root / name).read_bytes()) for name in sorted(names)}


def _load_input_payloads(inputs: Mapping[str, Any], root: Path, season: int) -> dict[str, Any]:
    payloads: dict[str, Any] = {}
    for key, raw_path in inputs.items():
        if type(key) is not str or not key:
            raise SourcePackError("input keys must be nonempty strings")
        if type(raw_path) is not str or not raw_path:
            raise SourcePackError(f"inputs.{key} must be a path string")
        candidate = Path(raw_path)
        if candidate.is_absolute():
            raise SourcePackError(f"inputs.{key} must be a repository-relative path")
        path = _resolve_repository_path(root, raw_path)
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise SourcePackError(f"inputs.{key} must not use symlinks")
        try:
            path.resolve().relative_to(root.resolve())
        except ValueError as error:
            raise SourcePackError(f"inputs.{key} must stay within the repository root") from error
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise SourcePackError(f"could not read inputs.{key}") from error
        if not isinstance(payload, Mapping):
            raise SourcePackError(f"inputs.{key} must contain a JSON object")
        declared_season = payload.get("season")
        if declared_season is not None and declared_season != season:
            raise SourcePackError(f"inputs.{key} season does not match source pack")
        payloads[key] = dict(payload)
    return payloads


def load_source_pack(
    path: Path | str, *, repository_root: Path | str = Path(".")
) -> PrePbpSourcePack:
    """Load and validate one public-safe pre-PBP source pack."""
    root = Path(repository_root)
    pack_path = _resolve_repository_path(root, path)
    if any(part.is_symlink() for part in (pack_path, *pack_path.parents)):
        raise SourcePackError("source pack path must not use symlinks")
    try:
        payload = json.loads(pack_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise SourcePackError("could not read source pack") from error
    data = dict(_require_mapping(payload, "source pack"))
    if data.get("schema_version") != SCHEMA_VERSION:
        raise SourcePackError("source pack must use schema_version 1")
    pack_id = _require_nonempty_string(data.get("pack_id"), "pack_id")
    season = data.get("season")
    if type(season) is not int or season < 1:
        raise SourcePackError("season must be a positive integer")
    conference = _require_nonempty_string(data.get("conference"), "conference")
    sources = _validate_sources(data.get("sources"))
    teams = _validate_teams(data.get("teams"), {str(source["id"]) for source in sources})
    calibration = _validate_calibration(data.get("calibration"))
    raw_missingness = data.get("missingness")
    if not isinstance(raw_missingness, (list, tuple)):
        raise SourcePackError("missingness must be a list")
    missingness = tuple(raw_missingness)
    rules_profile = _require_mapping(data.get("rules_profile", {}), "rules_profile")
    publication = _require_mapping(data.get("publication", {}), "publication")
    generation = _require_mapping(data.get("generation", {}), "generation")
    for key in (
        "aggregate_priors",
        "aggregate_policy",
        "audit",
        "profile_defense_policy",
        "sparse_policy",
        "supplemental_policy",
    ):
        if key in generation:
            _require_mapping(generation[key], f"generation.{key}")
    raw_inputs = _require_mapping(data.get("inputs", {}), "inputs")
    inputs = {str(key): str(value) for key, value in raw_inputs.items()}
    input_payloads = _load_input_payloads(inputs, root, season)
    return PrePbpSourcePack(
        SCHEMA_VERSION,
        pack_id,
        season,
        conference,
        sources,
        teams,
        calibration,
        missingness,
        rules_profile,
        publication,
        generation,
        inputs,
        input_payloads,
        pack_path,
        root,
    )


def _pack_sha256(pack: PrePbpSourcePack) -> str:
    return _sha256_bytes(pack.path.read_bytes())


def _team_metadata(
    pack: PrePbpSourcePack, name: str, record: Mapping[str, Any]
) -> TeamFileMetadata:
    metadata = record.get("metadata")
    if metadata is not None:
        meta = _require_mapping(metadata, f"teams[{name}].metadata")
        source_sha256 = meta.get("source_sha256")
        if not _is_sha(source_sha256):
            raise SourcePackError(f"teams[{name}].metadata.source_sha256 is invalid")
        source_filename = _require_nonempty_string(
            meta.get("source_filename"), f"teams[{name}].metadata.source_filename"
        )
        nickname = _require_nonempty_string(
            meta.get("nickname"), f"teams[{name}].metadata.nickname"
        )
        power_rating = meta.get("power_rating", 200.0)
        if type(power_rating) not in (int, float) or not math.isfinite(float(power_rating)):
            raise SourcePackError(f"teams[{name}].metadata.power_rating is invalid")
        markers = meta.get("defense_chart_markers", [])
        if not isinstance(markers, list) or any(type(item) is not str for item in markers):
            raise SourcePackError(f"teams[{name}].metadata.defense_chart_markers is invalid")
        placeholder = meta.get("power_rating_is_placeholder", True)
        if type(placeholder) is not bool:
            raise SourcePackError(f"teams[{name}].metadata placeholder flag is invalid")
        return TeamFileMetadata(
            float(power_rating),
            tuple(markers),
            nickname,
            source_sha256,
            (),
            placeholder,
        )
    source_filename = _record_source_filename(pack, record)
    source_sha256 = record.get("source_sha256")
    if source_sha256 is None:
        source_sha256 = _sha256_text(f"pre-pbp:{pack.pack_id}:{name}:{source_filename}")
    if not _is_sha(source_sha256):
        raise SourcePackError(f"teams[{name}].source_sha256 is invalid")
    nickname = str(
        record.get(
            "nickname",
            pack.generation.get("nickname", f"{pack.season} {pack.conference} approximation"),
        )
    )
    return TeamFileMetadata(
        200.0,
        (),
        nickname,
        source_sha256,
        (),
        True,
    )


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
    color = chart_color_for_csv_token(token)
    return Provenance(
        source_hash,
        filename,
        1,
        BoundingBox(column, row, column + 1, row + 1),
        f"{token} [{tier}]" if token else "",
        CELL_LEGEND[color].rgb_color,
    )


def _cell(
    token: str,
    *,
    row: int,
    column: str,
    source_hash: str,
    filename: str,
    tier: str,
) -> NormalizedCell:
    coordinate = int(column) if column.isdigit() else 1
    return parse_cell(
        token,
        _regen_provenance(
            column,
            row,
            coordinate,
            token,
            source_hash=source_hash,
            filename=filename,
            tier=tier,
        ),
    )


def _pat_outcome(
    row: int,
    good: bool,
    *,
    source_hash: str,
    filename: str,
    tier: str,
) -> PatOutcome:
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
            tier=tier,
        ),
    )


def _sparse_policy(pack: PrePbpSourcePack, baseline_id: str) -> SparseSpecialPolicy:
    raw = pack.generation.get("sparse_policy")
    if raw is None:
        return SparseSpecialPolicy(baseline_id=baseline_id)
    mapping = _require_mapping(raw, "generation.sparse_policy")
    payload = dict(mapping)
    payload.setdefault("baseline_id", baseline_id)
    try:
        return SparseSpecialPolicy.from_mapping(payload)
    except TypeError as error:
        raise SourcePackError(f"generation.sparse_policy is invalid: {error}") from error


def _sparse_source(
    pack: PrePbpSourcePack,
    *,
    override: SparseSpecialSource | None = None,
) -> SparseSpecialSource:
    if override is not None:
        return override
    payload = pack.input_payloads.get("special")
    if payload is None:
        teams: dict[str, SparseSpecialEvidence] = {}
        for name, record in pack.teams.items():
            special = _require_mapping(record.get("special", {}), f"teams[{name}].special")
            columns = {
                SpecialTeamsColumn(column): {**dict(value), "seed_owner": name}
                for column, value in special.get("columns", {}).items()
            }
            teams[name] = SparseSpecialEvidence(
                name,
                columns=columns,
                pat=special.get("pat"),
                variation_seed=special.get("variation_seed"),
            )
        explicit_baseline = pack.generation.get("sparse_baseline_id")
        policy_mapping = pack.generation.get("sparse_policy")
        if explicit_baseline is not None:
            baseline_id = _require_nonempty_string(
                explicit_baseline, "generation.sparse_baseline_id"
            )
        elif isinstance(policy_mapping, Mapping) and policy_mapping.get("baseline_id") is not None:
            baseline_id = _require_nonempty_string(
                policy_mapping["baseline_id"], "generation.sparse_policy.baseline_id"
            )
        else:
            baseline_id = f"bb-{pack.season}-special-baseline-v1"
        policy = _sparse_policy(pack, baseline_id)
        return SparseSpecialSource(pack.season, teams, baseline_id, policy)
    baseline_id = _require_nonempty_string(payload.get("baseline_id"), "special.baseline_id")
    policy = _sparse_policy(pack, baseline_id)
    teams = {}
    for key, value in payload.get("teams", {}).items():
        columns = {
            SpecialTeamsColumn(column): {**dict(record), "seed_owner": key}
            for column, record in value.get("columns", {}).items()
        }
        teams[key] = SparseSpecialEvidence(
            key,
            columns=columns,
            pat=value.get("pat"),
            variation_seed=value.get("variation_seed"),
        )
    return SparseSpecialSource(pack.season, teams, baseline_id, policy)


def _actual_pat_tier(source: SparseSpecialSource, name: str) -> str:
    evidence = source.teams.get(name)
    record = evidence.pat if evidence is not None else None
    if not isinstance(record, Mapping):
        return "modeled-era-prior"
    return str(record.get("tier") or "modeled-era-prior")


def _placeholder_chart(
    name: str,
    season: int,
    offense: Sequence[OffensiveCell],
    defense: Sequence[DefensiveCell],
    recovery_range: range,
    metadata: TeamFileMetadata,
    pack: PrePbpSourcePack,
    record: Mapping[str, Any],
) -> TeamChart:
    source_hash = metadata.source_sha256
    filename = _record_source_filename(pack, record)
    supplemental = tuple(
        SupplementalCell(
            column,
            row,
            _cell(
                "0",
                row=row,
                column=column.value,
                source_hash=source_hash,
                filename=filename,
                tier=str(record["evidence"]["supplemental"].get("provenance_tier", "derived")),
            ),
        )
        for column in SupplementalColumn
        for row in range(10, 40)
    )
    specials = tuple(
        SpecialTeamsCell(
            column,
            row,
            _cell(
                "1",
                row=row,
                column=column.value,
                source_hash=source_hash,
                filename=filename,
                tier=str(record["evidence"]["special_teams"].get("provenance_tier", "named-prior")),
            ),
        )
        for column in SpecialTeamsColumn
        for row in range(10, 40)
    )
    pat = tuple(
        _pat_outcome(
            row,
            True,
            source_hash=source_hash,
            filename=filename,
            tier=str(record["evidence"]["pat"].get("provenance_tier", "named-prior")),
        )
        for row in range(10, 40)
    )
    return TeamChart(
        1,
        name,
        season,
        tuple(sorted(offense, key=lambda item: (item.play.value, item.roll))),
        supplemental,
        tuple(sorted(defense, key=lambda item: (item.defense.value, item.play.value, item.roll))),
        specials,
        pat,
        recovery_range,
    )


def _profile_team(
    pack: PrePbpSourcePack,
    name: str,
    record: Mapping[str, Any],
    *,
    profile: Mapping[str, Any] | None = None,
    source: SparseSpecialSource | None = None,
) -> tuple[dict[str, str], str, str, dict[str, Any]]:
    profile_payload = profile if profile is not None else pack.input_payloads.get("profile")
    if profile_payload is None:
        raise SourcePackError(f"profile evidence is unavailable for {name}")
    roster = next(
        (
            value
            for key, value in profile_payload.get("teams", {}).items()
            if key == name or value.get("slug") == record["slug"]
        ),
        None,
    )
    if not isinstance(roster, Mapping):
        raise SourcePackError(f"profile is missing {name}")
    metadata = _team_metadata(pack, name, record)
    source_hash = metadata.source_sha256
    filename = _record_source_filename(pack, record)
    offense_tier = str(record["evidence"]["offense"].get("provenance_tier", "reviewed-profile"))
    defense_tier = str(record["evidence"]["defense"].get("provenance_tier", "reviewed-profile"))
    supplemental_tier = str(record["evidence"]["supplemental"].get("provenance_tier", "derived"))
    special_tier = str(record["evidence"]["special_teams"].get("provenance_tier", "named-prior"))
    pat_tier = str(record["evidence"]["pat"].get("provenance_tier", "named-prior"))
    offense: list[OffensiveCell] = []
    for play in Play:
        tokens = roster.get("offense", {}).get(str(play.value))
        if not isinstance(tokens, Mapping) or set(tokens) != {str(row) for row in range(10, 40)}:
            raise SourcePackError(f"profile offense is incomplete: {record['slug']}/{play.value}")
        for row in range(10, 40):
            offense.append(
                OffensiveCell(
                    play,
                    row,
                    _cell(
                        tokens[str(row)],
                        row=row,
                        column=str(play.value),
                        source_hash=source_hash,
                        filename=filename,
                        tier=offense_tier,
                    ),
                )
            )
    cohort_defenses = {
        team_key: team_value["defense"]
        for team_key, team_value in profile_payload.get("teams", {}).items()
        if isinstance(team_value, Mapping) and isinstance(team_value.get("defense"), Mapping)
    }
    raw_defense = roster.get("defense")
    if not isinstance(raw_defense, Mapping):
        raise SourcePackError(
            f"profile defense is invalid: {record['slug']}: defense must be a mapping"
        )
    try:
        defense_profile, defense_expression = express_profile_defense(
            raw_defense,
            season=pack.season,
            team_name=name,
            policy=pack.generation.get("profile_defense_policy", {}),
            cohort=cohort_defenses,
        )
    except (TypeError, ValueError) as error:
        raise SourcePackError(f"profile defense is invalid: {record['slug']}: {error}") from error
    expression_tier = f"{defense_tier}-expression"
    defense: list[DefensiveCell] = []
    for formation in Defense:
        rows = defense_profile.get(formation.value)
        if not isinstance(rows, Mapping) or set(rows) != {str(row) for row in range(1, 6)}:
            raise SourcePackError(
                f"profile defense is incomplete: {record['slug']}/{formation.value}"
            )
        for row in range(1, 6):
            tokens = rows[str(row)]
            if not isinstance(tokens, Mapping) or set(tokens) != {str(play.value) for play in Play}:
                raise SourcePackError(
                    f"profile defense is incomplete: {record['slug']}/{formation.value}/{row}"
                )
            for play in Play:
                token = tokens[str(play.value)]
                cell_tier = (
                    expression_tier
                    if token != raw_defense[formation.value][str(row)][str(play.value)]
                    else defense_tier
                )
                defense.append(
                    DefensiveCell(
                        formation,
                        play,
                        row,
                        _cell(
                            token,
                            row=row,
                            column=str(play.value),
                            source_hash=source_hash,
                            filename=filename,
                            tier=cell_tier,
                        ),
                    )
                )
    recovery = roster.get("recovery")
    if not isinstance(recovery, Mapping):
        raise SourcePackError(f"profile recovery is missing: {record['slug']}")
    first, last = recovery.get("first"), recovery.get("last")
    if type(first) is not int or type(last) is not int or first != 10 or not 10 <= last <= 39:
        raise SourcePackError(f"profile recovery is invalid: {record['slug']}")
    base = _placeholder_chart(
        name,
        pack.season,
        offense,
        defense,
        range(first, last + 1),
        metadata,
        pack,
        record,
    )
    offense_csv = team_to_files(base, metadata)["offense.csv"]
    supplemental_policy = SupplementalPolicy.from_mapping(
        pack.generation.get("supplemental_policy")
    )
    derivation = derive_supplemental(
        offense_csv,
        team=name,
        season=pack.season,
        seed=pack.generation_seed,
        policy=supplemental_policy,
    )
    supplemental_cells = tuple(
        SupplementalCell(
            column,
            row,
            _cell(
                tokens[row],
                row=row,
                column=column.value,
                source_hash=source_hash,
                filename=filename,
                tier=supplemental_tier,
            ),
        )
        for column, tokens in derivation.columns.items()
        for row in range(10, 40)
    )
    sparse_source = _sparse_source(pack, override=source)
    sparse, special_report = build_sparse_special(
        sparse_source,
        name,
        seed=pack.generation_seed,
        cell_factory=lambda token, row, column: _cell(
            token,
            row=row,
            column=column.value,
            source_hash=source_hash,
            filename=filename,
            tier=special_tier,
        ),
        pat_factory=lambda row, good: _pat_outcome(
            row,
            good,
            source_hash=source_hash,
            filename=filename,
            tier=pat_tier,
        ),
    )
    rebuilt = replace(
        base,
        supplemental=supplemental_cells,
        special_teams=tuple(sorted(sparse.cells, key=lambda c: (c.column.value, c.roll))),
        pat_outcomes=sparse.pat,
    )
    receipt = {
        "profile": {
            "slug": record["slug"],
            "offense_from_profile": True,
            "defense_from_profile": True,
        },
        "profile_defense_expression": defense_expression,
        "sparse_special": {key: dict(value) for key, value in special_report.columns.items()},
        "pat": dict(special_report.pat),
        "supplemental": {
            key: (dict(value) if isinstance(value, Mapping) else value)
            for key, value in derivation.receipt.items()
        },
    }
    return (
        team_to_files(rebuilt, metadata),
        _json_text(receipt),
        provenance_to_csv(rebuilt, metadata),
        receipt,
    )


def _aggregate_team(
    pack: PrePbpSourcePack,
    name: str,
    record: Mapping[str, Any],
    *,
    source: SparseSpecialSource | None = None,
) -> tuple[dict[str, str], str, str, dict[str, Any]]:
    from .pre_pbp_aggregate import build_aggregate_tokens

    aggregate = record.get("aggregate")
    if not isinstance(aggregate, Mapping):
        raise SourcePackError(f"aggregate evidence is missing for {name}")
    try:
        tokens = build_aggregate_tokens(
            season=pack.season,
            team_name=name,
            aggregate=aggregate,
            priors=pack.aggregate_priors,
            policy=pack.aggregate_policy,
        )
    except TypeError as error:
        raise SourcePackError(f"aggregate settings for {name} are invalid: {error}") from error
    metadata = _team_metadata(pack, name, record)
    source_hash = metadata.source_sha256
    filename = _record_source_filename(pack, record)
    offense_tier = str(
        record["evidence"]["offense"].get("provenance_tier", "public-team-aggregate")
    )
    defense_tier = str(
        record["evidence"]["defense"].get("provenance_tier", "public-team-aggregate")
    )
    supplemental_tier = str(record["evidence"]["supplemental"].get("provenance_tier", "derived"))
    special_tier = str(
        record["evidence"]["special_teams"].get("provenance_tier", "public-team-aggregate")
    )
    pat_tier = str(record["evidence"]["pat"].get("provenance_tier", "public-team-aggregate"))
    offense = [
        OffensiveCell(
            play,
            row,
            _cell(
                tokens.offense[play][row],
                row=row,
                column=str(play.value),
                source_hash=source_hash,
                filename=filename,
                tier=offense_tier,
            ),
        )
        for play in Play
        for row in range(10, 40)
    ]
    defense = [
        DefensiveCell(
            formation,
            play,
            row,
            _cell(
                tokens.defense[formation][row][play],
                row=row,
                column=str(play.value),
                source_hash=source_hash,
                filename=filename,
                tier=defense_tier,
            ),
        )
        for formation in Defense
        for row in range(1, 6)
        for play in Play
    ]
    base = _placeholder_chart(
        name,
        pack.season,
        offense,
        defense,
        tokens.recovery_range,
        metadata,
        pack,
        record,
    )
    offense_csv = team_to_files(base, metadata)["offense.csv"]
    derivation = derive_supplemental(
        offense_csv,
        team=name,
        season=pack.season,
        seed=pack.generation_seed,
        policy=SupplementalPolicy.from_mapping(pack.generation.get("supplemental_policy")),
    )
    supplemental_cells = tuple(
        SupplementalCell(
            column,
            row,
            _cell(
                values[row],
                row=row,
                column=column.value,
                source_hash=source_hash,
                filename=filename,
                tier=supplemental_tier,
            ),
        )
        for column, values in derivation.columns.items()
        for row in range(10, 40)
    )
    sparse_source = _sparse_source(pack, override=source)
    actual_pat_tier = _actual_pat_tier(sparse_source, name)
    pat_provenance_tier = f"{pat_tier}-{actual_pat_tier}" if pat_tier else actual_pat_tier
    sparse, special_report = build_sparse_special(
        sparse_source,
        name,
        seed=pack.generation_seed,
        cell_factory=lambda token, row, column, tier=None: _cell(
            token,
            row=row,
            column=column.value,
            source_hash=source_hash,
            filename=filename,
            tier=f"{special_tier}-{tier}" if tier else special_tier,
        ),
        pat_factory=lambda row, good: _pat_outcome(
            row,
            good,
            source_hash=source_hash,
            filename=filename,
            tier=pat_provenance_tier,
        ),
        cell_tier=lambda _column, _row, token, report: _cell_provenance_tier(report, token),
    )
    rebuilt = replace(
        base,
        supplemental=supplemental_cells,
        special_teams=tuple(sorted(sparse.cells, key=lambda c: (c.column.value, c.roll))),
        pat_outcomes=sparse.pat,
    )
    receipt = {
        "aggregate": {"slug": record["slug"], "model": "aggregate-to-chart"},
        "defense_style": (
            asdict(tokens.defense_style) if tokens.defense_style is not None else None
        ),
        "defense_expression": (
            dict(tokens.defense_expression) if tokens.defense_expression is not None else {}
        ),
        "sparse_special": {key: dict(value) for key, value in special_report.columns.items()},
        "pat": dict(special_report.pat),
        "supplemental": {
            key: (dict(value) if isinstance(value, Mapping) else value)
            for key, value in derivation.receipt.items()
        },
    }
    return (
        team_to_files(rebuilt, metadata),
        _json_text(receipt),
        provenance_to_csv(rebuilt, metadata),
        receipt,
    )


def _team_outputs(
    pack: PrePbpSourcePack,
    name: str,
    record: Mapping[str, Any],
    *,
    profile: Mapping[str, Any] | None = None,
    source: SparseSpecialSource | None = None,
) -> tuple[dict[str, str], str, str, dict[str, Any]]:
    tier = record["evidence"]["offense"]["tier"]
    if tier == "reviewed-profile":
        return _profile_team(pack, name, record, profile=profile, source=source)
    if "aggregate" in record:
        return _aggregate_team(pack, name, record, source=source)
    raise SourcePackError(f"teams[{name}] has no supported generation evidence")


def _team_pins(
    season: int, slug: str, outputs: Mapping[str, str], provenance: str
) -> dict[str, str]:
    pins = {
        f"seasons/{season}/{slug}/{name}": _sha256_text(text)
        for name, text in sorted(outputs.items())
    }
    pins[f"seasons/{season}/provenance/{slug}.csv"] = _sha256_text(provenance)
    return pins


def _write_team(
    seasons_root: Path,
    season: int,
    slug: str,
    outputs: Mapping[str, str],
    provenance: str,
) -> None:
    folder = seasons_root / str(season) / slug
    provenance_dir = seasons_root / str(season) / "provenance"
    folder.mkdir(parents=True, exist_ok=True)
    provenance_dir.mkdir(parents=True, exist_ok=True)
    for name, text in outputs.items():
        (folder / name).write_text(text, encoding="utf-8", newline="")
    (provenance_dir / f"{slug}.csv").write_text(provenance, encoding="utf-8", newline="")


def generate_pack(
    pack: PrePbpSourcePack,
    *,
    seasons_root: Path | str = Path("seasons"),
    repository_root: Path | str | None = None,
    write: bool = False,
    update_manifest: bool = False,
    profile: Mapping[str, Any] | None = None,
    source: SparseSpecialSource | None = None,
    capture_outputs: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Generate every team in a source pack and return deterministic pins."""
    if update_manifest and not write:
        raise SourcePackError("updating release pins requires write=True")
    if update_manifest:
        _require_manifest_update_approval(pack)
    root = Path(repository_root or pack.repository_root)
    seasons = _resolve_repository_path(Path("."), seasons_root)
    seasons = _resolve_repository_path(root, seasons)
    if update_manifest and seasons.resolve() != (root / "seasons").resolve():
        raise SourcePackError(
            "release manifest updates require the seasons root in the manifest repository"
        )
    teams: list[dict[str, Any]] = []
    for name, record in sorted(pack.teams.items(), key=lambda item: item[1]["slug"]):
        outputs, receipt_text, provenance, _receipt = _team_outputs(
            pack, name, record, profile=profile, source=source
        )
        if capture_outputs is not None:
            capture_outputs[record["slug"]] = outputs
        pins = _team_pins(pack.season, record["slug"], outputs, provenance)
        teams.append(
            {
                "name": name,
                "slug": record["slug"],
                "pins": pins,
                "receipt": json.loads(receipt_text),
            }
        )
        if write:
            _write_team(seasons, pack.season, record["slug"], outputs, provenance)
    report = {
        "schema_version": SCHEMA_VERSION,
        "pack_id": pack.pack_id,
        "season": pack.season,
        "conference": pack.conference,
        "teams": teams,
        "source_identity": {"pack": str(pack.path.name), "sha256": _pack_sha256(pack)},
    }
    if write:
        manifest_path = seasons / str(pack.season) / "generation-manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            _json_text(
                {
                    "schema_version": SCHEMA_VERSION,
                    "pack_id": pack.pack_id,
                    "season": pack.season,
                    "conference": pack.conference,
                    "rules_profile": dict(pack.rules_profile),
                    "sources": list(pack.sources),
                    "missingness": list(pack.missingness),
                    "teams": teams,
                }
            ),
            encoding="utf-8",
        )
    if update_manifest:
        update_manifest_pins(pack, report, repository_root=root)
    return report


def _require_manifest_update_approval(pack: PrePbpSourcePack) -> None:
    if pack.publication.get("approved_for_release") is not True:
        raise SourcePackError(
            "cannot update release manifest for a cohort not approved for release"
        )
    if pack.publication.get("raw_sources_excluded") is not True:
        raise SourcePackError("cannot update release manifest unless raw sources are excluded")


def update_manifest_pins(
    pack: PrePbpSourcePack,
    report: Mapping[str, Any],
    *,
    repository_root: Path | str | None = None,
) -> list[str]:
    """Add or update only the generated pins and runtime entries for this pack."""
    _require_manifest_update_approval(pack)
    root = Path(repository_root or pack.repository_root)
    manifest_path = root / "release" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = dict(manifest.get("generated_sha256", {}))
    changed: list[str] = []
    for team in report["teams"]:
        for relative, digest in team["pins"].items():
            if pins.get(relative) != digest:
                changed.append(relative)
            pins[relative] = digest
    manifest["generated_sha256"] = pins
    existing_runtime = list(manifest.get("runtime", []))
    missing_runtime = sorted(set(pins) - set(existing_runtime))
    if missing_runtime:
        manifest["runtime"] = existing_runtime + missing_runtime
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )
    return changed


def _rank(values: Sequence[float]) -> list[int]:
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


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        raise SourcePackError("correlation needs at least two paired values")
    rx, ry = _rank(xs), _rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    numerator = sum((x - mx) * (y - my) for x, y in zip(rx, ry, strict=True))
    denominator = (sum((x - mx) ** 2 for x in rx) * sum((y - my) ** 2 for y in ry)) ** 0.5
    if denominator == 0:
        raise SourcePackError("correlation is undefined for a constant series")
    return numerator / denominator


def _cell_kind(cell: NormalizedCell) -> str:
    if cell.kind is ResultKind.YARDS:
        return str(cell.yards)
    if cell.kind is ResultKind.PENALTY:
        return "penalty"
    return cell.kind.value


def _special_tokens(chart: TeamChart, column: SpecialTeamsColumn) -> dict[int, str]:
    return {
        cell.roll: _cell_kind(cell.cell) for cell in chart.special_teams if cell.column is column
    }


def _supplemental_tokens(chart: TeamChart, column: SupplementalColumn) -> dict[int, str]:
    return {
        cell.roll: _cell_kind(cell.cell) for cell in chart.supplemental if cell.column is column
    }


def _nested_bad_run(tokens: Mapping[int, str]) -> tuple[int, int]:
    classes = [_outcome_class(tokens[row]) for row in range(10, 40)]
    worst = run = 1
    for previous, current in zip(classes, classes[1:], strict=False):
        if previous == "bad" and current == "bad":
            run += 1
            worst = max(worst, run)
        else:
            run = 1
    return worst, sum(value == "bad" for value in classes[-10:])


def _numeric_by_mass(tokens: Mapping[int, str]) -> tuple[float | None, int]:
    weights = _weights()
    total = mass = 0
    for row, token in tokens.items():
        if token.lstrip("+-").isdigit():
            total += int(token) * weights[row]
            mass += weights[row]
    return (total / mass if mass else None), mass


def _positive_numeric_mass(chart: TeamChart, plays: frozenset[int]) -> int:
    weights = _weights()
    return sum(
        weights[cell.roll]
        for cell in chart.offense
        if int(cell.play) in plays
        and cell.cell.kind is ResultKind.YARDS
        and (cell.cell.yards or 0) > 0
    )


def _numeric_yardage_mass(chart: TeamChart) -> int:
    weights = _weights()
    return sum(
        weights[cell.roll] * (cell.cell.yards or 0)
        for cell in chart.offense
        if cell.cell.kind is ResultKind.YARDS
    )


def _played_offense_features(chart: TeamChart) -> set[str]:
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


def _sample_bytes(seasons_root: Path) -> set[bytes]:
    files: set[bytes] = set()
    for slug in SAMPLE_SLUGS:
        folder = seasons_root / "2007" / slug
        if not folder.is_dir():
            continue
        for name in ("offense.csv", "defense.csv", "special.csv"):
            files.add((folder / name).read_bytes())
        provenance = seasons_root / "2007" / "provenance" / f"{slug}.csv"
        if provenance.is_file():
            files.add(provenance.read_bytes())
    return files


def _pack_standings(pack: PrePbpSourcePack) -> dict[str, dict[str, Any]]:
    scoring = pack.input_payloads.get("scoring")
    if isinstance(scoring, Mapping) and isinstance(scoring.get("teams"), Mapping):
        return {str(name): dict(record) for name, record in scoring["teams"].items()}
    result: dict[str, dict[str, Any]] = {}
    for name, record in pack.teams.items():
        standings = record.get("standings")
        if not isinstance(standings, Mapping) and isinstance(record.get("aggregate"), Mapping):
            standings = record["aggregate"].get("standings")
        if not isinstance(standings, Mapping):
            raise SourcePackError(f"standings are missing for {name}")
        result[name] = dict(standings)
    return result


def _cohort_catalog_problems(catalog: TeamCatalog, season: int, slugs: set[str]) -> tuple[str, ...]:
    prefix = f"{season}/"
    return tuple(
        problem
        for problem in catalog.problems
        if problem.startswith(prefix) and problem[len(prefix) :].split(":", 1)[0] in slugs
    )


def _strength_value(record: Mapping[str, Any], basis: str) -> float:
    if basis == "srs":
        return float(record["srs"])
    wins = int(record["conf_wins"])
    losses = int(record["conf_losses"])
    ties = int(record.get("conf_ties", 0))
    if basis == "wins":
        return float(wins)
    if basis == "win_pct":
        total = wins + losses + ties
        return (wins + 0.5 * ties) / total if total else 0.0
    raise SourcePackError(f"unsupported strength basis: {basis}")


def audit_pack(
    pack: PrePbpSourcePack,
    *,
    seasons_root: Path | str = Path("seasons"),
    repository_root: Path | str | None = None,
    source: SparseSpecialSource | None = None,
) -> dict[str, Any]:
    """Audit generated charts for structural, provenance and strength checks."""
    root = Path(repository_root or pack.repository_root)
    seasons = _resolve_repository_path(root, seasons_root)
    season_dir = seasons / str(pack.season)
    catalog = TeamCatalog(seasons)
    pack_slugs = {str(record["slug"]) for record in pack.teams.values()}
    problems = _cohort_catalog_problems(catalog, pack.season, pack_slugs)
    if problems:
        raise SourcePackError(f"catalog has unreadable teams: {problems[0]}")
    failures: list[str] = []
    teams: list[dict[str, Any]] = []
    sample = _sample_bytes(seasons)
    special_blobs: dict[str, set[tuple[str, ...]]] = {}
    supplemental_blobs: dict[str, set[tuple[str, ...]]] = {}
    file_blobs: dict[tuple[str, str], set[bytes]] = defaultdict(set)
    standings = _pack_standings(pack)
    sparse_source = _sparse_source(pack, override=source)
    audit_policy = pack.audit_policy
    basis = str(audit_policy.get("strength_basis", "win_pct"))
    min_correlation = float(audit_policy.get("min_strength_correlation", 0.70))
    run_first = bool(audit_policy.get("run_first", True))
    required_features = set(audit_policy.get("required_features", REQUIRED_FEATURES))
    for name, record in sorted(pack.teams.items(), key=lambda item: item[1]["slug"]):
        slug = record["slug"]
        key = f"{pack.season}/{slug}"
        try:
            chart, metadata = catalog.load_with_metadata(key)
        except Exception as error:
            failures.append(f"{slug}: could not load chart: {error}")
            continue
        if chart.name != name or chart.season != pack.season:
            failures.append(f"{slug}: catalog metadata disagrees with source pack")
        expected_metadata = _team_metadata(pack, name, record)
        expected_filename = _record_source_filename(pack, record)
        if metadata.source_sha256 != expected_metadata.source_sha256:
            failures.append(f"{slug}: metadata source hash disagrees with source pack")
        cell_provenance = [
            item.cell.provenance
            for group in (chart.offense, chart.defense, chart.supplemental, chart.special_teams)
            for item in group
            if item.cell.provenance is not None
        ]
        provenances = [*cell_provenance, *(outcome.provenance for outcome in chart.pat_outcomes)]
        if any(item.source_sha256 != expected_metadata.source_sha256 for item in provenances):
            failures.append(f"{slug}: cell provenance source hash disagrees with source pack")
        if any(item.filename != expected_filename for item in provenances):
            failures.append(f"{slug}: cell provenance filename disagrees with source pack")
        specials: dict[str, dict[int, str]] = {}
        supplemental: dict[str, dict[int, str]] = {}
        for column in SpecialTeamsColumn:
            tokens = _special_tokens(chart, column)
            specials[column.value] = tokens
            special_blobs.setdefault(column.value, set()).add(
                tuple(tokens[row] for row in range(10, 40))
            )
            worst, bottom = _nested_bad_run(tokens)
            if worst > MAX_BAD_RUN and column is not SpecialTeamsColumn.FIELD_GOAL:
                failures.append(f"{slug}/{column.value}: bad run {worst}")
            if bottom > MAX_BOTTOM_NEGATIVE:
                failures.append(f"{slug}/{column.value}: {bottom} bottom negatives")
        for column in SupplementalColumn:
            tokens = _supplemental_tokens(chart, column)
            supplemental[column.value] = tokens
            supplemental_blobs.setdefault(column.value, set()).add(
                tuple(tokens[row] for row in range(10, 40))
            )
            worst, _ = _nested_bad_run(tokens)
            if worst > MAX_BAD_RUN and column is not SupplementalColumn.QUARTERBACK_TRAPPED:
                failures.append(f"{slug}/{column.value}: bad run {worst}")
        rush_mass = _positive_numeric_mass(chart, RUSH_PLAYS)
        pass_mass = _positive_numeric_mass(chart, PASS_PLAYS)
        if run_first and rush_mass <= pass_mass:
            failures.append(
                f"{slug}: lost run-first offense shape ({rush_mass} rush vs {pass_mass} pass)"
            )
        field_goal = [
            cell.cell
            for cell in chart.special_teams
            if cell.column is SpecialTeamsColumn.FIELD_GOAL
        ]
        if not any(c.kind is ResultKind.BLOCKED_KICK and c.yards == -7 for c in field_goal):
            failures.append(f"{slug}: missing BK -7")
        if not any(c.kind is ResultKind.FUMBLE and c.yards == -7 for c in field_goal):
            failures.append(f"{slug}: missing F -7")
        if any(c.kind is ResultKind.YARDS and c.yards == 0 for c in field_goal):
            failures.append(f"{slug}: numeric zero field goal")
        features = _played_offense_features(chart)
        missing = required_features - features
        if missing:
            failures.append(f"{slug}: missing features {sorted(missing)}")
        for filename in ("offense.csv", "defense.csv", "special.csv"):
            content = (season_dir / slug / filename).read_bytes()
            if content in sample:
                failures.append(f"{slug}/{filename}: fictional sample bytes")
            digest = _sha256_bytes(content)
            if digest in file_blobs[("chart", filename)]:
                failures.append(f"{slug}/{filename}: duplicate chart file")
            file_blobs[("chart", filename)].add(digest)
        provenance = (season_dir / "provenance" / f"{slug}.csv").read_bytes()
        if provenance in sample:
            failures.append(f"{slug}/provenance.csv: fictional sample bytes")
        provenance_digest = _sha256_bytes(provenance)
        if provenance_digest in file_blobs[("provenance", "csv")]:
            failures.append(f"{slug}/provenance.csv: duplicate provenance file")
        file_blobs[("provenance", "csv")].add(provenance_digest)
        marginals: dict[str, Any] = {}
        evidence = sparse_source.teams.get(name)
        if evidence is not None:
            for column, evidence_record in evidence.columns.items():
                requested: float | None = None
                if (
                    evidence_record.get("count") is not None
                    and evidence_record.get("total_yards") is not None
                ):
                    requested = float(evidence_record["total_yards"]) / float(
                        evidence_record["count"]
                    )
                elif evidence_record.get("average") is not None:
                    requested = float(evidence_record["average"])
                if requested is None:
                    continue
                represented, _mass = _numeric_by_mass(specials[column.value])
                marginals[column.value] = {"requested": requested, "represented": represented}
                if represented is None:
                    failures.append(f"{slug}/{column.value}: no numeric mass")
                elif abs(represented - requested) > MEAN_TOLERANCE:
                    failures.append(
                        f"{slug}/{column.value}: mean {represented:.2f} vs {requested:.2f}"
                    )
            pat = evidence.pat
            if isinstance(pat, Mapping) and pat.get("made") is not None:
                misses = sum(not outcome.good for outcome in chart.pat_outcomes)
                mass = sum(
                    _weights()[row]
                    for row in range(10, 40)
                    if not chart.pat_outcomes[row - 10].good
                )
                requested = float(pat["made"]) / float(pat["attempts"])
                represented = 1 - mass / 216
                marginals["pat"] = {"requested": requested, "represented": represented}
                if misses and abs(represented - requested) > 0.05:
                    failures.append(f"{slug}/pat: {represented:.3f} vs {requested:.3f}")
        teams.append(
            {
                "slug": slug,
                "name": name,
                "source_sha256": metadata.source_sha256,
                "marginals": marginals,
                "run_first_numeric_mass": {"rush": rush_mass, "pass": pass_mass},
                "net_offense_yardage_mass": _numeric_yardage_mass(chart),
                "field_goal_rows": Counter(_cell_kind(cell) for cell in field_goal).most_common(4),
                "features": sorted(features),
            }
        )
    for column, blobs in special_blobs.items():
        if len(blobs) != len(teams):
            failures.append(f"special column {column}: {len(blobs)} unique of {len(teams)} teams")
    for column, blobs in supplemental_blobs.items():
        if len(blobs) != len(teams):
            failures.append(
                f"supplemental column {column}: {len(blobs)} unique of {len(teams)} teams"
            )
    correlation: float | None = None
    if set(standings) != {team["name"] for team in teams}:
        failures.append("standings do not match the source-pack cohort")
    elif teams:
        try:
            correlation = _spearman(
                [team["net_offense_yardage_mass"] for team in teams],
                [_strength_value(standings[team["name"]], basis) for team in teams],
            )
            if correlation < min_correlation:
                failures.append(
                    f"offense strength correlation {correlation:.3f} is below {min_correlation:.2f}"
                )
        except SourcePackError as error:
            failures.append(str(error))
    catalog_sha = _catalog_sha256(season_dir, pack_slugs)
    return {
        "schema_version": 1,
        "pack_id": pack.pack_id,
        "season": pack.season,
        "conference": pack.conference,
        "passed": not failures,
        "teams": teams,
        "failures": failures,
        "features_required": sorted(required_features),
        "strength_correlation": correlation,
        "strength_basis": basis,
        "run_first_required": run_first,
        "scope": (
            "generic pre-PBP structural audit: required features, special marginals, "
            "field-goal mishaps, chart distinctness, strength and sample isolation"
        ),
        "limits": (
            "Aggregate and reviewed-profile inputs are approximations, not exact historical "
            "reconstructions. Cell-level placement, defense variation and named priors remain "
            "modeled."
        ),
        "catalog_sha256": catalog_sha,
    }


def compare_standings(
    standings: Mapping[str, Mapping[str, int]],
    scoring: Mapping[str, Mapping[str, Any]],
    *,
    season: int,
    games_per_team: int,
    seasons: int,
    thresholds: CalibrationThresholds | None = None,
    team_slugs: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Compare simulated team strength with source-pack targets."""
    thresholds = thresholds or CalibrationThresholds()
    failures: list[str] = []
    names = list(scoring)
    source: dict[str, dict[str, Any]] = {}
    for name in names:
        record = dict(_require_mapping(scoring[name], f"scoring[{name}]"))
        if "conference_win_pct" not in record:
            if "conf_wins" in record and "conf_losses" in record:
                wins = int(record["conf_wins"])
                losses = int(record["conf_losses"])
                ties = int(record.get("conf_ties", 0))
                total = wins + losses + ties
                record["conference_win_pct"] = (wins + 0.5 * ties) / total if total else 0.0
            elif "win_pct" in record:
                record["conference_win_pct"] = float(record["win_pct"])
            else:
                raise SourcePackError(f"calibration target is missing win percentage: {name}")
        record["conference_win_pct"] = _finite_calibration_target(
            record["conference_win_pct"], f"{name}.conference_win_pct"
        )
        for key in ("points_for_pg", "points_against_pg"):
            if key not in record:
                raise SourcePackError(f"calibration target is missing {key}: {name}")
            record[key] = _finite_calibration_target(record[key], f"{name}.{key}")
        source[name] = record
    simulated: dict[str, dict[str, float]] = {}
    for key, record in standings.items():
        slug = key.split("/", 1)[1] if "/" in key else key
        name = (team_slugs or {}).get(slug)
        if name is None:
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
        total_games = games_per_team * seasons
        wins = int(record["wins"])
        losses = int(record["losses"])
        ties = int(record["ties"])
        played = wins + losses + ties
        if played != total_games:
            failures.append(f"{name}: standings game count {played} differs from {total_games}")
            continue
        simulated[name] = {
            "games": played,
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "win_pct": (wins + 0.5 * ties) / played if played else 0.0,
            "points_for_pg": record["points_for"] / played if played else 0.0,
            "points_against_pg": record["points_against"] / played if played else 0.0,
        }
    present = [name for name in names if name in simulated]
    missing = sorted(set(names) - set(present))
    if missing:
        failures.append(f"missing simulated teams: {', '.join(missing)}")
    metrics: dict[str, float] = {}
    if len(present) >= 2:
        for metric, source_key, minimum in (
            ("win_pct", "conference_win_pct", thresholds.min_win_pct_spearman),
            ("points_for_pg", "points_for_pg", thresholds.min_points_for_spearman),
            ("points_against_pg", "points_against_pg", thresholds.min_points_against_spearman),
        ):
            value = _spearman(
                [simulated[name][metric] for name in present],
                [float(source[name][source_key]) for name in present],
            )
            metrics[metric] = value
            if value < minimum:
                failures.append(f"{metric} Spearman {value:.3f} is below {minimum:.2f}")
    else:
        failures.append(
            "strength correlations unavailable: at least 2 simulated teams are required"
        )
    mae: dict[str, float | None] = {}
    for metric, source_key, threshold in (
        ("points_for_pg", "points_for_pg", thresholds.max_points_for_mae),
        ("points_against_pg", "points_against_pg", thresholds.max_points_against_mae),
    ):
        errors = [abs(simulated[name][metric] - source[name][source_key]) for name in present]
        value = sum(errors) / len(errors) if errors else None
        mae[metric] = value
        if threshold is not None:
            if value is None:
                failures.append(f"{metric} MAE is unavailable")
            elif value > threshold:
                failures.append(f"{metric} MAE {value:.2f} exceeds {threshold:.2f}")
    teams: dict[str, Any] = {}
    for name in names:
        targets = source[name]
        sim = simulated.get(name)
        teams[name] = {
            "source": targets,
            "sim": sim,
            "residual_pf_pg": (
                sim["points_for_pg"] - float(targets["points_for_pg"])
                if sim is not None and "points_for_pg" in targets
                else None
            ),
            "residual_pa_pg": (
                sim["points_against_pg"] - float(targets["points_against_pg"])
                if sim is not None and "points_against_pg" in targets
                else None
            ),
        }
    return {
        "schema_version": 1,
        "season": season,
        "games_per_team": games_per_team,
        "seasons": seasons,
        "teams": teams,
        "correlations": metrics,
        "mae": mae,
        "thresholds": asdict(thresholds),
        "passed": not failures,
        "failures": failures,
        "interpretation": (
            "Generated balanced schedules with baseline coaching; a coarse "
            "team-strength sanity check, not a historical schedule fit."
        ),
    }


def _selected_entries(
    seasons_root: Path, season: int, slugs: set[str]
) -> tuple[TeamCatalog, tuple[Any, ...]]:
    catalog = TeamCatalog(seasons_root)
    problems = _cohort_catalog_problems(catalog, season, slugs)
    if problems:
        raise SourcePackError(f"local catalog has unreadable teams: {problems[0]}")
    entries = tuple(
        entry
        for entry in catalog.teams()
        if entry.season == season and entry.key.split("/", 1)[1] in slugs
    )
    if not entries:
        raise SourcePackError(f"no readable {season} teams")
    return catalog, entries


def _run_panel(
    entries: Sequence[Any],
    teams: Mapping[str, Any],
    *,
    seeds: Sequence[int],
    games_per_team: int,
    output_root: Path,
    progress: bool = False,
) -> tuple[dict[str, dict[str, int]], int, list[str]]:
    from scripts.run_local_season import _play_one, _summary, build_schedule, run_games

    totals: dict[str, dict[str, int]] = defaultdict(
        lambda: {"wins": 0, "losses": 0, "ties": 0, "points_for": 0, "points_against": 0}
    )
    games_total = failed_total = 0
    run_dirs: list[str] = []
    for seed in seeds:
        specs = build_schedule(entries, games_per_team=games_per_team, master_seed=seed)
        stamp = f"{time.time_ns() % 1_000_000:06d}"
        run_dir = output_root / f"seed-{seed}-{stamp}"
        suffix = 1
        while run_dir.exists():
            run_dir = output_root / f"seed-{seed}-{stamp}-{suffix:02d}"
            suffix += 1
        run_dir.mkdir(parents=True, exist_ok=False)

        def play(spec, directory=run_dir):
            result = _play_one(spec, teams, verify_replay=True)
            with gzip.open(
                directory / f"game-{spec.season}-{spec.number:04d}.json.gz",
                "wt",
                encoding="utf-8",
            ) as output:
                json.dump(result, output, sort_keys=True)
                output.write("\n")
            replay = result.get("save_replay")
            if (
                result.get("status") != "passed"
                or not isinstance(replay, Mapping)
                or replay.get("requested") is not True
                or replay.get("checkpoint_verified") is not True
                or replay.get("final_replay_verified") is not True
            ):
                raise SourcePackError(
                    f"game {spec.season}-{spec.number} failed save/replay verification"
                )
            return result

        def show(done: int, total: int, result: dict[str, Any], label=seed) -> None:
            if progress:
                status = result.get("status", "failed")
                print(f"[seed {label}] {done}/{total} {status}", flush=True)

        results = run_games(specs, play, show)
        summary = _summary(results)
        if summary["failed"]:
            raise SourcePackError(f"seed {seed} has {summary['failed']} failed games")
        games_total += summary["games"]
        failed_total += summary["failed"]
        for key, record in summary["standings"].items():
            totals[key]["wins"] += record["wins"]
            totals[key]["losses"] += record["losses"]
            totals[key]["ties"] += record["ties"]
            totals[key]["points_for"] += record["points_for"]
            totals[key]["points_against"] += record["points_against"]
        run_dirs.append(str(run_dir))
    return totals, games_total, run_dirs


def pack_calibration_thresholds(pack: PrePbpSourcePack) -> CalibrationThresholds:
    """Return the pack's declared thresholds, falling back to dataclass defaults."""
    raw = _require_mapping(pack.calibration.get("thresholds", {}), "calibration.thresholds")
    defaults = CalibrationThresholds()
    return CalibrationThresholds(
        min_win_pct_spearman=raw.get("min_win_pct_spearman", defaults.min_win_pct_spearman),
        min_points_for_spearman=raw.get(
            "min_points_for_spearman", defaults.min_points_for_spearman
        ),
        min_points_against_spearman=raw.get(
            "min_points_against_spearman", defaults.min_points_against_spearman
        ),
        max_points_for_mae=raw.get("max_points_for_mae"),
        max_points_against_mae=raw.get("max_points_against_mae"),
    )


def calibrate_pack(
    pack: PrePbpSourcePack,
    *,
    seasons_root: Path | str = Path("seasons"),
    output_root: Path | str = Path("private-data/pre-pbp-calibration"),
    games_per_team: int | None = None,
    training_seeds: Sequence[int] | None = None,
    validation_seeds: Sequence[int] | None = None,
    thresholds: CalibrationThresholds | None = None,
    repository_root: Path | str | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    """Run real-engine training and unused-validation calibration panels."""
    root = Path(repository_root or pack.repository_root)
    seasons = _resolve_repository_path(root, seasons_root)
    out_root = Path(output_root)
    if not out_root.is_absolute():
        out_root = root / out_root
    out_root.mkdir(parents=True, exist_ok=True)
    games = (
        int(games_per_team)
        if games_per_team is not None
        else int(pack.calibration.get("games_per_team", 14))
    )
    train = tuple(
        training_seeds if training_seeds is not None else pack.calibration["training_seeds"]
    )
    validation = tuple(
        validation_seeds if validation_seeds is not None else pack.calibration["validation_seeds"]
    )
    if not train:
        raise SourcePackError("training_seeds must be nonempty")
    if len(train) != len(set(train)):
        raise SourcePackError("training_seeds must not contain duplicates")
    if len(validation) != len(set(validation)):
        raise SourcePackError("validation_seeds must not contain duplicates")
    if set(train) & set(validation):
        raise SourcePackError("training and validation seeds must be disjoint")
    scoring = _pack_standings(pack)
    pack_slugs = {str(record["slug"]) for record in pack.teams.values()}
    catalog, entries = _selected_entries(seasons, pack.season, pack_slugs)
    names = {entry.name for entry in entries}
    if names != set(scoring):
        raise SourcePackError("chart catalog and calibration targets disagree")
    teams = {entry.key: catalog.load_with_metadata(entry.key) for entry in entries}
    slugs = {entry.key.split("/", 1)[1]: entry.name for entry in entries}
    threshold_values = thresholds if thresholds is not None else pack_calibration_thresholds(pack)
    panels: dict[str, Any] = {}
    seeds_for_panels = {"training": train}
    if validation:
        seeds_for_panels["validation"] = validation
    for label, seeds in seeds_for_panels.items():
        totals, games_total, run_dirs = _run_panel(
            entries,
            teams,
            seeds=seeds,
            games_per_team=games,
            output_root=out_root,
            progress=progress,
        )
        comparison = compare_standings(
            totals,
            scoring,
            season=pack.season,
            games_per_team=games,
            seasons=len(seeds),
            thresholds=threshold_values,
            team_slugs=slugs,
        )
        panels[label] = {
            "seeds": list(seeds),
            "games": games_total,
            "failed_games": 0,
            "private_logs": run_dirs,
            "comparison": comparison,
            "passed": comparison["passed"],
            "failures": comparison["failures"],
        }
    all_passed = all(panel["passed"] for panel in panels.values())
    return {
        "schema_version": 1,
        "pack_id": pack.pack_id,
        "season": pack.season,
        "conference": pack.conference,
        "games_per_team": games,
        "declared": {
            "training_seeds": list(train),
            "validation_seeds": list(validation),
            "thresholds": asdict(threshold_values),
            "targets": dict(pack.calibration.get("targets", {})),
            "rules_profile": dict(pack.rules_profile),
        },
        "panels": panels,
        "passed": all_passed,
        "source_identity": {
            "path": str(pack.path.name),
            "sha256": _pack_sha256(pack),
            "inputs": _input_identity(pack),
            "catalog_sha256": _catalog_sha256(seasons / str(pack.season), pack_slugs),
            "code": _code_identity(),
        },
        "missingness": list(pack.missingness),
        "limits": (
            "Balanced generated schedules with baseline coaching measure relative chart "
            "strength and scoring shape; they are not the historical schedule and do not "
            "prove play-call or game-level historical fit."
        ),
    }
