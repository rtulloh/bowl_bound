"""Resolve special-teams charts from aggregate or partially observed evidence.

The play-by-play generator remains authoritative when individual kicks and
returns are available.  This module is the deliberately smaller path for older
seasons where only season aggregates, game logs or box-score totals survive.
It fits what the source measures, uses a named shared prior for unmeasured
distribution shape, and records every downgrade in the generation receipt.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from random import Random
from statistics import NormalDist, mean
from typing import Any, Literal

from bowl_bound.dice import BLACK_FACES, WHITE_ONE_FACES, WHITE_TWO_FACES
from bowl_bound.models import (
    BoundingBox,
    NormalizedCell,
    PatOutcome,
    Provenance,
    SpecialTeamsCell,
    SpecialTeamsColumn,
)
from bowl_bound.normalization import CELL_LEGEND, chart_color_for_csv_token
from bowl_bound.team_csv import parse_cell

from .audit import ColumnEvidence

SparseTier = Literal[
    "measured-game-logs",
    "measured-season-aggregate",
    "partially-modeled",
    "modeled-era-prior",
]
MEASURED_TIERS = frozenset({"measured-game-logs", "measured-season-aggregate"})
EVIDENCE_TIERS = frozenset(
    {
        "measured-game-logs",
        "measured-season-aggregate",
        "partially-modeled",
        "modeled-era-prior",
    }
)
BASELINE_PRIOR_ID = "bb-1972-special-baseline-v1"
FIELD_GOAL_MISHAP_LOCATION = -7
# A botched kickoff snap leaves the ball behind the kick spot, the same place
# the engine already sends a bad-snap kickoff.
KICKOFF_MISHAP_LOCATION = -7
FIELD_GOAL_MISHAP_MINIMUM_CELLS = {"BK": 1, "F": 1}

# Named priors are visible inputs, not copied chart bytes.  The shapes below are
# broad 1972-era special-teams distributions selected for this non-PBP path.
# Team aggregates still determine the represented mean where one is observed.
BASELINE_SHAPES: dict[SpecialTeamsColumn, tuple[float, float, int]] = {
    # The 1972 kickoff spot was the kicking team's own 40, so a 60-yard kick
    # reaches the goal line. A ~49-yard mean keeps touchbacks near one in seven
    # instead of turning most kicks into dead balls.
    SpecialTeamsColumn.KICKOFF: (49.0, 7.0, 22),
    SpecialTeamsColumn.KICKOFF_RETURN: (20.5, 8.0, -10),
    SpecialTeamsColumn.PUNT: (38.0, 6.0, 5),
    SpecialTeamsColumn.PUNT_RETURN: (8.0, 8.0, -10),
    SpecialTeamsColumn.INTERCEPTION_RETURN: (10.0, 11.0, -12),
}

# A shared prior is a distribution family, not an instruction to emit identical
# cells for unrelated teams. These bounded shifts preserve the named shape's
# mean where possible and are disclosed in the report. Measured values are
# never varied.
PRIOR_VARIATION_YARDS = 3
RETURN_EVENT_KINDS = frozenset({"fumble", "touchdown"})
PUNT_EVENT_KINDS = frozenset({"blocked"})
KICK_EVENT_KINDS = frozenset({"fumble"})

# Owner direction: every chart carries baseline mishap opportunities for
# player-facing spice, even when the historical source cannot measure them.
# "One" means one physical chart row, the smallest meaningful unit on a 30-row
# table. Measured counts that exceed one row raise that event's represented
# mass; they never lower the floor. The field-goal column separately carries a
# mandatory ``BK -7`` and ``F -7`` row (DATA-073), so every chart has at least
# one block and one fumble even if a kick column is later narrowed.
BASELINE_RETURN_FUMBLE = 1
BASELINE_RETURN_TOUCHDOWN = 1
BASELINE_PUNT_BLOCK = 1
BASELINE_KICK_FUMBLE = 1

# Baseline kick-procedure penalties. Sparse sources rarely publish penalty
# counts, but a chart with no penalty cells plays flat, so one declared row per
# kick/return column preserves the procedure without claiming a measured rate.
BASELINE_PENALTIES: dict[SpecialTeamsColumn, tuple[str, ...]] = {
    SpecialTeamsColumn.KICKOFF: ("OFF 5",),
    SpecialTeamsColumn.KICKOFF_RETURN: ("DEF 5",),
    SpecialTeamsColumn.PUNT: ("OFF 5",),
    SpecialTeamsColumn.PUNT_RETURN: ("DEF 5",),
    SpecialTeamsColumn.INTERCEPTION_RETURN: ("DEF 5",),
}

# 1972 field-goal attempts were mostly short-range attempts by modern
# standards.  The prior is a smooth attempt-distance mix, not a claim that a
# team actually tried these exact distances.  Measured made/attempts fits the
# column's overall conversion probability against this support.
FIELD_GOAL_ATTEMPT_SHAPE: tuple[tuple[int, float], ...] = (
    (22, 0.18),
    (28, 0.23),
    (34, 0.24),
    (40, 0.20),
    (47, 0.11),
    (53, 0.04),
)
FIELD_GOAL_MAXIMUM_CHART_DISTANCE = 40
RETURN_COLUMNS = frozenset(
    {
        SpecialTeamsColumn.KICKOFF_RETURN,
        SpecialTeamsColumn.PUNT_RETURN,
        SpecialTeamsColumn.INTERCEPTION_RETURN,
    }
)

# A simple monotone prior for a team that only reports attempts.  It is a
# modeled level, not a measured make rate.
PRIOR_FIELD_GOAL_RATE = 0.62


@dataclass(frozen=True)
class SparseSpecialEvidence:
    """Per-team source facts, keyed by special-teams column."""

    team: str
    columns: Mapping[SpecialTeamsColumn, Mapping[str, Any]] = field(default_factory=dict)
    pat: Mapping[str, Any] | None = None
    variation_seed: int | None = None


@dataclass(frozen=True)
class SparseSpecialSource:
    """A season's sparse special-teams source records."""

    season: int
    teams: Mapping[str, SparseSpecialEvidence]
    baseline_id: str = BASELINE_PRIOR_ID

    def __post_init__(self) -> None:
        if type(self.season) is not int or self.season < 1:
            raise ValueError("sparse special source season must be positive")
        if not isinstance(self.teams, Mapping):
            raise ValueError("sparse special teams must be a mapping")
        if not self.baseline_id.strip():
            raise ValueError("sparse special baseline id must be nonempty")
        for key, evidence in self.teams.items():
            if key != evidence.team:
                raise ValueError("sparse special evidence key differs from its team")
            if evidence.variation_seed is not None and (
                type(evidence.variation_seed) is not int or evidence.variation_seed < 0
            ):
                raise ValueError("sparse special variation seed must be a non-negative integer")


@dataclass(frozen=True)
class SparseSpecialReport:
    season: int
    team: str
    baseline_id: str
    columns: Mapping[str, dict[str, Any]]
    pat: dict[str, Any]
    warnings: tuple[str, ...] = ()
    variation_seed: int | None = None


@dataclass(frozen=True)
class SparseSpecialResult:
    cells: tuple[SpecialTeamsCell, ...]
    pat: tuple[PatOutcome, ...]
    evidence: tuple[ColumnEvidence, ...]
    report: SparseSpecialReport


def _weights() -> dict[int, int]:
    return dict(
        sorted(
            Counter(
                10 * black + white_one + white_two
                for black in BLACK_FACES
                for white_one in WHITE_ONE_FACES
                for white_two in WHITE_TWO_FACES
            ).items()
        )
    )


def _seed(seed: int, label: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{label}".encode()).digest()[:8], "big")


def _nearest_mass_rows(weights: Mapping[int, int], probability: float, *, seed: int) -> set[int]:
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("probability must be finite within [0, 1]")
    rows = list(weights)
    Random(seed).shuffle(rows)
    attainable: dict[int, tuple[int, ...]] = {0: ()}
    for row in rows:
        for mass, chosen in list(attainable.items()):
            attainable.setdefault(mass + weights[row], chosen + (row,))
    target = probability * sum(weights.values())
    best = min(attainable, key=lambda mass: (abs(mass - target), mass))
    return set(attainable[best])


def _positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value


def _nonnegative_int(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    return value


def _percentile_values(shape: tuple[float, float, int], count: int = 30) -> list[int]:
    """One representative numeric value per physical special-teams row."""
    average, spread, minimum = shape
    normal = NormalDist()
    return [
        max(minimum, round(average + spread * normal.inv_cdf((index + 0.5) / count)))
        for index in range(count)
    ]


def _recenter(values: Sequence[int], target: float, *, minimum: int) -> list[int]:
    """Shift a named shape to a requested mean without discarding its spread."""
    if not values:
        raise ValueError("special-teams shape has no values")
    shift = round(target - mean(values))
    return [max(minimum, value + shift) for value in values]


def _numeric_tokens(
    values: Sequence[int], *, seed: int, minimum: int | None = None
) -> dict[int, str]:
    weights = _weights()
    rows = list(weights)
    Random(seed).shuffle(rows)
    ordered = sorted(values)
    total = sum(weights.values())
    position = 0
    output: dict[int, str] = {}
    for row in rows:
        quantile = (position + weights[row] / 2) / total
        value = ordered[min(len(ordered) - 1, int(quantile * len(ordered)))]
        if minimum is not None:
            value = max(minimum, value)
        output[row] = str(value)
        position += weights[row]
    return output


def _outcome_class(token: str) -> str:
    """Classify a serialized cell for player-facing spacing checks only."""
    if not token:
        return "blank"
    if token.startswith(("F", "BK", "INT", "QT")):
        return "bad"
    text = token.translate(str.maketrans("", "", "()[]*+"))
    if text.lstrip("-").isdigit():
        return "bad" if int(text) <= 0 else "good"
    return "other"


def _spacing_penalty(tokens: Mapping[int, str]) -> tuple[int, int, int]:
    """Return long-run count, worst run and bottom-ten bad-cell count."""
    ordered = [_outcome_class(tokens[row]) for row in range(10, 40)]
    worst = run = 1 if ordered else 0
    long_runs = 0
    for previous, current in zip(ordered, ordered[1:], strict=False):
        if previous == current and current in {"bad", "good"}:
            run += 1
            worst = max(worst, run)
            if run == 3:
                long_runs += 1
        else:
            run = 1
    return long_runs, worst, sum(value == "bad" for value in ordered[-10:])


def _spacing_report(tokens: Mapping[int, str]) -> dict[str, int]:
    """Full player-facing spacing report for one 30-row column.

    ``worst_bad_run`` and ``bottom_ten_bad`` bound clustering of non-positive
    results, which the owner called out as unfriendly to play against. Long runs
    of positive outcomes are also counted but are not a defect by themselves.
    """
    long_runs, worst, bottom_bad = _spacing_penalty(tokens)
    negative = [_outcome_class(tokens[row]) == "bad" for row in range(10, 40)]
    worst_bad = run = 1 if negative else 0
    for previous, current in zip(negative, negative[1:], strict=False):
        if previous and current:
            run += 1
            worst_bad = max(worst_bad, run)
        else:
            run = 1
    return {
        "long_runs": long_runs,
        "worst_run": worst,
        "bottom_ten_bad": bottom_bad,
        "worst_bad_run": worst_bad,
        "bottom_ten_negative": sum(negative[-10:]),
    }


def _represented_mean(tokens: Mapping[int, str]) -> tuple[float | None, int]:
    """Return the mass-weighted numeric mean over rows that stayed numeric."""
    weights = _weights()
    mass = 0
    total = 0.0
    for row, token in tokens.items():
        bare = token.lstrip("+-").strip("*")
        if bare.isdigit():
            total += int(token) * weights[row]
            mass += weights[row]
    return (total / mass if mass else None), mass


def _spaced_numeric(values: Sequence[int], *, seed: int, minimum: int) -> dict[int, str]:
    """Assign numeric outcomes with evenly spread non-positive results.

    The exact multiset is preserved; only row placement changes. Non-positive
    results are placed on evenly spaced slots so they cannot form a visible
    block, including at the bottom of the chart. Positive results fill the
    remaining slots in a seeded high/low weave, and a final seeded swap keeps
    different teams from serializing to the same visual order.
    """
    ordered = sorted(max(minimum, value) for value in values)
    if not ordered:
        raise ValueError("special-teams shape has no values")
    total = len(ordered)
    bad = [value for value in ordered if value <= 0]
    good = [value for value in ordered if value > 0]
    rng = Random(_seed(seed, "spacing"))
    rng.shuffle(bad)
    # Evenly spaced slots keep bad rows apart and off one concentrated edge.
    bad_slots = {min(total - 1, int((index + 0.5) * total / len(bad))) for index in range(len(bad))}
    if len(bad_slots) < len(bad):
        bad_slots = set(range(total))
    arranged: list[int | None] = [None] * total
    for slot, value in zip(sorted(bad_slots), bad, strict=False):
        arranged[slot] = value
    weave: list[int] = []
    left, right = 0, len(good) - 1
    while left <= right:
        weave.append(good[right])
        right -= 1
        if left <= right:
            weave.append(good[left])
            left += 1
    free = [index for index, value in enumerate(arranged) if value is None]
    # Rotate the woven good values instead of shuffling them, so the high/low
    # alternation survives while each team still gets a different visual order.
    if weave:
        offset = rng.randrange(len(weave))
        weave = weave[offset:] + weave[:offset]
    for slot, value in zip(free, weave, strict=True):
        arranged[slot] = value
    final = [value for value in arranged if value is not None]
    if len(final) != total or sorted(final) != ordered:
        raise ValueError("special-teams spacing allocation changed a value")
    weights = _weights()
    rows = sorted(weights)
    Random(_seed(seed, "spacing-rows")).shuffle(rows)
    output: dict[int, str] = {}
    for row, value in zip(rows, final, strict=True):
        output[row] = str(value)
    return output


def _vary_prior(values: Sequence[int], *, seed: int | None, minimum: int) -> list[int]:
    """Perturb a shared prior shape without changing its represented mean.

    The perturbation is deliberately small and paired: every positive and
    negative offset cancel, and the minimum is unchanged. It is used only for
    modeled-era-prior columns, so measured team facts stay untouched.
    """
    if seed is None:
        return list(values)
    if not values:
        raise ValueError("special-teams shape has no values")
    if type(PRIOR_VARIATION_YARDS) is not int or PRIOR_VARIATION_YARDS < 0:
        raise ValueError("prior variation must be non-negative")
    if PRIOR_VARIATION_YARDS == 0:
        return list(values)
    rng = Random(_seed(seed, "prior-shape-variation"))
    order = list(range(len(values)))
    rng.shuffle(order)
    output = list(values)
    offsets = (-PRIOR_VARIATION_YARDS, PRIOR_VARIATION_YARDS)
    for index in range(0, len(order) - 1, 2):
        low_index, high_index = sorted((order[index], order[index + 1]))
        low, high = output[low_index], output[high_index]
        candidate_low = max(minimum, low + offsets[0])
        candidate_high = max(minimum, high + offsets[1])
        if candidate_low == low or candidate_high == high:
            candidate_low = max(minimum, low + offsets[1])
            candidate_high = max(minimum, high + offsets[0])
        if (candidate_low - low) + (candidate_high - high) == 0:
            output[low_index], output[high_index] = candidate_low, candidate_high
    return output


def _event_tokens(
    record: Mapping[str, Any],
    *,
    label: str,
    allowed: frozenset[str],
    location: int | None = None,
) -> tuple[dict[str, float], dict[str, Any]]:
    """Read declared special-event rates from a sparse evidence record."""
    raw = record.get("events", {})
    if not isinstance(raw, Mapping):
        raise ValueError(f"{label} events must be a mapping")
    events: dict[str, float] = {}
    tier, sources = _measured(record, label)
    for kind, value in raw.items():
        if kind not in allowed:
            raise ValueError(f"{label} has an unsupported special event: {kind}")
        if not isinstance(value, Mapping):
            raise ValueError(f"{label} {kind} evidence must be a mapping")
        if value.get("count") is None and value.get("probability") is None:
            raise ValueError(f"{label} {kind} needs count or probability")
        if value.get("count") is not None:
            count = _nonnegative_int(value["count"], f"{label} {kind} count")
            denominator_value = value.get("attempts", record.get("count", record.get("attempts")))
            if denominator_value is None and "probability" in value:
                probability = float(value["probability"])
            else:
                denominator = _positive_int(denominator_value, f"{label} {kind} attempts")
                probability = count / denominator
        else:
            probability = float(value["probability"])
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError(f"{label} {kind} probability must be within [0, 1]")
        if value.get("tier") is not None:
            event_tier = _tier(value, f"{label} {kind}")
            event_sources = (
                _source_refs(value, f"{label} {kind}") if event_tier in MEASURED_TIERS else []
            )
        else:
            event_tier, event_sources = tier, sources
        if probability > 0 and event_tier in MEASURED_TIERS and not event_sources:
            raise ValueError(f"{label} {kind} requires a source reference")
        events[kind] = probability
    return events, {
        "events": {
            kind: {
                "probability": probability,
                "location": location,
            }
            for kind, probability in events.items()
        }
    }


def _with_baseline_event(
    events: Mapping[str, float], kind: str, minimum: int, denominator: int = 216
) -> tuple[dict[str, float], str]:
    """Keep a source count when larger, otherwise add the owner baseline row.

    Returns the effective probability and whether the baseline was used. The
    caller records that provenance distinction rather than presenting spice as
    measured evidence.
    """
    floor = minimum / denominator
    if events.get(kind, 0.0) >= floor:
        return dict(events), "source"
    result = dict(events)
    result[kind] = floor
    return result, "owner-baseline"


def _source_refs(record: Mapping[str, Any], label: str) -> list[str]:
    """Return required public source references for one measured record."""
    sources = record.get("sources")
    if (
        not isinstance(sources, list)
        or not sources
        or any(type(source) is not str or not source.strip() for source in sources)
    ):
        raise ValueError(f"{label} requires at least one nonempty source reference")
    return sources


def _tier(record: Mapping[str, Any], label: str) -> SparseTier:
    tier = record.get("tier")
    if tier not in EVIDENCE_TIERS:
        raise ValueError(f"{label} has an unsupported evidence tier")
    return tier


def _measured(record: Mapping[str, Any], label: str) -> tuple[SparseTier, list[str]]:
    tier = _tier(record, label)
    sources = _source_refs(record, label) if tier != "modeled-era-prior" else []
    return tier, sources


def _ratio(made: Any, attempts: Any, label: str) -> tuple[int, int, float]:
    made_value = _nonnegative_int(made, f"{label} made")
    attempts_value = _positive_int(attempts, f"{label} attempts")
    if made_value > attempts_value:
        raise ValueError(f"{label} made cannot exceed attempts")
    return attempts_value, made_value, made_value / attempts_value


def _reported_numeric(record: Mapping[str, Any] | None) -> tuple[str, dict[str, Any]]:
    if not record:
        return "modeled-era-prior", {}
    tier, sources = _measured(record, "PAT evidence")
    return tier, {"tier": tier, "sources": sources}


def _attempt_mix() -> tuple[float, ...]:
    total = sum(probability for _, probability in FIELD_GOAL_ATTEMPT_SHAPE)
    return tuple(probability / total for _, probability in FIELD_GOAL_ATTEMPT_SHAPE)


def _field_goal_rate(tokens: Mapping[int, str], distance_probabilities: Sequence[float]) -> float:
    """Return chart conversion probability under the prior attempt-distance mix."""
    weights = _weights()
    numeric = {
        row: int(token)
        for row, token in tokens.items()
        if token.lstrip("-").isdigit() and int(token) > 0
    }
    row_mass = sum(weights[row] for row in numeric)
    if not row_mass:
        return 0.0
    made = 0.0
    for row, threshold in numeric.items():
        for (distance, _), probability in zip(
            FIELD_GOAL_ATTEMPT_SHAPE, distance_probabilities, strict=True
        ):
            if threshold >= distance - 17:
                made += weights[row] / row_mass * probability
    return made


def _initial_field_goal_thresholds(rows: Sequence[int]) -> dict[int, int]:
    weights = _weights()
    ordered = sorted(rows, key=lambda row: (-weights[row], row))
    total = sum(weights[row] for row in ordered)
    position = 0
    thresholds: dict[int, int] = {}
    for row in ordered:
        quantile = (position + weights[row] / 2) / total
        thresholds[row] = max(
            1,
            round(FIELD_GOAL_MAXIMUM_CHART_DISTANCE * (1 - quantile)),
        )
        position += weights[row]
    return thresholds


def _fit_field_goal_thresholds(
    rows: Sequence[int],
    *,
    requested_rate: float,
    seed: int,
    shape_offset: int = 0,
) -> tuple[dict[int, int], float]:
    """Fit a monotone maximum-distance curve to the observed aggregate rate.

    The threshold is the longest kick the row can convert; the engine applies
    the 17-yard snap/hold/end-zone offset. The attempt-distance mix is a named
    era prior, not invented per-kick data. Thresholds are ranked by physical
    dice mass and scaled over the full legal 1..40 range, so a weak kicking
    team visibly differs from a strong one. ``shape_offset`` shifts where the
    longest-distance rows sit, letting two teams with the same make rate still
    encode different distance ladders; the rate fit then compensates.
    """
    if not rows:
        raise ValueError("field-goal fit has no numeric rows")
    if not math.isfinite(requested_rate) or not 0 <= requested_rate <= 1:
        raise ValueError("field-goal rate must be finite within [0, 1]")
    weights = _weights()
    ordered = sorted(
        rows,
        key=lambda row: (weights[row], _seed(seed, f"fg/{shape_offset}:{row}"), row),
    )
    distance_probabilities = _attempt_mix()

    def curve(scale: float) -> dict[int, int]:
        total = sum(weights[row] for row in ordered)
        position = 0
        result: dict[int, int] = {}
        for row in ordered:
            quantile = (position + weights[row] / 2) / total
            skewed = min(1.0, max(0.0, quantile + shape_offset / 100))
            result[row] = max(
                1,
                min(
                    FIELD_GOAL_MAXIMUM_CHART_DISTANCE,
                    round(1 + (FIELD_GOAL_MAXIMUM_CHART_DISTANCE - 1) * skewed * scale),
                ),
            )
            position += weights[row]
        return result

    low, high = 0.0, 1.0
    for _ in range(24):
        middle = (low + high) / 2
        candidate = {row: str(value) for row, value in curve(middle).items()}
        rate = _field_goal_rate(candidate, distance_probabilities)
        if rate < requested_rate:
            low = middle
        else:
            high = middle
    best = curve((low + high) / 2)
    represented = _field_goal_rate(
        {row: str(value) for row, value in best.items()}, distance_probabilities
    )
    return best, represented


def _field_goal_tokens(
    *,
    made: float,
    attempts: int,
    blocked: int | None,
    fumbled: int | None,
    seed: int,
    shape_prior: str,
    shape_offset: int = 0,
) -> tuple[dict[int, str], dict[str, int], dict[str, Any]]:
    """Fit aggregate FG% to a monotone prior curve and reserve exact mishap mass."""
    if type(attempts) is not int or attempts <= 0:
        raise ValueError("field-goal attempts must be a positive integer")
    if not math.isfinite(made) or not 0 <= made <= attempts:
        raise ValueError("field-goal made attempts must be within [0, attempts]")
    observed_rate = made / attempts
    weights = _weights()
    mishaps: dict[str, int] = {}
    rows: dict[int, str] = {}
    ordered_rows = sorted(weights, key=lambda row: (weights[row], row))
    cursor = 0
    for token, count in (("BK", blocked), ("F", fumbled)):
        if count is None:
            target = FIELD_GOAL_MISHAP_MINIMUM_CELLS[token]
        else:
            target = max(
                FIELD_GOAL_MISHAP_MINIMUM_CELLS[token],
                math.ceil(Fraction(count, attempts) * 216),
            )
        chosen: list[int] = []
        mass = 0
        while mass < target:
            if cursor >= len(ordered_rows):
                raise ValueError("field-goal mishaps exceed available chart rows")
            row = ordered_rows[cursor]
            cursor += 1
            chosen.append(row)
            mass += weights[row]
        for row in chosen:
            rows[row] = (
                f"BK {FIELD_GOAL_MISHAP_LOCATION}"
                if token == "BK"
                else f"F - {abs(FIELD_GOAL_MISHAP_LOCATION)}"
            )
        mishaps[token] = mass
    # Reserved mishap rows remove attempts from the numeric conversion
    # denominator, so the remaining curve fits made/(attempts - mishaps).
    mishap_rows = sum(mishaps.values())
    numeric_attempts = max(1.0, attempts - mishap_rows / 216 * attempts)
    numeric_rate = min(1.0, made / numeric_attempts)
    numeric_rows = [row for row in weights if row not in rows]
    thresholds, represented_rate = _fit_field_goal_thresholds(
        numeric_rows,
        requested_rate=numeric_rate,
        seed=seed,
        shape_offset=shape_offset,
    )
    rows.update({row: str(threshold) for row, threshold in thresholds.items()})
    accounted = represented_rate * numeric_attempts / attempts + mishap_rows / 216
    return (
        rows,
        mishaps,
        {
            "observed_rate": observed_rate,
            "represented_rate": accounted,
            "numeric_rate": represented_rate,
            "prior_id": shape_prior,
        },
    )


def _field_goal_values(
    record: Mapping[str, Any], *, seed: int
) -> tuple[dict[int, str], dict[str, Any]]:
    """Fit a field-goal column from attempts, and makes when the source has them.

    A source that reports attempts but not makes cannot be presented as a
    measured conversion rate.  That case uses the named prior rate, stays in the
    ``partially-modeled`` tier and warns; it never defaults missing makes to zero.
    """
    tier, sources = _measured(record, "field_goal evidence")
    attempts = _positive_int(record.get("attempts"), "field_goal attempts")
    made = record.get("made")
    if made is None:
        if tier in MEASURED_TIERS:
            tier = "partially-modeled"
        rate = float(record.get("make_rate", PRIOR_FIELD_GOAL_RATE))
        if not math.isfinite(rate) or not 0 <= rate <= 1:
            raise ValueError("field_goal make_rate must be within [0, 1]")
        rate_source = "era-prior"
    else:
        made = _nonnegative_int(made, "field_goal made")
        if made > attempts:
            raise ValueError("field_goal made cannot exceed attempts")
        rate = made / attempts
        rate_source = "measured"
    blocked = record.get("blocked")
    fumbled = record.get("fumbled")
    if blocked is not None:
        blocked = _nonnegative_int(blocked, "field_goal blocked")
    if fumbled is not None:
        fumbled = _nonnegative_int(fumbled, "field_goal fumbled")
    shape_prior = str(record.get("shape_prior") or BASELINE_PRIOR_ID)
    shape_offset = 0
    seed_owner = record.get("seed_owner")
    if isinstance(seed_owner, str) and seed_owner:
        shape_offset = Random(_seed(seed_owner, "field-goal-shape")).randrange(-17, 18, 2)
    tokens, represented, curve = _field_goal_tokens(
        made=rate * attempts,
        attempts=attempts,
        blocked=blocked,
        fumbled=fumbled,
        seed=_seed(seed, "field_goal"),
        shape_prior=shape_prior,
        shape_offset=shape_offset,
    )
    return tokens, {
        "tier": tier,
        "sources": sources,
        "observed_counts": {
            "attempts": attempts,
            "made": made if rate_source == "measured" else None,
        },
        "requested_make_rate": rate,
        "represented_make_rate": curve["represented_rate"],
        "rate_source": rate_source,
        "shape_prior": shape_prior,
        "shape_offset": shape_offset,
        "mishaps": represented,
        "penalties": [],
        "penalty_source": None,
        "spacing": _spacing_report(tokens),
    }


def _encode_specials(
    numeric: Mapping[int, str],
    specials: Sequence[tuple[str, float]],
    *,
    locations: Mapping[str, Sequence[int]] | None = None,
    seed: int,
) -> tuple[dict[int, str], dict[str, Any]]:
    """Replace numeric rows with declared specials without row collisions.

    Sparse season aggregates describe rates, not exact rows. Each event is
    allocated from the lightest remaining physical faces, with its represented
    mass recorded. An event that cannot fit is an error rather than silently
    disappearing. Separate seeded row order prevents RB/QB/special allocations
    from stacking on the same bottom rows.
    """
    weights = _weights()
    result = dict(numeric)
    unused = set(result)
    represented: dict[str, dict[str, Any]] = {}
    for index, (token, probability) in enumerate(specials):
        if probability <= 0:
            continue
        target = max(1, round(probability * 216))
        available = sorted(
            (row for row in weights if row in unused),
            key=lambda row: (weights[row], _seed(seed, f"{token}:{index}:{row}")),
        )
        if not available:
            raise ValueError(f"special event {token} exceeds available chart rows")
        chosen: list[int] = []
        mass = 0
        for row in available:
            chosen.append(row)
            unused.discard(row)
            mass += weights[row]
            if mass >= target:
                break
        if token not in {"F", "BK", "TD"}:
            encoded_penalty = {row: token for row in chosen}
            for row in chosen:
                del result[row]
            result.update(encoded_penalty)
            represented[token] = {
                "requested_mass": target,
                "represented_mass": mass,
                "cells": len(chosen),
                "quantization_error": mass / 216 - probability,
                "rows": sorted(chosen),
            }
            continue
        conditional = sorted((locations or {}).get(token, ()))
        if locations is not None and token in locations and not conditional and token != "TD":
            raise ValueError(f"no declared {token} location evidence")
        position = 0
        encoded: dict[int, str] = {}
        for row in chosen:
            if token == "TD":
                encoded[row] = "TD"
            else:
                value = (
                    conditional[
                        min(
                            len(conditional) - 1,
                            int((position + weights[row] / 2) / mass * len(conditional)),
                        )
                    ]
                    if conditional
                    else 0
                )
                encoded[row] = (
                    f"BK {value}"
                    if token == "BK"
                    else f"F {'-' if value < 0 else '+'} {abs(value)}"
                )
            position += weights[row]
        for row in chosen:
            del result[row]
        result.update(encoded)
        represented[token] = {
            "requested_mass": target,
            "represented_mass": mass,
            "cells": len(chosen),
            "quantization_error": mass / 216 - probability,
            "rows": sorted(chosen),
        }
    return result, represented


def _baseline_events(
    column: SpecialTeamsColumn,
    events: Mapping[str, float],
    *,
    location: int,
) -> tuple[dict[str, float], dict[str, str], dict[str, list[int]]]:
    """Add the owner's spice floor while retaining measured larger rates.

    ``location`` is the column's own yardage anchor: return gain for a return.
    A blocked punt is recovered at the line, so its mishap location is zero
    rather than the punt average. A botched kickoff snap sits at -7.
    """
    if column is SpecialTeamsColumn.PUNT:
        effective, source = _with_baseline_event(events, "blocked", BASELINE_PUNT_BLOCK)
        return effective, {"blocked": source}, {"BK": [0]}
    if column is SpecialTeamsColumn.KICKOFF:
        effective, source = _with_baseline_event(events, "fumble", BASELINE_KICK_FUMBLE)
        return effective, {"fumble": source}, {"F": [KICKOFF_MISHAP_LOCATION]}
    if column in RETURN_COLUMNS:
        effective, fumble_source = _with_baseline_event(events, "fumble", BASELINE_RETURN_FUMBLE)
        effective, touchdown_source = _with_baseline_event(
            effective, "touchdown", BASELINE_RETURN_TOUCHDOWN
        )
        return (
            effective,
            {"fumble": fumble_source, "touchdown": touchdown_source},
            {"F": [location], "TD": []},
        )
    return dict(events), {}, {}


def _penalty_tokens(
    column: SpecialTeamsColumn,
    record: Mapping[str, Any] | None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Return the declared penalty rows for one kick/return column.

    A record may override the owner baseline with named ``penalties`` (declared
    probability each). Undeclared columns use one baseline row, recorded as an
    owner baseline rather than a measured fact.
    """
    declared = (record or {}).get("penalties")
    if declared is not None:
        if not isinstance(declared, Mapping) or not declared:
            raise ValueError(f"{column.value} penalties must be a nonempty mapping")
        for token, probability in declared.items():
            if not isinstance(token, str) or not token.startswith(("OFF ", "DEF ", "PI ")):
                raise ValueError(f"{column.value} has an unsupported penalty token")
            if not math.isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError(f"{column.value} penalty probability must be within [0, 1]")
        source = "source"
        tokens = dict(declared)
    else:
        baseline = BASELINE_PENALTIES.get(column, ())
        if not baseline:
            return {}, {"penalties": [], "penalty_source": None}
        source = "owner-baseline"
        tokens = {token: 1 / 216 for token in baseline}
    return tokens, {
        "penalties": list(tokens),
        "penalty_probabilities": dict(tokens),
        "penalty_source": source,
    }


def _column_specials(
    events: Mapping[str, float],
) -> list[tuple[str, float]]:
    return [
        ("F", probability)
        if kind == "fumble"
        else ("TD", probability)
        if kind == "touchdown"
        else ("BK", probability)
        for kind, probability in events.items()
    ]


def _finish_column(
    column: SpecialTeamsColumn,
    tokens: dict[int, str],
    *,
    events: Mapping[str, float],
    event_sources: Mapping[str, str],
    locations: Mapping[str, Sequence[int]],
    penalties: Mapping[str, str],
    penalty_report: Mapping[str, Any],
    seed: int,
) -> tuple[dict[int, str], dict[str, Any], dict[str, Any]]:
    """Insert events and penalties, then compute the post-insertion receipt."""
    specials = _column_specials(events)
    specials += [(token, probability) for token, probability in penalties.items()]
    tokens, special_report = _encode_specials(
        tokens,
        specials,
        locations=locations,
        seed=_seed(seed, f"{column.value}/specials"),
    )
    represented, numeric_mass = _represented_mean(tokens)
    return (
        tokens,
        special_report,
        {
            "events": {
                kind: {"probability": probability, "represented_mass": round(probability * 216)}
                for kind, probability in events.items()
            },
            "event_sources": dict(event_sources),
            "represented_specials": special_report,
            "penalties": list(penalty_report.get("penalties", [])),
            "penalty_source": penalty_report.get("penalty_source"),
            "represented_policy_mass": round(sum(penalties.values()) * 216),
            "represented_numeric_mass": numeric_mass,
            "represented_mean": represented,
            "spacing": _spacing_report(tokens),
        },
    )


def _fit_average_values(
    shape: tuple[float, float, int],
    average: float,
    *,
    minimum: int,
) -> list[int]:
    """Shift the named shape so its clamped values average to the source mean.

    Clamping at the column's realistic minimum and integer rounding both move
    the mean, so the shift is searched over a small window and the closest
    clamped candidate is kept. This changes only the level, never the shape.
    """
    base = _percentile_values(shape)
    best: tuple[float, list[int]] | None = None
    for shift in range(-12, 13):
        candidate = [max(minimum, value + shift) for value in base]
        error = abs(mean(candidate) - average)
        if best is None or error < best[0]:
            best = (error, candidate)
        if error < 0.25:
            break
    assert best is not None
    return best[1]


def _average_values(
    record: Mapping[str, Any], column: SpecialTeamsColumn, *, seed: int
) -> tuple[dict[int, str], dict[str, Any]]:
    """Fit a column to a source average, from a count/total pair or an average."""
    tier, sources = _measured(record, f"{column.value} evidence")
    count = record.get("count")
    total = record.get("total_yards")
    average_value = record.get("average")
    observed: dict[str, Any] = {}
    if count is not None and total is not None:
        count = _positive_int(count, f"{column.value} count")
        total = _nonnegative_int(total, f"{column.value} total yards")
        average = total / count
        observed = {"count": count, "total_yards": total}
    elif average_value is not None:
        if not isinstance(average_value, (int, float)) or not math.isfinite(average_value):
            raise ValueError(f"{column.value} average must be finite")
        average = float(average_value)
        observed = {"count": None, "total_yards": None}
        if tier in MEASURED_TIERS:
            tier = "partially-modeled"
    else:
        raise ValueError(f"{column.value} needs count/total_yards or average evidence")
    shape = BASELINE_SHAPES[column]
    minimum = -20 if column in RETURN_COLUMNS else 1
    values = _fit_average_values(shape, average, minimum=minimum)
    tokens = _spaced_numeric(values, seed=_seed(seed, column.value), minimum=minimum)
    allowed = (
        RETURN_EVENT_KINDS
        if column in RETURN_COLUMNS
        else PUNT_EVENT_KINDS
        if column is SpecialTeamsColumn.PUNT
        else KICK_EVENT_KINDS
        if column is SpecialTeamsColumn.KICKOFF
        else frozenset()
    )
    events, _event_report = _event_tokens(
        record, label=column.value, allowed=allowed, location=round(average)
    )
    events, event_sources, locations = _baseline_events(column, events, location=round(average))
    penalty_tokens, penalty_report = _penalty_tokens(column, record)
    tokens, special_report, receipt = _finish_column(
        column,
        tokens,
        events=events,
        event_sources=event_sources,
        locations=locations,
        penalties=penalty_tokens,
        penalty_report=penalty_report,
        seed=seed,
    )
    return tokens, {
        "tier": tier,
        "sources": sources,
        "observed_counts": observed,
        "requested_mean": average,
        "represented_mean": receipt["represented_mean"],
        "quantization_error": (
            receipt["represented_mean"] - average
            if receipt["represented_mean"] is not None
            else None
        ),
        "shape_prior": BASELINE_PRIOR_ID,
        "events": _event_report["events"],
        "event_sources": event_sources,
        "represented_specials": special_report,
        "penalties": receipt["penalties"],
        "penalty_source": receipt["penalty_source"],
        "represented_numeric_mass": receipt["represented_numeric_mass"],
        "spacing": receipt["spacing"],
    }


def _baseline_values(
    column: SpecialTeamsColumn, *, seed: int, variation_seed: int | None = None
) -> tuple[dict[int, str], dict[str, Any]]:
    shape = BASELINE_SHAPES[column]
    minimum = -20 if column in RETURN_COLUMNS else 1
    values = _vary_prior(_percentile_values(shape), seed=variation_seed, minimum=minimum)
    tokens = _spaced_numeric(values, seed=_seed(seed, column.value), minimum=minimum)
    events, event_sources, locations = _baseline_events(column, {}, location=round(shape[0]))
    penalty_tokens, penalty_report = _penalty_tokens(column, None)
    tokens, special_report, receipt = _finish_column(
        column,
        tokens,
        events=events,
        event_sources=event_sources,
        locations=locations,
        penalties=penalty_tokens,
        penalty_report=penalty_report,
        seed=seed,
    )
    return tokens, {
        "tier": "modeled-era-prior",
        "sources": [],
        "observed_counts": None,
        "requested_mean": None,
        "represented_mean": receipt["represented_mean"],
        "quantization_error": None,
        "shape_prior": BASELINE_PRIOR_ID,
        "variation_seed": variation_seed,
        "event_sources": event_sources,
        "represented_specials": special_report,
        "penalties": receipt["penalties"],
        "penalty_source": receipt["penalty_source"],
        "represented_numeric_mass": receipt["represented_numeric_mass"],
        "spacing": receipt["spacing"],
    }


def _baseline_field_goal(
    *, seed: int, baseline_id: str, variation_seed: int | None = None
) -> tuple[dict[int, str], dict[str, Any]]:
    """Use the shared era prior when a team has no field-goal evidence at all."""
    requested = PRIOR_FIELD_GOAL_RATE
    shape_offset = 0
    if variation_seed is not None:
        random = Random(_seed(variation_seed, "field-goal-prior"))
        magnitude = random.choice((0.02, 0.04, 0.06, 0.08, 0.10))
        requested += random.choice(
            (
                -magnitude,
                -magnitude / 2,
                -magnitude / 4,
                0.0,
                magnitude / 4,
                magnitude / 2,
                magnitude,
            )
        )
        # Integer threshold rounding absorbs sub-2% rate shifts, so the shape
        # choice must be many-valued for two unrelated teams to still differ.
        shape_offset = random.randrange(-17, 18, 2)
    tokens, mishaps, curve = _field_goal_tokens(
        made=round(requested * 20),
        attempts=20,
        blocked=None,
        fumbled=None,
        seed=seed,
        shape_prior=baseline_id,
        shape_offset=shape_offset,
    )
    return tokens, {
        "tier": "modeled-era-prior",
        "sources": [],
        "observed_counts": None,
        "requested_make_rate": requested,
        "represented_make_rate": curve["represented_rate"],
        "quantization_error": curve["represented_rate"] - requested,
        "shape_prior": baseline_id,
        "shape_offset": shape_offset,
        "mishaps": mishaps,
        "variation_seed": variation_seed,
        "penalties": [],
        "penalty_source": None,
        "spacing": _spacing_report(tokens),
    }


def _pat_values(
    record: Mapping[str, Any] | None,
    *,
    seed: int,
    variation_seed: int | None = None,
) -> tuple[tuple[bool, ...], dict[str, Any]]:
    if record is None:
        rate = 0.965 + (
            Random(_seed(variation_seed, "pat-prior")).choice((-0.01, 0.0, 0.01))
            if variation_seed is not None
            else 0.0
        )
        misses = _nearest_mass_rows(_weights(), 1 - rate, seed=_seed(seed, "pat"))
        return tuple(row not in misses for row in range(10, 40)), {
            "tier": "modeled-era-prior",
            "sources": [],
            "shape_prior": BASELINE_PRIOR_ID,
            "requested_make_rate": rate,
            "represented_make_rate": 1 - sum(_weights()[row] for row in misses) / 216,
            "variation_seed": variation_seed,
        }
    tier, sources = _measured(record, "PAT evidence")
    attempts = _positive_int(record.get("attempts"), "PAT attempts")
    made = _nonnegative_int(record.get("made"), "PAT made")
    if made > attempts:
        raise ValueError("PAT made cannot exceed attempts")
    rate = made / attempts
    misses = _nearest_mass_rows(_weights(), 1 - rate, seed=_seed(seed, "pat"))
    represented = 1 - sum(_weights()[row] for row in misses) / 216
    return tuple(row not in misses for row in range(10, 40)), {
        "tier": tier,
        "sources": sources,
        "observed_counts": {"attempts": attempts, "made": made},
        "requested_make_rate": rate,
        "represented_make_rate": represented,
        "quantization_error": represented - rate,
        "shape_prior": None,
    }


def build_sparse_special(
    source: SparseSpecialSource,
    team: str,
    *,
    seed: int = 1,
    cell_factory: Any = None,
    pat_factory: Any = None,
) -> tuple[SparseSpecialResult, SparseSpecialReport]:
    """Build all repeated special-teams cells and PAT outcomes for one team."""
    if team not in source.teams:
        evidence = SparseSpecialEvidence(team=team)
    else:
        evidence = source.teams[team]
    if evidence.team != team:
        raise ValueError("sparse special evidence team does not match the requested team")
    reports: dict[str, dict[str, Any]] = {}
    if cell_factory is None:
        cell_factory = _default_cell_factory(source.season, team, "cell")
    if pat_factory is None:
        pat_factory = _default_pat_factory(source.season, team)
    pat_flags, pat_report = _pat_values(
        evidence.pat, seed=_seed(seed, "pat"), variation_seed=evidence.variation_seed
    )
    cells: list[SpecialTeamsCell] = []
    column_evidence: list[ColumnEvidence] = []
    warnings: list[str] = []
    for column in SpecialTeamsColumn:
        record = evidence.columns.get(column)
        if record is None:
            if column is SpecialTeamsColumn.FIELD_GOAL:
                tokens, report = _baseline_field_goal(
                    seed=_seed(seed, column.value),
                    baseline_id=source.baseline_id,
                    variation_seed=evidence.variation_seed,
                )
            else:
                tokens, report = _baseline_values(
                    column,
                    seed=_seed(seed, column.value),
                    variation_seed=evidence.variation_seed,
                )
            warnings.append(f"{column.value}: modeled-era-prior; no team source record")
        elif column is SpecialTeamsColumn.FIELD_GOAL:
            tokens, report = _field_goal_values(record, seed=_seed(seed, column.value))
            if report["rate_source"] == "era-prior":
                warnings.append("field_goal: makes unknown; sized from the named era prior")
            if report["tier"] != "modeled-era-prior" and "blocked" not in record:
                warnings.append("field_goal: block count unknown; owner BK floor represented")
            if report["tier"] != "modeled-era-prior" and "fumbled" not in record:
                warnings.append("field_goal: fumble count unknown; owner F floor represented")
        else:
            tokens, report = _average_values(record, column, seed=_seed(seed, column.value))
            if report["tier"] == "partially-modeled":
                warnings.append(
                    f"{column.value}: average-only source; within-column shape is modeled"
                )
        reports[column.value] = report
        for row in range(10, 40):
            cells.append(SpecialTeamsCell(column, row, cell_factory(tokens[row], row, column)))
        weights = _weights()
        numeric_mass: Counter[int] = Counter()
        for row, token in tokens.items():
            bare = token.lstrip("+").strip("*")
            if bare.lstrip("-").isdigit():
                numeric_mass[int(token)] += weights[row]
        kind_probabilities: dict[str, float] = {}
        if column is SpecialTeamsColumn.FIELD_GOAL:
            kind_probabilities = {
                "blocked_kick": report["mishaps"]["BK"] / 216,
                "fumble": report["mishaps"]["F"] / 216,
            }
        for row, token in tokens.items():
            if token.startswith("F"):
                kind_probabilities["fumble"] = kind_probabilities.get("fumble", 0.0) + (
                    weights[row] / 216
                )
            elif token == "TD":
                kind_probabilities["touchdown"] = kind_probabilities.get("touchdown", 0.0) + (
                    weights[row] / 216
                )
            elif token.startswith("BK"):
                kind_probabilities["blocked_kick"] = kind_probabilities.get("blocked_kick", 0.0) + (
                    weights[row] / 216
                )
        column_evidence.append(
            ColumnEvidence(
                "special_teams",
                column.value,
                None,
                dict(numeric_mass),
                f"sparse special evidence ({report['tier']}); "
                f"shape={report.get('shape_prior')}; "
                f"variation={report.get('variation_seed')}; "
                f"penalty_source={report.get('penalty_source')}",
                kind_probabilities=kind_probabilities,
            )
        )
    pat = tuple(pat_factory(row, good) for row, good in zip(range(10, 40), pat_flags, strict=True))
    result = SparseSpecialResult(
        tuple(cells),
        pat,
        tuple(column_evidence),
        SparseSpecialReport(
            source.season,
            team,
            source.baseline_id,
            reports,
            pat_report,
            tuple(warnings),
            evidence.variation_seed,
        ),
    )
    return result, result.report


def _provenance(
    season: int,
    team: str,
    label: str,
    row: int,
    column: int,
    token: str = "",
    tier: str = "modeled-era-prior",
    shape_prior: str | None = None,
) -> Provenance:
    digest = hashlib.sha256(f"sparse-special:{season}:{team}:{label}".encode()).hexdigest()
    evidence = f"{token} [{tier}; {shape_prior or 'team-source'}]" if token else ""
    return Provenance(
        digest,
        "generated-sparse-special-v1.json",
        1,
        BoundingBox(column, row, column + 1, row + 1),
        evidence,
        CELL_LEGEND[chart_color_for_csv_token("")].rgb_color,
    )


def _default_cell_factory(season: int, team: str, label: str):
    def create(token: str, row: int, column: SpecialTeamsColumn) -> NormalizedCell:
        index = list(SpecialTeamsColumn).index(column)
        provenance = _provenance(season, team, label, row, 20 + index, token)
        color = chart_color_for_csv_token(token)
        return parse_cell(
            token,
            Provenance(
                provenance.source_sha256,
                provenance.filename,
                provenance.page,
                provenance.bounding_box,
                token,
                CELL_LEGEND[color].rgb_color,
            ),
        )

    return create


def _default_pat_factory(season: int, team: str):
    def create(row: int, good: bool) -> PatOutcome:
        token = "" if good else "NG"
        color = chart_color_for_csv_token(token)
        return PatOutcome(
            row,
            good,
            Provenance(
                hashlib.sha256(f"sparse-special:{season}:{team}:pat".encode()).hexdigest(),
                "generated-sparse-special-v1.json",
                1,
                BoundingBox(30, row, 31, row + 1),
                token,
                CELL_LEGEND[color].rgb_color,
            ),
        )

    return create
