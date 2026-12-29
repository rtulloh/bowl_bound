"""Standalone terminal presentation over public saved-game/coaching interfaces."""

import argparse
import os
import shlex
import stat
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from secrets import randbits, token_hex
from typing import TextIO

from .coaching_session import CoachingTurn, GameView, recommend_call
from .dice import DiceSequenceError
from .models import Play, TeamChart
from .save_game import MAX_SAVE_BYTES, SavedGame, dumps_game, loads_game
from .session import (
    DEFENSE_LABELS,
    PLAY_LABELS,
    BoxScoreRecap,
    BoxScoreTeam,
    HalftimeRecap,
    PendingDecisionError,
    PlayReport,
    SessionFinishedError,
)
from .team_catalog import TeamCatalog
from .team_catalog import TeamEntry as TeamEntry
from .team_csv import TeamFileMetadata

MAX_AUTOMATIC_STEPS = 100
_COMMAND_ERRORS = (
    ValueError,
    OSError,
    UnicodeError,
    PendingDecisionError,
    SessionFinishedError,
    DiceSequenceError,
)
_KICK_KEYS = {
    "punt": "P",
    "field_goal": "F",
    "kickoff": "K",
    "onside_kickoff": "O",
}
_ACTION_KEYS = {
    "kneel": "K",
    "elect_safety": "ES",
    "hail_mary": "H",
    "bounds:oob": "O",
    "bounds:ib": "I",
}
_ADVANCED_DEFENSE_LABELS = {
    "RUN": "Run Defense",
    "PASS": "Pass Defense",
    "NICKEL": "Nickel Zone",
    "REDZONE": "Red Zone",
    **{f"WC{number}": f"Wild Card: Play {number}" for number in (1, 2, 3, 4, 6, 7, 8, 9)},
    "WC5": "Wild Card: Option run",
    "WC5SOP": "Wild Card: Option SOP",
    "WC5BLP": "Wild Card: Option BLP",
    "WCSNEAK": "Wild Card: QB Sneak",
    "WCRZDZ": "Wild Card: Razzle-Dazzle",
}
_SITUATIONAL_PLAY_LABELS = {"Q": "QB Sneak", "RZDZ": "Razzle-Dazzle"}
_CHOICE_KEYS = {
    "receive": "R",
    "kick": "K",
    "offense": "O",
    "defense": "D",
    "return": "R",
    "touchback": "TB",
    "fair_catch": "FC",
    "hurry": "N",
    "spike": "S",
    "delay": "D",
}
HELP = (
    "Shortcuts: use the bracketed keys in the current menu (case-insensitive).\n"
    "Solitaire vs computer: 1-9, Q (QB Sneak), or RZDZ; use an offered A-F or "
    "Advanced II defense.\n"
    "Add T to a play or formation key (for example, 7T or AT) to request a timeout after "
    "the play. The game uses it only if offered.\n"
    "When offered: P punt, F field goal, K kickoff/kneel, O onside at kickoff, D delay penalty, "
    "H Hail Mary; R receive.\n"
    "Before a play: O declare out of bounds or I declare in bounds when offered.\n"
    "Full commands still work: call KEY; choose ID; kick KEY; action KEY.\n"
    "Inspect: status, stats (/), log, trace, help (?). Enter submits a displayed default only.\n"
    "Files: save PATH (private, new file only); load PATH (same local charts required).\n"
    "retry resumes a stopped computer turn; quit exits without an automatic save.\n"
    "Quote paths containing spaces. Saves and terminal chart traces are private."
)


TeamLoader = Callable[[str], TeamChart | tuple[TeamChart, TeamFileMetadata]]


def read_save(path: Path, loader: TeamLoader) -> SavedGame:
    """Bound file reads before invoking the unchanged validated save codec."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Load requires a regular, non-symlinked save file.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Load requires a regular save file.")
        data = source.read(MAX_SAVE_BYTES + 1)
    if len(data) > MAX_SAVE_BYTES:
        raise ValueError("Save exceeds the 2 MiB limit; current game unchanged.")
    return loads_game(data.decode("utf-8"), loader)


def write_save(path: Path, game: SavedGame) -> None:
    """Create a private file without replacing an existing file or following a symlink."""
    text = dumps_game(game)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as error:
        raise ValueError(
            "Save already exists; choose a new filename (nothing overwritten)."
        ) from error
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            target.write(text)
    except (OSError, KeyboardInterrupt):
        path.unlink(missing_ok=True)  # Only the new file exclusively created above.
        raise


class TerminalGame:
    """Adapt public engine views and legal IDs to an inspectable terminal session."""

    def __init__(
        self,
        game: SavedGame,
        load_team: TeamLoader,
        *,
        human_side: str = "home",
        output: TextIO | None = None,
        compact: bool = False,
        trace: bool = False,
        roster_root: Path | None = None,
    ) -> None:
        if human_side not in {"home", "away"}:
            raise ValueError(
                "Human side must be home or away; the opponent is computer-controlled."
            )
        if roster_root is not None:
            game.load_rosters(roster_root)
        self.roster_root = roster_root
        self.game = game
        self.load_team = load_team
        self.human_side = human_side
        self.output = output if output is not None else sys.stdout
        self.compact = compact
        self.trace = trace
        self.helper_enabled = True
        self.stopped = False
        self.automatic_paused = False
        self.last_report: PlayReport | None = None
        self._postgame_summary_shown = False
        self._final_recap_shown = False

    def _print(self, text: str) -> None:
        print(text, file=self.output)

    def public_view(self) -> tuple[GameView, CoachingTurn]:
        """Inspect public state without asking the coordinator for private selections."""
        return self.game.coach_view(self.human_side)

    def _present_halftime(self) -> None:
        """Print the shared engine recap once before any automatic kickoff."""
        review = getattr(self.game.view(), "review", None)
        if review is not None and review.kind == "halftime":
            if review.halftime is not None:
                self._halftime_box_score(review.halftime)
            else:
                self._print("\n" + review.title)
                for line in review.lines:
                    self._print(line)
            self.game.action(review.action.key)

    def _halftime_box_score(self, recap: HalftimeRecap) -> None:
        """Align engine-provided halftime facts using Paydirt's boxed layout."""
        if recap.result is not None:
            self._print("\n  " + recap.result)
        self._box_score(
            "HALFTIME STATS",
            BoxScoreRecap(
                periods=("Q1", "Q2"),
                home=BoxScoreTeam(
                    recap.home.name, (recap.home.first, recap.home.second), recap.home.total
                ),
                away=BoxScoreTeam(
                    recap.away.name, (recap.away.first, recap.away.second), recap.away.total
                ),
                statistics=recap.statistics,
                scoring=recap.scoring,
            ),
        )
        self._print("\n  " + recap.kickoff)

    def _box_score(self, title: str, recap: BoxScoreRecap) -> None:
        """Render halftime or final facts with the same aligned columns and borders."""
        name_width = max(10, len(recap.home.name), len(recap.away.name))
        periods = "  ".join(f"{period:>4}" for period in recap.periods)
        score_header = f"  {'TEAM':<{name_width}}  |  {periods}  |  {'TOTAL':>5}  "
        score_rows = [
            f"  {team.name:<{name_width}}  |  "
            + "  ".join(f"{points:>4}" for points in team.periods)
            + f"  |  {team.total:>5}  "
            for team in (recap.away, recap.home)
        ]
        label_width = max([22, *(len(row.label) for row in recap.statistics)])
        away_width = max([12, len(recap.away.name), *(len(row.away) for row in recap.statistics)])
        home_width = max([12, len(recap.home.name), *(len(row.home) for row in recap.statistics)])
        stats_header = (
            f"  {'Statistic':<{label_width}}  |  {recap.away.name:^{away_width}}  |  "
            f"{recap.home.name:^{home_width}}  "
        )
        stats_rows = [
            f"  {row.label:<{label_width}}  |  {row.away:^{away_width}}  |  "
            f"{row.home:^{home_width}}  "
            for row in recap.statistics
        ]
        scoring_rows = ["  " + line for line in recap.scoring]
        width = max(
            70,
            *(
                len(line)
                for line in [score_header, stats_header, *score_rows, *stats_rows, *scoring_rows]
            ),
        )

        def box(title: str, rows: list[str], *, header: str | None = None) -> None:
            border = "+" + "-" * width + "+"
            self._print("\n" + border)
            self._print(f"|{title:^{width}}|")
            self._print(border)
            if header is not None:
                self._print(f"|{header:<{width}}|")
                self._print("|" + "-" * width + "|")
            for row in rows:
                self._print(f"|{row:<{width}}|")
            self._print(border)

        box(title, score_rows, header=score_header)
        box("SCORING SUMMARY", scoring_rows)
        box("TEAM STATISTICS", stats_rows, header=stats_header)

    def display(self) -> None:
        """Display engine state, labels and public legal controls, never derived results."""
        self._present_halftime()
        view, turn = self.public_view()
        clock = getattr(view, "clock", None)
        away_timeout = f" ({clock.timeouts[1]})" if clock else ""
        home_timeout = f" ({clock.timeouts[0]})" if clock else ""
        parts = [f"{clock.quarter_label} {clock.label}"] if clock else []
        parts.append(
            f"{view.away} {view.score.away}{away_timeout} - "
            f"{view.home} {view.score.home}{home_timeout}"
        )
        if view.state:
            parts.extend(
                (
                    f"{view.state.situation} @ {view.state.spot}",
                    f"{view.state.possession_name} ball",
                )
            )
        self._print("\n" + " | ".join(parts))
        if self.trace and view.phase in {"opening_choice", "overtime_choice"}:
            self._toss_trace(view)
        routine_selection = view.phase == "scrimmage" and turn.human_role in {
            "offense",
            "defense",
        }
        if not routine_selection:
            for status in dict.fromkeys((view.status, turn.status)):
                self._print(status)
        if self.automatic_paused:
            self._print("Computer stopped. Inspect/save, then use retry to resume.")
        if view.finished:
            self._print("Inspect, save or quit; gameplay is finished.")
            if not self._final_recap_shown:
                recap = self.game.final_recap()
                if recap is not None:
                    self._box_score("FINAL STATS", recap)
                self._final_recap_shown = True
            self._postgame_call_summary(view)
            return
        guidance = self.game.fourth_down_guidance(self.human_side, view=view)
        if guidance:
            self._print(guidance.label)
            self._print(guidance.summary)
        if getattr(view, "clock_timing_label", None):
            self._print(view.clock_timing_label)
        if getattr(view, "armed_timeout_label", None):
            self._print(view.armed_timeout_label)
        self._controls(view, turn, compact=self.compact)
        if self.game.player_advice_available(self.human_side):
            self._print("Easy helper: " + ("on" if self.helper_enabled else "off") + " [Z] toggle")
            if self.helper_enabled:
                for line in self.game.player_advice(self.human_side):
                    self._print(line)

    def _shortcuts(
        self,
        view: GameView,
        turn: CoachingTurn,
    ) -> dict[str, tuple[str, str]]:
        """Bind keys to currently offered public IDs, never to football interpretations."""
        bindings: dict[str, tuple[str, str]] = {}
        if view.finished:
            return bindings
        actions = turn.actions
        for action in actions.offense + actions.defense:
            bindings[action.key.upper()] = ("call", action.key)
        for action in actions.special:
            if key := _KICK_KEYS.get(action.key):
                bindings.setdefault(key, ("kick", action.key))
        game_actions = turn.game_actions
        for action in game_actions:
            if key := _ACTION_KEYS.get(action.key):
                bindings.setdefault(key, ("action", action.key))
        pending = turn.pending
        if pending:
            choice_index = 0
            for choice in pending.choices:
                if not choice.enabled:
                    continue
                choice_index += 1
                target = ("choose", choice.id)
                if key := _CHOICE_KEYS.get(choice.id.rsplit(":", 1)[-1]):
                    bindings.setdefault(key, target)
                if not getattr(view, "clock_optional", False):
                    bindings.setdefault(str(choice_index), target)
        action_id = f"timeout:{self.human_side}"
        choice_id = f"clock:timeout:{self.human_side}"
        if pending and any(choice.id == choice_id and choice.enabled for choice in pending.choices):
            bindings.setdefault("T", ("choose", choice_id))
        elif any(action.key == action_id for action in game_actions):
            bindings.setdefault("T", ("action", action_id))
        return bindings

    def _postgame_call_summary(self, view: GameView) -> None:
        """Show Hard's replay-derived call history once after the final whistle."""
        if self._postgame_summary_shown:
            return
        self._postgame_summary_shown = True
        history = self.game.postgame_call_summary()
        if not history:
            return
        team_names = {"home": view.home, "away": view.away}
        self._print("\nHard coach learned these committed calls:")
        for side, role, calls in history:
            formatted = []
            for key, count in calls:
                if role == "offense":
                    label = (
                        _SITUATIONAL_PLAY_LABELS[key]
                        if key in _SITUATIONAL_PLAY_LABELS
                        else PLAY_LABELS[Play(int(key))]
                    )
                else:
                    label = (
                        DEFENSE_LABELS[key]
                        if key in DEFENSE_LABELS
                        else _ADVANCED_DEFENSE_LABELS[key]
                    )
                formatted.append(f"{label}: {count}")
            self._print(f"  {team_names[side]} {role}: " + ", ".join(formatted))

    def _controls(
        self,
        view: GameView,
        turn: CoachingTurn,
        *,
        compact: bool,
        show_help: bool = False,
    ) -> None:
        """Render full or compact controls using the same bindings as command dispatch."""
        if view.finished:
            self._print("Gameplay is finished; inspect, save or quit.")
            return
        bindings = self._shortcuts(view, turn)

        def label(
            verb: str, key: str, text: str, *, number_width: int = 0, text_width: int = 0
        ) -> str:
            aliases = [alias for alias, target in bindings.items() if target == (verb, key)]
            if verb == "choose":
                aliases.sort(key=lambda alias: (not alias.isdigit(), alias))
            shortcuts = " ".join(
                f"[{alias:>{number_width}}]" if alias.isdigit() else f"[{alias}]"
                for alias in aliases
            )
            command = f" ({verb} {key})" if verb == "choose" or not shortcuts else ""
            return f"{shortcuts} {text:<{text_width}}{command}".lstrip()

        actions = turn.actions
        if compact and (actions.offense or actions.defense):
            parts = []
            for role, calls, complete, span in (
                ("OFF", actions.offense, "123456789Q", "1-9,Q"),
                ("DEF", actions.defense, "ABCDEF", "A-F"),
            ):
                if calls:
                    keys = tuple(a.key for a in calls)
                    if keys == tuple(complete):
                        summary = span
                    elif role == "OFF" and keys == tuple("123456789Q") + ("RZDZ",):
                        summary = "1-9,Q,RZDZ"
                    elif role == "DEF" and keys[:6] == tuple("ABCDEF"):
                        summary = "A-F,+Advanced II"
                    else:
                        summary = ",".join(keys)
                    parts.append(f"{role}: {summary}")
            aliases = {target: alias for alias, target in bindings.items() if target[0] != "call"}
            if aliases:
                parts.append(",".join(aliases.values()))
            parts.append("W=save | /=stats | ?=help")
            default = None if self.automatic_paused else recommend_call(view, turn)
            suffix = f" (Default={default.key}/{default.label})" if default else ""
            self._print("  " + " | ".join(parts) + suffix)
            return

        def heading(title: str) -> None:
            self._print("\n" + title)
            self._print("  " + "-" * 40)

        if actions.offense:
            heading("OFFENSIVE PLAY CALL")
            for group, keys in (("RUNNING / OPTION PLAYS:", "12345"), ("PASSING PLAYS:", "6789")):
                calls = tuple(a for a in actions.offense if a.key in keys)
                if calls:
                    self._print("\n  " + group)
                    for action in calls:
                        text = f"[{action.key}] {action.label}"
                        self._print(f"    {text:<30}")
            situational = tuple(a for a in actions.offense if a.key in _SITUATIONAL_PLAY_LABELS)
            if situational:
                self._print("\n  SITUATIONAL PLAYS:")
                for action in situational:
                    self._print(f"    [{action.key}] {action.label}")
        if actions.defense:
            heading("DEFENSIVE FORMATION")
            for action in actions.defense:
                text = f"[{action.key}] {action.label}"
                self._print(f"    {text:<30}")
        game_actions = turn.game_actions
        special_plays = tuple(
            a
            for a in game_actions
            if not a.key.startswith(("timeout:", "timeout_after:"))
            and not a.key.startswith("bounds:")
        )
        if special_plays:
            self._print("\n  SPECIAL PLAYS:")
            for action in special_plays:
                self._print("    " + label("action", action.key, action.label))
        bounds_actions = tuple(a for a in game_actions if a.key.startswith("bounds:"))
        if bounds_actions:
            self._print("\n  PLAY MODIFIERS:")
            for action in bounds_actions:
                self._print("    " + label("action", action.key, action.label))
        if actions.special:
            self._print("\n  SPECIAL TEAMS:")
            for action in actions.special:
                self._print("    " + label("kick", action.key, action.label))
        pending = turn.pending
        optional_clock = getattr(view, "clock_optional", False)
        if pending and not optional_clock:
            heading(
                f"{pending.chooser} chooses (pick a desired outcome):"
                if any(choice.id.startswith("razzle:") for choice in pending.choices)
                else f"{pending.chooser} chooses:"
            )
            if pending.decision_context:
                self._print(f"  {pending.decision_context}\n")
            choices = tuple(choice for choice in pending.choices if choice.enabled)
            number_width = len(str(len(choices)))
            text_width = (
                max((len(choice.label) for choice in choices), default=0)
                if any(choice.presentation == "razzle_dazzle" for choice in choices)
                else 0
            )
            for choice in choices:
                self._print(
                    "    "
                    + label(
                        "choose",
                        choice.id,
                        choice.label,
                        number_width=number_width,
                        text_width=text_width,
                    )
                )
        self._print("\n  OPTIONS:")
        for action in game_actions:
            if action.key.startswith("timeout:"):
                self._print("    " + label("action", action.key, action.label))
        if pending and optional_clock:
            for choice in pending.choices:
                if choice.enabled:
                    self._print("    " + label("choose", choice.id, choice.label))
        clock = getattr(view, "clock", None)
        timeout_index = 0 if self.human_side == "home" else 1
        if (
            show_help
            and (actions.offense or actions.defense)
            and clock
            and clock.timeouts[timeout_index]
        ):
            self._print(
                "    Add T to a play or formation key (for example, 7T or AT) to request "
                "a timeout after the play. The game uses it only if offered."
            )
        if self.game.player_advice_available(self.human_side):
            self._print("    [Z] Easy helper                - Toggle coaching (terminal-local)")
        self._print("    [W] Save Game                  - New private save file")
        self._print("    [/] Stats                      - View current game statistics")
        self._print("    [?] Help                       - Redisplay this menu")
        self._print("    commands                       - Full commands, saves and traces")
        default = None if self.automatic_paused else recommend_call(view, turn)
        if default:
            self._print(f"    [Enter] Default={default.key}/{default.label}")
        self._print("")

    @staticmethod
    def _roll_text(roll: dict[str, object]) -> str:
        dice = roll.get("dice", ())
        faces = ", ".join(f"{die['label']}={die['face']}" for die in dice)
        return f"{roll.get('dice_label', 'Recorded dice')}: [{faces}] -> {roll['total']}"

    def _toss_trace(self, view: GameView) -> None:
        for section, rolls in (
            ("opening_toss", getattr(view, "toss_dice", ())),
            ("overtime_toss", getattr(view, "overtime_toss_dice", ())),
        ):
            for roll in rolls:
                self._print(f"  {section} | {self._roll_text(roll)}")

    def _trace(self, report: PlayReport) -> None:
        for entry in report.trace:
            self._print(
                f"  {entry.section} | {entry.team} | {entry.play} | "
                f"{entry.formation or 'No formation'} | {self._roll_text(entry.roll)} "
                f"| cell {entry.cell}"
            )

    def _report(self, report: PlayReport | None) -> None:
        if report is not None and report != self.last_report:
            self.last_report = report
            self._print("")
            if report.called_play:
                self._print(f"  Offense: {report.called_play}")
            if report.defense:
                self._print(f"  Defense: {report.defense}")
            self._print(f"► {self.game.commentary(report)}")
            if not report.supported:
                self._print(f"Not applied: {report.unsupported_reason}")
            if self.trace:
                self._trace(report)
            elif self.compact and report.trace:
                entries = (f"{e.section}:{e.roll['total']}→{e.cell!r}" for e in report.trace)
                self._print("  (" + " | ".join(entries) + ")")

    def advance_computer(self) -> None:
        """Advance only computer-owned turns; errors/guard require an explicit retry."""
        if self.automatic_paused:
            return
        for _ in range(MAX_AUTOMATIC_STEPS):
            self._present_halftime()
            _, turn = self.public_view()
            if not turn.automatic:
                return
            try:
                report, _, _ = self.game.coach_step(self.human_side)
                self._report(report)
                if report is not None and not report.supported:
                    self.automatic_paused = True
                    self._print("Computer stopped on unsupported result; inspect/save, then retry.")
                    return
            except _COMMAND_ERRORS as error:
                self.automatic_paused = True
                self._print(f"Computer stopped: {error}. Use retry when ready.")
                return
        self.automatic_paused = True
        self._print("Computer safety limit reached; inspect/save, then retry to resume.")

    def command(self, line: str) -> bool:
        """Handle one command; return whether gameplay/resume should advance the loop."""
        try:
            return self._command(shlex.split(line))
        except _COMMAND_ERRORS as error:
            self._print(f"Not applied: {error}")
            return False

    def _call_with_timeout(self, key: str) -> bool:
        """Submit one legal call, then use the human timeout only if the engine offers it."""
        view, turn = self.public_view()
        actions = turn.actions
        if key not in {a.key for a in actions.offense + actions.defense}:
            raise ValueError("Use an offered play or formation before requesting its timeout.")
        self._report(self.game.coach_step(self.human_side, key)[0])
        self.advance_computer()
        view, turn = self.public_view()
        timeout = self._shortcuts(view, turn).get("T")
        if timeout and timeout[0] == "action" and getattr(view, "overtime", None) is None:
            timeout = None  # A suffix requests a post-play timeout, never a new arm.
        if timeout is None:
            self._print("Play applied; your timeout was not offered after that play.")
            return True
        operation = "decide" if timeout[0] == "choose" else timeout[0]
        report = self.game.coach_execute(self.human_side, operation, timeout[1])[0]
        self._report(report)
        return True

    def _command(self, words: list[str]) -> bool:
        if not words:
            view, turn = self.public_view()
            default = None if self.automatic_paused else recommend_call(view, turn)
            if default is None:
                return False
            words = ["call", default.key]
        verb, *args = words
        if len(words) == 1 and verb.upper().endswith("T"):
            key = verb[:-1].upper()
            _, turn = self.public_view()
            if key in {action.key for action in turn.actions.offense + turn.actions.defense}:
                return self._call_with_timeout(key)
        verb = {"?": "help", "/": "stats"}.get(verb, verb.lower())
        if not args and verb.lower() == "z":
            if self.game.difficulty != "easy" and not self.game.coach_policy.startswith("easy-v"):
                raise ValueError("The helper is only available on Easy.")
            if not self.game.player_advice_available(self.human_side):
                raise ValueError("Toggle the Easy helper at play selection.")
            self.helper_enabled = not self.helper_enabled
            self._print("Easy helper: " + ("on" if self.helper_enabled else "off"))
            return False
        if not args and verb in {"quit", "exit"}:
            self.stopped = True
            self._print("Exited; game not saved automatically. Use save PATH before quitting.")
            return False
        if not args and verb in {"help", "commands", "status", "stats", "log", "trace"}:
            view = self.game.view()
            if verb == "help":
                self._controls(*self.public_view(), compact=False, show_help=True)
            elif verb == "commands":
                self._print(HELP)
            elif verb == "status":
                self.display()
            elif verb == "stats":
                self._print(f"Statistics: {view.home} | {view.away}")
                for row in view.statistics.rows:
                    self._print(f"{row.label}: {row.home} | {row.away}")
            elif verb == "log":
                for report in view.log:
                    self._print(f"{report.number}. {self.game.commentary(report)}")
            else:
                self._toss_trace(view)
                report = self.last_report or (view.log[-1] if view.log else None)
                if report:
                    self._trace(report)
                else:
                    self._print("No play trace recorded.")
            return False
        if verb.lower() == "w":
            verb = "save"
            if not args:
                root = Path("private-data")
                directory = root / "saves"
                if root.is_symlink() or directory.is_symlink():
                    raise ValueError("Default save folders must not be symlinks; use save PATH.")
                root.mkdir(mode=0o700, exist_ok=True)
                directory.mkdir(mode=0o700, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                args = [str(directory / f"bowl-bound-{stamp}-{token_hex(4)}.json")]
        if not args:
            missing_arguments = {
                "save": "Save requires a path; use W to create a private save file.",
                "load": "Load requires a path.",
                "call": "Call requires an offered play or formation.",
                "choose": "Choose requires an offered choice ID.",
                "kick": "Kick requires an offered special-team action.",
            }
            if message := missing_arguments.get(verb):
                raise ValueError(message)
        if len(args) == 1 and verb in {"save", "load"}:
            path = Path(args[0]).expanduser()
            if verb == "save":
                write_save(path, self.game)
                self._print(f"Saved privately to {path}; existing files are never overwritten.")
                resume = [
                    sys.executable,
                    "-m",
                    "bowl_bound",
                    "--load",
                    str(path.resolve()),
                    "--human",
                    self.human_side,
                ]
                if self.roster_root is not None:
                    resume.extend(["--seasons", str(self.roster_root.resolve())])
                if self.compact:
                    resume.append("--compact")
                if self.trace:
                    resume.append("--trace")
                self._print("Resume: " + shlex.join(resume))
                return False
            candidate = read_save(path, self.load_team)
            candidate.coach_view(self.human_side)  # Validate before replacing live game.
            if self.roster_root is not None:
                candidate.load_rosters(self.roster_root)
            self.game = candidate
            self.helper_enabled = True
            self.last_report = None
            self.automatic_paused = False
            self._final_recap_shown = False
            self._postgame_summary_shown = False
            self._print("Loaded; terminal control mode unchanged.")
            return True
        if verb == "retry" and not args:
            if not self.automatic_paused:
                raise ValueError("There is no stopped computer turn to retry.")
            self.automatic_paused = False
            return True
        view, turn = self.public_view()
        actions = turn.actions
        pending = turn.pending
        if not args and (target := self._shortcuts(view, turn).get(verb.upper())):
            verb, value = target
            args = [value]
        if verb == "call" and len(args) == 1:
            key = args[0].upper()
            if key in {a.key for a in actions.offense + actions.defense}:
                self._report(self.game.coach_step(self.human_side, key)[0])
                return True
        game_actions = turn.game_actions
        legal = {
            "choose": {c.id for c in pending.choices if c.enabled} if pending else set(),
            "kick": {a.key for a in actions.special},
            "action": {a.key for a in game_actions},
        }
        if len(args) == 1 and args[0] in legal.get(verb, set()):
            operation = "decide" if verb == "choose" else verb
            report = self.game.coach_execute(self.human_side, operation, args[0])[0]
            self._report(report)
            return True
        raise ValueError("Use an offered command/ID, or status/help to inspect legal controls.")

    def run(self, read_line: Callable[[str], str] | None = None) -> int:
        """Run interactively; EOF/interrupt never choose, auto-save or restart errors."""
        read_line = read_line or input
        try:
            self._print("Bowl Bound terminal — help for commands; saves/traces are private.")
            self.advance_computer()
            self.display()
            while not self.stopped:
                if self.command(read_line("bb> ")):
                    self.advance_computer()
                    self.display()
        except (EOFError, KeyboardInterrupt) as error:
            self._print("Exited; game not saved automatically. Use save PATH before quitting.")
            return 130 if isinstance(error, KeyboardInterrupt) else 0
        return 0


def _seed(value: str) -> int:
    result = int(value)
    if not 0 <= result <= 2**63 - 1:
        raise argparse.ArgumentTypeError("Seed must be between 0 and 2^63-1.")
    return result


def main(argv: list[str] | None = None) -> int:
    """Launch terminal play without importing a web server or optional dependencies."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: python -m bowl_bound --play -d medium "
        "--away 2007/harbor-tech --home 2007/cedar-valley --compact",
    )
    parser.add_argument("--play", action="store_true", help="Play interactively (default).")
    parser.add_argument(
        "--seasons",
        type=Path,
        default=Path("seasons"),
        help="Local team catalog root (default: seasons).",
    )
    parser.add_argument(
        "--list-teams", action="store_true", help="List installed team IDs and exit."
    )
    parser.add_argument("--home", help="Home season/team ID (default: 2007/cedar-valley).")
    parser.add_argument("--away", help="Away season/team ID (default: 2007/harbor-tech).")
    parser.add_argument(
        "--human",
        choices=("home", "away"),
        default="home",
        help="Human-controlled team; the opponent is computer-controlled (default: home).",
    )
    parser.add_argument("--game-type", choices=("regular", "postseason"))
    parser.add_argument("--seed", type=_seed)
    parser.add_argument("--coach-seed", type=_seed)
    parser.add_argument(
        "-d",
        "--difficulty",
        choices=("easy", "medium", "hard"),
        default=None,
        help=(
            "Computer difficulty: easy (0.3), medium (0.5, default), hard (0.7); "
            "dice odds never change."
        ),
    )
    parser.add_argument(
        "--load", type=Path, help="Resume a private save with unchanged local charts."
    )
    parser.add_argument("--compact", action="store_true", help="Compact legal play labels.")
    parser.add_argument("--trace", action="store_true", help="Show observed dice/chart audits.")
    args = parser.parse_args(argv)
    catalog = TeamCatalog(args.seasons)
    try:
        if args.list_teams:
            for entry in catalog.teams():
                print(f"{entry.key}: {entry.season} {entry.name}")
            for problem in catalog.problems:
                print(problem, file=sys.stderr)
            return 0
        if args.load:
            if args.difficulty is not None:
                raise ValueError("--load restores its saved difficulty; omit -d/--difficulty.")
            if any(
                value is not None
                for value in (
                    args.home,
                    args.away,
                    args.seed,
                    args.coach_seed,
                    args.game_type,
                )
            ):
                raise ValueError("--load uses saved teams/seeds/game type; omit new-game options.")
            game = read_save(args.load.expanduser(), catalog.load_with_metadata)
        else:
            home_id = args.home or "2007/cedar-valley"
            away_id = args.away or "2007/harbor-tech"
            home, home_metadata = catalog.load_with_metadata(home_id)
            away, away_metadata = catalog.load_with_metadata(away_id)
            game = SavedGame.new(
                home,
                away,
                home_id=home_id,
                away_id=away_id,
                seed=args.seed if args.seed is not None else randbits(63),
                coach_seed=args.coach_seed,
                difficulty=args.difficulty or "medium",
                mode="regulation",
                game_type=args.game_type or "regular",
                home_privileges=home_metadata.defense_chart_markers,
                away_privileges=away_metadata.defense_chart_markers,
                home_metadata=home_metadata,
                away_metadata=away_metadata,
            )
        return TerminalGame(
            game,
            catalog.load_with_metadata,
            human_side=args.human,
            roster_root=args.seasons,
            compact=args.compact,
            trace=args.trace,
        ).run()
    except _COMMAND_ERRORS as error:
        print(f"Cannot start terminal game: {error}", file=sys.stderr)
        return 1
