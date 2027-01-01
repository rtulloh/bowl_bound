"""Versioned private saves use synthetic teams and resume actual engine procedures."""

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pytest

import bowl_bound.save_game as save_codec
from bowl_bound.dice import DefensiveRoll, OffensiveRoll, ScriptedDice
from bowl_bound.models import (
    NormalizedCell,
    PenaltyCode,
    PenaltyData,
    PenaltyTeam,
    Play,
    ResultKind,
    SpecialTeamsColumn,
    TeamChart,
)
from bowl_bound.save_game import (
    SavedGame,
    SaveFormatError,
    dumps_game,
    loads_game,
)
from bowl_bound.session import PendingDecisionError, SessionFinishedError
from bowl_bound.team_csv import TeamFileMetadata
from bowl_bound.timing import Clock
from tests.synthetic_teams import metadata, team_chart, yards
from tests.test_models import provenance
from tests.test_special_teams import special_chart


def charts(*, cell: NormalizedCell | None = None, gain: int = 0):
    result = []
    for name in ("Home", "Away"):
        ordinary = team_chart(
            name, season=2002, offense=gain, defense=0, plays={Play.NINE: cell} if cell else None
        )
        kicks = special_chart(
            name,
            kickoff=yards(70),
            punt=yards(40),
            interception_return=yards(20),
            field_goal=yards(40),
        )
        result.append(replace(ordinary, special_teams=kicks.special_teams))
    return tuple(result)


def new(*, teams=None, mode="drive", rolls=None, clock=None, spot=65):
    home, away = teams or charts()
    return SavedGame.new(
        home,
        away,
        home_id="2002/home",
        away_id="2002/away",
        seed=1,
        mode=mode,
        start_yards_to_goal=spot,
        clock=clock,
        dice=ScriptedDice(rolls) if rolls is not None else None,
        advanced_ii=False,
    )


def clone(game, teams=None):
    home, away = teams or charts()
    restored = loads_game(dumps_game(game), lambda key: {"2002/home": home, "2002/away": away}[key])
    assert restored.view() == game.view()
    return restored


def opening(game):
    game.decide("toss:receive")
    game.kick("kickoff")
    game.decide("kick:touchback")


@pytest.mark.parametrize("choice", ["interception:return", "interception:decline"])
def test_pending_interception_uses_saved_future_source(choice: str) -> None:
    teams = charts(cell=NormalizedCell(ResultKind.INTERCEPTION, provenance(), yards=15))
    game = new(
        teams=teams, rolls=[OffensiveRoll(1, 0, 0), DefensiveRoll(1, 0), OffensiveRoll(1, 0, 0)]
    )
    game.snap("9", "A")
    restored = clone(game, teams)
    assert restored.decide(choice) == game.decide(choice)
    assert restored.view() == game.view()


@pytest.mark.parametrize("choice", ["accept:0:previous", "accept:0:end", "decline"])
def test_pending_penalty_restores_resolved_roll_not_another_snap(choice: str) -> None:
    teams = charts(
        cell=NormalizedCell(
            ResultKind.PENALTY,
            provenance(),
            penalty=PenaltyData(PenaltyTeam.DEFENSE, PenaltyCode.FIVE_YARDS),
        )
    )
    teams = tuple(
        replace(
            t,
            offense=tuple(
                replace(r, cell=yards(8)) if r.play is Play.NINE and r.roll != 10 else r
                for r in t.offense
            ),
        )
        for t in teams
    )
    game = new(
        teams=teams, rolls=[OffensiveRoll(1, 0, 0), DefensiveRoll(1, 0), OffensiveRoll(2, 0, 0)]
    )
    game.snap("9", "A")
    restored = clone(game, teams)
    assert restored.decide(choice) == game.decide(choice)
    assert restored.view() == game.view()


@pytest.mark.parametrize("choice", ["kick:fair_catch", "kick:return"])
def test_pending_punt_callbacks_are_rebuilt_without_serializing_code(choice: str) -> None:
    game = new(rolls=[OffensiveRoll(1, 0, 0), OffensiveRoll(1, 0, 0)])
    game.kick("punt")
    restored = clone(game)
    assert restored.decide(choice) == game.decide(choice)
    assert restored.view() == game.view()


@pytest.mark.parametrize("choice", ["conversion:kick", "conversion:two"])
def test_touchdown_and_conversion_resume_with_statistics(choice: str) -> None:
    teams = charts(gain=100)
    game = new(teams=teams)
    game.snap("1", "A")
    restored = clone(game, teams)
    assert restored.decide(choice) == game.decide(choice)
    if choice.endswith("two"):
        restored = clone(restored, teams)
        assert restored.snap("6", "A") == game.snap("6", "A")
    assert restored.view() == game.view()


def test_rng_resume_is_independent_of_view_and_save_requests() -> None:
    game = new(mode="regulation")
    opening(game)
    game.snap("1", "A")
    restored = clone(game)
    for _ in range(25):
        dumps_game(game)
        game.view()
        assert restored.snap("6", "A") == game.snap("6", "A")
        assert restored.view() == game.view()


def test_halftime_and_opening_kicker_resume_without_duplicate_kickoff() -> None:
    game = new(mode="regulation", clock=Clock(2, 1))
    opening(game)
    game.snap("1", "A")
    game.decide("clock:runoff")
    assert game.view().phase == "kickoff"
    assert game.view().clock.quarter == 3
    restored = clone(game)
    assert restored.kick("kickoff") == game.kick("kickoff")
    if game.view().pending:
        assert restored.decide("kick:touchback") == game.decide("kick:touchback")
    assert restored.view() == game.view()
    assert len(game.view().log) == 3


def test_pre_m30_halftime_save_resumes_at_automatic_second_half_kickoff() -> None:
    game = new(mode="regulation", clock=Clock(2, 1))
    opening(game)
    game.snap("1", "A")
    game.decide("clock:runoff")
    engine = game._engine
    legacy_view = engine._legacy_halftime_view
    assert legacy_view is not None and legacy_view.phase == "halftime_choice"

    payload = json.loads(dumps_game(game))
    payload["state_digest"] = save_codec._view_digest(legacy_view)
    payload["integrity"] = save_codec._digest(
        {key: value for key, value in payload.items() if key != "integrity"}
    )
    restored = loads_game(
        json.dumps(payload), lambda key: charts()[0] if key.endswith("home") else charts()[1]
    )

    assert restored.view() == game.view()
    assert restored.view().phase == "kickoff"
    assert restored.view().clock.quarter == 3


def test_quarter_orientation_change_keeps_legacy_home_left_save_digest_valid() -> None:
    game = new(mode="regulation", clock=Clock(1, 10))
    opening(game)
    game.snap("1", "A")
    game.decide("clock:runoff")
    view = game.view()
    assert view.clock.quarter == 2
    assert view.state is not None and view.state.home_on_left is False

    def home_left(value):
        if isinstance(value, dict):
            if "home_on_left" in value:
                value.pop("home_on_left")
                if {"possession", "yards_to_goal", "yards_to_go"} <= value.keys():
                    home = value["possession"] == "home"
                    ball = 100 - value["yards_to_goal"] if home else value["yards_to_goal"]
                    value["attacking"] = "right" if home else "left"
                    value["ball_from_left"] = ball
                    value["first_down_from_left"] = (
                        ball + value["yards_to_go"] if home else ball - value["yards_to_go"]
                    )
            return {key: home_left(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [home_left(item) for item in value]
        return value

    old_digest = save_codec._semantic_view_digest(home_left(asdict(view)))
    assert old_digest == save_codec._view_digest(view)
    payload = json.loads(dumps_game(game))
    payload["state_digest"] = old_digest
    payload["integrity"] = save_codec._digest(
        {key: value for key, value in payload.items() if key != "integrity"}
    )
    restored = loads_game(
        json.dumps(payload), lambda key: charts()[0] if key.endswith("home") else charts()[1]
    )
    assert restored.view() == game.view()
    assert restored.view().state.home_on_left is False


def test_pre_m30_halftime_choice_replays_only_when_kickoff_matches_fixed_order() -> None:
    game = new(mode="regulation", clock=Clock(2, 1))
    opening(game)
    game.snap("1", "A")
    game.decide("clock:runoff")
    engine = game._engine
    expected_kicker = engine._opening_kicker.other
    legacy_chooser = engine._toss_winner.other
    matching_choice = "half:kick" if expected_kicker is legacy_chooser else "half:receive"

    payload = json.loads(dumps_game(game))
    payload["commands"].append(
        {"operation": "decide", "arguments": [matching_choice], "error": None}
    )
    payload["integrity"] = save_codec._digest(
        {key: value for key, value in payload.items() if key != "integrity"}
    )
    restored = loads_game(
        json.dumps(payload), lambda key: charts()[0] if key.endswith("home") else charts()[1]
    )

    assert restored.view() == game.view()


def test_overtime_toss_series_timeout_and_final_guard_survive_resume() -> None:
    game = new(mode="regulation", clock=Clock(4, 1))
    opening(game)
    game.snap("1", "A")
    game.decide("clock:runoff")
    assert game.view().phase == "overtime_choice"
    restored = clone(game)
    assert restored.decide("ot:offense") == game.decide("ot:offense")
    timeout = game.view().game_actions[0].key
    assert restored.action(timeout) == game.action(timeout)
    restored = clone(restored)
    assert restored.kick("field_goal") == game.kick("field_goal")
    restored = clone(restored)
    assert restored.action("kneel") == game.action("kneel")
    for _ in range(3):
        assert restored.action("kneel") == game.action("kneel")
    assert game.view().finished
    restored = clone(restored)
    for current in (game, restored):
        with pytest.raises(SessionFinishedError):
            current.snap("1", "A")
    assert game.view() == restored.view()


def test_elected_safety_action_replays_after_save_resume() -> None:
    game = new(mode="regulation")
    opening(game)
    restored = clone(game)

    assert restored.action("elect_safety") == game.action("elect_safety")
    assert clone(restored).view() == game.view()


def test_rejected_requests_replay_without_changing_legal_state() -> None:
    game = new()
    with pytest.raises(ValueError, match="play must be"):
        game.snap("bad", "A")
    game.kick("punt")
    with pytest.raises(PendingDecisionError):
        game.snap("1", "A")
    restored = clone(game)
    assert restored.decide("kick:fair_catch") == game.decide("kick:fair_catch")
    assert restored.view() == game.view()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        "null",
        '{"schema_version":99}',
        '{"schema_version":1,"schema_version":1}',
        '{"x":NaN}',
    ],
)
def test_malformed_and_incompatible_saves_are_safe(text: str) -> None:
    with pytest.raises(SaveFormatError):
        loads_game(text, lambda _: pytest.fail("invalid save must not load teams"))


def test_changed_teams_are_rejected_and_save_omits_charts_and_local_paths() -> None:
    game = new()
    text = dumps_game(game)
    assert "offense" not in text and "provenance" not in text and "/Users/" not in text
    with pytest.raises(SaveFormatError, match="teams"):
        loads_game(text, lambda _: charts(gain=1)[0])
    data = json.loads(text)
    assert data["schema_version"] == 1
    assert data["teams"]["home"]["id"] == "2002/home"
    data["commands"] = [{"operation": "__import__", "arguments": []}]
    with pytest.raises(SaveFormatError):
        loads_game(json.dumps(data), lambda _: charts()[0])


def metadata_game(*, teams=None, rolls=None) -> SavedGame:
    home, away = teams or charts()
    return SavedGame.new(
        home,
        away,
        home_id="2002/home",
        away_id="2002/away",
        seed=1,
        dice=ScriptedDice(rolls) if rolls is not None else None,
        home_metadata=metadata(),
        away_metadata=metadata(),
    )


def metadata_loader(teams, *, updated=None, team_metadata=None):
    home, away = teams
    loaded = (updated or home, away)
    meta = team_metadata or metadata()
    return lambda key: (loaded[0] if key == "2002/home" else loaded[1], meta)


def test_metadata_save_accepts_unused_chart_cell_update() -> None:
    home, away = charts()
    changed_home = replace(
        home,
        offense=tuple(
            replace(row, cell=replace(row.cell, yards=9))
            if row.play is Play.NINE and row.roll == 10
            else row
            for row in home.offense
        ),
    )
    game = metadata_game(
        teams=(home, away),
        rolls=[OffensiveRoll(1, 0, 0), DefensiveRoll(1, 0)],
    )
    game.snap("1", "A")
    before = game.view()

    restored = loads_game(dumps_game(game), metadata_loader((home, away), updated=changed_home))

    # The loaded game binds the updated chart set, so its identity reports that
    # chart's fingerprint while the observable pre-identity view stays unchanged.
    assert replace(restored.view(), chart_identity=None) == replace(before, chart_identity=None)
    assert restored.view().chart_identity.home.fingerprint == save_codec._fingerprint(changed_home)
    assert restored.view().chart_identity.home.fingerprint != before.chart_identity.home.fingerprint
    assert restored._charts["home"] == changed_home


def test_metadata_save_rejects_chart_update_that_changes_replay_outcome() -> None:
    home, away = charts()
    changed_home = replace(
        home,
        offense=tuple(
            replace(row, cell=replace(row.cell, yards=9))
            if row.play is Play.ONE and row.roll == 10
            else row
            for row in home.offense
        ),
    )
    game = metadata_game(
        teams=(home, away),
        rolls=[OffensiveRoll(1, 0, 0), DefensiveRoll(1, 0)],
    )
    game.snap("1", "A")
    before = game.view()

    with pytest.raises(SaveFormatError, match="Updated team charts changed"):
        loads_game(dumps_game(game), metadata_loader((home, away), updated=changed_home))

    assert game.view() == before


@pytest.mark.parametrize(
    "changed",
    [
        replace(metadata(), power_rating=6.5),
        replace(metadata(), defense_chart_markers=("W",)),
        replace(metadata(), source_sha256="b" * 64),
    ],
)
def test_metadata_save_rejects_changed_team_metadata(changed: TeamFileMetadata) -> None:
    game = metadata_game()
    with pytest.raises(SaveFormatError, match="Saved team metadata"):
        loads_game(
            dumps_game(game),
            metadata_loader(charts(), team_metadata=changed),
        )


def test_metadata_save_requires_loader_metadata() -> None:
    home, away = charts()
    game = metadata_game(teams=(home, away))
    with pytest.raises(SaveFormatError, match="Saved team metadata"):
        loads_game(dumps_game(game), lambda key: home if key == "2002/home" else away)


@pytest.mark.parametrize("field", ["fingerprint", "metadata_fingerprint"])
def test_save_rejects_malformed_team_hash_before_lookup(field: str) -> None:
    data = json.loads(dumps_game(metadata_game()))
    data["teams"]["home"][field] = "0" * 63
    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda _: pytest.fail("invalid save must not load teams"))


def seal(data: dict) -> str:
    import hashlib

    payload = {key: value for key, value in data.items() if key != "integrity"}
    data["integrity"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return json.dumps(data)


def legacy_fixture_for_current_runtime(fixture: Path) -> str:
    data = json.loads(fixture.read_text(encoding="utf-8"))
    data["python"] = [sys.version_info.major, sys.version_info.minor]
    return seal(data)


def pre_floor_chart(chart: TeamChart, field_goal: NormalizedCell) -> TeamChart:
    """Rebuild a legacy fixture's pre-DATA-073 chart shape for fingerprint matching.

    These authentic pre-migration saves were created before the mandatory
    field-goal block/fumble floor, so their stored chart fingerprints describe
    the original uniform field-goal column. The fixture bytes stay untouched;
    this only reproduces the documented legacy chart content.
    """
    return replace(
        chart,
        special_teams=tuple(
            replace(record, cell=field_goal)
            if record.column is SpecialTeamsColumn.FIELD_GOAL
            else record
            for record in chart.special_teams
        ),
    )


def _m21_post_m27_digest(game: SavedGame) -> str:
    """Reproduce the M21 view before M22 actions, without reintroducing runoff."""
    data = asdict(game.view())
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
    data["clock_modifiers"] = [
        action for action in data.get("clock_modifiers", []) if action["id"] != "clock:delay"
    ]
    if data.get("pending") is not None:
        data["pending"]["choices"] = [
            choice for choice in data["pending"]["choices"] if choice["id"] != "clock:delay"
        ]
    return save_codec._semantic_view_digest(data)


def _m21_post_m27_save(game: SavedGame) -> str:
    data = json.loads(dumps_game(game))
    data["engine_profile"] = "bowl-bound-m21-v1"
    del data["config"]["advanced_ii"]
    data["state_digest"] = _m21_post_m27_digest(game)
    return seal(data)


@pytest.mark.parametrize(
    "path,value",
    [
        (("schema_version",), True),
        (("engine_profile",), "other"),
        (("python",), [0, 0]),
        (("config", "seed"), True),
        (("config", "mode"), []),
        (("config", "clock", "quarter"), 5),
        (("config", "clock", "timeouts"), [4, 0]),
        (("teams", "home", "id"), "../../private"),
        (("random_state", "state"), [3, [0] * 624, None]),
        (("random_state", "state"), [3, [0] * 624 + [625], None]),
        (("random_state", "state"), [3, [False] * 625, None]),
        (("rolls",), [[9, 9, 9]]),
        (("rolls",), [[True, 0, 0]]),
        (("commands",), [{"operation": "eval", "arguments": [], "error": None}]),
        (("commands",), [{"operation": "snap", "arguments": [1, "A"], "error": None}]),
        (("commands",), [{"operation": "kick", "arguments": ["punt"], "error": []}]),
    ],
)
def test_structural_validation_rejects_resigned_malformed_fields_before_team_lookup(
    path, value
) -> None:
    data = json.loads(dumps_game(new()))
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda _: pytest.fail("malformed save must not look up teams"))


def test_m22_save_rejects_nested_legacy_marker_values_before_team_lookup() -> None:
    data = json.loads(dumps_game(new()))
    data["engine_profile"] = save_codec.ENGINE_PROFILE
    data["config"]["advanced_ii"] = True
    data["teams"]["home"]["privileges"] = [["W"]]
    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda _: pytest.fail("malformed save must not look up teams"))


def test_saves_write_defense_chart_markers_and_read_legacy_privileges() -> None:
    home, away = charts()
    game = SavedGame.new(
        home,
        away,
        home_id="2002/home",
        away_id="2002/away",
        seed=1,
        home_privileges=("W",),
        advanced_ii=True,
    )

    data = json.loads(dumps_game(game))
    assert data["teams"]["home"]["defense_chart_markers"] == ["W"]
    assert "privileges" not in data["teams"]["home"]

    data["teams"]["home"]["privileges"] = data["teams"]["home"].pop("defense_chart_markers")
    home_metadata = TeamFileMetadata(5.5, ("W",), "Home", "a" * 64, ())
    away_metadata = TeamFileMetadata(5.5, (), "Away", "b" * 64, ())
    restored = loads_game(
        seal(data),
        lambda key: (home, home_metadata) if key == "2002/home" else (away, away_metadata),
    )

    assert json.loads(dumps_game(restored))["teams"]["home"]["defense_chart_markers"] == ["W"]


def test_normal_games_keep_defense_chart_markers_without_enabling_wild_card() -> None:
    """Printed W metadata is provenance, not a default rules-profile entitlement."""
    home, away = charts()
    game = SavedGame.new(
        home,
        away,
        home_id="2002/home",
        away_id="2002/away",
        seed=1,
        away_privileges=("W",),
    )

    assert game._config["advanced_ii"] is False
    assert not any(action.key.startswith("WC") for action in game.view().actions.defense)

    # A legacy normal-player save can retain earlier results, but must not offer
    # deferred Wild Card calls once it is loaded into the current rules profile.
    legacy = SavedGame.new(
        home,
        away,
        home_id="2002/home",
        away_id="2002/away",
        seed=1,
        advanced_ii=True,
        away_privileges=("W",),
    )
    home_metadata = metadata()
    away_metadata = replace(metadata(), defense_chart_markers=("W",))
    restored = loads_game(
        dumps_game(legacy),
        lambda key: (home, home_metadata) if key == "2002/home" else (away, away_metadata),
    )

    assert restored._config["advanced_ii"] is False
    assert not any(action.key.startswith("WC") for action in restored.view().actions.defense)


def test_intentional_delay_save_replays_without_dice_or_state_drift() -> None:
    game = new(
        mode="regulation",
        clock=Clock(1, 50),
        rolls=[
            OffensiveRoll(3, 4, 5),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
        ],
    )
    opening(game)
    game.snap("9", "A")
    game.decide("clock:delay")

    restored = clone(game)

    assert restored.view() == game.view()


def test_pre_delay_clock_choice_save_digest_remains_loadable() -> None:
    game = new(
        mode="regulation",
        clock=Clock(1, 50),
        rolls=[
            OffensiveRoll(3, 4, 5),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
        ],
    )
    opening(game)
    game.snap("9", "A")
    data = json.loads(dumps_game(game))
    legacy_view = asdict(game.view())
    legacy_view["actions"]["offense"] = [
        action for action in legacy_view["actions"]["offense"] if action["key"] != "RZDZ"
    ]
    legacy_view["actions"]["defense"] = [
        action for action in legacy_view["actions"]["defense"] if action["key"] != "WCRZDZ"
    ]
    legacy_view["pending"]["choices"] = [
        choice for choice in legacy_view["pending"]["choices"] if choice["id"] != "clock:delay"
    ]
    legacy_view["clock_modifiers"] = [
        choice for choice in legacy_view["clock_modifiers"] if choice["id"] != "clock:delay"
    ]
    data["state_digest"] = save_codec._semantic_view_digest(legacy_view)

    restored = loads_game(
        seal(data), lambda key: charts()[0] if key == "2002/home" else charts()[1]
    )

    assert restored.view() == game.view()


def test_save_rejects_ambiguous_legacy_and_current_marker_keys() -> None:
    data = json.loads(dumps_game(new()))
    data["teams"]["home"]["privileges"] = []
    data["teams"]["home"]["defense_chart_markers"] = []

    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda _: pytest.fail("ambiguous save must not look up teams"))


@pytest.mark.parametrize(
    "change", ["unused_roll", "missing_roll", "wrong_roll_kind", "state_digest", "error"]
)
def test_replay_rejects_mismatched_evidence_even_with_valid_checksum(change: str) -> None:
    game = new()
    game.snap("1", "A")
    data = json.loads(dumps_game(game))
    if change == "unused_roll":
        data["rolls"].append([1, 0, 0])
    elif change == "missing_roll":
        data["rolls"].pop()
    elif change == "wrong_roll_kind":
        data["rolls"][0] = [1, 0]
    elif change == "state_digest":
        data["state_digest"] = "0" * 64
    else:
        data["commands"][0]["error"] = "ValueError"
    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda key: charts()[0 if key.endswith("home") else 1])


def test_save_waits_until_inflight_snap_and_journal_commit_together(monkeypatch) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    game = new()
    entered, release, saved = Event(), Event(), Event()
    original = game._engine.snap

    def paused(*args, **kwargs):
        result = original(*args, **kwargs)
        entered.set()
        assert release.wait(2)
        return result

    def save():
        text = dumps_game(game)
        saved.set()
        return text

    monkeypatch.setattr(game._engine, "snap", paused)
    with ThreadPoolExecutor(2) as pool:
        snap_future = pool.submit(game.snap, "1", "A")
        assert entered.wait(2)
        save_future = pool.submit(save)
        try:
            assert not saved.wait(0.05), "save observed uncommitted snap state"
        finally:
            release.set()
        snap_future.result()
        text = save_future.result()
    restored = loads_game(text, lambda key: charts()[0 if key.endswith("home") else 1])
    assert restored.view() == game.view()


def test_saved_wrapper_preserves_existing_seeded_engine_behavior() -> None:
    from bowl_bound.regulation import RegulationGame
    from bowl_bound.session import PlaySession

    home, away = charts()
    for mode in ("drive", "regulation"):
        saved = new(mode=mode)
        plain = (
            PlaySession.new(home, away, seed=1)
            if mode == "drive"
            else RegulationGame.new(home, away, seed=1)
        )
        if mode == "regulation":
            opening(saved)
            opening(plain)
        for _ in range(3):
            assert saved.snap("1", "A") == plain.snap("1", "A")
        # SavedGame adds the save-envelope chart identity; the engine view is identical.
        assert replace(saved.view(), chart_identity=None) == plain.view()
        assert saved.view().chart_identity is not None


def test_loading_replays_only_observed_rolls_without_drawing_new_random_values(monkeypatch) -> None:
    from bowl_bound.dice import RandomDice

    game = new(mode="regulation")
    opening(game)
    game.snap("1", "A")
    text = dumps_game(game)
    with monkeypatch.context() as context:
        context.setattr(
            RandomDice, "offensive", lambda _: pytest.fail("load drew fresh offensive dice")
        )
        context.setattr(
            RandomDice, "defensive", lambda _: pytest.fail("load drew fresh defensive dice")
        )
        restored = loads_game(text, lambda key: charts()[0 if key.endswith("home") else 1])
    assert restored.snap("6", "A") == game.snap("6", "A")


def test_coaching_kneel_query_does_not_change_semantic_save_digest() -> None:
    view = new(mode="regulation", clock=Clock(4, 30)).view()

    assert save_codec._view_digest(view) == save_codec._view_digest(
        replace(view, can_kneel_out_game=not view.can_kneel_out_game)
    )


def test_pre_m27_normal_timing_digest_remains_loadable() -> None:
    fixture = Path(__file__).parent / "fixtures" / "legacy_pre_m27_normal.json"
    teams = charts(cell=NormalizedCell(ResultKind.INCOMPLETE, provenance()))
    legacy = tuple(pre_floor_chart(chart, yards(40)) for chart in teams)
    restored = loads_game(
        legacy_fixture_for_current_runtime(fixture),
        lambda key: legacy[0 if key.endswith("home") else 1],
    )

    expected = new(mode="regulation", clock=Clock(1, 600), teams=teams)
    opening(expected)
    expected.snap("1", "A")
    expected.snap("1", "A")
    expected.snap("9", "A")
    # Legacy fixtures pin pre-floor chart fingerprints, so only the identity differs.
    assert replace(restored.view(), chart_identity=None) == replace(
        expected.view(), chart_identity=None
    )
    assert restored.view().chart_identity.home.fingerprint == save_codec._fingerprint(legacy[0])
    assert restored.snap("6", "A") == expected.snap("6", "A")
    assert replace(restored.view(), chart_identity=None) == replace(
        expected.view(), chart_identity=None
    )


def test_pre_m27_clock_choice_save_loads_without_restoring_runoff_action() -> None:
    fixture = Path(__file__).parent / "fixtures" / "legacy_pre_m27_clock.json"
    legacy = tuple(pre_floor_chart(chart, yards(40)) for chart in charts())
    restored = loads_game(
        legacy_fixture_for_current_runtime(fixture),
        lambda key: legacy[0 if key.endswith("home") else 1],
    )

    expected = new(mode="regulation", clock=Clock(1, 600))
    opening(expected)
    expected.snap("1", "A")
    assert replace(restored.view(), chart_identity=None) == replace(
        expected.view(), chart_identity=None
    )
    assert restored.view().chart_identity.home.fingerprint == save_codec._fingerprint(legacy[0])
    assert restored.view().clock_optional
    assert all(
        choice.id != "clock:runoff"
        for choice in restored.view().clock_modifiers + restored.view().pending.choices
    )


@pytest.mark.parametrize("state", ["drive", "kickoff", "clock_choice"])
def test_m21_post_m27_saves_load_without_reintroducing_runoff(state: str) -> None:
    game = new(mode="regulation") if state != "drive" else new()
    if state == "kickoff":
        game.decide("toss:receive")
    elif state == "clock_choice":
        opening(game)
        game.snap("1", "A")

    restored = loads_game(
        _m21_post_m27_save(game),
        lambda key: {"2002/home": charts()[0], "2002/away": charts()[1]}[key],
    )

    assert restored.view() == game.view()
    if state == "clock_choice":
        assert all(
            choice.id != "clock:runoff"
            for choice in restored.view().clock_modifiers + restored.view().pending.choices
        )


def test_save_from_different_python_minor_version_is_rejected() -> None:
    data = json.loads(dumps_game(new()))
    data["python"] = [sys.version_info.major, sys.version_info.minor + 1]

    with pytest.raises(SaveFormatError):
        loads_game(seal(data), lambda _: pytest.fail("incompatible save must not load teams"))


def test_hurry_state_and_timeout_counts_survive_resume() -> None:
    game = new(mode="regulation")
    opening(game)
    game.snap("1", "A")
    game.decide("clock:timeout:home")
    game.snap("1", "A")
    game.decide("clock:hurry")
    assert game.view().hurried and game.view().clock.timeouts == (2, 3)
    restored = clone(game)
    assert restored.snap("1", "A") == game.snap("1", "A")
    assert restored.view() == game.view()


def test_repeated_overtime_and_paired_try_resume_do_not_add_offensive_statistics() -> None:
    teams = tuple(
        replace(
            t,
            offense=tuple(
                replace(r, cell=yards(100)) if r.play is Play.ONE else r for r in t.offense
            ),
        )
        for t in charts()
    )
    teams = tuple(replace(t, season=2021) for t in teams)
    game = new(teams=teams, mode="regulation", clock=Clock(4, 1))
    opening(game)
    game.snap("3", "A")
    game.decide("clock:runoff")
    game.decide("ot:offense")
    for _ in range(4):
        game.snap("1", "A")
        game.decide("conversion:two")
        game = clone(game, teams)
        game.snap("1", "A")
    assert game.view().overtime.round_number == 3
    assert game.view().overtime.paired_tries
    before = game.view().statistics
    restored = clone(game, teams)
    assert restored.snap("1", "A") == game.snap("1", "A")
    restored = clone(restored, teams)
    assert restored.snap("3", "A") == game.snap("3", "A")
    assert restored.view() == game.view()
    assert game.view().finished and game.view().statistics == before


def test_return_fumble_penalty_continuation_is_restored_before_next_recovery() -> None:
    foul = NormalizedCell(
        ResultKind.PENALTY,
        provenance(),
        penalty=PenaltyData(PenaltyTeam.OFFENSE, PenaltyCode.FIXED, 5),
    )
    teams = charts(cell=NormalizedCell(ResultKind.INTERCEPTION, provenance(), yards=15))
    home, away = teams
    return_chart = special_chart(
        "Away", interception_return=NormalizedCell(ResultKind.FUMBLE, provenance(), yards=4)
    )
    away = replace(
        away,
        special_teams=tuple(
            replace(r, cell=foul) if r.column.value == "interception_return" and r.roll == 10 else r
            for r in return_chart.special_teams
        ),
    )
    teams = (home, away)
    game = new(
        teams=teams,
        rolls=[
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(2, 0, 0),
            OffensiveRoll(1, 0, 0),
        ],
    )
    game.snap("9", "A")
    game.decide("interception:return")
    assert any(c.id == "return:decline" for c in game.view().pending.choices)
    restored = clone(game, teams)
    assert restored.decide("return:decline") == game.decide("return:decline")
    assert restored.view() == game.view()


@pytest.mark.parametrize(
    "limit,value", [("MAX_SAVE_BYTES", 1), ("MAX_COMMANDS", 0), ("MAX_ROLLS", 0)]
)
def test_save_limits_fail_without_altering_live_game(monkeypatch, limit: str, value: int) -> None:
    from bowl_bound import save_game

    game = new()
    game.snap("1", "A")
    before = game.view()
    monkeypatch.setattr(save_game, limit, value)
    with pytest.raises(SaveFormatError):
        dumps_game(game)
    assert game.view() == before
    assert game.snap("1", "A").supported


def test_unsupported_dice_source_is_refused_before_play() -> None:
    home, away = charts()
    with pytest.raises(SaveFormatError, match="dice source"):
        SavedGame.new(home, away, home_id="2002/home", away_id="2002/away", seed=1, dice=object())


def test_complete_regulation_resume_matches_score_clock_statistics_and_traces() -> None:
    game = new(mode="regulation")
    opening(game)
    restored = clone(game)
    phases = set()
    second_half_kickoff_seen = False
    checkpoints = set()
    for _ in range(1000):
        view = game.view()
        phases.add(view.phase)
        if (
            not second_half_kickoff_seen
            and view.clock.quarter == 3
            and view.phase == "kickoff"
            and view.pending is None
        ):
            second_half_kickoff_seen = True
            assert view.state.possession == ("away" if view.opening_kicker == "home" else "home")
        checkpoint = (
            view.clock.quarter,
            view.phase,
            view.overtime.round_number if view.overtime else 0,
        )
        if checkpoint not in checkpoints:
            checkpoints.add(checkpoint)
            restored = clone(restored)
        assert restored.view() == view
        if view.finished:
            assert {"kickoff", "overtime_choice", "final"} <= phases
            assert second_half_kickoff_seen
            assert "halftime_choice" not in phases
            for quarter in range(1, 5):
                assert (
                    sum(c.before - c.after for c in view.timing_log if c.quarter == quarter) == 900
                )
            assert view.statistics.home.total_plays + view.statistics.away.total_plays > 100
            return
        if view.pending and not view.clock_optional:
            choices = [c.id for c in view.pending.choices if c.enabled]
            choice = next(
                (c for c in ("clock:runoff", "ot:offense", "kick:touchback") if c in choices),
                choices[0],
            )
            assert restored.decide(choice) == game.decide(choice)
        elif view.phase == "kickoff":
            assert restored.kick("kickoff") == game.kick("kickoff")
        elif view.overtime and view.overtime.series_number == 2:
            assert restored.action("kneel") == game.action("kneel")
        elif view.overtime:
            assert restored.kick("field_goal") == game.kick("field_goal")
        else:
            assert restored.snap("1", "A") == game.snap("1", "A")
    pytest.fail("synthetic saved regulation did not finish")


def test_oversized_remaining_script_cannot_export_an_unloadable_save(monkeypatch) -> None:
    from bowl_bound import save_game

    game = new(rolls=[OffensiveRoll(1, 0, 0)] * 5)
    monkeypatch.setattr(save_game, "MAX_ROLLS", 4)
    with pytest.raises(SaveFormatError):
        dumps_game(game)


def test_failed_scripted_request_is_refused_instead_of_exporting_unreplayable_dice() -> None:
    from bowl_bound.dice import DiceSequenceError

    game = new(rolls=[OffensiveRoll(1, 0, 0)])
    with pytest.raises(DiceSequenceError):
        game.snap("1", "A")
    with pytest.raises(SaveFormatError):
        dumps_game(game)


@pytest.mark.parametrize("profile", ["bowl-bound-m18-v1", "bowl-bound-m18a-v1"])
def test_pre_ui_engine_profile_is_rejected_before_replay(profile: str) -> None:
    game = new()
    data = json.loads(dumps_game(game))
    data["engine_profile"] = profile
    with pytest.raises(SaveFormatError, match="incompatible"):
        loads_game(seal(data), lambda _: pytest.fail("old profile must not look up teams"))


@pytest.mark.parametrize("depth", [0, 5, 9])
def test_save_resumes_end_zone_interception_depth_and_future_return(depth: int) -> None:
    teams = charts(cell=NormalizedCell(ResultKind.INTERCEPTION, provenance(), yards=10 + depth))
    game = new(
        teams=teams,
        spot=10,
        rolls=[OffensiveRoll(1, 0, 0), DefensiveRoll(1, 0), OffensiveRoll(1, 0, 0)],
    )
    game.snap("9", "A")
    # The catch is in the defender's own end zone, so the pause is saved with the
    # direct touchback choice before any return roll is spent.
    assert [c.id for c in game.view().pending.choices] == [
        "interception:return",
        "interception:touchback",
        "interception:decline",
    ]
    restored = clone(game, teams)
    # Return now consumes the return roll and resolves in one step, at the actual depth.
    assert restored.decide("interception:return") == game.decide("interception:return")
    assert game.view().state.yards_to_goal == 80 + depth
    assert game.view().statistics.home.interceptions == 1


def test_complete_variable_yardage_game_reconciles_clock_stats_and_save_continuation() -> None:
    from bowl_bound.models import VariableReference

    variable = NormalizedCell(
        ResultKind.VARIABLE_DS, provenance(), variable=VariableReference.DS, variable_multiplier=1
    )
    teams = tuple(
        replace(t, offense=tuple(replace(r, cell=variable) for r in t.offense)) for t in charts()
    )
    game = new(teams=teams, mode="regulation")
    opening(game)
    restored = clone(game, teams)
    for _ in range(1000):
        view = game.view()
        assert restored.view() == view
        if view.finished:
            for quarter in range(1, 5):
                assert (
                    sum(c.before - c.after for c in view.timing_log if c.quarter == quarter) == 900
                )
            reports = [r for r in view.log if r.statistics.kind.value != "excluded"]
            assert reports and all(r.supported for r in view.log)
            assert any(e.section == "variable:offense" for r in reports for e in r.trace)
            for side in ("home", "away"):
                facts = [r.statistics for r in reports if r.statistics.team.value == side]
                stats = getattr(view.statistics, side)
                assert stats.total_plays == len(facts)
                assert stats.total_yards == sum(f.yards for f in facts)
            return
        if view.pending and not view.clock_optional:
            choices = [c.id for c in view.pending.choices if c.enabled]
            choice = next(
                (c for c in ("clock:runoff", "ot:offense", "kick:touchback") if c in choices),
                choices[0],
            )
            assert restored.decide(choice) == game.decide(choice)
        elif view.phase == "kickoff":
            assert restored.kick("kickoff") == game.kick("kickoff")
        elif view.overtime and view.overtime.series_number == 2:
            assert restored.action("kneel") == game.action("kneel")
        elif view.overtime:
            assert restored.kick("field_goal") == game.kick("field_goal")
        else:
            assert restored.snap("1", "A") == game.snap("1", "A")
        if game.view().clock.quarter != view.clock.quarter:
            restored = clone(restored, teams)
    pytest.fail("synthetic variable-yardage regulation did not finish")


def test_pending_own_recovery_foul_replays_original_line_to_gain() -> None:
    from bowl_bound.models import SpecialTeamsColumn
    from tests.test_engine_hardening import return_team

    foul = NormalizedCell(
        ResultKind.PENALTY,
        provenance(),
        penalty=PenaltyData(PenaltyTeam.OFFENSE, PenaltyCode.FIXED, 5),
    )
    home = return_team("Home", 0)
    home = replace(
        home,
        offense=team_chart(
            "Home",
            offense=1,
            plays={Play.NINE: NormalizedCell(ResultKind.FUMBLE, provenance(), yards=9)},
        ).offense,
        special_teams=tuple(
            replace(r, cell=foul)
            if r.column is SpecialTeamsColumn.INTERCEPTION_RETURN and r.roll == 10
            else r
            for r in home.special_teams
        ),
    )
    teams = (home, return_team("Away"))
    game = new(
        teams=teams,
        rolls=[
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
            OffensiveRoll(1, 0, 0),
            DefensiveRoll(1, 0),
            OffensiveRoll(1, 4, 3),
            OffensiveRoll(1, 0, 0),
            OffensiveRoll(1, 0, 1),
        ],
    )
    game.snap("1", "A")
    game.snap("1", "A")
    game.snap("9", "A")
    restored = clone(game, teams)
    report = game.decide("return:accept")
    assert restored.decide("return:accept") == report
    assert (report.state_after.down, report.state_after.yards_to_go) == (3, 4)
    assert report.statistics.yards == 9
