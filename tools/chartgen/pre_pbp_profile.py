"""Defense expression for reviewed-profile pre-PBP charts.

Reviewed profiles carry explicit chart tokens rather than aggregate rates. This
module applies an opt-in pack policy to those tokens: deterministic
formation/play offsets, within-column spread, tiered pass-response blocks for
weak pass defenses and a priority-stop floor. Defaults are a no-op so existing
reviewed profiles stay byte-identical unless a pack opts in.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from random import Random
from typing import Any

from bowl_bound.models import Defense, Play

from .generate import defensive_weights
from .pre_pbp_aggregate import (
    _boolean,
    _clamp,
    _DefenseResponseTier,
    _formation_play_offsets,
    _integer_in,
    _is_defensive_stop,
    _merge_parameters,
    _number_in,
    _response_column_offsets,
    _response_tiers,
    _round_signed,
    _section,
    _seed,
    _select_response_tier,
    _token_sequence,
)

DEFAULT_PROFILE_POLICY: dict[str, Any] = {
    "defense_expression": {
        "required_stop_per_play": False,
        "run_loss_tokens": ("(-1)", "(-2)"),
        "formation_play_offsets": {},
        "column_spread": 0.0,
        "column_spread_clip": 0.0,
        "row_spread": 0.0,
        "row_big_play_spread": 0.0,
        "row_value_limit": 12,
        "response_tiers": (),
        "response_column_offsets": (),
        "response_jitter": 0.0,
        "response_floor": 4,
        "response_ceiling": 28,
    }
}


def express_profile_defense(
    defense: Mapping[str, Mapping[str, Mapping[str, str]]],
    *,
    season: int,
    team_name: str,
    policy: Mapping[str, Any],
    cohort: Mapping[str, Mapping[str, Mapping[str, str]]],
) -> tuple[dict[str, dict[str, dict[str, str]]], dict[str, Any]]:
    """Apply the optional reviewed-profile defense expression policy.

    ``defense`` maps formation -> row -> play -> token. ``cohort`` maps team
    names to the same shape for every team in the profile; it supplies the
    relative pass-strength baseline used by tiered response blocks.
    """

    merged = _merge_parameters(DEFAULT_PROFILE_POLICY, policy, label="profile policy")
    expression = _section(merged, "defense_expression")

    required_stop_per_play = _boolean(
        expression["required_stop_per_play"],
        "profile policy.defense_expression.required_stop_per_play",
    )
    run_loss_tokens = _token_sequence(
        expression["run_loss_tokens"], "profile policy.defense_expression.run_loss_tokens"
    )
    if required_stop_per_play and not _is_defensive_stop(run_loss_tokens[0]):
        raise ValueError(
            "profile policy.defense_expression.run_loss_tokens[0] must be a defensive "
            "stop when required_stop_per_play is enabled"
        )
    offsets = _formation_play_offsets(
        expression["formation_play_offsets"],
        "profile policy.defense_expression.formation_play_offsets",
    )
    column_spread = _number_in(
        expression["column_spread"],
        "profile policy.defense_expression.column_spread",
        0.0,
        10.0,
    )
    column_spread_clip = _number_in(
        expression["column_spread_clip"],
        "profile policy.defense_expression.column_spread_clip",
        0.0,
        20.0,
    )
    row_spread = _number_in(
        expression["row_spread"], "profile policy.defense_expression.row_spread", 0.0, 5.0
    )
    row_big_play_spread = _number_in(
        expression["row_big_play_spread"],
        "profile policy.defense_expression.row_big_play_spread",
        0.0,
        8.0,
    )
    row_value_limit = _integer_in(
        expression["row_value_limit"],
        "profile policy.defense_expression.row_value_limit",
        1,
        20,
    )
    tiers = _response_tiers(
        expression["response_tiers"], "profile policy.defense_expression.response_tiers"
    )
    response_offsets = _response_column_offsets(
        expression["response_column_offsets"],
        "profile policy.defense_expression.response_column_offsets",
    )
    response_jitter = _number_in(
        expression["response_jitter"],
        "profile policy.defense_expression.response_jitter",
        0.0,
        20.0,
    )
    response_floor = _integer_in(
        expression["response_floor"],
        "profile policy.defense_expression.response_floor",
        1,
        80,
    )
    response_ceiling = _integer_in(
        expression["response_ceiling"],
        "profile policy.defense_expression.response_ceiling",
        response_floor,
        80,
    )

    original = _profile_grid(defense)
    grid = {
        formation: {row: dict(tokens) for row, tokens in rows.items()}
        for formation, rows in original.items()
    }

    pass_strength: float | None = None
    response_rows: tuple[int, ...] = ()
    response_cells = 0
    if tiers:
        pass_strength, response_rows, response_cells = _apply_response_tiers(
            grid,
            original=original,
            season=season,
            team_name=team_name,
            cohort=cohort,
            tiers=tiers,
            offsets=response_offsets,
            jitter=response_jitter,
            floor=response_floor,
            ceiling=response_ceiling,
        )

    _apply_formation_offsets(
        grid,
        offsets=offsets,
        row_value_limit=row_value_limit,
    )
    spread_summary = _apply_spread(
        grid,
        season=season,
        team_name=team_name,
        column_spread=column_spread,
        column_spread_clip=column_spread_clip,
        row_spread=row_spread,
        row_big_play_spread=row_big_play_spread,
        row_value_limit=row_value_limit,
    )
    stop_floor = {"cells": 0, "pass": 0, "run": 0}
    if required_stop_per_play:
        stop_floor = _apply_stop_floor(
            grid,
            season=season,
            team_name=team_name,
            run_loss_token=run_loss_tokens[0],
        )

    return _grid_to_profile(grid), {
        "pass_strength": None if pass_strength is None else round(pass_strength, 4),
        "response_rows": list(response_rows),
        "response_cells": response_cells,
        "stop_floor": stop_floor,
        "spread": spread_summary,
        "formation_play_offsets": {
            formation.value: {str(play.value): round(offset, 4) for play, offset in entries.items()}
            for formation, entries in sorted(offsets.items(), key=lambda item: item[0].value)
            if entries
        },
    }


def _profile_grid(
    defense: Mapping[str, Mapping[str, Mapping[str, str]]],
) -> dict[Defense, dict[int, dict[Play, str]]]:
    if not isinstance(defense, Mapping):
        raise TypeError("profile defense must be a mapping")
    if set(defense) != {formation.value for formation in Defense}:
        raise ValueError("profile defense must contain exactly formations A-F")
    grid: dict[Defense, dict[int, dict[Play, str]]] = {}
    for formation in Defense:
        rows = defense.get(formation.value)
        if not isinstance(rows, Mapping):
            raise ValueError(f"profile defense is missing formation {formation.value}")
        if set(rows) != {str(row) for row in range(1, 6)}:
            raise ValueError(f"profile defense {formation.value} must contain exactly rows 1-5")
        formation_rows: dict[int, dict[Play, str]] = {}
        for row in range(1, 6):
            tokens = rows.get(str(row))
            if not isinstance(tokens, Mapping):
                raise ValueError(f"profile defense is missing {formation.value}-{row}")
            if set(tokens) != {str(play.value) for play in Play}:
                raise ValueError(
                    f"profile defense {formation.value}-{row} must contain exactly plays 1-9"
                )
            formation_rows[row] = {}
            for play in Play:
                token = tokens.get(str(play.value))
                if not isinstance(token, str):
                    raise ValueError(
                        f"profile defense is missing {formation.value}-{row}/{play.value}"
                    )
                formation_rows[row][play] = token
        grid[formation] = formation_rows
    return grid


def _grid_to_profile(
    grid: Mapping[Defense, Mapping[int, Mapping[Play, str]]],
) -> dict[str, dict[str, dict[str, str]]]:
    return {
        formation.value: {
            str(row): {str(play.value): tokens[play] for play in Play}
            for row, tokens in rows.items()
        }
        for formation, rows in grid.items()
    }


def _numeric_token(token: str) -> int | None:
    stripped = token.strip()
    if not stripped:
        return None
    digits = stripped[1:] if stripped[0] in "+-" else stripped
    if not digits.isdigit():
        return None
    try:
        return int(stripped)
    except ValueError:
        return None


def _is_special(token: str) -> bool:
    return bool(token.strip()) and _numeric_token(token) is None


def _expected_pass_yardage(defense: Mapping[str, Mapping[str, Mapping[str, str]]]) -> float:
    weights = defensive_weights()
    total = 0.0
    mass = 0.0
    for formation in Defense:
        rows = defense.get(formation.value)
        if not isinstance(rows, Mapping):
            continue
        for row in range(1, 6):
            tokens = rows.get(str(row))
            if not isinstance(tokens, Mapping):
                continue
            weight = weights[row] / 36.0
            for play in Play:
                if play.value < 6:
                    continue
                token = tokens.get(str(play.value))
                total += weight * (_numeric_token(token) or 0 if isinstance(token, str) else 0)
                mass += weight
    return total / mass if mass else 0.0


def _pass_strength(
    defense: Mapping[str, Mapping[str, Mapping[str, str]]],
    cohort: Mapping[str, Mapping[str, Mapping[str, str]]],
) -> float:
    if not isinstance(cohort, Mapping) or not cohort:
        return 0.0
    means = [
        _expected_pass_yardage(team_defense)
        for _name, team_defense in sorted(cohort.items())
        if isinstance(team_defense, Mapping)
    ]
    if len(means) < 2:
        return 0.0
    deviation = statistics.pstdev(means)
    if deviation <= 0.0:
        return 0.0
    return (statistics.fmean(means) - _expected_pass_yardage(defense)) / deviation


def _apply_response_tiers(
    grid: dict[Defense, dict[int, dict[Play, str]]],
    *,
    original: Mapping[Defense, Mapping[int, Mapping[Play, str]]],
    season: int,
    team_name: str,
    cohort: Mapping[str, Mapping[str, Mapping[str, str]]],
    tiers: Sequence[_DefenseResponseTier],
    offsets: Mapping[Play, float],
    jitter: float,
    floor: int,
    ceiling: int,
) -> tuple[float, tuple[int, ...], int]:
    original_profile = _grid_to_profile(original)
    strength = _pass_strength(original_profile, cohort)
    tier = _select_response_tier(strength, tiers)
    if tier is None:
        return strength, (), 0
    bands = {band.row: (band.floor, band.ceiling) for band in tier.value_bands}
    cells = 0
    for row in tier.rows:
        band_floor, band_ceiling = bands[row]
        band_mean = (band_floor + band_ceiling) / 2.0
        for formation in Defense:
            for play in Play:
                if play.value < 6 or _is_special(grid[formation][row][play]):
                    continue
                deviation = Random(
                    _seed(
                        season,
                        team_name,
                        f"profile-defense:response:{formation.value}:{play.value}:{row}",
                    )
                ).uniform(-jitter, jitter)
                value = _round_signed(band_mean + offsets.get(play, 0.0) + deviation)
                value = _clamp(value, float(floor), float(ceiling))
                grid[formation][row][play] = f"({int(value)})"
                cells += 1
    return strength, tier.rows, cells


def _apply_formation_offsets(
    grid: dict[Defense, dict[int, dict[Play, str]]],
    *,
    offsets: Mapping[Defense, Mapping[Play, float]],
    row_value_limit: int,
) -> None:
    for formation, entries in offsets.items():
        for play, offset in entries.items():
            if offset == 0.0:
                continue
            for row in range(1, 6):
                token = grid[formation][row][play]
                value = _numeric_token(token)
                if value is None:
                    continue
                adjusted = _clamp(
                    _round_signed(value + offset),
                    -float(row_value_limit),
                    float(row_value_limit),
                )
                grid[formation][row][play] = "" if adjusted == 0 else str(int(adjusted))


def _apply_spread(
    grid: dict[Defense, dict[int, dict[Play, str]]],
    *,
    season: int,
    team_name: str,
    column_spread: float,
    column_spread_clip: float,
    row_spread: float,
    row_big_play_spread: float,
    row_value_limit: int,
) -> dict[str, Any]:
    column_offsets: dict[tuple[Defense, Play], float] = {}
    if column_spread > 0.0:
        for family, plays in (
            ("rush", tuple(play for play in Play if play.value <= 5)),
            ("pass", tuple(play for play in Play if play.value >= 6)),
        ):
            rng = Random(_seed(season, team_name, f"profile-defense:columns:{family}"))
            raw = {
                (formation, play): _clamp(
                    rng.gauss(0.0, column_spread),
                    -column_spread_clip,
                    column_spread_clip,
                )
                for formation in Defense
                for play in plays
            }
            mean = statistics.fmean(raw.values())
            column_offsets.update({key: value - mean for key, value in raw.items()})

    weights = defensive_weights()
    if column_spread > 0.0 or row_spread > 0.0 or row_big_play_spread > 0.0:
        for formation in Defense:
            for play in Play:
                tokens = grid[formation]
                numeric_rows = [
                    row for row in range(1, 6) if _numeric_token(tokens[row][play]) is not None
                ]
                if not numeric_rows:
                    continue
                rng = Random(
                    _seed(
                        season,
                        team_name,
                        f"profile-defense:rows:{formation.value}:{play.value}",
                    )
                )
                deviations = {
                    row: rng.gauss(0.0, row_big_play_spread if row >= 4 else row_spread)
                    for row in range(1, 6)
                }
                weight_sum = sum(weights[row] for row in numeric_rows)
                weighted_deviation = (
                    sum(weights[row] * deviations[row] for row in numeric_rows) / weight_sum
                )
                offset = column_offsets.get((formation, play), 0.0)
                for row in numeric_rows:
                    original_value = _numeric_token(tokens[row][play])
                    assert original_value is not None
                    value = _clamp(
                        _round_signed(
                            original_value + offset + deviations[row] - weighted_deviation
                        ),
                        -float(row_value_limit),
                        float(row_value_limit),
                    )
                    tokens[row][play] = "" if value == 0 else str(int(value))

    values = list(column_offsets.values())
    return {
        "column_spread": round(column_spread, 4),
        "column_min": round(min(values), 3) if values else 0.0,
        "column_max": round(max(values), 3) if values else 0.0,
        "row_spread": round(row_spread, 4),
        "row_big_play_spread": round(row_big_play_spread, 4),
        "row_value_limit": row_value_limit,
    }


def _apply_stop_floor(
    grid: dict[Defense, dict[int, dict[Play, str]]],
    *,
    season: int,
    team_name: str,
    run_loss_token: str,
) -> dict[str, int]:
    injected = {"cells": 0, "pass": 0, "run": 0}
    for formation in Defense:
        for play in Play:
            if any(_is_defensive_stop(grid[formation][row][play]) for row in range(1, 6)):
                continue
            alternate = (
                _seed(
                    season,
                    team_name,
                    f"profile-defense:stop-floor:{formation.value}:{play.value}",
                )
                % 2
                == 0
            )
            order = (5, 4, 3, 2, 1) if alternate else (4, 5, 3, 2, 1)
            row = next(
                (
                    candidate
                    for candidate in order
                    if not _is_special(grid[formation][candidate][play])
                ),
                None,
            )
            if row is None:
                raise ValueError(
                    "profile defense stop floor has no available row for "
                    f"{formation.value} {play.name}: every row is a protected special"
                )
            if play.value >= 6:
                grid[formation][row][play] = "BLACK"
                injected["pass"] += 1
            else:
                grid[formation][row][play] = run_loss_token
                injected["run"] += 1
            injected["cells"] += 1
    return injected
