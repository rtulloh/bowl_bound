"""Deterministic aggregate-only chart tokens for the pre-PBP pipeline.

The model maps public team aggregates into Bowl Bound chart tokens without using
season-specific branches. All tunable values are named priors and policy knobs
supplied by a source pack; ``DEFAULT_PRIORS`` and ``DEFAULT_POLICY`` document
the fallbacks used when a pack omits a key.
"""

from __future__ import annotations

import copy
import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from random import Random
from statistics import NormalDist
from typing import Any

from bowl_bound.models import Defense, Play

from .generate import defensive_weights, nearest_mass_rows, offensive_weights

DEFAULT_PRIORS: dict[str, Any] = {
    "offense": {
        "rush_yards_per_attempt": 4.0,
        "pass_yards_per_completion": 12.5,
        "completion_rate": 0.52,
        "interception_rate": 0.035,
        "sack_rate": 0.06,
        "scramble_rate": 0.006,
        "fumble_rate": 0.012,
        "penalty_rate": 0.024,
        "pass_interference_rate": 0.008,
        "breakaway_rate": 0.002,
        "rush_touchdown_rate": 0.04,
        "pass_touchdown_rate": 0.04,
        "touchdown_cell_scale": 0.1,
        "minimum_incomplete_rate": 0.05,
        "points_for_pg_reference": 21.0,
        "points_for_pg_touchdown_scale": 0.015,
        "rush_yards_spread": 3.6,
        "pass_yards_spread": 7.5,
        "rush_yards_floor": -8,
        "rush_yards_ceiling": 40,
        "pass_yards_floor": -6,
        "pass_yards_ceiling": 60,
        "option_sop_rate": 0.015,
        "option_blp_rate": 0.015,
        "rush_play_scales": {"1": 1.05, "2": 0.95, "3": 0.85, "4": 1.0, "5": 0.9},
        "pass_play_scales": {"6": 0.7, "7": 0.95, "8": 1.05, "9": 1.2},
    },
    "defense": {
        "rush_yards_per_attempt_allowed": 4.0,
        "pass_yards_per_attempt_allowed": 6.5,
        "completion_rate_allowed": 0.52,
        "interception_rate": 0.035,
        "sack_rate": 0.05,
        "scramble_rate": 0.006,
        "breakaway_rate": 0.006,
        "fumble_rate": 0.008,
        "touchdown_rate": 0.006,
        "yards_scale": 0.6,
        "points_against_pg_reference": 21.0,
        "points_against_yards_scale": 0.08,
        "srs_reference": 0.0,
        "srs_yards_scale": 0.02,
        "max_adjustment": 4,
        "row_jitter": 0.45,
        "pass_touchdown_rate_reference": 0.04,
        "rush_touchdown_rate_reference": 0.04,
        "pass_style_weights": {
            "pass_yards": 0.45,
            "completion": 0.20,
            "touchdown": 0.20,
            "interception": 0.15,
        },
        "run_style_weights": {
            "rush_yards": 0.70,
            "touchdown": 0.30,
        },
        "expression": {
            "column_spread": 1.6,
            "column_spread_clip": 3.4,
            "column_adjustment_limit": 6.0,
            "row_spread": 0.85,
            "row_big_play_spread": 1.9,
            "row_value_limit": 8,
            "black_base": 3,
            "black_scale": 35.0,
            "response_tiers": (
                {
                    "max_pass_strength": -0.25,
                    "inclusive": True,
                    "rows": (4, 5),
                    "value_bands": (
                        {"row": 4, "floor": 6, "ceiling": 12},
                        {"row": 5, "floor": 16, "ceiling": 22},
                    ),
                },
                {
                    "max_pass_strength": -0.14,
                    "inclusive": True,
                    "rows": (4,),
                    "value_bands": ({"row": 4, "floor": 6, "ceiling": 12},),
                },
                {
                    "max_pass_strength": -0.10,
                    "inclusive": False,
                    "rows": (5,),
                    "value_bands": ({"row": 5, "floor": 6, "ceiling": 12},),
                },
            ),
            "response_column_offsets": (
                {"play": 6, "offset": -1.5},
                {"play": 7, "offset": -0.5},
                {"play": 8, "offset": 0.5},
                {"play": 9, "offset": 1.5},
            ),
            "response_completion_yards_reference": 14.0,
            "response_completion_yards_scale": 1.0,
            "response_jitter": 0.75,
            "response_floor": 4,
            "response_ceiling": 28,
            "interception_scale": 4.0,
            "qt_base": 2,
            "qt_scale": 2.0,
            "qr_base": 1,
            "pass_breakaway_base": 1,
            "pass_breakaway_scale": 6.0,
            "run_breakaway_base": 1,
            "run_breakaway_scale": 10.0,
            "fumble_base": 1,
            "fumble_scale": 3.0,
            "run_touchdown_scale": 5.0,
            "run_loss_threshold": 0.15,
            "run_loss_scale": 8.0,
            "overall_srs_scale": 20.0,
        },
        "formation_family_offsets": {
            "A": {"rush": 0.0, "pass": 0.8},
            "B": {"rush": -0.8, "pass": 0.0},
            "C": {"rush": 0.8, "pass": -0.8},
            "D": {"rush": 0.2, "pass": -0.8},
            "E": {"rush": -0.4, "pass": 0.4},
            "F": {"rush": 0.2, "pass": 0.4},
        },
    },
    "recovery": {
        "probability": 0.45,
        "last_row": None,
    },
}

DEFAULT_POLICY: dict[str, Any] = {
    "minimum_numeric_rows_per_play": 3,
    "maximum_special_probability": 0.8,
    "offense_penalty_tokens": ("OFF 5", "DEF 5"),
    "pass_interference_token": "PI 12",
    "defense_pass_special_types": ("BLACK", "INT 0", "QT", "QR", "(B)"),
    "defense_run_special_types": ("(B)", "F", "(TD)"),
    "defense_special_rows": (5, 4),
    "defense_pass_spill_rows": (3, 2, 1),
    "defense_coverage_response": True,
    "defense_run_loss_response": True,
    "defense_run_loss_tokens": ("(-1)", "(-2)"),
    "defense_required_stop_per_play": False,
}


@dataclass(frozen=True)
class AggregateChartTokens:
    offense: Mapping[Play, Mapping[int, str]]
    defense: Mapping[Defense, Mapping[int, Mapping[Play, str]]]
    recovery_range: range
    defense_style: DefenseStyle | None = None
    defense_expression: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class DefenseStyle:
    """Continuous defensive identity derived from aggregate rates.

    Scores are normalized against named priors so they remain comparable across
    cohorts. Positive values mean stronger defense. ``archetype`` is a reporting
    label; chart expression uses the continuous scores.
    """

    pass_strength: float
    run_strength: float
    takeaway_strength: float
    overall_strength: float
    archetype: str
    pass_yards_allowed: float
    rush_yards_allowed: float
    completion_allowed: float
    interception_rate: float
    pass_touchdown_rate: float
    rush_touchdown_rate: float


@dataclass(frozen=True)
class _DefenseRates:
    rush_allowed: float
    pass_allowed: float
    completion_allowed: float
    interception_rate: float
    pass_touchdown_rate: float
    rush_touchdown_rate: float
    points_against: float | None
    srs: float | None


@dataclass(frozen=True)
class _DefenseResponseBand:
    row: int
    floor: int
    ceiling: int


@dataclass(frozen=True)
class _DefenseResponseTier:
    max_pass_strength: float
    inclusive: bool
    rows: tuple[int, ...]
    value_bands: tuple[_DefenseResponseBand, ...]


def build_aggregate_tokens(
    *,
    season: int,
    team_name: str,
    aggregate: Mapping[str, Any],
    priors: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> AggregateChartTokens:
    """Build deterministic offense, defense and recovery tokens from aggregates.

    ``priors`` and ``policy`` may be empty mappings. Nested pack sections are
    merged over the documented defaults, so partial overrides retain fallbacks.
    No run-first or play-mix requirement is imposed; callers decide whether a
    cohort passes an era-shape audit.
    """
    if type(season) is not int or season < 1:
        raise ValueError("season must be a positive integer")
    if not isinstance(team_name, str) or not team_name.strip():
        raise ValueError("team_name must be a nonempty string")
    if not isinstance(aggregate, Mapping):
        raise TypeError("aggregate must be a mapping")
    merged_priors = _merge_parameters(
        DEFAULT_PRIORS, {} if priors is None else priors, label="priors"
    )
    merged_policy = _merge_parameters(
        DEFAULT_POLICY, {} if policy is None else policy, label="policy"
    )
    offense = _build_offense(
        season=season,
        team_name=team_name,
        aggregate=aggregate,
        priors=merged_priors,
        policy=merged_policy,
    )
    defense, defense_style, defense_expression = _build_defense(
        season=season,
        team_name=team_name,
        aggregate=aggregate,
        priors=merged_priors,
        policy=merged_policy,
    )
    return AggregateChartTokens(
        offense=offense,
        defense=defense,
        recovery_range=_build_recovery_range(merged_priors),
        defense_style=defense_style,
        defense_expression=defense_expression,
    )


def derive_defense_style(
    *,
    aggregate: Mapping[str, Any],
    priors: Mapping[str, Any] | None = None,
) -> DefenseStyle:
    """Derive continuous pass, run, takeaway and overall defensive strength."""
    if not isinstance(aggregate, Mapping):
        raise TypeError("aggregate must be a mapping")
    merged_priors = _merge_parameters(
        DEFAULT_PRIORS, {} if priors is None else priors, label="priors"
    )
    defense_parameters = _section(merged_priors, "defense")
    return _style_from_rates(
        _extract_defense_rates(aggregate, defense_parameters), defense_parameters
    )


def _extract_defense_rates(
    aggregate: Mapping[str, Any], defense_parameters: Mapping[str, Any]
) -> _DefenseRates:
    defense_stats = _optional_mapping(aggregate, "defense", "aggregate.defense")
    totals = _optional_mapping(aggregate, "totals", "aggregate.totals")
    standings = _optional_mapping(aggregate, "standings", "aggregate.standings")
    rush_reference = _number_in(
        defense_parameters["rush_yards_per_attempt_allowed"],
        "defense.rush_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    pass_reference = _number_in(
        defense_parameters["pass_yards_per_attempt_allowed"],
        "defense.pass_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    completion_reference = _number_in(
        defense_parameters["completion_rate_allowed"],
        "defense.completion_rate_allowed",
        0.0,
        1.0,
    )
    interception_reference = _number_in(
        defense_parameters["interception_rate"], "defense.interception_rate", 0.0, 1.0
    )
    pass_touchdown_reference = _number_in(
        defense_parameters["pass_touchdown_rate_reference"],
        "defense.pass_touchdown_rate_reference",
        0.0,
        0.5,
    )
    rush_touchdown_reference = _number_in(
        defense_parameters["rush_touchdown_rate_reference"],
        "defense.rush_touchdown_rate_reference",
        0.0,
        0.5,
    )
    games_value = _aggregate_number(defense_stats, "g")
    games = games_value if games_value is not None and games_value > 0 else 1.0
    opp_rush_att = _aggregate_number(defense_stats, "opp_rush_att")
    opp_rush_yds = _aggregate_number(defense_stats, "opp_rush_yds")
    opp_pass_att = _aggregate_number(defense_stats, "opp_pass_att")
    opp_pass_yds = _aggregate_number(defense_stats, "opp_pass_yds")
    opp_pass_cmp = _aggregate_number(defense_stats, "opp_pass_cmp")
    opp_pass_td = _aggregate_number(defense_stats, "opp_pass_td")
    opp_rush_td = _aggregate_number(defense_stats, "opp_rush_td")
    defensive_interceptions = _aggregate_number(totals, "def_int")

    rush_allowed = _clamp(_safe_ratio(opp_rush_yds, opp_rush_att, rush_reference), 0.0, 50.0)
    pass_allowed = _clamp(_safe_ratio(opp_pass_yds, opp_pass_att, pass_reference), 0.0, 50.0)
    completion_allowed = _clamp(
        _safe_ratio(opp_pass_cmp, opp_pass_att, completion_reference), 0.0, 1.0
    )
    if (
        defensive_interceptions is not None
        and opp_pass_att is not None
        and opp_pass_att > 0
        and games > 0
    ):
        interception_rate = defensive_interceptions / (opp_pass_att * games)
    else:
        interception_rate = interception_reference
    interception_rate = _clamp(interception_rate, 0.0, 1.0)
    pass_touchdown_rate = _clamp(
        _safe_ratio(opp_pass_td, opp_pass_att, pass_touchdown_reference), 0.0, 0.5
    )
    rush_touchdown_rate = _clamp(
        _safe_ratio(opp_rush_td, opp_rush_att, rush_touchdown_reference), 0.0, 0.5
    )
    return _DefenseRates(
        rush_allowed=rush_allowed,
        pass_allowed=pass_allowed,
        completion_allowed=completion_allowed,
        interception_rate=interception_rate,
        pass_touchdown_rate=pass_touchdown_rate,
        rush_touchdown_rate=rush_touchdown_rate,
        points_against=_aggregate_number(standings, "points_against_pg"),
        srs=_aggregate_number(standings, "srs"),
    )


def _style_from_rates(rates: _DefenseRates, defense_parameters: Mapping[str, Any]) -> DefenseStyle:
    rush_reference = _number_in(
        defense_parameters["rush_yards_per_attempt_allowed"],
        "defense.rush_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    pass_reference = _number_in(
        defense_parameters["pass_yards_per_attempt_allowed"],
        "defense.pass_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    completion_reference = _number_in(
        defense_parameters["completion_rate_allowed"],
        "defense.completion_rate_allowed",
        0.0,
        1.0,
    )
    interception_reference = _number_in(
        defense_parameters["interception_rate"], "defense.interception_rate", 0.0, 1.0
    )
    pass_touchdown_reference = _number_in(
        defense_parameters["pass_touchdown_rate_reference"],
        "defense.pass_touchdown_rate_reference",
        0.0,
        0.5,
    )
    rush_touchdown_reference = _number_in(
        defense_parameters["rush_touchdown_rate_reference"],
        "defense.rush_touchdown_rate_reference",
        0.0,
        0.5,
    )
    points_reference = _number_in(
        defense_parameters["points_against_pg_reference"],
        "defense.points_against_pg_reference",
        0.001,
        200.0,
    )
    srs_reference = _number_in(
        defense_parameters["srs_reference"], "defense.srs_reference", -100.0, 100.0
    )
    expression = _section(defense_parameters, "expression")
    srs_scale = _number_in(
        expression["overall_srs_scale"], "defense.expression.overall_srs_scale", 0.001, 1000.0
    )
    pass_strength = _weighted_style_score(
        {
            "pass_yards": _relative_gap(rates.pass_allowed, pass_reference, higher_is_better=False),
            "completion": _relative_gap(
                rates.completion_allowed, completion_reference, higher_is_better=False
            ),
            "touchdown": _relative_gap(
                rates.pass_touchdown_rate, pass_touchdown_reference, higher_is_better=False
            ),
            "interception": _relative_gap(
                rates.interception_rate, interception_reference, higher_is_better=True
            ),
        },
        defense_parameters["pass_style_weights"],
        "defense.pass_style_weights",
    )
    run_strength = _weighted_style_score(
        {
            "rush_yards": _relative_gap(rates.rush_allowed, rush_reference, higher_is_better=False),
            "touchdown": _relative_gap(
                rates.rush_touchdown_rate, rush_touchdown_reference, higher_is_better=False
            ),
        },
        defense_parameters["run_style_weights"],
        "defense.run_style_weights",
    )
    takeaway_strength = _relative_gap(
        rates.interception_rate, interception_reference, higher_is_better=True
    )
    overall_parts: list[float] = []
    if rates.points_against is not None:
        overall_parts.append((points_reference - rates.points_against) / points_reference)
    if rates.srs is not None:
        overall_parts.append((rates.srs - srs_reference) / srs_scale)
    overall_strength = sum(overall_parts) / len(overall_parts) if overall_parts else 0.0
    return DefenseStyle(
        pass_strength=pass_strength,
        run_strength=run_strength,
        takeaway_strength=takeaway_strength,
        overall_strength=overall_strength,
        archetype=_defense_archetype(
            pass_strength, run_strength, takeaway_strength, overall_strength
        ),
        pass_yards_allowed=rates.pass_allowed,
        rush_yards_allowed=rates.rush_allowed,
        completion_allowed=rates.completion_allowed,
        interception_rate=rates.interception_rate,
        pass_touchdown_rate=rates.pass_touchdown_rate,
        rush_touchdown_rate=rates.rush_touchdown_rate,
    )


def _relative_gap(actual: float, reference: float, *, higher_is_better: bool) -> float:
    if reference <= 0:
        return 0.0
    if higher_is_better:
        return (actual - reference) / reference
    return (reference - actual) / reference


def _weighted_style_score(components: Mapping[str, float], weights: Any, label: str) -> float:
    if not isinstance(weights, Mapping):
        raise TypeError(f"{label} must be a mapping")
    total_weight = 0.0
    total = 0.0
    for name, component in components.items():
        if name not in weights:
            raise ValueError(f"{label} is missing {name}")
        weight = _number_in(weights[name], f"{label}.{name}", 0.0, 10.0)
        total += weight * component
        total_weight += weight
    if total_weight <= 0:
        raise ValueError(f"{label} weights must have positive sum")
    return total / total_weight


def _defense_archetype(
    pass_strength: float,
    run_strength: float,
    takeaway_strength: float,
    overall_strength: float,
) -> str:
    if overall_strength <= -0.2 and pass_strength <= -0.1 and run_strength <= 0.0:
        return "leaky"
    if pass_strength <= -0.12 and run_strength >= 0.10:
        return "pass_liability"
    if run_strength <= -0.12 and pass_strength >= 0.10:
        return "run_liability"
    if pass_strength >= 0.25 and run_strength >= 0.25:
        return "opportunistic" if takeaway_strength >= 0.5 else "stout"
    if pass_strength >= 0.20 and pass_strength >= run_strength:
        return "coverage"
    if run_strength >= 0.20:
        return "run_stuffing"
    if takeaway_strength >= 0.5:
        return "takeaway"
    return "balanced"


def _build_offense(
    *,
    season: int,
    team_name: str,
    aggregate: Mapping[str, Any],
    priors: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[Play, dict[int, str]]:
    offense_parameters = _section(priors, "offense")
    offense_stats = _optional_mapping(aggregate, "offense", "aggregate.offense")
    totals = _optional_mapping(aggregate, "totals", "aggregate.totals")
    standings = _optional_mapping(aggregate, "standings", "aggregate.standings")

    games_value = _aggregate_number(offense_stats, "g")
    games = games_value if games_value is not None and games_value > 0 else 1.0
    rush_att = _aggregate_number(offense_stats, "rush_att")
    rush_yds = _aggregate_number(offense_stats, "rush_yds")
    pass_att = _aggregate_number(offense_stats, "pass_att")
    pass_cmp = _aggregate_number(offense_stats, "pass_cmp")
    pass_yds = _aggregate_number(offense_stats, "pass_yds")
    pass_td = _aggregate_number(offense_stats, "pass_td")
    rush_td = _aggregate_number(offense_stats, "rush_td")
    pass_int = _aggregate_number(totals, "pass_int")

    rush_floor = _integer(offense_parameters["rush_yards_floor"], "offense.rush_yards_floor")
    rush_ceiling = _integer(offense_parameters["rush_yards_ceiling"], "offense.rush_yards_ceiling")
    pass_floor = _integer(offense_parameters["pass_yards_floor"], "offense.pass_yards_floor")
    pass_ceiling = _integer(offense_parameters["pass_yards_ceiling"], "offense.pass_yards_ceiling")
    if rush_floor >= rush_ceiling or pass_floor >= pass_ceiling:
        raise ValueError("offense yardage floors must be below ceilings")

    rush_ypa_prior = _number_in(
        offense_parameters["rush_yards_per_attempt"],
        "offense.rush_yards_per_attempt",
        0.0,
        50.0,
    )
    pass_ypc_prior = _number_in(
        offense_parameters["pass_yards_per_completion"],
        "offense.pass_yards_per_completion",
        0.0,
        100.0,
    )
    completion_prior = _number_in(
        offense_parameters["completion_rate"], "offense.completion_rate", 0.0, 1.0
    )
    minimum_incomplete = _number_in(
        offense_parameters["minimum_incomplete_rate"],
        "offense.minimum_incomplete_rate",
        0.0,
        1.0,
    )

    rush_ypa = _clamp(_safe_ratio(rush_yds, rush_att, rush_ypa_prior), 0.0, float(rush_ceiling))
    completion = _safe_ratio(pass_cmp, pass_att, completion_prior)
    completion = _clamp(completion, 0.0, 1.0 - minimum_incomplete)
    pass_ypc = _safe_ratio(pass_yds, pass_cmp, pass_ypc_prior)
    if (
        (pass_cmp is None or pass_cmp == 0)
        and pass_yds is not None
        and pass_att is not None
        and pass_att > 0
        and completion > 0
    ):
        pass_ypc = (pass_yds / pass_att) / completion
    pass_ypc = _clamp(pass_ypc, 0.0, float(pass_ceiling))

    interception_prior = _number_in(
        offense_parameters["interception_rate"], "offense.interception_rate", 0.0, 1.0
    )
    if pass_int is not None and pass_att is not None and pass_att > 0 and games > 0:
        interception_rate = pass_int / (pass_att * games)
    else:
        interception_rate = interception_prior
    interception_rate = _clamp(interception_rate, 0.0, 1.0)

    rush_td_prior = _number_in(
        offense_parameters["rush_touchdown_rate"], "offense.rush_touchdown_rate", 0.0, 1.0
    )
    pass_td_prior = _number_in(
        offense_parameters["pass_touchdown_rate"], "offense.pass_touchdown_rate", 0.0, 1.0
    )
    rush_td_rate = _safe_ratio(rush_td, rush_att, rush_td_prior)
    pass_td_rate = _safe_ratio(pass_td, pass_att, pass_td_prior)
    touchdown_scale = _number_in(
        offense_parameters["touchdown_cell_scale"], "offense.touchdown_cell_scale", 0.0, 1.0
    )
    points_reference = _number_in(
        offense_parameters["points_for_pg_reference"],
        "offense.points_for_pg_reference",
        0.001,
        200.0,
    )
    points_sensitivity = _number_in(
        offense_parameters["points_for_pg_touchdown_scale"],
        "offense.points_for_pg_touchdown_scale",
        -1.0,
        1.0,
    )
    points_for = _aggregate_number(standings, "points_for_pg")
    points_factor = (
        _clamp(1.0 + (points_for - points_reference) * points_sensitivity, 0.5, 1.5)
        if points_for is not None
        else 1.0
    )
    rush_td_cells = _clamp(rush_td_rate * touchdown_scale * points_factor, 0.0, 0.5)
    pass_td_cells = _clamp(pass_td_rate * touchdown_scale * points_factor, 0.0, 0.5)

    penalty_tokens = _token_sequence(
        policy["offense_penalty_tokens"], "policy.offense_penalty_tokens"
    )
    penalty_rate = _number_in(offense_parameters["penalty_rate"], "offense.penalty_rate", 0.0, 1.0)
    penalty_rate_per_token = penalty_rate / len(penalty_tokens)
    pass_interference_token = _nonempty_string(
        policy["pass_interference_token"], "policy.pass_interference_token"
    )
    pass_interference_rate = _number_in(
        offense_parameters["pass_interference_rate"],
        "offense.pass_interference_rate",
        0.0,
        1.0,
    )
    fumble_rate = _number_in(offense_parameters["fumble_rate"], "offense.fumble_rate", 0.0, 1.0)
    sack_rate = _number_in(offense_parameters["sack_rate"], "offense.sack_rate", 0.0, 1.0)
    scramble_rate = _number_in(
        offense_parameters["scramble_rate"], "offense.scramble_rate", 0.0, 1.0
    )
    breakaway_rate = _number_in(
        offense_parameters["breakaway_rate"], "offense.breakaway_rate", 0.0, 1.0
    )
    option_sop_rate = _number_in(
        offense_parameters["option_sop_rate"], "offense.option_sop_rate", 0.0, 1.0
    )
    option_blp_rate = _number_in(
        offense_parameters["option_blp_rate"], "offense.option_blp_rate", 0.0, 1.0
    )

    rush_spread = _number_in(
        offense_parameters["rush_yards_spread"], "offense.rush_yards_spread", 0.0, 100.0
    )
    pass_spread = _number_in(
        offense_parameters["pass_yards_spread"], "offense.pass_yards_spread", 0.0, 100.0
    )
    minimum_numeric_rows = _integer_in(
        policy["minimum_numeric_rows_per_play"],
        "policy.minimum_numeric_rows_per_play",
        2,
        20,
    )
    maximum_special_probability = _number_in(
        policy["maximum_special_probability"],
        "policy.maximum_special_probability",
        0.0,
        1.0,
    )

    offensive_weight_map = offensive_weights()
    feature_rate = min(offensive_weight_map.values()) / sum(offensive_weight_map.values())
    minimum_numeric_fraction = minimum_numeric_rows / len(offensive_weight_map)
    rush_play_scales = _normalized_play_scales(
        offense_parameters["rush_play_scales"],
        tuple(play for play in Play if play.value <= 5),
        label="offense.rush_play_scales",
    )
    pass_play_scales = _normalized_play_scales(
        offense_parameters["pass_play_scales"],
        tuple(play for play in Play if play.value >= 6),
        label="offense.pass_play_scales",
    )

    output: dict[Play, dict[int, str]] = {}
    for play in Play:
        is_rush = play.value <= 5
        specials: dict[str, float] = {}

        if penalty_rate_per_token > 0:
            for token in penalty_tokens:
                specials[token] = specials.get(token, 0.0) + penalty_rate_per_token
        if play is Play.ONE and not any(token in specials for token in penalty_tokens):
            specials[penalty_tokens[0]] = feature_rate

        fumble = max(fumble_rate, feature_rate) if play is Play.ONE else fumble_rate
        if fumble > 0:
            specials["F"] = specials.get("F", 0.0) + fumble

        touchdown = rush_td_cells if is_rush else pass_td_cells
        if play is Play.NINE:
            touchdown = max(touchdown, feature_rate)
        if touchdown > 0:
            specials["TD"] = specials.get("TD", 0.0) + touchdown

        if is_rush and breakaway_rate > 0:
            specials["B"] = specials.get("B", 0.0) + breakaway_rate

        if not is_rush:
            interceptions = (
                max(interception_rate, feature_rate) if play is Play.NINE else interception_rate
            )
            if interceptions > 0:
                specials["INT 0"] = specials.get("INT 0", 0.0) + interceptions
            if sack_rate > 0:
                specials["QT"] = specials.get("QT", 0.0) + sack_rate
            if play in {Play.SEVEN, Play.EIGHT, Play.NINE}:
                scrambles = max(scramble_rate, feature_rate) if play is Play.NINE else scramble_rate
                if scrambles > 0:
                    specials["QR"] = specials.get("QR", 0.0) + scrambles
            if pass_interference_rate > 0:
                specials[pass_interference_token] = (
                    specials.get(pass_interference_token, 0.0) + pass_interference_rate
                )

        if play is Play.FIVE:
            specials["SOP"] = specials.get("SOP", 0.0) + max(option_sop_rate, feature_rate)
            specials["BLP"] = specials.get("BLP", 0.0) + max(option_blp_rate, feature_rate)

        explicit_total = sum(specials.values())
        if explicit_total > maximum_special_probability:
            scale = maximum_special_probability / explicit_total
            specials = {token: rate * scale for token, rate in specials.items()}
            explicit_total = maximum_special_probability

        if not is_rush:
            touchdown_cells = specials.get("TD", 0.0)
            desired_numeric = max(0.0, completion - touchdown_cells)
            numeric_room = max(
                minimum_numeric_fraction,
                1.0 - explicit_total - minimum_incomplete,
            )
            desired_numeric = min(desired_numeric, numeric_room)
            if explicit_total + desired_numeric + minimum_incomplete > 1.0:
                desired_numeric = max(
                    minimum_numeric_fraction,
                    1.0 - explicit_total - minimum_incomplete,
                )
            incomplete_rate = max(0.0, 1.0 - explicit_total - desired_numeric)
            if incomplete_rate > 0:
                specials["BLACK"] = specials.get("BLACK", 0.0) + incomplete_rate

        if is_rush:
            base_mean = rush_ypa
            scale = rush_play_scales[play]
            spread = rush_spread * _clamp(scale, 0.5, 1.5)
            floor, ceiling = rush_floor, rush_ceiling
        else:
            base_mean = pass_ypc
            scale = pass_play_scales[play]
            spread = pass_spread * _clamp(scale, 0.5, 1.5)
            floor, ceiling = pass_floor, pass_ceiling
        mean = _clamp(base_mean * scale, float(floor), float(ceiling))

        output[play] = _allocate_offense_column(
            special_rates=specials,
            mean=mean,
            spread=spread,
            floor=floor,
            ceiling=ceiling,
            minimum_numeric_rows=minimum_numeric_rows,
            seed=_seed(season, team_name, f"offense:{play.value}"),
        )

    _require_offense_features(output)
    return output


def _build_defense(
    *,
    season: int,
    team_name: str,
    aggregate: Mapping[str, Any],
    priors: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> tuple[
    dict[Defense, dict[int, dict[Play, str]]],
    DefenseStyle,
    dict[str, Any],
]:
    defense_parameters = _section(priors, "defense")
    rates = _extract_defense_rates(aggregate, defense_parameters)
    expression = _section(defense_parameters, "expression")

    max_adjustment = _integer_in(
        defense_parameters["max_adjustment"], "defense.max_adjustment", 1, 12
    )
    rush_reference = _number_in(
        defense_parameters["rush_yards_per_attempt_allowed"],
        "defense.rush_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    pass_reference = _number_in(
        defense_parameters["pass_yards_per_attempt_allowed"],
        "defense.pass_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    yards_scale = _number_in(defense_parameters["yards_scale"], "defense.yards_scale", 0.0, 5.0)
    points_reference = _number_in(
        defense_parameters["points_against_pg_reference"],
        "defense.points_against_pg_reference",
        0.001,
        200.0,
    )
    points_scale = _number_in(
        defense_parameters["points_against_yards_scale"],
        "defense.points_against_yards_scale",
        -1.0,
        1.0,
    )
    srs_reference = _number_in(
        defense_parameters["srs_reference"], "defense.srs_reference", -100.0, 100.0
    )
    srs_scale = _number_in(
        defense_parameters["srs_yards_scale"], "defense.srs_yards_scale", -1.0, 1.0
    )
    row_jitter = _number_in(defense_parameters["row_jitter"], "defense.row_jitter", 0.0, 5.0)
    column_spread = _number_in(
        expression["column_spread"], "defense.expression.column_spread", 0.0, 10.0
    )
    column_spread_clip = _number_in(
        expression["column_spread_clip"],
        "defense.expression.column_spread_clip",
        0.0,
        20.0,
    )
    column_adjustment_limit = _number_in(
        expression["column_adjustment_limit"],
        "defense.expression.column_adjustment_limit",
        1.0,
        12.0,
    )
    row_spread = _number_in(expression["row_spread"], "defense.expression.row_spread", 0.0, 5.0)
    row_big_play_spread = _number_in(
        expression["row_big_play_spread"],
        "defense.expression.row_big_play_spread",
        0.0,
        8.0,
    )
    row_value_limit = _integer_in(
        expression["row_value_limit"], "defense.expression.row_value_limit", 1, 20
    )
    required_stop_per_play = _boolean(
        policy["defense_required_stop_per_play"],
        "policy.defense_required_stop_per_play",
    )
    run_loss_tokens = _token_sequence(
        policy["defense_run_loss_tokens"], "policy.defense_run_loss_tokens"
    )
    if required_stop_per_play and not _is_defensive_stop(run_loss_tokens[0]):
        raise ValueError(
            "policy.defense_run_loss_tokens[0] must be a defensive stop when "
            "policy.defense_required_stop_per_play is enabled"
        )
    overall_effect = 0.0
    if rates.points_against is not None:
        overall_effect += (rates.points_against - points_reference) * points_scale
    if rates.srs is not None:
        overall_effect += (srs_reference - rates.srs) * srs_scale
    rush_effect = _clamp(
        (rates.rush_allowed - rush_reference) * yards_scale + overall_effect,
        -max_adjustment,
        max_adjustment,
    )
    pass_effect = _clamp(
        (rates.pass_allowed - pass_reference) * yards_scale + overall_effect,
        -max_adjustment,
        max_adjustment,
    )

    style = _style_from_rates(rates, defense_parameters)
    formation_offsets = _formation_offsets(defense_parameters["formation_family_offsets"])
    overrides, expression_summary = _plan_defense_expression(
        season=season,
        team_name=team_name,
        defense_parameters=defense_parameters,
        policy=policy,
        style=style,
        rates=rates,
        formation_offsets=formation_offsets,
    )
    column_offsets = {
        family: _centered_column_offsets(
            season=season,
            team_name=team_name,
            formations=tuple(Defense),
            plays=tuple(play for play in Play if (play.value <= 5) == (family == "rush")),
            spread=column_spread,
            clip=column_spread_clip,
            label=f"defense:columns:{family}",
        )
        for family in ("rush", "pass")
    }
    shift_values = [offset for family in column_offsets.values() for offset in family.values()]
    expression_summary["spread"] = {
        "column_spread": column_spread,
        "column_min": round(min(shift_values), 3),
        "column_max": round(max(shift_values), 3),
        "row_spread": row_spread,
        "row_big_play_spread": row_big_play_spread,
        "row_value_limit": row_value_limit,
    }

    output: dict[Defense, dict[int, dict[Play, str]]] = {}
    defense_weights = defensive_weights()
    for formation in Defense:
        rows: dict[int, dict[Play, str]] = {row: {} for row in range(1, 6)}
        for play in Play:
            family = "rush" if play.value <= 5 else "pass"
            base_effect = rush_effect if family == "rush" else pass_effect
            formation_offset = formation_offsets[formation].get(
                str(play.value), formation_offsets[formation][family]
            )
            play_seed = _seed(season, team_name, f"defense:{formation.value}:{play.value}")
            jitter = Random(play_seed).uniform(-row_jitter, row_jitter)
            effect = _clamp(
                base_effect + formation_offset + jitter + column_offsets[family][(formation, play)],
                -column_adjustment_limit,
                column_adjustment_limit,
            )
            values = _spread_defense_rows(
                effect,
                weights=defense_weights,
                row_spread=row_spread,
                big_play_spread=row_big_play_spread,
                row_limit=row_value_limit,
                seed=_derive_seed(play_seed, "rows"),
            )
            for row in range(1, 6):
                override = overrides.get((formation, play, row))
                if override is not None:
                    rows[row][play] = override
                    continue
                value = values.get(row, 0)
                rows[row][play] = "" if value == 0 else str(value)
        output[formation] = rows
    if required_stop_per_play:
        _apply_defense_stop_floor(
            output,
            overrides,
            expression_summary,
            season=season,
            team_name=team_name,
            run_loss_token=run_loss_tokens[0],
        )
    return output, style, expression_summary


def _allocate_offense_column(
    *,
    special_rates: Mapping[str, float],
    mean: float,
    spread: float,
    floor: int,
    ceiling: int,
    minimum_numeric_rows: int,
    seed: int,
) -> dict[int, str]:
    weight_map = offensive_weights()
    total_mass = sum(weight_map.values())
    remaining = dict(weight_map)
    tokens: dict[int, str] = {}
    ordered_specials = sorted(
        ((token, rate) for token, rate in special_rates.items() if rate > 0),
        key=lambda item: (item[1], item[0]),
    )
    for index, (token, rate) in enumerate(ordered_specials):
        if len(remaining) <= minimum_numeric_rows:
            break
        target_mass = min(float(total_mass), rate * total_mass)
        probability = min(1.0, target_mass / sum(remaining.values()))
        selected = _select_rows(
            remaining,
            probability,
            seed=_derive_seed(seed, f"special:{index}:{token}"),
        )
        max_remove = len(remaining) - minimum_numeric_rows
        if len(selected) > max_remove:
            selected = set(sorted(selected, key=lambda row: (-remaining[row], row))[:max_remove])
        for row in selected:
            tokens[row] = token
            del remaining[row]

    numeric_rows = sorted(remaining)
    shuffled_rows = list(numeric_rows)
    numeric_seed = _derive_seed(seed, "numeric")
    Random(numeric_seed).shuffle(shuffled_rows)
    values = _quantile_values(mean, spread, floor, ceiling, len(numeric_rows))
    remaining_mass = sum(remaining.values())
    position = 0
    for row in shuffled_rows:
        quantile = (position + remaining[row] / 2) / remaining_mass
        value_index = min(len(values) - 1, int(quantile * len(values)))
        tokens[row] = str(values[value_index])
        position += remaining[row]

    zero_rows = [row for row in numeric_rows if tokens[row] == "0"]
    if zero_rows:
        zero_row = zero_rows[0]
    else:
        zero_row = min(numeric_rows, key=lambda row: (remaining[row], row))
        tokens[zero_row] = "0"
    if not any(_is_nonzero_numeric(tokens[row]) for row in numeric_rows):
        candidates = [row for row in numeric_rows if row != zero_row]
        nonzero_row = max(candidates, key=lambda row: (remaining[row], row))
        tokens[nonzero_row] = "1"
    return dict(sorted(tokens.items()))


def _centered_column_offsets(
    *,
    season: int,
    team_name: str,
    formations: Sequence[Defense],
    plays: Sequence[Play],
    spread: float,
    clip: float,
    label: str,
) -> dict[tuple[Defense, Play], float]:
    """Draw deterministic team column offsets centered to preserve the team mean."""
    if spread <= 0 or not formations or not plays:
        return {(formation, play): 0.0 for formation in formations for play in plays}
    rng = Random(_seed(season, team_name, label))
    raw = {
        (formation, play): max(-clip, min(clip, rng.gauss(0.0, spread)))
        for formation in formations
        for play in plays
    }
    mean = sum(raw.values()) / len(raw)
    return {key: value - mean for key, value in raw.items()}


def _spread_defense_rows(
    effect: float,
    *,
    weights: Mapping[int, int],
    row_spread: float,
    big_play_spread: float,
    row_limit: int,
    seed: int,
) -> dict[int, int]:
    """Fan one column across dice rows while preserving its weighted mean."""
    ordered = dict(sorted(weights.items()))
    rng = Random(seed)
    deviations = {
        row: rng.gauss(0.0, big_play_spread if row >= 4 else row_spread) for row in ordered
    }
    total = sum(ordered.values())
    weighted_mean = sum(ordered[row] * deviations[row] for row in ordered) / total
    values: dict[int, int] = {}
    for row in ordered:
        value = _round_signed(effect + deviations[row] - weighted_mean)
        values[row] = max(-row_limit, min(row_limit, value))
    return values


def _plan_defense_expression(
    *,
    season: int,
    team_name: str,
    defense_parameters: Mapping[str, Any],
    policy: Mapping[str, Any],
    style: DefenseStyle,
    rates: _DefenseRates,
    formation_offsets: Mapping[Defense, Mapping[str, float]],
) -> tuple[dict[tuple[Defense, Play, int], str], dict[str, Any]]:
    expression = _section(defense_parameters, "expression")
    pass_types = _token_sequence(
        policy["defense_pass_special_types"], "policy.defense_pass_special_types"
    )
    run_types = _token_sequence(
        policy["defense_run_special_types"], "policy.defense_run_special_types"
    )
    run_loss_tokens = _token_sequence(
        policy["defense_run_loss_tokens"], "policy.defense_run_loss_tokens"
    )
    special_rows = _special_row_sequence(policy["defense_special_rows"])
    pass_spill_rows = _row_sequence(
        policy["defense_pass_spill_rows"], "policy.defense_pass_spill_rows"
    )
    coverage_response = _boolean(
        policy["defense_coverage_response"], "policy.defense_coverage_response"
    )
    run_loss_response = _boolean(
        policy["defense_run_loss_response"], "policy.defense_run_loss_response"
    )
    pass_reference = _number_in(
        defense_parameters["pass_yards_per_attempt_allowed"],
        "defense.pass_yards_per_attempt_allowed",
        0.0,
        50.0,
    )
    completion_reference = _number_in(
        defense_parameters["completion_rate_allowed"],
        "defense.completion_rate_allowed",
        0.0,
        1.0,
    )
    rush_touchdown_reference = _number_in(
        defense_parameters["rush_touchdown_rate_reference"],
        "defense.rush_touchdown_rate_reference",
        0.0,
        0.5,
    )

    black_base = _integer_in(expression["black_base"], "defense.expression.black_base", 0, 100)
    black_scale = _number_in(
        expression["black_scale"], "defense.expression.black_scale", 0.0, 500.0
    )
    response_tiers = _response_tiers(
        expression["response_tiers"], "defense.expression.response_tiers"
    )
    response_column_offsets = _response_column_offsets(
        expression["response_column_offsets"],
        "defense.expression.response_column_offsets",
    )
    response_completion_reference = _number_in(
        expression["response_completion_yards_reference"],
        "defense.expression.response_completion_yards_reference",
        0.001,
        100.0,
    )
    response_completion_scale = _number_in(
        expression["response_completion_yards_scale"],
        "defense.expression.response_completion_yards_scale",
        0.0,
        10.0,
    )
    response_jitter = _number_in(
        expression["response_jitter"], "defense.expression.response_jitter", 0.0, 20.0
    )
    response_floor = _integer_in(
        expression["response_floor"], "defense.expression.response_floor", 1, 80
    )
    response_ceiling = _integer_in(
        expression["response_ceiling"], "defense.expression.response_ceiling", 1, 80
    )
    if response_floor > response_ceiling:
        raise ValueError("defense.expression.response_floor must not exceed response_ceiling")
    interception_scale = _number_in(
        expression["interception_scale"], "defense.expression.interception_scale", 0.0, 100.0
    )
    qt_base = _integer_in(expression["qt_base"], "defense.expression.qt_base", 0, 100)
    qt_scale = _number_in(expression["qt_scale"], "defense.expression.qt_scale", 0.0, 100.0)
    qr_base = _integer_in(expression["qr_base"], "defense.expression.qr_base", 0, 100)
    pass_breakaway_base = _integer_in(
        expression["pass_breakaway_base"], "defense.expression.pass_breakaway_base", 0, 100
    )
    pass_breakaway_scale = _number_in(
        expression["pass_breakaway_scale"],
        "defense.expression.pass_breakaway_scale",
        0.0,
        100.0,
    )
    run_breakaway_base = _integer_in(
        expression["run_breakaway_base"], "defense.expression.run_breakaway_base", 0, 100
    )
    run_breakaway_scale = _number_in(
        expression["run_breakaway_scale"],
        "defense.expression.run_breakaway_scale",
        0.0,
        100.0,
    )
    fumble_base = _integer_in(expression["fumble_base"], "defense.expression.fumble_base", 0, 100)
    fumble_scale = _number_in(
        expression["fumble_scale"], "defense.expression.fumble_scale", 0.0, 100.0
    )
    run_touchdown_scale = _number_in(
        expression["run_touchdown_scale"], "defense.expression.run_touchdown_scale", 0.0, 100.0
    )
    run_loss_threshold = _number_in(
        expression["run_loss_threshold"], "defense.expression.run_loss_threshold", 0.0, 10.0
    )
    run_loss_scale = _number_in(
        expression["run_loss_scale"], "defense.expression.run_loss_scale", 0.0, 100.0
    )

    default_defense = _section(DEFAULT_PRIORS, "defense")
    rate_scales = {
        name: _number_in(defense_parameters[name], f"defense.{name}", 0.0, 1.0)
        / _number_in(default_defense[name], f"defense.{name} default", 0.001, 1.0)
        for name in (
            "sack_rate",
            "scramble_rate",
            "breakaway_rate",
            "fumble_rate",
            "touchdown_rate",
        )
    }
    pass_counts = [
        (
            "BLACK",
            _rounded_count(black_base + black_scale * max(0.0, style.pass_strength)),
        ),
        (
            "INT 0",
            _rounded_count(interception_scale * max(0.0, style.takeaway_strength)),
        ),
        (
            "QT",
            _rounded_count(
                (qt_base + qt_scale * max(0.0, style.pass_strength)) * rate_scales["sack_rate"]
            ),
        ),
        ("QR", _rounded_count(qr_base * rate_scales["scramble_rate"])),
        (
            "(B)",
            _rounded_count(
                (pass_breakaway_base + pass_breakaway_scale * max(0.0, -style.pass_strength))
                * rate_scales["breakaway_rate"]
            ),
        ),
    ]
    pass_counts = [(token, count) for token, count in pass_counts if token in pass_types and count]
    response_tier = (
        _select_response_tier(style.pass_strength, response_tiers) if coverage_response else None
    )
    response_rows = response_tier.rows if response_tier is not None else ()
    pass_candidate_rows = tuple(
        dict.fromkeys(row for row in (*special_rows, *pass_spill_rows) if row not in response_rows)
    )
    run_touchdown_ratio = (
        max(0.0, (rates.rush_touchdown_rate - rush_touchdown_reference) / rush_touchdown_reference)
        if rush_touchdown_reference > 0
        else 0.0
    )
    run_counts = [
        (
            "(B)",
            _rounded_count(
                (run_breakaway_base + run_breakaway_scale * max(0.0, -style.run_strength))
                * rate_scales["breakaway_rate"]
            ),
        ),
        (
            "F",
            _rounded_count(
                (fumble_base + fumble_scale * max(0.0, style.takeaway_strength))
                * rate_scales["fumble_rate"]
            ),
        ),
        (
            "(TD)",
            _rounded_count(
                run_touchdown_scale * run_touchdown_ratio * rate_scales["touchdown_rate"]
            ),
        ),
    ]
    run_counts = [(token, count) for token, count in run_counts if token in run_types and count]
    run_loss_count = (
        _rounded_count(run_loss_scale * max(0.0, style.run_strength - run_loss_threshold))
        if run_loss_response
        else 0
    )

    def ordered_candidates(family: str, rows: Sequence[int]) -> list[tuple[Defense, Play, int]]:
        plays = [
            play for play in Play if (play.value >= 6 if family == "pass" else play.value <= 5)
        ]
        formations = list(Defense)
        strength = style.pass_strength if family == "pass" else style.run_strength
        offset_family = "pass" if family == "pass" else "rush"
        formations.sort(
            key=lambda formation: (
                formation_offsets[formation][offset_family],
                formation.value,
            ),
            reverse=strength < 0,
        )
        shuffled: dict[Defense, list[Play]] = {}
        for formation in formations:
            values = list(plays)
            Random(_seed(season, team_name, f"defense:{family}:plays:{formation.value}")).shuffle(
                values
            )
            shuffled[formation] = values
        ordered: list[tuple[Defense, Play, int]] = []
        if family == "pass":
            for row in rows:
                for formation in formations:
                    for play in shuffled[formation]:
                        ordered.append((formation, play, row))
        else:
            for formation in formations:
                for play in shuffled[formation]:
                    for row in rows:
                        ordered.append((formation, play, row))
        return ordered

    overrides: dict[tuple[Defense, Play, int], str] = {}
    used: set[tuple[Defense, Play, int]] = set()
    counts: dict[str, int] = {}

    def take_cells(
        candidates: list[tuple[Defense, Play, int]], start: int, limit: int
    ) -> tuple[list[tuple[Defense, Play, int]], int]:
        selected: list[tuple[Defense, Play, int]] = []
        while start < len(candidates) and len(selected) < limit:
            cell = candidates[start]
            start += 1
            if cell in used:
                continue
            used.add(cell)
            selected.append(cell)
        return selected, start

    if response_tier is not None and response_rows:
        if rates.completion_allowed > 0.01:
            completion_yards = rates.pass_allowed / rates.completion_allowed
        elif completion_reference > 0:
            completion_yards = pass_reference / completion_reference
        else:
            completion_yards = pass_reference
        yard_factor = (
            1.0
            + (completion_yards / response_completion_reference - 1.0) * response_completion_scale
        )
        bands_by_row = {band.row: (band.floor, band.ceiling) for band in response_tier.value_bands}
        pass_plays = tuple(play for play in Play if play.value >= 6)
        for row in response_rows:
            band_floor, band_ceiling = bands_by_row[row]
            band_mean = (band_floor + band_ceiling) / 2.0
            for formation in Defense:
                for play in pass_plays:
                    jitter = Random(
                        _seed(
                            season,
                            team_name,
                            f"defense:response:{formation.value}:{play.value}",
                        )
                    ).uniform(-response_jitter, response_jitter)
                    value = _round_signed(
                        band_mean * yard_factor + response_column_offsets.get(play, 0.0) + jitter
                    )
                    value = max(response_floor, min(response_ceiling, value))
                    cell = (formation, play, row)
                    overrides[cell] = f"({value})"
                    used.add(cell)
        counts["(N)"] = len(response_rows) * len(Defense) * len(pass_plays)
        response_summary = {
            "rows": sorted(response_rows),
            "completion_yards": round(completion_yards, 3),
            "yard_factor": round(yard_factor, 4),
        }
    else:
        response_summary = {"rows": [], "completion_yards": None, "yard_factor": None}

    pass_candidates = ordered_candidates("pass", pass_candidate_rows)
    cursor = 0
    for token, count in pass_counts:
        cells, cursor = take_cells(pass_candidates, cursor, count)
        for cell in cells:
            overrides[cell] = token
        counts[token] = counts.get(token, 0) + len(cells)

    run_candidates = ordered_candidates("run", special_rows)
    cursor = 0
    for token, count in run_counts:
        cells, cursor = take_cells(run_candidates, cursor, count)
        for cell in cells:
            overrides[cell] = token
        counts[token] = counts.get(token, 0) + len(cells)
    if run_loss_count:
        cells, cursor = take_cells(run_candidates, cursor, run_loss_count)
        for position, cell in enumerate(cells):
            overrides[cell] = run_loss_tokens[position % len(run_loss_tokens)]
        counts["run_loss"] = len(cells)

    return overrides, {
        "archetype": style.archetype,
        "pass_strength": round(style.pass_strength, 4),
        "run_strength": round(style.run_strength, 4),
        "takeaway_strength": round(style.takeaway_strength, 4),
        "overall_strength": round(style.overall_strength, 4),
        "counts": counts,
        "response": response_summary,
        "rate_scales": {name: round(value, 4) for name, value in rate_scales.items()},
    }


def _build_recovery_range(priors: Mapping[str, Any]) -> range:
    recovery = _section(priors, "recovery")
    last_row = recovery.get("last_row")
    if last_row is not None:
        last = _integer_in(last_row, "recovery.last_row", 10, 39)
        return range(10, last + 1)
    probability = _number_in(recovery["probability"], "recovery.probability", 0.0, 1.0)
    weights = offensive_weights()
    total = sum(weights.values())
    cumulative = 0
    candidates: list[tuple[float, int]] = []
    for row in range(10, 40):
        cumulative += weights[row]
        candidates.append((abs(cumulative / total - probability), row))
    _, last = min(candidates)
    return range(10, last + 1)


def _require_offense_features(offense: Mapping[Play, Mapping[int, str]]) -> None:
    all_tokens = [token for play in Play for token in offense[play].values()]
    option_tokens = set(offense[Play.FIVE].values())
    missing: list[str] = []
    if not any(_is_nonzero_numeric(token) for token in all_tokens):
        missing.append("numeric")
    if "0" not in all_tokens:
        missing.append("zero")
    if not any(token.startswith(("OFF ", "DEF ", "PI ")) for token in all_tokens):
        missing.append("penalty")
    if not any(token == "F" or token.startswith(("F + ", "F - ")) for token in all_tokens):
        missing.append("fumble")
    if not any(token.startswith("INT ") for token in all_tokens):
        missing.append("interception")
    if "TD" not in all_tokens:
        missing.append("touchdown")
    if "SOP" not in option_tokens:
        missing.append("SOP")
    if "BLP" not in option_tokens:
        missing.append("BLP")
    if "QR" not in all_tokens:
        missing.append("QR")
    if missing:
        raise ValueError(f"aggregate offense is missing required features: {missing}")


def _normalized_play_scales(raw: Any, plays: Sequence[Play], *, label: str) -> dict[Play, float]:
    if not isinstance(raw, Mapping):
        raise TypeError(f"{label} must be a mapping")
    scales: dict[Play, float] = {}
    for play in plays:
        value = raw.get(str(play.value), raw.get(play.value, 1.0))
        scales[play] = _number_in(value, f"{label}[{play.value}]", 0.1, 10.0)
    average = sum(scales.values()) / len(scales)
    return {play: value / average for play, value in scales.items()}


def _formation_offsets(raw: Any) -> dict[Defense, dict[str, float]]:
    if not isinstance(raw, Mapping):
        raise TypeError("defense.formation_family_offsets must be a mapping")
    offsets: dict[Defense, dict[str, float]] = {}
    for formation in Defense:
        entry = raw.get(formation.value, raw.get(formation, {}))
        if not isinstance(entry, Mapping):
            raise TypeError(
                f"defense.formation_family_offsets[{formation.value}] must be a mapping"
            )
        offsets[formation] = {
            "rush": _number(entry.get("rush", 0.0), f"formation offset {formation.value}.rush"),
            "pass": _number(entry.get("pass", 0.0), f"formation offset {formation.value}.pass"),
        }
        plays = entry.get("plays", {})
        if not isinstance(plays, Mapping):
            raise TypeError(
                f"defense.formation_family_offsets[{formation.value}].plays must be a mapping"
            )
        valid_plays = {play.value for play in Play}
        for raw_play, raw_offset in plays.items():
            try:
                play_value = int(raw_play)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"formation offset {formation.value}.plays key must be a play number"
                ) from error
            if str(play_value) != str(raw_play) or play_value not in valid_plays:
                raise ValueError(
                    f"formation offset {formation.value}.plays key must be within [1, 9]"
                )
            offsets[formation][str(play_value)] = _number_in(
                raw_offset,
                f"formation offset {formation.value}.plays[{play_value}]",
                -20.0,
                20.0,
            )
    return offsets


def _formation_play_offsets(
    raw: Any, label: str = "defense.formation_play_offsets"
) -> dict[Defense, dict[Play, float]]:
    if not isinstance(raw, Mapping):
        raise TypeError(f"{label} must be a mapping")
    offsets: dict[Defense, dict[Play, float]] = {}
    valid_plays = {play.value for play in Play}
    for formation in Defense:
        entry_label = f"{label}.{formation.value}"
        entry = raw.get(formation.value, raw.get(formation, {}))
        if not isinstance(entry, Mapping):
            raise TypeError(f"{entry_label} must be a mapping")
        parsed: dict[Play, float] = {}
        for raw_play, raw_offset in entry.items():
            try:
                play_value = int(raw_play)
            except (TypeError, ValueError) as error:
                raise ValueError(f"{entry_label} key must be a play number") from error
            if str(play_value) != str(raw_play) or play_value not in valid_plays:
                raise ValueError(f"{entry_label} key must be within [1, 9]")
            parsed[Play(play_value)] = _number_in(
                raw_offset,
                f"{entry_label}[{play_value}]",
                -20.0,
                20.0,
            )
        offsets[formation] = parsed
    return offsets


def _is_defensive_stop(token: str) -> bool:
    token = token.strip().rstrip("*")
    if token in {"BLACK", "QT"} or token.startswith("INT"):
        return True
    if token == "F" or token.startswith(("F ", "F+", "F-")):
        return True
    if (token.startswith("(") and token.endswith(")")) or (
        token.startswith("[") and token.endswith("]")
    ):
        try:
            return int(token[1:-1]) < 0
        except ValueError:
            return False
    return False


def _apply_defense_stop_floor(
    output: dict[Defense, dict[int, dict[Play, str]]],
    overrides: Mapping[tuple[Defense, Play, int], str],
    expression_summary: dict[str, Any],
    *,
    season: int,
    team_name: str,
    run_loss_token: str,
) -> None:
    counts = expression_summary["counts"]
    injected = {"pass": 0, "run": 0}
    all_rows = (3, 2, 1)
    for formation in Defense:
        for play in Play:
            if any(_is_defensive_stop(output[formation][row][play]) for row in range(1, 6)):
                continue
            family = "pass" if play.value >= 6 else "run"
            alternate = (
                _seed(season, team_name, f"defense:stop-floor:{formation.value}:{play.value}") % 2
                == 0
            )
            top_rows = (5, 4) if alternate else (4, 5)
            rows = [
                row for row in (*top_rows, *all_rows) if (formation, play, row) not in overrides
            ]
            if not rows:
                raise ValueError(
                    "defense stop floor has no available row for "
                    f"{formation.value} {play.name}: reduce response or special allocations"
                )
            row = rows[0]
            if family == "pass":
                output[formation][row][play] = "BLACK"
                counts["BLACK"] = counts.get("BLACK", 0) + 1
                injected["pass"] += 1
            else:
                output[formation][row][play] = run_loss_token
                counts["run_loss"] = counts.get("run_loss", 0) + 1
                injected["run"] += 1
    expression_summary["stop_floor"] = {
        "cells": injected["pass"] + injected["run"],
        "pass": injected["pass"],
        "run": injected["run"],
    }


def _quantile_values(mean: float, spread: float, floor: int, ceiling: int, count: int) -> list[int]:
    if count <= 0:
        raise ValueError("numeric quantile count must be positive")
    normal = NormalDist()
    values = []
    for index in range(count):
        quantile = (index + 0.5) / count
        value = round(mean + spread * normal.inv_cdf(quantile))
        values.append(max(floor, min(ceiling, value)))
    return sorted(values)


def _select_rows(weights: Mapping[int, int], probability: float, *, seed: int) -> set[int]:
    if probability <= 0:
        return set()
    ordered = dict(sorted(weights.items()))
    selected = nearest_mass_rows(ordered, min(1.0, probability), seed=seed)
    if selected:
        return selected
    lightest_weight = min(ordered.values())
    candidates = [row for row, weight in ordered.items() if weight == lightest_weight]
    Random(seed).shuffle(candidates)
    return {candidates[0]}


def _weighted_tokens(
    tokens: Sequence[str], weights: Mapping[str, float]
) -> list[tuple[str, float]]:
    return [(token, weights.get(token, 1.0)) for token in tokens]


def _weighted_choice(weighted_tokens: Sequence[tuple[str, float]], *, seed: int) -> str:
    if not weighted_tokens:
        raise ValueError("weighted choice requires at least one token")
    positive = [(token, weight) for token, weight in weighted_tokens if weight > 0]
    if not positive:
        return weighted_tokens[0][0]
    target = Random(seed).random() * sum(weight for _, weight in positive)
    cumulative = 0.0
    for token, weight in positive:
        cumulative += weight
        if target < cumulative:
            return token
    return positive[-1][0]


def _seeded_choice(values: Sequence[Any], seed: int) -> Any:
    if not values:
        raise ValueError("choice requires at least one value")
    return values[Random(seed).randrange(len(values))]


def _merge_parameters(
    defaults: Mapping[str, Any], supplied: Mapping[str, Any], *, label: str
) -> dict[str, Any]:
    if not isinstance(supplied, Mapping):
        raise TypeError(f"{label} must be a mapping")
    merged = copy.deepcopy(dict(defaults))
    for key, value in supplied.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = _merge_parameters(current, value, label=f"{label}.{key}")
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _section(parameters: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = parameters.get(key)
    if not isinstance(value, Mapping):
        raise TypeError(f"{key} parameters must be a mapping")
    return value


def _optional_mapping(mapping: Mapping[str, Any], key: str, label: str) -> Mapping[str, Any]:
    value = mapping.get(key)
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise TypeError(f"{label} must be a mapping")
    return value


def _aggregate_number(mapping: Mapping[str, Any], key: str) -> float | None:
    value = mapping.get(key)
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise ValueError(f"aggregate field {key} must be a finite number")
    return float(value)


def _safe_ratio(numerator: float | None, denominator: float | None, fallback: float) -> float:
    if numerator is not None and denominator is not None and denominator > 0:
        return numerator / denominator
    return fallback


def _number(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _number_in(value: Any, label: str, lower: float, upper: float) -> float:
    number = _number(value, label)
    if not lower <= number <= upper:
        raise ValueError(f"{label} must be within [{lower}, {upper}]")
    return number


def _boolean(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{label} must be a boolean")
    return value


def _integer(value: Any, label: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    return value


def _integer_in(value: Any, label: str, lower: int, upper: int) -> int:
    number = _integer(value, label)
    if not lower <= number <= upper:
        raise ValueError(f"{label} must be within [{lower}, {upper}]")
    return number


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _token_sequence(value: Any, label: str) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of nonempty tokens")
    tokens = tuple(_nonempty_string(item, f"{label}[{index}]") for index, item in enumerate(value))
    if not tokens:
        raise ValueError(f"{label} must contain at least one token")
    return tokens


def _special_row_sequence(value: Any) -> tuple[int, ...]:
    return _row_sequence(value, "policy.defense_special_rows")


def _row_sequence(value: Any, label: str, *, require_nonempty: bool = True) -> tuple[int, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of rows")
    rows = tuple(_integer_in(item, label, 1, 5) for item in value)
    if require_nonempty and not rows:
        raise ValueError(f"{label} must contain at least one row")
    if len(set(rows)) != len(rows):
        raise ValueError(f"{label} must not repeat rows")
    return rows


def _response_tiers(value: Any, label: str) -> tuple[_DefenseResponseTier, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of response tiers")
    tiers: list[_DefenseResponseTier] = []
    for index, item in enumerate(value):
        item_label = f"{label}[{index}]"
        if not isinstance(item, Mapping):
            raise TypeError(f"{item_label} must be a mapping")
        rows = _row_sequence(item.get("rows"), f"{item_label}.rows")
        value_bands = _response_band_sequence(item.get("value_bands"), f"{item_label}.value_bands")
        if {band.row for band in value_bands} != set(rows):
            raise ValueError(f"{item_label}.value_bands rows must match {item_label}.rows")
        tiers.append(
            _DefenseResponseTier(
                max_pass_strength=_number_in(
                    item.get("max_pass_strength"),
                    f"{item_label}.max_pass_strength",
                    -5.0,
                    5.0,
                ),
                inclusive=_boolean(item.get("inclusive"), f"{item_label}.inclusive"),
                rows=rows,
                value_bands=value_bands,
            )
        )
    if any(
        left.max_pass_strength >= right.max_pass_strength
        for left, right in zip(tiers[:-1], tiers[1:], strict=True)
    ):
        raise ValueError(f"{label} must be ordered by increasing max_pass_strength")
    return tuple(tiers)


def _response_band_sequence(value: Any, label: str) -> tuple[_DefenseResponseBand, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of row bands")
    bands: list[_DefenseResponseBand] = []
    seen: set[int] = set()
    for index, item in enumerate(value):
        item_label = f"{label}[{index}]"
        if not isinstance(item, Mapping):
            raise TypeError(f"{item_label} must be a mapping")
        row = _integer_in(item.get("row"), f"{item_label}.row", 1, 5)
        if row in seen:
            raise ValueError(f"{label} repeats row {row}")
        floor = _integer_in(item.get("floor"), f"{item_label}.floor", 1, 80)
        ceiling = _integer_in(item.get("ceiling"), f"{item_label}.ceiling", 1, 80)
        if floor > ceiling:
            raise ValueError(f"{item_label}.floor must not exceed ceiling")
        seen.add(row)
        bands.append(_DefenseResponseBand(row=row, floor=floor, ceiling=ceiling))
    if not bands:
        raise ValueError(f"{label} must contain at least one row band")
    return tuple(bands)


def _response_column_offsets(value: Any, label: str) -> dict[Play, float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{label} must be a sequence of play offsets")
    offsets: dict[Play, float] = {}
    for index, item in enumerate(value):
        item_label = f"{label}[{index}]"
        if not isinstance(item, Mapping):
            raise TypeError(f"{item_label} must be a mapping")
        play_value = _integer_in(item.get("play"), f"{item_label}.play", 6, 9)
        play = Play(play_value)
        if play in offsets:
            raise ValueError(f"{label} repeats play {play_value}")
        offsets[play] = _number_in(item.get("offset"), f"{item_label}.offset", -20.0, 20.0)
    return offsets


def _select_response_tier(
    pass_strength: float, tiers: Sequence[_DefenseResponseTier]
) -> _DefenseResponseTier | None:
    for tier in tiers:
        matched = (
            pass_strength <= tier.max_pass_strength
            if tier.inclusive
            else pass_strength < tier.max_pass_strength
        )
        if matched:
            return tier
    return None


def _is_nonzero_numeric(token: str) -> bool:
    return token.lstrip("+-").isdigit() and int(token) != 0


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _round_signed(value: float) -> int:
    if value >= 0:
        return int(math.floor(value + 0.5))
    return int(math.ceil(value - 0.5))


def _rounded_count(value: float) -> int:
    return max(0, _round_signed(value))


def _seed(season: int, team_name: str, label: str) -> int:
    digest = hashlib.sha256(f"{season}:{team_name}:{label}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _derive_seed(base_seed: int, label: str) -> int:
    digest = hashlib.sha256(f"{base_seed}:{label}".encode()).digest()
    return int.from_bytes(digest[:8], "big")
