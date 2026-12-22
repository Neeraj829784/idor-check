"""Validate targets and cases before any credential is read or request is sent."""

from pathlib import Path
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

MEMORY_URL = "http://lab.test"
DEFAULT_ALLOWED_HOSTS = ["127.0.0.1", "localhost"]


class Account(BaseModel):
    """Parse an account name and its token source. Invalid fields raise ValidationError."""

    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=r"^[A-Za-z0-9_]{1,32}$")
    # Tokens can be supplied inline or read from the environment. In YAML the field is
    # optional; the client falls back to token_env when token is blank or absent.
    token: SecretStr = Field(default=SecretStr(""))
    token_env: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")


class Case(BaseModel):
    """Parse a resource case. Invalid fields raise ValidationError."""

    model_config = ConfigDict(extra="forbid", strict=True)
    path_template: str = Field(pattern=r"^/.*\{id\}")
    resource_id: str = Field(default="", pattern=r"^[^/]*$", max_length=128)
    owner: str = Field(default="", pattern=r"^[A-Za-z0-9_]*$")
    # Visibility comes from the intended policy. A buggy API could mislabel its own data.
    is_public: bool = False
    # Optional list endpoint that returns this account's own resources.
    list_path: str | None = Field(default=None, pattern=r"^/.*$")
    # Name of the identifier field in each list response item. Defaults to "id".
    id_field: str = Field(default="id", pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")


class Config(BaseModel):
    """Parse base URL, accounts and cases. Invalid fields raise ValidationError."""

    model_config = ConfigDict(extra="forbid", strict=True)
    base_url: str
    start_lab: bool = False
    allowed_hosts: list[str] = Field(default=DEFAULT_ALLOWED_HOSTS.copy(), min_length=1)
    accounts: list[Account] = Field(min_length=2)
    cases: list[Case] = Field(min_length=1)
    # Bound execution to prevent accidental flood against real targets.
    max_requests: int = Field(default=200, ge=1)
    requests_per_second: float = Field(default=2.0, ge=0.1)

    @field_validator("cases")
    @classmethod
    def _cases_must_be_complete_or_discoverable(cls, cases: list[Case]) -> list[Case]:
        """Each case needs owner and resource_id, unless list_path enables discovery."""
        for index, case in enumerate(cases, start=1):
            if case.owner and case.resource_id:
                continue
            if case.list_path:
                continue
            raise ValueError(
                f"Case {index} is missing owner and resource_id, and has no list_path. "
                "Fill in both fields, or add list_path so discovery can find them."
            )
        return cases

    @field_validator("base_url")
    @classmethod
    def _base_url_must_be_http(cls, value: str) -> str:
        """Reject non-HTTP schemes. Return the value unchanged if valid."""
        parsed = urlparse(value)
        if parsed.scheme != "http":
            raise ValueError("Only http:// base URLs are supported in this teaching tool.")
        if not parsed.netloc:
            raise ValueError("base_url must include a host, e.g. http://127.0.0.1:8000.")
        return value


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
    except ValidationError as exc:
        # YAML might contain a pasted secret. Do not echo invalid input in an error message.
        message = _format_validation_error(exc)
        raise ValueError(message) from None
    except ValueError as exc:
        # Surface explicit validation errors from our own validators without rewrapping.
        if "Only http" in str(exc) or "base_url" in str(exc) or "missing" in str(exc).lower():
            raise
        raise ValueError(
            "Invalid lab settings. Use base_url, a boolean start_lab, allowed_hosts, "
            "accounts with name and token or token_env, and cases with path_template "
            "(containing {id}), resource_id, owner and is_public. Remove extra fields."
        ) from None

    check_lab_address(config)
    return config


def _format_validation_error(exc: ValidationError) -> str:
    """Return a helpful message from a Pydantic ValidationError."""
    for error in exc.errors():
        if error["type"] == "value_error":
            return str(error["msg"])
    return (
        "Invalid lab settings. Use base_url, a boolean start_lab, allowed_hosts, "
        "accounts with name and token or token_env, and cases with path_template "
        "(containing {id}), resource_id, owner and is_public. Remove extra fields."
    )


def check_lab_address(config: Config) -> None:
    """Check that the configured host is in allowed_hosts. Raise ValueError if not."""
    host = urlparse(config.base_url).netloc
    # A port in the list narrows access; bare host names match any port on that host.
    if host not in config.allowed_hosts and host.split(":")[0] not in config.allowed_hosts:
        raise ValueError(
            f"Host {host!r} is not in allowed_hosts. Add it to the config to authorize testing."
        )
