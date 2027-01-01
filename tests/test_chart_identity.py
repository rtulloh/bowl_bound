"""Frozen chart identity exposed by save-backed game views (issue #383)."""

import json
from dataclasses import asdict, replace

import bowl_bound.save_game as save_codec
from bowl_bound.save_game import SavedGame, dumps_game, loads_game
from bowl_bound.session import PlaySession
from tests.synthetic_teams import team_chart


def _teams() -> tuple[object, object, dict[str, object]]:
    home = team_chart("Alpha Tech", season=1984, offense=4)
    away = team_chart("Alpha Tech", season=1972, offense=5)
    return home, away, {"1984/alpha-tech": home, "1972/alpha-tech": away}


def _game() -> tuple[SavedGame, dict[str, object]]:
    home, away, installed = _teams()
    game = SavedGame.new(
        home,
        away,
        home_id="1984/alpha-tech",
        away_id="1972/alpha-tech",
        seed=7,
    )
    return game, installed


def test_saved_game_view_exposes_frozen_chart_identity_per_side() -> None:
    game, installed = _game()
    view = game.view()
    identity = view.chart_identity

    assert identity is not None
    assert (identity.home.team_id, identity.home.season) == ("1984/alpha-tech", 1984)
    assert (identity.away.team_id, identity.away.season) == ("1972/alpha-tech", 1972)
    assert identity.home.fingerprint == save_codec._fingerprint(installed["1984/alpha-tech"])
    assert identity.away.fingerprint == save_codec._fingerprint(installed["1972/alpha-tech"])
    assert len(identity.home.fingerprint) == 64
    assert identity.home.fingerprint != identity.away.fingerprint


def test_chart_identity_survives_save_load_after_play() -> None:
    game, installed = _game()
    game.snap("1", "A")
    original = game.view()

    restored = loads_game(dumps_game(game), installed.__getitem__)

    assert restored.view() == original
    assert restored.view().chart_identity == original.chart_identity


def test_chart_identity_is_excluded_from_the_semantic_view_digest() -> None:
    game, _ = _game()
    view = game.view()
    legacy_data = asdict(view)
    legacy_data.pop("chart_identity")

    assert save_codec._semantic_view_digest(legacy_data) == save_codec._view_digest(view)

    changed = replace(
        view,
        chart_identity=replace(
            view.chart_identity,
            home=replace(view.chart_identity.home, fingerprint="0" * 64),
        ),
    )
    assert save_codec._view_digest(changed) == save_codec._view_digest(view)


def test_legacy_save_digest_without_chart_identity_still_loads() -> None:
    game, installed = _game()
    game.snap("1", "A")
    view = game.view()
    legacy_data = asdict(view)
    legacy_data.pop("chart_identity")
    payload = json.loads(dumps_game(game))
    payload["state_digest"] = save_codec._semantic_view_digest(legacy_data)
    payload["integrity"] = save_codec._digest(
        {key: value for key, value in payload.items() if key != "integrity"}
    )

    restored = loads_game(json.dumps(payload), installed.__getitem__)

    assert restored.view() == view
    assert restored.view().chart_identity == view.chart_identity


def test_drive_session_without_save_envelope_does_not_fabricate_identity() -> None:
    home, away, _ = _teams()
    session = PlaySession.new(home, away, seed=1, start_yards_to_goal=65)

    assert session.view().chart_identity is None
