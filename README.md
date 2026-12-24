<h1 align="center">idor-check</h1>

<p align="center"><strong>Test who can read each API record.</strong><br>
A Python CLI and local dashboard for checking object-level authorization.</p>

<p align="center">
  <a href="#dashboard-demo">Demo</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#reading-the-results">Verdicts</a> ·
  <a href="docs/how-it-works.md">How it works</a>
</p>

**Can Noah read Maya’s private order?** Both users can sign in, but only Maya should see what she bought. If the API returns the same private order to Noah, `idor-check` flags a possible **insecure direct object reference (IDOR)**.

## Dashboard demo

The built-in orders lab gives Maya, Noah and Zoe one private order each. The dashboard compares each owner with the other two readers. That gives **six comparisons** using simulated accounts.

[![Orders dashboard with three accounts and a separate owner for each order](docs/screenshots/orders-setup.png)](docs/screenshots/orders-setup.png)

### Same order, different access rules

**With the ownership check**, Maya can read order 1. Noah gets a `403 Forbidden`. All six comparisons pass.

[![Pass for order 1. Maya receives 200 and Noah receives 403.](docs/screenshots/order-pass.png)](docs/screenshots/clean-run.png)

**Without the ownership check**, Noah gets the same private order as Maya. The dashboard flags all six comparisons for review.

[![Potential IDOR for order 1. Maya and Noah both receive 200 and the same private record.](docs/screenshots/order-flagged.png)](docs/screenshots/findings-run.png)

### What if sharing is intentional?

The invoice lab includes two private invoices and one public invoice. Here, both accounts can read all three. **Only the two private invoices are flagged.** The third passes because the lab marks it as public.

[![Two private invoices flagged for review and one public invoice marked pass](docs/screenshots/invoice-detail.png)](docs/screenshots/invoices-vulnerable.png)

[See the full dashboard screenshots →](docs/screenshots/)

## Quick start

The commands below use Python 3.12 and Bash. The orders demo runs in memory with no credentials or separate API server.

```bash
git clone https://github.com/Neeraj829784/idor-check.git
cd idor-check
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
idor-check ui
```

1. Open the local address printed in the terminal and select **Orders demo**.
2. Confirm permission, select **Run IDOR check**, then expand **maya vs noah**.
3. To compare the two modes, stop the server with `Ctrl+C`, restart it with `LAB_MODE=vulnerable idor-check ui`, and repeat the demo.

**Prefer the terminal?** Run both versions of the same lab.

```bash
LAB_MODE=secure idor-check orders-demo
LAB_MODE=vulnerable idor-check orders-demo
```

The terminal prints one line per comparison. For Maya and Noah, the result changes from `pass` to `potential_idor`.

## Reading the results

The checker reads the record as its owner first. For configured cases, the API must return a JSON object with an `owner` field that matches the expected account. If that check fails, the checker skips the other read.

| Verdict | What the checker observed |
| --- | --- |
| 🟢 `pass` | The other reader received 401, 403 or 404, or successfully read a public record. |
| 🔴 `potential_idor` | The other reader received the same parsed JSON as the owner for a private record. |
| 🟡 `inconclusive` | The owner check failed, the private responses differed, or the other reader received an unexpected status. |

**Review the access rule before confirming a finding.** A filtered response can still reveal private fields. A pass covers only the comparison shown. A denied read also passes for a public record, so check separately that intended sharing works.

## CLI and reports

| Command | Purpose |
| --- | --- |
| `orders-demo` | Print six simulated comparisons in the terminal. |
| `ui` | Start a local dashboard with expandable results for each reader. |
| `run` | Check YAML cases with the default `account_1` and `account_2` pair and write `report.json`. |
| `run --matrix` | Compare each owner with every other configured account and group results by record. |
| `import-openapi` | Draft cases from an OpenAPI file. Review each ID, owner and visibility setting. |
| `discover` | Expand cases from a list of records. Confirm that the requesting account actually owns each one. |

<details>
<summary><strong>Reproduce the invoice results and inspect a report</strong></summary>

The [example configuration](config.example.yaml) uses the in-memory invoice lab. These commands create temporary credentials inside a subshell. Each run replaces `report.json` in the current directory.

```bash
(
  set +x
  export LAB_ACCOUNT_1_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
  export LAB_ACCOUNT_2_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
  LAB_MODE=secure idor-check run config.example.yaml
  LAB_MODE=vulnerable idor-check run config.example.yaml
)
```

Expect **0 findings** followed by **2 findings**. Both runs can exit successfully. Check `findings` and review the individual entries in `cases` for inconclusive results. Matrix reports also include `summaries`.

</details>

## Scope and limitations

Use only isolated labs or systems you have explicit permission to test. The [HTTP client](idor_check/client.py) uses GET, checks allowed hosts and disables redirects and environment proxies. It supports plain HTTP only. Use disposable accounts.

- **Reports and screenshots** — CLI reports omit headers, tokens and response bodies, but include account names, paths and IDs. Dashboard previews can contain private data. The screenshots above use synthetic records and hide the response bodies.
- **Request limits** — Matrix mode estimates the number of requests before a run. It can repeat the owner read for each comparison, so the actual count can exceed the estimate.
- **Case preparation** — OpenAPI import recognizes `id` and names ending in `_id`. Runnable cases need a literal `{id}` placeholder. List discovery expects a JSON array of objects. The [VAmPI lab notes](examples/README.md) cover an example that needed a manual case.

## Development

With the development dependencies installed, run the test suite and style checks from the repository root.

```bash
python -m pytest -q
ruff check .
ruff format --check .
```

[Comparison logic](idor_check/checker.py) · [Lab tests](tests/test_end_to_end.py) · [MIT license](LICENSE)
