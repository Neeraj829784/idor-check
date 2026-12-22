"""Run the installed console command against both modes of the bundled lab."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "mode, expected_results, findings",
    [
        ("secure", ["pass", "pass", "pass"], 0),
        ("vulnerable", ["potential_idor", "potential_idor", "pass"], 2),
    ],
)
def test_installed_command_reports_only_exposed_private_invoices(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    expected_results: list[str],
    findings: int,
) -> None:
    """Run in a temp dir with the given mode. Return nothing or fail on unexpected results."""
    # The same users, config and public control must work in both modes.
    monkeypatch.setenv("LAB_MODE", mode)
    command = Path(sys.executable).with_name("idor-check")
    config = Path("config.example.yaml").resolve()
    result = subprocess.run(
        [command, "run", config], cwd=tmp_path, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == 0, result.stderr
    assert f"Invoice lab ({mode})" in result.stdout
    assert result.stdout.count("potential_idor") == findings
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["findings"] == findings
    assert [row["result"] for row in report["cases"]] == expected_results
