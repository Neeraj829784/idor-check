# idor-check

A Python 3.12 tool for checking whether one signed-in user can read another
user's private resource. This kind of access-control flaw is called an insecure
direct object reference (IDOR) or broken object level authorization (BOLA).

The checker is generic: you supply accounts, resource templates and owners.
Two bundled FastAPI demos (invoices and orders) show how it works, but the
core library accepts any `base_url`, `path_template` and account names.

## Invoice demo

The bundled invoice demo shows the flaw using two fake users. It sends
GET requests only and accepts exactly the following addresses.

| Config | `base_url` | `start_lab` | What runs |
| --- | --- | --- | --- |
| `config.example.yaml` | `http://lab.test` | `true` | In-memory app inside the CLI |
| `config.uvicorn.yaml` | `http://127.0.0.1:8000` | `false` | An existing local lab process |
| Alternate lab | `http://localhost:9000` | `false` | The same lab on port 9000 |

Omitting `start_lab` means `false`. **Upgrading an existing config?** Add
`start_lab: true` beside `base_url: http://lab.test` to keep using the in-memory
lab. The CLI rejects conflicting settings and other URLs. It never starts a
fallback app if the separate lab is unavailable.

## Run both invoice demo modes in memory

From Bash with Python 3.12 installed, clone the repo and install the project.

```bash
git clone https://github.com/Neeraj829784/idor-check.git
cd idor-check
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
cp config.example.yaml config.yaml
```

Generate disposable credentials for the two fake users in the current shell.
Keep shell tracing off so the values stay out of terminal logs.

```bash
set +x
export LAB_ALICE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
export LAB_BOB_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
LAB_MODE=secure idor-check run config.yaml
LAB_MODE=vulnerable idor-check run config.yaml
```

Each command starts its own lab, prints a table and replaces `report.json`
in the current directory. The report includes a finding count and one result
per case. It omits headers, tokens and resource contents. A completed check
exits with code 0 even when it finds a problem. Review each verdict, since
zero findings can include inconclusive cases.

| Case | Owner | Other user | Secure (default) | Vulnerable |
| --- | --- | --- | --- | --- |
| 1, private | alice | bob | pass | potential_idor |
| 2, private | bob | alice | pass | potential_idor |
| 3, public | alice | bob | pass | pass |

The public resource is readable by both signed-in users. It checks that the
tool can distinguish intentional sharing from an exposed private record.

## Decision table

The checker requests the resource as its owner first. If the baseline fails
or the returned owner differs from the configured owner, it skips the second
request. Success means an HTTP 2xx response.

| Owner | Other user | Expected visibility and data | Result |
| --- | --- | --- | --- |
| Failed or wrong owner | Skipped | Any | inconclusive |
| Succeeded | 401, 403 or 404 | Any | pass |
| Succeeded | Succeeded | Public, including identical data | pass |
| Succeeded | Succeeded | Private, equal parsed JSON | potential_idor |
| Succeeded | Succeeded | Private, different JSON | inconclusive |
| Succeeded | Any other status | Any | inconclusive |

## Check a separately running Uvicorn lab

Use the same Bash session with the virtual environment and disposable tokens
from setup. Start the lab in the background so the CLI inherits the same tokens.

```bash
LAB_MODE=vulnerable python -m uvicorn lab.app:app --host 127.0.0.1 --port 8000 &
lab_pid=$!
```

Wait for Uvicorn to announce startup, then run the checker and stop the server.

```bash
idor-check run config.uvicorn.yaml
kill "$lab_pid"
```

Expect two findings. Repeat with `LAB_MODE=secure` on the **server** for zero.
The CLI ignores its own `LAB_MODE` for this config. You can also open the
[local API docs](http://127.0.0.1:8000/docs) while Uvicorn is running.

Before sending either user's bearer token, the checker sends a fresh random
challenge to `GET /_lab/proof`. The lab uses both disposable tokens to compute
a matching proof. This helps catch another process listening on the same port
or a server started with different credentials. If verification fails, stop
the old lab and restart it from the same shell as the checker. HTTPX ignores
environment proxies and never follows redirects.

## Three-user orders demo

From the installed environment, run these commands. The demo runs entirely
in memory and needs no tokens or separate server.

```bash
LAB_MODE=secure idor-check orders-demo
LAB_MODE=vulnerable idor-check orders-demo
LAB_MODE=vulnerable idor-check ui
```

Each order is private. Maya owns order 1, Noah owns order 2 and Zoe owns
order 3. The CLI prints six comparisons, with six passes in secure mode and
six potential findings in vulnerable mode. It does not write a report file.

Open [the UI](http://127.0.0.1:8765) and choose **Orders · in memory**.
Use **Add reader** for additional simulated identities with unique names.
**Add case** adds another order ID. Its owner is filled in automatically.
Confirm permission and select **Run IDOR check**. Each card groups one
expandable line per non-owner. The summary counts comparisons, so adding
one reader to the three default cases increases the count from six to nine.
Restart the UI with `LAB_MODE=secure` to switch modes.

## Limits and responsible use

| Feature | Supported scope |
| --- | --- |
| HTTP methods | GET only |
| ID location | In the URL path, via a `{id}` placeholder |
| IDs | User-supplied known values; no enumeration or discovery |
| Accounts | Two or more, with inline `token` or `token_env` |
| Resources | Known IDs listed with their owner and intended visibility |
| Bundled demos | `/invoices/{id}` (Alice/Bob) and `/orders/{id}` (Maya/Noah/Zoe) |
| Network destinations | Any host in `allowed_hosts`; bundled labs verify proof challenge |
| In-memory runs | Both demos, with no network target |
| Web results | Up to 24 cases per run, one comparison per other account |

Arbitrary hosts, custom path templates and external accounts are supported
through YAML or the web UI. The tool never sends POST, PUT or DELETE to a
target, never guesses IDs, and never enumerates endpoints. The browser sends
its form to the local UI server by POST.

Only test systems you own or have explicit permission to test. Use disposable
credentials for every account. Marking a private resource public can hide a leak.
JSON equality may miss partial disclosure. A pass applies only to the comparison
shown.

## Development

```bash
pytest -q
ruff check .
ruff format --check .
unset LAB_ALICE_TOKEN LAB_BOB_TOKEN
```

Released under the [MIT License](LICENSE).

## Testing your own API

Copy `config.generic.yaml` and edit it for your target. Set `base_url` and
`allowed_hosts`, add at least two accounts with `token` or `token_env`, and
add one or more cases. Each case needs a `{id}` placeholder in the URL path,
a known user-supplied `resource_id`, the owning account name and the intended
`is_public` flag.

```yaml
start_lab: false
base_url: http://127.0.0.1:8000
allowed_hosts: ["127.0.0.1", "localhost"]
accounts:
  - name: alice
    token_env: ALICE_API_TOKEN
  - name: bob
    token_env: BOB_API_TOKEN
cases:
  - path_template: /api/documents/{id}
    resource_id: "42"
    owner: alice
    is_public: false
```

Only use this tool on systems you own or have explicit permission to test.
The checker sends GET requests only, does not discover endpoints, and does not
enumerate or guess IDs. Every resource must be listed with its owner.

## Restricting an allowed host

Network mode supports any host listed in `allowed_hosts`. For a second copy
of the bundled demo lab, start Uvicorn with `--host 127.0.0.1 --port 9000` and
change the network settings in a copy of `config.uvicorn.yaml`.

```yaml
start_lab: false
base_url: http://localhost:9000
allowed_hosts: ["127.0.0.1:8000", "localhost:9000"]
```

The default list contains `127.0.0.1` and `localhost`. You can narrow it by
host and port. Adding a host cannot skip verification of the bundled lab.
The client pins `localhost` to IPv4 loopback and refuses redirects.

## Web UI

From the activated environment with both disposable lab tokens set, start
the local server and the UI in the same Bash session.

```bash
LAB_MODE=vulnerable python -m uvicorn lab.app:app --host 127.0.0.1 --port 8000 &
lab_pid=$!
idor-check ui
```

Open [idor-check](http://127.0.0.1:8765). The default target is the verified
lab on port 8000. Use `idor-check ui config.uvicorn.yaml` to apply a YAML
host restriction. Choose **Orders demo** for the in-memory simulation.
The host list only applies to network requests.

1. Enter the target `base URL`. Presets include the local demo lab ports and the
   in-memory demo host. Any `http://` host in `allowed_hosts` works.
2. Add two or more accounts. Blank token fields fall back to a `token_env`
   variable; entered values clear on submission.
3. Add cases with any path template containing `{id}`. Choose a known
   `resource_id`, the intended owner and whether the resource is public.
   The UI compares the owner with every other account.
4. Confirm permission and choose **Run IDOR check**. Expand a result to see
   status codes and the first 1,024 characters of each redacted response body.
   Browser runs do not write a report file.

Stop the UI with Ctrl+C and run `kill "$lab_pid"` to stop the lab. Restart
the lab with `LAB_MODE=secure` to see how the same checks pass.
