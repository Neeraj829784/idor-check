"""Compare two reads of a seeded lab invoice against its expected visibility."""

from idor_check.client import get_invoice
from idor_check.config import InvoiceCase


def other_user(owner: str) -> str:
    """Return the other seeded user for a validated owner name. No expected errors."""
    if owner == "alice":
        return "bob"
    return "alice"


async def check_case(base_url: str, case: InvoiceCase) -> str:
    """Return a verdict for a lab URL and case. Invalid credentials or URL raise ValueError."""
    # Without a valid owner baseline, a missing invoice could look like proper protection.
    owner_response = await get_invoice(base_url, case.invoice_id, case.owner)
    if not owner_response.is_success:
        return "inconclusive"
    invoice = owner_response.json()
    # A wrong owner in YAML can still read the invoice when the lab is vulnerable.
    if invoice["owner"] != case.owner:
        return "inconclusive"

    other_response = await get_invoice(base_url, case.invoice_id, other_user(case.owner))
    # Some apps hide a private resource behind a 404. The baseline proved it exists.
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
