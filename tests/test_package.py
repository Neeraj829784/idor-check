"""Check that both halves of the teaching project are installed."""

from importlib.metadata import distribution


def test_distribution_includes_checker_and_lab() -> None:
    """Take no inputs and return nothing. Missing package metadata or modules fail the test."""
    # A fresh install needs the fake API alongside the checker.
    import idor_check
    import lab

    assert distribution("idor-check").name == "idor-check"
    assert idor_check.__file__
    assert lab.__file__
