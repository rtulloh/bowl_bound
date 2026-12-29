"""Validate complete npm audit evidence and fail on every reported vulnerability."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SEVERITIES = {"info", "low", "moderate", "high", "critical"}


@dataclass(frozen=True)
class AuditDecision:
    """Package entries still requiring remediation."""

    blocked: tuple[str, ...]


def evaluate_report(document: Any) -> AuditDecision:
    """Reject findings, malformed evidence and inconsistent or cyclic graphs."""
    try:
        if not isinstance(document, dict) or "error" in document:
            raise ValueError
        if document["auditReportVersion"] != 2:
            raise ValueError
        entries = document["vulnerabilities"]
        count = document["metadata"]["vulnerabilities"]["total"]
        if not isinstance(entries, dict) or type(count) is not int or count != len(entries):
            raise ValueError
        for name, entry in entries.items():
            if not isinstance(name, str) or not name or not isinstance(entry, dict):
                raise ValueError
            if entry["severity"] not in SEVERITIES:
                raise ValueError
            if not isinstance(entry["via"], list) or not entry["via"]:
                raise ValueError
            for cause in entry["via"]:
                if isinstance(cause, str):
                    if cause not in entries:
                        raise ValueError
                elif isinstance(cause, dict):
                    if cause["severity"] not in SEVERITIES or not isinstance(cause["url"], str):
                        raise ValueError
                else:
                    raise ValueError

        def visit(name: str, ancestors: frozenset[str]) -> None:
            if name in ancestors:
                raise ValueError("Audit dependency cycle")
            for cause in entries[name]["via"]:
                if isinstance(cause, str):
                    visit(cause, ancestors | {name})

        for name in entries:
            visit(name, frozenset())
        return AuditDecision(tuple(sorted(entries)))
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ValueError("Invalid or incomplete npm audit report") from error


def main(argv: list[str] | None = None) -> int:
    """Keep raw evidence and fail closed for every finding or invalid response."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", type=Path, required=True, help="raw npm JSON evidence destination"
    )
    options = parser.parse_args(argv)
    try:
        result = subprocess.run(
            ["npm", "audit", "--json"],
            cwd=Path(__file__).resolve().parents[1] / "frontend",
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        options.report.write_text(result.stdout, encoding="utf-8")
        if result.returncode not in (0, 1):
            raise ValueError(f"npm audit failed with exit code {result.returncode}")
        document = json.loads(result.stdout)
        decision = evaluate_report(document)
        if bool(document["vulnerabilities"]) != bool(result.returncode):
            raise ValueError("npm audit status disagrees with its report")
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"Dependency audit could not establish a valid result: {error}")
        return 2
    if decision.blocked:
        print("Unaccepted findings:", json.dumps(decision.blocked))
        return 1
    print("Dependency audit satisfies the current policy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
