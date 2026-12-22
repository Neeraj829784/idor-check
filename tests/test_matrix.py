"""Test full cross-account matrix checking and request limits."""

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from idor_check.cli import app
from idor_check.config import load_config
from idor_check.matrix import RequestLimitReached, run_matrix

pytestmark = pytest.mark.anyio


def _matrix_config() -> str:
    """Return a YAML config with three accounts and four hand-written cases."""
    return """
start_lab: true
base_url: http://lab.test
allowed_hosts: [lab.test]
accounts:
  - name: account_1
    token_env: LAB_ACCOUNT_1_TOKEN
  - name: account_2
    token_env: LAB_ACCOUNT_2_TOKEN
  - name: account_3
    token_env: LAB_ACCOUNT_3_TOKEN
cases:
  - path_template: /invoices/{id}
    resource_id: '1'
    owner: account_1
    is_public: false
  - path_template: /invoices/{id}
    resource_id: '2'
    owner: account_2
    is_public: false
  - path_template: /invoices/{id}
    resource_id: '3'
    owner: account_1
    is_public: true
  - path_template: /invoices/{id}
    resource_id: '4'
    owner: account_3
    is_public: false
"""


def _seed_three_accounts_and_four_invoices(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set tokens and add a fourth invoice owned by account_3."""
    # Fixed tokens let the in-memory lab recognize all three accounts.
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
    monkeypatch.setenv("LAB_ACCOUNT_3_TOKEN", "account_3-secret")

    # The bundled lab only knows account_1 and account_2 by default.
    from lab import app as lab_app

    lab_app.invoices[4] = {"owner": "account_3", "amount": 99, "public": False}


async def test_matrix_finds_planted_bugs_in_vulnerable_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In vulnerable mode every non-owner read of a private resource is flagged."""
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    _seed_three_accounts_and_four_invoices(monkeypatch)

    config = load_config(_write_config(""))
    tokens = {
        "account_1": "account_1-secret",
        "account_2": "account_2-secret",
        "account_3": "account_3-secret",
    }
    summaries, rows = await run_matrix(config, tokens)

    flagged = [row for row in rows if row["result"] == "potential_idor"]
    # Private invoices 1, 2 and 4 each have two non-owner readers.
    assert len(flagged) == 6
    public_pass = [row for row in rows if row["result"] == "pass"]
    # Public invoice 3 is intentionally accessible to both other accounts.
    assert len(public_pass) == 2


async def test_matrix_passes_in_secure_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In secure mode private resources are denied by every non-owner."""
    monkeypatch.setenv("LAB_MODE", "secure")
    _seed_three_accounts_and_four_invoices(monkeypatch)

    config = load_config(_write_config(""))
    tokens = {
        "account_1": "account_1-secret",
        "account_2": "account_2-secret",
        "account_3": "account_3-secret",
    }
    summaries, rows = await run_matrix(config, tokens)

    flagged = [row for row in rows if row["result"] == "potential_idor"]
    assert len(flagged) == 0
    passes = [row for row in rows if row["result"] == "pass"]
    # Three private resources with two non-owners each, plus public invoice 3.
    assert len(passes) == 8


async def test_matrix_stops_when_limit_is_too_low(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A small max_requests raises RequestLimitReached before any request is sent."""
    _seed_three_accounts_and_four_invoices(monkeypatch)

    config = load_config(_write_config("max_requests: 2\n"))
    tokens = {
        "account_1": "account_1-secret",
        "account_2": "account_2-secret",
        "account_3": "account_3-secret",
    }

    with pytest.raises(RequestLimitReached):
        await run_matrix(config, tokens)


def test_cli_matrix_command_reports_grouped_summaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The --matrix CLI flag writes grouped summaries and respects the limit."""
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    _seed_three_accounts_and_four_invoices(monkeypatch)

    config = tmp_path / "config.yaml"
    config.write_text(_matrix_config(), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(app, ["run", str(config), "--matrix"])

    assert result.exit_code == 0
    report = Path("report.json").read_text()
    data = yaml.safe_load(report)
    assert "summaries" in data
    assert len(data["summaries"]) == 4
    assert data["findings"] == 6


def test_cli_matrix_stops_on_request_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The --matrix flag exits with an error when the matrix exceeds max_requests."""
    _seed_three_accounts_and_four_invoices(monkeypatch)

    config = tmp_path / "config.yaml"
    config.write_text(_matrix_config() + "max_requests: 2\n", encoding="utf-8")

    result = CliRunner().invoke(app, ["run", str(config), "--matrix"])

    assert result.exit_code == 1
    assert "max_requests" in result.output


def _write_config(overrides: str) -> Path:
    """Write a temporary config file and return its path."""
    import tempfile

    text = _matrix_config() + overrides
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as handle:
        handle.write(text)
        return Path(handle.name)
