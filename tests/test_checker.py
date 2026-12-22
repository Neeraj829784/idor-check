"""Test the decision table with synthetic lab responses."""

from unittest.mock import AsyncMock

import httpx
import pytest

from idor_check import checker
from idor_check.config import Case

pytestmark = pytest.mark.anyio
private_case = Case(
    path_template="/invoices/{id}", resource_id="1", owner="alice", is_public=False
)
invoice = {"owner": "alice", "amount": 42}


async def test_other_user_can_read_private_invoice_is_flagged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enable the flaw via monkeypatch. Return nothing or raise AssertionError if missed."""
    # Bob sees the exact invoice Alice owns.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    # lab_tokens must be set before the in-memory app validates the proof challenge.
    monkeypatch.setenv("LAB_ALICE_TOKEN", "alice-secret")
    monkeypatch.setenv("LAB_BOB_TOKEN", "bob-secret")
    assert (
        await checker.check_case(
            "http://lab.test",
            private_case,
            account_token_envs={"alice": "alice-secret", "bob": "bob-secret"},
        )
        == "potential_idor"
    )


async def test_public_invoice_is_expected_to_match(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take no inputs. Return nothing or raise AssertionError on a false positive."""
    # Public sharing takes priority over matching content.
    monkeypatch.setenv("LAB_ALICE_TOKEN", "alice-secret")
    monkeypatch.setenv("LAB_BOB_TOKEN", "bob-secret")
    public_case = Case(
        path_template="/invoices/{id}", resource_id="3", owner="alice", is_public=True
    )
    assert (
        await checker.check_case(
            "http://lab.test",
            public_case,
            account_token_envs={"alice": "alice-secret", "bob": "bob-secret"},
        )
        == "pass"
    )


async def test_owner_failure_stops_before_other_user_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fake an owner denial with monkeypatch. Return nothing or raise AssertionError."""
    # No second request can repair a missing baseline.
    read = AsyncMock(return_value=httpx.Response(404))
    monkeypatch.setattr(checker, "get_resource", read)
    assert (
        await checker.check_case(
            "http://lab.test",
            private_case,
            account_token_envs={"alice": "aaaaa", "bob": "bbbbb"},
        )
        == "inconclusive"
    )
    read.assert_awaited_once_with(
        "http://lab.test",
        "/invoices/{id}",
        "1",
        "alice",
        account_token="aaaaa",
        verify_lab=False,
        allowed_hosts=None,
        account_token_envs={"alice": "aaaaa", "bob": "bbbbb"},
    )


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
    monkeypatch.setattr(checker, "get_resource", AsyncMock(side_effect=responses))
    assert (
        await checker.check_case(
            "http://lab.test",
            private_case,
            account_token_envs={"alice": "aaaaa", "bob": "bbbbb"},
        )
        == expected
    )


async def test_wrong_owner_cannot_establish_a_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the mode via monkeypatch. Return nothing or fail on a misleading verdict."""
    # Bob can read invoice 1 here, but his response is not a valid owner baseline.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    wrong_owner = Case(
        path_template="/invoices/{id}", resource_id="1", owner="bob", is_public=False
    )
    assert (
        await checker.check_case(
            "http://lab.test",
            wrong_owner,
            account_token_envs={"alice": "aaaaa", "bob": "bbbbb"},
        )
        == "inconclusive"
    )
