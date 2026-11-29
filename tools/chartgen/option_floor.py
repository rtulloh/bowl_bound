"""Owner-directed Option SOP/BLP floor for generated offense charts.

The floor is gameplay policy, not historical evidence. It applies only to the
Option column and preserves any source-supported branch cells already present.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from bowl_bound.models import (
    BoundingBox,
    ChartColor,
    NormalizedCell,
    OffensiveCell,
    Play,
    Priority,
    Provenance,
    ResultKind,
    TeamChart,
)
from bowl_bound.normalization import CELL_LEGEND

from .generate import offensive_weights

POLICY = "owner-requested-option-sop-blp-floor-v1"
MINIMUM_CELLS = {"SOP": 1, "BLP": 1}
_BRANCH_KIND = {
    "SOP": ResultKind.SPRINT_OUT_PASS,
    "BLP": ResultKind.BOOTLEG_PASS,
}
_TOKEN = {"SOP": "SOP", "BLP": "BLP"}


@dataclass(frozen=True)
class FloorCell:
    """One generated branch row and its explicit non-observation provenance."""

    branch: str
    row: int
    cell: NormalizedCell


def _branch_provenance(prior: Provenance, branch: str, row: int) -> Provenance:
    token = _TOKEN[branch]
    return replace(
        prior,
        page=row,
        bounding_box=BoundingBox(0.0, float(row), 1.0, float(row + 1)),
        original_text=f"{token} [{POLICY}]",
        rgb_color=CELL_LEGEND[ChartColor.WHITE].rgb_color,
    )


def _branch_cell(prior: Provenance, branch: str, row: int) -> NormalizedCell:
    return NormalizedCell(
        _BRANCH_KIND[branch],
        _branch_provenance(prior, branch, row),
        priority=Priority.NORMAL,
        chart_color=ChartColor.WHITE,
    )


def _available_rows(records: Sequence[OffensiveCell], weights: Mapping[int, int]) -> list[int]:
    """Return ordinary numeric Option rows, never an existing special result."""
    return sorted(
        (r.roll for r in records if r.cell.kind in {ResultKind.YARDS, ResultKind.NO_CHANGE}),
        key=lambda row: (weights[row], row),
    )


def add_branch_floor(
    chart: TeamChart,
    *,
    source_supported: Mapping[str, Mapping[str, object]] | None = None,
) -> tuple[TeamChart, dict[str, Any]]:
    """Add one low-mass SOP and BLP to an Option column lacking either branch.

    Source-supported special rows are not replaced. The floor uses the lightest
    ordinary Option rows, so it consumes only one or two physical faces per
    branch rather than moving a large block of ordinary run outcomes.
    """
    records = [r for r in chart.offense if r.play is Play.FIVE]
    if not records:
        raise ValueError("Option floor requires an offensive Play 5 column")
    weights = offensive_weights()
    present = {
        branch: sum(r.cell.kind is kind for r in records) for branch, kind in _BRANCH_KIND.items()
    }
    missing = [branch for branch, count in present.items() if count < MINIMUM_CELLS[branch]]
    if not missing:
        return chart, {
            "policy": POLICY,
            "changed": [],
            "present": present,
            "requested_cells": dict(MINIMUM_CELLS),
        }
    rows = _available_rows(records, weights)
    if len(rows) < len(missing):
        raise ValueError("Option floor has too few ordinary rows")
    selected = dict(zip(missing, rows[: len(missing)], strict=True))
    replacements = {
        row: _branch_cell(next(r.cell.provenance for r in records if r.roll == row), branch, row)
        for branch, row in selected.items()
    }
    changed = []
    result = []
    for record in chart.offense:
        if record.play is Play.FIVE and record.roll in replacements:
            cell = replacements[record.roll]
            changed.append(
                {
                    "row": record.roll,
                    "branch": cell.kind.value,
                    "prior_kind": record.cell.kind.value,
                    "prior_yards": record.cell.yards,
                    "reason": "owner-floor",
                }
            )
            result.append(replace(record, cell=cell))
        else:
            result.append(record)
    report = {
        "policy": POLICY,
        "changed": changed,
        "present_before": present,
        "requested_cells": dict(MINIMUM_CELLS),
        "represented_mass": {
            branch: sum(weights[row] for row in selected if selected[row] == branch)
            for branch in missing
        },
        "source_supported": dict(source_supported or {}),
    }
    return replace(chart, offense=tuple(result)), report


def branch_counts(chart: TeamChart) -> dict[str, int]:
    """Return physical branch cells in the Option column, independent of prose."""
    records = [r for r in chart.offense if r.play is Play.FIVE]
    return {
        branch: sum(r.cell.kind is kind for r in records) for branch, kind in _BRANCH_KIND.items()
    }


def require_branch_floor(chart: TeamChart, key: str) -> dict[str, int]:
    """Raise when a generated chart lacks the legal owner-floor branches."""
    counts = branch_counts(chart)
    for branch, minimum in MINIMUM_CELLS.items():
        if counts[branch] < minimum:
            raise ValueError(f"{key}: Option {branch} floor is missing")
    return counts
