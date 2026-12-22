"""Read seeded invoices from the FastAPI lab without opening a network connection."""

import httpx

from lab.app import app, lab_tokens


async def get_invoice(base_url: str, invoice_id: int, user: str) -> httpx.Response:
    """Return a lab response by URL, ID and user. Bad settings raise ValueError."""
    # Check the exact allowlist again before creating a header, even for calls outside the CLI.
    if base_url != "http://lab.test":
        raise ValueError("Unknown lab address. Use http://lab.test.")
    tokens = lab_tokens()
    if user not in tokens:
        raise ValueError("Unknown lab user. Choose alice or bob.")

    # Keep each identity's cookies separate. The transport talks only to the bundled app.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url=base_url, follow_redirects=False, trust_env=False
    ) as client:
        # Only GET is needed to demonstrate read access. Writes could alter the next test.
        headers = {"Authorization": "Bearer " + tokens[user]}
        return await client.get(f"/invoices/{invoice_id}", headers=headers)
