"""Compare two reads of a resource against its expected visibility."""

import httpx

from idor_check.client import get_resource
from idor_check.config import Case


def other_user(owner: str) -> str:
    """Return the other seeded user for a validated owner name. No expected errors."""
    if owner == "account_1":
        return "account_2"
    return "account_1"


async def check_case(
    base_url: str,
    case: Case,
    account_token_envs: dict[str, str] | None = None,
    allowed_hosts: list[str] | None = None,
    verify_lab: bool = False,
) -> str:
    """Return a verdict for a URL and case. Invalid credentials or URL raise ValueError."""
    verdict, _, _ = await compare_resource(
        base_url, case, account_token_envs, allowed_hosts, verify_lab=verify_lab
    )
    return verdict


async def compare_resource(
    base_url: str,
    case: Case,
    account_token_envs: dict[str, str] | None = None,
    allowed_hosts: list[str] | None = None,
    verify_lab: bool = False,
    other: str | None = None,
) -> tuple[str, httpx.Response, httpx.Response | None]:
    """Return verdict and both reads for a URL and case. Bad settings raise ValueError."""
    token_envs = account_token_envs or {}
    # Without a valid owner baseline, a missing resource could look like proper protection.
    owner_response = await get_resource(
        base_url,
        case.path_template,
        case.resource_id,
        case.owner,
        account_token=token_envs.get(case.owner),
        verify_lab=verify_lab,
        allowed_hosts=allowed_hosts,
        account_token_envs=token_envs,
    )
    if not owner_response.is_success:
        return "inconclusive", owner_response, None
    resource = owner_response.json()
    # A wrong owner in config can still read the resource when the target is vulnerable.
    if resource.get("owner") != case.owner:
        return "inconclusive", owner_response, None

    # When the caller supplies several accounts, compare the owner with each one explicitly.
    other_name = other if other is not None else other_user(case.owner)
    other_response = await get_resource(
        base_url,
        case.path_template,
        case.resource_id,
        other_name,
        account_token=token_envs.get(other_name),
        verify_lab=verify_lab,
        allowed_hosts=allowed_hosts,
        account_token_envs=token_envs,
    )
    # Some apps hide a private resource behind a 404. The baseline proved it exists.
    if other_response.status_code in (401, 403, 404):
        return "pass", owner_response, other_response
    if not other_response.is_success:
        return "inconclusive", owner_response, other_response
    # Public sharing is intentional, even when the users see identical data.
    if case.is_public:
        return "pass", owner_response, other_response
    # A successful status alone could represent a different or filtered resource.
    if other_response.json() == resource:
        return "potential_idor", owner_response, other_response
    return "inconclusive", owner_response, other_response
