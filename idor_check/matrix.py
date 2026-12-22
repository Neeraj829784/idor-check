"""Run the IDOR check across a full account-vs-resource matrix.

Each case already identifies an owner. The matrix tests every OTHER account
against that resource. Bounds on requests and rate protect the target from
accidental overload; if the matrix would exceed the limit we stop rather than
silently truncate, because partial results could hide real access issues.
"""

import asyncio

from idor_check.checker import compare_resource
from idor_check.config import Case, Config


class RequestLimitReached(Exception):
    """Raised when the configured request cap cannot cover the full matrix."""


async def run_matrix(
    config: Config,
    tokens: dict[str, str],
) -> tuple[list[dict[str, object]], list[dict[str, str]]]:
    """Return grouped summaries and flat detail rows for a full matrix check.

    Every case is read once by its owner to establish a baseline, then once by
    every other account. The request count is bounded by max_requests; if the
    matrix needs more, RequestLimitReached is raised.

    Args:
        config: Validated configuration with accounts, cases and limits.
        tokens: Resolved bearer token for each account name.

    Returns:
        A tuple of (grouped summaries, flat detail rows).

    Raises:
        RequestLimitReached: If the total required requests exceed max_requests.
        ValueError: Passed through from compare_resource for bad settings.
    """
    # Baseline owner read plus one read for every non-owner account.
    required_requests = _count_required_requests(config)
    if required_requests > config.max_requests:
        raise RequestLimitReached(
            f"Matrix needs {required_requests} requests, but max_requests is "
            f"{config.max_requests}. Raise max_requests or reduce the case/account count."
        )

    # A small delay between requests keeps the rate conservative on real targets.
    delay_seconds = 1.0 / config.requests_per_second
    flat_rows: list[dict[str, str]] = []
    summary_map: dict[tuple[str, str, str], dict[str, object]] = {}

    for case in config.cases:
        key = (case.path_template, case.resource_id, case.owner)
        summary = _empty_summary(case)
        summary_map[key] = summary

        for account in config.accounts:
            name = account.name
            if name == case.owner:
                continue
            await _enforce_rate_delay(delay_seconds, flat_rows)
            verdict, _, _ = await compare_resource(
                config.base_url,
                case,
                account_token_envs=tokens,
                allowed_hosts=config.allowed_hosts,
                verify_lab=config.start_lab,
                other=name,
            )
            flat_rows.append(_detail_row(case, name, verdict))
            _update_summary(summary, verdict)

    return list(summary_map.values()), flat_rows


def _count_required_requests(config: Config) -> int:
    """Count owner baselines plus all non-owner reads for every case."""
    account_count = len(config.accounts)
    total = 0
    for _case in config.cases:
        # One baseline read per case plus one read for every other account.
        total += account_count
    return total


def _empty_summary(case: Case) -> dict[str, object]:
    """Return a fresh summary dict for a single case."""
    return {
        "path": case.path_template.format(id=case.resource_id),
        "owner": case.owner,
        "is_public": case.is_public,
        "total": 0,
        "pass": 0,
        "potential_idor": 0,
        "inconclusive": 0,
    }


def _detail_row(case: Case, other: str, verdict: str) -> dict[str, str]:
    """Return a flat row for one other-account comparison."""
    return {
        "path": case.path_template.format(id=case.resource_id),
        "owner": case.owner,
        "other": other,
        "is_public": str(case.is_public),
        "result": verdict,
    }


def _update_summary(summary: dict[str, object], verdict: str) -> None:
    """Increment counters for a verdict. Unknown verdicts count as inconclusive."""
    summary["total"] = int(summary["total"]) + 1
    if verdict in summary:
        summary[verdict] = int(summary[verdict]) + 1
    else:
        summary["inconclusive"] = int(summary["inconclusive"]) + 1


async def _enforce_rate_delay(
    delay_seconds: float,
    previous_rows: list[dict[str, str]],
) -> None:
    """Sleep between matrix requests to respect the configured rate limit."""
    # The first request needs no delay; subsequent calls pause briefly.
    if previous_rows:
        # Async sleep yields control without blocking other coroutines.
        await asyncio.sleep(delay_seconds)
