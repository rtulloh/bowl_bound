"""Synthetic onside-kick exclusions across source, generator, and consumers."""

from dataclasses import replace

import pytest

from bowl_bound.models import TeamChart
from tools.chartgen.empirical import empirical_vectors
from tools.chartgen.evidence import Event
from tools.chartgen.generate import generate_team
from tools.chartgen.refine import source_targets
from tools.chartgen.source_exposure import historical_exposure


def _sample_events() -> list[Event]:
    output = []
    for team, opponent, name in [("1", "2", "Cedar Valley"), ("2", "1", "Harbor Tech")]:
        for i in range(360):
            kind = ["rush", "rush", "complete", "complete", "incomplete", "sack"][i % 6]
            yards = (i % 19) - 3 if kind in {"rush", "complete"} else -6 if kind == "sack" else None
            output.append(
                Event(
                    2007,
                    f"g{i // 90}",
                    f"{team}-{i}",
                    team,
                    opponent,
                    name,
                    "Opponent",
                    kind,
                    yards,
                    fumble=i % 91 == 0,
                    fumble_team=team if i % 91 == 0 else None,
                    fumble_lost=i % 2 == 0 if i % 91 == 0 else None,
                )
            )
        for kind, yards in [
            ("punt", 42),
            ("kickoff", 60),
            ("field_goal", 35),
            ("pat", None),
            ("interception", None),
        ]:
            for i in range(30):
                output.append(
                    Event(
                        2007,
                        f"g{i // 8}",
                        f"{team}-{kind}-{i}",
                        team,
                        opponent,
                        name,
                        "Opponent",
                        kind,
                        yards,
                        return_yards=i % 17,
                        kick_good=i % 7 != 0,
                        fumble=False,
                        interception_yards=12 if kind == "interception" else None,
                    )
                )
    return output


def _cell_key(cell: object) -> tuple[object, ...]:
    return (
        cell.kind,
        cell.yards,
        cell.variable,
        cell.variable_multiplier,
        cell.priority,
        cell.out_of_bounds,
        cell.penalty,
        cell.chart_color,
        cell.provenance.original_text if cell.provenance is not None else None,
    )


def _special_signature(chart: TeamChart) -> list[tuple[object, ...]]:
    return [(record.column, record.roll, *_cell_key(record.cell)) for record in chart.special_teams]


def test_generate_team_excludes_onside_kicks_from_kickoff_and_return_charts() -> None:
    ordinary = _sample_events()
    contaminated = list(ordinary)
    for team, opponent, name in [("1", "2", "Cedar Valley"), ("2", "1", "Harbor Tech")]:
        for i in range(10):
            contaminated.append(
                Event(
                    2007,
                    "onside-game",
                    f"{team}-onside-{i}",
                    team,
                    opponent,
                    name,
                    "Opponent",
                    "kickoff",
                    0,
                    return_yards=0,
                    fumble=False,
                    kickoff_onside=True,
                )
            )
    expected, _, expected_manifest = generate_team(ordinary, "1", "Cedar Valley", 2007, seed=19)
    actual, _, actual_manifest = generate_team(contaminated, "1", "Cedar Valley", 2007, seed=19)
    assert _special_signature(actual) == _special_signature(expected)
    assert (
        actual_manifest["sparse_categories"]["kickoff"]
        == expected_manifest["sparse_categories"]["kickoff"]
    )


def test_generate_team_excludes_nonpositive_kickoff_distances() -> None:
    ordinary = _sample_events()
    contaminated = [
        *ordinary,
        Event(
            2007,
            "zero-kickoff-game",
            "zero-kickoff",
            "1",
            "2",
            "Cedar Valley",
            "Opponent",
            "kickoff",
            0,
        ),
    ]
    expected, _, expected_manifest = generate_team(ordinary, "1", "Cedar Valley", 2007, seed=19)
    actual, _, actual_manifest = generate_team(contaminated, "1", "Cedar Valley", 2007, seed=19)
    assert _special_signature(actual) == _special_signature(expected)
    assert (
        actual_manifest["sparse_categories"]["kickoff"]
        == expected_manifest["sparse_categories"]["kickoff"]
    )


def _consumer_events() -> list[Event]:
    base = Event(
        2007,
        "g0",
        "rush",
        "a",
        "b",
        "Cedar Valley",
        "Harbor Tech",
        "rush",
        4,
        fumble=False,
    )
    return [
        base,
        replace(base, event_id="complete", kind="complete", yards=8),
        replace(base, event_id="incomplete", kind="incomplete", yards=None),
        replace(base, event_id="normal-kick", kind="kickoff", yards=60),
        replace(base, event_id="onside-kick", kind="kickoff", yards=0, kickoff_onside=True),
        replace(
            base,
            event_id="normal-return",
            team="b",
            opponent="a",
            kind="kickoff",
            yards=None,
            return_yards=20,
        ),
        replace(
            base,
            event_id="onside-return",
            team="b",
            opponent="a",
            kind="kickoff",
            yards=None,
            return_yards=0,
            kickoff_onside=True,
        ),
    ]


def test_source_targets_and_historical_exposure_ignore_onside_kicks() -> None:
    events = _consumer_events()
    targets = source_targets(events, ["a"])
    assert targets["drawn_kickoff_yards"] == 60
    assert targets["drawn_kickoff_return_yards"] == 20
    exposure = historical_exposure(events, "a", {"g0"}, role="offense")["metrics"]
    assert exposure["drawn_kickoff_yards"]["source_events"] == 1
    assert exposure["drawn_kickoff_yards"]["source_mean"] == 60
    assert exposure["drawn_kickoff_return_yards"]["source_events"] == 1
    assert exposure["drawn_kickoff_return_yards"]["source_mean"] == 20


def test_empirical_special_team_evidence_excludes_onside_kicks() -> None:
    vectors = empirical_vectors(_consumer_events(), "a")
    ids = {event.event_id for event in vectors.special_teams if event.kind == "kickoff"}
    assert ids == {"normal-kick"}


@pytest.mark.parametrize("signal", ["narrative", "provider"])
def test_core_adapter_marks_onside_kickoffs_and_skips_return_fumble_linkage(
    signal: str,
) -> None:
    from tests.test_audit_espn_fumbles import return_pair
    from tools.chartgen.espn_core import normalize_game
    from tools.chartgen.espn_returns import link_return_fumbles

    rows = return_pair("kickoff")
    rows[0]["start"]["team"]["$ref"] = "https://example.test/teams/2"
    rows[1]["team"] = {"$ref": "https://example.test/teams/2"}
    if signal == "narrative":
        rows[0]["text"] = "Onside kick returned by Alex Example (CV) for 25 yards."
    else:
        rows[0]["kickoff_onside"] = True
    assert link_return_fumbles(rows) == []
    events, report = normalize_game(
        rows,
        season=2002,
        game_id="g1",
        teams={"1": "Cedar Valley", "2": "Harbor Tech"},
        source_sha256="a" * 64,
    )
    action, recovery = events
    assert action.kind == "kickoff" and action.kickoff_onside is True
    assert action.fumble is None and recovery.no_play is False
    assert report["return_fumbles"]["links"] == []


def test_core_adapter_reads_provider_flag_without_onside_narrative() -> None:
    from tools.chartgen.espn_core import normalize_game

    row = {
        "id": "g1p1",
        "sequenceNumber": "3",
        "type": {"id": "5", "text": "Kickoff"},
        "text": "Kickoff recovered by Cedar Valley.",
        "statYardage": 0,
        "kickoff_onside": True,
        "start": {"team": {"$ref": "https://example.test/teams/1"}, "down": 0, "distance": 0},
        "end": {"team": {"$ref": "https://example.test/teams/1"}},
        "period": {"number": 1},
        "clock": {"displayValue": "10:00"},
    }
    events, _ = normalize_game(
        [row],
        season=2002,
        game_id="g1",
        teams={"1": "Cedar Valley", "2": "Harbor Tech"},
        source_sha256="a" * 64,
    )
    assert len(events) == 1
    assert events[0].kickoff_onside is True and events[0].yards is None
