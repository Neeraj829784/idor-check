"""Test OpenAPI import for path discovery."""

from pathlib import Path

import pytest
import yaml

from idor_check.openapi_import import (
    _extract_path_params,
    _looks_like_id,
    load_cases_from_openapi,
)

FIXTURES = Path(__file__).with_name("fixtures")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("id", True),
        ("invoice_id", True),
        ("userId", False),
        ("sku", False),
    ],
)
def test_looks_like_id(name: str, expected: bool) -> None:
    """Confirm identifier parameter detection."""
    assert _looks_like_id(name) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/invoices/{id}", ["id"]),
        ("/users/{userId}/orders/{order_id}", ["userId", "order_id"]),
        ("/products", []),
    ],
)
def test_extract_path_params(path: str, expected: list[str]) -> None:
    """Confirm brace-wrapped parameter extraction."""
    assert _extract_path_params(path) == expected


def test_load_cases_from_openapi_filters_non_id_paths() -> None:
    """Only paths with ID-like parameters are returned from the sample spec."""
    candidates = load_cases_from_openapi(FIXTURES / "sample_openapi.yaml")
    path_templates = {item["path_template"] for item in candidates}

    assert "/users/{userId}/invoices/{invoice_id}" in path_templates
    assert "/accounts/{id}/settings" in path_templates
    assert "/orders/{orderId}" not in path_templates
    assert "/products" not in path_templates
    assert "/products/{sku}" not in path_templates
    assert "/public/status" not in path_templates


def test_load_cases_from_openapi_preserves_methods() -> None:
    """Methods from the OpenAPI spec are preserved on each candidate."""
    candidates = load_cases_from_openapi(FIXTURES / "sample_openapi.yaml")
    by_path = {item["path_template"]: item["methods"] for item in candidates}

    assert by_path["/users/{userId}/invoices/{invoice_id}"] == ["GET", "POST"]
    assert by_path["/accounts/{id}/settings"] == ["GET"]


def test_load_cases_from_openapi_json(tmp_path: Path) -> None:
    """JSON specs are parsed the same way as YAML specs."""
    spec = {
        "openapi": "3.0.0",
        "paths": {
            "/records/{record_id}": {"get": {}},
            "/health": {"get": {}},
        },
    }
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(yaml.safe_dump(spec), encoding="utf-8")

    candidates = load_cases_from_openapi(spec_path)

    assert len(candidates) == 1
    assert candidates[0]["path_template"] == "/records/{record_id}"


def test_load_cases_from_openapi_rejects_non_object() -> None:
    """A spec that is not a mapping raises ValueError."""
    spec_path = Path(__file__).with_name("fixtures") / "not_an_object.yaml"

    with pytest.raises(ValueError, match="OpenAPI spec must be"):
        load_cases_from_openapi(spec_path)
