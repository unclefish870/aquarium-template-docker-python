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
| `src/app/**/migrations/*.py` | the schema of the program database, Django's migrations per app | the developer | replaced; pending migrations run at the next start, after a backup | |
| `src/app/platform/reference/migrations/*.py`, `data/seed/*.csv` | the reference data, built into `reference.sqlite` | the developer | replaced | <!-- aquarium:block reference-db --> |
| `/data/program.sqlite` | the program's own data: accounts, sessions, the sign-in throttle, the second factors, jobs, events, audit log, mirrored catalog and texts, and your settings | the program, through every command, the web interface and `manage migrate` | migrated at the next start, after a backup; never replaced; part of every backup | |
| `/data/program.tinydb` | program information without a fixed structure, for example tool descriptions | the program | never touched | <!-- aquarium:block tinydb --> |
| `/storage` | the backups in `backups/`, your working data and what the program produces from it, exported settings in `exports/`; each folder carries a marker file `.aquarium` | you and the program | never touched by an update | |
| `/data/program.version`, `/data/storage.id` | the version that last ran on the data, and which `/storage` the data belongs to (docs/operations.md) | the program | written by the program | |
| `/data/web/secret_key` | the generated key of the session cookies and CSRF tokens | the program, at the first start of `serve` | never touched; in backups only with `web.backup_key`, otherwise a restore keeps the current key | |
| `/data/cache` | the file cache: results that are expensive to compute, such as the last check of each backup | the program | removed oldest first beyond `cache.files_max_mb`; never in a backup | |

Your settings are stored in the program database; change them with `set`, `edit preference`, on the settings page of
the app (administrators) or on the page "My account" (theme and language).
Only values that differ from what applies anyway are stored. A stored value that the definition no longer allows is
ignored and reported once in the log at the start, so that an older program version still finds it; a key the
definition renames keeps its value.

## Where a value comes from

Later sources win:

1. the default, in `app_config.yaml` or `settings.xml`,
2. the value stored for the program (`set`),
3. the value stored for a role, `admin` or `user` (`set --role`),
4. the value stored for an account (`set --user`, or the account itself with `edit preference`),
5. an environment variable, where one is listed below; it fixes the value for everyone,
6. a command line option, for example `--lang`, for one call.

A value of a role or an account counts only for the settings that may be stored there. `set` shows the source of every
value. A setting marked "at once" applies in every running process with the next request; the others at the next
start.

A text setting may show in the code editor (`widget="code"` with `language="json"`, `yaml`, `toml` or `markdown`):
the settings page highlights it, and the program stores JSON, YAML and TOML only when they can be read; otherwise the
parser's message marks the text. The template itself has no such setting.

## Moving settings to another installation

`export setting` writes the values in effect of every setting, for the program, every role and every account, as an
XML document to `/storage/exports` (`--scope` for one scope, `--name` for the file name, otherwise
`settings-<time>.xml`). The document follows `config/settings/settings.xsd`, the same schema in every Aquarium program,
and never holds secrets. `import setting <name>` reads such a document from `/storage/exports`, checks it against the
schema, shows what it would change and stores everything in one change; values for unknown settings, roles or
accounts, or that this program refuses, are left out and named. Both commands take a file name in that folder, not a
path.

## Settings

### Settings users change

<!-- generated: settings -->
Generated from `config/settings/settings.xml` (`scripts/generate_docs.py`); do not edit.

| Key | Values | Default | Stored for | Environment variable | Takes effect | Meaning | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ui.language` | `en`, `de` | `en` | system, role, user | – | at once | Language of messages and pages. | |
| `ui.theme` | `system`, `light`, `dark` | `system` | system, role, user | – | at once | Light, dark, or as the device is set. | |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | system | `LOG_LEVEL` | at the next start | Log level of the services and of the log files; commands use -v and -q. | |
| `log.files` | `true`, `false` | `false` | system | – | at the next start | Also write /data/logs/app.log and error.log. | |
| `web.allowed_hosts` | text matching `([A-Za-z0-9.\-]+(, *[A-Za-z0-9.\-]+)*)?` | empty | system | `WEB_ALLOWED_HOSTS` | at the next start | Host names the web interface answers to besides localhost and IP addresses, comma-separated, for example nas.local. | |
| `web.backup_key` | `true`, `false` | `false` | system | – | at the next start | Backups hold /data/web/secret_key, which signs the logins: whoever can read such a backup could forge a login. Without it a restore keeps the current key, and on a new computer everyone signs in again. | |
| `web.two_factor_admins` | `true`, `false` | `false` | system | – | at the next start | Administrators must sign in with a second factor; one without it sets it up right after signing in. | <!-- aquarium:block two-factor --> |
| `jobs.executor` | `thread`, `process` | `thread` | only the environment | `JOBS_EXECUTOR` | at the next start | Threads for files and external programs, processes for CPU-bound work; only its environment variable changes it. | <!-- aquarium:block parallel --> |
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
| `storage.folders` | folders by name with their purpose | `files`, `exports`, `originals` | the folders of `/storage` besides `backups/`, created at the first start with a marker file `.aquarium` | |
| `backup.keep.last` | whole number | `3` | the newest backups the clean-up always keeps | |
| `backup.keep.daily` | whole number | `7` | also the newest backup of each of this many recent days | |
| `backup.keep.weekly` | whole number | `4` | also the newest backup of each of this many recent weeks | |
| `backup.keep.monthly` | whole number | `6` | also the newest backup of each of this many recent months | |
| `backup.exclude` | list of names | `logs`, `dumps`, `cache`, `tmp` | top-level folders of `/data` that are not backed up | |
| `backup.encrypt` | `true`, `false` | `false` | encrypt backups with the Docker secret `backup_password` | <!-- aquarium:block backup-encryption --> |
| `jobs.shutdown_grace` | whole number, at least 1, below 50 | `45` | seconds a job may take to end after a stop or at the shutdown; then it is killed | |
| `jobs.keep_days` | whole number, at least 1 | `90` | days an ended job stays in the job list, and an interrupted one after its last change, with its items, attempts, output and lock file; with the block `data-protection` its copies of the originals go with it | |
| `jobs.output_keep_days` | whole number, at least 1 | `14` | days an ended job keeps the output of its process; then the job page says it is gone; it goes with the job at the latest | |
| `dump.keep` | whole number, at least 1 | `5` | the newest dumps in `/data/dumps` that the clean-up keeps | |
| `cache.files_max_mb` | whole number, at least 1 | `256` | the most megabytes the file cache in `/data/cache` holds; the clean-up removes the oldest entries first | |
| `protection.originals` | absolute path | `/storage/originals` | copies of files before a job changes them, for `undo job` | <!-- aquarium:block data-protection --> |
| `tools.timeout_seconds` | whole number, at least 1 | `600` | seconds after which an external program is stopped | <!-- aquarium:block tool-adapter --> |
| `notifications.events` | list of log events | `unexpected_error`, `job_finished`, `backup_failed`, `update_rolled_back`, `process_failed`, `memory_stage`, `schedule_failed`, `schedule_refused` | the events that send a notification | <!-- aquarium:block notifications --> |
| `notifications.timeout_seconds` | whole number, at least 1 | `30` | seconds per service, and how long the program waits for them at its end | <!-- aquarium:block notifications --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | how the first administrator account is set up: in the browser with the one-time code from the container log, only with a command in the container (docs/operations.md), or by the first visitor | |
| `web.max_request_bytes` | whole number, at least 1 | `1000000` | the largest request body the web server accepts | |

## External folders

A program that processes your files, for example photos on a NAS share, reads them from a folder you mount into the
container. Each such folder is listed in `external_paths` with its container path, whether the program may only read
it, and its purpose:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Commands read paths only below `/data`, `/storage` and these folders, and write only below `/storage` (not in
`backups/`, which only the backup commands write) and the folders that are not read-only.

## Secrets

Passwords, tokens and URLs with credentials never stand in a file of the program. The program reads each one from the
Docker secret `/run/secrets/<name>`, or from the file named in `<NAME>_FILE`; a plain environment variable `<NAME>` is
only a fallback, because `docker inspect` shows it.

| Secret | Used for |
| --- | --- |
| `backup_password` | the password of encrypted backups (`backup.encrypt`); a lost password means a lost backup | <!-- aquarium:block backup-encryption --> |
| `notification_urls` | the Apprise URLs of the notification services, one per line | <!-- aquarium:block notifications --> |
| `web_secret_key` | signs the session cookies and CSRF tokens of the web interface, at least 32 characters; without it the program generates one at the first start in `/data/web/secret_key` | |

## Format exceptions

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `frontend/.npmrc` (npm),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium/SHA256SUMS` (checksums of the rule files, `sha256sum` format), the JSON output of the
command line (`--json`) and `src/app/banner.txt`, the ASCII banner of `--version`, the shell and the page "About".
Logs are plain text in logfmt.
<!-- aquarium:begin block tinydb -->

TinyDB files keep TinyDB's own JSON format.
<!-- aquarium:end block tinydb -->

A backup holds `manifest.json` and `SHA256SUMS`, so that it can be checked without the program (see `docs/backup.md`).
