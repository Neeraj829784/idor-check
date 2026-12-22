"""Validate the invoice cases before the checker reads any credentials."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

MEMORY_URL = "http://lab.test"
LOCAL_URL = "http://127.0.0.1:8000"


SECOND_URL = "http://localhost:9000"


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
    base_url: str
    start_lab: bool = False
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]
    cases: list[InvoiceCase] = Field(min_length=1)


def load_config(path: Path) -> Config:
    """Read YAML at path and return settings. Raise ValueError for read or validation errors."""
    try:
        # Safe loading prevents YAML tags from constructing arbitrary Python objects.
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        config = Config.model_validate(data)
    except (OSError, UnicodeError):
        raise ValueError("Unreadable config. Check path, permissions and UTF-8.") from None
    except yaml.YAMLError:
        raise ValueError(
            "Invalid YAML. Check syntax and indentation against config.example.yaml."
        ) from None
    except ValidationError:
        # YAML might contain a pasted secret. Do not echo invalid input in an error message.
        raise ValueError(
            "Invalid lab settings. Use base_url, a boolean start_lab and cases with "
            "invoice_id (1–3), owner (alice or bob) and public (true or false). "
            "Remove extra fields."
        ) from None

    check_lab_address(config)
    return config


def check_lab_address(config: Config) -> None:
    """Check the address and startup choice. Return nothing or raise ValueError on mismatch."""
    # Require an explicit opt-in. A typo must never silently switch the app being tested.
    if config.start_lab and config.base_url != MEMORY_URL:
        raise ValueError(f"Wrong in-memory URL. Use {MEMORY_URL} with start_lab: true.")
    if config.start_lab:
        return
    if config.base_url not in (LOCAL_URL, SECOND_URL):
        raise ValueError(
            f"Use {LOCAL_URL} or {SECOND_URL} for Uvicorn or start_lab: true with {MEMORY_URL}."
        )
    # Only compare exact, known loopback addresses. A port in the list narrows access.
    address = config.base_url.removeprefix("http://")
    host = address.split(":")[0]
    if address not in config.allowed_hosts and host not in config.allowed_hosts:
        raise ValueError(f"Lab host blocked. Add {address} to allowed_hosts in the config.")
