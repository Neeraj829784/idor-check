"""Simulate three private orders and extra readers entirely inside the teaching lab."""

import httpx
from fastapi import FastAPI, Header, HTTPException

from lab.settings import lab_mode

app = FastAPI()
owners = ("maya", "noah", "zoe")
orders = {
    1: {"owner": "maya", "item": "Pencil"},
    2: {"owner": "noah", "item": "Eraser"},
    3: {"owner": "zoe", "item": "Ruler"},
}


@app.get("/orders/{order_id}")
def read_order(order_id: int, reader: str = Header()) -> dict[str, str]:
    """Return a toy order by ID and simulated reader. Raise HTTPException or mode ValueError."""
    # This header selects a role in a simulation. It is deliberately not authentication.
    if order_id not in orders:
        raise HTTPException(404, "Unknown order. Choose 1, 2 or 3.")
    order = orders[order_id]
    if lab_mode() == "secure" and reader != order["owner"]:
        raise HTTPException(403, "Private order. Only the owner can read it.")
    return order


async def compare_order(number: int, readers: list[str]) -> list[dict[str, str]]:
    """Return comparisons for a lab order and readers. Invalid settings raise ValueError."""
    if number not in orders:
        raise ValueError("Unknown order. Choose 1, 2 or 3.")
    owner = orders[number]["owner"]
    path = f"/orders/{number}"
    # Use a direct ASGI call so simulated identities can never reach a real service.
    transport = httpx.ASGITransport(app=app)
    rows = []
    async with httpx.AsyncClient(transport=transport, base_url="http://lab.test") as client:
        baseline = await client.get(path, headers={"reader": owner})
        for reader in readers:
            if reader == owner:
                continue
            row = {
                "owner": owner,
                "other": reader,
                "result": "inconclusive",
                "baseline": baseline.text,
                "body": "Skipped",
                "status": "Skipped",
                "owner_status": str(baseline.status_code),
            }
            if baseline.is_success and baseline.json() == orders[number]:
                response = await client.get(path, headers={"reader": reader})
                row["status"] = str(response.status_code)
                row["body"] = response.text
                row["result"] = order_verdict(baseline, response)
            rows.append(row)
    return rows


def order_verdict(baseline: httpx.Response, response: httpx.Response) -> str:
    """Compare a private order and a read. Return a verdict or raise ValueError."""
    if response.status_code in (401, 403, 404):
        return "pass"
    # A success status alone does not prove that the reader saw the same order.
    if response.is_success and response.json() == baseline.json():
        return "potential_idor"
    return "inconclusive"
