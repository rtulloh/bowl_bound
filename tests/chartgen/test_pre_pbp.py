"""Shared pre-PBP pipeline contracts for reviewed and aggregate seasons."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from bowl_bound.models import SupplementalColumn
from bowl_bound.team_catalog import TeamCatalog
from tools.chartgen.historical_supplemental import SupplementalPolicy, derive_supplemental
from tools.chartgen.pre_pbp import (
    PrePbpSourcePack,
    SourcePackError,
    _record_source_filename,
    audit_pack,
    generate_pack,
    load_source_pack,
)
from tools.chartgen.sparse_special import (
    SparseSpecialEvidence,
    SparseSpecialPolicy,
    SparseSpecialSource,
    build_sparse_special,
)

ROOT = Path(".")
PACK_1972 = Path("tools/chartgen/sources/1972-source-pack.json")
PACK_1984 = Path("tools/chartgen/sources/1984-source-pack.json")


def _synthetic_offense() -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "#",
            "Line Plunge",
            "Counter",
            "End Reverse",
            "Draw",
            "Option",
            "Screen",
            "Sprint Out",
            "Boot-leg",
            "Drop Back",
            "B",
            "QT",
            "Fumble",
            "QR",
        ]
    )
    for index, roll in enumerate(range(10, 40)):
        rushes = [((index * 3 + column) % 9) + 1 for column in range(5)]
        passes = [
            (index + column) % 3 - 1 if (index + column) % 4 else 12 + column for column in range(4)
        ]
        writer.writerow([roll, *rushes, *passes, "42", "-6", "R", "7"])
    return out.getvalue()


def _mutated_pack(tmp_path: Path, source: Path, mutate) -> Path:
    payload = json.loads(source.read_text(encoding="utf-8"))
    mutate(payload)
    target = tmp_path / source.name
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def _generate_1984_cohort(tmp_path: Path) -> tuple[PrePbpSourcePack, Path, dict[str, Any]]:
    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    seasons = tmp_path / "seasons"
    report = generate_pack(
        pack,
        seasons_root=seasons,
        repository_root=ROOT,
        write=True,
    )
    return pack, seasons, report


def test_1972_pack_regenerates_every_pinned_chart_file_byte_for_byte() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    report = generate_pack(pack, seasons_root=ROOT / "seasons", repository_root=ROOT)

    assert report["season"] == 1972
    assert len(report["teams"]) == 8
    seen: set[str] = set()
    for team in report["teams"]:
        for relative, digest in team["pins"].items():
            seen.add(relative)
            assert digest == manifest["generated_sha256"][relative]
    assert len(seen) == 40
    assert report["pack_id"] == pack.pack_id


def test_source_pack_rejects_overlapping_training_and_validation_seeds(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["calibration"]["validation_seeds"][0] = payload["calibration"]["training_seeds"][0]

    path = _mutated_pack(tmp_path, PACK_1972, mutate)
    with pytest.raises(ValueError, match="disjoint"):
        load_source_pack(path, repository_root=ROOT)


def test_source_pack_rejects_an_unapproved_evidence_tier(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        team = next(iter(payload["teams"].values()))
        team["evidence"]["offense"]["tier"] = "manual-guess"

    path = _mutated_pack(tmp_path, PACK_1972, mutate)
    with pytest.raises(ValueError, match="evidence tier"):
        load_source_pack(path, repository_root=ROOT)


@pytest.mark.parametrize("field", ("training_seeds", "validation_seeds"))
def test_source_pack_rejects_duplicate_calibration_seeds(tmp_path: Path, field: str) -> None:
    def mutate(payload: dict) -> None:
        seeds = payload["calibration"][field]
        seeds.append(seeds[0])

    path = _mutated_pack(tmp_path, PACK_1984, mutate)
    with pytest.raises(SourcePackError, match="duplicate"):
        load_source_pack(path, repository_root=ROOT)


def test_source_pack_rejects_colliding_team_slugs(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["teams"]["Colorado!"] = deepcopy(payload["teams"]["Colorado"])

    path = _mutated_pack(tmp_path, PACK_1984, mutate)
    with pytest.raises(SourcePackError, match="slug"):
        load_source_pack(path, repository_root=ROOT)


@pytest.mark.parametrize("escape", ("absolute", "parent"))
def test_source_pack_rejects_input_paths_outside_the_repository_root(
    tmp_path: Path, escape: str
) -> None:
    outside = tmp_path / "outside-profile.json"
    outside.write_text("{}", encoding="utf-8")

    def mutate(payload: dict) -> None:
        payload["inputs"]["profile"] = (
            str(outside) if escape == "absolute" else "../outside-profile.json"
        )

    path = _mutated_pack(tmp_path, PACK_1972, mutate)
    with pytest.raises(SourcePackError, match=r"inputs\.profile.*repository"):
        load_source_pack(path, repository_root=ROOT)


@pytest.mark.parametrize(
    "reference",
    (
        ("evidence", "offense"),
        ("special", "columns", "kickoff_return"),
        ("special", "pat"),
    ),
)
def test_source_pack_rejects_unknown_source_references(
    tmp_path: Path, reference: tuple[str, ...]
) -> None:
    def mutate(payload: dict) -> None:
        entry = payload["teams"]["Colorado"]
        for key in reference:
            entry = entry[key]
        entry["sources"][0] = "undeclared-source-id"

    path = _mutated_pack(tmp_path, PACK_1984, mutate)
    with pytest.raises(ValueError, match="undeclared source reference"):
        load_source_pack(path, repository_root=ROOT)


def test_aggregate_pat_provenance_tracks_actual_evidence_tier(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["teams"]["Colorado"]["special"]["pat"] = None

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    seasons = tmp_path / "seasons"
    generate_pack(pack, seasons_root=seasons, repository_root=ROOT, write=True)

    def pat_tiers(slug: str) -> set[str]:
        rows = csv.DictReader(
            (seasons / f"1984/provenance/{slug}.csv").read_text(encoding="utf-8").splitlines()
        )
        return {
            row["original_text"].rsplit("[", 1)[1].removesuffix("]")
            for row in rows
            if row["section"] == "pat" and row["original_text"]
        }

    assert pat_tiers("colorado") == {"pre-pbp-1984-pat-modeled-era-prior"}
    assert pat_tiers("nebraska") == {"pre-pbp-1984-pat-measured-season-aggregate"}


def test_recovery_range_can_include_roll_39() -> None:
    from tools.chartgen.pre_pbp_aggregate import _build_recovery_range

    assert _build_recovery_range({"recovery": {"probability": 1.0, "last_row": None}}) == range(
        10, 40
    )
    assert _build_recovery_range({"recovery": {"last_row": 39}}) == range(10, 40)


def test_full_recovery_range_round_trips_through_generated_chart_loader(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"]["aggregate_priors"]["recovery"] = {
            "probability": 1.0,
            "last_row": None,
        }

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    seasons = tmp_path / "seasons"
    generate_pack(pack, seasons_root=seasons, repository_root=ROOT, write=True)

    chart, _metadata = TeamCatalog(seasons).load_with_metadata("1984/colorado")

    assert chart.recovery_range == range(10, 40)


@pytest.mark.parametrize(
    "key",
    (
        "aggregate_priors",
        "aggregate_policy",
        "audit",
        "profile_defense_policy",
        "sparse_policy",
        "supplemental_policy",
    ),
)
def test_source_pack_rejects_non_mapping_generation_settings(tmp_path: Path, key: str) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"][key] = []

    path = _mutated_pack(tmp_path, PACK_1984, mutate)
    with pytest.raises(ValueError, match="must be a mapping"):
        load_source_pack(path, repository_root=ROOT)


def test_generate_pack_wraps_invalid_nested_aggregate_settings(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"]["aggregate_priors"]["offense"]["pass_play_scales"] = []

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    with pytest.raises(ValueError, match="aggregate"):
        generate_pack(pack, seasons_root=tmp_path / "seasons", repository_root=ROOT)


def test_pre_pbp_modules_do_not_branch_on_season_numbers() -> None:
    names = (
        ROOT / "tools/chartgen/pre_pbp.py",
        ROOT / "tools/chartgen/pre_pbp_aggregate.py",
        ROOT / "tools/chartgen/pre_pbp_profile.py",
        ROOT / "scripts/pre_pbp_charts.py",
    )
    branch = re.compile(r"if\s+.*season\s*==\s*[0-9]{4}")
    constant = re.compile(r"^\s*SEASON\s*=\s*[0-9]{4}\s*$", re.MULTILINE)
    for path in names:
        text = path.read_text(encoding="utf-8")
        assert branch.search(text) is None, path
        assert constant.search(text) is None, path


def test_supplemental_policy_changes_non_reviewed_output() -> None:
    offense = _synthetic_offense()
    default = derive_supplemental(offense, team="A", season=1984)
    era = derive_supplemental(
        offense,
        team="A",
        season=1984,
        policy=SupplementalPolicy(
            run_tail_count=18,
            pass_tail_count=10,
            policy_text="test-era-policy",
        ),
    )

    assert (
        default.columns[SupplementalColumn.BREAKAWAY] != era.columns[SupplementalColumn.BREAKAWAY]
    )
    assert default.receipt["policy"] != era.receipt["policy"]
    assert era.receipt["policy"] == "test-era-policy"


def test_sparse_special_policy_drives_prior_level_and_baseline_id() -> None:
    policy = SparseSpecialPolicy(baseline_id="bb-1984-test-v1", prior_field_goal_rate=0.51)
    source = SparseSpecialSource(
        1984,
        {"Alpha": SparseSpecialEvidence("Alpha")},
        "bb-1984-test-v1",
        policy=policy,
    )
    _result, report = build_sparse_special(source, "Alpha", seed=1984)
    field_goal = report.columns["field_goal"]

    assert field_goal["shape_prior"] == "bb-1984-test-v1"
    assert abs(field_goal["requested_make_rate"] - 0.51) < 1e-9
    assert report.pat["shape_prior"] == "bb-1984-test-v1"


def test_aggregate_offense_uses_observed_ypa_when_completions_are_missing() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    aggregate = deepcopy(pack.teams["Colorado"]["aggregate"])
    aggregate["offense"].pop("pass_cmp")
    base_priors = deepcopy(dict(pack.aggregate_priors))
    base_priors["offense"]["pass_yards_per_completion"] = 12.5
    alt_priors = deepcopy(base_priors)
    alt_priors["offense"]["pass_yards_per_completion"] = 40.0

    base = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=aggregate,
        priors=base_priors,
        policy=pack.aggregate_policy,
    )
    altered = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=aggregate,
        priors=alt_priors,
        policy=pack.aggregate_policy,
    )

    assert base.offense == altered.offense


def test_aggregate_defense_responds_to_opponent_touchdown_totals() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    base_aggregate = deepcopy(pack.teams["Kansas State"]["aggregate"])
    zero_touchdowns = deepcopy(base_aggregate)
    zero_touchdowns["defense"]["opp_pass_td"] = 0
    zero_touchdowns["defense"]["opp_rush_td"] = 0

    base = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=base_aggregate,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    altered = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=zero_touchdowns,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    base_run_touchdowns = sum(
        token == "(TD)"
        for formation in base.defense.values()
        for row in formation.values()
        for play, token in row.items()
        if play.value <= 5
    )
    altered_run_touchdowns = sum(
        token == "(TD)"
        for formation in altered.defense.values()
        for row in formation.values()
        for play, token in row.items()
        if play.value <= 5
    )

    assert base.defense != altered.defense
    assert base_run_touchdowns > altered_run_touchdowns


def test_aggregate_defense_run_specials_ignore_pass_touchdowns() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    base_aggregate = deepcopy(pack.teams["Kansas State"]["aggregate"])
    zero_pass_touchdowns = deepcopy(base_aggregate)
    zero_pass_touchdowns["defense"]["opp_pass_td"] = 0

    base = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=base_aggregate,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    altered = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=zero_pass_touchdowns,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )

    def run_non_numeric(defense):
        return {
            (formation, play): (row, token)
            for formation, rows in defense.items()
            for row, plays in rows.items()
            for play, token in plays.items()
            if play.value <= 5 and token and not re.fullmatch(r"[+-]?\d+", token)
        }

    assert run_non_numeric(altered.defense) == run_non_numeric(base.defense)
    assert altered.defense != base.defense


def test_aggregate_defense_run_specials_follow_rush_touchdowns() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    base_aggregate = deepcopy(pack.teams["Kansas State"]["aggregate"])
    zero_rush_touchdowns = deepcopy(base_aggregate)
    zero_rush_touchdowns["defense"]["opp_rush_td"] = 0

    base = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=base_aggregate,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    altered = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=zero_rush_touchdowns,
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    base_run_touchdowns = sum(
        token == "(TD)"
        for formation in base.defense.values()
        for row in formation.values()
        for play, token in row.items()
        if play.value <= 5
    )
    altered_run_touchdowns = sum(
        token == "(TD)"
        for formation in altered.defense.values()
        for row in formation.values()
        for play, token in row.items()
        if play.value <= 5
    )

    assert base_run_touchdowns > altered_run_touchdowns


def test_defense_style_separates_pass_run_and_takeaway_strength() -> None:
    from tools.chartgen.pre_pbp_aggregate import derive_defense_style

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    nebraska = derive_defense_style(
        aggregate=pack.teams["Nebraska"]["aggregate"],
        priors=pack.aggregate_priors,
    )
    colorado = derive_defense_style(
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=pack.aggregate_priors,
    )
    oklahoma_state = derive_defense_style(
        aggregate=pack.teams["Oklahoma State"]["aggregate"],
        priors=pack.aggregate_priors,
    )

    assert nebraska.pass_strength > colorado.pass_strength + 0.4
    assert nebraska.run_strength > colorado.run_strength + 0.4
    assert nebraska.takeaway_strength > colorado.takeaway_strength + 0.5
    assert oklahoma_state.takeaway_strength > nebraska.takeaway_strength
    assert nebraska.archetype == "opportunistic"
    assert colorado.archetype == "leaky"
    assert oklahoma_state.archetype == "opportunistic"


@pytest.mark.parametrize(
    ("rate", "token"),
    (
        ("sack_rate", "QT"),
        ("scramble_rate", "QR"),
        ("breakaway_rate", "(B)"),
        ("fumble_rate", "F"),
        ("touchdown_rate", "(TD)"),
    ),
)
def test_defense_rate_priors_drive_special_expression(rate: str, token: str) -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    record = pack.teams["Colorado"]
    baseline = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=record["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    priors = deepcopy(pack.aggregate_priors)
    priors["defense"][rate] = priors["defense"][rate] * 4
    changed = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=record["aggregate"],
        priors=priors,
        policy=pack.aggregate_policy,
    )

    assert changed.defense_expression["counts"].get(token, 0) > baseline.defense_expression[
        "counts"
    ].get(token, 0)


def test_defense_expression_counts_report_total_breakaways() -> None:
    from bowl_bound.models import Defense, Play
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    record = pack.teams["Colorado"]
    tokens = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=record["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    chart_breakaways = sum(
        1
        for formation in Defense
        for row in range(1, 6)
        for play in Play
        if tokens.defense[formation][row][play] == "(B)"
    )

    assert chart_breakaways == 5
    assert tokens.defense_expression["counts"]["(B)"] == chart_breakaways


def test_strong_pass_defense_resembles_pbp_coverage_and_weak_gets_responses() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    strong = build_aggregate_tokens(
        season=pack.season,
        team_name="Nebraska",
        aggregate=pack.teams["Nebraska"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    weak = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )

    def pass_tokens(defense, predicate):
        return [
            (formation, row, play, token)
            for formation, rows in defense.items()
            for row, plays in rows.items()
            for play, token in plays.items()
            if play.value >= 6 and predicate(token)
        ]

    strong_black = pass_tokens(strong.defense, lambda token: token == "BLACK")
    strong_responses = pass_tokens(
        strong.defense, lambda token: bool(re.fullmatch(r"\(\d+\)", token))
    )
    weak_responses = pass_tokens(weak.defense, lambda token: bool(re.fullmatch(r"\(\d+\)", token)))

    def pass_row4_mean(defense):
        values = [
            int(token.strip("()"))
            for formation in defense.values()
            for row, plays in formation.items()
            if row == 4
            for play, token in plays.items()
            if play.value >= 6 and re.fullmatch(r"[+-]?\d+|\(\d+\)", token)
        ]
        return sum(values) / len(values)

    assert len(strong_black) >= 10
    assert len(strong_responses) == 0
    assert len(weak_responses) >= 8
    assert all(row in {4, 5} for _formation, row, _play, _token in weak_responses)
    assert min(int(token[1:-1]) for _f, _r, _p, token in weak_responses) >= 4
    assert pass_row4_mean(strong.defense) < pass_row4_mean(weak.defense) - 1.0


def test_formation_play_offsets_override_pass_family_offset() -> None:
    from bowl_bound.models import Defense, Play
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    priors = deepcopy(pack.aggregate_priors)
    defense = priors["defense"]
    defense["formation_family_offsets"]["E"]["plays"] = {
        "6": 4.0,
        "7": 4.0,
        "8": -4.0,
        "9": -4.0,
    }
    expression = defense["expression"]
    expression["column_spread"] = 0.0
    expression["row_spread"] = 0.0
    expression["row_big_play_spread"] = 0.0
    defense["row_jitter"] = 0.0
    expression["black_base"] = 0
    expression["black_scale"] = 0.0
    expression["interception_scale"] = 0.0
    expression["qt_base"] = 0
    expression["qt_scale"] = 0.0
    expression["qr_base"] = 0
    expression["pass_breakaway_base"] = 0
    expression["pass_breakaway_scale"] = 0.0
    expression["response_tiers"] = []
    policy = deepcopy(pack.aggregate_policy)
    policy["defense_coverage_response"] = False
    policy["defense_required_stop_per_play"] = False

    tokens = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=pack.teams["Kansas State"]["aggregate"],
        priors=priors,
        policy=policy,
    )

    def e_values(play: Play) -> list[int]:
        return [int(tokens.defense[Defense.E][row][play]) for row in range(1, 6)]

    assert max(e_values(Play.EIGHT)) < min(e_values(Play.SIX)) - 4
    assert max(e_values(Play.NINE)) < min(e_values(Play.SEVEN)) - 4


def test_1984_formations_always_have_a_defensive_stop_per_play() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    def is_stop(token: str) -> bool:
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

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    no_floor_policy = deepcopy(pack.aggregate_policy)
    no_floor_policy["defense_required_stop_per_play"] = False
    for team_name, record in pack.teams.items():
        baseline = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=record["aggregate"],
            priors=pack.aggregate_priors,
            policy=no_floor_policy,
        )
        tokens = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=record["aggregate"],
            priors=pack.aggregate_priors,
            policy=pack.aggregate_policy,
        )
        for formation, rows in tokens.defense.items():
            for play in rows[1]:
                assert any(is_stop(rows[row][play]) for row in range(1, 6)), (
                    team_name,
                    formation.value,
                    play.name,
                    [rows[row][play] for row in range(1, 6)],
                )
        unstopped = sum(
            1
            for formation_rows in baseline.defense.values()
            for play in formation_rows[1]
            if not any(is_stop(formation_rows[row][play]) for row in range(1, 6))
        )
        summary = tokens.defense_expression["stop_floor"]
        counts = tokens.defense_expression["counts"]
        baseline_counts = baseline.defense_expression["counts"]
        assert summary["cells"] == summary["pass"] + summary["run"] == unstopped
        assert counts.get("run_loss", 0) == baseline_counts.get("run_loss", 0) + summary["run"]
        assert counts.get("BLACK", 0) == baseline_counts.get("BLACK", 0) + summary["pass"]
        floor_rows = {
            row
            for formation in tokens.defense
            for play in tokens.defense[formation][1]
            for row in range(1, 6)
            if tokens.defense[formation][row][play] != baseline.defense[formation][row][play]
        }
        assert {4, 5} <= floor_rows


def test_kansas_state_e_prevents_long_passes() -> None:
    from bowl_bound.models import Defense, Play
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    def is_stop(token: str) -> bool:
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

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    tokens = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=pack.teams["Kansas State"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    e_rows = tokens.defense[Defense.E]

    for play in (Play.EIGHT, Play.NINE):
        column = [e_rows[row][play] for row in range(1, 6)]
        assert any(is_stop(token) for token in column), (play.name, column)
        numeric = [int(token) for token in column if re.fullmatch(r"[+-]?\d+", token)]
        assert numeric and sum(numeric) / len(numeric) < 0.0

    short_means = []
    for play in (Play.SIX, Play.SEVEN):
        numeric = [
            int(e_rows[row][play])
            for row in range(1, 6)
            if re.fullmatch(r"[+-]?\d+", e_rows[row][play])
        ]
        assert numeric
        short_means.append(sum(numeric) / len(numeric))
    long_means = []
    for play in (Play.EIGHT, Play.NINE):
        numeric = [
            int(e_rows[row][play])
            for row in range(1, 6)
            if re.fullmatch(r"[+-]?\d+", e_rows[row][play])
        ]
        assert numeric
        long_means.append(sum(numeric) / len(numeric))
    assert all(mean_value < short_means[0] - 2.0 for mean_value in long_means)
    assert sum(long_means) / len(long_means) < sum(short_means) / len(short_means) - 2.0


def test_defense_stop_tokens_match_priority_chart_semantics() -> None:
    from tools.chartgen.pre_pbp_aggregate import _is_defensive_stop

    assert _is_defensive_stop("BLACK")
    assert _is_defensive_stop("QT")
    assert _is_defensive_stop("INT 0")
    assert _is_defensive_stop("F")
    assert _is_defensive_stop("F - 7")
    assert _is_defensive_stop("F-2")
    assert _is_defensive_stop("F+0")
    assert _is_defensive_stop("F-DS")
    assert _is_defensive_stop("(-1)")
    assert _is_defensive_stop("[-2]")
    assert not _is_defensive_stop("-1")
    assert not _is_defensive_stop("0")
    assert not _is_defensive_stop("(B)")
    assert not _is_defensive_stop("(8)")
    assert not _is_defensive_stop("QR")


def test_stop_floor_rejects_columns_with_no_available_row() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    priors = deepcopy(pack.aggregate_priors)
    expression = priors["defense"]["expression"]
    expression["response_tiers"] = [
        {
            "max_pass_strength": 5.0,
            "inclusive": True,
            "rows": [1, 2, 3, 4, 5],
            "value_bands": [{"row": row, "floor": 6, "ceiling": 12} for row in range(1, 6)],
        }
    ]

    with pytest.raises(ValueError, match="stop floor"):
        build_aggregate_tokens(
            season=pack.season,
            team_name="Colorado",
            aggregate=pack.teams["Colorado"]["aggregate"],
            priors=priors,
            policy=pack.aggregate_policy,
        )


def test_pass_response_tiers_reserve_full_deep_rows_and_spill_specials() -> None:
    from bowl_bound.models import Play
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    pass_special_types = set(pack.aggregate_policy["defense_pass_special_types"])
    policy = deepcopy(pack.aggregate_policy)
    policy["defense_required_stop_per_play"] = False
    expected_rows = {
        "Colorado": {4, 5},
        "Iowa State": {4},
        "Missouri": {5},
        "Kansas": set(),
        "Nebraska": set(),
    }

    for team_name, expected in expected_rows.items():
        tokens = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=pack.teams[team_name]["aggregate"],
            priors=pack.aggregate_priors,
            policy=policy,
        )
        responses = [
            (formation, row, play, token)
            for formation, rows in tokens.defense.items()
            for row, plays in rows.items()
            for play, token in plays.items()
            if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
        ]
        response_rows = {row for _formation, row, _play, _token in responses}
        response_cells = {(formation, row, play) for formation, row, play, _token in responses}

        assert response_rows == expected
        assert len(responses) == 24 * len(expected)
        assert tokens.defense_expression["counts"].get("(N)", 0) == len(responses)
        for row in expected:
            expected_cells = {
                (formation, row, play)
                for formation in tokens.defense
                for play in Play
                if play.value >= 6
            }
            assert expected_cells <= response_cells

        pass_specials = [
            (formation, row, play, token)
            for formation, rows in tokens.defense.items()
            for row, plays in rows.items()
            for play, token in plays.items()
            if play.value >= 6 and token in pass_special_types
        ]
        if expected == {4, 5}:
            assert all(row == 3 for _formation, row, _play, _token in pass_specials)
        elif expected == {4}:
            assert all(row == 5 for _formation, row, _play, _token in pass_specials)
        elif expected == {5}:
            assert all(row == 4 for _formation, row, _play, _token in pass_specials)


def test_pass_response_values_follow_row_bands_columns_and_completion_scale() -> None:
    from bowl_bound.models import Play
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    colorado = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    values: dict[tuple[str, int, int], int] = {
        (formation.value, row, play.value): int(token[1:-1])
        for formation, rows in colorado.defense.items()
        for row, plays in rows.items()
        for play, token in plays.items()
        if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
    }
    row4 = [value for (_formation, row, _play), value in values.items() if row == 4]
    row5 = [value for (_formation, row, _play), value in values.items() if row == 5]

    assert 4 <= min(row4)
    assert max(row4) <= 13
    assert 15 <= min(row5)
    assert max(row5) <= 23
    assert min(row5) > max(row4)
    assert len(set(row4)) >= 3
    assert len(set(row5)) >= 3
    for formation in colorado.defense:
        for play in Play:
            if play.value < 6:
                continue
            assert (
                values[(formation.value, 5, play.value)] - values[(formation.value, 4, play.value)]
                >= 7
            )

    def column_mean(row: int, play: Play) -> float:
        selected = [
            value
            for (_formation, value_row, value_play), value in values.items()
            if value_row == row and value_play == play.value
        ]
        return sum(selected) / len(selected)

    assert column_mean(4, Play.SIX) < column_mean(4, Play.NINE) - 1.0
    assert column_mean(5, Play.SIX) < column_mean(5, Play.NINE) - 1.0

    knobs = deepcopy(pack.aggregate_priors)
    expression = knobs["defense"]["expression"]
    expression["response_tiers"][0]["value_bands"] = [
        {"row": 4, "floor": 20, "ceiling": 20},
        {"row": 5, "floor": 26, "ceiling": 26},
    ]
    expression["response_column_offsets"] = [
        {"play": play.value, "offset": 0.0} for play in Play if play.value >= 6
    ]
    expression["response_completion_yards_scale"] = 0.0
    expression["response_jitter"] = 0.0
    fixed = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=knobs,
        policy=pack.aggregate_policy,
    )
    fixed_values = [
        (row, int(token[1:-1]))
        for formation in fixed.defense.values()
        for row, plays in formation.items()
        for play, token in plays.items()
        if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
    ]
    assert all(value == 20 for row, value in fixed_values if row == 4)
    assert all(value == 26 for row, value in fixed_values if row == 5)

    scaled = deepcopy(pack.aggregate_priors)
    expression = scaled["defense"]["expression"]
    expression["response_completion_yards_reference"] = 7.0
    expression["response_column_offsets"] = [
        {"play": play.value, "offset": 0.0} for play in Play if play.value >= 6
    ]
    expression["response_jitter"] = 0.0
    inflated = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=scaled,
        policy=pack.aggregate_policy,
    )
    inflated_row4 = [
        int(token[1:-1])
        for formation in inflated.defense.values()
        for row, plays in formation.items()
        if row == 4
        for play, token in plays.items()
        if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
    ]
    inflated_row5 = [
        int(token[1:-1])
        for formation in inflated.defense.values()
        for row, plays in formation.items()
        if row == 5
        for play, token in plays.items()
        if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
    ]
    assert min(inflated_row4) > max(row4)
    assert all(value == expression["response_ceiling"] for value in inflated_row5)


def test_pass_response_tier_boundary_respects_inclusive_flag() -> None:
    from tools.chartgen.pre_pbp_aggregate import (
        build_aggregate_tokens,
        derive_defense_style,
    )

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    style = derive_defense_style(
        aggregate=pack.teams["Iowa State"]["aggregate"],
        priors=pack.aggregate_priors,
    )
    priors = deepcopy(pack.aggregate_priors)
    priors["defense"]["expression"]["response_tiers"] = [
        {
            "max_pass_strength": style.pass_strength,
            "inclusive": True,
            "rows": [5],
            "value_bands": [{"row": 5, "floor": 6, "ceiling": 12}],
        }
    ]
    inclusive = build_aggregate_tokens(
        season=pack.season,
        team_name="Iowa State",
        aggregate=pack.teams["Iowa State"]["aggregate"],
        priors=priors,
        policy=pack.aggregate_policy,
    )
    inclusive_rows = {
        row
        for formation in inclusive.defense.values()
        for row, plays in formation.items()
        for play, token in plays.items()
        if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
    }

    assert inclusive_rows == {5}
    assert inclusive.defense_expression["counts"]["(N)"] == 24

    priors["defense"]["expression"]["response_tiers"][0]["inclusive"] = False
    exclusive = build_aggregate_tokens(
        season=pack.season,
        team_name="Iowa State",
        aggregate=pack.teams["Iowa State"]["aggregate"],
        priors=priors,
        policy=pack.aggregate_policy,
    )
    assert exclusive.defense_expression["counts"].get("(N)", 0) == 0


def test_pass_response_bands_depend_on_selected_row_set() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)

    def response_values(team_name: str) -> list[tuple[int, int]]:
        tokens = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=pack.teams[team_name]["aggregate"],
            priors=pack.aggregate_priors,
            policy=pack.aggregate_policy,
        )
        return [
            (row, int(token[1:-1]))
            for formation in tokens.defense.values()
            for row, plays in formation.items()
            for play, token in plays.items()
            if play.value >= 6 and re.fullmatch(r"\(\d+\)", token)
        ]

    iowa = response_values("Iowa State")
    missouri = response_values("Missouri")
    colorado = response_values("Colorado")
    colorado_row4 = [value for row, value in colorado if row == 4]
    colorado_row5 = [value for row, value in colorado if row == 5]

    assert max(value for _row, value in iowa) <= 13
    assert max(value for _row, value in missouri) <= 13
    assert min(colorado_row5) >= 15
    assert max(value for _row, value in missouri) < min(colorado_row5)
    assert min(colorado_row5) > max(colorado_row4)


def test_strong_run_defense_gets_stuffs_while_weak_run_defense_leaks_big_plays() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    policy = deepcopy(pack.aggregate_policy)
    policy["defense_required_stop_per_play"] = False
    strong = build_aggregate_tokens(
        season=pack.season,
        team_name="Nebraska",
        aggregate=pack.teams["Nebraska"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=policy,
    )
    weak = build_aggregate_tokens(
        season=pack.season,
        team_name="Kansas State",
        aggregate=pack.teams["Kansas State"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=policy,
    )

    def run_tokens(defense, predicate):
        return [
            (formation, row, play, token)
            for formation, rows in defense.items()
            for row, plays in rows.items()
            for play, token in plays.items()
            if play.value <= 5 and predicate(token)
        ]

    strong_losses = run_tokens(strong.defense, lambda token: bool(re.fullmatch(r"\(-\d+\)", token)))
    weak_losses = run_tokens(weak.defense, lambda token: bool(re.fullmatch(r"\(-\d+\)", token)))
    strong_big_plays = run_tokens(strong.defense, lambda token: token in {"(B)", "(TD)"})
    weak_big_plays = run_tokens(weak.defense, lambda token: token in {"(B)", "(TD)"})

    def run_row5_mean(defense):
        values = [
            int(token)
            for formation in defense.values()
            for row, plays in formation.items()
            if row == 5
            for play, token in plays.items()
            if play.value <= 5 and re.fullmatch(r"[+-]?\d+", token)
        ]
        return sum(values) / len(values)

    assert len(strong_losses) >= 2
    assert len(weak_losses) == 0
    assert len(weak_big_plays) > len(strong_big_plays)
    assert run_row5_mean(strong.defense) < run_row5_mean(weak.defense) - 1.0


def test_defense_spread_gives_strong_and_weak_teams_opposite_cells() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    strong = build_aggregate_tokens(
        season=pack.season,
        team_name="Nebraska",
        aggregate=pack.teams["Nebraska"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )
    weak = build_aggregate_tokens(
        season=pack.season,
        team_name="Colorado",
        aggregate=pack.teams["Colorado"]["aggregate"],
        priors=pack.aggregate_priors,
        policy=pack.aggregate_policy,
    )

    def numeric_values(defense):
        return [
            int(token)
            for formation in defense.values()
            for plays in formation.values()
            for token in plays.values()
            if re.fullmatch(r"[+-]?\d+", token)
        ]

    strong_values = numeric_values(strong.defense)
    weak_values = numeric_values(weak.defense)
    assert sum(1 for value in strong_values if value > 0) >= 10
    assert sum(1 for value in weak_values if value < 0) >= 10
    assert sum(strong_values) / len(strong_values) < sum(weak_values) / len(weak_values) - 2.0


def test_defense_spread_avoids_repeated_columns_and_rows() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    for team_name in ("Nebraska", "Colorado"):
        tokens = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=pack.teams[team_name]["aggregate"],
            priors=pack.aggregate_priors,
            policy=pack.aggregate_policy,
        )
        patterns: dict[tuple[int, ...], int] = {}
        column_means: set[float] = set()
        for formation in tokens.defense.values():
            plays = sorted(formation[1])
            for play in plays:
                rows = [formation[row][play] for row in range(1, 6)]
                ordinary = tuple(
                    int(token) for token in rows[:3] if re.fullmatch(r"[+-]?\d+", token)
                )
                if len(ordinary) >= 2:
                    column_means.add(round(sum(ordinary) / len(ordinary), 1))
                    patterns[ordinary] = patterns.get(ordinary, 0) + 1
        assert len(column_means) >= 15, (team_name, len(column_means))
        assert max(patterns.values()) <= 8, (
            team_name,
            sorted(patterns.items(), key=lambda item: -item[1])[:3],
        )


def test_defense_spread_preserves_team_mean_strength() -> None:
    from tools.chartgen.pre_pbp_aggregate import build_aggregate_tokens

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    unspread_priors = deepcopy(pack.aggregate_priors)
    expression = unspread_priors["defense"]["expression"]
    expression["column_spread"] = 0.0
    expression["row_spread"] = 0.0
    expression["row_big_play_spread"] = 0.0

    def chart_mean(defense):
        values = []
        for formation in defense.values():
            for plays in formation.values():
                for token in plays.values():
                    if token == "":
                        values.append(0)
                    elif re.fullmatch(r"[+-]?\d+", token):
                        values.append(int(token))
        return sum(values) / len(values)

    for team_name in ("Nebraska", "Colorado"):
        spread = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=pack.teams[team_name]["aggregate"],
            priors=pack.aggregate_priors,
            policy=pack.aggregate_policy,
        )
        unspread = build_aggregate_tokens(
            season=pack.season,
            team_name=team_name,
            aggregate=pack.teams[team_name]["aggregate"],
            priors=unspread_priors,
            policy=pack.aggregate_policy,
        )
        assert abs(chart_mean(spread.defense) - chart_mean(unspread.defense)) <= 0.75, team_name


def test_1984_cohort_records_defense_archetypes_and_varied_parentheses(tmp_path: Path) -> None:
    _pack, seasons, report = _generate_1984_cohort(tmp_path)
    styles = {team["slug"]: team["receipt"]["defense_style"] for team in report["teams"]}

    assert len({style["archetype"] for style in styles.values()}) >= 4
    parens_by_slug: dict[str, list[str]] = {}
    for slug in styles:
        rows = list(
            csv.DictReader((seasons / "1984" / slug / "defense.csv").open(encoding="utf-8"))
        )
        parens_by_slug[slug] = [
            token
            for row in rows
            for key, token in row.items()
            if key not in {"#", "Formation", "Sub"} and re.fullmatch(r"\(-?\d+\)", token)
        ]

    assert any(
        any(not token.startswith("(-") for token in tokens) for tokens in parens_by_slug.values()
    )
    assert any(
        any(token.startswith("(-") for token in tokens) for tokens in parens_by_slug.values()
    )
    assert styles["nebraska"]["archetype"] == "opportunistic"
    assert styles["colorado"]["archetype"] == "leaky"


def test_compare_standings_applies_mae_once_to_cohort_mean() -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, compare_standings

    scoring = {
        "Alpha": {
            "conf_wins": 2,
            "conf_losses": 0,
            "points_for_pg": 30.0,
            "points_against_pg": 30.0,
        },
        "Beta": {
            "conf_wins": 1,
            "conf_losses": 1,
            "points_for_pg": 20.0,
            "points_against_pg": 20.0,
        },
        "Gamma": {
            "conf_wins": 0,
            "conf_losses": 2,
            "points_for_pg": 10.0,
            "points_against_pg": 10.0,
        },
    }
    standings = {
        "1984/alpha": {
            "wins": 1,
            "losses": 0,
            "ties": 0,
            "points_for": 25,
            "points_against": 25,
        },
        "1984/beta": {
            "wins": 1,
            "losses": 0,
            "ties": 0,
            "points_for": 20,
            "points_against": 20,
        },
        "1984/gamma": {
            "wins": 0,
            "losses": 1,
            "ties": 0,
            "points_for": 15,
            "points_against": 15,
        },
    }

    report = compare_standings(
        standings,
        scoring,
        season=1984,
        games_per_team=1,
        seasons=1,
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, 6.0, 6.0),
    )

    assert report["passed"], report["failures"]
    assert report["mae"] == pytest.approx({"points_for_pg": 10 / 3, "points_against_pg": 10 / 3})

    strict = compare_standings(
        standings,
        scoring,
        season=1984,
        games_per_team=1,
        seasons=1,
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, 3.0, 3.0),
    )
    assert not strict["passed"]
    assert len(strict["failures"]) == 2
    assert all("MAE" in failure for failure in strict["failures"])


@pytest.mark.parametrize(
    "values",
    (
        (float("nan"), -1.0, -1.0, 5.0, 5.0),
        (-1.0, float("inf"), -1.0, 5.0, 5.0),
        (-1.0, -1.0, -1.0, float("nan"), 5.0),
        (-1.0, -1.0, -1.0, -1.0, 5.0),
        ("0.7", -1.0, -1.0, 5.0, 5.0),
    ),
)
def test_calibration_thresholds_reject_invalid_values(values: tuple[object, ...]) -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds

    with pytest.raises(ValueError, match="calibration threshold"):
        CalibrationThresholds(*values)


def test_compare_standings_rejects_nonfinite_target() -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, compare_standings

    scoring = {
        "Alpha": {
            "conf_wins": 1,
            "conf_losses": 0,
            "points_for_pg": float("nan"),
            "points_against_pg": 20.0,
        },
        "Beta": {
            "conf_wins": 0,
            "conf_losses": 1,
            "points_for_pg": 10.0,
            "points_against_pg": 10.0,
        },
    }
    standings = {
        "1984/alpha": {
            "wins": 1,
            "losses": 0,
            "ties": 0,
            "points_for": 20,
            "points_against": 20,
        },
        "1984/beta": {
            "wins": 0,
            "losses": 1,
            "ties": 0,
            "points_for": 10,
            "points_against": 10,
        },
    }

    with pytest.raises(ValueError, match="calibration target"):
        compare_standings(
            standings,
            scoring,
            season=1984,
            games_per_team=1,
            seasons=1,
            thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, 1_000.0, 1_000.0),
        )


def test_compare_standings_rejects_missing_mae_target() -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, compare_standings

    scoring = {
        "Alpha": {
            "conf_wins": 1,
            "conf_losses": 0,
            "points_against_pg": 20.0,
        },
        "Beta": {
            "conf_wins": 0,
            "conf_losses": 1,
            "points_for_pg": 10.0,
            "points_against_pg": 10.0,
        },
    }
    standings = {
        "1984/alpha": {
            "wins": 1,
            "losses": 0,
            "ties": 0,
            "points_for": 20,
            "points_against": 20,
        },
        "1984/beta": {
            "wins": 0,
            "losses": 1,
            "ties": 0,
            "points_for": 10,
            "points_against": 10,
        },
    }

    with pytest.raises(ValueError, match="calibration target"):
        compare_standings(
            standings,
            scoring,
            season=1984,
            games_per_team=1,
            seasons=1,
            thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, 1_000.0, 1_000.0),
        )


def test_compare_standings_fails_when_strength_correlations_are_unavailable() -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, compare_standings

    report = compare_standings(
        {
            "1984/alpha": {
                "wins": 1,
                "losses": 1,
                "ties": 0,
                "points_for": 40,
                "points_against": 40,
            }
        },
        {
            "Alpha": {
                "conf_wins": 1,
                "conf_losses": 1,
                "points_for_pg": 20.0,
                "points_against_pg": 20.0,
            }
        },
        season=1984,
        games_per_team=2,
        seasons=1,
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, None, None),
    )

    assert not report["passed"]
    assert report["correlations"] == {}
    assert any("unavailable" in failure for failure in report["failures"])


def test_1984_source_pack_is_public_safe_and_declares_calibration() -> None:
    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    expected = {
        "Colorado",
        "Iowa State",
        "Kansas",
        "Kansas State",
        "Missouri",
        "Nebraska",
        "Oklahoma",
        "Oklahoma State",
    }

    assert pack.season == 1984
    assert pack.conference == "Big Eight"
    assert set(pack.teams) == expected
    assert pack.missingness
    assert pack.calibration["training_seeds"]
    assert pack.calibration["validation_seeds"]
    assert set(pack.calibration["training_seeds"]).isdisjoint(pack.calibration["validation_seeds"])
    for source in pack.sources:
        assert source["capture_date"]
        assert len(source["sha256"]) == 64
        assert source["raw_published"] is False
        assert source["url"].startswith("https://")
    for team in pack.teams.values():
        for section in ("offense", "defense", "supplemental", "special_teams", "pat"):
            assert team["evidence"][section]["tier"] in {
                "reviewed-profile",
                "public-team-aggregate",
                "derived",
                "named-prior",
            }


def test_source_pack_rules_range_matches_declared_kickoff_profile() -> None:
    from bowl_bound.special_teams import free_kick_touchback_spot, kickoff_spot

    for path in (PACK_1972, PACK_1984):
        pack = load_source_pack(path, repository_root=ROOT)
        start_text, end_text = pack.rules_profile["season_range"].split("-", 1)
        start, end = int(start_text), int(end_text)
        assert kickoff_spot(start) == kickoff_spot(end) == 40
        assert free_kick_touchback_spot(start) == free_kick_touchback_spot(end) == 20


def test_1984_missingness_discloses_modeled_special_teams_and_extraction_policies() -> None:
    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    notes = [str(note).lower() for note in pack.missingness]

    assert any("owner" in note and "not measured" in note for note in notes)
    assert any("kickoff" in note and "prior" in note for note in notes)
    assert any("field-goal" in note and "block" in note for note in notes)
    assert any("blank" in note for note in notes)
    assert any("comment" in note for note in notes)
    assert any("tfoot" in note for note in notes)


def test_1984_special_teams_provenance_distinguishes_measured_and_modeled_cells(
    tmp_path: Path,
) -> None:
    _pack, seasons, _report = _generate_1984_cohort(tmp_path)
    rows = list(
        csv.DictReader(
            (seasons / "1984/provenance/colorado.csv").read_text(encoding="utf-8").splitlines()
        )
    )
    special = [row for row in rows if row["section"] == "special_teams"]
    kickoff = [row["original_text"] for row in special if row["column"] == "kickoff"]
    punt = [row["original_text"] for row in special if row["column"] == "punt"]
    field_goal = [row["original_text"] for row in special if row["column"] == "field_goal"]

    def tier(text: str) -> str:
        return text.rsplit("[", 1)[1].removesuffix("]")

    def numeric(text: str) -> bool:
        token = text.rsplit(" [", 1)[0]
        return token.lstrip("+-").strip("*").lstrip("-").isdigit()

    for text in kickoff:
        expected = (
            "pre-pbp-1984-special-teams-modeled-era-prior"
            if numeric(text)
            else "pre-pbp-1984-special-teams-owner-baseline"
        )
        assert tier(text) == expected, text
    for text in punt + field_goal:
        expected = (
            "pre-pbp-1984-special-teams-measured-season-aggregate"
            if numeric(text)
            else "pre-pbp-1984-special-teams-owner-baseline"
        )
        assert tier(text) == expected, text


def test_1984_charts_load_in_catalog_and_pass_generic_audit(tmp_path: Path) -> None:
    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    report = audit_pack(pack, seasons_root=seasons, repository_root=ROOT)
    catalog = TeamCatalog(seasons)

    assert report["passed"], report["failures"]
    assert report["season"] == 1984
    assert len(report["teams"]) == 8
    for name, record in pack.teams.items():
        chart = catalog.load(f"1984/{record['slug']}")
        assert chart.name == name
        assert chart.season == 1984


def test_1984_generation_matches_written_files_and_release_manifest(
    tmp_path: Path,
) -> None:
    pack, seasons, first = _generate_1984_cohort(tmp_path)
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    second = generate_pack(pack, seasons_root=seasons, repository_root=ROOT)

    assert first["teams"] == second["teams"]
    assert pack.publication["approved_for_release"] is True
    for team in first["teams"]:
        for relative, digest in team["pins"].items():
            assert manifest["generated_sha256"][relative] == digest
            assert relative in manifest["runtime"]
            written = seasons / relative.removeprefix("seasons/")
            assert written.is_file(), written
            assert digest == hashlib.sha256(written.read_bytes()).hexdigest()
    assert "seasons/1984/generation-manifest.json" not in manifest["runtime"]


@pytest.mark.parametrize("approval", (False, "missing", None, "true", 1))
def test_release_manifest_update_requires_explicit_approval(
    tmp_path: Path, approval: object
) -> None:
    def mutate(payload: dict) -> None:
        if approval == "missing":
            payload["publication"].pop("approved_for_release", None)
        else:
            payload["publication"]["approved_for_release"] = approval

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    manifest_path = tmp_path / "release" / "manifest.json"
    manifest_path.parent.mkdir(parents=True)
    original = {"generated_sha256": {}, "runtime": []}
    manifest_path.write_text(json.dumps(original), encoding="utf-8")

    with pytest.raises(SourcePackError, match="approved"):
        generate_pack(
            pack,
            seasons_root=tmp_path / "seasons",
            repository_root=tmp_path,
            write=True,
            update_manifest=True,
        )

    assert not (tmp_path / "seasons").exists()
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == original


def test_release_manifest_update_rejects_seasons_root_outside_manifest_repository(
    tmp_path: Path,
) -> None:
    def mutate(payload: dict) -> None:
        payload["publication"]["approved_for_release"] = True

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    manifest_path = tmp_path / "release" / "manifest.json"
    manifest_path.parent.mkdir(parents=True)
    original = {"generated_sha256": {}, "runtime": []}
    manifest_path.write_text(json.dumps(original), encoding="utf-8")
    external_seasons = tmp_path / "external-seasons"

    with pytest.raises(SourcePackError, match="seasons root"):
        generate_pack(
            pack,
            seasons_root=external_seasons,
            repository_root=tmp_path,
            write=True,
            update_manifest=True,
        )

    assert not external_seasons.exists()
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == original


def test_1972_pack_declares_release_approval() -> None:
    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    assert pack.publication["approved_for_release"] is True


def test_1984_pack_declares_release_approval() -> None:
    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    assert pack.publication["approved_for_release"] is True


def test_generate_pack_honors_sparse_source_override_for_aggregate_teams(tmp_path: Path) -> None:
    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    override = SparseSpecialSource(1984, {}, baseline_id="bb-1984-override-test-v1")

    default = generate_pack(pack, seasons_root=tmp_path / "seasons", repository_root=ROOT)
    overridden = generate_pack(
        pack,
        seasons_root=tmp_path / "seasons",
        repository_root=ROOT,
        source=override,
    )

    assert overridden["teams"] != default["teams"]


def test_sparse_policy_without_baseline_id_inherits_pack_baseline(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"]["sparse_policy"].pop("baseline_id")

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    report = generate_pack(pack, seasons_root=tmp_path / "seasons", repository_root=ROOT)

    kickoff = report["teams"][0]["receipt"]["sparse_special"]["kickoff"]
    assert kickoff["shape_prior"] == pack.generation["sparse_baseline_id"]


def test_sparse_policy_baseline_id_can_supply_missing_pack_baseline(tmp_path: Path) -> None:
    custom = "bb-1984-custom-prior-v1"

    def mutate(payload: dict) -> None:
        payload["generation"].pop("sparse_baseline_id")
        payload["generation"]["sparse_policy"]["baseline_id"] = custom

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    report = generate_pack(pack, seasons_root=tmp_path / "seasons", repository_root=ROOT)

    kickoff = report["teams"][0]["receipt"]["sparse_special"]["kickoff"]
    assert kickoff["shape_prior"] == custom


def test_sparse_policy_explicit_baseline_mismatch_is_rejected(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"]["sparse_policy"]["baseline_id"] = "bb-1984-other-v1"

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)
    with pytest.raises(ValueError, match="baseline id differs"):
        generate_pack(pack, seasons_root=tmp_path / "seasons", repository_root=ROOT)


def test_source_filename_prefers_team_metadata_then_record(tmp_path: Path) -> None:
    def mutate(payload: dict) -> None:
        payload["generation"]["source_filename"] = "pack-default.json"
        payload["teams"]["Colorado"]["metadata"]["source_filename"] = "colorado-team.json"
        payload["teams"]["Kansas"].pop("metadata")
        payload["teams"]["Kansas"]["source_filename"] = "kansas-record.json"

    pack = load_source_pack(_mutated_pack(tmp_path, PACK_1984, mutate), repository_root=ROOT)

    assert _record_source_filename(pack, pack.teams["Colorado"]) == "colorado-team.json"
    assert _record_source_filename(pack, pack.teams["Kansas"]) == "kansas-record.json"


def test_generic_audit_detects_a_cloned_team_chart(tmp_path: Path) -> None:
    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    donor = seasons / "1984" / "nebraska"
    target = seasons / "1984" / "colorado"
    for name in ("offense.csv", "defense.csv", "special.csv"):
        (target / name).write_bytes((donor / name).read_bytes())
    (seasons / "1984" / "provenance" / "colorado.csv").write_bytes(
        (seasons / "1984" / "provenance" / "nebraska.csv").read_bytes()
    )

    report = audit_pack(pack, seasons_root=seasons, repository_root=ROOT)
    assert not report["passed"]
    assert any(
        "distinct" in failure.lower() or "duplicate" in failure.lower()
        for failure in report["failures"]
    )


@pytest.mark.parametrize("field", ("source_sha256", "source_filename"))
def test_generic_audit_detects_pack_provenance_identity_drift(tmp_path: Path, field: str) -> None:
    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    teams = {
        name: {
            **record,
            "metadata": (
                dict(record["metadata"])
                if isinstance(record.get("metadata"), dict)
                else record.get("metadata")
            ),
        }
        for name, record in pack.teams.items()
    }
    if field == "source_sha256":
        teams["Colorado"]["metadata"][field] = "0" * 64
    else:
        teams["Colorado"]["metadata"][field] = "changed-source.json"

    report = audit_pack(
        replace(pack, teams=teams),
        seasons_root=seasons,
        repository_root=ROOT,
    )

    assert not report["passed"]
    assert any("provenance" in failure.lower() for failure in report["failures"])


def test_1984_calibration_runs_training_and_unused_validation_seeds(tmp_path: Path) -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, calibrate_pack

    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    report = calibrate_pack(
        pack,
        seasons_root=seasons,
        output_root=tmp_path / "calibration",
        games_per_team=2,
        training_seeds=(41001,),
        validation_seeds=(41002,),
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, None, None),
        repository_root=ROOT,
    )

    assert report["panels"]["training"]["seeds"] == [41001]
    assert report["panels"]["validation"]["seeds"] == [41002]
    assert set(report["panels"]["training"]["seeds"]).isdisjoint(
        report["panels"]["validation"]["seeds"]
    )
    assert report["panels"]["training"]["games"] == 8
    assert report["panels"]["validation"]["games"] == 8
    assert len(list(tmp_path.rglob("*.json.gz"))) == 16
    assert report["source_identity"]["sha256"]
    assert report["declared"]["training_seeds"] == [41001]
    assert report["declared"]["validation_seeds"] == [41002]
    assert report["declared"]["targets"]["win_pct"].startswith("published Big Eight")
    assert report["declared"]["thresholds"]["min_win_pct_spearman"] == -1.0
    assert report["declared"]["rules_profile"]["kickoff_spot"] == "own-40"
    assert report["missingness"] == list(pack.missingness)


def test_calibration_identity_binds_pack_inputs_catalog_and_code(tmp_path: Path) -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, _input_identity, calibrate_pack

    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    thresholds = CalibrationThresholds(-1.0, -1.0, -1.0, None, None)
    report = calibrate_pack(
        pack,
        seasons_root=seasons,
        output_root=tmp_path / "calibration",
        games_per_team=2,
        training_seeds=(41001,),
        validation_seeds=(41002,),
        thresholds=thresholds,
        repository_root=ROOT,
    )
    identity = report["source_identity"]
    assert (
        identity["catalog_sha256"]
        == audit_pack(pack, seasons_root=seasons, repository_root=ROOT)["catalog_sha256"]
    )
    assert identity["inputs"] == {}
    assert (
        identity["code"]["tools/chartgen/pre_pbp.py"]
        == hashlib.sha256((ROOT / "tools/chartgen/pre_pbp.py").read_bytes()).hexdigest()
    )
    assert (
        identity["code"]["tools/chartgen/generate.py"]
        == hashlib.sha256((ROOT / "tools/chartgen/generate.py").read_bytes()).hexdigest()
    )

    pack_1972 = load_source_pack(PACK_1972, repository_root=ROOT)
    inputs = _input_identity(pack_1972)
    assert set(inputs) == {"profile", "scoring", "special"}
    assert all(len(entry["sha256"]) == 64 for entry in inputs.values())
    replaced = replace(
        pack_1972,
        inputs={**pack_1972.inputs, "scoring": "tools/chartgen/sources/1972-profile.json"},
    )
    assert _input_identity(replaced)["scoring"]["sha256"] != inputs["scoring"]["sha256"]

    defense = seasons / "1984/colorado/defense.csv"
    defense.write_text(
        defense.read_text(encoding="utf-8").replace(
            "A-1,A,1,2,1,2,3,1,4,5,1,1", "A-1,A,1,3,1,2,3,1,4,5,1,1", 1
        ),
        encoding="utf-8",
    )
    second = calibrate_pack(
        pack,
        seasons_root=seasons,
        output_root=tmp_path / "calibration-2",
        games_per_team=2,
        training_seeds=(41001,),
        validation_seeds=(41002,),
        thresholds=thresholds,
        repository_root=ROOT,
    )
    assert second["source_identity"]["sha256"] == identity["sha256"]
    assert second["source_identity"]["catalog_sha256"] != identity["catalog_sha256"]


def test_catalog_digest_includes_team_metadata(tmp_path: Path) -> None:
    from tools.chartgen.pre_pbp import _catalog_sha256

    _pack, seasons, _report = _generate_1984_cohort(tmp_path)
    season_dir = seasons / "1984"
    before = _catalog_sha256(season_dir, {"colorado"})
    team_yaml = season_dir / "colorado/team.yaml"
    team_yaml.write_text(
        team_yaml.read_text(encoding="utf-8").replace(
            "power_rating: 200.0", "power_rating: 200.5", 1
        ),
        encoding="utf-8",
    )

    assert _catalog_sha256(season_dir, {"colorado"}) != before


@pytest.mark.parametrize("panel", ("training", "validation"))
def test_calibration_rejects_duplicate_seed_overrides(tmp_path: Path, panel: str) -> None:
    from tools.chartgen.pre_pbp import calibrate_pack

    pack = load_source_pack(PACK_1984, repository_root=ROOT)
    overrides = {"training_seeds": (41001,), "validation_seeds": (41002,)}
    overrides[f"{panel}_seeds"] = (41003, 41003)
    with pytest.raises(SourcePackError, match="duplicate"):
        calibrate_pack(
            pack,
            seasons_root=tmp_path,
            output_root=tmp_path / "calibration",
            training_seeds=overrides["training_seeds"],
            validation_seeds=overrides["validation_seeds"],
            repository_root=ROOT,
        )


def test_audit_and_calibration_ignore_unrelated_local_teams(tmp_path: Path) -> None:
    from tools.chartgen.pre_pbp import CalibrationThresholds, calibrate_pack

    pack, seasons, _report = _generate_1984_cohort(tmp_path)
    baseline = audit_pack(pack, seasons_root=seasons, repository_root=ROOT)
    assert baseline["passed"], baseline["failures"]
    extra = seasons / "1984" / "extra"
    shutil.copytree(seasons / "1984" / "colorado", extra)
    team_yaml = (extra / "team.yaml").read_text(encoding="utf-8")
    (extra / "team.yaml").write_text(
        team_yaml.replace("team_name: Colorado", "team_name: Extra Team", 1),
        encoding="utf-8",
    )
    shutil.copy2(
        seasons / "1984" / "provenance" / "colorado.csv",
        seasons / "1984" / "provenance" / "extra.csv",
    )

    scoped = audit_pack(pack, seasons_root=seasons, repository_root=ROOT)
    assert scoped["passed"], scoped["failures"]
    assert scoped["catalog_sha256"] == baseline["catalog_sha256"]

    report = calibrate_pack(
        pack,
        seasons_root=seasons,
        output_root=tmp_path / "calibration",
        games_per_team=2,
        training_seeds=(42001,),
        validation_seeds=(42002,),
        thresholds=CalibrationThresholds(-1.0, -1.0, -1.0, None, None),
        repository_root=ROOT,
    )
    assert report["panels"]["training"]["games"] == 8
    assert report["panels"]["validation"]["games"] == 8


def test_cli_partial_calibration_threshold_override_preserves_pack_thresholds() -> None:
    from scripts.pre_pbp_charts import _build_parser, _thresholds

    pack = load_source_pack(PACK_1972, repository_root=ROOT)
    pack = replace(
        pack,
        calibration={
            **pack.calibration,
            "thresholds": {
                "min_win_pct_spearman": 0.6,
                "min_points_for_spearman": 0.85,
                "min_points_against_spearman": 0.9,
                "max_points_for_mae": 4.0,
                "max_points_against_mae": 5.0,
            },
        },
    )
    args = _build_parser().parse_args(
        ["calibrate", "--pack", str(PACK_1972), "--min-win-pct-spearman", "0.75"]
    )

    thresholds = _thresholds(args, pack)

    assert thresholds is not None
    assert thresholds.min_win_pct_spearman == 0.75
    assert thresholds.min_points_for_spearman == 0.85
    assert thresholds.min_points_against_spearman == 0.9
    assert thresholds.max_points_for_mae == 4.0
    assert thresholds.max_points_against_mae == 5.0
