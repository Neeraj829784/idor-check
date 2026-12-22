"""Check the example and reject invalid or unsafe lab settings."""

from pathlib import Path

import pytest

from idor_check.config import load_config


def test_example_has_two_private_invoices_and_one_public_control() -> None:
    """Read the example. Return nothing or raise AssertionError for unexpected visibility."""
    # The public control lets us distinguish expected sharing from a leak.
    settings = load_config(Path("config.example.yaml"))
    assert [case.public for case in settings.cases] == [False, False, True]


@pytest.mark.parametrize(
    "replacement", ["https://example.org", "http://lab.test.example.org", "http://lab.test/"]
)
def test_only_exact_lab_address_is_accepted(tmp_path: Path, replacement: str) -> None:
    """Try an address in a temporary file. Fail the test if accepted, else return nothing."""
    # A lookalike name must never be treated as the lab.
    example = Path("config.example.yaml").read_text()
    path = tmp_path / "config.yaml"
    path.write_text(example.replace("http://lab.test", replacement))
    with pytest.raises(ValueError, match="http://lab.test"):
        load_config(path)


@pytest.mark.parametrize("contents", ["[", "cases: []", "base_url: http://lab.test\ncases: []"])
def test_broken_or_empty_config_explains_the_fix(tmp_path: Path, contents: str) -> None:
    """Load invalid contents in a temp directory. Fail if accepted, else return nothing."""
    # An empty test run could misleadingly suggest that every check passed.
    path = tmp_path / "config.yaml"
    path.write_text(contents)
    with pytest.raises(ValueError, match="Check|Use"):
        load_config(path)


def test_in_memory_lab_needs_explicit_opt_in(tmp_path: Path) -> None:
    """Load a temporary config without a flag. Fail on silent startup, else return nothing."""
    # Old configs should tell the user how to opt in instead of launching the bundled app.
    example = Path("config.example.yaml").read_text()
    path = tmp_path / "config.yaml"
    path.write_text(example.replace("start_lab: true", ""))
    with pytest.raises(ValueError, match="start_lab: true"):
        load_config(path)


def test_uvicorn_address_cannot_enable_in_memory_lab(tmp_path: Path) -> None:
    """Read conflicting settings from a temp file. Return nothing or fail if accepted."""
    # An explicit Uvicorn URL should never run against a different lab.
    example = Path("config.uvicorn.yaml").read_text()
    path = tmp_path / "config.yaml"
    path.write_text(example.replace("start_lab: false", "start_lab: true"))
    with pytest.raises(ValueError, match="in-memory"):
        load_config(path)


def test_unlisted_lab_port_is_rejected(tmp_path: Path) -> None:
    """Try a restricted config in a temp directory. Fail if accepted, else return nothing."""
    # Allowing one lab address cannot authorize the other address.
    path = tmp_path / "config.yaml"
    example = Path("config.uvicorn.yaml").read_text()
    path.write_text(example + "\nallowed_hosts: ['localhost:9000']\n")
    with pytest.raises(ValueError, match="Add 127.0.0.1:8000 to allowed_hosts"):
        load_config(path)
