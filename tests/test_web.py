"""Exercise the browser API using seeded identities and synthetic resources."""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator

import httpx
import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import RedirectResponse

from idor_check.web import app, preview

pytestmark = pytest.mark.anyio


# A tiny third-party API used only by the multi-account test below.
notes_app = FastAPI()
notes = {
    "1": {"owner": "account_1", "content": "Account_1's note"},
    "2": {"owner": "account_2", "content": "Account_2's note"},
    "3": {"owner": "account_3", "content": "Account_3's note"},
}
note_tokens = {
    "account_1": "account_1-token",
    "account_2": "account_2-token",
    "account_3": "account_3-token",
}


@notes_app.get("/notes/{note_id}")
def read_note(note_id: str, authorization: str = Header("")) -> dict:
    """Return a note if the caller is authorized and the mode allows it."""
    token = authorization.removeprefix("Bearer ")
    user = next((name for name, expected in note_tokens.items() if token == expected), None)
    if user is None:
        raise HTTPException(401, "Unknown user.")
    if note_id not in notes:
        raise HTTPException(404, "Unknown note.")
    note = notes[note_id]
    if os.environ.get("TEST_MODE") == "secure" and note["owner"] != user:
        raise HTTPException(403, "Private note.")
    return note


@notes_app.get("/redirect/{note_id}")
def redirect_note(note_id: str) -> RedirectResponse:
    """Redirect to an unlisted external host so the client must refuse to follow."""
    return RedirectResponse(url=f"http://example.org/external/{note_id}", status_code=302)


@pytest.fixture(params=["secure", "vulnerable"])
def notes_url(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> Iterator[str]:
    """Start the notes app on a free loopback port and yield its base URL."""
    monkeypatch.setenv("TEST_MODE", request.param)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        address = f"http://127.0.0.1:{port}"
        descriptor = listener.fileno()
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "tests.test_web:notes_app",
            "--fd",
            str(descriptor),
        ]
        with subprocess.Popen(command, pass_fds=(descriptor,)) as server:
            time.sleep(0.3)
            try:
                yield address
            finally:
                server.terminate()
                server.wait(timeout=10)


async def submit(url: str, path: str = "/invoices/{id}") -> httpx.Response:
    """Submit a URL and path to the local form. Return the HTTP response or raise HTTPError."""
    data = {
        "permission": True,
        "base_url": url,
        "accounts": [
            {"name": "account_1", "token": os.environ["LAB_ACCOUNT_1_TOKEN"]},
            {"name": "account_2", "token": os.environ["LAB_ACCOUNT_2_TOKEN"]},
        ],
        "endpoints": [
            {
                "path_template": path,
                "resource_id": "1",
                "owner": "account_1",
                "is_public": False,
            }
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
    for key in ("LAB_ACCOUNT_1_TOKEN", "LAB_ACCOUNT_2_TOKEN"):
        assert os.environ[key] not in response.text


async def test_outside_host_is_rejected() -> None:
    """Submit an unrelated URL. Return nothing or fail if accepted."""
    # A browser cannot grant itself extra allowed hosts. HTTPS is also unsupported.
    assert (await submit("https://example.org")).status_code in (400, 422)


async def test_validation_errors_omit_input() -> None:
    """Use a secret as an invalid path. Return nothing or fail if echoed."""
    # Even errors must omit invalid input values.
    secret = os.environ["LAB_ACCOUNT_2_TOKEN"]
    response = await submit("http://lab.test", secret)
    assert response.status_code == 422
    assert secret not in response.text


async def test_preview_redacts_escaped_tokens_before_truncating() -> None:
    """Preview synthetic JSON. Return nothing or fail on leaked credentials or excess text."""
    # A quoted lab credential should remain hidden even inside a long JSON string.
    token = os.environ["LAB_ACCOUNT_1_TOKEN"] + '"'
    response = httpx.Response(200, json={"value": token + "x" * 2000})
    body = preview(response, {"account_1": token})["body"]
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


async def submit_generic(base_url: str, path: str, accounts: list[dict]) -> httpx.Response:
    """Submit a generic multi-account payload. Return the HTTP response or raise HTTPError."""
    data = {
        "permission": True,
        "base_url": base_url,
        "accounts": accounts,
        "endpoints": [
            {
                "path_template": path,
                "resource_id": "1",
                "owner": "account_1",
                "is_public": False,
            }
        ],
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        return await client.post("/api/run", json=data)


async def test_generic_three_account_api_flags_idor_and_stays_clean(notes_url: str) -> None:
    """Run against the notes app in its current mode. Return nothing or fail on bad verdicts."""
    # The fixture parameter supplies either secure or vulnerable mode via TEST_MODE.
    accounts = [
        {"name": "account_1", "token": "account_1-token"},
        {"name": "account_2", "token": "account_2-token"},
        {"name": "account_3", "token": "account_3-token"},
    ]
    response = await submit_generic(notes_url, "/notes/{id}", accounts)
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert len(results) == 2
    mode = os.environ.get("TEST_MODE", "secure")
    expected = "potential_idor" if mode == "vulnerable" else "pass"
    for row in results:
        assert row["result"] == expected
        assert row["other"] in ("account_2", "account_3")
        assert row["owner_response"]["status"] == 200


async def test_redirect_to_unlisted_host_is_blocked(notes_url: str) -> None:
    """Ask the notes app to redirect externally. Return nothing if the redirect
    is not followed."""
    # The client refuses to follow redirects, so the owner baseline stays a 302.
    accounts = [
        {"name": "account_1", "token": "account_1-token"},
        {"name": "account_2", "token": "account_2-token"},
    ]
    response = await submit_generic(notes_url, "/redirect/{id}", accounts)
    assert response.status_code == 200, response.text
    for row in response.json()["results"]:
        assert row["result"] == "inconclusive"
        assert row["owner_response"]["status"] == 302
