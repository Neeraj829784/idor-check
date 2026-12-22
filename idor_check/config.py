"""Validate the invoice cases before the checker reads any credentials."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class InvoiceCase(BaseModel):
    """Parse ID, owner and visibility into a case. Invalid fields raise ValidationError."""

    model_config = ConfigDict(extra="forbid", strict=True)
    invoice_id: int = Field(ge=1, le=3)
    owner: Literal["alice", "bob"]
    # Visibility comes from the intended policy. A buggy API could mislabel its own data.
    public: bool


class Config(BaseModel):
    """Parse the lab address and cases into settings. Invalid fields raise ValidationError."""

    model_config = ConfigDict(extra="forbid", strict=True)
    # This single allowed name identifies the in-process app. Never accept a network host.
    base_url: Literal["http://lab.test"]
    cases: list[InvoiceCase] = Field(min_length=1)


def load_config(path: Path) -> Config:
    """Read YAML at path and return settings. Raise ValueError for read or validation errors."""
    try:
        # Safe loading prevents YAML tags from constructing arbitrary Python objects.
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Config.model_validate(data)
    except (OSError, UnicodeError):
        raise ValueError("Unreadable config. Check path, permissions and UTF-8.") from None
    except yaml.YAMLError:
        raise ValueError(
            "Invalid YAML. Check syntax and indentation against config.example.yaml."
        ) from None
    except ValidationError:
        # YAML might contain a pasted secret. Do not echo invalid input in an error message.
        raise ValueError(
            "Invalid lab settings. Use http://lab.test and at least one case with "
            "invoice_id (1–3), owner (alice or bob) and public (true or false). "
            "Remove extra fields."
        ) from None
