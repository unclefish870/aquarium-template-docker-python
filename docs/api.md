# HTTP API

Every command of the catalog is also an HTTP endpoint below `/api/v1/`, except the sessions `serve`, `shell` and
`manage`. Commands, arguments and results are the same as in the CLI ([cli.md](cli.md)); the API runs the same use
cases. The complete reference is the OpenAPI document: `/api/openapi.json` in the running program, and
[openapi.json](openapi.json) in the repository, generated from the catalog.

## Signing in

The API uses the session of the web interface: sign in at `/login`, then send the session cookie with every call.
The sign-in page itself calls `POST /api/v1/sign-in` and the steps after it, the setup page `POST /api/v1/setup`
and its neighbours; these work without a session, with the CSRF token, and failed attempts answer `429` with
`Retry-After`.
Every changing call (`POST`, `DELETE`) also sends the CSRF token from the cookie `<program>_csrf` as the header
`X-CSRFToken`. Without a session every other address below `/api/` answers `401`, whose header
`X-Aquarium-Signed-Out` says why (`signed-out`, `expired`, `password`, `removed`); the API never redirects to the
sign-in page.

Every user has exactly one role and calls only what that role grants; anything else answers `403`. The
fixed roles are `read` (the commands of level `read`), `operate` (also those of level `operate`) and `admin` (every
command); an own role grants the commands an administrator chose. Every role allows what a user does for themselves,
such as changing its own password, and only `admin` manages users and roles. `GET /api/v1/session` names the role
and its commands (`commands`, `null` for every one).

## Addresses and methods

The address is the verb and the object of the command: `dir job` is `/api/v1/dir/job`, `set` is `/api/v1/set`.

| Command | Method | Arguments |
| --- | --- | --- |
| reading, for example `dir job`, `status` | `GET` | in the query: `?status=failed&limit=20` |
| `del`, for example `del user` | `DELETE` | in the query: `?name=anna&confirm=true` |
| every other changing command, for example `backup`, `set`, and every long-running one, also `verify` | `POST` | a JSON object: `{"key": "log.level", "value": "debug"}` |

`set` is also `GET` without `value` and `reset`, to read settings. The names of the arguments are those of the
CLI with `_` for `-` (`dry_run`). A secret argument such as a password is only accepted in the body of a `POST`; it
never appears in an answer, and the audit log masks it.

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
| `403` | not allowed: an administrator command, another user's record, or a fresh password confirmation is needed |
| `404` | the object the call names does not exist |
| `405` | the command does not take this method; `Allow` names those it takes |
| `409` | the command cannot run now, or the data is from a newer version (exit codes `6`, `7`, `130`) |
| `412` | the record changed since it was read |
| `415` | the body of a `POST` is not JSON |
| `422` | a rule of the program refuses the input (exit code `5`) |
| `428` | `If-Match` is missing |
| `429` | too many calls; `Retry-After` says when to try again |
| `500` | an unexpected error; `error_id` names it in the log |
| `502` | an external tool or another system boundary failed (exit code `4`) |
| `503` | a restore runs; `Retry-After` says when to try again |

## Dry run and confirmation

A command that changes data takes `dry_run: true` and then only shows what would happen. A command that asks in the
CLI before it changes anything (`restore`, `del user`) needs either `dry_run` or `confirm: true`; without them it
answers `400`. The usual way: call it with `dry_run`, show the preview, then call it with `confirm`.

Commands on users and second factors also need a fresh confirmation of the user's own password, valid for
five minutes in the session: `POST /api/v1/confirmation` with `{"password": "..."}` answers `204`, a wrong password
`403`, and too many wrong ones `429`. A dry run needs no confirmation.

## Versions and `If-Match`

A record that several people may change carries a version: the result names it as `version`, and the answer sends it
as `ETag` (`"7"`). A call that changes it sends the version it read as `If-Match: "7"`. If the record changed in the
meantime, the call answers `412` and changes nothing; read it again. Without `If-Match` it answers `428`. In this
program the settings (`set`) and the schedules (`edit schedule`, `del schedule`) carry a version.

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

`backup`, `verify`, `restore`, `export <object>`, `undo job`, `resume job`, `retry job` and `run <task>` run as jobs
(DAT-10). The call answers `202` with `{"schema_version": 1, "job": 7}` and `Location: /api/v1/jobs/7`. `GET /api/v1/jobs/7` tells
the job's state (`queued`, `running`, then `finished`, `failed`, `stopped` or `interrupted`) and, once it ended, the
command's `result` as `--json` writes it, or its `error`; poll it with `If-None-Match`. A dry run answers at once with
`200`. `POST /api/v1/stop/job` stops a job.

`GET /api/v1/jobs/7/output` returns what the job's process wrote, line by line with its stream (`stdout`, `stderr`),
oldest first, and `last`; pass `last` as `after` while the job runs. `dropped` counts older lines that are no longer
kept (a job keeps its newest 10 000), `removed` says that the whole output went after `jobs.output_keep_days`. Only
the user who queued the job and administrators read it (`403` for others); `type job --output` gives the same.
`dir job --ended-after <time> --ended-before <time>` lists the jobs that ended in a span, as the status page's chart
leads to them.

## Uploads and downloads

Files go in and out through the module `transfer` only, never through an endpoint of a command. What a file is for, a
*purpose* says, which a module registers on the server with who may use it, its largest size and its endings:
`backup` for administrators (and on the setup page) is the template's first.

Uploads follow the tus protocol 1.0.0 (Core, Creation, Termination), so that a large file goes in pieces and continues
after a broken line or a reload. `POST /api/v1/uploads` with `Upload-Length` and `Upload-Metadata` (`purpose` and
`filename`, Base64) announces it and answers `201` with its address in `Location`; the free space on `/config` must
hold the whole file. `PATCH` on that address appends a piece of at most `transfer.chunk_mb` (`OPTIONS` names it in bytes as
`Aquarium-Piece-Size`, and the page sends no larger one) at `Upload-Offset` (`Content-Type: application/offset+octet-stream`), whole or not at all; `HEAD` tells where the upload stands, `DELETE`
cancels it. Every request carries `Tus-Resumable: 1.0.0` and, where it changes something, the CSRF token. After the
last piece the purpose takes the file; `GET` on the upload's address then answers `UploadInfo` with the purpose's
`result`, for example `{"backup": "<name>"}`, which `restore` takes. A purpose that writes the file into the working
data names its SHA-256 there, computed while it was written, as the example's `files` does (`{"file": …, "sha256": …}`). An upload belongs to the user who began it;
one that gets no piece for `transfer.unfinished_hours` is removed. The largest upload is `transfer.max_upload_gb`.

`GET /api/v1/downloads/<purpose>/<key>` sends a file as a stream, for example `/api/v1/downloads/backup/<name>`: a
plain link, which the browser saves itself. One `Range` continues a download (`206`), `If-Range` with the `ETag` makes
sure both parts are of the same file; several ranges get the whole file, a range outside it `416`.

Every list exports as CSV: `POST /api/v1/export/<object>` with the filters of `GET /api/v1/dir/<object>` queues a job,
whose result names the `file`; `GET /api/v1/downloads/export/<file>` sends it to the user who exported it, and to
no one else (`404`). Once it was sent to its end, the file is gone; a download that broke off continues with `Range`
for five minutes after it last began, then the file is removed as well. English writes commas, German semicolons, both
UTF-8 with a byte order mark; the columns are the fields of `--json`.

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
Colada, and per command whether it asks for a confirmation, the own password or a version
(`frontend/src/api/generated.ts`, written by `scripts/generate_docs.py`; a test compares it). A reading call sends
the `ETag` of its last answer, so polling an unchanged address costs a `304`.
Administrators find the reference on the page "API" of the app, read-only; in development mode they can try the calls there. <!-- aquarium:block api-docs -->
