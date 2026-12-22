"""Verify that the lab client uses isolated, valid identities and read-only requests."""

import os
from unittest.mock import AsyncMock

import httpx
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


async def test_redirect_from_lab_proof_never_receives_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stub a redirect with monkeypatch. Return nothing or fail on credential forwarding."""
    # An unexpected service on the lab port only gets the unauthenticated proof request.
    redirect = httpx.Response(302, headers={"Location": "https://example.org"})
    send = AsyncMock(return_value=redirect)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    with pytest.raises(ValueError, match="Cannot verify"):
        await get_invoice("http://127.0.0.1:8000", 1, "alice")
    send.assert_awaited_once()
    request = send.await_args.args[0]
    assert request.method == "GET"
    assert request.url.path == "/_lab/proof"
    assert "Authorization" not in request.headers


async def test_uvicorn_unavailable_does_not_start_in_memory_lab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate an offline lab. Return nothing or fail if the CLI silently switches apps."""
    # Connection problems should give a useful error instead of a misleading pass.
    send = AsyncMock(side_effect=httpx.ConnectError("offline"))
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    with pytest.raises(ValueError, match="Check that Uvicorn is running"):
        await get_invoice("http://127.0.0.1:8000", 1, "alice")
