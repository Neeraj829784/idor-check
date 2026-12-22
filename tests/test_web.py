"""Exercise the browser API using seeded identities and synthetic invoices."""

import os

import httpx
import pytest

from idor_check.web import app, preview

pytestmark = pytest.mark.anyio


async def submit(url: str, path: str = "/invoices/{id}") -> httpx.Response:
    """Submit a URL and path to the local form. Return the HTTP response or raise HTTPError."""
    data = {
        "permission": True,
        "base_url": url,
        "accounts": [
            {"name": "alice", "token": os.environ["LAB_ALICE_TOKEN"]},
            {"name": "bob", "token": os.environ["LAB_BOB_TOKEN"]},
        ],
        "endpoints": [
            {"path_template": path, "resource_id": "1", "owner": "alice", "is_public": False}
        ],
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        return await client.post("/api/run", json=data)


@pytest.mark.parametrize(
    "mode, verdict", [("vulnerable", "potential_idor"), ("secure", "pass")]
)
async def test_web_verdict_and_redaction(
    monkeypatch: pytest.MonkeyPatch, mode: str, verdict: str
) -> None:
    """Set the mode and check its verdict. Return nothing or fail on leaks or wrong results."""
    # The browser receives the same decision as the CLI without either credential.
    monkeypatch.setenv("LAB_MODE", mode)
    response = await submit("http://lab.test")
    assert response.json()["results"][0]["result"] == verdict
    for key in ("LAB_ALICE_TOKEN", "LAB_BOB_TOKEN"):
        assert os.environ[key] not in response.text


async def test_outside_host_is_rejected() -> None:
    """Submit an unrelated URL. Return nothing or fail if accepted."""
    # A browser cannot grant itself extra allowed hosts. HTTPS is also unsupported.
    assert (await submit("https://example.org")).status_code in (400, 422)


async def test_validation_errors_omit_input() -> None:
    """Use a secret as an invalid path. Return nothing or fail if echoed."""
    # Even errors must omit invalid input values.
    secret = os.environ["LAB_BOB_TOKEN"]
    response = await submit("http://lab.test", secret)
    assert response.status_code == 422
    assert secret not in response.text


async def test_preview_redacts_escaped_tokens_before_truncating() -> None:
    """Preview synthetic JSON. Return nothing or fail on leaked credentials or excess text."""
    # A quoted lab credential should remain hidden even inside a long JSON string.
    token = os.environ["LAB_ALICE_TOKEN"] + '"'
    response = httpx.Response(200, json={"value": token + "x" * 2000})
    body = preview(response, {"alice": token})["body"]
    assert isinstance(body, str)
    assert "[redacted]" in body
    assert len(body) == 1024


@pytest.mark.parametrize(
    "mode,expected", [("secure", "pass"), ("vulnerable", "potential_idor")]
)
async def test_orders_demo_groups_each_non_owner(
    monkeypatch: pytest.MonkeyPatch, mode: str, expected: str
) -> None:
    """Select a lab mode and expected verdict. Return nothing or fail for incorrect grouping."""
    # An extra reader gets a third comparison without replacing either seeded non-owner.
    monkeypatch.setenv("LAB_MODE", mode)
    data = {
        "demo": "orders",
        "permission": True,
        "numbers": [2],
        "readers": ["maya", "noah", "zoe", "sam"],
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        response = await client.post("/api/run", json=data)
        data["base_url"] = "https://example.org"
        blocked = await client.post("/api/run", json=data)
    assert blocked.status_code == 422
    row = response.json()["results"][0]
    assert row["path"] == "/orders/2"
    assert [pair["other"] for pair in row["comparisons"]] == ["maya", "zoe", "sam"]
    for pair in row["comparisons"]:
        assert pair["result"] == expected
