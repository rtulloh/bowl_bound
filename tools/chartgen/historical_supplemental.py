"""Derive B/QR/QT supplemental columns from a team's own encoded offense.

The PBP generator reads individual breakaway, scramble and sack observations.
Older seasons only carry the encoded offense table, so this module reads that
same table back and rebuilds the three supplemental columns from the team's own
gain, run and loss shapes. It never copies another team's column: two teams only
share a B/QR/QT column if their encoded offense facts are identical.

The derivation deliberately keeps the era's run-first identity: breakaways come
mostly from rushing gains, quarterback runs from the ordinary rush shape, and
quarterback-trapped losses from the pass-column losses that represent sacks.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from random import Random
from statistics import mean
from typing import Any

from bowl_bound.models import SupplementalColumn

from .sparse_special import _encode_specials, _seed, _spaced_numeric, _spacing_report

RUSH_HEADERS = ("Line Plunge", "Counter", "End Reverse", "Draw", "Option")
PASS_HEADERS = ("Screen", "Sprint Out", "Boot-leg", "Drop Back")
COLUMN_FEATURES = {
    SupplementalColumn.BREAKAWAY: {"touchdown": 1, "fumble": 1, "penalty": ("OFF 5", 1)},
    SupplementalColumn.QUARTERBACK_RUN: {
        "touchdown": 1,
        "fumble": 1,
        "penalty": ("OFF 5", 1),
    },
    SupplementalColumn.QUARTERBACK_TRAPPED: {"fumble": 1, "penalty": ("DEF 5", 1)},
}

DEFAULT_POLICY_TEXT = (
    "team-offense-csv; run-first breakaway tail, rush-derived QR, "
    "pass-loss-derived QT; one row per declared feature"
)


@dataclass(frozen=True)
class SupplementalPolicy:
    """Named era policy used to derive B, QR and QT from one offense table.

    The defaults preserve the reviewed 1972 run-first policy. A source pack may
    declare another named policy without adding season branches to production
    code.
    """

    run_tail_count: int = 21
    pass_tail_count: int = 7
    qr_count: int = 26
    trapped_count: int = 28
    run_tail_low: float = 0.62
    run_tail_high: float = 0.99
    pass_tail_low: float = 0.72
    pass_tail_high: float = 0.99
    qr_low: float = 0.42
    qr_high: float = 0.99
    trapped_low: float = 0.0
    trapped_high: float = 0.85
    breakaway_fumble_mean_ratio: float = 0.25
    policy_text: str = DEFAULT_POLICY_TEXT

    def __post_init__(self) -> None:
        for label, value in (
            ("run_tail_count", self.run_tail_count),
            ("pass_tail_count", self.pass_tail_count),
            ("qr_count", self.qr_count),
            ("trapped_count", self.trapped_count),
        ):
            if type(value) is not int or not 1 <= value <= 30:
                raise ValueError(f"{label} must be an integer within 1..30")
        for label, value in (
            ("run_tail_low", self.run_tail_low),
            ("run_tail_high", self.run_tail_high),
            ("pass_tail_low", self.pass_tail_low),
            ("pass_tail_high", self.pass_tail_high),
            ("qr_low", self.qr_low),
            ("qr_high", self.qr_high),
            ("trapped_low", self.trapped_low),
            ("trapped_high", self.trapped_high),
        ):
            if not math.isfinite(float(value)) or not 0 <= float(value) <= 1:
                raise ValueError(f"{label} must be finite within [0, 1]")
        for label, low, high in (
            ("run tail", self.run_tail_low, self.run_tail_high),
            ("pass tail", self.pass_tail_low, self.pass_tail_high),
            ("QR", self.qr_low, self.qr_high),
            ("QT", self.trapped_low, self.trapped_high),
        ):
            if low > high:
                raise ValueError(f"{label} percentile bounds must be ascending")
        if (
            not math.isfinite(float(self.breakaway_fumble_mean_ratio))
            or self.breakaway_fumble_mean_ratio < 0
        ):
            raise ValueError("breakaway fumble ratio must be finite and nonnegative")
        if not isinstance(self.policy_text, str) or not self.policy_text.strip():
            raise ValueError("supplemental policy text must be nonempty")

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any] | None) -> SupplementalPolicy:
        """Build a policy from a source-pack mapping, rejecting unknown keys."""
        if value is None:
            return cls()
        if not isinstance(value, Mapping):
            raise ValueError("supplemental policy must be a mapping")
        allowed = set(cls.__dataclass_fields__)
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown supplemental policy fields: {sorted(unknown)}")
        return cls(**dict(value))


@dataclass(frozen=True)
class SupplementalDerivation:
    season: int
    team: str
    columns: Mapping[SupplementalColumn, dict[int, str]]
    receipt: Mapping[str, Any]


def _integer_gain(token: str) -> int | None:
    """Return the signed yardage of an ordinary numeric token, else ``None``."""
    bare = token.strip().strip("*")
    if not bare or bare.startswith(("(", "[")):
        return None
    if bare.startswith(("+", "-")):
        bare = bare[1:]
    return int(bare) if bare.isdigit() and len(bare) <= 3 else None


def _column_gains(rows: Sequence[Mapping[str, str]], headers: Sequence[str]) -> list[int]:
    values: list[int] = []
    for row in rows:
        for header in headers:
            value = _integer_gain(row.get(header, ""))
            if value is not None:
                values.append(value)
    return values


def _percentile_pick(values: Sequence[int], count: int, low: float, high: float) -> list[int]:
    """Return ``count`` evenly spaced values from a percentile band of ``values``."""
    if not values:
        raise ValueError("supplemental derivation needs source values")
    ordered = sorted(values)
    start = int((len(ordered) - 1) * low)
    end = max(start, int((len(ordered) - 1) * high))
    band = ordered[start : end + 1]
    if len(band) == 1:
        return [band[0]] * count
    return [
        band[min(len(band) - 1, round(index * (len(band) - 1) / max(1, count - 1)))]
        for index in range(count)
    ]


def _team_specials(
    column: SupplementalColumn,
    numeric: int,
    *,
    location: int,
) -> list[tuple[str, float]]:
    """One physical row per declared feature, plus the seeded numeric remainder."""
    features = COLUMN_FEATURES[column]
    specials: list[tuple[str, float]] = []
    for _ in range(int(features.get("touchdown", 0))):
        specials.append(("TD", 1 / 216))
    for _ in range(int(features.get("fumble", 0))):
        specials.append(("F", 1 / 216))
    if "penalty" in features:
        token, count = features["penalty"]
        specials.extend([(token, 1 / 216)] * count)
    if len(specials) + numeric > 30:
        raise ValueError("supplemental features exceed the 30-row column")
    return specials


def _column(
    column: SupplementalColumn,
    values: Sequence[int],
    *,
    seed: int,
    minimum: int,
    fumble_location: int,
) -> tuple[dict[int, str], dict[str, Any]]:
    numeric_rows = 30 - len(_team_specials(column, 0, location=fumble_location))
    if len(values) < numeric_rows:
        values = list(values) + [values[-1]] * (numeric_rows - len(values))
    selected = list(values[:numeric_rows])
    # Pad special-replaced rows with the same numeric shape so the spacing helper
    # always receives 30 candidates; ``_encode_specials`` then removes them.
    selected = selected + [selected[-1]] * (30 - len(selected))
    tokens = _spaced_numeric(selected, seed=seed, minimum=minimum)
    specials = _team_specials(column, numeric_rows, location=fumble_location)
    tokens, represented = _encode_specials(
        tokens,
        specials,
        locations={"F": [fumble_location], "TD": []},
        seed=_seed(seed, f"{column.value}/specials"),
    )
    numeric_values = [int(token) for token in tokens.values() if token.lstrip("+-").isdigit()]
    return tokens, {
        "source": "team-offense-csv",
        "numeric_rows": len(numeric_values),
        "numeric_min": min(numeric_values),
        "numeric_max": max(numeric_values),
        "numeric_mean": round(mean(numeric_values), 3),
        "specials": [token for token, _ in specials],
        "represented_specials": represented,
        "fumble_location": fumble_location,
        "spacing": _spacing_report(tokens),
    }


def derive_supplemental(
    offense_csv: str,
    *,
    team: str,
    season: int,
    seed: int = 1,
    policy: SupplementalPolicy | None = None,
) -> SupplementalDerivation:
    """Rebuild B, QR and QT from one team's encoded offense table."""
    policy = policy or SupplementalPolicy()
    if not isinstance(offense_csv, str) or not offense_csv.strip():
        raise ValueError("supplemental derivation requires offense.csv text")
    rows = list(csv.DictReader(io.StringIO(offense_csv, newline="")))
    if len(rows) != 30:
        raise ValueError("offense.csv must contain 30 rolls")
    required = {*RUSH_HEADERS, *PASS_HEADERS}
    if not required <= set(rows[0]):
        raise ValueError("offense.csv is missing a play column")
    runs = _column_gains(rows, RUSH_HEADERS)
    passes = _column_gains(rows, PASS_HEADERS)
    if not runs or not passes:
        raise ValueError("supplemental derivation needs rush and pass gains")
    positive_runs = [value for value in runs if value > 0]
    positive_passes = [value for value in passes if value > 0]
    # Sacks and traps live in the pass columns; ordinary no-gain rows are not
    # traps and must not turn QT into a column of zeros.
    pass_losses = [value for value in passes if value < 0]
    if not pass_losses:
        pass_losses = [value for value in [*runs, *passes] if value < 0]
    if not pass_losses:
        pass_losses = [-3, -5, -7]
    seed = _seed(_seed(seed, team), f"supplemental:{season}")
    # A run-first breakaway mix: three quarters of the tail from rushing and the
    # rest from completions, matching the era rather than a modern pass spread.
    run_tail = _percentile_pick(
        positive_runs, policy.run_tail_count, policy.run_tail_low, policy.run_tail_high
    )
    pass_tail = _percentile_pick(
        positive_passes, policy.pass_tail_count, policy.pass_tail_low, policy.pass_tail_high
    )
    breakaway = sorted([*run_tail, *pass_tail])
    qr_values = _percentile_pick(
        positive_runs, policy.qr_count, policy.qr_low, policy.qr_high
    )
    trapped = _percentile_pick(
        pass_losses, policy.trapped_count, policy.trapped_low, policy.trapped_high
    )
    rng = Random(seed)
    rng.shuffle(breakaway)
    rng.shuffle(qr_values)
    rng.shuffle(trapped)
    columns: dict[SupplementalColumn, dict[int, str]] = {}
    receipt: dict[str, Any] = {}
    for column, values, minimum in (
        (SupplementalColumn.BREAKAWAY, breakaway, 1),
        (SupplementalColumn.QUARTERBACK_RUN, qr_values, -10),
        (SupplementalColumn.QUARTERBACK_TRAPPED, trapped, -20),
    ):
        if column is SupplementalColumn.BREAKAWAY:
            fumble_location = max(
                1, round(mean(values) * policy.breakaway_fumble_mean_ratio)
            )
        else:
            fumble_location = -max(1, int(math.floor(abs(mean(values)))))
        tokens, detail = _column(
            column,
            values,
            seed=_seed(seed, column.value),
            minimum=minimum,
            fumble_location=fumble_location,
        )
        columns[column] = tokens
        detail["source_observations"] = len(values)
        receipt[column.value] = detail
    digest = hashlib.sha256(
        "".join(f"{c.value}:{sorted(v.values())}" for c, v in columns.items()).encode()
    ).hexdigest()
    receipt["derivation_sha256"] = digest
    receipt["policy"] = policy.policy_text
    return SupplementalDerivation(season, team, columns, receipt)
