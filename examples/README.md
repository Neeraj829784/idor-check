# Verified test: OWASP VAmPI

> The `alice`/`bob` account names below are the real usernames that were
> registered in the external VAmPI app. They are kept as-is here because the
> reproduction steps depend on those exact VAmPI credentials, unlike the bundled
> `lab/` demos which use generic `account_1`/`account_2` placeholder names.

This directory documents an end-to-end test of `idor-check` against [OWASP
VAmPI](https://github.com/erev0s/VAmPI), a deliberately vulnerable REST API.
Unlike the bundled `lab/` demos, VAmPI is an external application, so this shows
that the core checker generalizes to a real vulnerable target.

## What VAmPI is

VAmPI is a vulnerable API intentionally built to test security tools and teach
API security. It includes Broken Object Level Authorization (BOLA), excessive
data exposure, and other common API flaws.

## Run VAmPI locally

Docker is required. The command below binds VAmPI to loopback only and uses
port `8081` to avoid conflicting with idor-check's bundled lab or UI ports:

```bash
docker run -d --name vampi-idor-test -p 127.0.0.1:8081:5000 erev0s/vampi
```

Wait a few seconds for the container to start, then initialise its database:

```bash
curl -s http://127.0.0.1:8081/createdb
```

## Recreate the test accounts and resources

Register two users. The usernames must be exactly `alice` and `bob` because
`idor-check` compares the API response's `owner` field against the configured
account name.

```bash
curl -s -X POST http://127.0.0.1:8081/users/v1/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","email":"alice@vampitest.local","password":"Pass1234!"}'

curl -s -X POST http://127.0.0.1:8081/users/v1/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"bob","email":"bob@vampitest.local","password":"Pass1234!"}'
```

Log in each user to obtain a bearer token. These tokens are short-lived, so
generate fresh ones immediately before running `idor-check`.

```bash
curl -s -X POST http://127.0.0.1:8081/users/v1/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"Pass1234!"}'

curl -s -X POST http://127.0.0.1:8081/users/v1/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"bob","password":"Pass1234!"}'
```

Create one private book per user. Replace `<ALICE_TOKEN>` and `<BOB_TOKEN>`
with the tokens from the previous step.

```bash
curl -H 'Authorization: Bearer <ALICE_TOKEN>' \
  -H 'Content-Type: application/json' \
  -X POST http://127.0.0.1:8081/books/v1 \
  -d '{"book_title":"alice_book","secret":"secret_alice"}'

curl -H 'Authorization: Bearer <BOB_TOKEN>' \
  -H 'Content-Type: application/json' \
  -X POST http://127.0.0.1:8081/books/v1 \
  -d '{"book_title":"bob_book","secret":"secret_bob"}'
```

## Reproduce the result

`vampi_cases.yaml` in this directory is the final working config. It contains no
tokens; only `token_env` references. Export fresh tokens and run the matrix:

```bash
export VAMPI_TOKEN_ALICE=<alice token>
export VAMPI_TOKEN_BOB=<bob token>
idor-check run examples/vampi_cases.yaml --matrix
```

Expected output:

```text
IDOR check (local target)
Path                Owner   Public  Total  Pass  Flagged  Inconclusive
------------------  ------  ------  -----  ----  -------  ------------
/books/v1/alice_book  alice   False   1      0     1        0
/books/v1/bob_book  bob     False   1      0     1        0
Potential IDOR findings: 2 (report.json)
```

The finding shows that VAmPI's `GET /books/v1/{book_title}` endpoint, which is
documented as owner-only, actually leaks one user's secret book content to the
other user. This confirms that `idor-check` finds real BOLA outside its own
bundled lab.

## Files in this directory

- `vampi_cases.yaml` — final idor-check config with the two book cases.
- `vampi_spec.json` — snapshot of VAmPI's `/openapi.json` spec, fetched during
the test.

The OpenAPI spec is saved for reference only; `idor-check import-openapi`
produced zero candidates from this spec because VAmPI uses `{book_title}` and
`{username}` path parameters, while the current importer only recognizes `id`
or `*_id` parameters.
