# Guide: files in and out, other services, notifications

How a module takes files from the browser and gives files back, calls another service, sends events to a webhook and
tells the user through their notification service. Not binding by itself; the rules are UI-16, UI-19 and UI-20 in
`rules-server.md`. The protocols, limits, checks and retries are built; a module registers what it needs and writes
only its own part.

## 1. Uploads

A module that takes files appends an `UploadPurpose` to `parts.uploads` in `src/app/wiring.py`; the module `transfer` does the rest: pieces
after the tus protocol, continuing after a broken line or a reload, the free space, the size, the rights, the clean-up
of an upload that stopped.

```python
uploads.append(UploadPurpose("statement", Access.ACCOUNT, _imported(ImportStatement(statements, area, _now)),
                             max_bytes=50 * 2**20, suffixes=("csv", "xml")))
```

| Field | Meaning |
| --- | --- |
| `name` | the purpose in the API and in `<UploadZone purpose="statement">` of the app |
| `access` | `Access.ADMIN` or `Access.ACCOUNT` (every signed-in account, each for its own uploads) |
| `take` | gets the complete file (`TakenFile`: `name`, `size`, `path`, `owner`) and answers what the browser learns |
| `max_bytes` | the largest file of this purpose, below `transfer.max_upload_gb` |
| `suffixes` | the endings it takes, lowercase; empty takes any |
| `setup` | also on the page of the first setup, before any account exists (only the restore) |

`take` is the bridge to the module's use case, as `_saved()` is for the example's purpose `files`: it opens the file,
hands the stream to the use case, and returns a small mapping (the stored name, its checksum). The use case writes
through its port to the file gateway (`FileArea.write`, atomic, with the disk reserve) and takes the SHA-256 from that
write, never by reading the file again; `taken.sha256()` is only for a purpose that keeps the file without copying it.
The file's name comes from the browser: the use case checks it like any input (SEC-03), and an `AppError` it raises
fails the upload with its message.

`take` may run again: when the worker ends in the middle of it, the last piece comes again. Write the result so that a
second `take` of the same upload finds it done or does it once. A file that is large or whose processing takes long
is taken first and processed by a job (a queued command or a task, `guide-jobs.md`) that `take` queues.

## 2. Downloads

```python
downloads.append(DownloadPurpose("statement", Access.ACCOUNT, _statement_file(OpenStatement(statements, area))))
```

`open(key, caller)` finds the file by its key for the caller and returns a `Download`: `name`, `size`, `modified`,
`read(start, end)` (a stream opened at `start`, for `Range`), and `sent` for a file fetched once (removed after its
last byte). It raises a `NotFoundError` when there is none or none for this caller; it never tells another account's
files apart from missing ones. A purpose of `Access.ADMIN` names `command` when a role that may run that command may
download too (`dir_backup` for the backups). In the app: `DownloadButton`; a list's CSV is the built-in purpose
`export` with `ExportButton` (DAT-06).

**Never** `request.FILES`, `FileResponse`, `StreamingHttpResponse`, a static folder or `tus-js-client` outside
`frontend/src/transfer/upload.ts`; structural tests refuse them (UI-19). The CLI takes a path in `/data` or standard
input and writes an export to standard output; it never goes through `transfer`.

## 3. Calls to another service

What the program calls is fixed when it is built; where the service is and its secret belong to the installation.

**The need** in `config/backend/app_config.yaml`:

```yaml
connections:
  needs:
    shop: {purpose: "fetches the orders", auth: [bearer], probe: "api/health"}
    printer: {purpose: "prints the labels", auth: [none], probe: "", multiple: true}
```

`auth` lists the ways it may sign in (`none`, `bearer`, `header`, `basic`), `probe` the path that tells whether it
answers, `multiple: true` that an installation connects several of its kind. Each need has its text
`status.connection_name.<need>` in every UI language; the start refuses a need without it. The administrator sets it
up on the "Connections" page or with `edit connection` and `edit connection-secret` (`new connection <name> --need
printer` for each instance of a `multiple` need); the status page, `status` and `/metrics` ask it every half minute.

**The adapter** of the business module builds the other API's request and reads its answer; `app.platform.outgoing`
sends it. The adapter gets a function that gives the caller of its need at each use, wired in the module's
`wire_<module>` of `src/app/wiring.py` with the `Connections` of `parts.connections`:

```python
ShopOrders(lambda: caller_of(parts.connections.reach("shop", need="shop")))
PrinterQueue(lambda name: caller_of(parts.connections.reach(name, need="printer")))   # a `multiple` need, by instance
```

`caller_of` (`app.modules.connections.adapters.http_outside`) builds the `Outgoing` of the connection as it is set up
now, with its address, its way of signing in, its own certificate authority and its time limit; the status page's
probe uses it too. So a changed address or secret applies at the next call, and a connection not set up raises
`connection_not_ready`, which the command shows. `Connections.for_need("printer")` lists the instances of a
`multiple` need; `need=` keeps a module to its own. Inside a web or MCP request a call gets 3 s to connect and 8 s
in all, tries included, then `outgoing_request_too_long`: a call that may take longer belongs in a job (DAT-10).

```python
class ShopOrders:
    """Adapter: the orders of the shop's API (need `shop`)."""

    def __init__(self, caller: Callable[[], Outgoing]) -> None:
        self._caller = caller

    def since(self, day: date) -> tuple[Order, ...]:
        answer = self._caller().call("GET", "orders", params={"since": day.isoformat()})
        return tuple(_order(row) for row in _rows(answer))          # read only the fields the module needs
```

| Use | When |
| --- | --- |
| `call(method, path, params=, json_body=, content=, headers=, idempotency_key=, accept=)` | an ordinary call; the answer is buffered up to 10 MiB |
| `Multipart(fields, [FilePart(field, filename, bytes or file, type)])`: `content=form.to_bytes()` for `call`, `content=form` for `stream`, both with `headers=form.headers` | a form of fields and files (`multipart/form-data`), the way many services take documents; `to_bytes()` refuses a form above 10 MiB, `stream` reads the files as it sends them and tries again only when every file can seek |
| `stream(...)` as a context manager, `answer.chunks()` into `FileArea.write` | a transfer above 10 MiB; only in a job or the CLI (web and MCP workers refuse it) |
| `relay`, `httpx2_transport`, `RequestsAdapter`, `HttpxTransport` | a library or SDK that brings its own HTTP client: mount the bridge so its requests take the same way (STK-06) |

- **The path** is below the base address, without a query (that goes in `params`); an absolute URL, `//` or `..` is
  refused.
- **Sending twice:** `GET`, `HEAD`, `PUT`, `DELETE` are tried again after a failed connection, a timeout, 429, 502,
  503 or 504. A `POST` or `PATCH` is tried again only with `idempotency_key`; give one to every call that creates or
  pays something, made from the record's own ID, so a retry or a second run of the job is the same request.
- **Answers:** read only the fields the module needs and check them; an answer is input from outside (SEC-01). A
  status of 400 or above raises: 400–499 an `OutgoingRefusedError` (never tried again), 500 and above an
  `OutgoingError`, both with the status. An error status that is an answer for the module (a 404 for "no such order")
  goes into `accept`. The adapter turns a refusal into the module's error where the module has something to say
  ("The shop refused the order 4711.").
- **The secret** is never a parameter, a header the adapter sets or a log value: the connection signs in. When each user
  signs in as themselves, their secret comes from the block `user-secrets`
  ([guide-secrets.md](../../aquarium-security/references/guide-secrets.md) §9).
- **Long calls** are jobs: a command whose calls may take longer than a request or move more than 10 MiB is
  `queued` (DAT-10).
- **A library with a protocol of its own** (a bank, a device, a mail server) sits behind one adapter of one named
  need; its HTTP takes the one way through a bridge of the table above. Pin its version. Where the adapter has to use
  parts the library does not publish, keep them in that adapter alone, with a contract test on recorded answers, so
  that an update shows at once what changed. A session it keeps open while the person confirms at the service:
  [guide-jobs.md](guide-jobs.md) §5.
- **Files the service exports** (statements, reports) get a parser of their own, in a module that does not import
  the library: a manual import then works without the service, and a change of the library leaves it alone.
- **Tests** never reach the network: the adapter gets `lambda: caller_of(reach, transport=httpx2.MockTransport(…),
  resolve=lambda _h, _p: ("10.0.0.3",))` with a `Reach` of the test, and a contract test runs the port's cases against
  the fake and the adapter with recorded answers.

### A companion service

A container of another vendor beside the program that offers a service through its API (Gotenberg for PDF files, Apache
Tika for the text of documents, Ollama for a language model) is a **companion service**: a connection of a need like
any other, never a building block, a gateway or a part of the program. `docs/architecture.md` "Companion services"
shows the whole example.

- **Compose:** copy `aquarium-main/assets/templates/compose.companion.yaml` to `compose.<service>.yaml` in the project
  root and change only the service: its name, profile, image, health check, `tmpfs` and, for a service that keeps
  something such as Ollama's models, a volume of its own. The rest stays: read-only, `cap_drop: [ALL]` without
  `cap_add`, `devices` or the host's `pid` or `ipc`, `no-new-privileges`, no published port, only the network `companions` without a way out, and the program waiting for
  it healthy with `required: false`. Add the two commented lines to `.env.example` and the service to
  `docs/installation.md` "Companion services". `tests/structure/test_companions.py` checks every such file.
- **The image:** the version the user chose, pinned by its index digest (`docker buildx imagetools inspect
  <image>:<version>`), and the same `image`, `version` and `index_digest` as a section of its own in
  `config/build/targets.toml`, where the package round finds it (a structural test keeps both equal). It is not
  mirrored: Docker takes it from its vendor, and the project hands no copy on, so it stays out of
  `THIRD_PARTY_NOTICES.md` like the database servers. Tell the user its license before it is chosen, and a language
  model's license for every model the program loads, and name both in `docs/licensing.md`.
- **The connection:** a need with its `probe` (Gotenberg `health`, Tika `tika`, Ollama `api/version`), whose base
  address is the service's name, `http://<service>:<port>/`; `localhost` is the program's own container, and plain
  `http` is right inside the network of the companions. `status` and the status page show whether it answers.
- **Calls:** in jobs whenever one may take longer than a request (rendering, reading a large document, a model's
  answer); the connection's time limit goes up to 600 seconds. Documents go as a `Multipart` form.
- **Its data is not the program's:** nothing of the service goes into the program's backup; a model or a cache it
  keeps comes back on its own after a restore.

## 4. Webhooks

Webhooks send chosen events to other services; the administrator names an address and its events, the program signs
every delivery and tries it again on its own plan (UI-20). A module offers an event to webhooks by adding it to the
event enum (LOG-06), logging it where it happens, and adding it to `connections.webhook_events` in `app_config.yaml`;
nothing else ever leaves through a webhook. An event carries only what a receiver may learn: names and numbers, never
a secret or the content of a user's file. A service that should control the program uses the API with an access
(`aquarium-external-access`), not a webhook.

## 5. Notifications

The user's notification service (e-mail, ntfy, Gotify, Telegram and others through Apprise) gets the log events listed
in `notifications.events` of `app_config.yaml`, which the plan decides with the user (UI-16, PLN-05). A module that
has something worth telling (an import failed, a limit was reached) adds an event to the enum, logs it with its
context fields, and the plan adds it to the list. The service's address is a Docker secret; without it nothing is
sent. A message inside the app after an action is the app's feedback (`notify()`), not a notification.
