"""Check command output and error handling without exposing credentials."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from idor_check.cli import app


def test_reports_omit_tokens_and_resource_contents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run in a temp directory via monkeypatch. Return nothing or fail on sensitive output."""
    # Console and disk reports may both be shared outside the lab.
    config = Path("config.example.yaml").resolve()
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["run", str(config)])
    assert result.exit_code == 0
    report = Path("report.json").read_text()
    assert json.loads(report)["findings"] == 0
    assert "Visibility" in result.output
    for field in ("LAB_ACCOUNT_1_TOKEN", "LAB_ACCOUNT_2_TOKEN"):
        assert os.environ[field] not in result.output + report
    assert "amount" not in result.output + report


def test_missing_credentials_explain_how_to_fix_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove a lab credential via monkeypatch. Return nothing or fail on a bad diagnostic."""
    # Configuration errors must not appear as a successful run with zero findings.
    monkeypatch.delenv("LAB_ACCOUNT_2_TOKEN")
    result = CliRunner().invoke(app, ["run", "config.example.yaml"])
    assert result.exit_code == 1
    assert "LAB_ACCOUNT_2_TOKEN" in result.output or "token" in result.output.lower()
    assert os.environ["LAB_ACCOUNT_1_TOKEN"] not in result.output


def test_mistyped_mode_stops_with_valid_choices(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set a typo via monkeypatch. Return nothing or fail if the CLI accepts it."""
    # A typo must never silently change which access policy we exercise.
    monkeypatch.setenv("LAB_MODE", "secur")
    result = CliRunner().invoke(app, ["run", "config.example.yaml"])
    assert result.exit_code == 1
    assert "secure or vulnerable" in result.output.lower()
