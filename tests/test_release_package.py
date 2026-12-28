"""Shared release-manifest validation uses synthetic and public-safe inputs."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from scripts.release_package import SAMPLES, ReleaseError, _manifest


def put(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "source with spaces"
    sample = "seasons/2007/cedar-valley/team.yaml"
    files = {
        "bowl_bound/__init__.py": '__version__ = "0.1.0a3"\nDISPLAY_VERSION = "0.1.0-alpha.3"\n',
        "LICENSE": "Synthetic license",
        sample: "Synthetic chart",
        "frontend/package.json": '{"version":"0.1.0-alpha.3"}',
        "frontend/package-lock.json": json.dumps(
            {
                "version": "0.1.0-alpha.3",
                "packages": {"": {"version": "0.1.0-alpha.3"}},
            }
        ),
        "frontend/src/App.jsx": "Synthetic UI",
    }
    for name, text in files.items():
        put(root, name, text)
    manifest = {
        "runtime": ["bowl_bound/__init__.py", "LICENSE", sample],
        "frontend": [name for name in files if name.startswith("frontend/")],
        "sample_sha256": {sample: hashlib.sha256(files[sample].encode()).hexdigest()},
    }
    put(root, "release/manifest.json", json.dumps(manifest))
    return root


def generated_bundle(source: Path) -> dict[str, str]:
    files = {
        f"seasons/2011/synthetic-generated/{name}": f"Synthetic generated {name}"
        for name in ("team.yaml", "offense.csv", "defense.csv", "special.csv")
    }
    files["seasons/2011/provenance/synthetic-generated.csv"] = "Synthetic virtual provenance"
    manifest_path = source / "release/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["generated_sha256"] = {}
    for name, content in files.items():
        put(source, name, content)
        manifest["runtime"].append(name)
        manifest["generated_sha256"][name] = hashlib.sha256(content.encode()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    return files


def add_generated_roster(source: Path) -> dict:
    manifest_path = source / "release/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    pins = {}
    for name in ("team.yaml", "offense.csv", "defense.csv", "special.csv"):
        path = f"seasons/2002/synthetic-generated/{name}"
        put(source, path, "Synthetic chart")
        pins[path] = hashlib.sha256((source / path).read_bytes()).hexdigest()
    path = "seasons/2002/provenance/synthetic-generated.csv"
    put(source, path, "Synthetic provenance")
    pins[path] = hashlib.sha256((source / path).read_bytes()).hexdigest()
    roster = {
        "seasons/2002/synthetic-generated/roster.json": '{"qb":["Avery Test"]}',
        "seasons/2002/synthetic-generated/roster-sources.md": "# Synthetic 2002 roster\n",
    }
    for name, text in roster.items():
        put(source, name, text)
    manifest["generated_sha256"] = pins
    manifest["roster_sha256"] = {
        name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in roster
    }
    manifest["runtime"].extend([*pins, *roster])
    manifest_path.write_text(json.dumps(manifest))
    return manifest


def test_real_release_manifest_validates_all_pinned_public_inputs() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = _manifest(root)
    assert set(manifest["sample_sha256"]) == SAMPLES
    for name in (*manifest["runtime"], *manifest["frontend"]):
        assert (root / name).is_file(), name


def test_manifest_lists_every_runtime_reachable_local_module() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = _manifest(root)
    listed = set(manifest["runtime"])
    entry_points = ("backend/app.py", "backend/launcher.py", "bowl_bound/cli.py")
    pending = list(entry_points)
    seen: set[str] = set()
    missing: list[str] = []
    while pending:
        name = pending.pop()
        if name in seen or not (root / name).is_file():
            continue
        seen.add(name)
        if name not in listed:
            missing.append(name)
        source = (root / name).read_text(encoding="utf-8")
        for module in re.findall(r"^\s*from\s+(\.+[\w.]*)\s+import", source, re.MULTILINE):
            pending.append(_resolve_relative(name, module))
        for module in re.findall(r"^\s*from\s+(bowl_bound[\w.]*)\s+import", source, re.MULTILINE):
            pending.append(module.replace(".", "/") + ".py")
        for module in re.findall(r"^\s*import\s+(bowl_bound[\w.]*)", source, re.MULTILINE):
            pending.append(module.replace(".", "/") + ".py")
    assert not missing, "Runtime modules absent from release/manifest.json: " + ", ".join(
        sorted(missing)
    )


def _resolve_relative(source: str, module: str) -> str:
    depth = len(module) - len(module.lstrip("."))
    parts = list(Path(source).parent.parts)
    if depth > 1:
        parts = parts[: len(parts) - (depth - 1)]
    tail = module.lstrip(".")
    if tail:
        parts.append(tail.replace(".", "/"))
    return "/".join(parts) + ".py"


@pytest.mark.parametrize(
    "name",
    [
        "../secret",
        "/absolute",
        "bowl_bound/../secret",
        "frontend\\secret",
        "C:/secret",
        "bowl_bound/*.py",
    ],
)
def test_invalid_manifest_paths_are_rejected(source: Path, name: str) -> None:
    manifest = source / "release/manifest.json"
    data = json.loads(manifest.read_text())
    data["runtime"].append(name)
    manifest.write_text(json.dumps(data))
    with pytest.raises(ReleaseError):
        _manifest(source)


@pytest.mark.parametrize("path", ["bowl_bound/__init__.py", "bowl_bound", "release/manifest.json"])
def test_symlinked_input_or_parent_is_refused(source: Path, tmp_path: Path, path: str) -> None:
    original = source / path
    moved = tmp_path / "moved"
    original.rename(moved)
    original.symlink_to(moved, target_is_directory=moved.is_dir())
    with pytest.raises(ReleaseError, match="symlink"):
        _manifest(source)


def test_sample_hash_change_is_not_silently_accepted(source: Path) -> None:
    put(source, "seasons/2007/cedar-valley/team.yaml", "Changed chart")
    with pytest.raises(ReleaseError, match="sample"):
        _manifest(source)


def test_missing_runtime_file_is_rejected(source: Path) -> None:
    (source / "LICENSE").unlink()
    with pytest.raises(ReleaseError, match="Missing release input"):
        _manifest(source)


@pytest.mark.parametrize(
    "mutation", ["missing-file", "missing-provenance", "unselected", "hash", "roster", "source"]
)
def test_generated_catalog_rejects_partial_tampered_or_unapproved_resources(
    source: Path, mutation: str
) -> None:
    files = generated_bundle(source)
    manifest_path = source / "release/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    name = next(iter(files))
    if mutation in {"missing-file", "missing-provenance"}:
        if mutation == "missing-provenance":
            name = "seasons/2011/provenance/synthetic-generated.csv"
        manifest["runtime"].remove(name)
        del manifest["generated_sha256"][name]
    elif mutation == "unselected":
        manifest["runtime"].remove(name)
    elif mutation == "hash":
        put(source, name, "Changed after review")
    else:
        filename = "roster.json" if mutation == "roster" else "source.json"
        name = f"seasons/2011/synthetic-generated/{filename}"
        put(source, name, "DO NOT SHIP")
        manifest["runtime"].append(name)
        manifest["generated_sha256"][name] = hashlib.sha256(b"DO NOT SHIP").hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ReleaseError):
        _manifest(source)


@pytest.mark.parametrize(
    "name",
    [
        "seasons/1900/private-team/roster.json",
        "seasons/2007/other-team/roster.json",
        "seasons/2007/cedar-valley/extra-roster.json",
        "seasons/2007/harbor-tech/private-report.md",
    ],
)
def test_unapproved_rosters_and_provenance_remain_forbidden(source: Path, name: str) -> None:
    put(source, name, "Never ship")
    path = source / "release/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["runtime"].append(name)
    path.write_text(json.dumps(manifest))
    with pytest.raises(ReleaseError, match="Not an approved"):
        _manifest(source)


@pytest.mark.parametrize("tamper", [False, True])
def test_sample_rosters_require_matching_pinned_bytes(source: Path, tamper: bool) -> None:
    name = "seasons/2007/cedar-valley/roster.json"
    put(source, name, '{"qb":["Synthetic Quill"]}\n')
    path = source / "release/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["runtime"].append(name)
    manifest["sample_sha256"][name] = (
        "0" * 64 if tamper else hashlib.sha256((source / name).read_bytes()).hexdigest()
    )
    path.write_text(json.dumps(manifest))
    if tamper:
        with pytest.raises(ReleaseError, match="sample hash mismatch"):
            _manifest(source)
    else:
        assert _manifest(source)["runtime"][-1] == name


def test_real_manifest_selects_exact_pinned_sample_and_reviewed_roster_pairs() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = _manifest(root)
    approved_rosters = tuple(
        f"seasons/2007/{team}/{name}"
        for team in ("cedar-valley", "harbor-tech")
        for name in ("roster.json", "roster-sources.md")
    )
    selected = {
        name for name in manifest["runtime"] if name.startswith("seasons/") and "roster" in name
    }
    reviewed = manifest["roster_sha256"]
    teams = {
        name.removeprefix("seasons/").removesuffix("/team.yaml")
        for name in manifest["generated_sha256"]
        if name.startswith(("seasons/1972/", "seasons/2002/")) and name.endswith("/team.yaml")
    }
    assert sum(team.startswith("2002/") for team in teams) == 55
    assert sum(team.startswith("1972/") for team in teams) == 8
    assert set(reviewed) == {
        f"seasons/{team}/{name}" for team in teams for name in ("roster.json", "roster-sources.md")
    }
    assert len(reviewed) == 126
    assert selected == set(approved_rosters) | set(reviewed)
    assert set(approved_rosters) <= manifest["sample_sha256"].keys()
    assert not set(approved_rosters) & set(reviewed)
    pins = {**manifest["sample_sha256"], **reviewed}
    for name in selected:
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == pins[name]


def test_reviewed_generated_roster_pair_validates(source: Path) -> None:
    manifest = add_generated_roster(source)
    assert _manifest(source)["roster_sha256"] == manifest["roster_sha256"]


@pytest.mark.parametrize(
    "mutation",
    [
        "missing-provenance",
        "unselected-roster",
        "other-team",
        "other-year",
        "extra-source",
        "changed-bytes",
        "malformed",
        "empty",
        "non-map",
        "unpinned",
    ],
)
def test_generated_rosters_fail_closed(source: Path, mutation: str) -> None:
    manifest = add_generated_roster(source)
    roster = "seasons/2002/synthetic-generated/roster.json"
    provenance = "seasons/2002/synthetic-generated/roster-sources.md"
    if mutation == "missing-provenance":
        del manifest["roster_sha256"][provenance]
        manifest["runtime"].remove(provenance)
    elif mutation == "unselected-roster":
        manifest["runtime"].remove(roster)
    elif mutation in {"other-team", "other-year", "extra-source"}:
        new = {
            "other-team": "seasons/2002/unreviewed/roster.json",
            "other-year": "seasons/2003/synthetic-generated/roster.json",
            "extra-source": "seasons/2002/synthetic-generated/source.html",
        }[mutation]
        put(source, new, (source / roster).read_text())
        manifest["roster_sha256"][new] = manifest["roster_sha256"].pop(roster)
        manifest["runtime"].remove(roster)
        manifest["runtime"].append(new)
    elif mutation == "changed-bytes":
        put(source, roster, '{"qb":["Unreviewed Change"]}')
    elif mutation in {"malformed", "empty"}:
        put(source, roster, '{"qb":42}' if mutation == "malformed" else "{}")
        manifest["roster_sha256"][roster] = hashlib.sha256(
            (source / roster).read_bytes()
        ).hexdigest()
    elif mutation == "non-map":
        manifest["roster_sha256"] = []
    elif mutation == "unpinned":
        del manifest["roster_sha256"]
    (source / "release/manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ReleaseError):
        _manifest(source)


def test_unknown_or_missing_manifest_fields_are_rejected(source: Path) -> None:
    path = source / "release/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["unexpected"] = "value"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ReleaseError, match="Unknown or missing"):
        _manifest(source)
    del manifest["unexpected"]
    del manifest["sample_sha256"]
    path.write_text(json.dumps(manifest))
    with pytest.raises(ReleaseError, match="Unknown or missing"):
        _manifest(source)
