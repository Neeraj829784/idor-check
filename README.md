# idor-check

A Python 3.12 exercise in checking whether one signed-in user can read another
user's private invoice. This kind of access-control flaw is called an insecure
direct object reference (IDOR) or broken object level authorization (BOLA).

The checker supports two ways to run the same FastAPI invoice lab. It sends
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

## Run both modes in memory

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
per case. It omits headers, tokens and invoice contents. A completed check
exits with code 0 even when it finds a problem. Review each verdict, since
zero findings can include inconclusive cases.

| Invoice | Owner | Other user | Secure (default) | Vulnerable |
| --- | --- | --- | --- | --- |
| 1, private | alice | bob | pass | potential_idor |
| 2, private | bob | alice | pass | potential_idor |
| 3, public | alice | bob | pass | pass |

The public invoice is readable by both signed-in users. It checks that the
tool can distinguish intentional sharing from an exposed private invoice.

## Decision table

The checker requests the invoice as its owner first. If the baseline fails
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

## Limits and responsible use

- The lab covers three seeded invoices, two identities and read access only.
- Keep `owner` and `public` aligned with the intended policy. Marking a private
  invoice public can hide a leak.
- JSON equality can miss partial disclosure. A denial can also mean an expired
  login or a missing resource. A pass applies only to that case.
- Use disposable lab credentials. Only test apps you own or have explicit
  permission to test.

## Development

```bash
pytest -q
ruff check .
ruff format --check .
unset LAB_ALICE_TOKEN LAB_BOB_TOKEN
```

Released under the [MIT License](LICENSE).

## Testing your own API

Only test systems you own or have permission to test. This exercise supports
the supplied invoice API only. For a second copy, start Uvicorn with
`--host 127.0.0.1 --port 9000` and change the network settings in a copy of
`config.uvicorn.yaml`. Keep the existing cases.

```yaml
start_lab: false
base_url: http://localhost:9000
allowed_hosts: ["127.0.0.1:8000", "localhost:9000"]
```

The default list contains `127.0.0.1` and `localhost`. You can narrow it by
host and port. Adding a host cannot enable a third address or skip lab
verification. The client pins localhost to IPv4 loopback and refuses redirects.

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
host restriction. Select `http://lab.test` for an in-memory run using the
UI process's own `LAB_MODE`. The host list only applies to network requests.

1. Use the two seeded accounts, alice and bob. Blank token fields use the
   environment. Entered values must match it and clear on submission. Remove
   an account to enable its replacement.
2. Keep the path `/invoices/{id}`. Choose an ID from 1 to 3, the intended
   owner and whether sharing is public. You can compare up to 24 cases.
3. Confirm permission and choose **Run IDOR check**. Expand a result to see
   status codes and the first 1,024 characters of each redacted lab body.
   Browser runs do not write a report file.

Stop the UI with Ctrl+C and run `kill "$lab_pid"` to stop the lab. Restart
the lab with `LAB_MODE=secure` to see how the same checks pass.
