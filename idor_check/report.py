"""Publish only non-sensitive lab results to the terminal and report.json."""

import json
from pathlib import Path

from idor_check.checker import other_user
from idor_check.config import InvoiceCase


def result_row(case: InvoiceCase, verdict: str) -> dict[str, str]:
    """Return display fields for one validated case and verdict. No expected errors."""
    # Omit secrets entirely. Serializing a response might include its authorization header
    # or private invoice data, both of which would make the report unsafe to share.
    visibility = "private"
    if case.public:
        visibility = "public"
    return {
        "invoice": str(case.invoice_id),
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

    print("Invoice  Owner   Other   Visibility  Result")
    print("-------  ------  ------  ----------  --------------")
    for row in rows:
        print(
            f"{row['invoice']:<7}  {row['owner']:<6}  {row['other']:<6}  "
            f"{row['visibility']:<10}  {row['result']}"
        )
    print(f"Potential IDOR findings: {findings} (report.json)")
