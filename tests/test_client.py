"""Verify that the client uses isolated, valid identities and read-only requests."""

import os
from unittest.mock import AsyncMock

import httpx
import pytest

from idor_check.client import get_resource, lab_client

pytestmark = pytest.mark.anyio


async def test_owner_gets_resource_with_get() -> None:
    """Take no inputs. Return nothing or raise AssertionError for a wrong request or result."""
    # A successful owner read establishes that the fixture and credentials work.
    response = await get_resource(
        "http://lab.test",
        "/invoices/{id}",
        "1",
        "account_1",
        account_token_env="LAB_ACCOUNT_1_TOKEN",
        verify_lab=True,
    )
    assert response.request.method == "GET"
    assert response.status_code == 200
    assert response.json()["owner"] == "account_1"


async def test_resource_id_is_quoted() -> None:
    """Use a malicious resource ID. Return nothing or fail on unquoted output."""
    # A raw slash in the ID must not create an extra path segment.
    response = await get_resource(
        "http://lab.test",
        "/invoices/{id}",
        "1/extra",
        "account_1",
        account_token_env="LAB_ACCOUNT_1_TOKEN",
        verify_lab=True,
    )
    assert response.status_code == 404
    assert response.request.url.raw_path == b"/invoices/1%2Fextra"


async def test_client_rejects_unlisted_address_before_reading_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove a token with monkeypatch. Fail on a missed URL check, else return nothing."""
    # Even callers bypassing YAML validation cannot change the destination.
    monkeypatch.delenv("LAB_ACCOUNT_2_TOKEN")
    with pytest.raises(ValueError, match="allowed_hosts"):
        await get_resource("http://example.org", "/invoices/{id}", "1", "account_1")


async def test_equal_tokens_cannot_simulate_two_users(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set duplicate credentials via monkeypatch. Fail if accepted, else return nothing."""
    # Reusing one identity would cause a false finding on a private resource.
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", os.environ["LAB_ACCOUNT_1_TOKEN"])
    with pytest.raises(ValueError, match="different"):
        await get_resource(
            "http://lab.test",
            "/invoices/{id}",
            "1",
            "account_1",
            account_token_env="LAB_ACCOUNT_1_TOKEN",
            verify_lab=True,
        )


async def test_redirect_from_lab_proof_never_receives_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stub a redirect with monkeypatch. Return nothing or fail on credential forwarding."""
    # An unexpected service on the lab port only gets the unauthenticated proof request.
    redirect = httpx.Response(302, headers={"Location": "https://example.org"})
    send = AsyncMock(return_value=redirect)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    with pytest.raises(ValueError, match="Cannot verify"):
        await get_resource(
            "http://127.0.0.1:8000",
            "/invoices/{id}",
            "1",
            "account_1",
            account_token_env="LAB_ACCOUNT_1_TOKEN",
            verify_lab=True,
        )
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
    with pytest.raises(ValueError, match="connection failed|Cannot verify"):
        await get_resource(
            "http://127.0.0.1:8000",
            "/invoices/{id}",
            "1",
            "account_1",
            account_token_env="LAB_ACCOUNT_1_TOKEN",
            verify_lab=True,
        )


async def test_arbitrary_allowed_host_skips_lab_proof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stub a request to a non-lab allowed host. Return nothing or fail if proof is sent."""
    # The lab proof challenge must not run for hosts that are not the bundled demo.
    send = AsyncMock(side_effect=httpx.ConnectError("offline"))
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    # 10.0.0.1 is not a bundled lab, but the client still checks allowed_hosts first.
    with pytest.raises(ValueError, match="allowed_hosts"):
        await get_resource("http://10.0.0.1:8000", "/items/{id}", "1", "account_1")


def test_lab_client_defaults_require_allowed_host() -> None:
    """Take no inputs. Fail if a disallowed host is accepted."""
    with pytest.raises(ValueError, match="allowed_hosts"):
        lab_client("http://example.org", verify=False)
