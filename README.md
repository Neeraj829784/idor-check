# idor-check

**Who can read each API record?** `idor-check` is a Python CLI and local dashboard for reviewing object-level authorization. It compares an owner’s access with other accounts and flags matching private records as possible insecure direct object references (IDOR).

[Watch the narrated 90-second walkthrough](docs/screenshots/walkthrough.mp4) · [Dashboard gallery](docs/screenshots/) · [Try the orders demo](#try-the-orders-demo) · [Compare invoice results](#compare-invoice-results) · [Read the verdicts](#read-the-verdicts) · [How it works](docs/how-it-works.md)

![Six order checks pass with ownership enforcement and six are flagged without it. The public invoice remains readable in both modes.](docs/screenshots/overview.gif)

The walkthrough uses synthetic data from two in-memory labs. The same response can be a warning for a private order and the expected result for a public invoice.

| Lab | Secure mode | Missing ownership check |
| --- | --- | --- |
| Three private orders | [6 passes](docs/screenshots/clean-run.png) | [6 potential IDORs](docs/screenshots/findings-run.png) |
| Two private invoices and one public invoice | [3 passes](docs/screenshots/invoices-secure.png) | [2 potential IDORs and 1 pass](docs/screenshots/invoices-vulnerable.png) |

## Try the orders demo

Maya, Noah and Zoe each own one private order. Each order has two other possible readers, giving you **six comparisons**. The demo runs in memory with simulated identities. You don’t need credentials or a running API.

From the repository root, use Python 3.12 and a Bash shell.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'

LAB_MODE=secure idor-check orders-demo
LAB_MODE=vulnerable idor-check orders-demo
```

In secure mode, all six comparisons pass. In vulnerable mode, all six return `potential_idor`. Here’s how the first comparison changes.

```text
Orders demo (secure)
/orders/1  maya vs noah  pass

Orders demo (vulnerable)
/orders/1  maya vs noah  potential_idor
```

**Prefer a visual walkthrough?** Run `LAB_MODE=vulnerable idor-check ui`, open [127.0.0.1:8765](http://127.0.0.1:8765/), select **Orders demo**, confirm permission and click **Run IDOR check**. Expand a comparison to inspect the synthetic responses side by side.

## Compare invoice results

The [invoice lab](lab/app.py) adds a public invoice as a control. Both accounts should be able to read it in either mode. Only the two private invoices should change when the lab switches modes.

| Invoice | Owner | Other reader | Secure mode | Vulnerable mode |
| --- | --- | --- | --- | --- |
| 1 · Private | `account_1` | `account_2` | `pass` | `potential_idor` |
| 2 · Private | `account_2` | `account_1` | `pass` | `potential_idor` |
| 3 · Public | `account_1` | `account_2` | `pass` | `pass` |

Use the same virtual environment and the bundled [example configuration](config.example.yaml). This block creates disposable credentials in a subshell. Each run replaces `report.json` in the current directory.

```bash
(
  set +x
  export LAB_ACCOUNT_1_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
  export LAB_ACCOUNT_2_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
  LAB_MODE=secure idor-check run config.example.yaml
  LAB_MODE=vulnerable idor-check run config.example.yaml
)
```

Expect **0 findings** followed by **2 findings**. Both runs can exit successfully. For automated checks, read `findings` and inspect the individual `cases` for inconclusive results. The [end-to-end test](tests/test_end_to_end.py) checks both modes.

## Read the verdicts

The [comparison logic](idor_check/checker.py) starts with the owner. A successful response must contain a JSON object whose `owner` matches the configured account. This establishes that the object exists and that the test is using the intended identity.

| Observation | Verdict |
| --- | --- |
| The owner request fails with a non-2xx status or the owner field is missing or mismatched | `inconclusive` · Skip the other read |
| The other account receives 401, 403 or 404 | `pass` · No exposure observed |
| The other account can read an intentionally public object | `pass` · Sharing is expected |
| The other account receives the same parsed JSON for a private object | `potential_idor` · Review the access policy |
| The private responses differ, or the other account returns an unexpected status | `inconclusive` · Inspect the difference |

A different response can still expose private fields. A `pass` covers only the comparison shown. In particular, the checker accepts a denial even for a public object, so it cannot confirm that public sharing works.

## Coverage and limits

- **Account selection.** The default CLI run uses the `account_1` and `account_2` pair. [Matrix mode](idor_check/matrix.py) (`run --matrix`) and the web UI compare each owner with every configured non-owner. Matrix reports add per-resource summaries.
- **Request estimates.** Matrix mode checks an estimate against `max_requests` and spaces out comparisons. It can repeat the owner read for each comparison, so the estimate can undercount actual requests.
- **Case preparation.** [OpenAPI import](idor_check/openapi_import.py) recognizes parameters named `id` or ending in `_id`. Runnable cases require a literal `{id}` placeholder. [List discovery](idor_check/discovery.py) expects a JSON array of objects and assumes the requesting account owns the returned items. Review ownership and visibility before trusting generated cases.
- **Lab experience.** A previous [VAmPI exercise](examples/README.md) flagged a private book shared across accounts. It also exposed two limits in case preparation. The spec used `{book_title}`, and the list response wrapped its array inside a `Books` field. The exercise used a manually defined case.

## Scope and privacy

Use only systems you own or have explicit written permission to test. The [HTTP client](idor_check/client.py) uses GET requests, checks allowed hosts and disables redirects and environment proxies. The checker supports plain HTTP only. Keep testing in an isolated lab with disposable accounts.

[CLI reports](idor_check/report.py) omit headers, tokens and response bodies. They still contain paths, resource IDs and account names. The web UI displays response previews, so review screenshots before sharing.

## Development

With the development dependencies installed, run the tests and style checks from the repository root.

```bash
python -m pytest -q
ruff check .
ruff format --check .
```

[MIT License](LICENSE)
