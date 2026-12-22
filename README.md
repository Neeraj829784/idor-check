# idor-check

A Python 3.12 access-control checker that compares what a resource owner can see
with what every other configured account can see. It flags cases where a
private object is readable by someone who should not have access. The tool works
with any HTTP API, not just the bundled demo labs.

## How it works

idor-check reads a YAML config (or a web form), resolves account tokens, then
for each configured case it:

1. Fetches the resource as the declared owner.
2. Fetches the same resource as every other configured account.
3. Returns `pass`, `potential_idor` or `inconclusive` based on the comparison.

The decision table is:

| Owner baseline | Other response | Result |
| --- | --- | --- |
| Failed or wrong owner | Skipped | `inconclusive` |
| Succeeded | 401, 403 or 404 | `pass` |
| Succeeded | Succeeded, public case | `pass` |
| Succeeded | Succeeded, private case, identical JSON | `potential_idor` |
| Succeeded | Succeeded, private case, different JSON | `inconclusive` |
| Succeeded | Any other status | `inconclusive` |

For a step-by-step explanation of the code path, see [docs/how-it-works.md](docs/how-it-works.md).

## Background

This tool targets weaknesses described by OWASP Top 10:2025 **A01 Broken Access
Control**, specifically:

- **CWE-639** – Authorization Bypass Through User-Controlled Key
- **CWE-862** – Missing Authorization

It deliberately does **not** cover CORS misconfiguration, JWT tampering, CSRF,
SSRF, or force browsing outside the supplied IDs.

## Quick start

Install the project in a Python 3.12 virtual environment:

```bash
git clone https://github.com/Neeraj829784/idor-check.git
cd idor-check
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
cp config.example.yaml config.yaml
```

Generate disposable tokens for the demo lab, then run both modes:

```bash
set +x
export LAB_ACCOUNT_1_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
export LAB_ACCOUNT_2_TOKEN="$(python -c 'import secrets; print(secrets.token_hex())')"
LAB_MODE=secure idor-check run config.yaml
LAB_MODE=vulnerable idor-check run config.yaml
```

Expected output for the demo:

| Case | Owner | Other user | Secure | Vulnerable |
| --- | --- | --- | --- | --- |
| 1, private | account_1 | account_2 | pass | potential_idor |
| 2, private | account_2 | account_1 | pass | potential_idor |
| 3, public | account_1 | account_2 | pass | pass |

### Web UI

Start the demo lab and the UI:

```bash
LAB_MODE=vulnerable python -m uvicorn lab.app:app --host 127.0.0.1 --port 8000 &
lab_pid=$!
idor-check ui
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765), confirm permission, and click
**Run IDOR check**. Change `LAB_MODE` to `secure` on the lab process to see the
same checks pass.

![Clean run](docs/screenshots/clean-run.png)
![Run with findings](docs/screenshots/findings-run.png)

See [docs/screenshots/README.md](docs/screenshots/README.md) for the exact shots
to capture.

## Testing your own API

Copy `config.generic.yaml` and edit it for your target. Each case needs a `{id}`
placeholder in the URL path, a known user-supplied `resource_id`, the owning
account name and the intended `is_public` flag.

```yaml
start_lab: false
base_url: http://127.0.0.1:8000
allowed_hosts: ["127.0.0.1", "localhost"]
accounts:
  - name: account_1
    token_env: ACCOUNT_1_API_TOKEN
  - name: account_2
    token_env: ACCOUNT_2_API_TOKEN
cases:
  - path_template: /api/documents/{id}
    resource_id: "42"
    owner: account_1
    is_public: false
```

Run it:

```bash
export ACCOUNT_1_API_TOKEN=...
export ACCOUNT_2_API_TOKEN=...
idor-check run myapi.yaml
```

Or use the web UI and enter the base URL, accounts, and cases directly.

## Verified against a real vulnerable API

This tool has been tested against [OWASP VAmPI](https://github.com/erev0s/VAmPI),
a real intentionally vulnerable API, not the bundled `lab/` demos. VAmPI's
`GET /books/v1/{book_title}` endpoint is documented as owner-only, but
`idor-check` flagged it as `potential_idor`: account `bob` could read account
`alice`'s private book and its `secret` field.

```text
/books/v1/alice_book  alice  bob  False  potential_idor
```

This confirms that the core detection logic generalizes beyond the project's
own teaching labs.

### Known limitations found during this test

- **OpenAPI import** currently only recognizes path parameters named exactly
  `id` or ending in `_id` (for example `{id}`, `{invoice_id}`). It did not
  recognize VAmPI's `{book_title}` or `{username}` parameters, so it imported
  zero candidates from VAmPI's spec. APIs that use other parameter naming must
  currently be written by hand.
- **Discovery** currently expects a list endpoint to return a plain JSON array of
  objects. It failed on VAmPI because VAmPI wraps its list response as
  `{"Books": [...]}` rather than a bare array. Discovery against APIs with a
  wrapped list response currently requires manual case writing instead.
- The **core detection engine** (the owner-vs-other comparison and decision
  table) worked correctly and found the real vulnerability once cases were
  written by hand, so these are gaps in the convenience layers, not the
  underlying detection logic.

See [`examples/README.md`](examples/README.md) for the full reproduction steps.

## Safety design

- **GET only** – The checker never sends POST, PUT, PATCH, DELETE or any other
  mutating method.
- **allowed_hosts** – `idor_check/client.py::lab_client` rejects any host not
  explicitly listed, before tokens are read or requests are sent.
- **Redirect blocking** – HTTPX is configured with `follow_redirects=False` and
  `trust_env=False`; `localhost` is pinned to `127.0.0.1` so a redirect cannot
  escape the allow-list.
- **Token redaction** – `idor_check/web.py::preview` strips every account token
  from response bodies and the CLI never writes headers, tokens, or bodies to
  `report.json`.
- **No enumeration** – The tool uses only the IDs and endpoints you supply; it
  never guesses IDs or discovers paths.
- **textContent rendering** – The browser UI inserts all values with
  `textContent`, never `innerHTML`.

## Limitations

- Only GET requests are supported.
- The ID must be in the URL path via a `{id}` placeholder.
- Every target host must be listed in `allowed_hosts`.
- You must supply known IDs; the tool does not enumerate or discover resources.
- A `pass` applies only to the exact comparison shown.
- Identical JSON is treated as exposure; partial disclosure may be missed.

## Ethical use

Only run idor-check against systems you own or have explicit written permission
to test. Use disposable credentials for every account. A clean result does not
guarantee that no access-control bug exists; it only means the configured cases
did not reveal one.

## Development

```bash
pytest -q
ruff check .
ruff format --check .
unset LAB_ACCOUNT_1_TOKEN LAB_ACCOUNT_2_TOKEN
```

Released under the [MIT License](LICENSE).
