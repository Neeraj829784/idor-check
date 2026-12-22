"""Serve the local teaching UI and return bounded previews of synthetic lab records."""

import json
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from idor_check.checker import compare_resource
from idor_check.client import account_tokens
from idor_check.config import MEMORY_URL, Account, Case, Config, check_lab_address
from lab.orders import compare_order, owners

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
# The web UI defaults permit the in-memory demo lab in addition to loopback.
app.state.allowed_hosts = ["lab.test", "127.0.0.1", "localhost"]


class UIAccount(Account):
    """Parse a browser account. Invalid input raises ValidationError."""

    # Pydantic v2 forbids subclass fields unless the parent allows arbitrary extras.
    model_config = ConfigDict(extra="forbid", strict=True)


class Endpoint(Case):
    """Parse an endpoint case with an editable path template. Bad fields raise
    ValidationError."""

    # The browser form uses a short key; alias it to the generic Case field.
    pass


class Run(BaseModel):
    """Validate a form submission into a run. Invalid fields raise ValidationError."""

    base_url: str
    accounts: list[UIAccount] = Field(min_length=2)
    endpoints: list[Endpoint] = Field(min_length=1, max_length=24)
    permission: Literal[True]


class OrdersRun(BaseModel, extra="forbid"):
    """Parse a fixed in-memory demo request. Bad fields raise ValidationError."""

    demo: Literal["orders"]
    permission: Literal[True]
    readers: list[str]
    numbers: list[Literal[1, 2, 3]] = Field(min_length=1, max_length=24)


async def order_results(form: OrdersRun) -> JSONResponse:
    """Return grouped synthetic order reads. Invalid demo inputs raise HTTPException."""
    # Only short simulation labels go into the toy role header. No browser tokens are used.
    if len(set(form.readers)) != len(form.readers) or not set(owners).issubset(form.readers):
        raise HTTPException(
            422, "Keep all three owners and give each extra reader a unique name."
        )
    for name in form.readers:
        if not name.isascii() or not name.isalnum() or len(name) > 24:
            raise HTTPException(422, "Use 1–24 letters or digits for each simulated reader.")
    rows = []
    try:
        for number in form.numbers:
            pairs = await compare_order(number, form.readers)
            rows.append({"path": f"/orders/{number}", "comparisons": pairs})
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return JSONResponse({"results": rows}, headers={"Cache-Control": "no-store"})


@app.exception_handler(RequestValidationError)
async def invalid_form(request: Request, error: RequestValidationError) -> JSONResponse:
    """Return a safe form error for a request and validation failure. No expected errors."""
    # Default validation errors can echo entire input objects, including token fields.
    return JSONResponse(
        status_code=422,
        content={"detail": "Confirm permission and select at least one valid lab case."},
    )


def check_accounts(accounts: list[UIAccount]) -> dict[str, str]:
    """Return credentials after checking accounts. Raise ValueError for bad input."""
    names = [account.name for account in accounts]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate account. Use different account names.")
    # account_tokens validates uniqueness and resolves token/token_env values.
    return account_tokens(accounts)


def preview(response: httpx.Response | None, tokens: dict[str, str]) -> dict[str, str | int]:
    """Return a bounded lab response preview or a skipped marker. No expected errors."""
    if response is None:
        return {"status": "Skipped", "body": "No valid owner baseline."}
    # Only synthetic response bodies enter the UI. Headers can contain credentials.
    body = response.text
    try:
        body = json.dumps(response.json(), indent=2)
    except ValueError:
        pass
    for token in tokens.values():
        # Quotes and backslashes can be escaped in JSON, so remove both forms.
        escaped = json.dumps(token)[1:-1]
        body = body.replace(escaped, "[redacted]")
        body = body.replace(token, "[redacted]")
    return {"status": response.status_code, "body": body[:1024]}


async def results(settings: Config, tokens: dict[str, str]) -> list[dict[str, object]]:
    """Build safe rows for checked settings and credentials. Lab failures raise ValueError."""
    rows = []
    for case in settings.cases:
        # Compare the owner with every other supplied account, one row per pair.
        for other in sorted(tokens):
            if other == case.owner:
                continue
            verdict, owner, other_response = await compare_resource(
                settings.base_url,
                case,
                account_token_envs=tokens,
                allowed_hosts=settings.allowed_hosts,
                verify_lab=settings.start_lab,
                other=other,
            )
            rows.append(
                {
                    "path": case.path_template.format(id=case.resource_id),
                    "result": verdict,
                    "owner": case.owner,
                    "other": other,
                    "owner_response": preview(owner, tokens),
                    "other_response": preview(other_response, tokens),
                }
            )
    return rows


@app.post("/api/run")
async def run(form: Run | OrdersRun, request: Request) -> JSONResponse:
    """Run a validated browser request and return JSON. Raise HTTPException for unsafe input."""
    # A different site must not be able to trigger a lab run using the local credentials.
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Open the UI from the printed local URL.")
    if isinstance(form, OrdersRun):
        return await order_results(form)
    # Reject unsupported schemes before constructing a full Config. HTTPS is not allowed.
    if not form.base_url.startswith("http://"):
        raise HTTPException(400, "Only http:// targets are supported.")
    settings = Config(
        base_url=form.base_url,
        start_lab=form.base_url == MEMORY_URL,
        cases=form.endpoints,
        allowed_hosts=app.state.allowed_hosts,
        accounts=form.accounts,
    )
    try:
        check_lab_address(settings)
        tokens = check_accounts(form.accounts)
        rows = await results(settings, tokens)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return JSONResponse({"results": rows}, headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "web", html=True))
