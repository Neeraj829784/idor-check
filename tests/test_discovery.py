"""Test ID discovery from list endpoints against the bundled lab."""

import os

import pytest

from idor_check.discovery import discover_owned_ids

pytestmark = pytest.mark.anyio


async def test_alice_discovers_owned_invoice_ids() -> None:
    """Alice lists invoices and gets the IDs she owns plus public ones."""
    ids = await discover_owned_ids(
        "http://lab.test",
        "/invoices",
        "alice",
        os.environ["LAB_ALICE_TOKEN"],
    )
    assert sorted(ids) == ["1", "3"]


async def test_bob_discovers_owned_invoice_ids() -> None:
    """Bob lists invoices and gets the IDs he owns plus public ones."""
    ids = await discover_owned_ids(
        "http://lab.test",
        "/invoices",
        "bob",
        os.environ["LAB_BOB_TOKEN"],
    )
    assert sorted(ids) == ["2", "3"]


async def test_discovery_uses_custom_id_field(monkeypatch: pytest.MonkeyPatch) -> None:
    """A custom id_field is read from each list item."""
    # The lab only exposes "id" by default, so we temporarily change the data
    # shape to exercise the configurable field name.
    from lab import app as lab_app

    original = lab_app.invoices.copy()
    try:
        lab_app.invoices = {
            1: {"owner": "alice", "amount": 42, "public": False, "invoice_id": "a1"},
            2: {"owner": "bob", "amount": 75, "public": False, "invoice_id": "b2"},
        }
        ids = await discover_owned_ids(
            "http://lab.test",
            "/invoices",
            "alice",
            os.environ["LAB_ALICE_TOKEN"],
            id_field="invoice_id",
        )
        assert ids == ["a1"]
    finally:
        lab_app.invoices = original


async def test_discovery_rejects_non_array_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """A list endpoint returning an object raises ValueError."""
    # Stub the client so we can return a non-array JSON body without relying on
    # a real endpoint that might reject the request for unrelated reasons.

    async def fake_get_resource(*args: object, **kwargs: object) -> object:
        class FakeResponse:
            is_success = True

            def json(self) -> dict[str, str]:
                return {"not": "an array"}

        return FakeResponse()

    monkeypatch.setattr("idor_check.discovery.get_resource", fake_get_resource)

    with pytest.raises(ValueError, match="JSON array"):
        await discover_owned_ids(
            "http://lab.test",
            "/invoices",
            "alice",
            os.environ["LAB_ALICE_TOKEN"],
        )
