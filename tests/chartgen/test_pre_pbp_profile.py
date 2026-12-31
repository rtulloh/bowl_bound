"""Reviewed-profile defense expression tests for the 1972 pre-PBP rollout."""

from __future__ import annotations

import copy
import csv
import io
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from bowl_bound.models import Defense, Play
from tools.chartgen import pre_pbp
from tools.chartgen.pre_pbp import SourcePackError, load_source_pack

ROOT = Path(__file__).resolve().parents[2]
PACK_1972 = ROOT / "tools/chartgen/sources/1972-source-pack.json"
PLAY_NAMES = (
    "Line Plunge",
    "Counter",
    "End Reverse",
    "Draw",
    "Option",
    "Screen",
    "Sprint Out",
    "Boot-leg",
    "Drop Back",
)
RUSH_PLAYS = PLAY_NAMES[:5]
PASS_PLAYS = PLAY_NAMES[5:]


def _is_stop(token: str) -> bool:
    token = token.strip().rstrip("*")
    if not token:
        return False
    if token in {"BLACK", "QT"} or token.startswith("INT"):
        return True
    if token == "F" or token.startswith(("F ", "F+", "F-")):
        return True
    if (token.startswith("(") and token.endswith(")")) or (
        token.startswith("[") and token.endswith("]")
    ):
        try:
            return int(token[1:-1]) < 0
        except ValueError:
            return False
    return False


def _numeric(token: str) -> bool:
    return bool(re.fullmatch(r"[+-]?\d+", token.strip()))


def _rows(rows: list[dict[str, str]], formation: str, play: str) -> list[str]:
    return [row[play] for row in rows if row["Formation"] == formation]


def _mean_numeric(tokens: list[str]) -> float:
    values = [int(token) for token in tokens if _numeric(token)]
    assert values, tokens
    return sum(values) / len(values)


def _team_defense(team: str) -> tuple[list[dict[str, str]], dict[str, object]]:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    record = pack.teams[team]
    outputs, _receipt_text, _provenance, receipt = pre_pbp._profile_team(
        pack,
        team,
        record,
        profile=pack.input_payloads["profile"],
    )
    rows = list(csv.DictReader(io.StringIO(outputs["defense.csv"])))
    return rows, receipt


def _baseline_columns(team: str) -> list[tuple[str, ...]]:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    defense = pack.input_payloads["profile"]["teams"][team]["defense"]
    columns: list[tuple[str, ...]] = []
    for formation in Defense:
        for play in Play:
            columns.append(
                tuple(defense[formation.value][str(row)][str(play.value)] for row in range(1, 6))
            )
    return columns


def test_1972_profile_defense_has_priority_stop_for_every_play() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    total_injected = 0
    pass_injected = 0
    run_injected = 0
    for team in pack.teams:
        rows, receipt = _team_defense(team)
        for formation in "ABCDEF":
            for play in PLAY_NAMES:
                column = _rows(rows, formation, play)
                assert len(column) == 5
                assert any(_is_stop(token) for token in column), (team, formation, play, column)
        summary = receipt["profile_defense_expression"]["stop_floor"]
        assert summary["cells"] == summary["pass"] + summary["run"] > 0
        total_injected += summary["cells"]
        pass_injected += summary["pass"]
        run_injected += summary["run"]
    assert total_injected > 0
    assert pass_injected > 0
    assert run_injected > 0


def test_1972_formation_e_prevents_long_passes() -> None:
    rows, _receipt = _team_defense("Kansas State")

    for play in ("Boot-leg", "Drop Back"):
        column = _rows(rows, "E", play)
        assert any(_is_stop(token) for token in column), (play, column)
        assert _mean_numeric(column) < 0.0, (play, column)

    short_mean = sum(_mean_numeric(_rows(rows, "E", play)) for play in ("Screen", "Sprint Out")) / 2
    long_e_mean = (
        sum(_mean_numeric(_rows(rows, "E", play)) for play in ("Boot-leg", "Drop Back")) / 2
    )
    long_d_mean = (
        sum(_mean_numeric(_rows(rows, "D", play)) for play in ("Boot-leg", "Drop Back")) / 2
    )
    assert short_mean > 0.0
    assert long_e_mean < long_d_mean


def test_1972_weak_pass_defenses_receive_response_blocks() -> None:
    rows, _receipt = _team_defense("Kansas State")
    kstate_responses = [
        (row["#"], row["Formation"], play, row[play])
        for row in rows
        for play in PASS_PLAYS
        if re.fullmatch(r"\(\d+\)", row[play])
    ]
    assert len(kstate_responses) >= 30
    assert {int(entry[0].split("-")[1]) for entry in kstate_responses} <= {4, 5}
    assert all(4 <= int(entry[3][1:-1]) <= 28 for entry in kstate_responses)
    assert _rows(rows, "E", "Drop Back")[4] == "BLACK"

    kansas, _ = _team_defense("Kansas")
    kansas_responses = [
        (row["#"], row["Formation"], play, row[play])
        for row in kansas
        for play in PASS_PLAYS
        if re.fullmatch(r"\(\d+\)", row[play])
    ]
    assert len(kansas_responses) >= 15
    assert {int(entry[0].split("-")[1]) for entry in kansas_responses} == {4}

    iowa, _ = _team_defense("Iowa State")
    iowa_responses = [
        (row["#"], row["Formation"], play, row[play])
        for row in iowa
        for play in PASS_PLAYS
        if re.fullmatch(r"\(\d+\)", row[play])
    ]
    assert len(iowa_responses) >= 15
    assert {int(entry[0].split("-")[1]) for entry in iowa_responses} == {5}

    for team in ("Nebraska", "Oklahoma"):
        strong_rows, _ = _team_defense(team)
        assert not any(
            re.fullmatch(r"\(\d+\)", row[play]) for row in strong_rows for play in PASS_PLAYS
        )


def test_1972_profile_spread_reduces_column_repetition() -> None:
    baseline_distinct = 0
    baseline_identical = 0
    new_distinct = 0
    new_identical = 0
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    for team in pack.teams:
        baseline = _baseline_columns(team)
        baseline_distinct += len(set(baseline))
        baseline_identical += sum(
            all(token == column[0] for token in column[:3]) for column in baseline
        )
        rows, _receipt = _team_defense(team)
        columns = [
            tuple(_rows(rows, formation, play)) for formation in "ABCDEF" for play in PLAY_NAMES
        ]
        new_distinct += len(set(columns))
        new_identical += sum(all(token == column[0] for token in column[:3]) for column in columns)
        assert len(set(columns)) >= 48
    assert new_distinct > baseline_distinct + 100
    assert new_identical < baseline_identical


def test_profile_defense_expression_defaults_to_noop() -> None:
    from tools.chartgen.pre_pbp_profile import express_profile_defense

    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    defense = pack.input_payloads["profile"]["teams"]["Colorado"]["defense"]
    transformed, summary = express_profile_defense(
        defense,
        season=1972,
        team_name="Colorado",
        policy={},
        cohort={"Colorado": defense},
    )
    assert transformed == defense
    assert summary["stop_floor"]["cells"] == 0
    assert summary["response_cells"] == 0


def test_profile_defense_expression_rejects_invalid_policy_settings() -> None:
    from tools.chartgen.pre_pbp_profile import express_profile_defense

    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    defense = pack.input_payloads["profile"]["teams"]["Colorado"]["defense"]
    with pytest.raises(ValueError, match="play number"):
        express_profile_defense(
            defense,
            season=1972,
            team_name="Colorado",
            policy={"defense_expression": {"formation_play_offsets": {"E": {"x": 1.0}}}},
            cohort={"Colorado": defense},
        )
    with pytest.raises(ValueError, match="defensive stop"):
        express_profile_defense(
            defense,
            season=1972,
            team_name="Colorado",
            policy={
                "defense_expression": {
                    "required_stop_per_play": True,
                    "run_loss_tokens": ["-1"],
                }
            },
            cohort={"Colorado": defense},
        )


def test_profile_defense_provenance_tracks_expression_changes() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    record = pack.teams["Kansas State"]
    outputs, _receipt_text, provenance, _receipt = pre_pbp._profile_team(
        pack,
        "Kansas State",
        record,
        profile=pack.input_payloads["profile"],
    )
    raw_defense = pack.input_payloads["profile"]["teams"]["Kansas State"]["defense"]
    transformed = {
        (row["Formation"], int(row["#"].split("-")[1]), play): row[play]
        for row in csv.DictReader(io.StringIO(outputs["defense.csv"]))
        for play in PLAY_NAMES
    }
    provenance_text = {
        (row["defense"], int(row["roll"]), int(row["column"])): row["original_text"]
        for row in csv.DictReader(io.StringIO(provenance))
        if row["section"] == "defense"
    }

    changed_nonempty = [
        (formation, row, play.value)
        for formation in Defense
        for row in range(1, 6)
        for play in Play
        if raw_defense[formation.value][str(row)][str(play.value)]
        != transformed[formation.value, row, PLAY_NAMES[play.value - 1]]
        and transformed[formation.value, row, PLAY_NAMES[play.value - 1]]
    ]
    unchanged_nonempty = [
        (formation, row, play.value)
        for formation in Defense
        for row in range(1, 6)
        for play in Play
        if raw_defense[formation.value][str(row)][str(play.value)]
        == transformed[formation.value, row, PLAY_NAMES[play.value - 1]]
        and transformed[formation.value, row, PLAY_NAMES[play.value - 1]]
    ]

    assert changed_nonempty
    assert unchanged_nonempty
    assert all(
        provenance_text[formation.value, row, play].endswith("[preserved-1972-defense-expression]")
        for formation, row, play in changed_nonempty
    )
    assert all(
        provenance_text[formation.value, row, play].endswith("[preserved-1972-defense]")
        for formation, row, play in unchanged_nonempty
    )


def test_profile_team_wraps_invalid_reviewed_defense_errors() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    profile = copy.deepcopy(pack.input_payloads["profile"])
    del profile["teams"]["Colorado"]["defense"]["E"]

    with pytest.raises(SourcePackError, match="profile defense is invalid.*colorado"):
        pre_pbp._profile_team(
            pack,
            "Colorado",
            pack.teams["Colorado"],
            profile=profile,
        )


@pytest.mark.parametrize(
    ("label", "mutate", "message"),
    [
        (
            "formation",
            lambda defense: defense.__setitem__("G", copy.deepcopy(defense["A"])),
            "exactly formations",
        ),
        (
            "row",
            lambda defense: defense["A"].__setitem__("10", copy.deepcopy(defense["A"]["1"])),
            "exactly rows",
        ),
        (
            "play",
            lambda defense: defense["A"]["1"].__setitem__("10", "7"),
            "exactly plays",
        ),
    ],
)
def test_profile_defense_expression_rejects_extra_reviewed_keys(
    label: str,
    mutate: Callable[[dict[str, dict[str, dict[str, str]]]], None],
    message: str,
) -> None:
    from tools.chartgen.pre_pbp_profile import express_profile_defense

    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    defense = copy.deepcopy(pack.input_payloads["profile"]["teams"]["Colorado"]["defense"])
    mutate(defense)
    with pytest.raises(ValueError, match=message):
        express_profile_defense(
            defense,
            season=1972,
            team_name="Colorado",
            policy={},
            cohort={"Colorado": defense},
        )


def test_1972_profile_expression_preserves_blank_no_change_cells() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    preserved = 0
    for team in pack.teams:
        raw_defense = pack.input_payloads["profile"]["teams"][team]["defense"]
        rows, _receipt = _team_defense(team)
        for formation in Defense:
            for play in PLAY_NAMES:
                transformed = _rows(rows, formation.value, play)
                for row in range(1, 6):
                    if raw_defense[formation.value][str(row)][
                        str(Play(PLAY_NAMES.index(play) + 1).value)
                    ]:
                        continue
                    token = transformed[row - 1]
                    assert token == "" or re.fullmatch(r"\(\d+\)|BLACK|\(-1\)", token), (
                        team,
                        formation.value,
                        row,
                        play,
                        token,
                    )
                    preserved += token == ""
    assert preserved > 0
    rows, _receipt = _team_defense("Kansas State")
    assert _rows(rows, "E", "Drop Back")[:2] == ["", ""]
