"""Test the discover CLI command."""

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from idor_check.cli import app


def _config_with_discovery() -> str:
    """Return a YAML config that uses list_path for discovery."""
    return """
start_lab: true
base_url: http://lab.test
allowed_hosts: [lab.test]
accounts:
  - name: account_1
    token_env: LAB_ACCOUNT_1_TOKEN
  - name: account_2
    token_env: LAB_ACCOUNT_2_TOKEN
cases:
  - path_template: /invoices/{id}
    is_public: false
    list_path: /invoices
"""


def test_discover_writes_expanded_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The discover command fills owner and resource_id from the lab list endpoint."""
    monkeypatch.setenv("LAB_MODE", "secure")
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
    config = tmp_path / "config.yaml"
    config.write_text(_config_with_discovery(), encoding="utf-8")
    out = tmp_path / "cases.yaml"

    result = CliRunner().invoke(app, ["discover", str(config), "--out", str(out)])

    assert result.exit_code == 0
    data = yaml.safe_load(out.read_text())
    cases = data["cases"]
    pairs = {(case["owner"], case["resource_id"]) for case in cases}
    expected = {("account_1", "1"), ("account_1", "3"), ("account_2", "2"), ("account_2", "3")}
    assert pairs == expected


def test_discover_keeps_hand_written_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hand-written cases without list_path are copied through unchanged."""
    monkeypatch.setenv("LAB_MODE", "secure")
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
    config = tmp_path / "config.yaml"
    config.write_text(
        _config_with_discovery()
        + "  - path_template: /invoices/{id}\n"
        + "    resource_id: '99'\n"
        + "    owner: account_1\n"
        + "    is_public: false\n",
        encoding="utf-8",
    )
    out = tmp_path / "cases.yaml"

    result = CliRunner().invoke(app, ["discover", str(config), "--out", str(out)])

    assert result.exit_code == 0
    data = yaml.safe_load(out.read_text())
    hand_written = [
        case
        for case in data["cases"]
        if case.get("resource_id") == "99" and case["owner"] == "account_1"
    ]
    assert len(hand_written) == 1


def test_discover_reports_config_errors(tmp_path: Path) -> None:
    """A config with incomplete cases and no list_path exits with an error."""
    config = tmp_path / "config.yaml"
    config.write_text(
        """
start_lab: true
base_url: http://lab.test
allowed_hosts: [lab.test]
accounts:
  - name: account_1
    token: account_1-secret
  - name: account_2
    token: account_2-secret
cases:
  - path_template: /invoices/{id}
""",
        encoding="utf-8",
    )
    out = tmp_path / "cases.yaml"

    result = CliRunner().invoke(app, ["discover", str(config), "--out", str(out)])

    assert result.exit_code == 1
    assert "list_path" in result.output
    assert out.exists() is False
