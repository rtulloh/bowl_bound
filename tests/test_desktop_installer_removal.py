"""Retired desktop installers stay out of releases and the source tree."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

RETIRED_PATHS = (
    ".github/workflows/build.yml",
    ".github/workflows/post-release-smoke.yml",
    "WINDOWS-RUNTIME-TERMS.txt",
    "backend/windows_terms.py",
    "docs/startup.md",
    "release/requirements-native.txt",
    "release/windows/installer.nsi",
    "release/native-notices",
    "scripts/build_standalone.py",
    "scripts/macos_dmg.py",
    "scripts/macos_finder_diagnostics.py",
    "scripts/native_notices.py",
    "scripts/smoke_standalone.py",
    "scripts/smoke_windows_terms.py",
    "scripts/validate_install_artifact.py",
    "scripts/verify_source_gate.py",
    "scripts/windows_installer.py",
    "tests/test_build_workflow.py",
    "tests/test_macos_dmg.py",
    "tests/test_macos_finder_diagnostics.py",
    "tests/test_native_notices.py",
    "tests/test_post_release_workflow.py",
    "tests/test_release_archive.py",
    "tests/test_smoke_windows_terms.py",
    "tests/test_standalone_build.py",
    "tests/test_standalone_smoke.py",
    "tests/test_validate_install_artifact.py",
    "tests/test_verify_source_gate.py",
    "tests/test_windows_installer.py",
    "tests/test_windows_terms.py",
)

NATIVE_WORKFLOW_TOKENS = (
    "pyinstaller",
    "nsis",
    "create-dmg",
    "post-release-smoke",
    "windows-runtime-terms",
    "validate_install_artifact",
    "smoke_standalone",
    "build_standalone",
    "scripts.windows_installer",
    "scripts.macos_dmg",
)

RETIRED_PLAYER_DOC_PATTERN = re.compile(
    r"installer|BowlBoundSetup|BowlBound\.exe|Bowl-Bound\.app|\.dmg\b|"
    r"portable (?:zip|archive|download|build)|standalone (?:download|app|archive|build)|"
    r"Windows runtime terms|WINDOWS-RUNTIME-TERMS|post-release-smoke|PyInstaller|\bNSIS\b",
    re.IGNORECASE,
)

PLAYER_DOCS = (
    "README.md",
    "RELEASE_NOTES.md",
    "docs/README.md",
    "docs/installation.md",
    "docs/playing.md",
    "docs/troubleshooting.md",
    "docs/reporting-bugs.md",
    "docs/python-setup.md",
    "docs/importing-teams.md",
    "docs/versioning.md",
    "docs/THIRD_PARTY_NOTICES.md",
    "docs/cli.md",
    "docs/saves.md",
)

MAINTAINER_DOCS = (
    "AGENTS.md",
    "docs/dev-notes/release-builds.md",
    "docs/dev-notes/dependency-security.md",
)


def workflow(name: str) -> dict:
    return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=yaml.BaseLoader)


def test_retired_native_sources_are_removed() -> None:
    present = [relative for relative in RETIRED_PATHS if (ROOT / relative).exists()]
    assert not present, present


def test_active_workflows_are_browser_and_source_only() -> None:
    workflows = {path.name for path in (ROOT / ".github/workflows").glob("*.yml")}
    assert workflows == {"dependency-audit.yml", "tests.yml"}
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text().lower()
        for token in NATIVE_WORKFLOW_TOKENS:
            assert token not in text, f"{path.name} still references {token}"
    tests = workflow("tests.yml")
    assert set(tests["on"]) == {"push", "pull_request"}
    assert set(tests["jobs"]) == {"test", "coverage", "browser"}
    text = (ROOT / ".github/workflows/tests.yml").read_text()
    assert "source_ref" not in text
    assert "windows-terms" not in text


def test_workflows_reference_only_existing_test_files() -> None:
    missing = []
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text()
        yaml.safe_load(text)
        for reference in re.findall(r"tests/[A-Za-z0-9_./-]+\.py", text):
            if not (ROOT / reference).exists():
                missing.append(f"{path.name}: {reference}")
    assert not missing, missing


def test_release_manifest_excludes_retired_native_files() -> None:
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    selected = set(manifest["runtime"]) | set(manifest["frontend"])
    retired = {
        "WINDOWS-RUNTIME-TERMS.txt",
        "backend/windows_terms.py",
        "docs/startup.md",
    }
    assert not retired & selected
    missing = sorted(name for name in selected if not (ROOT / name).is_file())
    assert not missing, missing


def test_player_docs_only_promote_browser_or_source_cli() -> None:
    browser = "https://rtulloh.github.io/bowl_bound/"
    cli = "python -m bowl_bound --play"
    for relative in PLAYER_DOCS:
        text = (ROOT / relative).read_text(encoding="utf-8")
        match = RETIRED_PLAYER_DOC_PATTERN.search(text)
        assert match is None, f"{relative} still references {match.group(0)!r}"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    player_guide = (ROOT / "docs/README.md").read_text(encoding="utf-8")
    assert browser in readme and "recommended" in readme.lower()
    assert browser in installation and "recommended" in installation.lower()
    assert browser in player_guide and "recommended" in player_guide.lower()
    assert cli in readme
    assert cli in installation
    assert "download" in installation.lower()
    assert "offline downloads" not in readme.lower()
    assert "startup.md" not in player_guide


def test_maintainer_docs_do_not_reintroduce_retired_distribution_paths() -> None:
    for relative in MAINTAINER_DOCS:
        text = (ROOT / relative).read_text(encoding="utf-8")
        match = RETIRED_PLAYER_DOC_PATTERN.search(text)
        assert match is None, f"{relative} still references {match.group(0)!r}"


def test_source_starters_do_not_prefer_native_executables() -> None:
    shell = (ROOT / "start.sh").read_text(encoding="utf-8")
    batch = (ROOT / "start.bat").read_text(encoding="utf-8")
    assert "Bowl-Bound" not in shell
    assert "BowlBound.exe" not in batch
    assert "backend.launcher" in shell and "backend.launcher" in batch


def test_release_package_is_a_shared_browser_manifest_helper() -> None:
    from scripts import release_package

    for retired in (
        "stage_sources",
        "audit_staged_charts",
        "build_frontend",
        "assemble_runtime",
        "archive_runtime",
    ):
        assert not hasattr(release_package, retired)
    for required in ("SAMPLES", "ReleaseError", "_json", "_manifest", "_plain", "_read", "_sha"):
        assert hasattr(release_package, required)
