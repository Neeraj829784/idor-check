"""Test the decision table with synthetic lab responses."""

from unittest.mock import AsyncMock

import httpx
import pytest

from idor_check import checker
from idor_check.config import Case

pytestmark = pytest.mark.anyio
private_case = Case(
    path_template="/invoices/{id}", resource_id="1", owner="account_1", is_public=False
)
invoice = {"owner": "account_1", "amount": 42}


async def test_other_user_can_read_private_invoice_is_flagged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enable the flaw via monkeypatch. Return nothing or raise AssertionError if missed."""
    # Account_2 sees the exact invoice Account_1 owns.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    # lab_tokens must be set before the in-memory app validates the proof challenge.
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
    assert (
        await checker.check_case(
            "http://lab.test",
            private_case,
            account_token_envs={
                "account_1": "account_1-secret",
                "account_2": "account_2-secret",
            },
        )
        == "potential_idor"
    )


async def test_public_invoice_is_expected_to_match(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take no inputs. Return nothing or raise AssertionError on a false positive."""
    # Public sharing takes priority over matching content.
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", "account_1-secret")
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", "account_2-secret")
    public_case = Case(
        path_template="/invoices/{id}", resource_id="3", owner="account_1", is_public=True
    )
    assert (
        await checker.check_case(
            "http://lab.test",
            public_case,
            account_token_envs={
                "account_1": "account_1-secret",
                "account_2": "account_2-secret",
            },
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
            account_token_envs={"account_1": "aaaaa", "account_2": "bbbbb"},
        )
        == "inconclusive"
    )
    read.assert_awaited_once_with(
        "http://lab.test",
        "/invoices/{id}",
        "1",
        "account_1",
        account_token="aaaaa",
        verify_lab=False,
        allowed_hosts=None,
        account_token_envs={"account_1": "aaaaa", "account_2": "bbbbb"},
    )


@pytest.mark.parametrize(
    "status, expected",
    [(401, "pass"), (403, "pass"), (404, "pass"), (500, "inconclusive"), (200, "inconclusive")],
)
async def test_denials_pass_but_errors_and_different_data_are_inconclusive(
    monkeypatch: pytest.MonkeyPatch, status: int, expected: str
) -> None:
    """Stub the second status via monkeypatch. Return nothing or fail on verdict mismatch."""
    # A different payload on success cannot establish that Account_1's invoice was returned.
    responses = [httpx.Response(200, json=invoice), httpx.Response(status, json={"amount": 0})]
    monkeypatch.setattr(checker, "get_resource", AsyncMock(side_effect=responses))
    assert (
        await checker.check_case(
            "http://lab.test",
            private_case,
            account_token_envs={"account_1": "aaaaa", "account_2": "bbbbb"},
        )
        == expected
    )


async def test_wrong_owner_cannot_establish_a_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the mode via monkeypatch. Return nothing or fail on a misleading verdict."""
    # Account_2 can read invoice 1 here, but his response is not a valid owner baseline.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    wrong_owner = Case(
        path_template="/invoices/{id}", resource_id="1", owner="account_2", is_public=False
    )
    assert (
        await checker.check_case(
            "http://lab.test",
            wrong_owner,
            account_token_envs={"account_1": "aaaaa", "account_2": "bbbbb"},
        )
        == "inconclusive"
    )
