"""Import candidate IDOR cases from an OpenAPI 3.x specification.

This module is intentionally small: it discovers *where* to test, not *who* owns
what.  A human still fills in owner, resource_id and is_public for each case.
"""

from pathlib import Path

import yaml


def _looks_like_id(name: str) -> bool:
    """Return True if a path parameter name resembles a resource identifier."""
    lowered = name.lower()
    return lowered == "id" or lowered.endswith("_id")


def load_cases_from_openapi(spec_path: Path) -> list[dict[str, object]]:
    """Read an OpenAPI 3.x JSON or YAML file and return candidate path templates.

    Only paths that contain a parameter in curly braces resembling an ID (for
    example ``{id}`` or ``{invoice_id}``) are returned.  Each returned item
    carries the path template and the HTTP methods defined for it, even though
    the checker currently uses GET only.

    Args:
        spec_path: Path to an OpenAPI 3.x JSON or YAML specification.

    Returns:
        A list of dictionaries with ``path_template`` and ``methods`` keys.
    """
    text = spec_path.read_text(encoding="utf-8")
    # Safe loading prevents YAML tags from constructing arbitrary Python objects.
    spec = yaml.safe_load(text)
    if not isinstance(spec, dict):
        raise ValueError("OpenAPI spec must be a JSON/YAML object.")

    paths = spec.get("paths", {})
    if not isinstance(paths, dict):
        raise ValueError("OpenAPI 'paths' key must be an object.")

    candidates: list[dict[str, object]] = []
    for raw_path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        # OpenAPI parameters can be defined at path or operation level.
        path_params = [
            param["name"]
            for param in path_item.get("parameters", [])
            if isinstance(param, dict) and param.get("in") == "path"
        ]
        # Curly-brace placeholders may not be declared in parameters at all,
        # so also scan the literal path string for brace-wrapped names.
        segments = _extract_path_params(raw_path)
        all_id_like = [name for name in {*path_params, *segments} if _looks_like_id(name)]
        if not all_id_like:
            continue

        # Collect methods from the path item; preserve the OpenAPI key order.
        methods = [
            method.upper()
            for method in path_item
            if method.lower() in ("get", "post", "put", "patch", "delete", "head", "options")
        ]
        candidates.append({"path_template": raw_path, "methods": methods})

    return candidates


def _extract_path_params(path: str) -> list[str]:
    """Return the names inside ``{...}`` placeholders in a path template."""
    names: list[str] = []
    current = ""
    inside = False
    for char in path:
        if char == "{":
            inside = True
            current = ""
        elif char == "}":
            inside = False
            if current:
                names.append(current)
            current = ""
        elif inside:
            current += char
    return names
