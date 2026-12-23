# HTTP API

## Overview

For developers and for scripts that call the program over HTTP. Every command of the catalog is also an HTTP
endpoint below `/api/v1/`, except the sessions `serve`, `shell` and `manage`. Commands, arguments and results are the
same as in the CLI ([cli.md](cli.md)); the API runs the same use cases. The complete reference is the OpenAPI
document: `/api/openapi.json` in the running program, and [openapi.json](openapi.json) in the repository, generated
from the catalog. This document explains what the reference leaves out: signing in, results and errors, versions,
paging, polling, limits, uploads and downloads.

## Signing in

The API uses the session of the web interface: sign in at `/login`, then send the session cookie with every call. The
sign-in page itself calls `POST /api/v1/sign-in` and the steps after it, the setup page `POST /api/v1/setup` and its
neighbors; these work without a session, with the CSRF token, and failed attempts answer `429` with `Retry-After`.
Every changing call (`POST`, `DELETE`) also sends the CSRF token from the cookie `<program>_csrf` as the header
`X-CSRFToken`; without it the call answers `403` before anything else is checked. Without a session every other address
below `/api/` answers `401`, whose header `X-Aquarium-Signed-Out` says why (`signed-out`, `expired`, `password`,
`removed`); the API never redirects to the sign-in page.

Every user has exactly one role and calls only what that role grants; anything else answers `403`. The
fixed roles are `read` (the commands of level `read`), `operate` (also those of level `operate`) and `admin` (every
command); a custom role grants the commands an administrator chose. Every role allows what a user does for themselves,
such as changing their own password, and only `admin` manages users and roles. `GET /api/v1/session` names the role
and its commands (`commands`, `null` for every one).

<!-- aquarium:begin block external-access -->
## Access from outside

Another program, a script or an automation such as n8n calls the same API with `Authorization: Bearer <token>`
instead of a session: no session cookie, no CSRF token. Every call runs as the user who owns the access, with what
the access's role allows. Create the access first (Managing accesses, below); AI agents use MCP instead
([mcp.md](mcp.md)).

### Tokens and client credentials

There are two kinds of access for a program:

- **A personal access token** (`new access <name> --role read`): one fixed token that the program sends as it is.
  The simplest way for a script.
- **An OAuth client** (`new access <name> --role operate --kind client`): a client ID and a secret, with which the
  program gets a token itself, `POST /o/token/` with `grant_type=client_credentials` and the client ID and secret as
  HTTP Basic. The answer holds `access_token`, `token_type` (`Bearer`), `scope` and `expires_in` (3600 seconds); get a
  new token when one is refused with `401`. For services such as n8n that speak OAuth.

`/.well-known/oauth-authorization-server` and `/.well-known/oauth-protected-resource` name the addresses and the
scopes (RFC 8414, RFC 9728).

A bearer token counts below `/api/v1/` and for `/api/openapi.json`, nowhere else. The other addresses below `/api/`
answer `403` to it: the sign-in, the setup, `/api/v1/confirmation`, the uploads, the events and the browser's reports.
A page of the web interface ignores the token and leads to the sign-in.

### Scopes

The scope of a token is the role of its access, chosen when the access is created:

| Scope | Calls |
| --- | --- |
| `read` | the commands of level `read`: lists, `status`, reading settings |
| `operate` | also those of level `operate`: run, stop and continue jobs, schedules, the event table |
| a custom role | the commands an administrator gave that role |

`admin` is never a scope. A call runs what the access's role **and** its user's role both grant now: a user who lost
a right loses it for their accesses at once. A token never manages users, roles or accesses, never runs a command that
asks for the signed-in user's password, and never one that the program keeps for the inside, such as the connections to
other services. `/o/token/` takes `scope` only as the access's own role, or without it (`invalid_scope` otherwise). In
the OpenAPI document the security of each operation names `bearer` and `oauth2` where an access may call it, and
`x-aquarium.outside` says it for every operation.

### Examples

The program at `https://nas.example.org`, an access `script` with the role `read`, and an OAuth client with the role
`operate`. Keep the token and the secret in a secret store or a file only you read, never in a script you share.

Read the status with a personal access token:

```bash
curl -H "Authorization: Bearer $TOKEN" https://nas.example.org/api/v1/status
```

Get a token with the client credentials, then list the last failed job:

```bash
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" -d grant_type=client_credentials \
  https://nas.example.org/o/token/ | jq -r .access_token)
curl -H "Authorization: Bearer $TOKEN" "https://nas.example.org/api/v1/dir/job?status=failed&limit=1"
```

Look at a job, then again only if it changed: the first answer carries an `ETag`, and while the job stays as it was,
the same call with `If-None-Match` answers `304`. A long-running command you start answers `202` with the job's address
in `Location` (Long-running commands, below).

```bash
curl -i -H "Authorization: Bearer $TOKEN" https://nas.example.org/api/v1/jobs/7
curl -i -H "Authorization: Bearer $TOKEN" -H 'If-None-Match: W/"7ef4e82c28e975403a5c"' \
  https://nas.example.org/api/v1/jobs/7
```

The same in Python with [httpx2](https://pypi.org/project/httpx2/) (`httpx` and `requests` work the same way): it waits
until a job ends, for example the nightly backup, gets a new token when the old one expired, and waits as long as
`Retry-After` says.

```python
import os
import sys
import time

import httpx2

BASE = "https://nas.example.org"
CLIENT = (os.environ["CLIENT_ID"], os.environ["CLIENT_SECRET"])


def new_token(client: httpx2.Client) -> None:
    answer = client.post("/o/token/", data={"grant_type": "client_credentials"}, auth=CLIENT)
    answer.raise_for_status()
    client.headers["Authorization"] = "Bearer " + answer.json()["access_token"]


def call(client: httpx2.Client, method: str, path: str, **arguments) -> httpx2.Response:
    for _ in range(3):
        answer = client.request(method, path, **arguments)
        if answer.status_code == 401:  # a client's token lasts an hour
            new_token(client)
        elif answer.status_code == 429:  # too many calls: wait as long as the program says
            time.sleep(int(answer.headers["Retry-After"]))
        else:
            break
    if answer.status_code >= 400:
        raise SystemExit(answer.json()["error"]["message"])
    return answer


with httpx2.Client(base_url=BASE, timeout=30) as client:
    new_token(client)
    job, etag = int(sys.argv[1]), ""
    while True:
        answer = call(client, "GET", f"/api/v1/jobs/{job}", headers={"If-None-Match": etag})
        if answer.status_code == 200:  # 304: nothing changed since the last look
            etag = answer.headers["ETag"]
            state = answer.json()["job"]["state"]
            if state not in ("queued", "running"):
                print(state, answer.json().get("result", answer.json().get("error")))
                break
        time.sleep(2)
```

**n8n** with the OAuth client: create a credential of the type "OAuth2 API" (generic) with the grant type "Client
Credentials", the access token URL `https://nas.example.org/o/token/`, the client ID and the secret, the scope empty,
and "Authentication" set to "Header". A node "HTTP Request" then calls an address such as
`https://nas.example.org/api/v1/status` with this credential; n8n fetches a new token by itself. With a personal access
token, the credential type "Bearer Auth" with the token does the same. Calls the program makes to n8n go the other way,
as webhooks (Webhooks, below).

### Errors and limits

| Answer | Why | What to do |
| --- | --- | --- |
| `401` with `WWW-Authenticate: Bearer error="invalid_token", resource_metadata="…"` | the token is missing, wrong, expired or revoked | a client gets a new token at `/o/token/`; a personal access token needs a new access |
| `400` `invalid_scope` at `/o/token/` | `scope` names another role than the access's | leave `scope` out |
| `401` at `/o/token/` | the client ID or the secret is wrong, or the client was revoked | check the credential; create a new access |
| `403` | the command is outside the role, or the address takes no token | see Scopes |
| `429` with `Retry-After` | too many calls of an expensive command, or too many wrong tokens from this address | wait the seconds `Retry-After` names |

Every other error is that of any call (Results and errors, below). `calls_per_minute` holds per user and in addition
per access: two scripts with one access share its limit. Wrong tokens, and wrong client secrets at `/o/token/`, count
in the sign-in throttle of the address, like wrong passwords: each one doubles the wait for every call from that
address, up to a minute, so a script that keeps sending a revoked token slows down itself and everything else on that
machine. An expired token, or one issued for the other door, does not count: it was a real one. The audit log names
the access next to the user.

### HTTPS

The token travels in every request. From another machine, use the program only behind a reverse proxy with HTTPS
([installation.md](installation.md#reverse-proxy-and-https)); a call through an access from another machine without
HTTPS works, but the log warns (`access_without_https`) and so does the status page. Calls from the container's own
computer (`localhost`) need no HTTPS.

### Managing accesses

Every user creates, lists and revokes their own accesses: in the web interface on the "Accesses" page of their
profile, in the CLI and the API with `new access`, `dir access` and `del access`. An access is never managed
through an access from outside or MCP: these commands answer `403` to a bearer token.

- **Creating.** `new access <name> --role <role>` makes a personal access token; `--kind client` makes an OAuth client
  for a service such as n8n, which gets its tokens itself from `POST /o/token/`. The role is `read`, `operate` or a
  custom role whose commands are all in the user's own role, never `admin`; `dir access` names the roles possible
  (`offer.roles`, each with whether it holds commands of the level `admin`). In the web interface and the API,
  creating asks for the signed-in user's password first (`reauthenticate`).
- **Shown once.** The answer carries the token, or the client ID and secret, this once; the program keeps only their
  hash and never shows them again, not to administrators either. The web interface shows them in a dialog with a copy
  button that closes only after one ticked that they were kept, for a client with the token address beside them.
- **Expiry.** An access expires after 90 days unless `--days <n>` (1 to 3650) or `--never` says otherwise; the web
  interface offers 30, 90 and 365 days or never, 90 preselected. An expired access answers `401` and stays listed,
  marked, until it is revoked; one that never expires says so in every list.
- **Revoking.** `del access <name>` asks first, with its dry run, and in the web interface and the API after the user's
  own password; then the token stops at once, a client gets no new token, and the tokens it has stop too. Changing an
  access's role or expiry means revoking it and creating a new one. Deleting a user revokes their accesses.
- **MCP connections.** An MCP client that signs its user in over the network gets the third kind of access, "MCP
  connection" (`kind` `connection`), when the user allows it on the consent page: named after the client
  (`claude-code`), with the role and the expiry chosen there, and with `origin`, the address of its metadata document,
  when an administrator allowed it by that address. Allowing the same client again replaces it; revoking it ends its
  tokens and renewals at once. `new access` makes none, and its tokens count for `/mcp` only, never for this API
  ([mcp.md](mcp.md)).
- **Administrators** list the accesses of every user (`dir access` without `--user`, or with another user's name) and
  revoke them (`del access <name> --user <user>`), in the web interface on the administration's page "Accesses".
  Nobody creates an access for another user, an administrator neither, who would then hold that user's token; only
  the terminal, which has no user of its own, creates one for a user it names
  (`new access <name> --role <role> --user <user>`).

`access_created` and `access_revoked` in the event log say who created or revoked which access
([operations.md](operations.md)); the audit log keeps the arguments, never a token.

### No breaking change inside `v1`

The API only grows: a new endpoint, a new optional argument, a new field in an answer. Removing or renaming something,
making an argument required or narrowing what it takes waits for `/api/v2/`. The fast gate holds this:
`scripts/api_stability.py` compares `docs/openapi.json` with the one of the last stable version (the newest tag
`vX.Y.Z` from `v1.0.0` on) with oasdiff, and a change oasdiff rates breaking fails, except a new field in an answer: a
client ignores the fields it does not know. In 0.x there is nothing to compare
yet.

<!-- aquarium:end block external-access -->
## Addresses and methods

The address is the verb and the object of the command: `dir job` is `/api/v1/dir/job`, `set` is `/api/v1/set`.

| Command | Method | Arguments |
| --- | --- | --- |
| reading, for example `dir job`, `status` | `GET` | in the query: `?status=failed&limit=20` |
| `del`, for example `del user` | `DELETE` | in the query: `?name=anna&confirm=true` |
| every other changing command, for example `backup`, `set`, and every long-running one, also `verify` | `POST` | a JSON object: `{"key": "log.level", "value": "debug"}` |

`set` is also `GET` without `value` and `reset`, to read settings. The names of the arguments are those of the CLI with
`_` for `-` (`dry_run`). An argument not given is left out: `null` in the body answers `400`; in the query an empty
value counts as not given, except for an argument with a fixed set of values. A secret argument such as a password is
only accepted in the body of a `POST`; it never appears in an answer, and the audit log masks it.

## Results and errors

A successful call answers `200` with the same JSON as `--json` in the CLI. A failed call answers with an
`ErrorOutput`:

```json
{"schema_version": 1, "error": {"message": "...", "exit_code": 5, "error_id": null, "argument": "limit"}}
```

`message` is translated, `exit_code` is the exit code the CLI would end with, `error_id` names an unexpected error in
the log, and `argument` names the argument the error is about, so that a form can mark its field.

| Status | Meaning |
| --- | --- |
| `400` | the call does not fit the command: an unknown, missing or wrong argument, a missing confirmation, or an invalid setting |
| `401` | not signed in |
| `403` | not allowed: an administrator command, another user's record, a fresh password confirmation is needed, or the CSRF token is missing |
| `404` | the object the call names does not exist |
| `405` | the command does not take this method; `Allow` names those it takes |
| `409` | the command cannot run now, or the data is from a newer version (exit codes `6`, `7`, `130`) |
| `411` | the body comes without a length (`chunked`) |
| `412` | the record changed since it was read |
| `413` | the body is larger than the program takes: `web.max_request_bytes`, at most 8 MiB; an upload comes in pieces (Uploads and downloads) |
| `415` | the body of a `POST` is not JSON |
| `422` | a rule of the program refuses the input (exit code `5`) |
| `428` | `If-Match` is missing |
| `429` | too many calls; `Retry-After` says when to try again |
| `500` | an unexpected error; `error_id` names it in the log; or a poison request, one that ended a web worker twice and is not tried again |
| `502` | an external tool or another system boundary failed (exit code `4`) |
| `503` | a restore runs, or no web worker answered within a minute; `Retry-After` says when to try again |

Every answer carries the request ID the program gave the call (`X-Request-Id`); name it when you report a problem.
A call that changes data runs exactly once, even when the web worker that ran it ended in the middle: the program
sends it again to another worker itself, and a change made already gives back its stored answer. A call the client
sends anew is a new call. The program's own answers of `413`, of `500` for a poison request and of `503` without a
worker are problem details (RFC 9457, `application/problem+json`) instead of an `ErrorOutput`, with `type`
`urn:aquarium:too-large`, `urn:aquarium:poison-request` or `urn:aquarium:recovering`, the `status`, a translated
`detail` and the `request_id`.

## Dry run and confirmation

A command that changes data takes `dry_run: true` and then only shows what would happen. A command that asks in the
CLI before it changes anything (`restore`, `del user`) needs either `dry_run` or `confirm: true`; without them it
answers `400`. The usual way: call it with `dry_run`, show the preview, then call it with `confirm`.

Commands on users and second factors also need a fresh confirmation of the signed-in user's password, valid for
five minutes in the session: `POST /api/v1/confirmation` with `{"password": "..."}` answers `204`, a wrong password
`403`, and too many wrong ones `429`. A dry run needs no confirmation.

## Versions and `If-Match`

A record that several people may change carries a version: the result names it as `version`, and the answer's `ETag`
begins with it (`"7.3f2a91bc0d4e5a67"`: the version, then a mark of the answer's content, so that `If-None-Match` sees a
change of what the answer shows beside the record). A call that changes it sends that `ETag`, or the version alone
(`"7"`), as `If-Match`. If the record changed in the meantime, the call answers `412` and changes nothing; read it
again. Without `If-Match` it answers `428`. In this program the settings (`set`) and the schedules (`edit schedule`,
`hold schedule`, `unhold schedule`, `del schedule`) carry a version. The settings carry one per subject: the program's,
each role's and each account's own values; two accounts changing their own theme at once never refuse each other.
<!-- aquarium:begin block dashboard -->
The layout of an account's dashboards carries one as well (`type layout`, `edit layout`, `del layout`).
<!-- aquarium:end block dashboard -->

## Pages

Every `dir` command answers in pages: `limit` sets the size (default 100, at most 1000), and `next` in the result is
the cursor of the next page, `null` on the last. Pass it as `after`:

```text
GET /api/v1/dir/job?limit=20
GET /api/v1/dir/job?limit=20&after=aQAAAAI0Mg
```

A cursor is valid only for the same command with the same order. The CLI takes the same `--after` and `--limit`.

## Limits

Commands that are expensive to answer have a limit of calls per user and minute; above it they answer `429`
with `Retry-After`. The OpenAPI document names the limit of each command as `calls_per_minute` in `x-aquarium`.

## Polling

Reading answers carry an `ETag`; a call with `If-None-Match` and the same value answers `304` without a body.
`GET /api/v1/events` (administrators) returns the newest events, oldest first, and `last`; pass `last` as `after`
to get only what is new. `GET /api/v1/activity` (every user) does the same for the last 24 hours as the worker
process measured them once a minute: memory, the stage of the emergency mode, jobs running and waiting, requests;
`after` is the time `last` gave, with its zone. A minute without a measurement is missing.

## Long-running commands

`backup`, `verify`, `restore`, `export <object>`, `undo job`, `cont job`, `retry job` and `run <task>` run as jobs
(DAT-10). The call answers `202` with `{"schema_version": 1, "job": 7}` and `Location: /api/v1/jobs/7`.
`GET /api/v1/jobs/7` tells the job's state (`queued`, `running`, then `finished`, `failed`, `stopped` or `interrupted`)
and, once it ended, the command's `result` as `--json` writes it, or its `error`; poll it with `If-None-Match`. A dry
run answers at once with `200`. `POST /api/v1/stop/job` stops a job.

A job that asked for a person's approval keeps the state `queued` and has `approval` filled: the ID of the question, its
text's key and values, whether it `needs_input`, and when it `expires`. `POST /api/v1/approve/job` with `job`, `request`
(that ID) and `input` where it is needed lets it go on; `POST /api/v1/reject/job` stops it. An approval for another
question or after its time answers `422`. Both need a signed-in person: an access from outside sees that a job waits and
never answers it.

`GET /api/v1/jobs/7/output` returns what the job's process wrote, line by line with its stream (`stdout`, `stderr`),
oldest first, and `last`; pass `last` as `after` while the job runs. `dropped` counts older lines that are no longer
kept (a job keeps its newest 10 000), `removed` says that the whole output went after `jobs.output_keep_days`. Only
the user who queued the job and administrators read it (`403` for others); `type job --output` gives the same.
`dir job --ended-after <time> --ended-before <time>` lists the jobs that ended in a span, as the status page's chart
leads to them.

## Webhooks

A webhook posts the events an administrator chose to another service (UI-20, `new webhook`). Every delivery is JSON:

```json
{"type": "backup_failed", "timestamp": "2026-11-15T08:00:00+00:00", "data": {"backup": "…", "error": "…"}}
```

It carries the headers of [Standard Webhooks](https://www.standardwebhooks.com/): `webhook-id` (the same for every
try of one delivery, so that the receiver drops a second one), `webhook-timestamp` (seconds since 1970) and
`webhook-signature`. The receiver checks the signature with the secret shown once when the webhook was created, and
the time: a delivery signed more than five minutes ago, or ahead of its clock, may be one recorded and sent again.

```python
import base64, hashlib, hmac, time

TOLERANCE = 5 * 60  # seconds a delivery may be old or ahead


def valid(secret: str, headers: dict[str, str], body: bytes) -> bool:
    if abs(time.time() - int(headers["webhook-timestamp"])) > TOLERANCE:
        return False
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return any(
        hmac.compare_digest(f"v1,{expected}", s) for s in headers["webhook-signature"].split()
    )
```

An answer of 2xx counts as delivered, a redirect is not followed; any other is tried again after 5 seconds, 5 and 30
minutes, 2, 5 and 10 hours. A webhook only sends: a service that controls the program uses the API with an access from
outside.

## Uploads and downloads

Files go in and out through the module `transfer` only, never through an endpoint of a command. What a file is for, a
*purpose* says, which a module registers on the server with who may use it, its largest size and its endings:
`backup` for administrators (and on the setup page) is the template's first.

Uploads follow the tus protocol 1.0.0 (Core, Creation, Termination), so that a large file goes in pieces and continues
after a broken line or a reload. `POST /api/v1/uploads` with `Upload-Length` and `Upload-Metadata` (`purpose` and
`filename`, Base64) announces it and answers `201` with its address in `Location`; the free space on `/config` must hold
the whole file. `PATCH` on that address appends a piece of at most `transfer.chunk_mb` (`OPTIONS` names it in bytes as
`Aquarium-Piece-Size`, and the page sends no larger one) at `Upload-Offset`
(`Content-Type: application/offset+octet-stream`), whole or not at all; `HEAD` tells where the upload stands, `DELETE`
cancels it. Every request carries `Tus-Resumable: 1.0.0` and, where it changes something, the CSRF token. After the last
piece the purpose takes the file; `GET` on the upload's address then answers `UploadInfo` with the purpose's `result`,
for example `{"backup": "<name>"}`, which `restore` takes. A purpose that writes the file into the working data names
its SHA-256 there, computed while it was written, as the example's `files` does (`{"file": …, "sha256": …}`). An upload
belongs to the user who began it; one that gets no piece for `transfer.unfinished_hours` is removed. The largest upload
is `transfer.max_upload_gb`.

`GET /api/v1/downloads/<purpose>/<key>` sends a file as a stream, for example `/api/v1/downloads/backup/<name>`: a
plain link, which the browser saves itself. One `Range` continues a download (`206`), `If-Range` with the `ETag` makes
sure both parts are of the same file; several ranges get the whole file, a range outside it `416`. When the web
worker that sends a download ends in the middle, the program continues it itself on another worker the same way, and
the client sees one unbroken answer. A purpose for
administrators may name a command whose right opens it to other roles too: whoever may run `dir backup` downloads
backups, whoever may run `export setting` the exported settings.
An access from outside downloads the same way, with its role. <!-- aquarium:block external-access -->

Every list exports as CSV: `POST /api/v1/export/<object>` with the filters of `GET /api/v1/dir/<object>` queues a job,
whose result names the `file`; `GET /api/v1/downloads/export/<file>` sends it to the user who exported it, and to
no one else (`404`). Once it was sent to its end, the file is gone; a download that broke off continues with `Range`
for five minutes after it last began, then the file is removed as well. A language with a decimal point writes commas,
one with a decimal comma semicolons, always UTF-8 with a byte order mark; the columns are the fields of `--json`.

In the Vue app, `UploadZone`, `DownloadButton` and `ExportButton` (`frontend/src/transfer/`) are the only ways to
upload and download; `useUpload` is the only code that loads tus-js-client.

## Texts and session

`GET /api/v1/texts` returns every text in the language of the signed-in user with its placeholders, for the Vue
app; every message of the API follows that language too. `GET /api/v1/session` tells who is signed in
(`account.name`, `account.admin`, `account.theme`, `account.language`, and `account.two_factor`: whether the second
factor is on, `null` without two-factor sign-in), the program's name and version, and whether it runs in development
mode; the Vue app reads it first. `GET /api/v1/settings/definition` returns the settings users change
(`config/settings/settings.xml`) as JSON, made from the definition on every call: the settings and user pages
build their fields from it. `GET /api/v1/about` (every user) returns what the page "About" shows: the program's
name, version, description, repository and license, the Aquarium template it is built with, Python, the architecture
and the banner (`src/app/banner.txt`). `GET /api/v1/workbench` answers only in development mode, behind the sign-in:
the design tokens in light and dark and the checked contrast pairs for the workbench `/app/styleguide`; elsewhere
it answers `404`.

## Web vitals

The Vue app measures its Core Web Vitals and sends them when its page hides: `POST /api/v1/vitals` with
`{"vitals": [{"name": "LCP", "value": 1840.5, "rating": "good"}]}`, at most 20 values, `name` one of `CLS`, `FCP`,
`INP`, `LCP`, `TTFB`, `rating` one of `good`, `needs-improvement`, `poor`, `value` in milliseconds (`CLS` its score)
from 0 to 3 600 000. Every signed-in user may report; the answer is `204`. They count for `/metrics` and
`dir metric`.

## Errors of the interface

What no view of the Vue app caught goes to the program's log: `POST /api/v1/errors` with
`{"errors": [{"kind": "vue", "message": "…", "stack": "…", "page": "/app/jobs"}]}`, at most 5 errors, `kind` one of
`vue` (Vue's error handler), `error` (an uncaught error of the page), `rejection` (a promise rejected without a
handler), `message` at most 500 characters, `stack` at most 4000, `page` the path, at most 200 and starting with `/`.
Every signed-in user may report. Each error becomes the event `browser_error` with an error ID; the answer
`{"schema_version": 1, "error_ids": ["E-3F9A"]}` gives them in order, and the app shows them. Addresses in the
message, stack trace and path lose their query string and fragment. A process logs at most 60 such errors a minute;
the others get `null` and one warning `browser_errors_dropped`.

## In the browser

The Vue app calls the API only through its client, generated from the OpenAPI document: types of every result,
Zod schemas that check every input as the server does, one function per endpoint, the query keys of Pinia
Colada, and per command whether it asks for a confirmation, the signed-in user's password or a version
(`frontend/src/api/generated.ts`, written by `scripts/generate_docs.py`; a test compares it). A reading call sends
the `ETag` of its last answer, so polling an unchanged address costs a `304`.
Administrators find the reference on the "API" page of the app, read-only; in development mode they can try the calls
there. <!-- aquarium:block external-access -->

## See also

- [cli.md](cli.md): the same commands on the command line.
- [openapi.json](openapi.json): every endpoint with its input and its result.
- [mcp.md](mcp.md): the same commands as MCP tools for AI agents. <!-- aquarium:block external-access -->
- [security.md](security.md): how web requests and accesses are checked.
- [README.md](README.md): every document with one sentence.
