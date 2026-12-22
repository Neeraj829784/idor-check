"""Check the example and reject invalid or unsafe lab settings."""

from pathlib import Path

import pytest

from idor_check.config import load_config


def _valid_yaml() -> str:
    """Return a minimal valid config string. No inputs or expected errors."""
    return """
base_url: http://127.0.0.1:8000
allowed_hosts: ["127.0.0.1", "localhost"]
accounts:
  - name: account_1
    token: "account_1-token"
  - name: account_2
    token: "account_2-token"
cases:
  - path_template: /invoices/{id}
    resource_id: "1"
    owner: account_1
    is_public: false
"""


def test_host_in_allowed_hosts_is_accepted(tmp_path: Path) -> None:
    """Load a config with an allowed host. Return nothing or fail on rejection."""
    path = tmp_path / "config.yaml"
    path.write_text(_valid_yaml())
    settings = load_config(path)
    assert settings.base_url == "http://127.0.0.1:8000"


def test_host_not_in_allowed_hosts_is_rejected(tmp_path: Path) -> None:
    """Load a config with a disallowed host. Return nothing or fail on acceptance."""
    path = tmp_path / "config.yaml"
    path.write_text(
        _valid_yaml()
        .replace("127.0.0.1:8000", "192.168.1.1:8000")
        .replace(
            'allowed_hosts: ["127.0.0.1", "localhost"]',
            'allowed_hosts: ["127.0.0.1"]',
        )
    )
    with pytest.raises(ValueError, match="allowed_hosts"):
        load_config(path)


def test_path_template_without_id_is_rejected(tmp_path: Path) -> None:
    """Use a template missing the placeholder. Return nothing or fail on acceptance."""
    path = tmp_path / "config.yaml"
    path.write_text(_valid_yaml().replace("/invoices/{id}", "/invoices/1"))
    with pytest.raises(ValueError, match="path_template"):
        load_config(path)


@pytest.mark.parametrize(
    "replacement", ["https://example.org", "http://example.org", "http://lab.test/"]
)
def test_only_http_and_valid_host_is_accepted(tmp_path: Path, replacement: str) -> None:
    """Try an unsupported scheme or malformed URL. Fail the test if accepted."""
    # Non-HTTP schemes and malformed addresses must be rejected before credentials are read.
    example = _valid_yaml()
    path = tmp_path / "config.yaml"
    path.write_text(example.replace("http://127.0.0.1:8000", replacement))
    with pytest.raises(ValueError, match="http|host"):
        load_config(path)


@pytest.mark.parametrize(
    "contents",
    ["[", "cases: []", "base_url: http://127.0.0.1:8000\ncases: []"],
)
def test_broken_or_empty_config_explains_the_fix(tmp_path: Path, contents: str) -> None:
    """Load invalid contents in a temp directory. Fail if accepted, else return nothing."""
    # An empty test run could misleadingly suggest that every check passed.
    path = tmp_path / "config.yaml"
    path.write_text(contents)
    with pytest.raises(ValueError, match="Check|Invalid lab settings"):
        load_config(path)


def test_in_memory_lab_needs_explicit_opt_in(tmp_path: Path) -> None:
    """Load a temporary config without a flag. Fail on silent startup, else return nothing."""
    # Old configs should tell the user how to opt in instead of launching the bundled app.
    path = tmp_path / "config.yaml"
    path.write_text(
        _valid_yaml()
        .replace("base_url: http://127.0.0.1:8000", "base_url: http://lab.test")
        .replace("start_lab: true\n", "")
    )
    # Without start_lab the http://lab.test host is not in allowed_hosts by default.
    with pytest.raises(ValueError, match="allowed_hosts"):
        load_config(path)


def test_allowed_hosts_can_authorize_lab_test(tmp_path: Path) -> None:
    """Allow the in-memory URL explicitly. Return nothing or fail on rejection."""
    path = tmp_path / "config.yaml"
    path.write_text(
        _valid_yaml()
        .replace("base_url: http://127.0.0.1:8000", "base_url: http://lab.test")
        .replace(
            'allowed_hosts: ["127.0.0.1", "localhost"]',
            'allowed_hosts: ["lab.test"]',
        )
    )
    settings = load_config(path)
    assert settings.base_url == "http://lab.test"
