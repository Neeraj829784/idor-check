[![idor-check • API authorization testing • Watch the 90-second narrated dashboard demo](docs/screenshots/cover.png)](https://neeraj829784.github.io/idor-check/)

<p align="center">
  <a href="https://neeraj829784.github.io/idor-check/"><strong>▶ Play the demo</strong></a> &nbsp; · &nbsp;
  <a href="#try-the-orders-demo">Quick start</a> &nbsp; · &nbsp;
  <a href="docs/screenshots/">Screenshots</a> &nbsp; · &nbsp;
  <a href="docs/how-it-works.md">How it works</a>
</p>

**Can Noah read Maya’s private order?** Both users can sign in. Only Maya should see her order.

`idor-check` is a Python CLI and local dashboard for testing object-level authorization. It compares the owner’s response with each other reader’s response and flags matching private records as potential insecure direct object references (IDOR).

[![Real dashboard with three simulated accounts, their orders and the permission check](docs/screenshots/orders-setup.png)](docs/screenshots/orders-setup.png)

## What changes when the ownership check is missing?

In the secure lab, Maya receives **200 OK** and Noah receives **403 Forbidden**. In the vulnerable lab, Noah receives the same private record as Maya. All six comparisons change from a pass to a finding for review.

[![The first order in both lab modes. Noah’s response changes from 403 to 200 while Maya’s stays at 200.](docs/screenshots/overview.gif)](docs/screenshots/)

[Secure run](docs/screenshots/clean-run.png) · [Vulnerable run](docs/screenshots/findings-run.png) · [Download the narrated MP4](https://raw.githubusercontent.com/Neeraj829784/idor-check/main/docs/screenshots/walkthrough.mp4)

## When two successful reads are correct

The invoice lab includes an intentionally public record. Both accounts can read all three invoices in vulnerable mode, but only the **two private invoices** need review.

[![Dashboard results showing two potential IDORs and one pass for the public invoice](docs/screenshots/invoice-detail.png)](docs/screenshots/invoices-vulnerable.png)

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

Compare the [secure results](docs/screenshots/invoices-secure.png) with the [vulnerable results](docs/screenshots/invoices-vulnerable.png) from the same [invoice lab](lab/app.py).

| Invoice | Owner | Other reader | Secure mode | Vulnerable mode |
| --- | --- | --- | --- | --- |
| 1 · Private | `account_1` | `account_2` | `pass` | `potential_idor` |
| 2 · Private | `account_2` | `account_1` | `pass` | `potential_idor` |
| 3 · Public | `account_1` | `account_2` | `pass` | `pass` |

<details>
<summary>Run the invoice lab from the command line</summary>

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

</details>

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
