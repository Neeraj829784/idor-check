"""Exercise the in-memory orders demo with three distinct owners."""

import pytest
from typer.testing import CliRunner

from idor_check.cli import app
from lab.orders import compare_order, owners


@pytest.mark.anyio
@pytest.mark.parametrize(
    "mode,expected", [("secure", "pass"), ("vulnerable", "potential_idor")]
)
async def test_each_order_compares_both_non_owners(
    monkeypatch: pytest.MonkeyPatch, mode: str, expected: str
) -> None:
    """Select a mode and expected verdict. Return nothing or fail on incorrect comparisons."""
    # Each seeded user owns one order and should be a reader on the other two.
    monkeypatch.setenv("LAB_MODE", mode)
    for number, owner in enumerate(owners, start=1):
        rows = await compare_order(number, list(owners))
        assert len(rows) == 2
        assert {row["other"] for row in rows} == set(owners) - {owner}
        for row in rows:
            assert row["owner"] == owner
            assert row["result"] == expected


def test_orders_command_prints_two_lines_per_path() -> None:
    """Run the demo without arguments. Return nothing or fail if comparisons are missing."""
    # The standalone demo exercises a non-invoice endpoint.
    result = CliRunner().invoke(app, ["orders-demo"])
    assert result.exit_code == 0
    for number in (1, 2, 3):
        assert result.output.count(f"/orders/{number}") == 2
