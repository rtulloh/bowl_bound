"""A catch in the defender's own end zone offers touchback or return (Basic VI-13)."""

from dataclasses import replace

from bowl_bound.dice import DefensiveRoll, OffensiveRoll, ScriptedDice
from bowl_bound.models import NormalizedCell, Play, ResultKind, SpecialTeamsColumn
from bowl_bound.session import PlaySession
from tests.synthetic_teams import team_chart
from tests.test_models import provenance


def teams(*, return_yards: int = 12):
    """Interception a known 20 downfield; returns advance a fixed distance."""
    interception = NormalizedCell(ResultKind.INTERCEPTION, provenance(), yards=20)
    home = team_chart("Alpha Tech", plays={Play.NINE: interception})
    base = team_chart("Beta State")
    away = replace(
        base,
        special_teams=tuple(
            replace(row, cell=NormalizedCell(ResultKind.YARDS, provenance(), yards=return_yards))
            if row.column is SpecialTeamsColumn.INTERCEPTION_RETURN
            else row
            for row in base.special_teams
        ),
    )
    return home, away


def caught_in_end_zone(
    depth: int = 2, *, home_on_left: bool = True
) -> tuple[PlaySession, ScriptedDice]:
    """Offense a short distance from the defender's goal so the catch is in-zone."""
    home, away = teams()
    dice = ScriptedDice([OffensiveRoll(1, 2, 3), DefensiveRoll(1, 0)])
    session = PlaySession.new(home, away, seed=1, start_yards_to_goal=20 - depth)
    session.set_home_on_left(home_on_left)
    report = session.snap("9", "A", dice=dice)
    assert report.outcome == "interception_pending"
    return session, dice


def test_own_end_zone_interception_offers_a_touchback_up_front() -> None:
    session, _ = caught_in_end_zone()

    pending = session.view().pending

    assert pending is not None
    assert [choice.id for choice in pending.choices] == [
        "interception:return",
        "interception:touchback",
        "interception:decline",
    ]


def test_touchback_choice_resolves_without_consuming_a_return_roll() -> None:
    home, away = teams()
    sentinel = OffensiveRoll(2, 2, 2)
    dice = ScriptedDice([OffensiveRoll(1, 2, 3), DefensiveRoll(1, 0), sentinel])
    session = PlaySession.new(home, away, seed=1, start_yards_to_goal=18)
    session.snap("9", "A", dice=dice)

    report = session.decide("interception:touchback")

    assert report.outcome == "touchback"
    assert report.supported and not report.pending
    assert report.state_after is not None
    assert report.state_after.possession_name == "Beta State"
    assert report.state_after.spot == "own 20"
    assert dice.offensive() is sentinel
    assert session.view().pending is None


def test_a_field_interception_still_offers_only_return_or_incompletion() -> None:
    home, away = teams()
    session = PlaySession.new(home, away, seed=1, start_yards_to_goal=65)
    session.snap("9", "A", dice=ScriptedDice([OffensiveRoll(1, 2, 3), DefensiveRoll(1, 0)]))

    assert [choice.id for choice in session.view().pending.choices] == [
        "interception:return",
        "interception:decline",
    ]


def test_returning_from_the_end_zone_resolves_in_one_decision() -> None:
    home, away = teams(return_yards=12)
    dice = ScriptedDice([OffensiveRoll(1, 2, 3), DefensiveRoll(1, 0), OffensiveRoll(1, 1, 0)])
    session = PlaySession.new(home, away, seed=1, start_yards_to_goal=18)
    session.snap("9", "A", dice=dice)

    report = session.decide("interception:return")

    assert report.outcome == "defensive_recovery"
    assert report.supported and not report.pending
    # Two deep behind the goal; a 12-yard return reaches own 10.
    assert report.state_after is not None and report.state_after.yards_to_goal == 90
    assert session.view().pending is None


def test_pending_interception_moves_the_engine_ball_spot_to_the_catch() -> None:
    session, _ = caught_in_end_zone(depth=2)

    pending = session.view().pending

    # Home attacks right, so defending-own-end-zone catches draw at the right
    # end zone edge rather than leaving the ball at the pre-snap spot.
    assert pending is not None and pending.pending_ball_from_left is not None
    assert pending.pending_ball_from_left > 90


def test_pending_interception_spot_reflects_home_right_orientation() -> None:
    home_left, _ = caught_in_end_zone(depth=2)
    baseline = home_left.view().pending
    assert baseline is not None and baseline.pending_ball_from_left is not None
    home_right, _ = caught_in_end_zone(depth=2, home_on_left=False)
    reflected = home_right.view().pending
    assert reflected is not None
    assert reflected.pending_ball_from_left == 100 - baseline.pending_ball_from_left
