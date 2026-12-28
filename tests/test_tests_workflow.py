"""Automatic source validation covers the browser and source distributions."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def workflow(name: str) -> dict:
    return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=yaml.BaseLoader)


def test_tests_runs_for_branch_pushes_and_pull_requests() -> None:
    data = workflow("tests.yml")
    assert data["name"] == "Tests"
    assert set(data["on"]) == {"push", "pull_request"}
    assert data["on"]["push"]["branches"] == ["**"]
    assert "tags" not in data["on"]["push"]
    assert data["permissions"] == {"contents": "read"}
    assert data["concurrency"]["cancel-in-progress"] == "true"
    assert "github.workflow" in data["concurrency"]["group"]
    assert "github.ref" in data["concurrency"]["group"]


def test_automatic_gate_retains_the_whole_established_regression() -> None:
    data = workflow("tests.yml")
    assert set(data["jobs"]) == {"test", "coverage", "browser"}
    assert "needs" not in data["jobs"]["browser"]
    job = data["jobs"]["test"]
    assert job["runs-on"] == "ubuntu-24.04"
    assert int(job["timeout-minutes"]) == 60
    commands = "\n".join(step.get("run", "") for step in job["steps"])
    for required in (
        "python -m venv .venv",
        ".[dev,web,pdf]",
        ".venv/bin/python -m pytest -p scripts.pytest_shard --cov --cov-report= "
        "--cov-fail-under=0 -n 2 --dist=loadgroup --durations=25 -q",
        ".venv/bin/python -m ruff check .",
        ".venv/bin/python -m ruff format --check .",
        ".venv/bin/python -m pip check",
    ):
        assert required in commands
    shard_count = int(data["env"]["BB_TEST_SHARDS"])
    assert list(map(int, job["strategy"]["matrix"]["shard"])) == list(range(shard_count))
    assert job["env"]["BB_TEST_SHARD"] == "${{ matrix.shard }}"
    coverage_job = data["jobs"]["coverage"]
    assert coverage_job["needs"] == "test"
    coverage_commands = "\n".join(step.get("run", "") for step in coverage_job["steps"])
    assert 'test -s "coverage-data/.coverage.$shard"' in coverage_commands
    assert "coverage combine coverage-data" in coverage_commands
    assert "coverage report" in coverage_commands
    browser_job = data["jobs"]["browser"]
    commands = "\n".join(step.get("run", "") for step in browser_job["steps"])
    for required in (
        '.venv/bin/python -m pip install -e ".[dev,web]"',
        "npm ci --ignore-scripts",
        "npm test",
        "npm run build",
        "npx playwright install --with-deps chromium",
        "npm run test:e2e",
    ):
        assert required in commands
    browser = next(
        step
        for step in browser_job["steps"]
        if step.get("name") == "Real-engine browser regression"
    )
    assert browser["working-directory"] == "frontend"
    assert "runner.temp" in browser["env"]["BB_E2E_SEASONS"]


def test_source_workflow_retains_exact_pins_and_propagates_failures_without_publication() -> None:
    data = workflow("tests.yml")
    assert data["env"]["PYTHON_VERSION"] == "3.12.16"
    assert data["env"]["NODE_VERSION"] == "24.22.1"
    text = (ROOT / ".github/workflows/tests.yml").read_text()
    assert "continue-on-error" not in text
    assert "contents: write" not in text and "secrets:" not in text
    assert "gh release" not in text and "action-gh-release" not in text
    assert "runs-on: windows" not in text
    assert "source_ref" not in text
    for job in data["jobs"].values():
        for step in job.get("steps", ()):
            if "uses" in step:
                assert re.fullmatch(r"actions/[a-z-]+@[a-f0-9]{40}", step["uses"])
            assert "continue-on-error" not in step
            assert "|| true" not in step.get("run", "")


def test_dependency_audit_is_visible_in_a_separate_workflow() -> None:
    source = workflow("tests.yml")
    data = workflow("dependency-audit.yml")
    assert data["name"] == "Dependency audit"
    assert set(data["on"]) == {"push", "pull_request", "workflow_dispatch"}
    assert data["permissions"] == {"contents": "read"}
    assert data["env"]["NODE_VERSION"] == source["env"]["NODE_VERSION"]
    assert "workflow_call" not in data["on"]
    audit = data["jobs"]["dependency-audit"]
    assert audit["runs-on"] == "ubuntu-24.04"
    assert int(audit["timeout-minutes"]) == 10
    assert "needs" not in audit
    steps = audit["steps"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["persist-credentials"] == "false"
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "npm ci --ignore-scripts" in commands
    assert "python -m scripts.check_frontend_audit" in commands
    assert '--report "$RUNNER_TEMP/npm-audit.json"' in commands
    assert any(
        step.get("if") == "always()"
        and step.get("with", {}).get("path") == "${{ runner.temp }}/npm-audit.json"
        for step in steps
    )
    assert "npm audit" not in "\n".join(
        step.get("run", "") for step in source["jobs"]["test"]["steps"]
    )
    for step in steps:
        assert "continue-on-error" not in step
        assert "|| true" not in step.get("run", "")
        if "uses" in step:
            assert re.fullmatch(r"actions/[a-z-]+@[a-f0-9]{40}", step["uses"])


def test_reviewed_generator_runtime_is_checked_before_expensive_regression() -> None:
    steps = workflow("tests.yml")["jobs"]["test"]["steps"]
    preflight = next(
        step
        for step in steps
        if step.get("name") == "Verify reviewed generator runtime before regression"
    )
    install = next(step for step in steps if step.get("name") == "Install source test dependencies")
    regression = next(
        step for step in steps if step.get("name") == "Python tests with branch coverage"
    )
    assert steps.index(install) < steps.index(preflight) < steps.index(regression)
    assert (
        preflight["run"]
        == '.venv/bin/python -c "from tools.chartgen.refine import engine_identity; '
        'engine_identity()"'
    )
    assert "if" not in preflight and "continue-on-error" not in preflight


def test_source_format_and_dependency_checks_precede_expensive_regression() -> None:
    text = Path(".github/workflows/tests.yml").read_text()
    for command in ("ruff check .", "ruff format --check .", "pip check"):
        assert text.index(command) < text.index("-m pytest -p scripts.pytest_shard --cov")
