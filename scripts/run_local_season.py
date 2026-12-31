"""Play deterministic local seasons and save private engine/AI audit logs.

Run with ``python -m scripts.run_local_season`` from the repository root. Imported
historical teams and detailed reports are private; the runner is never used by CI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, fields, is_dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any, cast

from bowl_bound.cli import TeamCatalog, TeamEntry
from bowl_bound.coaching import BaselineCoach, CoachChoice, CoachObservation, safe_choice
from bowl_bound.coaching_audit import reconcile_period_scores
from bowl_bound.coaching_session import GameView, observe_game, observe_policy
from bowl_bound.game_state import Possession
from bowl_bound.models import TeamChart
from bowl_bound.overtime import OvertimeState
from bowl_bound.save_game import SavedGame, dumps_game, loads_game
from bowl_bound.statistics import summarize
from bowl_bound.team_csv import TeamFileMetadata
from bowl_bound.timing import QUARTER_SECONDS

DEFAULT_GAMES_PER_TEAM = 12
DEFAULT_MASTER_SEED = 20311031
MAX_GAME_ACTIONS = 1500
DEFAULT_OUTPUT = Path("private-data/local-season-audits")
AuditTeams = dict[str, tuple[TeamChart, TeamFileMetadata]]


@dataclass(frozen=True)
class OvertimeSeriesStart:
    """Engine-observed series boundary, retained separately from play outcomes."""

    report_number: int
    round_number: int
    series_number: int
    first_possession: str
    possession: str
    paired_tries: bool
    state: tuple[object, ...]


@dataclass(frozen=True)
class GameSpec:
    """One reproducible game in a generated season, not a historical fixture."""

    number: int
    season: int
    away_id: str
    home_id: str
    seed: int
    game_type: str = "regular"


def stable_seed(master_seed: int, identity: str) -> int:
    """Derive an order-independent seed without Python's randomized hash()."""
    digest = hashlib.sha256(
        f"bowl-bound-local-season-v1:{master_seed}:{identity}".encode()
    ).digest()
    return int.from_bytes(digest[:8], "big") & (2**63 - 1)


def _partial_regular_pairs(teams: tuple[str, ...], degree: int) -> list[tuple[str, str]]:
    """Build a simple degree-regular circulant graph for the remaining games."""
    count = len(teams)
    if degree == 0:
        return []
    pairs: set[tuple[str, str]] = set()
    for offset in range(1, degree // 2 + 1):
        for index, team in enumerate(teams):
            other = teams[(index + offset) % count]
            pairs.add(cast(tuple[str, str], tuple(sorted((team, other)))))
    if degree % 2:
        if count % 2:
            raise ValueError("team count and remaining games cannot form a balanced schedule")
        half = count // 2
        for index, team in enumerate(teams[:half]):
            pairs.add(cast(tuple[str, str], tuple(sorted((team, teams[index + half])))))
    if len(pairs) * 2 != count * degree:
        raise ValueError("could not construct a balanced round-robin schedule")
    return sorted(pairs)


def _orient_even_degree_edges(
    teams: tuple[str, ...], edges: list[tuple[str, str]]
) -> dict[int, tuple[str, str]]:
    """Orient each even-degree multigraph component with equal home/away counts."""
    adjacent: dict[str, list[tuple[int, str]]] = {team: [] for team in teams}
    for number, (left, right) in enumerate(edges):
        adjacent[left].append((number, right))
        adjacent[right].append((number, left))
    for entries in adjacent.values():
        entries.sort(reverse=True)

    used: set[int] = set()
    oriented: dict[int, tuple[str, str]] = {}
    while len(used) < len(edges):
        start = next(team for team in teams if any(edge not in used for edge, _ in adjacent[team]))
        stack: list[tuple[str, int | None]] = [(start, None)]
        circuit_teams: list[str] = []
        circuit_edges: list[int] = []
        while stack:
            team = stack[-1][0]
            while adjacent[team] and adjacent[team][-1][0] in used:
                adjacent[team].pop()
            if adjacent[team]:
                edge, other = adjacent[team].pop()
                used.add(edge)
                stack.append((other, edge))
            else:
                visited, incoming = stack.pop()
                circuit_teams.append(visited)
                if incoming is not None:
                    circuit_edges.append(incoming)
        path = list(reversed(circuit_teams))
        route_edges = list(reversed(circuit_edges))
        if len(path) != len(route_edges) + 1:
            raise ValueError("generated schedule orientation is inconsistent")
        for index, edge in enumerate(route_edges):
            oriented[edge] = (path[index], path[index + 1])
    return oriented


def build_schedule(
    entries: Iterable[TeamEntry], *, games_per_team: int, master_seed: int
) -> tuple[GameSpec, ...]:
    """Build an even home/away schedule for one season with stable game seeds."""
    teams = tuple(sorted(entries, key=lambda entry: entry.key))
    if (
        len(teams) < 2
        or len({entry.key for entry in teams}) != len(teams)
        or len({entry.season for entry in teams}) != 1
    ):
        raise ValueError("schedule requires at least two distinct teams from one season")
    if type(games_per_team) is not int or games_per_team < 2 or games_per_team % 2:
        raise ValueError("games per team must be a positive even number")
    if type(master_seed) is not int:
        raise TypeError("master seed must be an integer")

    keys = tuple(entry.key for entry in teams)
    cycles, remainder = divmod(games_per_team, len(keys) - 1)
    all_pairs = [(left, right) for index, left in enumerate(keys) for right in keys[index + 1 :]]
    edges = all_pairs * cycles + _partial_regular_pairs(keys, remainder)
    if len(edges) * 2 != len(keys) * games_per_team:
        raise ValueError("schedule does not contain the requested number of games")
    orientation = _orient_even_degree_edges(keys, edges)
    season = teams[0].season
    return tuple(
        GameSpec(
            number=index + 1,
            season=season,
            away_id=orientation[index][0],
            home_id=orientation[index][1],
            seed=stable_seed(
                master_seed,
                f"season={season}:game={index + 1}:{orientation[index][0]}@{orientation[index][1]}",
            ),
        )
        for index in range(len(edges))
    )


def validate_game(
    view: GameView,
    period_scores: tuple[tuple[int, int], ...],
    *,
    overtime_starts: tuple[OvertimeSeriesStart, ...] = (),
) -> None:
    """Reject unfinished games and reconcile scoring, statistics, and timing."""
    if not view.finished or view.phase != "final":
        raise ValueError("game did not reach the engine's final phase")
    if view.pending is not None or getattr(view, "untimed_down", False):
        raise ValueError("game ended with a pending decision or untimed down")
    if not view.log:
        raise ValueError("final game has no engine reports")
    if view.home == view.away:
        raise ValueError("home and away names must differ for score reconciliation")

    starts = {}
    expected_overtime = None
    regulation_end = max(
        (
            charge.play_number
            for charge in getattr(view, "timing_log", ())
            if charge.quarter == 4 and charge.after == 0
        ),
        default=0,
    )
    if overtime_starts and (
        not regulation_end
        or len(period_scores) < 5
        or sum(home for home, _ in period_scores[:4]) != sum(away for _, away in period_scores[:4])
    ):
        raise ValueError("overtime boundary requires completed, tied regulation")
    previous_start_number = regulation_end
    for start in overtime_starts:
        if expected_overtime is None:
            expected_overtime = OvertimeState(Possession(start.first_possession))
        if (
            start.report_number <= previous_start_number
            or start.report_number in starts
            or start.report_number > len(view.log)
            or start.round_number != expected_overtime.round_number
            or start.series_number != expected_overtime.series_number
            or start.first_possession != expected_overtime.first.value
            or start.possession != expected_overtime.offense.value
            or len(period_scores) < start.round_number + 4
        ):
            raise ValueError("invalid overtime series boundary evidence")
        starts[start.report_number] = start
        previous_start_number = start.report_number
        expected_overtime = expected_overtime.next_series()

    timing_log = getattr(view, "timing_log", ())
    touchdown_scorers = _touchdown_scorers(view)
    previous_state: tuple[object, ...] | None = None
    previous_report: object | None = None
    untimed_by_report: object | None = None
    report_numbers: set[int] = set()
    for number, report in enumerate(view.log, start=1):
        if report.number != number:
            raise ValueError("engine report numbering is not sequential")
        if not report.supported or report.pending:
            raise ValueError("engine log contains an unsupported or pending report")
        before = _state_facts(getattr(report, "state_before", None))
        after = _state_facts(getattr(report, "state_after", None), allow_missing=True)
        kickoff_reset = getattr(report, "called_play", None) in _KICKOFF_CALLS and (
            previous_report is None
            or (
                previous_state is not None
                and _ended_second_quarter(previous_report, timing_log, untimed_by=untimed_by_report)
            )
            or (
                previous_state is None
                and getattr(previous_report, "outcome", None) in _KICKOFF_AFTER_OUTCOMES
            )
        )
        overtime_start = starts.get(report.number)
        if overtime_start and (
            before != overtime_start.state
            or cast(tuple[object, ...], before)[0] != overtime_start.possession
        ):
            raise ValueError("overtime series evidence differs from report state")
        if previous_state is not None:
            connected = before == previous_state
        elif previous_report is not None:
            connected = _conversion_setup_after(previous_report, before, view, touchdown_scorers)
        else:
            connected = True
        if not connected and not kickoff_reset and overtime_start is None:
            raise ValueError("engine report state transition is disconnected")
        previous_state = after
        untimed_by_report = previous_report
        previous_report = report
        report_numbers.add(report.number)
        for entry in report.trace:
            if (
                entry.team not in {view.home, view.away}
                or not entry.section
                or not _valid_trace_roll(entry.roll)
                or not isinstance(entry.cell, str)
            ):
                raise ValueError("engine trace entry is incomplete")

    totals = {view.home: 0, view.away: 0}
    for event in view.scoring:
        if event.team not in totals or type(event.points) is not int or event.points < 0:
            raise ValueError("scoring ledger contains an invalid event")
        totals[event.team] += event.points
    if totals[view.home] != view.score.home or totals[view.away] != view.score.away:
        raise ValueError("scoring ledger does not reconcile to the final score")
    if view.statistics != summarize(report.statistics for report in view.log):
        raise ValueError("statistics do not reconcile to engine reports")
    reconcile_period_scores(period_scores, (view.score.home, view.score.away))

    expected_quarter = 1
    expected_remaining = QUARTER_SECONDS
    last_report_number = 0
    for charge in timing_log:
        if (
            charge.before - charge.after != min(charge.before, charge.seconds)
            or charge.after < 0
            or charge.seconds < 0
            or charge.play_number not in report_numbers
            or charge.play_number < last_report_number
        ):
            raise ValueError("timing log contains an invalid clock transition")
        last_report_number = charge.play_number
        if charge.quarter in range(1, 5):
            if charge.quarter == expected_quarter and charge.before == expected_remaining:
                expected_remaining = charge.after
                if expected_remaining == 0:
                    expected_quarter += 1
                    expected_remaining = QUARTER_SECONDS
            elif not (
                charge.quarter == expected_quarter - 1
                and charge.before == charge.after == charge.seconds == 0
            ):
                raise ValueError("timing log is not chronologically continuous")
        elif expected_quarter <= 4:
            raise ValueError("overtime timing started before regulation ended")
    if expected_quarter != 5:
        raise ValueError("regulation clock does not reconcile to four complete quarters")


def _state_facts(state: object, *, allow_missing: bool = False) -> tuple[object, ...] | None:
    """Validate the public live-field facts recorded around an engine report."""
    if state is None and allow_missing:
        return None
    if state is None:
        raise ValueError("engine report has no pre-action state")
    names = (
        "possession",
        "possession_name",
        "down",
        "yards_to_go",
        "yards_to_goal",
        "spot",
        "situation",
        "attacking",
        "ball_from_left",
        "first_down_from_left",
    )
    try:
        values = tuple(getattr(state, name) for name in names)
    except AttributeError as error:
        raise ValueError("engine report state is incomplete") from error
    possession, name, down, distance, to_goal, spot, situation, attacking, ball, first_down = values
    home_on_left = getattr(state, "home_on_left", True)
    if type(home_on_left) is not bool:
        raise ValueError("engine report state is invalid")
    if (
        possession not in {"home", "away"}
        or not all(isinstance(value, str) and value for value in (name, spot, situation))
        or type(down) is not int
        or down not in {1, 2, 3, 4}
        or type(distance) is not int
        or distance <= 0
        or type(to_goal) is not int
        or not 1 <= to_goal <= 99
        or attacking not in {"left", "right"}
        or type(ball) is not int
        or type(first_down) is not int
        or not all(0 <= value <= 100 for value in (ball, first_down))
    ):
        raise ValueError("engine report state is invalid")
    if not home_on_left:
        home = possession == "home"
        attacking = "right" if home else "left"
        ball = 100 - to_goal if home else to_goal
        first_down = ball + distance if home else ball - distance
        if not all(0 <= value <= 100 for value in (ball, first_down)):
            raise ValueError("engine report state is invalid")
    return possession, name, down, distance, to_goal, spot, situation, attacking, ball, first_down


_TOUCHDOWN_OUTCOMES = frozenset(
    {"touchdown", "offensive_touchdown", "defensive_touchdown", "return_touchdown"}
)
_KICKOFF_CALLS = frozenset({"Kickoff", "Onside kickoff"})
_KICKOFF_AFTER_OUTCOMES = frozenset(
    {
        "field_goal_good",
        "safety",
        "pat_good",
        "pat_missed",
        "two_point_good",
        "two_point_failed",
        "conversion_return",
    }
)


def _touchdown_scorers(view: GameView) -> dict[int, str]:
    """Map touchdown report numbers to the scoring team's name."""
    scorers: dict[int, str] = {}
    for event in view.scoring:
        play_number = getattr(event, "play_number", None)
        team = getattr(event, "team", None)
        if (
            type(play_number) is int
            and type(getattr(event, "points", None)) is int
            and event.points == 6
            and team in {view.home, view.away}
        ):
            scorers[play_number] = team
    return scorers


def _touchdown_scorer(
    report: object, view: GameView, touchdown_scorers: dict[int, str]
) -> tuple[str, str] | None:
    """Return the scoring side and team name when ``report`` is a touchdown."""
    outcome = getattr(report, "outcome", None)
    if outcome is not None and outcome not in _TOUCHDOWN_OUTCOMES:
        return None
    recorded = touchdown_scorers.get(getattr(report, "number", None))
    if recorded in {view.home, view.away}:
        return ("home" if recorded == view.home else "away"), recorded
    if outcome not in _TOUCHDOWN_OUTCOMES:
        return None
    before = getattr(report, "state_before", None)
    possession = getattr(before, "possession", None)
    name = getattr(before, "possession_name", None)
    if possession not in {"home", "away"} or not isinstance(name, str) or not name:
        return None
    if outcome in {"touchdown", "offensive_touchdown"}:
        return possession, name
    if outcome == "defensive_touchdown":
        other = "away" if possession == "home" else "home"
        return other, view.home if other == "home" else view.away
    return None


def _conversion_setup_after(
    previous: object,
    before: tuple[object, ...],
    view: GameView,
    touchdown_scorers: dict[int, str],
) -> bool:
    """Return whether a report begins the engine's try setup after a touchdown."""
    scorer = _touchdown_scorer(previous, view, touchdown_scorers)
    if scorer is None:
        return False
    side, name = scorer
    return before == _try_setup_facts(side, name)


def _try_setup_facts(side: str, name: str) -> tuple[object, ...]:
    """Return the engine's normalized two-point setup state facts for one side."""
    if side == "home":
        return ("home", name, 1, 2, 2, "opponent 2", "1st and Goal", "right", 98, 100)
    return ("away", name, 1, 2, 2, "opponent 2", "1st and Goal", "left", 2, 0)


def _ended_second_quarter(
    report: object,
    timing_log: Iterable[object],
    *,
    untimed_by: object | None = None,
) -> bool:
    """Return whether ``report`` ended the second quarter, including on an untimed down."""
    number = getattr(report, "number", None)
    if getattr(report, "extends_quarter", False):
        return False
    charges = tuple(timing_log)
    untimed_report_number = getattr(untimed_by, "number", None)
    extended_untimed_down = getattr(untimed_by, "extends_quarter", False) and any(
        getattr(charge, "play_number", None) == untimed_report_number
        and getattr(charge, "quarter", None) == 2
        and getattr(charge, "after", None) == 0
        for charge in charges
    )
    return any(
        getattr(charge, "play_number", None) == number
        and getattr(charge, "quarter", None) == 2
        and getattr(charge, "after", None) == 0
        and (
            getattr(charge, "before", 0) > 0
            or (getattr(charge, "before", None) == 0 and extended_untimed_down)
        )
        for charge in charges
    )


def _valid_trace_roll(roll: object) -> bool:
    """Check that structured faces and labeled dice reproduce the recorded total."""
    if not isinstance(roll, dict):
        return False
    faces, dice, total = roll.get("faces"), roll.get("dice"), roll.get("total")
    if (
        not isinstance(faces, list)
        or not faces
        or any(type(face) is not int for face in faces)
        or not isinstance(dice, list)
        or any(not isinstance(die, dict) for die in dice)
        or [die.get("face") for die in dice] != faces
        or type(total) is not int
    ):
        return False
    roles = [die.get("role") for die in dice]
    if roles == ["black", "white_one", "white_two"]:
        expected = faces[0] * 10 + faces[1] + faces[2]
    elif roles == ["red", "green"]:
        expected = faces[0] + faces[1]
    else:
        return False
    return expected == total


def run_games(
    schedule: Iterable[GameSpec],
    play_game: Callable[[GameSpec], dict[str, Any]],
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    """Run every independent matchup and retain failure records."""
    results = []
    specifications = tuple(schedule)
    for index, spec in enumerate(specifications, start=1):
        try:
            result: dict[str, Any] = play_game(spec)
        except Exception as error:
            result = {"status": "failed", "error": type(error).__name__}
        result.setdefault("spec", asdict(spec))
        if result.get("status") not in {"passed", "failed"}:
            result["status"] = "failed"
            result.setdefault("error", "InvalidResult")
        results.append(result)
        if progress is not None:
            progress(index, len(specifications), result)
    return results


def _json_value(value: Any) -> Any:
    """Convert engine dataclasses and enums into structured JSON values."""
    if is_dataclass(value):
        return {field.name: _json_value(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if value is None or type(value) in {str, int, float, bool}:
        return value
    raise TypeError("engine audit contains an unsupported value")


def _role(view: GameView, side: str, key: str) -> str:
    if view.pending is not None:
        return "decision"
    if view.phase == "clock_choice" or key.startswith("clock:"):
        return "clock"
    if view.state is not None and view.state.possession == side:
        if key in {action.key for action in view.actions.offense}:
            return "offense"
        if key in {action.key for action in view.actions.special}:
            return "special"
        return "action"
    if key in {action.key for action in view.actions.defense}:
        return "defense"
    return "special"


def _period_number(view: GameView) -> int:
    overtime = getattr(view, "overtime", None)
    if overtime is not None:
        return 4 + overtime.round_number
    clock = getattr(view, "clock", None)
    return clock.quarter if clock is not None else 1


def _period_for_score(before: GameView, after: GameView) -> int:
    """Return the period in which an action's scoring result occurred.

    An action can consume the last seconds of a quarter before it resolves a
    scoring result.  The post-action engine view is therefore authoritative
    for score attribution, rather than the period in which the action began.
    """
    del before
    return _period_number(after)


def _call_record(
    view: GameView,
    side: str,
    role: str,
    choice: CoachChoice,
    team_ids: dict[str, str],
) -> dict[str, Any]:
    observation = observe_game(view, side)
    return {
        "team_side": side,
        "team_id": team_ids[side],
        "role": role,
        "observation": asdict(observation),
        "choice": choice.key,
        "fallback": choice.fallback,
    }


def _audit_observation(view: GameView, side: str, coach: BaselineCoach) -> CoachObservation:
    """Use the same selected policy contract as SavedGame's automatic side."""
    return observe_policy(view, side, coach.version)


def _offense_choice(observation: CoachObservation, coach: BaselineCoach) -> CoachChoice:
    """Keep punts and other offered actions in the offense coach's legal menu."""
    legal = observation.offense + observation.special + observation.game_actions
    return safe_choice(coach.offense(observation), legal)


def _submit_offense_choice(
    game: SavedGame,
    side: str,
    observation: CoachObservation,
    choice: CoachChoice,
) -> CoachChoice | None:
    """Submit a scrimmage call, kick, or action through its engine-owned path."""
    if choice.key in observation.offense:
        _, _, _, computer_choice = game._coach_step_with_choice(side, choice.key)
        return computer_choice
    operation = "kick" if choice.key in observation.special else "action"
    game.coach_execute(side, operation, choice.key)
    return None


def _new_audit_game(
    spec: GameSpec, teams: AuditTeams, *, both_sides_policy: str | None = None
) -> SavedGame:
    """Construct an audit game with the same marker inputs as CLI/API games."""
    away, away_metadata = teams[spec.away_id]
    home, home_metadata = teams[spec.home_id]
    return SavedGame.new(
        home,
        away,
        home_id=spec.home_id,
        away_id=spec.away_id,
        seed=spec.seed,
        mode="regulation",
        game_type=spec.game_type,
        coach_seed=stable_seed(spec.seed, "engine-coach"),
        difficulty="hard" if both_sides_policy == "hard" else None,
        advanced_ii=False,
        home_privileges=home_metadata.defense_chart_markers,
        away_privileges=away_metadata.defense_chart_markers,
    )


def _audit_configuration(spec: GameSpec, teams: AuditTeams) -> dict[str, Any]:
    """Return the rules and chart-marker configuration recorded with an audit."""
    return {
        "engine_coach_policy": "baseline",
        "simulation_coach_policy": "baseline",
        "advanced_ii": False,
        "defense_chart_markers": {
            "home": list(teams[spec.home_id][1].defense_chart_markers),
            "away": list(teams[spec.away_id][1].defense_chart_markers),
        },
    }


def _play_one(
    spec: GameSpec,
    teams: AuditTeams,
    *,
    both_sides_policy: str | None = None,
    verify_replay: bool = False,
    resume_checkpoint: Callable[[SavedGame, Callable[[str], TeamChart]], SavedGame] | None = None,
) -> dict[str, Any]:
    """Play a complete regulation game through SavedGame's engine/coaching API."""
    if both_sides_policy not in {None, "hard", "baseline"}:
        raise ValueError("both-sides policy must be hard or baseline")
    team_ids = {"home": spec.home_id, "away": spec.away_id}
    coaches = {
        "home": BaselineCoach(stable_seed(spec.seed, "home-coach")),
        "away": BaselineCoach(stable_seed(spec.seed, "away-coach")),
    }
    game = _new_audit_game(spec, teams, both_sides_policy=both_sides_policy)
    if both_sides_policy is not None:
        # SavedGame owns the committed public-call history for both team roles.
        coaches = {side: game._coach for side in ("home", "away")}
    calls: list[dict[str, Any]] = []
    period_totals: dict[int, list[int]] = {quarter: [0, 0] for quarter in range(1, 5)}
    failure: str | None = None
    failure_detail: str | None = None
    checkpoint_verified = False
    final_replay_verified = False
    overtime_starts: list[OvertimeSeriesStart] = []
    previous_overtime_series: tuple[int, int] | None = None
    try:
        for _ in range(MAX_GAME_ACTIONS):
            view = game.view()
            if view.finished:
                break
            advanced = False
            for side in ("home", "away"):
                _, turn = game.coach_view(side)
                if turn.automatic:
                    cpu_side = "away" if side == "home" else "home"
                    _, _, _, choice = game._coach_step_with_choice(side)
                    if choice is not None:
                        calls.append(
                            _call_record(
                                view,
                                cpu_side,
                                _role(view, cpu_side, choice.key),
                                choice,
                                team_ids,
                            )
                        )
                    advanced = True
                    break
                if turn.human_role == "decision":
                    continue
                if turn.human_role in {"offense", "defense"}:
                    role = turn.human_role
                    observation = _audit_observation(view, side, coaches[side])
                    if role == "offense":
                        choice = _offense_choice(observation, coaches[side])
                        cpu_choice = _submit_offense_choice(game, side, observation, choice)
                        call_role = _role(view, side, choice.key)
                    else:
                        if not observation.defense:
                            continue
                        choice = safe_choice(
                            coaches[side].defense(observation), observation.defense
                        )
                        _, _, _, cpu_choice = game._coach_step_with_choice(side, choice.key)
                        call_role = role
                    calls.append(_call_record(view, side, call_role, choice, team_ids))
                    if cpu_choice is not None:
                        cpu_side = "away" if side == "home" else "home"
                        calls.append(
                            _call_record(
                                view,
                                cpu_side,
                                _role(view, cpu_side, cpu_choice.key),
                                cpu_choice,
                                team_ids,
                            )
                        )
                    advanced = True
                    break

                observation = _audit_observation(view, side, coaches[side])
                legal = observation.special + observation.game_actions
                if not legal:
                    continue
                choice = safe_choice(coaches[side].decision(observation), legal)
                operation = "kick" if choice.key in observation.special else "action"
                game.coach_execute(side, operation, choice.key)
                calls.append(_call_record(view, side, "special", choice, team_ids))
                advanced = True
                break
            if not advanced:
                raise ValueError("neither team has a legal automated action")
            after = game.view()
            if verify_replay and not checkpoint_verified and len(after.log) >= 25:

                def loader(key: str) -> TeamChart:
                    return teams[key][0]

                restored = (
                    resume_checkpoint(game, loader)
                    if resume_checkpoint is not None
                    else loads_game(dumps_game(game), loader)
                )
                if restored.view() != after:
                    raise ValueError("midgame save/load state diverged")
                game = restored
                if both_sides_policy is not None:
                    coaches = {side: game._coach for side in ("home", "away")}
                checkpoint_verified = True
            overtime = getattr(view, "overtime", None)
            if overtime is not None and len(after.log) > len(view.log):
                series = (overtime.round_number, overtime.series_number)
                if series != previous_overtime_series:
                    overtime_starts.append(
                        OvertimeSeriesStart(
                            len(view.log) + 1,
                            overtime.round_number,
                            overtime.series_number,
                            overtime.first_possession,
                            overtime.possession,
                            overtime.paired_tries,
                            cast(tuple[object, ...], _state_facts(view.state)),
                        )
                    )
                    previous_overtime_series = series
            score_delta = (
                after.score.home - view.score.home,
                after.score.away - view.score.away,
            )
            if any(points < 0 for points in score_delta):
                raise ValueError("score decreased during a period")
            period = period_totals.setdefault(_period_for_score(view, after), [0, 0])
            period[0] += score_delta[0]
            period[1] += score_delta[1]
        else:
            raise TimeoutError("game action limit reached")
        view = game.view()
        period_scores = tuple(
            cast(tuple[int, int], tuple(period_totals[key])) for key in sorted(period_totals)
        )
        validate_game(view, period_scores, overtime_starts=tuple(overtime_starts))
        if verify_replay:
            restored = loads_game(dumps_game(game), lambda key: teams[key][0])
            final_replay_verified = restored.view() == view
            if not checkpoint_verified or not final_replay_verified:
                raise ValueError("missing or divergent save/replay verification")
    except Exception as error:
        failure = type(error).__name__
        failure_detail = str(error)
        view = game.view()

    return {
        "status": "failed" if failure else "passed",
        "error": failure,
        "error_detail": failure_detail,
        "save_replay": {
            "requested": verify_replay,
            "checkpoint_verified": checkpoint_verified,
            "final_replay_verified": final_replay_verified,
        },
        "coaching_history": _json_value(cast(Any, game._coach).call_history())
        if hasattr(game._coach, "call_history")
        else [],
        "overtime_series_starts": _json_value(overtime_starts),
        "spec": asdict(spec),
        "teams": {"home": spec.home_id, "away": spec.away_id},
        "configuration": {
            **_audit_configuration(spec, teams),
            **(
                {
                    "both_sides_policy": getattr(game._coach, "policy", "baseline"),
                    "engine_coach_policy": getattr(game._coach, "policy", "baseline"),
                    "simulation_coach_policy": getattr(game._coach, "policy", "baseline"),
                }
                if both_sides_policy is not None
                else {}
            ),
        },
        "final": {
            "finished": view.finished,
            "phase": view.phase,
            "home_score": view.score.home,
            "away_score": view.score.away,
            "report_count": len(view.log),
            "statistics": _json_value(view.statistics),
            "scoring": _json_value(view.scoring),
            "clock": _json_value(cast(Any, view).clock) if hasattr(view, "clock") else None,
            "timing_log": _json_value(getattr(view, "timing_log", ())),
        },
        "period_scores": [
            {"period": period, "home": scores[0], "away": scores[1]}
            for period, scores in sorted(period_totals.items())
        ],
        "coaching_calls": calls,
        "engine_log": _json_value(view.log),
    }


def _field_goal_cell_kind(cell: object) -> str:
    """Classify one field-goal chart cell for audit coverage counts."""
    if type(cell) is not str:
        return "other"
    if cell.startswith("BK"):
        return "BK"
    if cell.startswith("F"):
        return "F"
    if cell == "NG":
        return "NG"
    if re.fullmatch(r"[\(\[]?-?\d+[\)\]]?\*?", cell):
        return "numeric"
    return "other"


def _field_goal_attempt(report: dict[str, Any]) -> tuple[str, str] | None:
    """Return the kicking side and final scouted FG cell, or ``None``."""
    scouted = [
        entry
        for entry in report.get("trace", ())
        if isinstance(entry, dict) and entry.get("section") == "field_goal"
    ]
    side = report.get("state_before", {}).get("possession")
    if not scouted or side not in {"home", "away"}:
        return None
    return side, cast(str, scouted[-1].get("cell"))


def _field_goal_summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize FG chart coverage without turning it into a balance claim."""
    outcomes = Counter({"good": 0, "missed": 0, "recovery": 0, "mishap_return": 0, "other": 0})
    cells: Counter[str] = Counter({"BK": 0, "F": 0, "NG": 0, "numeric": 0, "other": 0})
    by_team: dict[str, Counter[str]] = defaultdict(
        lambda: Counter(
            {
                "attempts": 0,
                "good": 0,
                "missed": 0,
                "recovery": 0,
                "mishap_return": 0,
                "other": 0,
                "BK": 0,
                "F": 0,
                "NG": 0,
                "numeric": 0,
            }
        )
    )
    outcome_labels = {
        "field_goal_good": "good",
        "field_goal_missed": "missed",
        "kick_recovery": "recovery",
        "blocked_kick_return": "mishap_return",
    }
    for result in results:
        if result["status"] != "passed":
            continue
        for report in result.get("engine_log", ()):
            attempt = _field_goal_attempt(report)
            if attempt is None:
                continue
            side, cell = attempt
            outcome = outcome_labels.get(cast(str, report.get("outcome")), "other")
            kind = _field_goal_cell_kind(cell)
            if (
                outcome == "other"
                and kind in {"BK", "F"}
                and report.get("outcome")
                in {
                    "return_touchdown",
                    "punt_return",
                }
            ):
                outcome = "mishap_return"
            outcomes[outcome] += 1
            cells[kind] += 1
            team = result["teams"].get(side)
            if team is not None:
                by_team[team]["attempts"] += 1
                by_team[team][outcome] += 1
                by_team[team][kind] += 1
    attempts = sum(outcomes.values())
    return {
        "attempts": attempts,
        "outcomes": dict(outcomes),
        "cells": dict(cells),
        "mishap_attempts": cells["BK"] + cells["F"],
        "by_team": {team: dict(counts) for team, counts in sorted(by_team.items())},
    }


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    standings: dict[str, dict[str, int]] = defaultdict(
        lambda: {"wins": 0, "losses": 0, "ties": 0, "points_for": 0, "points_against": 0}
    )
    calls: dict[tuple[str, str, int, str], Counter[str]] = defaultdict(Counter)
    fallbacks: Counter[tuple[str, str, int, str]] = Counter()
    for result in results:
        if result["status"] != "passed":
            continue
        home, away = result["teams"]["home"], result["teams"]["away"]
        home_score, away_score = result["final"]["home_score"], result["final"]["away_score"]
        for team, scored, allowed in (
            (home, home_score, away_score),
            (away, away_score, home_score),
        ):
            standing = standings[team]
            standing["points_for"] += scored
            standing["points_against"] += allowed
        if home_score == away_score:
            standings[home]["ties"] += 1
            standings[away]["ties"] += 1
        else:
            winner, loser = (home, away) if home_score > away_score else (away, home)
            standings[winner]["wins"] += 1
            standings[loser]["losses"] += 1
        for call in result["coaching_calls"]:
            obs = call["observation"]
            distance = obs["distance"]
            distance_band = (
                "1-3"
                if distance <= 3
                else "4-6"
                if distance <= 6
                else "7-10"
                if distance <= 10
                else "11+"
            )
            key = (call["team_id"], call["role"], obs["down"], distance_band)
            calls[key][call["choice"]] += 1
            fallbacks[key] += bool(call.get("fallback", False))
    field_goals = _field_goal_summary(results)
    return {
        "games": len(results),
        "passed": sum(result["status"] == "passed" for result in results),
        "failed": sum(result["status"] != "passed" for result in results),
        "fallbacks": sum(fallbacks.values()),
        "field_goals": {key: value for key, value in field_goals.items() if key != "by_team"},
        "field_goals_by_team": field_goals["by_team"],
        "standings": {team: standings[team] for team in sorted(standings)},
        "coaching_calls": [
            {
                "team_id": key[0],
                "role": key[1],
                "down": key[2],
                "distance_band": key[3],
                "calls": sum(choices.values()),
                "fallbacks": fallbacks[key],
                "choice_counts": dict(sorted(choices.items())),
            }
            for key, choices in sorted(calls.items())
        ],
        "note": (
            "Generated games and play choices are audit evidence, not historical results "
            "or balance verdicts."
        ),
    }


def _private_run_dir(output_root: Path, master_seed: int) -> Path:
    private_root = (Path.cwd() / "private-data").absolute()
    output_root = output_root.absolute()
    if private_root not in output_root.parents:
        raise ValueError("audit output must remain below private-data/")
    if any(path.is_symlink() for path in (output_root, *output_root.parents)):
        raise ValueError("audit output paths must not use symlinks")
    output_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = output_root / f"season-{stamp}-{time.time_ns() % 1_000_000:06d}-seed-{master_seed}"
    run_dir.mkdir(mode=0o700)
    return run_dir


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2, sort_keys=True, ensure_ascii=False)
        output.write("\n")


def run_local_season(
    seasons_root: Path,
    *,
    games_per_team: int = DEFAULT_GAMES_PER_TEAM,
    master_seed: int = DEFAULT_MASTER_SEED,
    output_root: Path = DEFAULT_OUTPUT,
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
    seasons_selected: set[int] | None = None,
    teams_selected: set[str] | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Play readable same-season team groups and write private full-game logs.

    ``seasons_selected``/``teams_selected`` narrow the cohort explicitly so an
    audit can exclude a private or unreadable local team. The ordinary full run
    remains fail-closed when any discovered bundle cannot be loaded.
    """
    catalog = TeamCatalog(seasons_root)
    discovered = catalog.teams()
    if catalog.problems:
        raise ValueError("one or more local team bundles could not be loaded")
    if seasons_selected is not None and not seasons_selected:
        raise ValueError("at least one season must be selected")
    selected = [
        entry
        for entry in discovered
        if (seasons_selected is None or entry.season in seasons_selected)
        and (teams_selected is None or entry.key in teams_selected)
    ]
    if teams_selected is not None:
        known = {entry.key for entry in discovered}
        missing = sorted(teams_selected - known)
        if missing:
            raise ValueError(f"selected teams are not discoverable: {missing[0]}")
        seasons = {key.split("/")[0] for key in teams_selected}
        if seasons_selected is not None and seasons != {str(season) for season in seasons_selected}:
            raise ValueError("selected teams must belong to the one selected season")
    entries = tuple(selected)
    groups: dict[int, list[TeamEntry]] = defaultdict(list)
    for entry in entries:
        groups[entry.season].append(entry)
    scheduled = [
        spec
        for season in sorted(groups)
        if len(groups[season]) >= 2
        for spec in build_schedule(
            groups[season], games_per_team=games_per_team, master_seed=master_seed
        )
    ]
    if not scheduled:
        raise ValueError("no season contains at least two readable local teams")
    teams = {entry.key: catalog.load_with_metadata(entry.key) for entry in entries}
    results = run_games(scheduled, lambda spec: _play_one(spec, teams), progress)
    summary = _summary(results)
    run_dir = _private_run_dir(output_root, master_seed)
    for result in results:
        spec = result["spec"]
        path = run_dir / f"game-{spec['season']}-{spec['number']:04d}.json"
        _write_json(path, result)
    manifest = {
        "schema_version": 1,
        "master_seed": master_seed,
        "games_per_team": games_per_team,
        "team_ids": [entry.key for entry in entries],
        "seasons": sorted(groups),
        "summary": summary,
        "game_logs": [
            f"game-{result['spec']['season']}-{result['spec']['number']:04d}.json"
            for result in results
        ],
    }
    _write_json(run_dir / "summary.json", manifest)
    return run_dir, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", type=Path, default=Path("seasons"))
    parser.add_argument("--games-per-team", type=int, default=DEFAULT_GAMES_PER_TEAM)
    parser.add_argument("--seed", type=int, default=DEFAULT_MASTER_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--season",
        type=int,
        action="append",
        help="limit to one season (repeatable); default is every readable season",
    )
    parser.add_argument(
        "--team",
        action="append",
        help="limit to an exact season/slug team ID (repeatable); implies its season",
    )
    args = parser.parse_args(argv)

    def show_progress(index: int, total: int, result: dict[str, Any]) -> None:
        spec = result["spec"]
        final = result.get("final", {})
        print(
            f"[{index}/{total}] {result['status']} {spec['season']}: "
            f"{spec['away_id']} @ {spec['home_id']} "
            f"({final.get('away_score', '?')}-{final.get('home_score', '?')})",
            flush=True,
        )

    try:
        run_dir, summary = run_local_season(
            args.seasons,
            games_per_team=args.games_per_team,
            master_seed=args.seed,
            output_root=args.output,
            progress=show_progress,
            seasons_selected=set(args.season) if args.season else None,
            teams_selected=set(args.team) if args.team else None,
        )
    except (OSError, ValueError) as error:
        print(f"Local season audit failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Local season audit: {summary['passed']}/{summary['games']} games passed; "
        f"{summary['failed']} failed. Private logs: {run_dir}"
    )
    goals = summary["field_goals"]
    print(
        f"  FG attempts: {goals['attempts']} | BK {goals['cells']['BK']} | "
        f"F {goals['cells']['F']} | NG {goals['cells']['NG']} | "
        f"numeric {goals['cells']['numeric']} | other {goals['cells']['other']}"
    )
    for result in summary["standings"]:
        record = summary["standings"][result]
        print(
            f"  {result}: {record['wins']}-{record['losses']}-{record['ties']} "
            f"PF {record['points_for']} PA {record['points_against']}"
        )
    return int(summary["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
