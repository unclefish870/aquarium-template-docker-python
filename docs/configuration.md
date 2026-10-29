# Configuration

Which files configure the program, which settings you can change and where a value comes from.

## Files

The format of a file tells who owns it and whether an update replaces it.

| File | Content | Changed by | On update |
| --- | --- | --- | --- |
| `config/backend/app_config.yaml` | every setting with its default; the keys users may change | the developer | replaced |
| `config/backend/logging.yaml` | log format and handlers | the developer | replaced |
| `config/frontend/i18n/<language>.json` | every text users see | the developer, translators | replaced |
| `config/frontend/ui.json` | the look of the web interface: colors (light and dark), spacing, radius, shadow, durations, blur and fonts as design tokens, built into the stylesheet (a change needs `scripts/vue.py build` or a new image) and checked at start; the dev container shows all of them on `/styleguide` | the developer | replaced | |
| `config/settings/user_settings.default.xml` | template of the user settings | the developer | replaced |
| `/data/settings/user_settings.xml` | your settings | the program, through `set` | never touched |
| `pyproject.toml`, `config/build/*.toml` | name, version, build | the developer | replaced |
| `data/migrations/program/*.sql` | the schema of the program database, step by step | the developer | replaced; pending steps run at the next start, after a backup | |
| `data/migrations/reference/*.sql`, `data/seed/*.csv` | the reference data, built into `reference.sqlite` | the developer | replaced | <!-- aquarium:block reference-db --> |
| `/data/program.sqlite` | the program's own data: jobs, events, audit log, mirrored catalog and texts | the program | migrated, never replaced | |
| `/data/program.tinydb` | program information without a fixed structure, for example tool descriptions | the program | never touched | <!-- aquarium:block tinydb --> |
| `/storage` | your working data and what the program produces from it | you and the program | never touched by an update | |
| `/data/web/secret_key` | the generated key of the session cookies and CSRF tokens | the program, at the first start of `serve` | never touched; in backups only with `web.backup_key`, otherwise a restore keeps the current key | |
| `/data/web.sqlite` | Django's database: accounts, sessions, the sign-in throttle, the second factors | the program, through the web interface, the account commands and `manage migrate` | migrated at the next start of `serve` or `manage`, after a backup; never replaced; part of every backup | |

The program manages `user_settings.xml`; change settings with `set`, not by hand. Comments in the file are not kept.
A file that cannot be read is kept as `user_settings.xml.damaged-<time>` and replaced by the template; an older file is
migrated after a copy is kept.

## Where a value comes from

Later sources win:

1. the default in `app_config.yaml`,
2. your value stored with `set`,
3. an environment variable, where one is listed below,
4. a command line option, for example `--lang`.

`set` shows the source of every value. Changes take effect with the next call; a running service reads them at its
next start.

## Settings

| Key | Type | Default | Changeable with `set` | Environment variable | Meaning |
| --- | --- | --- | --- | --- | --- |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | yes | `LOG_LEVEL` | log level of services and log files |
| `log.files` | `true`, `false` | `false` | yes | – | also write `/data/logs/app.log` and `error.log` |
| `log.file_max_bytes` | whole number, at least 1 | `10000000` | no | – | size at which a log file is rotated |
| `log.file_count` | whole number | `5` | no | – | rotated files kept per log file |
| `log.events_keep_days` | whole number, at least 1 | `30` | no | – | days the event table of the status page keeps an entry |
| `log.audit_keep_days` | whole number, at least 1 | `365` | no | – | days the audit log keeps who changed what, through which way |
| `ui.language` | `en`, `de` | `en` | yes | – | language of messages; `--lang` overrides it for one call |
| `external_paths` | folders by name | none | no | – | folders of processed data outside the program |
| `backup.keep.last` | whole number | `3` | no | – | the newest backups the clean-up always keeps | |
| `backup.keep.daily` | whole number | `7` | no | – | also the newest backup of each of this many recent days | |
| `backup.keep.weekly` | whole number | `4` | no | – | also the newest backup of each of this many recent weeks | |
| `backup.keep.monthly` | whole number | `6` | no | – | also the newest backup of each of this many recent months | |
| `backup.exclude` | list of names | `logs`, `dumps`, `cache`, `tmp` | no | – | top-level folders of `/data` that are not backed up | |
| `backup.encrypt` | `true`, `false` | `false` | no | – | encrypt backups with the Docker secret `backup_password` | <!-- aquarium:block backup-encryption --> |
| `jobs.shutdown_grace` | whole number, at least 1, below 50 | `45` | no | – | seconds a job may take to end after a stop or at the shutdown; then it is killed | |
| `jobs.keep_days` | whole number, at least 1 | `90` | no | – | days an ended job stays in the job list, with its items, attempts and lock file; with the block `data-protection` its copies of the originals go with it | |
| `dump.keep` | whole number, at least 1 | `5` | no | – | the newest dumps in `/data/dumps` that the clean-up keeps | |
| `jobs.executor` | `thread`, `process` | `thread` | no | `JOBS_EXECUTOR` | threads for files and external programs, processes for CPU-bound work | <!-- aquarium:block parallel --> |
| `protection.originals` | absolute path | `/backups/originals` | no | – | copies of files before a job changes them, for `undo job` | <!-- aquarium:block data-protection --> |
| `tools.timeout_seconds` | whole number, at least 1 | `600` | no | – | seconds after which an external program is stopped | <!-- aquarium:block tool-adapter --> |
| `notifications.events` | list of log events | `unexpected_error`, `job_finished`, `backup_failed`, `process_failed`, `memory_stage`, `schedule_failed`, `schedule_refused` | no | – | the events that send a notification | <!-- aquarium:block notifications --> |
| `notifications.timeout_seconds` | whole number, at least 1 | `30` | no | – | seconds per service, and how long the program waits for them at its end | <!-- aquarium:block notifications --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | no | – | how the first administrator account is set up: in the browser with the one-time code from the container log, only with a command in the container (docs/operations.md), or by the first visitor | |
| `web.allowed_hosts` | host names, comma-separated | empty | yes | `WEB_ALLOWED_HOSTS` | host names the web interface answers to besides `localhost` and IP addresses, for example `nas.local` | |
| `web.backup_key` | `true`, `false` | `false` | yes | – | backups hold `/data/web/secret_key`, which signs the logins: whoever can read such a backup could forge a login; without it a restore keeps the current key, and on a new computer everyone signs in again | |
| `web.max_request_bytes` | whole number, at least 1 | `1000000` | no | – | the largest request body the web server accepts | |
| `web.two_factor_admins` | `true`, `false` | `false` | yes | – | administrators must sign in with a second factor; an administrator without one sets it up right after signing in | <!-- aquarium:block two-factor --> |

## External folders

A program that processes your files, for example photos on a NAS share, reads them from a folder you mount into the
container. Each such folder is listed in `external_paths` with its container path, whether the program may only read
it, and its purpose:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Commands accept paths only below `/data`, `/backups` and these folders.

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

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `requirements*.txt` (pip),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium/SHA256SUMS` (checksums of the rule files, `sha256sum` format) and the JSON output of the
command line (`--json`). Logs are plain text in logfmt.
<!-- aquarium:begin block tinydb -->

TinyDB files keep TinyDB's own JSON format.
<!-- aquarium:end block tinydb -->

A backup holds `manifest.json` and `SHA256SUMS`, so that it can be checked without the program (see `docs/backup.md`).
