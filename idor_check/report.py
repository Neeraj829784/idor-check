"""Publish only non-sensitive results to the terminal and report.json."""

import json
from pathlib import Path

from idor_check.checker import other_user
from idor_check.config import Case


def result_row(case: Case, verdict: str) -> dict[str, str]:
    """Return display fields for one validated case and verdict. No expected errors."""
    # Omit secrets entirely. Serializing a response might include its authorization header
    # or private resource data, both of which would make the report unsafe to share.
    visibility = "private"
    if case.is_public:
        visibility = "public"
    return {
        "path": case.path_template.format(id=case.resource_id),
        "owner": case.owner,
        "other": other_user(case.owner),
        "visibility": visibility,
        "result": verdict,
    }


def write_report(rows: list[dict[str, str]]) -> None:
    """Save and display result rows. Return nothing or raise OSError if writing fails."""
    findings = 0
    for row in rows:
        if row["result"] == "potential_idor":
            findings += 1
    report = {"findings": findings, "cases": rows}
    Path("report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("Path                Owner   Other   Visibility  Result")
    print("------------------  ------  ------  ----------  --------------")
    for row in rows:
        print(
            f"{row['path']:<18}  {row['owner']:<6}  {row['other']:<6}  "
            f"{row['visibility']:<10}  {row['result']}"
        )
    print(f"Potential IDOR findings: {findings} (report.json)")


def write_matrix_report(
    summaries: list[dict[str, object]],
    flat_rows: list[dict[str, str]],
) -> None:
    """Save and display grouped matrix summaries plus flat details."""
    findings = sum(int(summary.get("potential_idor", 0)) for summary in summaries)
    report = {"findings": findings, "summaries": summaries, "cases": flat_rows}
    Path("report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("Path                Owner   Public  Total  Pass  Flagged  Inconclusive")
    print("------------------  ------  ------  -----  ----  -------  ------------")
    for summary in summaries:
        print(
            f"{summary['path']:<18}  "
            f"{summary['owner']:<6}  "
            f"{str(summary['is_public']):<6}  "
            f"{summary['total']:<5}  "
            f"{summary['pass']:<4}  "
            f"{summary['potential_idor']:<7}  "
            f"{summary['inconclusive']}"
        )
    print(f"Potential IDOR findings: {findings} (report.json)")
