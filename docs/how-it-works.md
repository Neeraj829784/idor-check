# How idor-check evaluates one case

This page walks through a single check step by step, naming the function and
file that performs each part.

## The inputs

A case is just a small rule:

```yaml
- path_template: /api/documents/{id}
  resource_id: "42"
  owner: account_1
  is_public: false
```

It says: "Document 42 is owned by Account_1, it should be private, and it lives at
`/api/documents/42` when the `{id}` placeholder is filled in."

The checker also knows the base URL of the target and a token for every account.

## Step 1 – Load and validate the configuration

`idor_check/config.py::load_config` reads the YAML file and validates it with the
`Config` Pydantic model. It checks that the base URL uses `http://`, that every
account has a token or a `token_env` variable, that every path template contains
`{id}`, and that the target host appears in `allowed_hosts`.

Safety decision: validation happens before any credential is read or request is
sent, so a mistake in the file cannot leak tokens to the wrong server.

## Step 2 – Resolve account tokens

`idor_check/client.py::account_tokens` collects each account's bearer token. An
explicit `token` value takes priority, otherwise the tool reads the environment
variable named by `token_env`. It also rejects identical tokens for different
accounts, because otherwise two requests would represent the same user.

## Step 3 – Build an isolated HTTP client

`idor_check/client.py::lab_client` parses the base URL, confirms the host is in
`allowed_hosts`, and returns an `httpx.AsyncClient` configured with
`follow_redirects=False`, `trust_env=False`, and `localhost` pinned to
`127.0.0.1`. If the target is the bundled in-memory lab on `http://lab.test`, it
uses an ASGI transport instead of the network.

For the bundled demo labs, `_VerifiedClient` sends a fresh random challenge to
`GET /_lab/proof` before the first real request. The lab must prove it knows the
same disposable tokens, which prevents the checker from sending credentials to an
unrelated process on the same port.

## Step 4 – Request the resource as the owner

`idor_check/client.py::get_resource` builds the path by substituting the
URL-quoted `resource_id` into `{id}`, adds an `Authorization: Bearer <token>`
header, and sends a single GET request.

`idor_check/checker.py::compare_resource` receives the owner's response first. If
the owner cannot read the resource, or if the JSON body names a different owner,
the case is marked `inconclusive` and no second request is made.

## Step 5 – Request the same resource as every other account

For every configured account that is not the owner, `compare_resource` asks
`get_resource` to perform the same GET. In the web UI this means one comparison
per other account; in the CLI configuration it is typically the single other
account listed.

## Step 6 – Compare the results

`compare_resource` applies a small decision table:

| Owner baseline | Other response | Result |
| --- | --- | --- |
| Failed or wrong owner | Skipped | `inconclusive` |
| Succeeded | 401, 403 or 404 | `pass` |
| Succeeded | Succeeded, public case | `pass` |
| Succeeded | Succeeded, private case, identical JSON | `potential_idor` |
| Succeeded | Succeeded, private case, different JSON | `inconclusive` |
| Succeeded | Any other status | `inconclusive` |

## Step 7 – Produce a safe report

`idor_check/report.py::result_row` builds a row that contains only the path,
owner, other account, intended visibility, and verdict. It never includes headers,
tokens, or response bodies. `idor_check/report.py::write_report` writes those rows
to `report.json` and prints a small summary table.

In the web UI, `idor_check/web.py::preview` does the same redaction and also
truncates bodies to 1,024 characters before sending them to the browser.

## A worked example

Imagine a private document owned by Account_1.

1. Account_1's GET returns `200 {"owner": "account_1", "content": "secret"}`. The
   baseline is valid.
2. Account_2's GET returns `403 Forbidden`. The access control is working, so the case
   is `pass`.
3. In vulnerable mode, Account_2's GET also returns `200` with the exact same JSON. The
   tool records `potential_idor` because a private resource leaked unchanged to
   another user.
4. If Account_2 saw a different JSON instead, the tool would record `inconclusive`,
   because the response alone cannot prove Account_1's document was exposed.
