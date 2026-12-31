"""Sparse special-teams evidence resolution uses only declared source facts."""

import json
from pathlib import Path

import pytest

from bowl_bound.models import ResultKind, SpecialTeamsColumn
from tools.chartgen.generate import generate_team
from tools.chartgen.sparse_special import (
    BASELINE_PENALTIES,
    SparseSpecialEvidence,
    SparseSpecialPolicy,
    SparseSpecialSource,
    _cell_provenance_tier,
    _field_goal_tokens,
    _represented_mean,
    _spacing_penalty,
    build_sparse_special,
)

ROOT = Path(__file__).resolve().parents[2]
PACK_1984 = ROOT / "tools/chartgen/sources/1984-source-pack.json"


def _source() -> SparseSpecialSource:
    return SparseSpecialSource(
        season=1972,
        teams={
            "1": SparseSpecialEvidence(
                team="1",
                columns=_columns(punt_yards=1720, fg_made=12, return_yards=420),
                variation_seed=1,
            ),
            "2": SparseSpecialEvidence(
                team="2",
                columns=_columns(punt_yards=1500, fg_made=8, return_yards=290),
                variation_seed=2,
            ),
        },
    )


def _columns(*, punt_yards: int, fg_made: int, return_yards: int) -> dict:
    return {
        SpecialTeamsColumn.PUNT: {
            "tier": "measured-season-aggregate",
            "count": 40,
            "total_yards": punt_yards,
            "sources": ["source:a"],
        },
        SpecialTeamsColumn.FIELD_GOAL: {
            "tier": "measured-season-aggregate",
            "made": fg_made,
            "attempts": 34,
            "sources": ["source:b"],
        },
        SpecialTeamsColumn.PUNT_RETURN: {
            "tier": "measured-season-aggregate",
            "count": 34,
            "total_yards": return_yards,
            "sources": ["source:c"],
        },
    }


def _column_tokens(result, column: SpecialTeamsColumn) -> dict[int, str]:
    return {cell.roll: _token(cell.cell) for cell in result.cells if cell.column is column}


def _token(cell) -> str:
    if cell.kind is ResultKind.YARDS:
        return str(cell.yards)
    if cell.kind is ResultKind.FUMBLE:
        return f"F {'-' if (cell.yards or 0) < 0 else '+'} {abs(cell.yards or 0)}"
    if cell.kind is ResultKind.BLOCKED_KICK:
        return f"BK {cell.yards}"
    if cell.kind is ResultKind.TOUCHDOWN:
        return "TD"
    return cell.kind.value


def test_observed_team_order_and_mishap_floor_survive_quantization() -> None:
    first, report = build_sparse_special(_source(), "1", seed=7)
    second, _ = build_sparse_special(_source(), "2", seed=7)
    first_punt = sum(
        cell.cell.yards or 0 for cell in first.cells if cell.column is SpecialTeamsColumn.PUNT
    )
    second_punt = sum(
        cell.cell.yards or 0 for cell in second.cells if cell.column is SpecialTeamsColumn.PUNT
    )
    assert first_punt > second_punt
    for result in (first, second):
        fg = [cell for cell in result.cells if cell.column is SpecialTeamsColumn.FIELD_GOAL]
        assert sum(cell.cell.kind is ResultKind.BLOCKED_KICK for cell in fg) >= 1
        assert sum(cell.cell.kind is ResultKind.FUMBLE for cell in fg) >= 1
        assert not any(cell.cell.kind is ResultKind.YARDS and cell.cell.yards == 0 for cell in fg)
    assert report.columns["field_goal"]["tier"] == "measured-season-aggregate"
    assert report.columns["field_goal"]["shape_prior"]


def test_baseline_spice_covers_every_kick_column() -> None:
    result, report = build_sparse_special(_source(), "1", seed=7)
    punt = _column_tokens(result, SpecialTeamsColumn.PUNT)
    assert any(token.startswith("BK") for token in punt.values())
    kickoff = _column_tokens(result, SpecialTeamsColumn.KICKOFF)
    assert any(token.startswith("F") for token in kickoff.values())
    for column in (
        SpecialTeamsColumn.KICKOFF_RETURN,
        SpecialTeamsColumn.PUNT_RETURN,
        SpecialTeamsColumn.INTERCEPTION_RETURN,
    ):
        tokens = _column_tokens(result, column)
        assert any(token.startswith("F") for token in tokens.values())
        assert "TD" in tokens.values()
    assert report.columns["punt_return"]["event_sources"]["fumble"] == "owner-baseline"
    assert report.columns["punt_return"]["event_sources"]["touchdown"] == "owner-baseline"


def test_baseline_field_goal_mishaps_keep_owner_baseline_provenance() -> None:
    source = SparseSpecialSource(
        season=1984,
        teams={"Alpha": SparseSpecialEvidence(team="Alpha")},
        baseline_id="bb-1984-test-v1",
    )
    result, report = build_sparse_special(source, "Alpha", seed=1984)
    field_goal = report.columns["field_goal"]
    tokens = _column_tokens(result, SpecialTeamsColumn.FIELD_GOAL)
    blocked = next(token for token in tokens.values() if token.startswith("BK"))
    fumble = next(token for token in tokens.values() if token.startswith("F "))
    numeric = next(token for token in tokens.values() if token.lstrip("+-").isdigit())

    assert field_goal["event_sources"] == {
        "blocked": "owner-baseline",
        "fumble": "owner-baseline",
    }
    assert _cell_provenance_tier(field_goal, blocked) == "owner-baseline"
    assert _cell_provenance_tier(field_goal, fumble) == "owner-baseline"
    assert _cell_provenance_tier(field_goal, numeric) == "modeled-era-prior"


def test_sparse_policy_field_goal_search_ceiling_defaults_to_scale_one() -> None:
    assert SparseSpecialPolicy().field_goal_search_ceiling == 1.0
    mapping = SparseSpecialPolicy.from_mapping({"field_goal_search_ceiling": 1000})
    assert mapping.field_goal_search_ceiling == 1000


@pytest.mark.parametrize(
    "value",
    (0, 0.5, -1, None, 1e308, float("nan"), float("inf"), "1000", True),
)
def test_sparse_policy_rejects_invalid_field_goal_search_ceiling(value: object) -> None:
    with pytest.raises(ValueError, match="field-goal search ceiling"):
        SparseSpecialPolicy(field_goal_search_ceiling=value)


@pytest.mark.parametrize(
    ("target", "expected"),
    (
        (0.77, 0.770093896713615),
        (0.83, 0.8319718309859154),
        (1.0, 1.0),
    ),
)
def test_field_goal_tokens_search_ceiling_fits_high_targets(target: float, expected: float) -> None:
    made = round(target * 213)
    _, _, default = _field_goal_tokens(
        made=made,
        attempts=216,
        blocked=None,
        fumbled=None,
        seed=1,
        shape_prior="bb-test",
    )
    _, _, fitted = _field_goal_tokens(
        made=made,
        attempts=216,
        blocked=None,
        fumbled=None,
        seed=1,
        shape_prior="bb-test",
        search_ceiling=1000.0,
    )

    assert default["numeric_rate"] == pytest.approx(0.6080751173708919)
    assert fitted["numeric_rate"] == pytest.approx(expected, abs=1e-9)


def test_sparse_policy_search_ceiling_applies_to_measured_field_goals() -> None:
    columns = {
        SpecialTeamsColumn.FIELD_GOAL: {
            "tier": "measured-season-aggregate",
            "made": 10,
            "attempts": 13,
            "sources": ["source:a"],
        }
    }
    default_source = SparseSpecialSource(
        season=1984,
        teams={"Alpha": SparseSpecialEvidence(team="Alpha", columns=columns)},
        baseline_id="bb-1984-test-v1",
    )
    fitted_source = SparseSpecialSource(
        season=1984,
        teams={"Alpha": SparseSpecialEvidence(team="Alpha", columns=columns)},
        baseline_id="bb-1984-test-v1",
        policy=SparseSpecialPolicy(
            baseline_id="bb-1984-test-v1",
            field_goal_search_ceiling=1000.0,
        ),
    )

    _, default_report = build_sparse_special(default_source, "Alpha", seed=7)
    _, fitted_report = build_sparse_special(fitted_source, "Alpha", seed=7)

    assert default_report.columns["field_goal"]["represented_make_rate"] == pytest.approx(
        0.6135185185185185
    )
    assert fitted_report.columns["field_goal"]["represented_make_rate"] == pytest.approx(
        0.7818055555555554
    )


def test_sparse_policy_search_ceiling_applies_to_baseline_field_goals() -> None:
    default_source = SparseSpecialSource(
        season=1984,
        teams={"Alpha": SparseSpecialEvidence(team="Alpha")},
        baseline_id="bb-1984-test-v1",
        policy=SparseSpecialPolicy(
            baseline_id="bb-1984-test-v1",
            prior_field_goal_rate=0.83,
        ),
    )
    fitted_source = SparseSpecialSource(
        season=1984,
        teams={"Alpha": SparseSpecialEvidence(team="Alpha")},
        baseline_id="bb-1984-test-v1",
        policy=SparseSpecialPolicy(
            baseline_id="bb-1984-test-v1",
            prior_field_goal_rate=0.83,
            field_goal_search_ceiling=1000.0,
        ),
    )

    _, default_report = build_sparse_special(default_source, "Alpha", seed=7)
    _, fitted_report = build_sparse_special(fitted_source, "Alpha", seed=7)

    assert default_report.columns["field_goal"]["represented_make_rate"] == pytest.approx(
        0.6135185185185184
    )
    assert fitted_report.columns["field_goal"]["represented_make_rate"] == pytest.approx(
        0.8643055555555554
    )


def test_1984_source_pack_approves_publication_and_enables_field_goal_search_ceiling() -> None:
    payload = json.loads(PACK_1984.read_text(encoding="utf-8"))
    policy = SparseSpecialPolicy.from_mapping(payload["generation"]["sparse_policy"])

    assert policy.field_goal_search_ceiling == 1000
    assert payload["publication"]["approved_for_release"] is True
    assert payload["publication"]["raw_sources_excluded"] is True


def test_every_kick_column_has_a_penalty_outcome() -> None:
    result, report = build_sparse_special(_source(), "1", seed=7)
    for column, tokens in BASELINE_PENALTIES.items():
        cells = [cell.cell for cell in result.cells if cell.column is column]
        assert any(cell.kind is ResultKind.PENALTY for cell in cells), column
        assert report.columns[column.value]["penalty_source"] == "owner-baseline"
        assert report.columns[column.value]["penalties"] == list(tokens)


def test_measured_column_requires_a_source_and_unknown_is_not_zero() -> None:
    with pytest.raises(ValueError, match="source"):
        build_sparse_special(
            SparseSpecialSource(
                season=1972,
                teams={
                    "1": SparseSpecialEvidence(
                        team="1",
                        columns={
                            SpecialTeamsColumn.PUNT: {
                                "tier": "measured-season-aggregate",
                                "count": 20,
                                "total_yards": 800,
                            }
                        },
                    )
                },
            ),
            "1",
        )
    with pytest.raises(ValueError, match="positive"):
        build_sparse_special(
            SparseSpecialSource(
                season=1972,
                teams={
                    "1": SparseSpecialEvidence(
                        team="1",
                        columns={
                            SpecialTeamsColumn.PUNT: {
                                "tier": "measured-season-aggregate",
                                "count": 0,
                                "total_yards": 0,
                                "sources": ["source:a"],
                            }
                        },
                    )
                },
            ),
            "1",
        )


def test_missing_column_is_explicit_shared_baseline_not_measured_team_bytes() -> None:
    _, report = build_sparse_special(_source(), "1", seed=7)
    kickoff = report.columns["kickoff"]
    assert kickoff["tier"] == "modeled-era-prior"
    assert kickoff["sources"] == []
    assert kickoff["shape_prior"] == "bb-1972-special-baseline-v1"


def test_attempts_only_field_goals_use_a_named_modeled_rate() -> None:
    source = SparseSpecialSource(
        season=1972,
        teams={
            "1": SparseSpecialEvidence(
                team="1",
                columns={
                    SpecialTeamsColumn.FIELD_GOAL: {
                        "tier": "measured-season-aggregate",
                        "attempts": 29,
                        "sources": ["source:is"],
                    }
                },
            )
        },
    )
    result, report = build_sparse_special(source, "1", seed=7)
    fg = report.columns["field_goal"]
    assert fg["tier"] == "partially-modeled"
    assert fg["rate_source"] == "era-prior"
    assert fg["observed_counts"] == {"attempts": 29, "made": None}
    assert any("makes unknown" in warning for warning in report.warnings)
    column = [cell.cell for cell in result.cells if cell.column is SpecialTeamsColumn.FIELD_GOAL]
    assert sum(cell.kind is ResultKind.BLOCKED_KICK for cell in column) >= 1
    assert sum(cell.kind is ResultKind.FUMBLE for cell in column) >= 1


def test_average_only_return_record_is_partially_modeled() -> None:
    source = SparseSpecialSource(
        season=1972,
        teams={
            "1": SparseSpecialEvidence(
                team="1",
                columns={
                    SpecialTeamsColumn.KICKOFF_RETURN: {
                        "tier": "measured-season-aggregate",
                        "average": 26.06,
                        "sources": ["source:is"],
                    }
                },
            )
        },
    )
    _, report = build_sparse_special(source, "1", seed=7)
    column = report.columns["kickoff_return"]
    assert column["tier"] == "partially-modeled"
    assert column["requested_mean"] == pytest.approx(26.06)
    assert column["observed_counts"] == {"count": None, "total_yards": None}


def test_spacing_spreads_nonpositive_results_and_reports_mass() -> None:
    result, report = build_sparse_special(_source(), "1", seed=7)
    tokens = _column_tokens(result, SpecialTeamsColumn.KICKOFF_RETURN)
    long_runs, worst_run, bottom_ten_bad = _spacing_penalty(tokens)
    assert bottom_ten_bad <= 5
    spacing = report.columns["kickoff_return"]["spacing"]
    assert spacing["bottom_ten_bad"] == bottom_ten_bad
    assert spacing["worst_bad_run"] <= 3
    assert spacing["bottom_ten_negative"] <= 5
    represented, numeric_mass = _represented_mean(tokens)
    assert represented == report.columns["kickoff_return"]["represented_mean"]
    assert numeric_mass == report.columns["kickoff_return"]["represented_numeric_mass"]
    assert 0 < numeric_mass < 216


def test_represented_mean_recomputes_after_special_rows_replace_numeric() -> None:
    _, report = build_sparse_special(_source(), "1", seed=7)
    for column in SpecialTeamsColumn:
        entry = report.columns[column.value]
        assert "spacing" in entry, column
        assert entry["spacing"]["worst_bad_run"] <= 3, column
        if "represented_numeric_mass" in entry:
            assert 0 < entry["represented_numeric_mass"] < 216, column
            assert entry["represented_mean"] is not None, column


def test_teams_do_not_serialize_to_identical_prior_columns() -> None:
    first, _ = build_sparse_special(_source(), "1", seed=7)
    second, _ = build_sparse_special(_source(), "2", seed=7)
    for column in SpecialTeamsColumn:
        assert _column_tokens(first, column) != _column_tokens(second, column)


def test_generate_team_uses_sparse_path_only_without_special_pbp() -> None:
    from tests.chartgen.test_generation import events

    ordinary = [
        event
        for event in events.__wrapped__()
        if event.kind not in {"punt", "kickoff", "field_goal", "pat", "interception"}
    ]
    chart, _, manifest = generate_team(
        ordinary,
        "1",
        "Cedar Valley",
        2007,
        seed=19,
        sparse_special=SparseSpecialSource(season=2007, teams={}),
    )
    assert manifest["special_evidence"]["punt"]["tier"] == "modeled-era-prior"
    assert len(chart.special_teams) == 6 * 30


@pytest.mark.parametrize("prior", (0.0, 1.0))
def test_baseline_field_goal_variation_clamps_endpoint_priors(prior: float) -> None:
    for variation_seed in range(1, 13):
        source = SparseSpecialSource(
            season=1984,
            teams={"Alpha": SparseSpecialEvidence(team="Alpha", variation_seed=variation_seed)},
            baseline_id="bb-1984-test-v1",
            policy=SparseSpecialPolicy(
                baseline_id="bb-1984-test-v1",
                prior_field_goal_rate=prior,
            ),
        )
        _, report = build_sparse_special(source, "Alpha", seed=1984)
        requested = report.columns["field_goal"]["requested_make_rate"]
        assert 0.0 <= requested <= 1.0
