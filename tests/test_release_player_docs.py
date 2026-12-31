"""Player artifacts carry only reviewed public guides, not developer notes."""

import hashlib
import json
import re
from pathlib import Path

from scripts import build_browser_bundle as browser
from scripts.release_package import PUBLIC_FILES

ROOT = Path(__file__).resolve().parents[1]
DEVELOPER_DOCS = {
    "docs/generated-chart-audits.md",
    "docs/pre-pbp-charts.md",
}
LEAK_PATTERN = re.compile(
    r"private-data/|/Users/|/private/var/|(?:DATA|DEV|FLOW)-\d+|ses_[a-zA-Z0-9]"
)
PLAYER_FILES = {
    "README.md",
    "RELEASE_NOTES.md",
    "docs/README.md",
    "docs/installation.md",
    "docs/playing.md",
    "docs/troubleshooting.md",
    "docs/reporting-bugs.md",
    "docs/versioning.md",
    "docs/THIRD_PARTY_NOTICES.md",
    "docs/importing-teams.md",
    "docs/python-setup.md",
}


def packaged_documents(manifest: dict[str, object]) -> set[str]:
    runtime = manifest["runtime"]
    assert isinstance(runtime, list)
    return {
        name
        for name in runtime
        if isinstance(name, str)
        and name.endswith(".md")
        and not name.endswith("/roster-sources.md")
    } | set(browser.RELEASE_NOTICES)


def test_player_documents_are_selected_without_developer_material() -> None:
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    assert PLAYER_FILES <= set(manifest["runtime"])
    assert not any(
        "dev-notes" in name or name.endswith("opencode.json") for name in manifest["runtime"]
    )
    for name in PLAYER_FILES:
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not LEAK_PATTERN.search(text), name
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
            if "://" in target or target.startswith(("mailto:", "#")):
                continue
            resolved = (ROOT / name).parent.joinpath(target.split("#", 1)[0]).resolve()
            assert resolved.is_file(), (name, target)
            assert resolved.relative_to(ROOT).as_posix() in manifest["runtime"], (name, target)


def test_packaged_documents_exclude_developer_material_and_leaks() -> None:
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    assert not (DEVELOPER_DOCS & set(manifest["runtime"]))
    assert not (DEVELOPER_DOCS & PUBLIC_FILES)
    assert not (DEVELOPER_DOCS & set(browser.RELEASE_NOTICES))
    for name in sorted(packaged_documents(manifest)):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not LEAK_PATTERN.search(text), name
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
            if "://" in target or target.startswith(("mailto:", "#")):
                continue
            resolved = (ROOT / name).parent.joinpath(target.split("#", 1)[0]).resolve()
            packaged_target = resolved.relative_to(ROOT).as_posix()
            assert packaged_target not in DEVELOPER_DOCS, (name, target)
            assert not packaged_target.startswith("docs/dev-notes/"), (name, target)


def test_release_manifest_includes_approved_1984_and_excludes_developer_docs() -> None:
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    teams = (
        "colorado",
        "iowa-state",
        "kansas",
        "kansas-state",
        "missouri",
        "nebraska",
        "oklahoma",
        "oklahoma-state",
    )
    expected = {
        f"seasons/1984/{team}/{name}"
        for team in teams
        for name in ("team.yaml", "offense.csv", "defense.csv", "special.csv")
    } | {f"seasons/1984/provenance/{team}.csv" for team in teams}
    for section in ("generated_sha256", "runtime"):
        entries = manifest[section]
        assert isinstance(entries, (dict, list))
        assert {name for name in entries if name.startswith("seasons/1984/")} == expected
    for name in expected:
        assert (
            manifest["generated_sha256"][name]
            == hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        )
    assert not any(name.endswith("/generation-manifest.json") for name in manifest["runtime"])


def test_bug_report_contact_and_browser_or_cli_guidance() -> None:
    bug_guide = (ROOT / "docs/reporting-bugs.md").read_text(encoding="utf-8")
    assert "bowlboundsupport@gmail.com" in bug_guide
    assert all(
        word in bug_guide.lower()
        for word in ("version", "description", "logs", "private", "expected")
    )
    assert "browser" in bug_guide.lower() and "cli" in bug_guide.lower()
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    assert "Download" in installation
    assert "python -m bowl_bound --play" in installation


def test_player_docs_present_browser_before_source_cli_setup() -> None:
    """The hosted browser edition is the recommended way to play."""
    browser = "https://rtulloh.github.io/bowl_bound/"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    player_guide = (ROOT / "docs/README.md").read_text(encoding="utf-8")
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    playing = (ROOT / "docs/playing.md").read_text(encoding="utf-8")

    for text in (readme, player_guide, installation, playing):
        assert browser in text
        assert "recommended" in text.lower()

    assert readme.index(browser) < readme.index("## Source download and CLI play")
    assert installation.index(browser) < installation.index("## Download the source")
    assert playing.index(browser) < playing.index("## Terminal play from a source download")


def test_player_documents_state_manifest_catalog_counts() -> None:
    """Player catalog totals must match the pinned release manifest."""
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))

    def teams(section: str) -> set[str]:
        return {
            "/".join(name.split("/")[1:3])
            for name in manifest[section]
            if name.startswith("seasons/") and name.endswith("/team.yaml")
        }

    generated = teams("generated_sha256")
    playable = generated | teams("sample_sha256")
    assert (len(generated), len(playable)) == (187, 189)

    for name in (
        "RELEASE_NOTES.md",
        "docs/generated-charts.md",
        "seasons/README.md",
        "docs/installation.md",
        "docs/playing.md",
    ):
        text = " ".join((ROOT / name).read_text(encoding="utf-8").split())
        assert f"{len(generated)} generated teams" in text, name
        assert f"{len(playable)} playable teams" in text, name
