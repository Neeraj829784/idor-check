"""Compare two reads of a seeded lab invoice against its expected visibility."""

from idor_check.client import get_invoice
from idor_check.config import InvoiceCase


async def check_case(base_url: str, case: InvoiceCase) -> str:
    """Return a verdict for a lab URL and case. Invalid credentials or URL raise ValueError."""
    # Without a valid owner baseline, a missing invoice could look like proper protection.
    owner_response = await get_invoice(base_url, case.invoice_id, case.owner)
    if not owner_response.is_success:
        return "inconclusive"
    invoice = owner_response.json()
    if invoice["owner"] != case.owner:
        return "inconclusive"

    other_user = "bob"
    if case.owner == "bob":
        other_user = "alice"
    other_response = await get_invoice(base_url, case.invoice_id, other_user)
    if other_response.status_code in (401, 403, 404):
        return "pass"
    if not other_response.is_success:
        return "inconclusive"
    # Public sharing is intentional, even when the users see identical data.
    if case.public:
        return "pass"
    # A successful status alone could represent a different or filtered invoice.
    if other_response.json() == invoice:
        return "potential_idor"
    return "inconclusive"
