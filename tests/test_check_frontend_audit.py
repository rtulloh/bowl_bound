"""Frontend dependency audit evidence must fail closed on every finding."""

from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

import pytest

from scripts.check_frontend_audit import evaluate_report

URL = "https://github.com/advisories/GHSA-fc5q-39xc-vjpf"


def report() -> dict[str, Any]:
    return {
        "auditReportVersion": 2,
        "vulnerabilities": {
            "picomatch": {
                "severity": "high",
                "via": [
                    {
                        "name": "picomatch",
                        "dependency": "picomatch",
                        "url": URL,
                        "severity": "high",
                        "range": "<=4.0.7",
                    }
                ],
            },
            "builder": {"severity": "high", "via": ["picomatch"]},
        },
        "metadata": {"vulnerabilities": {"total": 2}},
    }


def clean_report() -> dict[str, Any]:
    return {
        "auditReportVersion": 2,
        "vulnerabilities": {},
        "metadata": {"vulnerabilities": {"total": 0}},
    }


def test_clean_report_passes() -> None:
    assert evaluate_report(clean_report()).blocked == ()


def test_every_finding_blocks_without_an_expiring_waiver() -> None:
    result = evaluate_report(report())
    assert result.blocked == ("builder", "picomatch")


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d.update(error={"code": "EAI_AGAIN"}),
        lambda d: d.pop("auditReportVersion"),
        lambda d: d.update(auditReportVersion=1),
        lambda d: d.pop("metadata"),
        lambda d: d["metadata"]["vulnerabilities"].update(total=0),
        lambda d: d["metadata"]["vulnerabilities"].update(total=99),
        lambda d: d["vulnerabilities"]["builder"].update(via=["missing"]),
        lambda d: d["vulnerabilities"]["builder"].update(via=["builder"]),
        lambda d: d["vulnerabilities"]["builder"].update(via=[]),
        lambda d: d["vulnerabilities"]["builder"].update(via=[42]),
        lambda d: d["vulnerabilities"]["builder"].update(severity="unknown"),
        lambda d: d["vulnerabilities"]["picomatch"]["via"].append(
            {"name": "picomatch", "severity": "high"}
        ),
    ],
)
def test_malformed_or_incomplete_reports_fail_closed(
    mutation: Callable[[dict[str, Any]], Any],
) -> None:
    data = report()
    mutation(data)
    with pytest.raises(ValueError):
        evaluate_report(data)


@pytest.mark.parametrize(
    "status, payload, expected",
    [
        (0, "clean", 0),
        (1, "known", 1),
        (0, "known", 2),
        (1, "clean", 2),
        (2, "known", 2),
        (1, "not json", 2),
        (1, '{"error":{"code":"EAI_AGAIN"}}', 2),
    ],
)
def test_cli_preserves_raw_evidence_and_rejects_audit_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int, payload: str, expected: int
) -> None:
    import json
    import subprocess

    from scripts import check_frontend_audit as checker

    if payload == "known":
        raw = json.dumps(report())
    elif payload == "clean":
        raw = json.dumps(clean_report())
    else:
        raw = payload
    monkeypatch.setattr(
        checker.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, status, raw, "")
    )
    destination = tmp_path / "audit.json"
    assert checker.main(["--report", str(destination)]) == expected
    assert destination.read_text() == raw


def test_cli_timeout_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import subprocess

    from scripts import check_frontend_audit as checker

    def timeout(*args: Any, **kwargs: Any) -> NoReturn:
        raise subprocess.TimeoutExpired("npm", 120)

    monkeypatch.setattr(checker.subprocess, "run", timeout)
    assert checker.main(["--report", str(tmp_path / "audit.json")]) == 2


def test_policy_no_longer_carries_an_expiring_date() -> None:
    from scripts import check_frontend_audit as checker

    assert not hasattr(checker, "WAIVER_EXPIRES")
