"""Discover which resource IDs each account owns through list endpoints.

Discovery is additive: it fills in owner/resource_id pairs when a list endpoint
is configured, but hand-written cases keep working exactly as before.
"""

from idor_check.client import get_resource


async def discover_owned_ids(
    base_url: str,
    list_path: str,
    account_name: str,
    account_token: str,
    id_field: str = "id",
    allowed_hosts: list[str] | None = None,
    verify_lab: bool = False,
) -> list[str]:
    """Call a list endpoint as an account and return the IDs found.

    Uses GET only and the same host allow-list and token handling as the rest
    of the client. The list response must be a JSON array of objects, each with
    an identifier field.

    Args:
        base_url: Target base URL, e.g. http://127.0.0.1:8000.
        list_path: Path to the list endpoint, e.g. /invoices.
        account_name: Name of the account making the request.
        account_token: Bearer token for that account.
        id_field: Name of the identifier field in each list item. Defaults to "id".
        allowed_hosts: Optional list of authorized hosts. Defaults to localhost.
        verify_lab: Whether to run the bundled lab proof challenge.

    Returns:
        A list of identifier values as strings.

    Raises:
        ValueError: If the request fails, the response is not JSON, or the
            expected field is missing.
    """
    response = await get_resource(
        base_url,
        path_template=list_path,
        resource_id="",
        account_name=account_name,
        account_token=account_token,
        verify_lab=verify_lab,
        allowed_hosts=allowed_hosts,
    )
    if not response.is_success:
        raise ValueError(
            f"List endpoint {list_path} returned {response.status_code} for {account_name!r}. "
            "Check the path and that the account can list its own resources."
        )

    try:
        items = response.json()
    except Exception as exc:
        raise ValueError(
            f"List endpoint {list_path} did not return valid JSON for {account_name!r}."
        ) from exc

    if not isinstance(items, list):
        raise ValueError(
            f"List endpoint {list_path} did not return a JSON array for {account_name!r}."
        )

    ids: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(
                f"List endpoint {list_path} returned a non-object item for {account_name!r}."
            )
        if id_field not in item:
            raise ValueError(
                f"List item from {list_path} is missing field {id_field!r} "
                f"for {account_name!r}."
            )
        ids.append(str(item[id_field]))

    return ids
