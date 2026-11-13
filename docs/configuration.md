# Configuration

Which files configure the program, which settings you can change and where a value comes from.

## Files

The format of a file tells who owns it and whether an update replaces it.

| File | Content | Changed by | On update |
| --- | --- | --- | --- |
| `config/backend/app_config.yaml` | how the program works: every setting users do not change, with its default | the developer | replaced |
| `config/settings/settings.xml` | the settings users change: type, default, limits, who changes them, label, environment variable; checked against `settings.xsd` | the developer | replaced |
| `config/backend/logging.yaml` | log format and handlers | the developer | replaced |
| `config/frontend/i18n/<language>.json` | every text users see | the developer, translators | replaced |
| `config/frontend/ui.json` | the look of the web interface: colors (light and dark), spacing, radius, shadow, durations, blur, easing, the values of motion and effects, and fonts as design tokens, built into the stylesheet (a change needs `scripts/vue.py build` or a new image) and checked at start; the dev container shows all of them in the workbench `/app/styleguide` | the developer | replaced | |
| `pyproject.toml`, `config/build/*.toml` | name, version, build | the developer | replaced |
| `src/app/**/migrations/*.py` | the schema of the core and the program database, Django's migrations per app | the developer | replaced; pending migrations run at the next start, after a backup | |
| `src/app/platform/reference/migrations/*.py`, `reference/seed/*.csv` | the reference data, built into `reference.sqlite` | the developer | replaced | |
| `/config/core.sqlite` | the program's own data: accounts, sessions, the sign-in throttle, the second factors, jobs, events, audit log, mirrored catalog and texts, and your settings | the program, through every command, the web interface and `manage migrate` | migrated at the next start, after a backup; never replaced; part of every backup | |
| `/config/program.sqlite` | the data of the program's own modules, such as parameters, lists, rules and states | the program, through its modules' commands, and `manage migrate --database program` | migrated at the next start, after a backup; never replaced; part of every backup | |
| `/config/program.tinydb` | program information without a fixed structure: the tool directory with the system profile (docs/data.md, Documents), and the program's own | the program | the start replaces the tool directory when the tools or the system changed | |
| `/data` | the backups in `backups/`, your working data and what the program produces from it, exported settings in `exports/`; each folder carries a marker file `.aquarium` | you and the program | never touched by an update | |
| `/config/program.version`, `/config/data.id` | the version that last ran on the data, and which `/data` the data belongs to (docs/operations.md) | the program | written by the program | |
| `/config/web/secret_key` | the generated key of the session cookies and CSRF tokens | the program, at the first start of `serve` | never touched; in backups only with `web.backup_key`, otherwise a restore keeps the current key | |
| `/config/inbox/uploads` | uploads in pieces (module `transfer`), until their purpose takes the file | the program | removed when the upload is complete or cancelled, or after `transfer.unfinished_hours` without a piece; never in a backup | |
| `/config/cache` | the file cache: results that are expensive to compute, such as the last check of each backup | the program | removed oldest first beyond `cache.files_max_mb`; never in a backup | |

Every other file the program keeps on `/config` is listed in docs/data.md, with how long it is kept.

Your settings are stored in the core database; change them with `set`, on the settings page of the app
(administrators) or on the page "My account" (theme and language). Every account changes its own theme and language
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
4. the value stored for an account (`set --user`; the account itself for its theme and language),
5. an environment variable, where one is listed below; it fixes the value for everyone,
6. a command line option, for example `--lang`, for one call.

A value of a role or an account counts only for the settings that may be stored there. `set` shows the source of every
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

`export setting` writes the values in effect of every setting, for the program, every role and every account, as a
JSON document to `/data/exports` (`--scope` for one scope, `--name` for the file name, otherwise
`settings-<time>.json`); administrators download it on the settings page as well. Values from environment variables
count; secrets are never in it. `import setting <name>` reads such a document from `/data/exports`, shows what it would
change and stores everything in one change; values for unknown settings, roles or accounts, values this program
refuses, and values of a module that do not fit together with its other values are left out and named. Both commands
take a file name in that folder, not a path. On the settings page a document is uploaded first: it is stored in
`/data/exports` under its own name, or with `-2`, `-3` … when that is taken, and imported from there.

Every account takes its own preferences along the same way, on its account page: `export preference` writes them as
a document of the same form, which the browser downloads once and which is never kept, neither on `/config` nor on
`/data` (removed once downloaded, otherwise after five minutes); an uploaded one is imported with `import preference`
after the same look at every change. It applies to the account that imports it, whatever account the document names,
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
| `roles`, `users` | per role or account, key → value |

A section the document does not cover is missing; a preferences document has only `users`, with one account. A value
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
| `ui.dashboard` | text | `{}` | user | – | at once | Where the tiles of the dashboards stand, by dashboard; the dashboards store it themselves. | <!-- aquarium:block dashboard --> |
| `ui.sounds` | `true`, `false` | `false` | user | – | at once | A short tone when one of the account's jobs finished or failed. | <!-- aquarium:block feedback --> |
| `ui.speech` | `true`, `false` | `false` | user | – | at once | Says aloud when one of the account's jobs finished or failed. | <!-- aquarium:block feedback --> |
| `ui.notifications` | `true`, `false` | `false` | user | – | at once | A notification of the system when one of the account's jobs finished or failed while the page is not shown. | <!-- aquarium:block feedback --> |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | system | `LOG_LEVEL` | at the next start | Log level of the services and of the log files; commands use -v and -q. | |
| `log.files` | `true`, `false` | `false` | system | – | at the next start | Also write /config/logs/app.log and error.log. | |
| `web.allowed_hosts` | text matching `([A-Za-z0-9.\-]+(:[0-9]{1,5})?(, *[A-Za-z0-9.\-]+(:[0-9]{1,5})?)*)?` | empty | system | `WEB_ALLOWED_HOSTS` | at the next start | Host names the web interface answers to besides localhost and IP addresses, comma-separated, for example nas.local; behind a reverse proxy on a port of its own with that port, for example nas.local:8443. | |
| `web.backup_key` | `true`, `false` | `false` | system | – | at the next start | Backups hold /config/web/secret_key, which signs the logins: whoever can read such a backup could forge a login. Without it a restore keeps the current key, and on a new computer everyone signs in again. | |
| `web.two_factor_admins` | `true`, `false` | `false` | system | – | at the next start | Administrators must sign in with a second factor; one without it sets it up right after signing in. | <!-- aquarium:block two-factor --> |
| `transfer.max_upload_gb` | whole number, 1 to 10000, in GB | `10` | system | – | at once | The largest file the browser may upload, for example a backup; a purpose of the program may allow less. The upload also needs this much free space on /config. | |
| `jobs.executor` | `thread`, `process` | `thread` | only the environment | `JOBS_EXECUTOR` | at the next start | Threads for files and external programs, processes for CPU-bound work; only its environment variable changes it. | |
| `external_db.host` | text matching `([A-Za-z0-9.\-]+)?` | empty | only the environment | `DB_HOST` | at the next start | Host name of the server of the program's own external database, for example db; empty when the program has none. Only its environment variable sets it; the password is the Docker secret db_password. | <!-- aquarium:block external-db --> |
| `external_db.port` | whole number, 1 to 65535 | `5432` | only the environment | `DB_PORT` | at the next start | The port the database server listens on. | <!-- aquarium:block external-db --> |
| `external_db.name` | text matching `([A-Za-z0-9_\-]+)?` | empty | only the environment | `DB_NAME` | at the next start | The program's database on the server. | <!-- aquarium:block external-db --> |
| `external_db.user` | text matching `([A-Za-z0-9_\-]+)?` | empty | only the environment | `DB_USER` | at the next start | The account the program connects as; it owns the program's tables, never a superuser. | <!-- aquarium:block external-db --> |
| `external_db.dialect` | `postgresql+psycopg` | `postgresql+psycopg` | only the environment | `DB_DIALECT` | at the next start | Which database and driver the program speaks to: postgresql+psycopg for PostgreSQL. | <!-- aquarium:block external-db --> |
| `external_db.migrate` | `start`, `command` | `start` | only the environment | `DB_MIGRATE` | at the next start | start migrates the program's tables at every start, in one transaction that a failure rolls back (PostgreSQL only); command leaves it to an administrator's migrate external. | <!-- aquarium:block external-db --> |
| `example.skip_hidden` | `true`, `false` | `false` | system | – | at once | run checksum leaves out files and folders whose names start with a dot. | <!-- aquarium:block example --> |
| `example.extensions` | a list separated by commas of text matching `[A-Za-z0-9_\-]+` | empty | system | – | at once | run checksum includes only files with these extensions, without the dot, for example jpg, png; empty includes every file. | <!-- aquarium:block example --> |
<!-- end generated -->

### Settings of the program

The developer sets these in `app_config.yaml`; an update replaces them.

| Key | Type | Default | Meaning | |
| --- | --- | --- | --- | --- |
| `log.file_max_bytes` | whole number, at least 1 | `10000000` | size at which a log file is rotated | |
| `log.file_count` | whole number | `5` | rotated files kept per log file | |
| `log.events_keep_days` | whole number, at least 1 | `30` | days the event table of the status page keeps an entry | |
| `log.audit_keep_days` | whole number, at least 1 | `365` | days the audit log keeps who changed what, through which way | |
| `external_paths` | folders by name | none | folders of processed data outside the program | |
| `data.folders` | folders by name with their purpose | `files`, `exports`, `originals` | the folders of `/data` besides `backups/`, created at the first start with a marker file `.aquarium` | |
| `backup.keep` | whole number, at least 2 | `5` | the newest backups the clean-up keeps after each backup | |
| `backup.exclude` | list of names | `logs`, `cache`, `tmp` | top-level folders of `/config` that are not backed up | |
| `backup.signature` | `soft`, `strict` | `soft` | how a restore treats a backup signed by another key than this installation's: `soft` restores it with a warning, `strict` needs its fingerprint confirmed (docs/backup.md) | |
| `backup.encrypt` | `true`, `false` | `false` | encrypt backups with the Docker secret `backup_password` | <!-- aquarium:block backup-encryption --> |
| `jobs.shutdown_grace` | whole number, at least 1, below 50 | `45` | seconds a job may take to end after a stop or at the shutdown; then it is killed | |
| `jobs.keep_days` | whole number, at least 1 | `90` | days an ended job stays in the job list, and an interrupted one after its last change, with its items, attempts, output and lock file; its copies of the originals for `undo job` go with it | |
| `jobs.output_keep_days` | whole number, at least 1 | `14` | days an ended job keeps the output of its process; then the job page says it is gone; it goes with the job at the latest | |
| `config.reserve_mb` | whole number, at least 1 | `100` | the megabytes a large write leaves free on `/config`, so that the databases never run out of space; a write that would eat into them stops with a message | |
| `data.reserve_mb` | whole number, at least 1 | `100` | the megabytes a large write leaves free on `/data` and on each external folder the program writes to; a write that would eat into them stops with a message | |
| `cache.files_max_mb` | whole number, at least 1 | `256` | the most megabytes the file cache in `/config/cache` holds; the clean-up removes the oldest entries first | |
| `transfer.chunk_mb` | whole number, at least 1 | `8` | the largest piece of an upload in megabytes; the web server accepts a body this large only for the pieces of an upload, every other request stays below `web.max_request_bytes` | |
| `transfer.unfinished_hours` | whole number, at least 1 | `24` | hours an upload may get no piece before the clean-up removes it with its bytes | |
| `protection.originals` | absolute path | `/data/originals` | copies of files before a job changes them, for `undo job` | |
| `tools.timeout_seconds` | whole number, at least 1 | `600` | seconds after which an external program is stopped | |
| `notifications.events` | list of log events | `unexpected_error`, `job_finished`, `backup_failed`, `backup_other_key`, `update_rolled_back`, `process_failed`, `memory_stage`, `schedule_failed`, `schedule_refused` | the events that send a notification | |
| `notifications.timeout_seconds` | whole number, at least 1 | `30` | seconds per service, and how long the program waits for them at its end | |
| `external_db.pool_size` | whole number, at least 1 | `5` | connections each process keeps open to the external database | <!-- aquarium:block external-db --> |
| `external_db.max_overflow` | whole number | `5` | connections a process may open to it on top for a moment; every process together may reach the sum of both, which the database's `max_connections` must allow (docs/operations.md) | <!-- aquarium:block external-db --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | how the first administrator account is set up: in the browser with the one-time code from the container log, only with a command in the container (docs/operations.md), or by the first visitor | |
| `web.max_request_bytes` | whole number, at least 1 | `1000000` | the largest request body the web server accepts | |

## Notifications

The program sends chosen log events to services such as ntfy, Gotify, e-mail, Telegram or Matrix through Apprise
(UI-16). Each service is one Apprise URL, for example `ntfys://ntfy.sh/<topic>` or
`mailtos://<user>:<password>@<server>`; the URLs hold tokens and passwords, so they are the Docker secret
`notification_urls`, one per line (Secrets, below). `notifications.events` chooses the events (Settings, above): by
default an unexpected error, a finished job, a failed backup, a backup signed with another key, a rolled-back update,
a process that failed too often, a change of the memory emergency mode, and a schedule that failed or was refused. A service that does not take a
notification is tried again by itself, without the others getting it twice. Without the secret no notification is sent,
and nothing else changes.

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

## Values for Compose: .env

A file `.env` beside `compose.yaml` sets where the program keeps its volumes, its address and port, its time zone and,
with an external database, where that database is (`.env.example` shows every variable with its default;
`config/build/environment.toml` explains each). It holds only values that may be seen: never a password, a token or
a key, which are secrets (below). Without `.env` the defaults apply. The tests refuse a variable that is not listed, a
value of the wrong kind, and anything that looks like a secret, also in your own `.env`.

## Secrets

Passwords, tokens and URLs with credentials never stand in a file of the program. The program reads each one from the
Docker secret `/run/secrets/<name>`, or from the file named in `<NAME>_FILE`; a plain environment variable `<NAME>` is
only a fallback, because `docker inspect` shows it.

| Secret | Used for |
| --- | --- |
| `backup_password` | the password of encrypted backups (`backup.encrypt`); a lost password means a lost backup | <!-- aquarium:block backup-encryption --> |
| `db_password` | the password of the program's own external database (docs/operations.md, External database) | <!-- aquarium:block external-db --> |
| `backup_signing_key` | the Ed25519 private key (PEM) that signs the backups; without it the program generates one at the first start in `/config/keys/backup_signing.key`; with it a new installation restores its own backups without asking for the key's fingerprint | |
| `notification_urls` | the Apprise URLs of the notification services, one per line | |
| `web_secret_key` | signs the session cookies and CSRF tokens of the web interface, at least 32 characters; without it the program generates one at the first start in `/config/web/secret_key` | |

## Format exceptions

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `frontend/.npmrc` (npm),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium/SHA256SUMS` (checksums of the rule files, `sha256sum` format), the JSON output of the
command line (`--json`) and `src/app/banner.txt`, the ASCII banner of `--version`, the shell and the page "About".
Logs are plain text in logfmt.

TinyDB files keep TinyDB's own JSON format.

A backup holds `manifest.json` and `SHA256SUMS`, so that it can be checked without the program (see `docs/backup.md`).
