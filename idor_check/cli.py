"""Connect the idor-check run command to the checker, target and report."""

import asyncio
from pathlib import Path

import typer
import yaml

from idor_check.checker import check_case
from idor_check.client import account_tokens
from idor_check.config import Config, load_config
from idor_check.openapi_import import load_cases_from_openapi
from idor_check.report import result_row, write_report
from lab.settings import lab_mode

# Avoid rich tracebacks that might expose local variables containing credentials.
app = typer.Typer(pretty_exceptions_enable=False)


# A callback keeps "run" as an explicit subcommand even with just one command.
@app.callback()
def main() -> None:
    """Check access for configured accounts and resources. No arguments or return value."""


async def run_cases(config: Config) -> list[dict[str, str]]:
    """Return rows for the given config. Invalid lab settings raise ValueError."""
    # Resolve tokens once so the checker can compare distinct accounts.
    tokens = account_tokens(config.accounts)
    rows: list[dict[str, str]] = []
    for case in config.cases:
        verdict = await check_case(
            config.base_url,
            case,
            account_token_envs=tokens,
            allowed_hosts=config.allowed_hosts,
            verify_lab=config.start_lab,
        )
        rows.append(result_row(case, verdict))
    return rows


@app.command()
def run(config: Path) -> None:
    """Read a YAML path and write results. Return nothing or raise typer.Exit on failure."""
    try:
        settings = load_config(config)
        mode = "local target"
        if settings.start_lab:
            mode = lab_mode()
        rows = asyncio.run(run_cases(settings))
        typer.echo(f"IDOR check ({mode})")
        write_report(rows)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    except KeyError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    except OSError:
        typer.echo(
            "Cannot write report.json. Check directory permissions and disk space.", err=True
        )
        raise typer.Exit(1) from None


@app.command()
def ui(config: Path | None = None) -> None:
    """Serve the UI with an optional YAML host list. Invalid config raises typer.Exit."""
    import uvicorn

    from idor_check.web import app as web_app

    if config:
        try:
            web_app.state.allowed_hosts = load_config(config).allowed_hosts
        except ValueError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from None
    # Stay private to this machine and avoid logging request URLs.
    typer.echo("Open http://127.0.0.1:8765")
    uvicorn.run(web_app, host="127.0.0.1", port=8765, access_log=False)


@app.command()
def orders_demo() -> None:
    """Print six order comparisons. No inputs or return. Bad mode raises typer.Exit."""
    from lab.orders import compare_order, owners

    try:
        typer.echo(f"Orders demo ({lab_mode()})")
        for number in (1, 2, 3):
            rows = asyncio.run(compare_order(number, list(owners)))
            for row in rows:
                typer.echo(
                    f"/orders/{number}  {row['owner']} vs {row['other']}  {row['result']}"
                )
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None


@app.command("import-openapi")
def import_openapi(
    spec: Path,
    out: Path = typer.Option(..., "--out", help="YAML file to write the cases section to."),
) -> None:
    """Read an OpenAPI spec and write a skeleton cases section for human editing.

    The import step only discovers candidate paths; it does not know who owns
    each resource, so owner, resource_id and is_public must still be filled in.
    """
    try:
        candidates = load_cases_from_openapi(spec)
    except (OSError, UnicodeError):
        typer.echo(f"Cannot read spec file {spec}.", err=True)
        raise typer.Exit(1) from None
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None

    cases = [
        {
            "path_template": item["path_template"],
            "resource_id": "FILL_IN",
            "owner": "FILL_IN",
            "is_public": False,
        }
        for item in candidates
    ]
    try:
        # Safe dumping prevents YAML tags; anchor/alias duplicates are disabled
        # so the output is easy for a human to read and edit.
        out.write_text(
            yaml.safe_dump({"cases": cases}, default_flow_style=False, sort_keys=False),
            encoding="utf-8",
        )
    except OSError:
        typer.echo(f"Cannot write output file {out}.", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Imported {len(cases)} candidate path(s) to {out}")
