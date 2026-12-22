"""Serve three made-up invoices to demonstrate a missing ownership check."""

import os

from fastapi import FastAPI, Header, HTTPException

app = FastAPI()
invoices: dict[int, dict[str, str | int | bool]] = {
    1: {"owner": "alice", "amount": 42, "public": False},
    2: {"owner": "bob", "amount": 75, "public": False},
    3: {"owner": "alice", "amount": 10, "public": True},
}


def lab_tokens() -> dict[str, str]:
    """Read both lab tokens from the environment. Raise ValueError for unusable identities."""
    alice = os.getenv("LAB_ALICE_TOKEN", "")
    bob = os.getenv("LAB_BOB_TOKEN", "")
    # Reject whitespace and control characters before putting a token in a header.
    for token in (alice, bob):
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError(
                "Missing or invalid lab token. Set LAB_ALICE_TOKEN and LAB_BOB_TOKEN "
                "to nonempty printable ASCII values without spaces."
            )
    # Equal credentials would make the two requests look like the same user.
    if alice == bob:
        raise ValueError("Identical lab tokens. Give each lab user a different token.")
    return {"alice": alice, "bob": bob}


def lab_mode() -> str:
    """Return LAB_MODE or the secure default. Raise ValueError for an unknown mode."""
    mode = os.getenv("LAB_MODE", "secure")
    # A typo must never turn off the ownership check.
    if mode not in ("secure", "vulnerable"):
        raise ValueError("Invalid LAB_MODE. Choose secure or vulnerable.")
    return mode


def signed_in_user(authorization: str, tokens: dict[str, str]) -> str:
    """Match a bearer header to a lab user using tokens. Raise HTTPException on failure."""
    for name, token in tokens.items():
        if authorization == f"Bearer {token}":
            return name
    raise HTTPException(401, "Unknown user. Use a valid lab bearer token.")


@app.get("/invoices/{invoice_id}")
def read_invoice(
    invoice_id: int, authorization: str = Header("")
) -> dict[str, str | int | bool]:
    """Return an invoice for a bearer header and ID. Raise HTTPException on failure."""
    try:
        tokens = lab_tokens()
        mode = lab_mode()
    except ValueError as error:
        raise HTTPException(500, str(error)) from error

    # Authenticate first so anonymous callers cannot tell which invoice IDs exist.
    user = signed_in_user(authorization, tokens)
    if invoice_id not in invoices:
        raise HTTPException(404, "Unknown invoice. Use 1, 2 or 3.")
    invoice = invoices[invoice_id]
    # In vulnerable mode authentication still works, but it no longer protects ownership.
    if mode == "secure" and not invoice["public"] and invoice["owner"] != user:
        raise HTTPException(403, "Private invoice. Sign in as its owner.")
    return invoice
