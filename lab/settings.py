"""Share the fake identities and mode without creating a FastAPI app in the CLI."""

import hmac
import os


def lab_tokens() -> dict[str, str]:
    """Read lab tokens from the environment. Raise ValueError for unusable identities."""
    # Accept account_1 and account_2 as the minimum demo pair, plus optional
    # account_3 for matrix tests.
    names = ["LAB_ACCOUNT_1_TOKEN", "LAB_ACCOUNT_2_TOKEN"]
    if os.getenv("LAB_ACCOUNT_3_TOKEN"):
        names.append("LAB_ACCOUNT_3_TOKEN")
    tokens = {name[4:-6].lower(): os.getenv(name, "") for name in names}
    # Reject whitespace and control characters before putting a token in a header.
    for token in tokens.values():
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError(
                "Missing or invalid lab token. Set LAB_ACCOUNT_1_TOKEN, LAB_ACCOUNT_2_TOKEN "
                "and LAB_ACCOUNT_3_TOKEN to nonempty printable ASCII values without spaces."
            )
    # Equal credentials would make two requests look like the same user.
    if len(set(tokens.values())) != len(tokens):
        raise ValueError("Identical lab tokens. Give each lab user a different token.")
    return tokens


def lab_mode() -> str:
    """Return LAB_MODE or the secure default. Raise ValueError for an unknown mode."""
    mode = os.getenv("LAB_MODE", "secure")
    # A typo must never turn off the ownership check.
    if mode not in ("secure", "vulnerable"):
        raise ValueError("Invalid LAB_MODE. Choose secure or vulnerable.")
    return mode


def lab_proof(challenge: str, tokens: dict[str, str]) -> str:
    """Return a proof for an ASCII challenge and validated lab tokens. No expected errors."""
    # Each run uses disposable credentials. A service that happens to occupy the lab port
    # must prove it has both of them before we send either user's Authorization header.
    # A newline separates the keys because tokens cannot contain control characters.
    key = tokens["account_1"] + "\n" + tokens["account_2"]
    return hmac.digest(key.encode(), challenge.encode(), "sha256").hex()
