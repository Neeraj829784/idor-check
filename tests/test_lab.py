"""Exercise authentication and authorization in the fake API."""

import os

import httpx
import pytest

from lab.app import app


@pytest.mark.parametrize(
    "mode, number, expected",
    [("secure", 1, 403), ("secure", 2, 200), ("secure", 3, 200), ("vulnerable", 1, 200)],
)
@pytest.mark.anyio
async def test_account_2_reads_invoices_by_mode(
    monkeypatch: pytest.MonkeyPatch, mode: str, number: int, expected: int
) -> None:
    """Use a mode, ID and status. Return nothing or raise AssertionError on mismatch."""
    # Account_2 owns invoice 2 and can always see the public invoice 3.
    monkeypatch.setenv("LAB_MODE", mode)
    headers = {"Authorization": "Bearer " + os.environ["LAB_ACCOUNT_2_TOKEN"]}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://lab.test") as client:
        response = await client.get(f"/invoices/{number}", headers=headers)
        assert response.status_code == expected


@pytest.mark.anyio
async def test_vulnerable_mode_still_requires_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set vulnerable mode via monkeypatch. Return nothing or raise AssertionError on access."""
    # Disabling ownership checks must leave authentication in place.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://lab.test") as client:
        response = await client.get("/invoices/1")
        assert response.status_code == 401
