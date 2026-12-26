# Configuration

## Overview

For users, operators and developers: which files configure the program, which settings you can change, where a
value comes from, and how settings move to another installation. The volumes and secrets of a running installation
are in [installation.md](installation.md).

## Files

The format of a file tells who owns it and whether an update replaces it.

| File | Content | Changed by | On update |
| --- | --- | --- | --- |
| `config/backend/app_config.yaml` | how the program works: every setting users do not change, with its default | the developer | replaced |
| `config/settings/settings.xml` | the settings users change: type, default, limits, who changes them, label, environment variable; checked against `settings.xsd` | the developer | replaced |
| `config/backend/logging.yaml` | log format and handlers | the developer | replaced |
| `config/frontend/i18n/<language>.json` | every text users see | the developer, translators | replaced |
| `config/frontend/ui.json` | the look of the web interface: colors (light and dark), the sidebar's, the bar's, the headings' and the icons' own colors, spacing, radius, shadow, durations, blur, easing, the values of motion and effects, and fonts (text, headings, code) as design tokens, built into the stylesheet (a change needs `scripts/vue.py build` or a new image) and checked at start; the dev container shows all of them in the workbench `/app/styleguide` | the developer | replaced | |
| `pyproject.toml`, `config/build/*.toml` | name, version, build | the developer | replaced |
| `src/app/**/migrations/*.py` | the schema of the core and the program database, Django's migrations per app | the developer | replaced; pending migrations run at the next start, after a backup | |
| `src/app/platform/reference/migrations/*.py`, `reference/seed/*.csv` | the reference data, built into `reference.sqlite` | the developer | replaced | |
| `/config/core.sqlite` | the program's own data: users, sessions, the sign-in throttle, the second factors, jobs, events, audit log, mirrored catalog and texts, and your settings | the program, through every command, the web interface and `manage migrate` | migrated at the next start, after a backup; never replaced; part of every backup | |
| `/config/program.sqlite` | the data of the program's own modules, such as parameters, lists, rules and states | the program, through its modules' commands, and `manage migrate --database program` | migrated at the next start, after a backup; never replaced; part of every backup | |
| `/config/documents/` | program information without a fixed structure, one file per group: `system` with the tool directory and the system profile ([data.md](data.md#documents)), and the program's own | the program, through its writer of the documents | the start replaces the tool directory when the tools or the system changed | |
| `/data` | the backups in `backups/`, the external data the program works on and what it produces from it, exported settings in `exports/`; each folder carries a marker file `.aquarium` | you and the program | never touched by an update | |
| `/config/program.version`, `/config/data.id` | the version that last ran on the data, and which `/data` the data belongs to ([operations.md](operations.md)) | the program | written by the program | |
| `/config/web/secret_key` | the generated key of the session cookies and CSRF tokens | the program, at the first start of `serve` | never touched; in backups only with `web.backup_key`, otherwise a restore keeps the current key | |
| `/config/inbox/uploads` | uploads in pieces (module `transfer`), until their purpose takes the file | the program | removed when the upload is complete or canceled, or after `transfer.unfinished_hours` without a piece; never in a backup | |

Every other file the program keeps on `/config` is listed in [data.md](data.md), with how long it is kept.

Your settings are stored in the core database; change them with `set`, on the settings page of the app
(administrators) or on the "My profile" page (theme and language). Every user changes their own theme and language
with `set ui.theme dark --user <itself>` and `set ui.theme --reset --user <itself>`; everything else is for
administrators.
Only values that differ from what applies anyway are stored. A stored value that the definition no longer allows is
ignored and reported once in the log at the start, so that an older program version still finds it; a key the
definition renames keeps its value.

## Where a value comes from

Later sources win:

1. the default, in `app_config.yaml` or `settings.xml`,
2. the value stored for the program (`set`),
3. the value stored for a role, `admin` or `user` (`set --role`),
4. the value stored for a user (`set --user`; the user themselves for their theme and language),
5. an environment variable, where one is listed below; it fixes the value for everyone,
6. a command line option, for example `--lang`, for one call.

A value of a role or a user counts only for the settings that may be stored there. `set` shows the source of every
value. A setting marked "at once" applies in every running process with the next request; the others at the next
start.

A text setting may show in the code editor (`widget="code"` with `language="json"`, `yaml`, `toml` or `markdown`):
the settings page highlights it, and the program stores JSON, YAML and TOML only when they can be read; otherwise the
parser's message marks the text. The template itself has no such setting.

A list holds its entries separated by commas, for example `set example.extensions jpg,png`; an empty value is the
empty list. A setting with a unit shows it next to the field, and one that applies only when another setting has a
value is inactive on the settings page otherwise.

A module brings its own settings: keys `<module>.<name>`, a group of that name in `settings.xml` for those users
change, and a section of that name in `app_config.yaml` for those only developers set. Values of a module that do not
fit together, such as a minimum above its maximum, are refused by `set`; stored ones are ignored and reported at the
start, like a value the definition no longer allows.

## Moving settings to another installation

`export setting` writes the values in effect of every setting, for the program, every role and every user, as a
JSON document to `/data/exports` (`--scope` for one scope, `--name` for the file name, otherwise
`settings-<time>.json`); administrators download it on the settings page as well. Values from environment variables
count; secrets are never in it. `import setting <name>` reads such a document from `/data/exports`, shows what it would
change and stores everything in one change; values for unknown settings, roles or users, values this program
refuses, and values of a module that do not fit together with its other values are left out and named. Both commands
take a file name in that folder, not a path. On the settings page a document is uploaded first: it is stored in
`/data/exports` under its own name, or with `-2`, `-3` … when that is taken, and imported from there.

Every user takes their own preferences along the same way, on their profile page: `export preference` writes them as
a document of the same form, which the browser downloads once and which is never kept, neither on `/config` nor on
`/data` (removed once downloaded, otherwise after five minutes); an uploaded one is imported with `import preference`
after the same look at every change. It applies to the user who imports it, whatever user the document names,
and only preferences are taken. In a terminal, `export preference --user <account>` writes the document to standard
output and `import preference - --user <account> --yes` reads one from standard input.

The document is the same in every Aquarium program:

```json
{
  "format": "aquarium-settings",
  "version": 1,
  "program": {"name": "myprog", "version": "1.4.0"},
  "created": "2026-11-10T18:30:00+00:00",
  "system": {"log.level": "info", "example.extensions": ["jpg", "png"], "log.files": false},
  "roles": {"admin": {"ui.theme": "dark"}},
  "users": {"anna": {"ui.theme": "light", "ui.language": "de"}}
}
```

| Entry | Content |
| --- | --- |
| `format`, `version` | `aquarium-settings` and `1`; a document of another form or version is refused whole |
| `program`, `created` | the program and the time that wrote it, for people; an import does not read them |
| `system` | the program's values, key → value |
| `roles`, `users` | per role or user, key → value |

A section the document does not cover is missing; a preferences document has only `users`, with one user. A value
is a JSON value of its setting's type: `true` or `false`, a number, a text, or a list of texts for a list. A text in the
form `set` takes counts as well (`"true"`, `"12"`, `"jpg,png"`), so a document edited by hand needs no care with types;
the settings definition decides what is valid, as it does for `set`.

## Settings

### Settings users change

<!-- generated: settings -->
Generated from `config/settings/settings.xml` (`scripts/generate_docs.py`); do not edit.

| Key | Values | Default | Stored for | Environment variable | Takes effect | Meaning | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ui.language` | `en`, `de` | `en` | system, role, user | – | at once | Language of messages and pages. | |
| `ui.theme` | `system`, `light`, `dark` | `system` | system, role, user | – | at once | Light, dark, or as the device is set. | |
| `ui.sounds` | `true`, `false` | `false` | user | – | at once | A short tone when one of your jobs finished or failed. | <!-- aquarium:block feedback --> |
| `ui.speech` | `true`, `false` | `false` | user | – | at once | Says aloud when one of your jobs finished or failed. | <!-- aquarium:block feedback --> |
| `ui.notifications` | `true`, `false` | `false` | user | – | at once | A notification of the system when one of your jobs finished or failed while the page is not shown; a click on it opens the job. | <!-- aquarium:block feedback --> |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | system | `LOG_LEVEL` | at the next start | Log level of the services and of the log files; commands use -v and -q. | |
| `log.files` | `true`, `false` | `false` | system | – | at the next start | Also write /config/logs/app.log and error.log. | |
| `web.allowed_hosts` | text matching `([A-Za-z0-9.\-]+(:[0-9]{1,5})?(, *[A-Za-z0-9.\-]+(:[0-9]{1,5})?)*)?` | empty | system | `WEB_ALLOWED_HOSTS` | at the next start | Host names the web interface answers to besides localhost and IP addresses, comma-separated, for example nas.local; behind a reverse proxy on a port of its own with that port, for example nas.local:8443. | |
| `web.trusted_proxies` | a list separated by commas of text matching `[0-9A-Fa-f.:]+(/[0-9]{1,3})?` | empty | system | `WEB_TRUSTED_PROXIES` | at the next start | IP addresses and networks of the reverse proxies in front of the program, comma-separated, for example 172.18.0.0/16 for a proxy container in the same Docker network. Only a request from these may name the client's address and HTTPS (X-Forwarded-For, X-Forwarded-Proto). Never the whole home network: any device in it could then claim another address. | |
| `web.base_path` | text matching `/?([A-Za-z0-9._~\-]+(/[A-Za-z0-9._~\-]+)*/?)?` | empty | system | `WEB_BASE_PATH` | at the next start | The path under which a reverse proxy serves the program on a host name it shares with others, for example /aquarium for https://nas.example.org/aquarium/. The proxy passes the path on as it came, without cutting it off. Empty: the program has the host name to itself. Directly at the container the program answers without the path as well. | |
| `web.backup_key` | `true`, `false` | `false` | system | – | at the next start | Backups hold /config/web/secret_key, which signs the logins: whoever can read such a backup could forge a login. Without it a restore keeps the current key, and on a new computer everyone signs in again. | |
| `web.max_workers` | text matching `([0-9]{1,4})?` | empty | only the environment | `WEB_MAX_WORKERS` | at the next start | Empty: as many as the cores allow. A number caps the web workers the program starts by the load: at least 2, at most one per core; only its environment variable changes it. | <!-- aquarium:part worker-limit --> |
| `web.two_factor_admins` | `true`, `false` | `false` | system | – | at the next start | Administrators must sign in with a second factor; one without it sets it up right after signing in. | <!-- aquarium:block two-factor --> |
| `transfer.max_upload_gb` | whole number, 1 to 10000, in GB | `10` | system | – | at once | The largest file the browser may upload, for example a backup; a purpose of the program may allow less. The upload also needs this much free space on /config. | |
| `jobs.executor` | `thread`, `process` | `thread` | only the environment | `JOBS_EXECUTOR` | at the next start | Threads for files and external programs, processes for CPU-bound work; only its environment variable changes it. | |
| `jobs.max_parallel` | text matching `([0-9]{1,4})?` | empty | only the environment | `JOBS_MAX_PARALLEL` | at the next start | Empty: as many as the cores and the memory allow, at most 8. A number caps them: at least 1, at most 8; waiting jobs stay in the queue. Only its environment variable changes it. | |
| `mcp.schedule_changes` | `true`, `false` | `false` | system | – | at once | AI agents may create, change and delete schedules through MCP. They always see them. Only an administrator changes this, never an agent. | <!-- aquarium:block external-access --> |
| `mcp.client_ids` | a list separated by commas of text matching `https://[A-Za-z0-9.\-]+(:[0-9]{1,5})?/[^,\s]*` | empty | system | – | at once | The addresses (https) of the metadata documents of MCP clients that may sign in over the network, separated by commas, such as the address a client's documentation names. Empty: none. A user still allows each client on the consent page. Only an administrator changes this, never an agent. | <!-- aquarium:block external-access --> |
| `mcp.open_registration` | `true`, `false` | `false` | system | – | at once | Any MCP client may register itself over the network and then ask a user for consent; at most 10 registrations per address and hour, and a client nobody allowed within 7 days is removed. Off: only the clients listed in mcp.client_ids. Only an administrator changes this, never an agent. | <!-- aquarium:block external-access --> |
| `external_db.host` | text matching `([A-Za-z0-9.\-]+)?` | empty | only the environment | `DB_HOST` | at the next start | Host name of the server of the program's own external database, for example db; empty when the program has none, and with SQLite. Only its environment variable sets it; the password is the Docker secret db_password. | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `external_db.port` | whole number, 0 to 65535 | `0` | only the environment | `DB_PORT` | at the next start | The port the database server listens on; 0 takes the usual one, 5432 for PostgreSQL and 3306 for MariaDB and MySQL. | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `external_db.name` | text matching `([A-Za-z0-9_\-]+\|/[A-Za-z0-9 ._/\-]+)?` | empty | only the environment | `DB_NAME` | at the next start | The name of the program's database; with SQLite the absolute path of its file, on a local disk. | <!-- aquarium:block external-db --> |
| `external_db.user` | text matching `([A-Za-z0-9_\-]+)?` | empty | only the environment | `DB_USER` | at the next start | The database user the program connects as; it owns the program's tables, never a superuser. | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `external_db.dialect` | `postgresql+psycopg`, `mariadb+pymysql`, `mysql+pymysql`, `sqlite` | `postgresql+psycopg` | only the environment | `DB_DIALECT` | at the next start | Which database the program speaks to: postgresql+psycopg for PostgreSQL, mariadb+pymysql for MariaDB, mysql+pymysql for MySQL, or sqlite for a SQLite file. | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `external_db.migrate` | `start`, `command` | `start` | only the environment | `DB_MIGRATE` | at the next start | start migrates the program's tables at every start, in one transaction that a failure rolls back; a database that cannot do this always waits for the command. command leaves it to an administrator's migrate external. | <!-- aquarium:block external-db --> |
| `example.skip_hidden` | `true`, `false` | `false` | system | – | at once | run checksum leaves out files and folders whose names start with a dot. | <!-- aquarium:block example --> |
| `example.extensions` | a list separated by commas of text matching `[A-Za-z0-9_\-]+` | empty | system | – | at once | run checksum includes only files with these extensions, without the dot, for example jpg, png; empty includes every file. | <!-- aquarium:block example --> |
<!-- end generated -->

### Settings of the program

The developer sets these in `app_config.yaml`; an update replaces them.

| Key | Type | Default | Meaning | |
| --- | --- | --- | --- | --- |
| `log.file_max_bytes` | whole number, at least 1 | `10000000` | size at which a log file is rotated | |
| `log.file_count` | whole number | `5` | rotated files kept per log file | |
| `log.events_keep_days` | whole number, at least 1 | `90` | days the event table keeps an entry, for the status page, `dir event` and `type error` | |
| `log.audit_keep_days` | whole number, at least 1 | `365` | days the audit log keeps who changed what, through which way | |
| `log.events_keep_max` | whole number, at least 1 | `100000` | entries the event table keeps at most; a flood inside `log.events_keep_days` loses its oldest entries, with the warning `data_capped` | |
| `log.audit_keep_max` | whole number, at least 1 | `1000000` | entries the audit log keeps at most; the oldest go first, with the warning `data_capped`, so that no entry of the security trail goes unnoticed | |
| `external_paths` | folders by name | none | folders of processed data outside the program | |
| `data.folders` | folders by name with their purpose | `files`, `exports`, `originals` | the folders of `/data` besides `backups/`, created at the first start with a marker file `.aquarium` | |
| `backup.keep` | whole number, at least 2 | `5` | the newest backups the clean-up keeps after each backup | |
| `backup.exclude` | list of names | `logs`, `cache`, `tmp` | top-level folders of `/config` that are not backed up | |
| `backup.signature` | `soft`, `strict` | `soft` | how a restore treats a backup signed by another key than this installation's: `soft` restores it with a warning, `strict` needs its fingerprint confirmed ([backup.md](backup.md)) | |
| `backup.encrypt` | `true`, `false` | `false` | encrypt backups with the Docker secret `backup_password` | <!-- aquarium:block backup-encryption --> |
| `jobs.shutdown_grace` | whole number, at least 1, below 50 | `45` | seconds a job may take to end after a stop or at the shutdown; then it is killed | |
| `jobs.keep_days` | whole number, at least 1 | `90` | days an ended job stays in the job list, and an interrupted one after its last change, with its items, attempts, output and lock file; its copies of the originals for `undo job` go with it | |
| `jobs.keep_max` | whole number, at least 1 | `10000` | ended jobs the job list keeps at most; the oldest go first, with the warning `data_capped`; waiting and running jobs never count | |
| `jobs.output_keep_days` | whole number, at least 1 | `14` | days an ended job keeps the output of its process; then the job page says it is gone; it goes no later than the job | |
| `config.reserve_mb` | whole number, at least 1 | `100` | the megabytes a large write leaves free on `/config`, so that the databases never run out of space; a write that would eat into them stops with a message | |
| `data.reserve_mb` | whole number, at least 1 | `100` | the megabytes a large write leaves free on `/data` and on each external folder the program writes to; a write that would eat into them stops with a message | |
| `cache.files_max_mb` | whole number, at least 1 | `256` | the most megabytes the kept results take, such as the last check of each backup (the group `results` in `/config/documents/`); the clean-up removes the oldest first | |
| `transfer.chunk_mb` | whole number, 1 to 8 | `8` | the largest piece of an upload in megabytes (MiB), at most the 8 MiB the Steward takes; the web server accepts a body this large only for the pieces of an upload, every other request stays below `web.max_request_bytes` | |
| `transfer.unfinished_hours` | whole number, at least 1 | `24` | hours an upload may get no piece before the clean-up removes it with its bytes | |
| `protection.originals` | absolute path | `/data/originals` | copies of files before a job changes them, for `undo job` | |
| `tools.timeout_seconds` | whole number, at least 1 | `600` | seconds after which an external program is stopped | |
| `notifications.events` | list of log events | `unexpected_error`, `job_finished`, `backup_failed`, `backup_other_key`, `update_rolled_back`, `process_failed`, `memory_stage`, `schedule_failed`, `schedule_refused`, `job_waiting`, `audit_failed`, `audit_lost`, `account_cleanup_failed` | the events that send a notification | |
| `notifications.timeout_seconds` | whole number, at least 1 | `30` | seconds per service, and how long the program waits for them at its end | |
| `connections.needs` | services by name | none | the services the program calls, written when it is built: what it does with each, the ways it may sign in, and the path that tells whether it answers (Connections, below) |
| `connections.webhook_events` | list of log events | `job_finished`, `backup_created`, `backup_failed`, `schedule_failed`, `process_failed`, `memory_stage` | the only events a webhook may get; nothing else ever leaves through one |
| `connections.deliveries_keep_days` | whole number, at least 1 | `7` | days ended deliveries of webhooks stay, for `type webhook` |
| `vault.needs` | entries by name | none | what each user may store to sign in at another service (SEC-05), written when the program is built; `login: true` when a login name goes with the secret; the start requires the texts `user_secrets.name.<name>` and `user_secrets.purpose.<name>` | <!-- aquarium:block user-secrets --> |
| `external_db.pool_size` | whole number, at least 1 | `5` | connections each process keeps open to the external database | <!-- aquarium:block external-db --> |
| `external_db.max_overflow` | whole number | `5` | connections a process may open to it on top for a moment; every process together may reach the sum of both, which the database's `max_connections` must allow ([installation.md](installation.md#external-database)) | <!-- aquarium:block external-db --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | how the first administrator user is set up: in the browser with the one-time code from the container log, only with a command in the container ([operations.md](operations.md)), or by the first visitor | |
| `web.max_request_bytes` | whole number, 1 to 8388608 | `1000000` | the largest request body the web server accepts, at most the 8 MiB the Steward takes | |

## Notifications

The program sends chosen log events to services such as ntfy, Gotify, e-mail, Telegram or Matrix through Apprise
(UI-16). Each service is one Apprise URL, for example `ntfys://ntfy.sh/<topic>` or
`mailtos://<user>:<password>@<server>`; the URLs hold tokens and passwords, so they are the Docker secret
`notification_urls`, one per line (Secrets, below). `notifications.events` chooses the events (Settings, above): by
default an unexpected error, a finished job, a failed backup, a backup signed with another key, a rolled-back update, a
process that failed too often, a change of the memory emergency mode, and a schedule that failed or was refused. A
service that does not take a notification is tried again by itself, without the others getting it twice. Without the
secret no notification is sent, and nothing else changes.

## Connections

The program calls the services it was built for, for example Home Assistant or Paperless (UI-20). Each is a need in
`connections.needs`, which the program brings; where a service is and how a call signs in belong to your
installation, and an administrator sets a single need on the "Connections" page or with `edit connection` and
`edit connection-secret`. A need marked `multiple: true` accepts several named connections created with
`new connection <name> --need <need>` (globally unique `<name>`), for example several weather stations of the same
protocol. The secret can also be the Docker secret `connection_<name>`, which wins. Every call goes
only to the host of that address and follows no redirect to another one; addresses in the home network are allowed,
the container itself and the metadata of a cloud never. An address with `http://` works, and the page and the status
warn that calls and their secret travel readable on the network. `dir connection` shows what is set up (with
`--need <need>` to filter by need), the status page whether each service or instance answers.

A webhook sends chosen events to another service, for example n8n or Home Assistant, signed after
[Standard Webhooks](https://www.standardwebhooks.com/); its secret is shown once when it is created. Only the events of
`connections.webhook_events` can be chosen. A webhook opens no door into the program: a service that should control
it uses the external API.

```yaml
connections:
  needs:
    home_assistant: {purpose: "switches the lights", auth: [bearer], probe: "api/"}
    weather: {purpose: "fetches the weather reports", auth: [none], probe: "", multiple: true}
    nas: {purpose: "keeps the scans", auth: [key, password], probe: "", kind: sftp}
```

The needs are written when the program is built, not by the person who installs it:

| Key | Meaning |
| --- | --- |
| the need's name | lowercase letters, digits and `_`, at most 40, starting with a letter; for a single need also the secret's name `connection_<name>`; the status page shows the text `status.connection_name.<name>`, which the start requires |
| `purpose` | what the program does with the service, in one sentence; shown on the "Connections" page |
| `auth` | the ways a call may sign in, the first preselected: `none`, `bearer` (`Authorization: Bearer <secret>`), `header` (a header of your own, such as `X-Api-Key`), `basic` (`user:password`); never a secret in the query; an SFTP server: `password`, or `key` (a private key, only as the Docker secret `connection_<name>`) |
| `kind` | optional (`http` without it): `http` for a service with an API; `webdav` or `sftp` for a file server whose folder an entry of `external_paths` names (External folders); a file server is never `multiple` |
| `probe` | the path below the address whose answer tells that the service is there, empty for the address itself; no other host, no `..`, no query |
| `multiple` | optional (`false` without it); `true` lets administrators create several named connections for this need (`new connection <name> --need <need>`), each with its own Docker secret `connection_<name>` and `connection_<name>_ca` |

A wrong need, or an unknown event in `connections.webhook_events`, stops the start with its key.

An SFTP server has an address `sftp://user@host[:port]/folder`: the folder starts at the root of the server, so that
`sftp://user@host/` is the root itself, and without anything after the host the address means the user's home. The
`folder` of an entry of `external_paths` lies below it. The connection is ready only with the server's host key, which
an administrator pins once: `ssh-keyscan nas.lan` on a machine you trust shows it, and one of its lines (for example
`ssh-ed25519 AAAA…`) goes into `edit connection nas --host-key "…"` or the field on the "Connections" page. The program
trusts no other key; another server forgets it, so that a moved address never reaches a stranger with your key.

<!-- aquarium:begin block external-access -->
## Access from outside

Other programs and AI agents reach the program through the external API with access tokens ([api.md](api.md)) and the
MCP server ([mcp.md](mcp.md)). It needs no secret of its own: a token or a client's secret is shown once when the
access is created and kept only as a hash in the core database, so a backup holds no usable token.

- **Ports.** The API answers on the web's port 8080; MCP over the network on 8081, which `compose.yaml` does not
  publish (the line is there, commented out). Locally an agent needs neither port.
- **Host name and proxy.** Behind a reverse proxy, its name goes into `web.allowed_hosts`, with its port when it
  answers on another than 443, and its address into `web.trusted_proxies`, so that the program sees the client and
  HTTPS ([installation.md](installation.md#reverse-proxy-and-https)). Below a path of a shared host name
  (`web.base_path`) the proxy also sends the metadata of the sign-in at the root to the program (Under a path).
- **MCP clients.** `mcp.client_ids` lists the metadata addresses of the MCP clients that may sign a user in;
  `mcp.open_registration` lets any client register itself. Both are off at first, so only tokens of accesses work.
  `mcp.schedule_changes` lets agents create, change and delete schedules. Only an administrator changes these three,
  never an agent.
- **Accesses** expire after 90 days unless chosen otherwise when they are created; there is no setting for it.

```text
set web.allowed_hosts nas.example.org
set web.trusted_proxies 172.18.0.0/16
set mcp.client_ids https://client.example.org/oauth/metadata.json
```
<!-- aquarium:end block external-access -->
## External folders

A program that processes your files, for example photos on a NAS share, reads them from a folder you mount into the
container. Each such folder is listed in `external_paths` with its container path, whether the program may only read
it, and its purpose:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Commands read paths only below `/config`, `/data` and these folders, and write only below `/data` (not in
`backups/`, which only the backup commands write) and the folders that are not read-only.

A folder on a WebDAV or SFTP server needs no mount: its entry names the `connection` of a need with the kind `webdav`
or `sftp` and the `folder` below the connection's address, and the program sees it at `path`, where nothing lies in
the container. Until the connection is set up, the status page shows the folder as not reachable; the program works
on without it.

```yaml
external_paths:
  scans: {path: /remote/scans, read_only: false, purpose: "scans to file", connection: nas, folder: "inbox"}
```

A server tells its free space only over SFTP; on WebDAV a large write is not checked against a reserve, and a file
keeps the time the server gave it. A program never removes a whole folder there. A command that hands such a file to an
external program needs room for a local copy of it ([data.md](data.md#what-config-holds)). An SFTP server must not replace a
file on a plain rename, as the protocol asks and OpenSSH does. On one that does (`rclone serve sftp`, for example), of
two writers that create the same new file at the same moment the later one wins. Some servers show a folder they may
not read as empty instead of refusing it.

## Values for Compose: .env

A file `.env` beside `compose.yaml` sets where the program keeps its volumes, its address and port, its time zone, its
optional caps ([operations.md](operations.md#capacity-and-memory)) and, with an external database, where that database
is (`.env.example` shows every variable with its default; `config/build/environment.toml` explains each). Without `.env`
the defaults apply. It holds only values that may be seen: never a password, a token or a key, which are secrets
(below). The tests refuse a variable that is not listed, a value of the wrong kind, and anything that looks like a
secret, also in your own `.env`.
<!-- aquarium:begin block external-db -->
<!-- aquarium:begin part database-servers -->

One secret may stand there: the external database's password `DB_PASSWORD`, when you chose it as a variable
([installation.md](installation.md#external-database); then `chmod 600 .env`).
<!-- aquarium:end part database-servers -->
<!-- aquarium:end block external-db -->

## Secrets

Passwords, tokens and URLs with credentials never stand in a file of the program. The program reads each one from the
Docker secret `/run/secrets/<name>`, or from the file named in `<NAME>_FILE`; a plain environment variable `<NAME>` is
only a fallback, because `docker inspect` shows it, and an empty one counts as not set.

| Secret | Used for |
| --- | --- |
| `backup_password` | the password of encrypted backups (`backup.encrypt`); a lost password means a lost backup | <!-- aquarium:block backup-encryption --> |
| `db_password` | the password of the program's own external database; the variable `DB_PASSWORD` is an equal way, without the warning ([installation.md](installation.md#external-database)) | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `backup_signing_key` | the Ed25519 private key (PEM) that signs the backups; without it the program generates one at the first start in `/config/keys/backup_signing.key`; with it a new installation restores its own backups without asking for the key's fingerprint | |
| `notification_urls` | the Apprise URLs of the notification services, one per line | |
| `connection_<name>` | the token, key or `user:password` of a connection to a service the program calls; wins over a secret set in the app |
| `connection_<name>_ca` | a certificate authority of the service's own (PEM), for a service in the home network with a self-signed certificate; the certificate is checked all the same |
| `web_secret_key` | signs the session cookies and CSRF tokens of the web interface, at least 32 characters; without it the program generates one at the first start in `/config/web/secret_key` | |

## Format exceptions

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `frontend/.npmrc` (npm),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium-*/SHA256SUMS` (checksums of the skill files, `sha256sum` format), the JSON output of the
command line (`--json`) and `src/app/banner.txt`, the ASCII banner of `--version`, the shell and the page "About".
Logs are plain text in logfmt.

TinyDB files keep TinyDB's own JSON format. <!-- aquarium:variant reef -->

A backup holds `manifest.json` and `SHA256SUMS`, so that it can be checked without the program (see
[backup.md](backup.md)).

## See also

- [data.md](data.md): the files on `/config` and what each one holds.
- [backup.md](backup.md): every backup holds the settings.
- [installation.md](installation.md): volumes, secrets, `.env` and updates of an installation.
- [cli.md](cli.md): `set`, `export setting` and `import setting`.
- [README.md](README.md): every document with one sentence.
