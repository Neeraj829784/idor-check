"""Test ID discovery from list endpoints against the bundled lab."""

import os

import pytest

from idor_check.discovery import discover_owned_ids

pytestmark = pytest.mark.anyio


async def test_account_1_discovers_owned_invoice_ids() -> None:
    """Account_1 lists invoices and gets the IDs she owns plus public ones."""
    ids = await discover_owned_ids(
        "http://lab.test",
        "/invoices",
        "account_1",
        os.environ["LAB_ACCOUNT_1_TOKEN"],
    )
    assert sorted(ids) == ["1", "3"]


async def test_account_2_discovers_owned_invoice_ids() -> None:
    """Account_2 lists invoices and gets the IDs he owns plus public ones."""
    ids = await discover_owned_ids(
        "http://lab.test",
        "/invoices",
        "account_2",
        os.environ["LAB_ACCOUNT_2_TOKEN"],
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
            1: {"owner": "account_1", "amount": 42, "public": False, "invoice_id": "a1"},
            2: {"owner": "account_2", "amount": 75, "public": False, "invoice_id": "b2"},
        }
        ids = await discover_owned_ids(
            "http://lab.test",
            "/invoices",
            "account_1",
            os.environ["LAB_ACCOUNT_1_TOKEN"],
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
            "account_1",
            os.environ["LAB_ACCOUNT_1_TOKEN"],
        )
