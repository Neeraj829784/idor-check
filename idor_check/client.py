"""Read resources from any allowed host or the bundled in-memory lab."""

import hmac
import os
import secrets
from urllib.parse import quote, urlparse

import httpx

from idor_check import config
from lab.settings import lab_proof, lab_tokens


async def verify_lab(client: httpx.AsyncClient, tokens: dict[str, str] | None = None) -> None:
    """Check client and tokens. Return nothing or raise ValueError or HTTPError."""
    resolved = tokens if tokens is not None else lab_tokens()
    if resolved["alice"] == resolved["bob"]:
        raise ValueError("Identical lab tokens. Give each lab user a different token.")
    # A fresh challenge prevents replay of an earlier proof. It contains no credentials.
    challenge = secrets.token_hex(32)
    try:
        response = await client.get("/_lab/proof", params={"challenge": challenge})
    except httpx.ConnectError as exc:
        raise ValueError(
            "Cannot verify the local lab. Start lab.app:app with the same two lab tokens."
        ) from exc
    expected = lab_proof(challenge, resolved)
    # Never print a response from an unknown service.
    if response.status_code != 200 or not hmac.compare_digest(
        response.content, expected.encode()
    ):
        raise ValueError(
            "Cannot verify the local lab. Start lab.app:app with the same two lab tokens."
        )


def _resolve_host(netloc: str, allowed_hosts: list[str]) -> str:
    """Return a loopback host that the allowed_hosts list recognizes."""
    # localhost and 127.0.0.1 are interchangeable for the loopback lab. Resolve to
    # the form that is present in allowed_hosts so verification can pass.
    host = netloc.split(":")[0]
    port = netloc.split(":")[1] if ":" in netloc else ""
    if host == "localhost" and any(h.startswith("127.0.0.1") for h in allowed_hosts):
        resolved = "127.0.0.1"
        return f"{resolved}:{port}" if port else resolved
    return netloc


def _is_bundled_lab(base_url: str) -> bool:
    """Return True for the in-memory or verified bundled invoice lab address."""
    return base_url == config.MEMORY_URL or urlparse(base_url).hostname in (
        "127.0.0.1",
        "localhost",
    )


def lab_client(
    base_url: str,
    verify: bool,
    allowed_hosts: list[str] | None = None,
    tokens: dict[str, str] | None = None,
) -> httpx.AsyncClient:
    """Return an isolated client for base_url. Raise ValueError for disallowed hosts."""
    parsed = urlparse(base_url)
    # Require HTTP and a host so we can apply the allow-list before any credential is read.
    if parsed.scheme != "http" or not parsed.netloc:
        raise ValueError("Invalid base_url. Use http://host:port.")
    netloc = parsed.netloc
    host = netloc.split(":")[0]
    hosts = allowed_hosts or config.DEFAULT_ALLOWED_HOSTS
    # lab.test is the in-memory demo host; loopback aliases are also bundled demos.
    if netloc not in hosts and host not in hosts and host != "lab.test":
        raise ValueError(
            f"Host {netloc!r} is not in allowed_hosts. "
            "Add it to the config to authorize testing."
        )

    # The in-memory demo lab is imported lazily because importing lab.app creates FastAPI.
    if base_url == config.MEMORY_URL:
        from lab.app import app

        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=config.MEMORY_URL,
            trust_env=False,
            follow_redirects=False,
        )

    # Pin localhost to IPv4 loopback and disable proxies and redirects so a target request
    # cannot be forwarded outside the allowed host.
    client = httpx.AsyncClient(
        base_url="http://" + _resolve_host(netloc, hosts),
        trust_env=False,
        follow_redirects=False,
    )
    # The proof challenge is only for the bundled demo labs, not arbitrary allowed hosts.
    if verify and _is_bundled_lab(base_url):
        return _VerifiedClient(client, tokens=tokens)  # type: ignore[return-value]
    return client


class _VerifiedClient:
    """Wrap an AsyncClient and run the lab proof challenge once before the first GET."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        tokens: dict[str, str] | None = None,
    ) -> None:
        """Store the underlying client and a flag. No expected errors."""
        self._client = client
        self._tokens = tokens
        self._verified = False

    async def __aenter__(self) -> "_VerifiedClient":
        """Enter the underlying client context. No expected errors."""
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc: object) -> bool | None:
        """Exit the underlying client context. No expected errors."""
        return await self._client.__aexit__(*exc)

    async def get(self, *args: object, **kwargs: object) -> httpx.Response:
        """Verify the bundled lab once, then proxy GET to the real client."""
        if not self._verified:
            await verify_lab(self._client, self._tokens)
            self._verified = True
        return await self._client.get(*args, **kwargs)


def _token_source(name: str, token: str | None, token_env: str | None) -> str:
    """Return a token for an account. Raise ValueError if none is valid."""
    if token:
        return token
    if token_env:
        value = os.getenv(token_env, "")
        if value and value.isascii() and value.isprintable() and " " not in value:
            return value
    # An empty token is never valid.
    raise ValueError(
        f"Missing or invalid token for account {name!r}. "
        "Set its token field or its token_env environment variable."
    )


async def get_resource(
    base_url: str,
    path_template: str,
    resource_id: str,
    account_name: str,
    account_token: str | None = None,
    account_token_env: str | None = None,
    verify_lab: bool = False,
    allowed_hosts: list[str] | None = None,
    account_token_envs: dict[str, str] | None = None,
) -> httpx.Response:
    """Return a resource response. Setup, auth or network errors raise ValueError."""
    # Separate clients keep cookies from carrying one user's identity into another read.
    try:
        async with lab_client(
            base_url,
            verify=verify_lab,
            allowed_hosts=allowed_hosts,
            tokens=account_token_envs,
        ) as client:
            token = _token_source(account_name, account_token, account_token_env)
            # URL-quoting stops a resource_id from introducing extra path segments.
            path = path_template.format(id=quote(resource_id, safe=""))
            # Only GET is needed to demonstrate read access. Writes could alter the next test.
            headers = {"Authorization": "Bearer " + token}
            response = await client.get(path, headers=headers)
            # Reject server-side token errors that were not caught by the token source.
            if response.status_code == 500 and "different" in response.text:
                raise ValueError("Identical lab tokens. Give each lab user a different token.")
            return response
    except ValueError:
        raise
    except httpx.HTTPError as exc:
        # Surface connection-level failures without exposing the URL or credentials.
        if isinstance(exc, httpx.ConnectError):
            raise ValueError(
                "Target connection failed. Check that the host is running and in allowed_hosts."
            ) from None
        raise ValueError(f"Target request failed. {exc}") from None


def account_tokens(accounts: list[config.Account]) -> dict[str, str]:
    """Resolve and validate every account token. Raise ValueError on duplicates or blanks."""
    tokens: dict[str, str] = {}
    for account in accounts:
        name = account.name
        # Prefer an explicit token value over the environment variable name.
        if account.token.get_secret_value():
            value = account.token.get_secret_value()
        else:
            value = _token_source(name, None, account.token_env)
        tokens[name] = value
    # Equal credentials would make two requests look like the same user.
    if len(set(tokens.values())) != len(tokens):
        raise ValueError(
            "Identical tokens for different accounts. Give each account a different token."
        )
    return tokens
