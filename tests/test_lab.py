"""Exercise authentication and authorization in the fake API."""

import os

import pytest
from fastapi.testclient import TestClient

from lab.app import app


@pytest.mark.parametrize(
    "mode, number, expected",
    [("secure", 1, 403), ("secure", 2, 200), ("secure", 3, 200), ("vulnerable", 1, 200)],
)
def test_bob_reads_invoices_by_mode(
    monkeypatch: pytest.MonkeyPatch, mode: str, number: int, expected: int
) -> None:
    """Use a mode, ID and status. Return nothing or raise AssertionError on mismatch."""
    # Bob owns invoice 2 and can always see the public invoice 3.
    monkeypatch.setenv("LAB_MODE", mode)
    headers = {"Authorization": "Bearer " + os.environ["LAB_BOB_TOKEN"]}
    with TestClient(app) as client:
        assert client.get(f"/invoices/{number}", headers=headers).status_code == expected


def test_vulnerable_mode_still_requires_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set vulnerable mode via monkeypatch. Return nothing or raise AssertionError on access."""
    # Disabling ownership checks must leave authentication in place.
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    with TestClient(app) as client:
        assert client.get("/invoices/1").status_code == 401
