"""Verify that the lab client uses isolated, valid identities and read-only requests."""

import os

import pytest

from idor_check.client import get_invoice

pytestmark = pytest.mark.anyio


async def test_owner_gets_invoice_with_get() -> None:
    """Take no inputs. Return nothing or raise AssertionError for a wrong request or result."""
    # A successful owner read establishes that the fixture and credentials work.
    response = await get_invoice("http://lab.test", 1, "alice")
    assert response.request.method == "GET"
    assert response.status_code == 200
    assert response.json()["owner"] == "alice"


async def test_client_rejects_unlisted_address_before_reading_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove a token with monkeypatch. Fail on a missed URL check, else return nothing."""
    # Even callers bypassing YAML validation cannot change the destination.
    monkeypatch.delenv("LAB_BOB_TOKEN")
    with pytest.raises(ValueError, match="address"):
        await get_invoice("http://lab.test.example.org", 1, "alice")


async def test_equal_tokens_cannot_simulate_two_users(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set duplicate credentials via monkeypatch. Fail if accepted, else return nothing."""
    # Reusing one identity would cause a false finding on a private invoice.
    monkeypatch.setenv("LAB_BOB_TOKEN", os.environ["LAB_ALICE_TOKEN"])
    with pytest.raises(ValueError, match="different"):
        await get_invoice("http://lab.test", 1, "alice")
