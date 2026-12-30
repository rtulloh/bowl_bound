"""Browser archive tests use synthetic source and runtime files."""

import json
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from bowl_bound.models import Play, ResultKind
from bowl_bound.normalization import ChartColor
from bowl_bound.team_csv import provenance_to_csv, team_to_files
from scripts import build_browser_bundle as browser
from scripts.release_package import SAMPLES, ReleaseError, _sha
from tests.synthetic_teams import _with_legend_color, metadata, team_chart, write_team


@pytest.fixture
def inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    source = tmp_path / "source"
    runtime = tmp_path / "pinned-runtime"
    runtime.mkdir()
    asset = b"synthetic runtime"
    (runtime / "pyodide.mjs").write_bytes(asset)
    monkeypatch.setattr(browser, "RUNTIME_HASHES", {"pyodide.mjs": _sha(asset)})
    hashes = {}
    for name in SAMPLES | browser.PYTHON_FILES:
        content = name.encode()
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if name in SAMPLES:
            hashes[name] = _sha(content)
    release = source / "release"
    release.mkdir()
    (release / "manifest.json").write_text(
        json.dumps({"sample_sha256": hashes, "runtime": sorted(SAMPLES)}), encoding="utf-8"
    )
    private = source / "seasons/2007/cedar-valley/private.yaml"
    private.write_text("must stay private", encoding="utf-8")
    return source, runtime


def test_stage_exact_reproducible_public_inventory(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    output = tmp_path / "public"
    manifest = browser.build_bundle(source, output, runtime_dir=runtime)
    assert manifest == browser.build_bundle(source, tmp_path / "again", runtime_dir=runtime)
    assert manifest["seasons"] == {"2007": ["cedar-valley", "harbor-tech"]}
    archive = output / "python.zip"
    assert manifest["files"][0]["sha256"] == _sha(archive.read_bytes())
    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == SAMPLES | browser.PYTHON_FILES
        assert all(
            item["sha256"] == _sha(bundle.read(item["path"])) for item in manifest["inventory"]
        )
    assert [file.name for file in (output / "pyodide").iterdir()] == ["pyodide.mjs"]


@pytest.mark.parametrize("mutation", ["sample-digest", "sample-symlink", "runtime-digest"])
def test_invalid_inputs_leave_no_staging_directory(
    inputs: tuple[Path, Path], tmp_path: Path, mutation: str
) -> None:
    source, runtime = inputs
    sample = source / "seasons/2007/cedar-valley/team.yaml"
    if mutation == "sample-digest":
        sample.write_text("changed chart", encoding="utf-8")
    elif mutation == "sample-symlink":
        target = sample.with_name("private.yaml")
        target.write_bytes(sample.read_bytes())
        sample.unlink()
        sample.symlink_to(target)
    else:
        (runtime / "pyodide.mjs").write_bytes(b"changed runtime")
    output = tmp_path / "public"
    with pytest.raises(ReleaseError, match="hash mismatch|symlinks"):
        browser.build_bundle(source, output, runtime_dir=runtime)
    assert not output.exists()


def test_stage_refuses_to_overwrite_existing_output(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    output = tmp_path / "public"
    output.mkdir()
    private = output / "unrelated.txt"
    private.write_text("preserve existing content", encoding="utf-8")
    with pytest.raises(ReleaseError, match="already exists"):
        browser.build_bundle(source, output, runtime_dir=runtime)
    assert private.read_text(encoding="utf-8") == "preserve existing content"


def _bundle_with_generated_team(
    source: Path, runtime: Path, output: Path, tmp_path: Path
) -> tuple[dict[str, object], Path]:
    seasons = tmp_path / "seasons"
    chart = team_chart("Synthetic State", season=2002)
    chart = replace(
        chart,
        offense=tuple(
            replace(
                row,
                cell=_with_legend_color(
                    replace(
                        row.cell,
                        kind=ResultKind.SPRINT_OUT_PASS,
                        yards=None,
                        chart_color=ChartColor.WHITE,
                    )
                ),
            )
            if row.play is Play.FIVE and row.roll == 10
            else replace(
                row,
                cell=_with_legend_color(
                    replace(
                        row.cell,
                        kind=ResultKind.BOOTLEG_PASS,
                        yards=None,
                        chart_color=ChartColor.WHITE,
                    )
                ),
            )
            if row.play is Play.FIVE and row.roll == 11
            else row
            for row in chart.offense
        ),
    )
    team = write_team(seasons, chart)
    generated: dict[str, bytes] = {}
    for name in (
        f"seasons/{team}/team.yaml",
        f"seasons/{team}/offense.csv",
        f"seasons/{team}/defense.csv",
        f"seasons/{team}/special.csv",
        "seasons/2002/provenance/synthetic-state.csv",
    ):
        content = (tmp_path / name).read_bytes()
        generated[name] = content
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    notices = {
        name: b"public attribution"
        for name in (
            "seasons/GENERATED-LICENSE.md",
            "docs/generated-charts.md",
            "docs/generated-charts-1972.md",
            "docs/season-schedules.md",
        )
    }
    for name, content in notices.items():
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    for name in ("docs/generated-chart-audits.md", "docs/pre-pbp-charts.md"):
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"private-data/ DATA-000")
    release_path = source / "release/manifest.json"
    release = json.loads(release_path.read_text())
    release["frontend"] = ["frontend/src/App.jsx"]
    frontend = source / "frontend/src/App.jsx"
    frontend.parent.mkdir(parents=True, exist_ok=True)
    frontend.write_text("Synthetic UI", encoding="utf-8")
    release["runtime"] = sorted({*release["runtime"], *generated})
    release["generated_sha256"] = {name: _sha(content) for name, content in generated.items()}
    release_path.write_text(json.dumps(release))
    manifest = browser.build_bundle(source, output, runtime_dir=runtime, include_release_teams=True)
    assert team == "2002/synthetic-state"
    return manifest, release_path


def test_verify_hosted_bundle_accepts_current_release_archive(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    output = tmp_path / "browser"
    _bundle_with_generated_team(source, runtime, output, tmp_path)

    result = browser.verify_hosted_bundle(output, release_root=source)

    assert result["passed"] is True
    assert result["generated_teams"] == 1
    assert result["option_floor"] == {"2002/synthetic-state": {"SOP": 1, "BLP": 1}}
    with ZipFile(output / "python.zip") as archive:
        packaged = set(archive.namelist())
    assert not ({"docs/generated-chart-audits.md", "docs/pre-pbp-charts.md"} & packaged)
    assert set(browser.RELEASE_NOTICES) <= packaged


def test_verify_hosted_bundle_rejects_stale_chart_bytes(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    output = tmp_path / "browser"
    _bundle_with_generated_team(source, runtime, output, tmp_path)
    team = "2002/synthetic-state"
    chart = team_chart("Synthetic State", season=2002)
    files = team_to_files(chart, metadata())
    stale = {}
    for name, text in files.items():
        path = source / f"seasons/{team}/{name}"
        path.write_text(text, encoding="utf-8", newline="")
        stale[f"seasons/{team}/{name}"] = _sha(path.read_bytes())
    provenance = provenance_to_csv(chart, metadata())
    provenance_path = source / "seasons/2002/provenance/synthetic-state.csv"
    provenance_path.write_text(provenance, encoding="utf-8", newline="")
    stale["seasons/2002/provenance/synthetic-state.csv"] = _sha(provenance_path.read_bytes())
    release_path = source / "release/manifest.json"
    release = json.loads(release_path.read_text())
    release["generated_sha256"] = stale
    release_path.write_text(json.dumps(release))

    with pytest.raises(ReleaseError, match="chart is stale"):
        browser.verify_hosted_bundle(output, release_root=source)


def test_verify_hosted_bundle_rejects_missing_option_floor(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    output = tmp_path / "browser"
    _bundle_with_generated_team(source, runtime, output, tmp_path)
    team = "2002/synthetic-state"
    plain = team_chart("Synthetic State", season=2002)
    files = team_to_files(plain, metadata())
    provenance = provenance_to_csv(plain, metadata())
    with ZipFile(output / "python.zip") as archive:
        stored = {name: archive.read(name) for name in archive.namelist()}
    for name, text in files.items():
        stored[f"seasons/{team}/{name}"] = text.encode()
        (source / f"seasons/{team}/{name}").write_text(text, encoding="utf-8", newline="")
    stored["seasons/2002/provenance/synthetic-state.csv"] = provenance.encode()
    (source / "seasons/2002/provenance/synthetic-state.csv").write_text(
        provenance, encoding="utf-8", newline=""
    )
    manifest = json.loads((output / "manifest.json").read_text())
    manifest["inventory"] = [
        {**entry, **{"bytes": len(stored[entry["path"]]), "sha256": _sha(stored[entry["path"]])}}
        for entry in manifest["inventory"]
    ]
    with ZipFile(output / "python.zip", "w") as archive:
        for name, content in stored.items():
            archive.writestr(name, content)
    archive_bytes = (output / "python.zip").read_bytes()
    manifest["files"][0].update(bytes=len(archive_bytes), sha256=_sha(archive_bytes))
    (output / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    release_path = source / "release/manifest.json"
    release = json.loads(release_path.read_text())
    release["generated_sha256"] = {
        name: _sha(content)
        for name, content in stored.items()
        if name.startswith(f"seasons/{team}/")
        or name == "seasons/2002/provenance/synthetic-state.csv"
    }
    release_path.write_text(json.dumps(release), encoding="utf-8")

    with pytest.raises(ReleaseError, match="Option floor is missing"):
        browser.verify_hosted_bundle(output, release_root=source)


def test_season_preview_selects_only_pinned_teams(
    inputs: tuple[Path, Path], tmp_path: Path
) -> None:
    source, runtime = inputs
    release_path = source / "release/manifest.json"
    release = json.loads(release_path.read_text())
    generated = {
        f"seasons/2002/synthetic/{file}": b"generated"
        for file in ("team.yaml", "offense.csv", "defense.csv", "special.csv")
    }
    generated["seasons/2002/provenance/synthetic.csv"] = b"generated provenance"
    notices = {
        name: b"public attribution"
        for name in (
            "seasons/GENERATED-LICENSE.md",
            "docs/generated-charts.md",
            "docs/generated-charts-1972.md",
            "docs/season-schedules.md",
        )
    }
    for name, content in {**generated, **notices}.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for name in ("docs/generated-chart-audits.md", "docs/pre-pbp-charts.md"):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"private-data/ DATA-000")
    release.update(
        frontend=["frontend/src/App.jsx"],
        generated_sha256={name: _sha(content) for name, content in generated.items()},
    )
    frontend = source / "frontend/src/App.jsx"
    frontend.parent.mkdir(parents=True, exist_ok=True)
    frontend.write_text("Synthetic UI", encoding="utf-8")
    release["runtime"] += sorted(generated)
    release_path.write_text(json.dumps(release))
    output = tmp_path / "preview"
    manifest = browser.build_bundle(source, output, runtime_dir=runtime, include_release_teams=True)
    assert manifest["seasons"] == {"2002": ["synthetic"], "2007": ["cedar-valley", "harbor-tech"]}
    with ZipFile(output / "python.zip") as archive:
        assert (
            set(archive.namelist())
            == SAMPLES | browser.PYTHON_FILES | generated.keys() | notices.keys()
        )
