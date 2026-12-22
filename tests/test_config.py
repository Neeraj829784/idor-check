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
