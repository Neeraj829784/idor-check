"""Test the decision table with synthetic lab responses."""

from unittest.mock import AsyncMock

import httpx
import pytest

from idor_check import checker
from idor_check.config import InvoiceCase

pytestmark = pytest.mark.anyio
private_case = InvoiceCase(invoice_id=1, owner="alice", public=False)
invoice = {"owner": "alice", "amount": 42}


async def test_other_user_can_read_private_invoice_is_flagged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enable the flaw via monkeypatch. Return nothing or raise AssertionError if missed."""
    # Bob sees the exact invoice Alice owns.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    assert await checker.check_case("http://lab.test", private_case) == "potential_idor"


async def test_public_invoice_is_expected_to_match() -> None:
    """Take no inputs. Return nothing or raise AssertionError on a false positive."""
    # Public sharing takes priority over matching content.
    public_case = InvoiceCase(invoice_id=3, owner="alice", public=True)
    assert await checker.check_case("http://lab.test", public_case) == "pass"


async def test_owner_failure_stops_before_other_user_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fake an owner denial with monkeypatch. Return nothing or raise AssertionError."""
    # No second request can repair a missing baseline.
    read = AsyncMock(return_value=httpx.Response(404))
    monkeypatch.setattr(checker, "get_invoice", read)
    assert await checker.check_case("http://lab.test", private_case) == "inconclusive"
    read.assert_awaited_once_with("http://lab.test", 1, "alice")


@pytest.mark.parametrize(
    "status, expected",
    [(401, "pass"), (403, "pass"), (404, "pass"), (500, "inconclusive"), (200, "inconclusive")],
)
async def test_denials_pass_but_errors_and_different_data_are_inconclusive(
    monkeypatch: pytest.MonkeyPatch, status: int, expected: str
) -> None:
    """Stub the second status via monkeypatch. Return nothing or fail on verdict mismatch."""
    # A different payload on success cannot establish that Alice's invoice was returned.
    responses = [httpx.Response(200, json=invoice), httpx.Response(status, json={"amount": 0})]
    monkeypatch.setattr(checker, "get_invoice", AsyncMock(side_effect=responses))
    assert await checker.check_case("http://lab.test", private_case) == expected


async def test_wrong_owner_cannot_establish_a_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the mode via monkeypatch. Return nothing or fail on a misleading verdict."""
    # Bob can read invoice 1 here, but his response is not a valid owner baseline.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    wrong_owner = InvoiceCase(invoice_id=1, owner="bob", public=False)
    assert await checker.check_case("http://lab.test", wrong_owner) == "inconclusive"
