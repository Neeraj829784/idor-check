"""Serve three made-up invoices to demonstrate a missing ownership check."""

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse

from lab.settings import lab_mode, lab_proof, lab_tokens

app = FastAPI()


invoices: dict[int, dict[str, str | int | bool]] = {
    1: {"owner": "account_1", "amount": 42, "public": False},
    2: {"owner": "account_2", "amount": 75, "public": False},
    3: {"owner": "account_1", "amount": 10, "public": True},
}


@app.get("/_lab/proof", response_class=PlainTextResponse)
def prove_lab_identity(challenge: str) -> str:
    """Return proof for the client's nonce. Raise HTTPException for bad lab settings."""
    try:
        return lab_proof(challenge, lab_tokens())
    except ValueError as error:
        raise HTTPException(500, str(error)) from error


def signed_in_user(authorization: str, tokens: dict[str, str]) -> str:
    """Match a bearer header to a lab user using tokens. Raise HTTPException on failure."""
    for name, token in tokens.items():
        if authorization == f"Bearer {token}":
            return name
    raise HTTPException(401, "Unknown user. Use a valid lab bearer token.")


@app.get("/invoices")
def list_invoices(authorization: str = Header("")) -> list[dict[str, str | int | bool]]:
    """Return the caller's own invoices plus public ones. Raise HTTPException on failure."""
    try:
        tokens = lab_tokens()
    except ValueError as error:
        raise HTTPException(500, str(error)) from error

    # Authenticate first so anonymous callers cannot enumerate invoice IDs.
    user = signed_in_user(authorization, tokens)
    result: list[dict[str, str | int | bool]] = []
    for invoice_id, invoice in invoices.items():
        if invoice["public"] or invoice["owner"] == user:
            # Include the id so discovery can turn list responses into cases.
            item = dict(invoice)
            item["id"] = invoice_id
            result.append(item)
    return result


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
