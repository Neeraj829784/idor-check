"""Read invoices from the in-memory lab or a separate local copy of that same lab."""

import hmac
import secrets

import httpx

from idor_check import config
from lab.settings import lab_proof, lab_tokens


async def verify_lab(client: httpx.AsyncClient, tokens: dict[str, str]) -> None:
    """Check client and tokens. Return nothing or raise ValueError or HTTPError."""
    # A fresh challenge prevents replay of an earlier proof. It contains no credentials.
    challenge = secrets.token_hex(32)
    response = await client.get("/_lab/proof", params={"challenge": challenge})
    expected = lab_proof(challenge, tokens)
    # Never print a response from an unknown service.
    if response.status_code != 200 or not hmac.compare_digest(
        response.content, expected.encode()
    ):
        raise ValueError(
            "Cannot verify the local lab. Start lab.app:app with the same two lab tokens."
        )


def lab_client(base_url: str) -> httpx.AsyncClient:
    """Return an isolated client for an exact lab URL. Raise ValueError for other URLs."""
    # Match complete addresses before reading credentials. Disable proxies and redirects
    # so an invoice request cannot be forwarded outside the lab.
    if base_url in (config.LOCAL_URL, config.SECOND_URL):
        return httpx.AsyncClient(
            base_url=base_url.replace("localhost", "127.0.0.1"),
            trust_env=False,
            follow_redirects=False,
        )
    if base_url != config.MEMORY_URL:
        raise ValueError("Unknown lab address. Use a URL from the example configs.")

    # Importing lab.app creates FastAPI, so keep this import inside the in-memory branch.
    from lab.app import app

    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=config.MEMORY_URL,
        trust_env=False,
        follow_redirects=False,
    )


async def get_invoice(base_url: str, invoice_id: int, user: str) -> httpx.Response:
    """Return a lab response by URL, ID and user. Setup or network errors raise ValueError."""
    # Separate clients keep cookies from carrying one user's identity into another read.
    try:
        async with lab_client(base_url) as client:
            tokens = lab_tokens()
            if user not in tokens:
                raise ValueError("Unknown lab user. Choose alice or bob.")
            if base_url in (config.LOCAL_URL, config.SECOND_URL):
                await verify_lab(client, tokens)
            # Only GET is needed to demonstrate read access. Writes could alter the next test.
            headers = {"Authorization": "Bearer " + tokens[user]}
            return await client.get(f"/invoices/{invoice_id}", headers=headers)
    except httpx.HTTPError:
        raise ValueError(
            "Lab connection failed. Check that Uvicorn is running at the chosen lab address."
        ) from None
