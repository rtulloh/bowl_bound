"""Versioned, private JSON saves, inspired by Paydirt's local-team save workflow.

Replaying fixed commands with observed rolls reconstructs engine-owned continuations
(including kick callbacks). No Python objects/code or chart contents are deserialized.
"""

import hashlib
import json
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from random import Random
from secrets import randbits
from threading import RLock
from typing import Any

from .chart_view import ChartBook, chart_book
from .coaching import (
    BaselineCoach,
    CoachChoice,
    FourthDownGuidance,
    field_goal_attempt_distance,
    public_fourth_down_call,
)
from .coaching_session import CoachingTurn, plan_turn
from .commentary import narrate_report
from .dice import DefensiveRoll, DiceSequenceError, OffensiveRoll, RandomDice, ScriptedDice
from .models import TeamChart
from .regulation import RegulationGame, RegulationView
from .resolution import ChartResolutionError
from .return_recovery import GOAL_LINE
from .roster import Roster, RosterFormatError, load_roster
from .session import (
    DEFENSE_LABELS,
    BoxScoreRecap,
    ChartIdentityView,
    InvalidDecisionError,
    PendingDecisionError,
    PlayReport,
    PlaySession,
    SessionFinishedError,
    SessionView,
    TeamChartIdentityView,
)
from .team_catalog import TEAM_ID_MAX_LENGTH, TEAM_ID_RE
from .team_csv import DEFENSE_CHART_MARKERS, TeamFileMetadata
from .timing import Clock

SCHEMA_VERSION = 1
ENGINE_PROFILE = "bowl-bound-m33-v2"
_SUPPORTED_ENGINE_PROFILES = {
    "bowl-bound-m21-v1",
    "bowl-bound-m22-v1",
    "bowl-bound-m33-v1",
    ENGINE_PROFILE,
}
MAX_SAVE_BYTES = 2 * 1024 * 1024
MAX_COMMANDS = 10_000
MAX_ROLLS = 50_000
_ERRORS = (
    InvalidDecisionError,
    PendingDecisionError,
    SessionFinishedError,
    ValueError,
    DiceSequenceError,
    ChartResolutionError,
)
_ERROR_NAMES = {error.__name__ for error in _ERRORS}
Roll = OffensiveRoll | DefensiveRoll
Source = RandomDice | ScriptedDice


class SaveFormatError(ValueError):
    """A save is invalid, incompatible or cannot safely reproduce its original state."""


class SaveCompatibilityError(SaveFormatError):
    """A save is structurally valid but incompatible with the installed team edition."""


class GameRevisionConflict(RuntimeError):
    """A coached command was planned from a stale game revision."""


def _fail() -> None:
    raise SaveFormatError("Save is invalid or incompatible; the current game was not replaced.")


def _validate_defense_chart_markers(value: object) -> tuple[str, ...]:
    if (
        type(value) is not tuple
        or any(type(item) is not str or item not in DEFENSE_CHART_MARKERS for item in value)
        or len(set(value)) != len(value)
    ):
        raise SaveFormatError("Team defense-chart markers are invalid.")
    return value


def _json_value(value: object) -> object:
    if isinstance(value, Enum):
        return value.value
    raise TypeError("Unsupported value in save state")


def _json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=_json_value
    )


def _digest(value: object) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _is_sha(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _fingerprint(chart: TeamChart) -> str:
    data = asdict(chart)
    # Keep legacy team fingerprints stable; this normalized fact is derived from RGB evidence.
    for section in ("offense", "defense", "supplemental", "special_teams"):
        for record in data[section]:
            record["cell"].pop("chart_color", None)
    # Chart recovery intervals are semantic ranges, not absolute local file paths.
    data["recovery_range"] = list(chart.recovery_range)
    return _digest(data)


def _metadata_fingerprint(chart: TeamChart, metadata: TeamFileMetadata) -> str:
    """Bind the team edition and semantic metadata while allowing chart CSV updates."""
    return _digest({"name": chart.name, "season": chart.season, "metadata": asdict(metadata)})


def _roll_data(roll: Roll) -> list[int]:
    if isinstance(roll, OffensiveRoll):
        return [roll.black, roll.white_one, roll.white_two]
    return [roll.red, roll.green]


def _read_roll(data: Any) -> Roll:
    if (
        not isinstance(data, list)
        or len(data) not in {2, 3}
        or any(type(n) is not int for n in data)
    ):
        _fail()
    return OffensiveRoll(*data) if len(data) == 3 else DefensiveRoll(*data)


def _source_data(source: Source) -> dict[str, Any]:
    if type(source) is RandomDice and type(source._rng) is Random:
        return {"kind": "random", "state": source._rng.getstate()}
    if type(source) is ScriptedDice:
        if len(source._rolls) - source._position > MAX_ROLLS:
            raise SaveFormatError("Remaining dice script exceeds the supported save size.")
        return {
            "kind": "scripted",
            "remaining": [_roll_data(r) for r in source._rolls[source._position :]],
        }
    raise SaveFormatError("This dice source does not support deterministic saves.")


def _keys(value: Any, expected: set[str]) -> None:
    if not isinstance(value, dict) or set(value) != expected:
        _fail()


def _read_source(data: Any) -> Source:
    if not isinstance(data, dict):
        _fail()
    if data.get("kind") == "scripted":
        _keys(data, {"kind", "remaining"})
        if not isinstance(data["remaining"], list) or len(data["remaining"]) > MAX_ROLLS:
            _fail()
        return ScriptedDice(_read_roll(r) for r in data["remaining"])
    _keys(data, {"kind", "state"})
    state = data["state"]
    if (
        data["kind"] != "random"
        or not isinstance(state, list)
        or len(state) != 3
        or type(state[0]) is not int
        or state[0] != 3
        or state[2] is not None
    ):
        _fail()
    numbers = state[1]
    if (
        not isinstance(numbers, list)
        or len(numbers) != 625
        or any(type(n) is not int or not 0 <= n <= 2**32 - 1 for n in numbers)
        or not 0 <= numbers[-1] <= 624
    ):
        _fail()
    rng = Random()
    rng.setstate((3, tuple(numbers), None))
    return RandomDice(rng)


class _Tape:
    """Shared by the session and pending procedures, preserving source identity."""

    def __init__(self, future: Source, rolls: list[Roll] | None = None) -> None:
        self.future = future
        self.rolls = list(rolls or [])
        self.replaying = rolls is not None
        self.position = 0

    def _next(self, expected: type[OffensiveRoll] | type[DefensiveRoll]) -> Roll:
        if self.replaying:
            if self.position >= len(self.rolls) or type(self.rolls[self.position]) is not expected:
                _fail()
            roll = self.rolls[self.position]
            self.position += 1
            return roll
        roll = self.future.offensive() if expected is OffensiveRoll else self.future.defensive()
        self.rolls.append(roll)
        return roll

    def offensive(self) -> OffensiveRoll:
        roll = self._next(OffensiveRoll)
        assert isinstance(roll, OffensiveRoll)
        return roll

    def defensive(self) -> DefensiveRoll:
        roll = self._next(DefensiveRoll)
        assert isinstance(roll, DefensiveRoll)
        return roll


def _current_difficulty_config(config: dict[str, Any]) -> dict[str, Any]:
    """Upgrade historical player tiers to the current coach without changing game facts."""
    current = dict(config)
    policy = current.get("coach_policy")
    if isinstance(policy, str):
        tier, separator, revision = policy.partition("-v")
        if tier in {"easy", "medium", "hard"} and separator and revision.isdigit():
            current.pop("coach_policy")
            current["difficulty"] = tier
    return current


class SavedGame:
    """Compose the real engine with a serializable command/dice journal.

    Create save-capable games here; never wrap an already-played engine whose earlier
    commands are unknown. Loading creates an independent game, not a live-game reset.
    """

    @classmethod
    def new(
        cls,
        home: TeamChart,
        away: TeamChart,
        *,
        home_id: str,
        away_id: str,
        seed: int,
        mode: str = "drive",
        start_yards_to_goal: int = 65,
        game_type: str = "regular",
        clock: Clock | None = None,
        dice: Source | None = None,
        coach_seed: int | None = None,
        coach_policy: str = "baseline",
        difficulty: str | None = None,
        advanced_ii: bool = False,
        home_privileges: tuple[str, ...] = (),
        away_privileges: tuple[str, ...] = (),
        home_metadata: TeamFileMetadata | None = None,
        away_metadata: TeamFileMetadata | None = None,
    ) -> "SavedGame":
        config = {
            "seed": seed,
            "mode": mode,
            "start_yards_to_goal": start_yards_to_goal,
            "game_type": game_type,
            "clock": asdict(clock or Clock()),
            "coach_seed": randbits(63) if coach_seed is None else coach_seed,
            "advanced_ii": advanced_ii,
        }
        if difficulty is not None:
            if difficulty not in {"easy", "medium", "hard"} or coach_policy != "baseline":
                raise ValueError("choose a difficulty or an explicit development coach policy")
            config["difficulty"] = difficulty
        elif coach_policy != "baseline":
            config["coach_policy"] = coach_policy
        # Run the same strict configuration checks used at the untrusted load boundary.
        config = json.loads(_json(config))
        _validate_config(config)
        home_privileges = _validate_defense_chart_markers(home_privileges)
        away_privileges = _validate_defense_chart_markers(away_privileges)
        if any(
            metadata is not None and not isinstance(metadata, TeamFileMetadata)
            for metadata in (home_metadata, away_metadata)
        ):
            raise SaveFormatError("Team metadata must be a validated team metadata record.")
        if any(
            not isinstance(key, str)
            or len(key) > TEAM_ID_MAX_LENGTH
            or not TEAM_ID_RE.fullmatch(key)
            for key in (home_id, away_id)
        ):
            raise SaveFormatError("Save team identifiers must be canonical season/team references.")
        tape = _Tape(dice if dice is not None else RandomDice(Random(seed)))
        _source_data(tape.future)  # Refuse non-restorable custom sources before any dice.
        return cls(
            home,
            away,
            home_id,
            away_id,
            config,
            tape,
            home_privileges=home_privileges,
            away_privileges=away_privileges,
            home_metadata=home_metadata,
            away_metadata=away_metadata,
        )

    def __init__(
        self,
        home: TeamChart,
        away: TeamChart,
        home_id: str,
        away_id: str,
        config: dict[str, Any],
        tape: _Tape,
        *,
        home_privileges: tuple[str, ...] = (),
        away_privileges: tuple[str, ...] = (),
        home_metadata: TeamFileMetadata | None = None,
        away_metadata: TeamFileMetadata | None = None,
    ) -> None:
        self._lock = RLock()
        self._teams = {
            "home": {"id": home_id, "fingerprint": _fingerprint(home)},
            "away": {"id": away_id, "fingerprint": _fingerprint(away)},
        }
        if home_privileges:
            self._teams["home"]["defense_chart_markers"] = list(home_privileges)
        if away_privileges:
            self._teams["away"]["defense_chart_markers"] = list(away_privileges)
        self._metadata_fingerprints = {
            side: _metadata_fingerprint(chart, metadata)
            for side, chart, metadata in (
                ("home", home, home_metadata),
                ("away", away, away_metadata),
            )
            if metadata is not None
        }
        self._charts = {"home": home, "away": away}
        self._rosters: tuple[Roster | None, Roster | None] = (None, None)
        self._config = dict(config)
        self._legacy_fumble_view: SessionView | RegulationView | None = None
        self._config.setdefault("coach_seed", randbits(63))
        if self.difficulty is not None:
            from .coaching_profiles import CURRENT_DIFFICULTY_VERSION
            from .difficulty import DifficultyCoach

            self._coach = DifficultyCoach(
                self._config["coach_seed"],
                home,
                away,
                self.difficulty,
                version=CURRENT_DIFFICULTY_VERSION,
            )
        elif self.coach_policy in {
            "chart-v1",
            "chart-v2",
            "chart-v3",
            "chart-v4",
            "chart-v5",
            "chart-v6",
            "chart-v7",
            "chart-v8",
            "chart-v9",
            "chart-v10",
            "chart-v11",
            "chart-v12",
            "chart-v13",
            "chart-v14",
            "chart-v15",
        }:
            from .chart_coaching import ChartAwareCoach

            version = int(self.coach_policy.rsplit("-v", 1)[1])
            self._coach = ChartAwareCoach(self._config["coach_seed"], home, away, version=version)
        elif self.coach_policy in {
            "easy-v1",
            "medium-v1",
            "hard-v1",
            "easy-v2",
            "medium-v2",
            "hard-v2",
            "easy-v3",
            "medium-v3",
            "hard-v3",
            "easy-v4",
            "medium-v4",
            "hard-v4",
            "easy-v5",
            "medium-v5",
            "hard-v5",
            "easy-v6",
            "medium-v6",
            "hard-v6",
            "easy-v7",
            "medium-v7",
            "hard-v7",
            "easy-v8",
            "medium-v8",
            "hard-v8",
            "easy-v9",
            "medium-v9",
            "hard-v9",
            "easy-v10",
            "easy-v11",
            "easy-v12",
            "easy-v13",
            "easy-v14",
            "easy-v15",
            "medium-v10",
            "medium-v11",
            "medium-v12",
            "medium-v13",
            "medium-v14",
            "medium-v15",
            "hard-v10",
            "hard-v11",
            "hard-v12",
            "hard-v13",
            "hard-v14",
            "hard-v15",
        }:
            from .difficulty import DifficultyCoach

            self._coach = DifficultyCoach(
                self._config["coach_seed"],
                home,
                away,
                self.coach_policy.rsplit("-v", 1)[0],
                version=int(self.coach_policy.rsplit("-v", 1)[1]),
            )
        else:
            version = {
                "baseline-v2": 2,
                "baseline-v8": 8,
                "baseline-v9": 9,
                "baseline-v10": 10,
                "baseline-v11": 11,
                "baseline-v12": 12,
                "baseline-v13": 13,
                "baseline-v14": 14,
                "baseline-v15": 15,
            }.get(self.coach_policy, 1)
            self._coach = BaselineCoach(self._config["coach_seed"], version=version)
        self._tape = tape
        self._commands: list[dict[str, Any]] = []
        if config["mode"] == "regulation":
            clock = config["clock"]
            self._engine: PlaySession | RegulationGame = RegulationGame.new(
                home,
                away,
                seed=config["seed"],
                game_type=config["game_type"],
                clock=Clock(clock["quarter"], clock["remaining"], tuple(clock["timeouts"])),
                dice=tape,
                advanced_ii=config.get("advanced_ii", False),
                home_privileges=home_privileges,
                away_privileges=away_privileges,
            )
            # OT tosses use the owning game's default source, not a per-call override.
            self._engine._dice = tape
            self._engine._session._dice = tape
        else:
            self._engine = PlaySession.new(
                home,
                away,
                seed=config["seed"],
                start_yards_to_goal=config["start_yards_to_goal"],
                advanced_ii=config.get("advanced_ii", False),
                home_privileges=home_privileges,
                away_privileges=away_privileges,
            )
            self._engine._dice = tape

    def load_rosters(self, seasons_root: Path) -> None:
        """Atomically snapshot optional local rosters without changing saved state."""
        if seasons_root.is_symlink():
            raise RosterFormatError("roster: symlinked root")
        with self._lock:
            loaded: list[Roster | None] = []
            for side in ("home", "away"):
                season, slug = self._teams[side]["id"].split("/")
                loaded.append(load_roster(seasons_root / season, slug))
            self._rosters = (loaded[0], loaded[1])

    def _disable_deferred_advanced_ii(self) -> None:
        """Retire deferred Advanced II calls after replaying a legacy player save."""
        self._config["advanced_ii"] = False
        session = (
            self._engine._session if isinstance(self._engine, RegulationGame) else self._engine
        )
        session._advanced_ii = False

    def commentary(self, report: PlayReport) -> str:
        """Render engine-owned narration using this game's private snapshot."""
        with self._lock:
            return narrate_report(report, *self._rosters)

    @property
    def seed(self) -> int:
        return self._config["seed"]

    @property
    def coach_policy(self) -> str:
        """Current development policy used by this game, if one is selected."""
        if self.difficulty is not None:
            return self._coach.policy
        return self._config.get("coach_policy", "baseline")

    @property
    def difficulty(self) -> str | None:
        """Player-selected difficulty, independent of the coach implementation revision."""
        return self._config.get("difficulty")

    @property
    def revision(self) -> int:
        """Return the command-journal position used for optimistic concurrency."""
        with self._lock:
            return len(self._commands)

    def postgame_call_summary(
        self,
    ) -> tuple[tuple[str, str, tuple[tuple[str, int], ...]], ...] | None:
        """Expose Hard's committed call counts only after the engine ends the game."""
        with self._lock:
            if not self.view().finished or not self.coach_policy.startswith("hard-v"):
                return None
            return self._coach.call_history()

    @property
    def mode(self) -> str:
        return self._config["mode"]

    def charts(self, side: str) -> ChartBook:
        """Inspect the frozen matchup chart without preparing or committing a turn."""
        if side not in {"home", "away"}:
            raise ValueError("chart side must be home or away")
        with self._lock:
            return chart_book(self._charts[side])

    def view(self) -> SessionView | RegulationView:
        with self._lock:
            return replace(self._engine.view(), chart_identity=self._chart_identity())

    def _chart_identity(self) -> ChartIdentityView:
        return ChartIdentityView(
            home=self._side_chart_identity("home"),
            away=self._side_chart_identity("away"),
        )

    def _side_chart_identity(self, side: str) -> TeamChartIdentityView:
        team_id = self._teams[side]["id"]
        return TeamChartIdentityView(
            team_id=team_id,
            season=int(team_id.split("/", 1)[0]),
            fingerprint=self._teams[side]["fingerprint"],
        )

    def final_recap(self) -> BoxScoreRecap | None:
        """Read regulation/overtime recap facts reconstructed by ordinary replay."""
        with self._lock:
            if isinstance(self._engine, RegulationGame):
                return self._engine.final_recap()
            return None

    def execute_with_view(
        self, operation: str, arguments: list[str]
    ) -> tuple[PlayReport | None, SessionView | RegulationView]:
        """Execute and capture its matching view atomically for concurrent adapters."""
        with self._lock:
            report = self._execute(operation, arguments)
            return report, self.view()

    def coach_execute(
        self,
        human_side: str,
        operation: str,
        value: str,
    ) -> tuple[PlayReport | None, SessionView | RegulationView, CoachingTurn]:
        """Apply only a human-offered non-simultaneous action under the game lock."""
        with self._lock:
            view, turn = self.coach_view(human_side)
            review = getattr(view, "review", None)
            if operation == "action" and review is not None and value == review.action.key:
                report = self._execute(operation, [value])
                view, next_turn = self.coach_view(human_side)
                return report, view, next_turn
            legal = {
                "decide": tuple(c.id for c in turn.pending.choices if c.enabled)
                if turn.pending
                else (),
                "kick": tuple(a.key for a in turn.actions.special),
                "action": tuple(a.key for a in turn.game_actions),
            }
            if turn.automatic or value not in legal.get(operation, ()):
                raise InvalidDecisionError("That action is not offered to the human side.")
            report = self._execute(operation, [value])
            view, next_turn = self.coach_view(human_side)
            return report, view, next_turn

    def fourth_down_guidance(
        self,
        human_side: str | None,
        *,
        view: SessionView | RegulationView | None = None,
    ) -> FourthDownGuidance | None:
        """Describe the public policy without selecting calls or inspecting charts.

        Adapters supply their captured response view so concurrent commands cannot
        attach a later state's guidance to an earlier command's response.
        """
        from .coaching_session import observe_game

        with self._lock:
            if human_side not in {None, "home", "away"}:
                raise ValueError("human side must be home or away")
            if self.difficulty is None or self._coach.version < 10:
                return None
            view = self.view() if view is None else view
            if (
                view.finished
                or view.state is None
                or (view.pending and not getattr(view, "clock_optional", False))
                or (human_side is not None and view.state.possession != human_side)
                or not view.actions.offense
                or not any(a.key in {"field_goal", "punt"} for a in view.actions.special)
            ):
                return None
            public = observe_game(view, view.state.possession)
            action = public_fourth_down_call(
                public,
                aggression=self._coach.aggression,
                chase_seconds=self._coach.behavior.chase_seconds,
            )
            if action is None:
                return None
            label = {"field_goal": "Field goal", "punt": "Punt", "go": "Go for it"}[action]
            distance = field_goal_attempt_distance(public)
            return FourthDownGuidance(
                action=action,
                label=f"Fourth down: {label}",
                summary=(
                    f"{distance}-yard field-goal distance. "
                    f"{self.difficulty.title()} public policy, shared with the computer. "
                    "Actual kick results use the team's chart."
                ),
                attempt_distance=distance,
                difficulty=self.difficulty,
                aggression=self._coach.aggression,
            )

    def player_advice_available(self, human_side: str) -> bool:
        """Check Easy helper availability without analyzing charts or selecting CPU calls."""
        with self._lock:
            if human_side not in {"home", "away"}:
                raise ValueError("human side must be home or away")
            if self.difficulty != "easy" and not self.coach_policy.startswith("easy-v"):
                return False
            view = self.view()
            if (
                view.finished
                or view.state is None
                or (view.pending and not getattr(view, "clock_optional", False))
            ):
                return False
            return bool(
                view.actions.offense
                if view.state.possession == human_side
                else view.actions.defense
            )

    def player_advice(self, human_side: str) -> tuple[str, ...]:
        """Provide Easy-only public advice without previewing the concealed CPU call."""
        from .coaching_session import observe_game
        from .player_coaching import advice_lines

        with self._lock:
            if not self.player_advice_available(human_side):
                return ()
            view = self.view()
            role = "offense" if view.state.possession == human_side else "defense"
            actions = view.actions.offense if role == "offense" else view.actions.defense
            return advice_lines(
                self._charts[human_side],
                observe_game(view, human_side),
                role,
                {a.key: a.label for a in actions},
            )

    def coach_view(self, human_side: str) -> tuple[SessionView | RegulationView, CoachingTurn]:
        """Expose human controls only, without advancing or revealing a private call."""
        with self._lock:
            view = self.view()
            return view, plan_turn(view, human_side, self._coach).turn

    def coach_step(
        self,
        human_side: str,
        human_call: str | None = None,
        *,
        expected_revision: int | None = None,
    ) -> tuple[PlayReport | None, SessionView | RegulationView, CoachingTurn]:
        """Commit one coached turn and expose only the public report, view and next turn."""
        report, view, turn, _ = self._coach_step_with_choice(
            human_side, human_call, expected_revision=expected_revision
        )
        return report, view, turn

    def _coach_step_with_choice(
        self,
        human_side: str,
        human_call: str | None = None,
        *,
        expected_revision: int | None = None,
    ) -> tuple[PlayReport | None, SessionView | RegulationView, CoachingTurn, CoachChoice | None]:
        """Commit a coached turn and retain the private computer choice for internal audits."""
        with self._lock:
            if expected_revision is not None and expected_revision != len(self._commands):
                raise GameRevisionConflict("The game changed after this coached turn was shown.")
            view = self.view()
            plan = plan_turn(view, human_side, self._coach)
            if view.finished:
                raise SessionFinishedError("the game is finished")
            if plan.turn.automatic:
                if human_call is not None:
                    raise InvalidDecisionError(
                        "No human call is expected for this computer action."
                    )
            elif plan.operation == "snap":
                if human_call not in plan.human_legal:
                    raise InvalidDecisionError("Select an offered play for your current role.")
            else:
                raise PendingDecisionError(
                    "Complete your required decision or special-team action."
                )
            arguments = [human_call if value is None else value for value in plan.arguments]
            report = self._execute(plan.operation, arguments)
            after = self.view()
            return (
                report,
                after,
                plan_turn(after, human_side, self._coach).turn,
                plan.computer_choice,
            )

    def _run(self, operation: str, arguments: list[str]) -> PlayReport | None:
        with self._lock:
            return self._execute(operation, arguments)

    def _execute(self, operation: str, arguments: list[str]) -> PlayReport | None:
        record = {"operation": operation, "arguments": arguments, "error": None}
        session = (
            self._engine._session if isinstance(self._engine, RegulationGame) else self._engine
        )
        session._legacy_fumble_penalties = len(self._commands) < self._config.get(
            "legacy_fumble_commands", 0
        )
        session._legacy_end_zone_interception = bool(
            self._config.get("legacy_end_zone_interception")
        )
        before = self._engine.view()
        roll_count, position = len(self._tape.rolls), self._tape.position
        try:
            if operation == "snap":
                result = self._engine.snap(*arguments, dice=self._tape)
            elif operation == "kick":
                result = self._engine.kick(*arguments, dice=self._tape)
            elif operation == "decide":
                if (
                    self._tape.replaying
                    and isinstance(self._engine, RegulationGame)
                    and self._engine._consume_legacy_halftime_choice(arguments[0])
                ):
                    result = None
                else:
                    result = self._engine.decide(*arguments, dice=self._tape)
            elif operation == "action" and isinstance(self._engine, RegulationGame):
                result = self._engine.action(*arguments, dice=self._tape)
            else:
                raise InvalidDecisionError("clock actions require regulation mode")
        except _ERRORS as error:
            record["error"] = type(error).__name__
            # No-op rejections need no replay entry. Preserve commands that changed
            # state or consumed dice, and legacy recorded errors during replay.
            if (
                self._tape.replaying
                or isinstance(error, DiceSequenceError)
                or len(self._tape.rolls) != roll_count
                or self._tape.position != position
                or self._engine.view() != before
            ):
                self._commands.append(record)
                self._finish_legacy_fumble_prefix()
            raise
        # The engine command is authoritative; derived history must not prevent
        # its journal entry after state/dice have already advanced.
        self._commands.append(record)
        self._finish_legacy_fumble_prefix()
        if operation == "snap" and result is not None and result.supported:
            from .coaching_session import observe_policy

            offense_side = before.state.possession
            self._coach.commit_call(
                offense_side,
                *arguments,
                observation=observe_policy(before, offense_side, self._coach.version),
            )
        return result

    def _finish_legacy_fumble_prefix(self) -> None:
        """Keep historical rolls exact, then expose current recovery ordering."""
        if len(self._commands) != self._config.get("legacy_fumble_commands", 0):
            return
        session = (
            self._engine._session if isinstance(self._engine, RegulationGame) else self._engine
        )
        before = self.view()
        if session._upgrade_pending_fumble():
            self._legacy_fumble_view = before

    def snap(self, play: str, formation: str) -> PlayReport:
        return self._run("snap", [play, formation])

    def kick(self, action: str) -> PlayReport:
        return self._run("kick", [action])

    def decide(self, choice: str) -> PlayReport | None:
        return self._run("decide", [choice])

    def action(self, action: str) -> PlayReport | None:
        return self._run("action", [action])


def dumps_game(game: SavedGame) -> str:
    """Return a private JSON document without changing dice, decisions or live state."""
    with game._lock:
        return _dumps_game(game)


def _dumps_game(game: SavedGame) -> str:
    if len(game._commands) > MAX_COMMANDS or len(game._tape.rolls) > MAX_ROLLS:
        raise SaveFormatError("This game exceeds the supported save size; gameplay is unchanged.")
    if any(command["error"] == "DiceSequenceError" for command in game._commands):
        raise SaveFormatError("Cannot save after an invalid or exhausted synthetic dice script.")
    teams = {}
    for side, record in game._teams.items():
        teams[side] = dict(record)
        metadata_fingerprint = game._metadata_fingerprints.get(side)
        if metadata_fingerprint is not None:
            teams[side]["metadata_fingerprint"] = metadata_fingerprint
    data = {
        "schema_version": SCHEMA_VERSION,
        "engine_profile": ENGINE_PROFILE,
        "python": [sys.version_info.major, sys.version_info.minor],
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "teams": teams,
        "config": game._config,
        "commands": game._commands,
        "rolls": [_roll_data(r) for r in game._tape.rolls],
        "random_state": _source_data(game._tape.future),
        "state_digest": _view_digest(game.view()),
    }
    data["integrity"] = _digest(data)
    text = _json(data)
    if len(text.encode("utf-8")) > MAX_SAVE_BYTES:
        raise SaveFormatError("This game exceeds the supported save size; gameplay is unchanged.")
    return text


def _validate_config(config: Any) -> None:
    optional = (
        {
            "coach_seed",
            "coach_policy",
            "difficulty",
            "advanced_ii",
            "legacy_fumble_commands",
            "legacy_end_zone_interception",
        }
        & config.keys()
        if isinstance(config, dict)
        else set()
    )
    _keys(config, {"seed", "mode", "start_yards_to_goal", "game_type", "clock"} | optional)
    if "legacy_fumble_commands" in optional and (
        type(config["legacy_fumble_commands"]) is not int
        or not 0 <= config["legacy_fumble_commands"] <= MAX_COMMANDS
    ):
        _fail()
    if "coach_seed" in optional and (
        type(config["coach_seed"]) is not int or not 0 <= config["coach_seed"] <= 2**63 - 1
    ):
        _fail()
    if "advanced_ii" in optional and type(config["advanced_ii"]) is not bool:
        _fail()
    if (
        "legacy_end_zone_interception" in optional
        and config["legacy_end_zone_interception"] is not True
    ):
        _fail()
    if "difficulty" in optional and config["difficulty"] not in {"easy", "medium", "hard"}:
        _fail()
    if "difficulty" in optional and "coach_policy" in optional:
        _fail()
    if "coach_policy" in optional and (
        type(config["coach_policy"]) is not str
        or config["coach_policy"]
        not in {
            "baseline",
            "baseline-v2",
            "baseline-v8",
            "baseline-v9",
            "baseline-v10",
            "baseline-v11",
            "baseline-v12",
            "baseline-v13",
            "baseline-v14",
            "baseline-v15",
            "chart-v1",
            "chart-v2",
            "easy-v1",
            "medium-v1",
            "hard-v1",
            "easy-v2",
            "medium-v2",
            "hard-v2",
            "easy-v3",
            "medium-v3",
            "hard-v3",
            "chart-v3",
            "easy-v4",
            "medium-v4",
            "hard-v4",
            "chart-v4",
            "easy-v5",
            "medium-v5",
            "hard-v5",
            "chart-v5",
            "easy-v6",
            "medium-v6",
            "hard-v6",
            "chart-v6",
            "easy-v7",
            "medium-v7",
            "hard-v7",
            "chart-v7",
            "easy-v8",
            "medium-v8",
            "hard-v8",
            "chart-v8",
            "chart-v9",
            "chart-v10",
            "chart-v11",
            "chart-v12",
            "chart-v13",
            "chart-v14",
            "chart-v15",
            "easy-v9",
            "medium-v9",
            "hard-v9",
            "easy-v10",
            "easy-v11",
            "easy-v12",
            "easy-v13",
            "easy-v14",
            "easy-v15",
            "medium-v10",
            "medium-v11",
            "medium-v12",
            "medium-v13",
            "medium-v14",
            "medium-v15",
            "hard-v10",
            "hard-v11",
            "hard-v12",
            "hard-v13",
            "hard-v14",
            "hard-v15",
        }
    ):
        _fail()
    if (
        type(config["seed"]) is not int
        or not 0 <= config["seed"] <= 2**63 - 1
        or config["mode"] not in {"drive", "regulation"}
        or config["game_type"] not in {"regular", "postseason"}
        or type(config["start_yards_to_goal"]) is not int
        or not 1 <= config["start_yards_to_goal"] <= 99
    ):
        _fail()
    clock = config["clock"]
    _keys(clock, {"quarter", "remaining", "timeouts"})
    if not isinstance(clock["timeouts"], list):
        _fail()
    Clock(clock["quarter"], clock["remaining"], tuple(clock["timeouts"]))


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for key, value in pairs:
        if key in data:
            _fail()
        data[key] = value
    return data


def _constant(_: str) -> None:
    _fail()


def _validate(data: Any) -> None:
    _keys(
        data,
        {
            "schema_version",
            "engine_profile",
            "python",
            "saved_at",
            "teams",
            "config",
            "commands",
            "rolls",
            "random_state",
            "state_digest",
            "integrity",
        },
    )
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != SCHEMA_VERSION
        or data["engine_profile"] not in _SUPPORTED_ENGINE_PROFILES
        or data["python"] != [sys.version_info.major, sys.version_info.minor]
        or not isinstance(data["saved_at"], str)
        or len(data["saved_at"]) > 64
    ):
        _fail()
    _validate_config(data["config"])
    _keys(data["teams"], {"home", "away"})
    marker_keys = {"privileges", "defense_chart_markers"}
    optional_keys = {"metadata_fingerprint"}
    if data["engine_profile"] == "bowl-bound-m21-v1" and (
        "advanced_ii" in data["config"]
        or any(
            isinstance(team, dict) and marker_keys.intersection(team)
            for team in data["teams"].values()
        )
    ):
        _fail()
    if data["engine_profile"] != ENGINE_PROFILE and any(
        isinstance(team, dict) and optional_keys.intersection(team)
        for team in data["teams"].values()
    ):
        _fail()
    for team in data["teams"].values():
        if not isinstance(team, dict):
            _fail()
        marker_fields = marker_keys.intersection(team)
        if (
            len(marker_fields) > 1
            or not {"id", "fingerprint"} <= set(team)
            or not set(team) <= {"id", "fingerprint", *marker_fields, *optional_keys}
        ):
            _fail()
        if (
            not isinstance(team["id"], str)
            or len(team["id"]) > TEAM_ID_MAX_LENGTH
            or not TEAM_ID_RE.fullmatch(team["id"])
            or not _is_sha(team["fingerprint"])
            or any(key in team and not _is_sha(team[key]) for key in optional_keys)
        ):
            _fail()
        if marker_fields:
            values = team[next(iter(marker_fields))]
            if (
                type(values) is not list
                or len(set(values)) != len(values)
                or any(
                    type(value) is not str or value not in DEFENSE_CHART_MARKERS for value in values
                )
            ):
                _fail()
    if not isinstance(data["commands"], list) or len(data["commands"]) > MAX_COMMANDS:
        _fail()
    if "legacy_fumble_commands" in data["config"] and (
        data["engine_profile"] != ENGINE_PROFILE
        or data["config"]["legacy_fumble_commands"] > len(data["commands"])
    ):
        _fail()
    for record in data["commands"]:
        _keys(record, {"operation", "arguments", "error"})
        operation, arguments = record["operation"], record["arguments"]
        if (
            not isinstance(operation, str)
            or operation not in {"snap", "kick", "decide", "action"}
            or not isinstance(arguments, list)
            or len(arguments) != (2 if operation == "snap" else 1)
            or any(not isinstance(arg, str) or not 1 <= len(arg) <= 100 for arg in arguments)
            or record["error"] not in _ERROR_NAMES | {None}
        ):
            _fail()
    if not isinstance(data["rolls"], list) or len(data["rolls"]) > MAX_ROLLS:
        _fail()
    if data["integrity"] != _digest({k: v for k, v in data.items() if k != "integrity"}):
        _fail()


def loads_game(
    text: str,
    load_team: Callable[[str], TeamChart | tuple[TeamChart, TeamFileMetadata]],
    *,
    preserve_development_policy: bool = False,
) -> SavedGame:
    """Validate and reconstruct a separate game, using only matching local teams.

    The caller installs the returned game only after this function succeeds. Ordinary
    player loads upgrade historical difficulty revisions to the current tier; audit
    callers may explicitly preserve a development policy. Errors never echo save
    contents, chart values, filesystem paths or supplied code names.
    """
    try:
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_SAVE_BYTES:
            _fail()
        data = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
        _validate(data)
        source = _read_source(data["random_state"])
        tape = _Tape(source, [_read_roll(r) for r in data["rolls"]])
        loaded_teams = {side: load_team(data["teams"][side]["id"]) for side in ("home", "away")}
        charts: dict[str, TeamChart] = {}
        metadata_by_side: dict[str, TeamFileMetadata | None] = {}
        markers_by_side: dict[str, tuple[str, ...]] = {}
        for side, loaded in loaded_teams.items():
            metadata: TeamFileMetadata | None = None
            if isinstance(loaded, tuple) and len(loaded) == 2:
                chart, metadata = loaded
                if not isinstance(metadata, TeamFileMetadata):
                    _fail()
            else:
                chart = loaded
            if not isinstance(chart, TeamChart):
                _fail()
            team_record = data["teams"][side]
            marker_key = (
                "defense_chart_markers" if "defense_chart_markers" in team_record else "privileges"
            )
            stored = tuple(team_record.get(marker_key, ()))
            if marker_key in team_record:
                if metadata is None or metadata.defense_chart_markers != stored:
                    raise SaveCompatibilityError(
                        "Saved defense-chart markers do not match the installed team."
                    )
            elif (
                data["config"].get("advanced_ii", False)
                and metadata is not None
                and "W" in metadata.defense_chart_markers
            ):
                _fail()
            charts[side] = chart
            metadata_by_side[side] = metadata
            markers_by_side[side] = stored
        home, away = charts["home"], charts["away"]

        def replay_conflict() -> SaveCompatibilityError:
            return SaveCompatibilityError(
                "Updated team charts changed the saved replay outcome; current game unchanged."
            )

        chart_changed = False
        for side, chart in charts.items():
            team_record = data["teams"][side]
            if "metadata_fingerprint" in team_record:
                metadata = metadata_by_side[side]
                if metadata is None:
                    raise SaveCompatibilityError(
                        "Saved team metadata cannot be verified; current game unchanged."
                    )
                if _metadata_fingerprint(chart, metadata) != team_record["metadata_fingerprint"]:
                    raise SaveCompatibilityError(
                        "Saved team metadata does not match the installed team; "
                        "current game unchanged."
                    )
                chart_changed = chart_changed or _fingerprint(chart) != team_record["fingerprint"]
            elif _fingerprint(chart) != team_record["fingerprint"]:
                raise SaveCompatibilityError(
                    "Saved teams do not match the installed teams; current game unchanged."
                )
        config = (
            data["config"]
            if preserve_development_policy
            else _current_difficulty_config(data["config"])
        )
        if data["engine_profile"] != ENGINE_PROFILE:
            config = {
                **config,
                "legacy_fumble_commands": len(data["commands"]),
                "legacy_end_zone_interception": True,
            }
        game = SavedGame(
            home,
            away,
            data["teams"]["home"]["id"],
            data["teams"]["away"]["id"],
            config,
            tape,
            home_privileges=markers_by_side["home"],
            away_privileges=markers_by_side["away"],
            home_metadata=(
                metadata_by_side["home"]
                if "metadata_fingerprint" in data["teams"]["home"]
                else None
            ),
            away_metadata=(
                metadata_by_side["away"]
                if "metadata_fingerprint" in data["teams"]["away"]
                else None
            ),
        )
        for record in data["commands"]:
            try:
                game._run(record["operation"], record["arguments"])
            except SaveFormatError as error:
                if chart_changed:
                    raise replay_conflict() from error
                raise
            except _ERRORS:
                pass  # Match the recorded error class, never infer a new outcome.
            if game._commands[-1] != record:
                if chart_changed:
                    raise replay_conflict()
                _fail()
        if tape.position != len(tape.rolls):
            if chart_changed:
                raise replay_conflict()
            _fail()
        view = game.view()
        legacy_halftime = getattr(game._engine, "_legacy_halftime_view", None)
        valid_digests = {
            _view_digest(view),
            _legacy_m19_view_digest(view),
            _legacy_m22_view_digest(view),
            _legacy_m21_post_m27_view_digest(view),
            _legacy_m27_view_digest(view, getattr(game._engine, "_pending_timing_seconds", None)),
            _legacy_m33_pre_touchback_view_digest(view),
            _legacy_m33_pre_distance_view_digest(view),
        }
        if data["engine_profile"] != ENGINE_PROFILE and game._legacy_fumble_view is not None:
            valid_digests.add(_view_digest(game._legacy_fumble_view))
        if legacy_halftime is not None:
            valid_digests.update(
                {
                    _view_digest(legacy_halftime),
                    _legacy_m19_view_digest(legacy_halftime),
                    _legacy_m22_view_digest(legacy_halftime),
                    _legacy_m21_post_m27_view_digest(legacy_halftime),
                    _legacy_m27_view_digest(legacy_halftime, None),
                }
            )
        if data["state_digest"] not in valid_digests:
            if chart_changed:
                raise replay_conflict()
            _fail()
        if not preserve_development_policy:
            game._disable_deferred_advanced_ii()
        tape.replaying = False
        return game
    except SaveFormatError:
        raise
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
        OSError,
    ) as error:
        raise SaveFormatError(
            "Save is invalid or incompatible; the current game was not replaced."
        ) from error


def _view_digest(view: SessionView | RegulationView) -> str:
    """Keep the m19 semantic digest stable when adding derived presentation facts."""
    return _semantic_view_digest(asdict(view))


def _legacy_m27_view_digest(
    view: SessionView | RegulationView, pending_timing_seconds: int | None
) -> str:
    """Recreate the pre-M27 digest for a state replayed with implicit timing."""
    data = _legacy_m22_view_data(view)
    if "game_actions" in data:
        data["game_actions"] = [
            action for action in data["game_actions"] if action["key"] != "elect_safety"
        ]
    data["actions"]["offense"] = [
        action for action in data["actions"]["offense"] if action["key"] != "Q"
    ]
    data["actions"]["defense"] = [
        action for action in data["actions"]["defense"] if action["key"] != "WCSNEAK"
    ]
    for charge in data.get("timing_log", []):
        if charge["method"] == "standard" and charge["seconds"] > 10:
            charge["method"] = "clock:runoff"
    if data.get("phase") == "clock_choice" and pending_timing_seconds is not None:
        runoff_modifier = {
            "id": "clock:runoff",
            "label": "None",
            "enabled": True,
            "reason": None,
        }
        data["clock_modifiers"] = [runoff_modifier, *data["clock_modifiers"]]
        if data.get("pending") is not None:
            data["pending"]["choices"] = [
                {
                    **runoff_modifier,
                    "label": f"Run {pending_timing_seconds} seconds off the clock",
                },
                *data["pending"]["choices"],
            ]
    return _semantic_view_digest(data)


def _legacy_m21_post_m27_view_digest(view: SessionView | RegulationView) -> str:
    """Recreate M21's post-M27 view without restoring removed runoff controls."""
    data = _legacy_m22_view_data(view)
    if "game_actions" in data:
        data["game_actions"] = [
            action for action in data["game_actions"] if action["key"] != "elect_safety"
        ]
    data["actions"]["offense"] = [
        action for action in data["actions"]["offense"] if action["key"] != "Q"
    ]
    data["actions"]["defense"] = [
        action for action in data["actions"]["defense"] if action["key"] != "WCSNEAK"
    ]
    return _semantic_view_digest(data)


def _legacy_m33_pre_touchback_view_digest(view: SessionView | RegulationView) -> str:
    """Reproduce a pre-change M33 view whose pending end-zone catch lacked a touchback.

    Older M33 saves captured the interception decision before own-end-zone catches
    offered a direct ``interception:touchback``. Remove only that derived choice so
    the validated historical command prefix still replays byte-for-byte.
    """
    data = asdict(view)
    pending = data.get("pending")
    if pending is not None:
        pending.pop("pending_ball_from_left", None)
        pending["choices"] = [
            choice for choice in pending["choices"] if choice["id"] != "interception:touchback"
        ]
    return _semantic_view_digest(data)


def _legacy_m33_pre_distance_view_digest(view: SessionView | RegulationView) -> str:
    """Reproduce M33 digests that logged the pre-resolution Hail Mary distance cell.

    Before the trace fix, the ``hail_mary_distance`` entry copied the pre-distance
    chart cell (for example ``INT 0``) instead of the resolved catch (``INT 55``).
    That text is part of the digested log, so project the resolved cell back to the
    preceding ``hail_mary`` cell before replaying a historical command prefix.
    """
    data = asdict(view)
    for report in data["log"]:
        trace = report.get("trace", [])
        for index, entry in enumerate(trace):
            if entry.get("section") == "hail_mary_distance" and index:
                entry["cell"] = trace[index - 1].get("cell")
    return _semantic_view_digest(data)


def _legacy_m22_view_digest(view: SessionView | RegulationView) -> str:
    """Recreate M22 digests from before intentional delay added a clock choice."""
    return _semantic_view_digest(_legacy_m22_view_data(view))


def _legacy_m22_view_data(view: SessionView | RegulationView) -> dict[str, Any]:
    """Project newly added M22 actions out of an older saved view."""
    data = asdict(view)
    if data.get("pending") is not None:
        data["pending"]["choices"] = [
            choice for choice in data["pending"]["choices"] if choice["id"] != "clock:delay"
        ]
    data["actions"]["offense"] = [
        action for action in data["actions"]["offense"] if action["key"] != "RZDZ"
    ]
    data["actions"]["defense"] = [
        action for action in data["actions"]["defense"] if action["key"] != "WCRZDZ"
    ]
    data["clock_modifiers"] = [
        choice for choice in data.get("clock_modifiers", []) if choice["id"] != "clock:delay"
    ]
    return data


def _legacy_m19_view_digest(view: SessionView | RegulationView) -> str:
    """Recreate M19's raw view digest before the additive coaching and rules fields."""
    data = asdict(view)
    data.pop("chart_identity", None)
    for choice in data.get("clock_modifiers", []):
        choice.pop("replay_label", None)
    if data.get("pending") is not None:
        data["pending"].pop("decision_context", None)
        data["pending"].pop("kick_landing_from_left", None)
        data["pending"].pop("pending_ball_from_left", None)
        for choice in data["pending"]["choices"]:
            choice.pop("replay_label", None)
    data.pop("review", None)
    data["actions"]["offense"] = [
        action for action in data["actions"]["offense"] if action["key"] not in {"Q", "RZDZ"}
    ]
    data["actions"]["defense"] = [
        action
        for action in data["actions"]["defense"]
        if action["key"] not in {"WCSNEAK", "WCRZDZ"}
    ]
    if "game_actions" in data:
        data["game_actions"] = [
            action for action in data["game_actions"] if action["key"] != "elect_safety"
        ]
    if "clock_modifiers" in data:
        data["clock_modifiers"] = [
            modifier for modifier in data["clock_modifiers"] if modifier["id"] != "clock:delay"
        ]
    if data.get("pending") is not None:
        data["pending"]["choices"] = [
            choice for choice in data["pending"]["choices"] if choice["id"] != "clock:delay"
        ]

    for actions in data["actions"].values():
        for action in actions:
            action.pop("free_advanced", None)
    for report in data["log"]:
        report.pop("announcements", None)
        legacy_defense = next(
            (
                f"Formation {defense.value}"
                for defense, label in DEFENSE_LABELS.items()
                if report["defense"] == f"{defense.value} {label}"
            ),
            None,
        )
        if legacy_defense is not None:
            friendly_defense = report["defense"]
            report["defense"] = legacy_defense
            report["description"] = report["description"].replace(
                f"vs {friendly_defense}", f"vs {legacy_defense}", 1
            )
        if report.get("timing", {}).get("guaranteed_out_of_bounds") is False:
            report["timing"].pop("guaranteed_out_of_bounds")
        for trace in report.get("trace", []):
            if isinstance(trace.get("roll"), dict):
                trace["roll"].pop("dice", None)
                trace["roll"].pop("dice_label", None)
    for action in data["actions"]["defense"]:
        action["label"] = f"Formation {action['key']}"
    return _digest(_legacy_home_left_data(data))


def _legacy_home_left_data(value: Any) -> Any:
    """Project a current view back to the pre-orientation home-left save shape."""
    if isinstance(value, dict):
        value = {
            key: _legacy_home_left_data(item)
            for key, item in value.items()
            if key != "home_on_left"
        }
        if "attacking" in value and {"possession", "yards_to_goal", "yards_to_go"} <= value.keys():
            home = value["possession"] == "home"
            ball = GOAL_LINE - value["yards_to_goal"] if home else value["yards_to_goal"]
            value["attacking"] = "right" if home else "left"
            value["ball_from_left"] = ball
            value["first_down_from_left"] = (
                ball + value["yards_to_go"] if home else ball - value["yards_to_go"]
            )
        return value
    if isinstance(value, (list, tuple)):
        return [_legacy_home_left_data(item) for item in value]
    return value


def _semantic_view_digest(data: dict[str, Any]) -> str:
    """Hash semantic state while excluding view-only diagnostics and labels."""
    presentation_keys = {
        "dice",
        "dice_label",
        "chooser_side",
        "toss_dice",
        "overtime_toss_dice",
        "play_modifiers",
        "armed_timeout_label",
        "clock_timing_label",
        "normal_timing_ends_period",
        "announcements",
        "review",
        "defense_name",
        "home_timeouts",
        "away_timeouts",
        "can_kneel_out_game",
        "decision_outcomes",
        "razzle_context",
        "free_advanced",
        "presentation",
        "presentation_row",
        "presentation_column",
        "presentation_value",
        "replay_label",
        "decision_context",
        "kick_landing_from_left",
        "pending_ball_from_left",
        "home_on_left",
        "chart_identity",
    }
    legacy_defenses = {
        f"{defense.value} {label}": f"Formation {defense.value}"
        for defense, label in DEFENSE_LABELS.items()
    }

    def semantic(value: Any) -> Any:
        if isinstance(value, dict):
            if (
                value.get("home_on_left") is False
                and {
                    "yards_to_goal",
                    "yards_to_go",
                }
                <= value.keys()
            ):
                home = value.get("possession") == "home"
                ball = GOAL_LINE - value["yards_to_goal"] if home else value["yards_to_goal"]
                value = {
                    **value,
                    "attacking": "right" if home else "left",
                    "ball_from_left": ball,
                    "first_down_from_left": (
                        ball + value["yards_to_go"] if home else ball - value["yards_to_go"]
                    ),
                }
            # Preserve legacy report digests without ignoring the selected defense.
            if (
                isinstance(value.get("defense"), str)
                and value["defense"] in legacy_defenses
                and "description" in value
            ):
                friendly = value["defense"]
                legacy = legacy_defenses[friendly]
                value = {
                    **value,
                    "defense": legacy,
                    "description": value["description"].replace(
                        f"vs {friendly}", f"vs {legacy}", 1
                    ),
                }
            canonical: dict[str, Any] = {}
            for key, item in value.items():
                if key in presentation_keys:
                    continue
                if key == "bounds_declaration" and item is None:
                    continue
                if key == "conditional_timeout" and item is False:
                    continue
                if key == "armed_timeout" and item is None:
                    continue
                if key == "guaranteed_out_of_bounds" and item is False:
                    continue
                if key == "game_actions" and isinstance(item, (list, tuple)):
                    item = [
                        action
                        for action in item
                        if not action.get("key", "").startswith("bounds:")
                        and not (
                            data.get("clock") is not None
                            and data.get("overtime") is None
                            and action.get("key", "").startswith(("timeout:", "timeout_after:"))
                        )
                    ]
                canonical[key] = semantic(item)
            return canonical
        if isinstance(value, (list, tuple)):
            return [semantic(item) for item in value]
        return value

    # Selector wording is presentation; retain m19 labels in the semantic digest.
    # Canonicalize only selector/decline wording, not choice IDs or enabled state.
    for action in data["actions"]["defense"]:
        action["label"] = f"Formation {action['key']}"
    if data["pending"] is not None:
        for choice in data["pending"]["choices"]:
            if choice.get("replay_label") is not None:
                choice["label"] = choice["replay_label"]
            if choice["id"] in {"decline", "kick:decline"}:
                choice["label"] = "Decline penalties and take the result"
    return _digest(semantic(data))
