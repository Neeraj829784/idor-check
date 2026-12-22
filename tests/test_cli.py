"""Check command output and error handling without exposing credentials."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from idor_check.cli import app


def test_reports_omit_tokens_and_invoice_contents(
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
    for field in ("LAB_ALICE_TOKEN", "LAB_BOB_TOKEN"):
        assert os.environ[field] not in result.output + report
    assert "amount" not in result.output + report


def test_missing_credentials_explain_how_to_fix_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove a lab credential via monkeypatch. Return nothing or fail on a bad diagnostic."""
    # Configuration errors must not appear as a successful run with zero findings.
    monkeypatch.delenv("LAB_BOB_TOKEN")
    result = CliRunner().invoke(app, ["run", "config.example.yaml"])
    assert result.exit_code == 1
    assert "LAB_BOB_TOKEN" in result.output
    assert os.environ["LAB_ALICE_TOKEN"] not in result.output
