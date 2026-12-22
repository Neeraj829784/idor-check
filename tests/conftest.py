"""Isolate lab settings from the developer's shell for every test."""

import secrets

import pytest


@pytest.fixture(autouse=True)
def lab_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use monkeypatch to set temporary identities. Return nothing, no expected errors."""
    # Random, disposable values keep real credentials out of test runs.
    monkeypatch.setenv("LAB_ACCOUNT_1_TOKEN", secrets.token_hex())
    monkeypatch.setenv("LAB_ACCOUNT_2_TOKEN", secrets.token_hex())
    monkeypatch.setenv("OTHER_TOKEN", secrets.token_hex())
    monkeypatch.delenv("LAB_MODE", raising=False)


@pytest.fixture
def anyio_backend() -> str:
    """Return the CLI's asyncio backend for async tests. No inputs or expected errors."""
    return "asyncio"
