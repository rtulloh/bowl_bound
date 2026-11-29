"""Synthetic two-team seasons for session, API, and browser tests (no historical data)."""

from dataclasses import replace
from pathlib import Path

from bowl_bound.models import (
    DefensiveCell,
    NormalizedCell,
    OffensiveCell,
    PenaltyCode,
    PenaltyData,
    PenaltyTeam,
    Play,
    ResultKind,
    SpecialTeamsCell,
    SpecialTeamsColumn,
    SupplementalCell,
    TeamChart,
)
from bowl_bound.normalization import (
    CELL_LEGEND,
    ChartColor,
    chart_color_for_csv_token,
)
from bowl_bound.team_csv import (
    TeamFileMetadata,
    TeamFormatError,
    format_cell,
    provenance_to_csv,
    team_folder_name,
    team_to_files,
)
from tests.test_models import complete_chart, provenance

SHA = "a" * 64


def _with_legend_color(cell: NormalizedCell) -> NormalizedCell:
    try:
        color = chart_color_for_csv_token(format_cell(cell))
    except TeamFormatError:
        # Engine-only tests may use factors the on-disk chart grammar cannot encode.
        if not cell.kind.name.startswith("VARIABLE_") or cell.variable_multiplier is None:
            raise
        color = ChartColor.RED if cell.variable_multiplier < 0 else ChartColor.GREEN
    evidence = replace(cell.provenance, rgb_color=CELL_LEGEND[color].rgb_color)
    return replace(cell, provenance=evidence, chart_color=color)


def yards(value: int) -> NormalizedCell:
    return NormalizedCell(ResultKind.YARDS, provenance(), yards=value)


def with_pat_result(chart: TeamChart, good: bool) -> TeamChart:
    """Set a synthetic PAT result and keep its RGB evidence consistent with CSV output."""
    color = CELL_LEGEND[ChartColor.WHITE if good else ChartColor.RED].rgb_color
    return replace(
        chart,
        pat_outcomes=tuple(
            replace(
                outcome,
                good=good,
                provenance=replace(outcome.provenance, rgb_color=color),
            )
            for outcome in chart.pat_outcomes
        ),
    )


def team_chart(
    name: str,
    *,
    season: int = 2026,
    offense: int = 4,
    defense: int = 3,
    plays: dict[Play, NormalizedCell] | None = None,
    pat_good: bool | None = None,
) -> TeamChart:
    """A complete chart where every offense cell gains 'offense' and every defense 'defense'.

    'plays' replaces a whole offensive play column with one cell, so a test can force a
    specific outcome (for example an interception on play nine).
    """
    chart = complete_chart()
    plays = plays or {}
    if pat_good is not None:
        chart = with_pat_result(chart, pat_good)
    special_teams = tuple(
        SpecialTeamsCell(
            record.column,
            record.roll,
            _with_legend_color(replace(yards(-7), kind=ResultKind.FUMBLE))
            if record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 10
            else _with_legend_color(replace(yards(-7), kind=ResultKind.BLOCKED_KICK))
            if record.column is SpecialTeamsColumn.FIELD_GOAL and record.roll == 19
            else record.cell,
        )
        for record in chart.special_teams
    )
    return replace(
        chart,
        name=name,
        season=season,
        offense=tuple(
            OffensiveCell(
                r.play,
                r.roll,
                _with_legend_color(plays.get(r.play, yards(offense))),
            )
            for r in chart.offense
        ),
        supplemental=tuple(
            SupplementalCell(r.column, r.roll, yards(offense)) for r in chart.supplemental
        ),
        defense=tuple(
            DefensiveCell(r.defense, r.play, r.roll, yards(defense)) for r in chart.defense
        ),
        special_teams=special_teams,
        pat_outcomes=chart.pat_outcomes,
    )


def metadata() -> TeamFileMetadata:
    return TeamFileMetadata(5.5, (), "Synthetic", SHA, (("rating", provenance()),))


def write_team(
    seasons_root: Path,
    chart: TeamChart,
    team_metadata: TeamFileMetadata | None = None,
) -> str:
    """Write one team in the on-disk layout and return its season/slug id."""
    slug = team_folder_name(chart.name)
    season_dir = seasons_root / str(chart.season)
    folder = season_dir / slug
    folder.mkdir(parents=True, exist_ok=True)
    (season_dir / "provenance").mkdir(parents=True, exist_ok=True)
    meta = team_metadata or metadata()
    for file_name, text in team_to_files(chart, meta).items():
        (folder / file_name).write_text(text, encoding="utf-8", newline="")
    (season_dir / "provenance" / (slug + ".csv")).write_text(
        provenance_to_csv(chart, meta), encoding="utf-8", newline=""
    )
    return str(chart.season) + "/" + slug


def default_teams() -> tuple[TeamChart, TeamChart]:
    """Home gains 4 on offense and 3 on defense; play nine is a forced interception."""
    interception = NormalizedCell(ResultKind.INTERCEPTION, provenance(), yards=20)
    return (
        team_chart(
            "Alpha Tech",
            offense=4,
            defense=3,
            plays={
                Play.NINE: interception,
                Play.EIGHT: NormalizedCell(
                    ResultKind.PENALTY,
                    provenance(),
                    penalty=PenaltyData(PenaltyTeam.DEFENSE, PenaltyCode.PI, 8),
                ),
            },
        ),
        team_chart("Beta State", offense=5, defense=2),
    )
