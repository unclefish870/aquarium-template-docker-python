# Command reference

## Overview

For everyone who works on the command line, and for agents and scripts: every command of the catalog with its arguments, options, examples, exit codes and permission level. Except the sessions, the same commands are the endpoints of the HTTP API.

Generated from the command catalog (`scripts/generate_docs.py`); do not edit.

## Command form

```text
aquarium [options] <verb> [<object>] [<arguments>] [--options]
```

## Exactly once

A command runs as two processes in the same terminal: the command line announces it to the command line's Steward, which gives it a request ID, and runs it as its child. A command that changes data stores its exit code and result together with its change. When the child is killed in the middle, it starts again with the same ID, and a change made already shows its stored result instead of running twice. It is not started again when what went out cannot be taken back: a command that read the standard input or a secret from a pipe, an export without `--json` that wrote its file to the standard output, or a call that ended its process twice. `--help`, `--version`, `health`, `serve`, and `restore` while `serve` is stopped run without the announcement. While `serve` does not run, as with `docker compose run --rm app <command>`, the command line starts a deputy for the length of the command: the command line's Steward, the Watcher and the program's other services.

## Global options

| Option | Meaning |
| --- | --- |
| `-h, --help` | show help for the program or the command |
| `--version` | show the program version, with Aquarium and Python; in a terminal below the banner |
| `-v, -vv` | more output: -v informational log events, -vv debug details (on stderr) |
| `-q` | show errors only |
| `--json` | machine-readable output in a fixed JSON schema |
| `-y, --yes` | confirm without asking |
| `-n, --dry-run` | show exactly what would happen, change nothing |
| `--lang <code>` | language of messages, for example en or de |
| `--no-color` | no colors (the environment variable NO_COLOR does the same) |

## Verbs

The verbs the commands of this program use, from the fixed verbs of the CLI and those kept for added functions; the fixed verbs no command uses yet are not listed. Every verb has one fixed meaning (CLI-04); the program's own verbs (CLI-10) name the verbs they differ from.

| Verb | Meaning |
| --- | --- |
| `set` | show and change settings |
| `export` | give data out |
| `import` | take data in from outside |
| `type` | show one object completely |
| `edit` | change fields of an object |
| `del` | delete an object |
| `health` | state for the health check |
| `status` | overview of the program's state |
| `dir` | list objects of a type |
| `shell` | start the interactive shell |
| `backup` | create a backup |
| `verify` | verify a backup |
| `restore` | restore a backup |
| `migrate` | bring a database to the revisions of this version |
| `stop` | cancel a running job |
| `cont` | continue a job |
| `retry` | retry the failed items of a job |
| `approve` | approve what waits for a decision |
| `reject` | reject what waits for a decision |
| `undo` | reverse the changes of a job |
| `check` | check objects against their rules without changing them |
| `archive` | take an object out of everyday use |
| `run` | start a defined task as a job |
| `new` | create an object |
| `ren` | rename an object |
| `hold` | hold back a schedule |
| `unhold` | let a held schedule run again |
| `serve` | start the web server |
| `mcp` | start the MCP server |
| `manage` | Django administration |

## Commands

### `set`

Show and change settings.

Without arguments, shows every setting you can change. With a key, shows that setting; with a key and a value, stores the value; with --reset, the value below applies again. Values are stored in the core database, for the program or, with --role or --user, for a role or a user. A list takes its entries separated by commas. Environment variables and --lang override stored values. Every user changes their own theme and language with --user and their own name; everything else is for administrators.

```text
aquarium set [<key>] [<value>] [--reset] [--user <text>] [--role <text>]
```

| Argument | Meaning |
| --- | --- |
| `<key>` | the setting, for example log.level |
| `<value>` | the new value |
| `--reset` | remove the stored value, so that the value below applies: the default, or the value of the program or the role |
| `--user` | the values of this user instead of the program's; a user who is no administrator names themselves |
| `--role` | the values of every user of this role: read, operate, admin or a custom role |

Examples:

```text
aquarium set
aquarium set log.level
aquarium set log.level debug
aquarium set log.level --reset
aquarium set ui.language de --role operate
aquarium set ui.theme --user anna
aquarium set ui.theme dark --user anna
aquarium set ui.theme --reset --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium set --help --json` shows the schema.

### `export setting`

Write the settings as a JSON document.

Writes the value in effect of every setting, for the program, every role and every user, as a JSON document to /data/exports, for another installation or another Aquarium variant. Values from environment variables count as well; secrets are never in it. Administrators download it in the web interface.

```text
aquarium export setting [--scope system|role|user] [--name <text>]
```

| Argument | Meaning |
| --- | --- |
| `--scope` | only the values of this scope: system, role or user |
| `--name` | the file name in /data/exports, ending in .json; without it settings-\<time\>.json |

Examples:

```text
aquarium export setting
aquarium export setting --scope user
aquarium export setting --name nas.json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export setting --help --json` shows the schema.

### `import setting`

Take over the settings of a JSON document.

Reads a document that export setting wrote, from /data/exports, and stores its values in one change; the web interface uploads one there first. Values for unknown settings, roles or users, that this program refuses, or that do not fit together with the other values of their module, are left out and named. Shows what it would do first.

```text
aquarium import setting <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the file name in /data/exports |

Examples:

```text
aquarium import setting nas.json --dry-run
aquarium import setting nas.json --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium import setting --help --json` shows the schema.

### `export preference`

Export the preferences of a user.

Writes the preferences of one user, the settings every user changes for themselves, such as their theme and language, as a JSON document. In the web interface every user exports their own and downloads it; the file is never kept and is removed once it was downloaded, or after five minutes. The CLI writes it to standard output, for example into a file with \> anna.json.

```text
aquarium export preference [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | the user; a user who is no administrator names only themselves, the terminal always names one |

Examples:

```text
aquarium export preference --user anna
aquarium export preference --user anna --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export preference --help --json` shows the schema.

### `import preference`

Take over the preferences of a JSON document.

Takes over the preferences of a document that export preference wrote, here or in another installation, for the user, whatever user the document names. In the web interface the user uploads it first; the CLI reads it from standard input with -. Only preferences are taken; other values are left out and named. Shows what it would do first.

```text
aquarium import preference <name> [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the uploaded document, or - for the standard input |
| `--user` | the user; a user who is no administrator names only themselves, the terminal always names one |

Examples:

```text
aquarium import preference - --user anna --dry-run
aquarium import preference - --user anna --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium import preference --help --json` shows the schema.

### `type layout`

Show where the tiles of the dashboards stand.

Shows the layouts of a user's dashboards: for each dashboard the place of each tile, its column and row, its width and height, and the version a change names. In the web interface the dashboards store where the user puts their tiles.

```text
aquarium type layout [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | the user; a user who is no administrator names only themselves, the terminal always names one |

Examples:

```text
aquarium type layout --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium type layout --help --json` shows the schema.

### `edit layout`

Set where the tiles of a dashboard stand.

Sets the layout of one dashboard of a user; their other dashboards stay as they are. The places are a JSON list of tiles, each with id, x, y, w and h on a grid of 12 columns. A change made on an older version is refused, so that two windows never overwrite each other unseen. The layout travels with the user's preferences (export preference).

```text
aquarium edit layout <dashboard> <places> [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<dashboard>` | the dashboard, as the web interface names it, for example workbench |
| `<places>` | the places as JSON: a list of objects with id, x, y, w and h, for example the tile jobs at column 0, row 0, 6 wide and 2 high |
| `--user` | the user; a user who is no administrator names only themselves, the terminal always names one |

Examples:

```text
aquarium edit layout workbench '[{"id": "jobs", "x": 0, "y": 0, "w": 6, "h": 2}]' --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit layout --help --json` shows the schema.

### `del layout`

Put the tiles of a dashboard in their order again.

Removes the layout of one dashboard of a user, so that its tiles stand in their order again; their other dashboards stay as they are.

```text
aquarium del layout <dashboard> [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<dashboard>` | the dashboard, as the web interface names it, for example workbench |
| `--user` | the user; a user who is no administrator names only themselves, the terminal always names one |

Examples:

```text
aquarium del layout workbench --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del layout --help --json` shows the schema.

### `health`

Check whether the program is healthy.

Checks that the config volume is writable and the settings and the program database can be read. Prints one short line and exits with 0 when healthy, 1 when not. The container health check uses this command.

```text
aquarium health
```

Examples:

```text
aquarium health
```

Exit codes: `0`, `1`, `2`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium health --help --json` shows the schema.

### `status`

Show the state of the program.

Shows version, platform, language, log files and the free space of the volumes /config and /data.

```text
aquarium status
```

Examples:

```text
aquarium status
aquarium status --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium status --help --json` shows the schema.

### `dir audit`

List the audit log.

Lists who changed what, newest first: every command that changes or deletes data, through every way, with its arguments (secret ones masked), its result, and the values it changed, before and after. Administrators only.

```text
aquarium dir audit [--command <text>] [--user <text>] [--via cli|web|api|mcp|schedule] [--access <text>] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--command` | only this command, by its words, such as "del user" |
| `--user` | only this user's |
| `--via` | only those that came this way |
| `--access` | only those that came through the access of this name |
| `--limit` | show only this many entries |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir audit
aquarium dir audit --command "del user"
aquarium dir audit --user anna --via api
aquarium dir audit --limit 20 --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir audit --help --json` shows the schema.

### `export audit`

Export the audit log as CSV.

Writes every row of dir audit, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> audits.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export audit [--command <text>] [--user <text>] [--via cli|web|api|mcp|schedule] [--access <text>]
```

| Argument | Meaning |
| --- | --- |
| `--command` | only this command, by its words, such as "del user" |
| `--user` | only this user's |
| `--via` | only those that came this way |
| `--access` | only those that came through the access of this name |

Examples:

```text
aquarium export audit
aquarium export audit --user anna --via api
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export audit --help --json` shows the schema.

### `dir metric`

List the counted metrics.

Lists the series that /metrics counts, summed over every process: requests by URL pattern, method and status, SQLite's write transactions and their lost tries, and the Core Web Vitals the browsers measured of the interface. Each with how often, the average and the largest value. Administrators only.

```text
aquarium dir metric [--name request|sqlite_commit|sqlite_retry|cache_wait|cache_refused|web_vital] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--name` | only the series of this name |
| `--limit` | show only this many series |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir metric
aquarium dir metric --name web_vital
aquarium dir metric --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir metric --help --json` shows the schema.

### `export metric`

Export the counted series of /metrics as CSV.

Writes every row of dir metric, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> metrics.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export metric [--name request|sqlite_commit|sqlite_retry|cache_wait|cache_refused|web_vital]
```

| Argument | Meaning |
| --- | --- |
| `--name` | only the series of this name |

Examples:

```text
aquarium export metric
aquarium export metric --name web_vital --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export metric --help --json` shows the schema.

### `dir event`

List the event table.

Lists what the program recorded about itself, newest first: its warnings and errors, each error with its error ID, and the events it keeps at any level, such as those of jobs. Secret values are masked before anything is stored. The table keeps an entry for log.events_keep_days days. For the roles operate and admin, and custom roles that grant it; through the CLI, the API and MCP alike.

```text
aquarium dir event [--level info|warning|error|critical] [--event <text>] [--error-id <text>] [--since <text>] [--until <text>] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--level` | only entries of this level and above |
| `--event` | only this event, by its name, such as job_finished |
| `--error-id` | only the entries of this error ID, such as E-3F9A |
| `--since` | only entries from this time on: a time such as 2026-10-29T13:00, or a span back such as 30m, 12h or 7d |
| `--until` | only entries before this time, written like --since |
| `--limit` | show only this many entries |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir event
aquarium dir event --level error --since 12h
aquarium dir event --event job_finished --since 7d --json
aquarium dir event --since 2026-10-29T13:00 --until 2026-10-29T14:00
aquarium dir event --error-id E-3F9A
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `operate`.

Output with `--json`: schema version 1; `aquarium dir event --help --json` shows the schema.

### `export event`

Export the event table as CSV.

Writes every row of dir event, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> events.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export event [--level info|warning|error|critical] [--event <text>] [--error-id <text>] [--since <text>] [--until <text>]
```

| Argument | Meaning |
| --- | --- |
| `--level` | only entries of this level and above |
| `--event` | only this event, by its name, such as job_finished |
| `--error-id` | only the entries of this error ID, such as E-3F9A |
| `--since` | only entries from this time on: a time such as 2026-10-29T13:00, or a span back such as 30m, 12h or 7d |
| `--until` | only entries before this time, written like --since |

Examples:

```text
aquarium export event
aquarium export event --level warning --since 7d
aquarium export event --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export event --help --json` shows the schema.

### `type error`

Show one error with its traceback.

Shows the error that a message or the log named by its error ID: when it happened, its event, its fields and the traceback of its exception, with secret values masked. The case of the ID does not matter. The event table keeps an error for log.events_keep_days days; an older one is unknown. For the roles operate and admin, and custom roles that grant it.

```text
aquarium type error <error-id>
```

| Argument | Meaning |
| --- | --- |
| `<error-id>` | the error ID, such as E-3F9A |

Examples:

```text
aquarium type error E-3F9A
aquarium type error e-3f9a --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Output with `--json`: schema version 1; `aquarium type error --help --json` shows the schema.

### `shell`

Start the interactive shell.

Runs the same commands as single calls, without the program name. cls clears the screen, exit ends the shell.

```text
aquarium shell
```

Examples:

```text
aquarium shell
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

### `backup`

Back up the program's data.

Creates one archive in /data/backups with everything the program owns on /config except logs, caches and temporary files: the databases as a consistent snapshot, the settings and generated keys. The archive holds manifest.json and SHA256SUMS, so that it can be checked with sha256sum -c even without the program. The archive is made whole on /config first, then copied to /data/backups and read back; while /data cannot be reached, it waits on /config and is delivered later, and of the waiting backups only the newest backup.keep stay. Afterward, older backups are removed according to backup.keep.

```text
aquarium backup
```

Examples:

```text
aquarium backup
aquarium backup --dry-run
aquarium backup --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium backup --help --json` shows the schema.

### `dir backup`

List the backups.

Lists the backups in /data/backups, newest first, with time and size. Warns when /data is on the same disk as /config.

```text
aquarium dir backup [--reverse] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--reverse` | oldest first |
| `--limit` | show only this many backups |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir backup
aquarium dir backup --limit 3 --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir backup --help --json` shows the schema.

### `export backup`

Export the backups as CSV.

Writes every row of dir backup, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> backups.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export backup [--reverse]
```

| Argument | Meaning |
| --- | --- |
| `--reverse` | oldest first |

Examples:

```text
aquarium export backup
aquarium export backup --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export backup --help --json` shows the schema.

### `verify`

Check a backup.

Reads a backup, checks the signature of SHA256SUMS and every file against SHA256SUMS and manifest.json, and names the key that signed it. Exits with 5 if anything does not match.

```text
aquarium verify <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the backup's file name in /data/backups |

Examples:

```text
aquarium verify myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium verify --help --json` shows the schema.

### `restore`

Restore a backup.

Shows what a backup contains and what it replaces, and asks. Then backs up the current state and replaces the data on /config. Refuses while jobs are running, and refuses backups from a newer program version; an older backup is migrated afterward. A changed backup is refused. A backup signed by another key than this installation's, such as one made before /config was lost, restores with a warning; with backup.signature: strict its fingerprint is confirmed first: the yes confirms it, with --yes --signed-by does, and with the Docker secret backup_signing_key only --signed-by. A backup with the external database brings it back too, in one transaction that commits only once /config is replaced; --internal-only leaves it as it is.

```text
aquarium restore [<name>] [--from <path>] [--signed-by <text>] [--internal-only]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the backup's file name in /data/backups; - reads the backup from the standard input (with --yes), for example docker exec -i \<container\> \<program\> restore - --yes \< backup.tar.gz |
| `--from` | a backup file in /data or an external folder to restore instead of one in /data/backups, such as one copied to the share by hand |
| `--signed-by` | the fingerprint of the key that signed the backup, when it is not this installation's key; status shows this installation's |
| `--internal-only` | only the data on /config; the external database stays as it is, for example when it cannot be reached |

Examples:

```text
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --yes
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --yes --signed-by 3f2a91bc…
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --yes --internal-only
aquarium restore --from /data/files/myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
aquarium restore - --yes
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium restore --help --json` shows the schema.

### `migrate external`

Migrate the external database.

Applies the revisions of this version that the program's external database lacks, after a backup; --dry-run names them. Where the database takes a failed run back as a whole, the start does this itself, unless external_db.migrate is command. Any other database always waits for this command and keeps what was done before a failure.

```text
aquarium migrate external
```

Examples:

```text
aquarium migrate external --dry-run
aquarium migrate external
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium migrate external --help --json` shows the schema.

### `dir job`

List the jobs.

Lists the jobs, newest first, with their state and how many items are done, skipped, failed and pending. An interrupted job is one whose process ended without finishing it, for example after a crash; cont job continues it.

```text
aquarium dir job [--status queued|waiting|running|interrupted|stopped|failed|finished] [--schedule <text>] [--reverse] [--limit <integer>] [--after <text>] [--ended-after <text>] [--ended-before <text>]
```

| Argument | Meaning |
| --- | --- |
| `--status` | only jobs in this state |
| `--schedule` | only the runs of this schedule |
| `--reverse` | oldest first |
| `--limit` | show only this many jobs |
| `--after` | continue after this cursor: next of the page before |
| `--ended-after` | only jobs that ended at or after this time, such as 2026-10-29T13:00 (local time without a zone) |
| `--ended-before` | only jobs that ended before this time |

Examples:

```text
aquarium dir job
aquarium dir job --status failed
aquarium dir job --status waiting
aquarium dir job --status failed --ended-after 2026-10-29T13:00 --ended-before 2026-10-29T14:00
aquarium dir job --limit 5 --json
aquarium dir job --limit 5 --after aQAAAAI0Mg
aquarium dir job --schedule backup
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir job --help --json` shows the schema.

### `export job`

Export the jobs as CSV.

Writes every row of dir job, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export job [--status queued|waiting|running|interrupted|stopped|failed|finished] [--schedule <text>] [--reverse] [--ended-after <text>] [--ended-before <text>]
```

| Argument | Meaning |
| --- | --- |
| `--status` | only jobs in this state |
| `--schedule` | only the runs of this schedule |
| `--reverse` | oldest first |
| `--ended-after` | only jobs that ended at or after this time, such as 2026-10-29T13:00 (local time without a zone) |
| `--ended-before` | only jobs that ended before this time |

Examples:

```text
aquarium export job
aquarium export job --status failed
aquarium export job --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export job --help --json` shows the schema.

### `type job`

Show one job.

Shows a job's task, state, times, item counts, the arguments it was started with and its failed items with their messages. With --output also what its process wrote, as far as it is kept. With --json, once the job ended, also the command's result. While a job waits or runs, ask again every 10 seconds at most.

```text
aquarium type job <job> [--output]
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |
| `--output` | also show what the job's process wrote |

Examples:

```text
aquarium type job 3
aquarium type job 3 --output
aquarium type job 3 --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium type job --help --json` shows the schema.

### `stop job`

Stop a running job.

Asks a running job to stop. The job finishes the items it is working on and saves its state; cont job continues it later. An interrupted job is marked as stopped.

```text
aquarium stop job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium stop job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium stop job --help --json` shows the schema.

### `cont job`

Continue a job.

Continues a stopped or interrupted job with its pending items. Items that are done stay done.

```text
aquarium cont job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium cont job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`, `130`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium cont job --help --json` shows the schema.

### `retry job`

Repeat the failed items of a job.

Sets the failed items of a job back to pending and processes them again, together with any pending items.

```text
aquarium retry job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium retry job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`, `130`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium retry job --help --json` shows the schema.

### `approve job`

Approve a job that waits.

Approves the question a job waits with and puts the job back into the queue, where its command runs again with the approval. type job shows the question and its ID. An approval counts for one run; one for another question or after its time is refused. Who may run the job's command approves their own jobs, administrators and the terminal every job, never an access from outside or an AI agent.

```text
aquarium approve job <job> --request <text> [--input <text>]
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |
| `--request` | the ID of the question, as type job shows it |
| `--input` | what the question asks to enter; it is not shown or kept, but stays in the shell history |

Examples:

```text
aquarium approve job 3 --request 9f2c41d07be8a3365c1e0b7d48fa2696
aquarium approve job 3 --request 9f2c41d07be8a3365c1e0b7d48fa2696 --input report.pdf
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium approve job --help --json` shows the schema.

### `reject job`

Reject a job that waits.

Rejects the question a job waits with: the job is stopped, and nothing of it runs. cont job asks again. The same people may reject a job who may approve it.

```text
aquarium reject job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium reject job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium reject job --help --json` shows the schema.

### `undo job`

Undo the changes of a job.

Brings back every file the job changed, from the copies kept before each change, and removes the files it created. Asks for confirmation; --dry-run shows the files first.

```text
aquarium undo job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium undo job 3 --dry-run
aquarium undo job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium undo job --help --json` shows the schema.

### `dir file`

List the files in a folder.

Lists the files and folders directly inside a folder below /data or a configured external folder. Example command of the template.

```text
aquarium dir file <path> [--sort name|date|size] [--reverse] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the folder |
| `--sort` | sort by name, date or size; date and size show the newest and largest first |
| `--reverse` | reverse the order |
| `--limit` | show only this many entries |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir file /data
aquarium dir file /data --sort size --limit 10
aquarium dir file /data --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir file --help --json` shows the schema.

### `export file`

Export the files of a folder as CSV.

Writes every row of dir file, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> files.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export file <path> [--sort name|date|size] [--reverse]
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the folder |
| `--sort` | sort by name, date or size; date and size show the newest and largest first |
| `--reverse` | reverse the order |

Examples:

```text
aquarium export file /data
aquarium export file /data --sort size --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export file --help --json` shows the schema.

### `type file`

Show one file.

Shows path, kind, size and time of the last change of a file or folder below /data or a configured external folder. Example command of the template.

```text
aquarium type file <path>
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the file or folder |

Examples:

```text
aquarium type file /config/program.version
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium type file --help --json` shows the schema.

### `check file`

Check that a file is still the original.

Reads a file below /data or a configured external folder and compares its SHA-256 with the one recorded when it came in through an upload: intact, changed, or unknown when nothing was recorded for it. Exit code 5 unless it is intact. Reads the whole file, as a job, since a large one can take longer than a request. Example command of the template, for state that fits together with /data.

```text
aquarium check file <path>
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the file |

Examples:

```text
aquarium check file /data/files/report.pdf
aquarium check file /data/files/report.pdf --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium check file --help --json` shows the schema.

### `archive file`

Move a file into the archive, once approved.

Moves a file of /data/files into /data/files/archive. The job waits until a person approves it with approve job and types the file's name. An existing file is never replaced. Example command of the template, for work a person approves first.

```text
aquarium archive file <path>
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the file |

Examples:

```text
aquarium archive file /data/files/report.pdf
aquarium archive file /data/files/a.jpg --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium archive file --help --json` shows the schema.

### `run checksum`

Write a checksum file for every file in a folder.

Writes \<file\>.sha256 next to every file below the folder, in the format of sha256sum, so that sha256sum -c can check the files later. Runs as a job: Ctrl+C or docker stop saves the progress, and cont job continues. An up-to-date checksum file is skipped; an outdated one is kept before it is replaced, so that undo job brings it back.

```text
aquarium run checksum <folder>
```

| Argument | Meaning |
| --- | --- |
| `<folder>` | the folder, below /data or a writable external folder |

Examples:

```text
aquarium run checksum /data/photos --dry-run
aquarium run checksum /data/photos --yes
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`, `130`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium run checksum --help --json` shows the schema.

### `dir exclusion`

List the exclusions of run checksum.

Lists every exclusion by name with its pattern, who made it and when. run checksum leaves out the files they match. Example command of the template, kept in the program database.

```text
aquarium dir exclusion [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many exclusions |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir exclusion
aquarium dir exclusion --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir exclusion --help --json` shows the schema.

### `export exclusion`

Export the exclusions as CSV.

Writes every row of dir exclusion, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> exclusions.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export exclusion
```

Examples:

```text
aquarium export exclusion
aquarium export exclusion --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export exclusion --help --json` shows the schema.

### `new exclusion`

Leave files out of run checksum.

Makes an exclusion: run checksum leaves out every file the pattern matches. A pattern without / matches the file name in every folder, such as \*.raw; one with / matches the path below the folder of the run, where \*\* stands for any number of folders, such as cache/\*\* or \*\*/.thumbnails/\*\*. Upper and lower case differ. Example command of the template, kept in the program database.

```text
aquarium new exclusion <name> <pattern>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the exclusion's name: lower-case letters, digits, - and _ |
| `<pattern>` | the glob pattern of the files to leave out |

Examples:

```text
aquarium new exclusion raw "*.raw"
aquarium new exclusion thumbnails "**/.thumbnails/**"
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new exclusion --help --json` shows the schema.

### `del exclusion`

Delete an exclusion.

Deletes an exclusion; run checksum takes the files it matched again. Asks first; --dry-run shows what would happen.

```text
aquarium del exclusion <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the exclusion |

Examples:

```text
aquarium del exclusion raw --dry-run
aquarium del exclusion raw --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del exclusion --help --json` shows the schema.

### `dir checksum-run`

List the kept runs of run checksum.

Lists the runs of run checksum that the external database keeps, newest first: folder, files, checksum files written, failures, who started it and when. Without an external database run checksum keeps none. Example command of the template.

```text
aquarium dir checksum-run [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many runs |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir checksum-run
aquarium dir checksum-run --limit 10 --json
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir checksum-run --help --json` shows the schema.

### `export checksum-run`

Export the kept checksum runs as CSV.

Writes every row of dir checksum-run, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> checksum-runs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export checksum-run
```

Examples:

```text
aquarium export checksum-run
aquarium export checksum-run --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export checksum-run --help --json` shows the schema.

### `dir user`

List the users.

Lists every user with their role and their last sign-in, and marks users with a second factor.

```text
aquarium dir user [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many users |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir user
aquarium dir user --limit 20 --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir user --help --json` shows the schema.

### `export user`

Export the users as CSV.

Writes every row of dir user, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> users.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export user
```

Examples:

```text
aquarium export user
aquarium export user --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export user --help --json` shows the schema.

### `new user`

Create a user.

Creates a user who signs in to the web interface, with their one role: operate unless --role names another. The password is asked twice without echo, or read from one line of standard input; it must pass the password rules. In the web interface you confirm your own password first.

```text
aquarium new user <name> [--role <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the name the user signs in with: letters, digits and @ . + - _ |
| `(password)` | the user's password, asked, never on the command line |
| `--role` | the user's role: read, operate, admin or a custom role (dir role) |

Examples:

```text
aquarium new user anna
aquarium new user ben --role admin
aquarium new user cleo --role auditor
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new user --help --json` shows the schema.

### `edit password`

Change a password.

Sets a new password. In the web interface every user changes their own after confirming the current one; administrators and the terminal name another user. Every other session of the user is signed out.

```text
aquarium edit password [<user>]
```

| Argument | Meaning |
| --- | --- |
| `<user>` | the user; in the web interface without it, yourself |
| `(password)` | the new password, asked, never on the command line |

Examples:

```text
aquarium edit password anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit password --help --json` shows the schema.

### `del user`

Delete a user.

Deletes a user and signs them out everywhere. The last administrator is never deleted. Asks first; --dry-run shows what would happen.

```text
aquarium del user <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the user |

Examples:

```text
aquarium del user anna --dry-run
aquarium del user anna --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del user --help --json` shows the schema.

### `edit user`

Give a user another role.

Gives a user another role; they run what the new role grants from their next request on, their sessions stay. Only administrators and the terminal do it, never for themselves, and the last administrator keeps admin. In the web interface you confirm your own password first.

```text
aquarium edit user <name> --role <text>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the user |
| `--role` | the new role: read, operate, admin or a custom role |

Examples:

```text
aquarium edit user anna --role read
aquarium edit user ben --role auditor --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit user --help --json` shows the schema.

### `dir role`

List the roles.

Lists the fixed roles read, operate and admin, then the custom roles by name, each with the number of its users and of the commands a custom role grants.

```text
aquarium dir role [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many roles |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir role
aquarium dir role --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir role --help --json` shows the schema.

### `export role`

Export the roles as CSV.

Writes every row of dir role, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> roles.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export role
```

Examples:

```text
aquarium export role
aquarium export role --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export role --help --json` shows the schema.

### `type role`

Show a role.

Shows a role with every command it grants and the number of its users. A fixed role grants the commands of its level: read those of level read, operate also those of level operate, admin every command.

```text
aquarium type role <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the role |

Examples:

```text
aquarium type role operate
aquarium type role auditor --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium type role --help --json` shows the schema.

### `new role`

Create a custom role.

Creates a custom role, empty, or granting what the role of --like grants, plus the commands of --allow. A custom role may grant commands of any level, never the management of users and roles, a restore or an import of settings; every user still changes their own password and preferences. In the web interface you confirm your own password first.

```text
aquarium new role <name> [--like <text>] [--allow <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the role's name: a lowercase letter, then lowercase letters, digits and -, at most 40 |
| `--like` | a role whose commands it starts with |
| `--allow` | commands it grants, separated by commas, each as typed (dir job) or by its key (dir_job) |

Examples:

```text
aquarium new role auditor --like read --allow 'dir audit,dir metric'
aquarium new role backups --allow 'dir backup,export backup'
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new role --help --json` shows the schema.

### `edit role`

Change what a custom role grants.

Adds the commands of --allow to a custom role and removes those of --deny, each a list separated by commas. Its users run what it grants from their next request on. The fixed roles never change. In the web interface you confirm your own password first.

```text
aquarium edit role <name> [--allow <text>] [--deny <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the custom role |
| `--allow` | commands to grant, separated by commas |
| `--deny` | commands to take, separated by commas |

Examples:

```text
aquarium edit role auditor --allow 'export audit'
aquarium edit role auditor --deny 'dir metric'
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit role --help --json` shows the schema.

### `ren role`

Rename a custom role.

Gives a custom role a new name; its users and its accesses from outside keep it. The fixed roles keep theirs. In the web interface you confirm your own password first.

```text
aquarium ren role <name> <new-name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the custom role |
| `<new-name>` | its new name |

Examples:

```text
aquarium ren role auditor reviewer
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium ren role --help --json` shows the schema.

### `del role`

Delete a custom role.

Deletes a custom role that no user and no access from outside has; give its users another role first (edit user) and revoke its accesses (del access). Asks first; --dry-run shows what would happen. In the web interface you confirm your own password first.

```text
aquarium del role <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the custom role |

Examples:

```text
aquarium del role auditor --dry-run
aquarium del role auditor --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del role --help --json` shows the schema.

### `new two-factor`

Set up two-factor sign-in.

Creates a secret for yourself and shows it as a QR code for an authenticator app. It is switched on only by edit two-factor with the first code. Only in the web interface, which knows who you are.

```text
aquarium new two-factor
```

Examples:

```text
aquarium new two-factor
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new two-factor --help --json` shows the schema.

### `edit two-factor`

Switch two-factor sign-in on.

Checks the first code of the authenticator app and switches the second factor on. Shows ten recovery codes once; each signs in once if the device is lost.

```text
aquarium edit two-factor --code <text>
```

| Argument | Meaning |
| --- | --- |
| `--code` | the six digits the authenticator app shows |

Examples:

```text
aquarium edit two-factor --code 123456
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit two-factor --help --json` shows the schema.

### `del two-factor`

Switch two-factor sign-in off.

Forgets the secret and the recovery codes; the user signs in with their password again. Administrators and the terminal do this for another user whose device is lost.

```text
aquarium del two-factor [<user>]
```

| Argument | Meaning |
| --- | --- |
| `<user>` | the user; in the web interface without it, yourself |

Examples:

```text
aquarium del two-factor anna --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del two-factor --help --json` shows the schema.

### `dir access`

List the accesses from outside.

Lists your accesses from outside, personal access tokens and OAuth clients, each with its kind, role, creation, last use and expiry, never the token; an expired one stays listed until it is revoked. Administrators and the terminal see those of every user, or of one with --user. Also names the roles a new access of yours may have. Never through an access from outside or MCP.

```text
aquarium dir access [--user <text>] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | only the accesses of this user; others than your own only for administrators |
| `--limit` | show only this many accesses |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir access
aquarium dir access --user anna --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir access --help --json` shows the schema.

### `export access`

Export the accesses as CSV.

Writes every row of dir access, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark; never a token or secret. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> accesses.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export access [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | only the accesses of this user; others than your own only for administrators |

Examples:

```text
aquarium export access
aquarium export access --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export access --help --json` shows the schema.

### `new access`

Create an access from outside.

Creates an access for another program: a personal access token for scripts, curl or a home automation, or an OAuth client with client credentials for a service such as n8n, which gets its tokens from /o/token/. Its role is read, operate or a custom role within your own, never admin; whatever its role, users, roles, accesses, passwords and two-factor sign-in stay closed from outside. The token, or the client ID and secret, are shown once, now, and never again. It expires after 90 days unless --days or --never says otherwise. Every user creates their own; only the terminal names another user with --user. In the web interface you confirm your own password first.

```text
aquarium new access <name> [--kind token|client] --role <text> [--days <integer>] [--never] [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the access's name, unique per user: a lowercase letter, then lowercase letters, digits and -, at most 40 |
| `--kind` | token for a personal access token, client for an OAuth client |
| `--role` | its role: read, operate or a custom role within your own |
| `--days` | days until it expires, 1 to 3650; 90 without it |
| `--never` | it never expires |
| `--user` | the user it is for; only in the terminal, which has no user of its own |

Examples:

```text
aquarium new access backup-script --role read
aquarium new access n8n --kind client --role operate --days 365
aquarium new access home --role read --never --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new access --help --json` shows the schema.

### `del access`

Revoke an access from outside.

Revokes an access: its token stops working at once, a client gets no new token and its tokens stop as well. Administrators and the terminal revoke another user's access with --user. Asks first; --dry-run shows what would happen. In the web interface you confirm your own password first.

```text
aquarium del access <name> [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the access |
| `--user` | the user it belongs to; without it, yourself |

Examples:

```text
aquarium del access n8n --dry-run
aquarium del access n8n --user anna --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del access --help --json` shows the schema.

### `dir user-secret`

List what you stored to sign in elsewhere.

Lists what you may store to sign in at other services (vault.needs in app_config.yaml), each with whether it is stored, its login name and when it was stored last, never the secret; an entry the program no longer asks for stays listed until you remove it. Every user sees only their own, administrators too; the terminal is no user and names one with --user. Never through an access from outside or MCP.

```text
aquarium dir user-secret [--user <text>] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | the user whose entries to list, only for the terminal |
| `--limit` | show only this many entries |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir user-secret --user anna
aquarium dir user-secret --user anna --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir user-secret --help --json` shows the schema.

### `export user-secret`

Export the list of your access data as CSV.

Writes every row of dir user-secret, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark; never a token or secret. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> user-secrets.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export user-secret [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `--user` | the user whose entries to list, only for the terminal |

Examples:

```text
aquarium export user-secret --user anna
aquarium export user-secret --user anna --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export user-secret --help --json` shows the schema.

### `edit user-secret`

Store or replace your access data for a service.

Stores the password, token or key with which the program signs in at another service for you, and the login name if one goes with it; an entry that is there is replaced. The CLI asks for the secret without echo, or reads one line from standard input; it is kept encrypted with a key derived from the program's secret key, never shown again, and used only by functions that run for you. After a restore on another computer without web.backup_key it cannot be decrypted, and you store it again. In the web interface you confirm your own password first. The terminal is no user and names one with --user. Never through an access from outside or MCP.

```text
aquarium edit user-secret <name> [--login <text>] [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | which entry, as dir user-secret lists it |
| `--login` | the login name at the service; without it the stored one stays |
| `(secret)` | the password, token or key, asked, never on the command line |
| `--user` | the user it is for, only for the terminal |

Examples:

```text
aquarium edit user-secret webmail --login anna@example.org --user anna
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit user-secret --help --json` shows the schema.

### `del user-secret`

Remove your access data for a service.

Forgets the login name and the secret; functions that sign in at this service for you stop working until you store them again. It changes nothing at the service itself. In the web interface you confirm your own password first. The terminal is no user and names one with --user. Never through an access from outside or MCP.

```text
aquarium del user-secret <name> [--user <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | which entry, as dir user-secret lists it |
| `--user` | the user whose entry to remove, only for the terminal |

Examples:

```text
aquarium del user-secret webmail --user anna --dry-run
aquarium del user-secret webmail --user anna --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `read`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del user-secret --help --json` shows the schema.

### `dir connection`

List the services the program calls.

Lists every service the program calls (connections.needs in app_config.yaml) and every named connection created for a multiple need, each with how far it is set up: its address, how a call signs in, where its secret comes from (the Docker secret connection_\<name\>, the app, or missing) and whether calls travel without TLS; never the secret. Administrators only, never from outside or through MCP.

```text
aquarium dir connection [--need <text>] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--need` | show only the connections of this need |
| `--limit` | show only this many connections |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir connection
aquarium dir connection --need weather
aquarium dir connection --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir connection --help --json` shows the schema.

### `export connection`

Export the connections as CSV.

Writes every row of dir connection as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark; never a secret. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> connections.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export connection [--need <text>]
```

| Argument | Meaning |
| --- | --- |
| `--need` | show only the connections of this need |

Examples:

```text
aquarium export connection
aquarium export connection --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export connection --help --json` shows the schema.

### `type connection`

Show a connection and ask its service now.

Shows one connection with its values, and asks its service once now, at the path its need names, whether it answers; a connection that is not set up or lacks its secret is not asked. The status page and /metrics ask the same at most every half minute. Administrators only, never from outside or through MCP.

```text
aquarium type connection <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the connection's name, as dir connection lists it |

Examples:

```text
aquarium type connection home_assistant
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium type connection --help --json` shows the schema.

### `new connection`

Create a named connection for a multiple need.

Creates a new named connection for a need marked multiple in connections.needs. The name is unique across all connections and also names its optional Docker secret connection_\<name\>. Only the ways to sign in that the need offers are allowed; every call goes only to the host of this address, follows no redirect to another host and never reaches the container itself or a cloud's metadata. In the web interface you confirm your own password first. Administrators only, never from outside or through MCP.

```text
aquarium new connection <name> --need <text> --url <text> [--auth none|bearer|header|basic|password|key] [--header <text>] [--timeout <integer>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | a unique name for this connection: lowercase letters, digits and _, starting with a letter, at most 40 |
| `--need` | the multiple need in connections.needs this connection belongs to |
| `--url` | the base address, for example https://api.station.example/; without a user, password, query or fragment |
| `--auth` | how a call signs in: none, bearer, header or basic |
| `--header` | the header of --auth header, for example X-Api-Key |
| `--timeout` | seconds a call may wait for its answer, 1 to 600; 30 without it |

Examples:

```text
aquarium new connection station_a --need weather --url https://station-a.example/ --auth bearer
aquarium new connection station_b --need weather --url https://feed.station-b.example/ --auth none
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new connection --help --json` shows the schema.

### `edit connection`

Set where a service is and how a call signs in.

Sets the address of a service the program calls and how its calls sign in: none, bearer (Authorization: Bearer), header (a header of its own, such as X-Api-Key) or basic (user:password); only the ways its need offers. What is not given stays; a single need that is not set up yet needs --url. Every call goes only to the host of this address, follows no redirect to another host and never reaches the container itself or a cloud's metadata; addresses in the home network are allowed. An address with http:// works, and the program warns that calls and their secret travel readable on the network. Changing the way to sign in, or the scheme, host or port of the address, forgets a secret set in the app; a Docker secret goes to whatever address the connection has. A file server the file gateway reaches over SFTP has an address sftp://user@host/folder, signs in with password or key (a private key only as the Docker secret) and trusts only the host key given with --host-key; a host key stays only with the same server. In the web interface you confirm your own password first. Administrators only, never from outside or through MCP.

```text
aquarium edit connection <name> [--url <text>] [--auth none|bearer|header|basic|password|key] [--header <text>] [--timeout <integer>] [--host-key <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the connection's name, as dir connection lists it |
| `--url` | the base address, for example https://paperless.lan/api/; without a user, password, query or fragment; for SFTP sftp://user@host/folder from the server's root, or sftp://user@host for the user's home |
| `--auth` | how a call signs in: none, bearer, header or basic; for SFTP password or key |
| `--header` | the header of --auth header, for example X-Api-Key |
| `--timeout` | seconds a call may wait for its answer, 1 to 600; 30 without it |
| `--host-key` | the SFTP server's public host key in one line, as ssh-keyscan shows it, for example "ssh-ed25519 AAAA…" |

Examples:

```text
aquarium edit connection home_assistant --url http://192.168.1.20:8123/api/ --auth bearer
aquarium edit connection docs --url https://docs.lan/api/ --auth header --header X-Api-Key
aquarium edit connection home_assistant --timeout 60
aquarium edit connection scans --url sftp://aquarium@nas.lan/scans --auth key
aquarium edit connection scans --host-key "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA…"
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit connection --help --json` shows the schema.

### `edit connection-secret`

Set the secret of a connection.

Sets the token, key or user:password a connection signs in with. The CLI asks for it without echo, or reads one line from standard input; it is kept encrypted with a key derived from the program's secret key and never shown again. The Docker secret connection_\<name\> wins over it. After a restore on another computer without web.backup_key it cannot be decrypted, and you set it again. In the web interface you confirm your own password first. Administrators only, never from outside or through MCP.

```text
aquarium edit connection-secret <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the connection's name, as dir connection lists it |
| `(secret)` | the secret, asked, never on the command line |

Examples:

```text
aquarium edit connection-secret home_assistant
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit connection-secret --help --json` shows the schema.

### `del connection`

Forget where a service is and its secret.

Forgets the address, the way to sign in and a secret set in the app of one connection; the Docker secret stays. A single need stays and shows as not set up; a named connection of a multiple need is deleted. In the web interface you confirm your own password first. Administrators only, never from outside or through MCP.

```text
aquarium del connection <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the connection's name, as dir connection lists it |

Examples:

```text
aquarium del connection home_assistant --dry-run
aquarium del connection home_assistant --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del connection --help --json` shows the schema.

### `dir webhook`

List the webhooks.

Lists the webhooks, each with its address, its events, its waiting and failed deliveries and when the last one arrived; never the secret. Also names the events a webhook may get (connections.webhook_events). Administrators only, never from outside or through MCP.

```text
aquarium dir webhook [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many webhooks |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir webhook
aquarium dir webhook --json
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir webhook --help --json` shows the schema.

### `export webhook`

Export the webhooks as CSV.

Writes every row of dir webhook as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark; never a secret. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> webhooks.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export webhook
```

Examples:

```text
aquarium export webhook
aquarium export webhook --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export webhook --help --json` shows the schema.

### `type webhook`

Show a webhook and its newest deliveries.

Shows one webhook and its newest deliveries, each with its event, state, tries, the last HTTP status and its next try; never the body or the answer. Administrators only, never from outside or through MCP.

```text
aquarium type webhook <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the webhook's name |

Examples:

```text
aquarium type webhook n8n
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium type webhook --help --json` shows the schema.

### `new webhook`

Create a webhook.

Creates a webhook: the program posts the chosen events as JSON to the address, signed after Standard Webhooks (headers webhook-id, webhook-timestamp, webhook-signature), so that the receiver can check them and drop a second delivery. Its secret is shown once, now, and never again. A delivery that fails is tried again after 5 seconds, 5 and 30 minutes, 2, 5 and 10 hours, then it counts as failed. A webhook opens no door into the program. In the web interface you confirm your own password first. Administrators only, never from outside or through MCP.

```text
aquarium new webhook <name> --url <text> --events <text>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the webhook's name: a lowercase letter or digit, then lowercase letters, digits, _ and -, at most 40 |
| `--url` | the address the deliveries are posted to; without a user, password, query or fragment |
| `--events` | the events it gets, separated by commas, from those dir webhook offers |

Examples:

```text
aquarium new webhook n8n --url https://n8n.lan/webhook/x --events job_finished,backup_failed
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new webhook --help --json` shows the schema.

### `del webhook`

Delete a webhook.

Deletes a webhook with its deliveries; deliveries still waiting are not sent. Administrators only, never from outside or through MCP.

```text
aquarium del webhook <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the webhook's name |

Examples:

```text
aquarium del webhook n8n --dry-run
aquarium del webhook n8n --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del webhook --help --json` shows the schema.

### `run webhook`

Send a test event to a webhook.

Sends the event webhook_test to the webhook once now and says whether it arrived; if not, it is tried again like any other delivery. type webhook shows how it went. Administrators only, never from outside or through MCP.

```text
aquarium run webhook <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the webhook's name |

Examples:

```text
aquarium run webhook n8n
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium run webhook --help --json` shows the schema.

### `dir schedule`

List the schedules.

Lists every schedule by name with its time, its command line, when it runs next and its last run. dir job --schedule \<name\> shows all its runs.

```text
aquarium dir schedule [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--limit` | show only this many schedules |
| `--after` | continue after this cursor: next of the page before |

Examples:

```text
aquarium dir schedule
aquarium dir schedule --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir schedule --help --json` shows the schema.

### `export schedule`

Export the schedules as CSV.

Writes every row of dir schedule, with the same filters, as a CSV file: with commas, or with semicolons in a language that writes a decimal comma, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> schedules.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export schedule
```

Examples:

```text
aquarium export schedule
aquarium export schedule --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium export schedule --help --json` shows the schema.

### `new schedule`

Run a command at set times.

Makes a schedule: the command runs as a job at the times given as a cron string in local time (TZ), or as @hourly, @daily, @weekly, @monthly, every 15m or every 6h. The command line is one the CLI takes, without the program's options; only commands that can be scheduled. A user schedules what they may run themselves. A command that deletes data shows its dry run and asks first. It runs from its next time on; hold schedule holds it back. A schedule never overlaps itself; times missed while the program was down run once.

```text
aquarium new schedule <name> <when> --command <text>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule's name: lower-case letters, digits, - and _ |
| `<when>` | when it runs: a cron string such as "30 2 \* \* \*", or @daily, every 15m and the like |
| `--command` | the command line it runs, for example "run checksum /data/photos" |

Examples:

```text
aquarium new schedule nightly @daily --command backup
aquarium new schedule photos "30 2 * * *" --command "run checksum /data/photos"
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new schedule --help --json` shows the schema.

### `edit schedule`

Change a schedule.

Changes the time or the command line of a schedule; hold schedule and unhold schedule decide whether it runs. A user changes their own schedules, an administrator every one. A new command that deletes data shows its dry run and asks first. Through the API it needs the version read, as If-Match.

```text
aquarium edit schedule <name> [--when <text>] [--command <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |
| `--when` | the new time |
| `--command` | the new command line |

Examples:

```text
aquarium edit schedule backup --when "0 4 * * *"
aquarium edit schedule nightly --command "backup"
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit schedule --help --json` shows the schema.

### `hold schedule`

Hold a schedule back.

Holds a schedule back: it keeps its time and command line, but runs at none of its times until unhold schedule lets it run again; run schedule still runs it once. A user holds their own schedules, an administrator every one. Through the API it needs the version read, as If-Match.

```text
aquarium hold schedule <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |

Examples:

```text
aquarium hold schedule nightly
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium hold schedule --help --json` shows the schema.

### `unhold schedule`

Let a held schedule run again.

Lets a held schedule run again, from its next time after now on; the times it missed while held are not made up. A user unholds their own schedules, an administrator every one. Through the API it needs the version read, as If-Match.

```text
aquarium unhold schedule <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |

Examples:

```text
aquarium unhold schedule backup
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium unhold schedule --help --json` shows the schema.

### `del schedule`

Delete a schedule.

Deletes a schedule; the jobs of its runs stay. Asks first; --dry-run shows what would happen.

```text
aquarium del schedule <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |

Examples:

```text
aquarium del schedule nightly --dry-run
aquarium del schedule nightly --yes
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium del schedule --help --json` shows the schema.

### `run schedule`

Run a schedule now.

Queues one run of the schedule's command now, for the user who asks; its times stay as they are.

```text
aquarium run schedule <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |

Examples:

```text
aquarium run schedule backup
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium run schedule --help --json` shows the schema.

### `serve`

Start the web interface.

Serves the web interface on port 8080 until the container stops (docker stop) or Ctrl+C. Pages need a login; /health and /llms.txt do not. Logs at log.level.

```text
aquarium serve
```

Examples:

```text
aquarium serve
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

### `mcp`

Start the MCP server for an AI agent.

Serves the program's commands as MCP tools over standard input and output, for one AI client on this computer, which starts it with docker exec -i. No sign-in: the profile sets the most the agent may do. read lists and shows, operate also runs jobs and backups, admin everything. Passwords, two-factor sign-in and accesses are never tools.

```text
aquarium mcp [--profile read|operate|admin]
```

| Argument | Meaning |
| --- | --- |
| `--profile` | what the agent may run: read, operate or admin |

Examples:

```text
aquarium mcp
aquarium mcp --profile operate
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

### `manage`

Run a Django administration command.

Runs one of Django's maintenance commands: migrate, showmigrations, check or clearsessions. They work on the core database; with --database program, migrate and showmigrations work on the program database. Everything after manage goes to Django unchanged. Every other Django command is refused; users are managed with new user, edit password and del user.

```text
aquarium manage [<arguments> ...]
```

| Argument | Meaning |
| --- | --- |
| `<arguments> ...` | the Django command and its arguments |

Examples:

```text
aquarium manage check
aquarium manage showmigrations
aquarium manage clearsessions
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | success |
| `1` | unexpected error; for health: unhealthy |
| `2` | wrong invocation, or a confirmation was needed without a terminal and without --yes |
| `3` | configuration or settings error |
| `4` | error of an external tool or another system boundary, for example the file system |
| `5` | invalid input data |
| `6` | data from a newer program version |
| `7` | the operation cannot run now |
| `130` | aborted by the user |

## Errors with `--json`

A failed command also writes its error to stdout; `error_id` is `null` for a rejected input. `--help --json` gives the schema as `error_output_schema`.

```json
{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A", "argument": null}}
```

## See also

- [api.md](api.md): the same commands as HTTP endpoints.
- [mcp.md](mcp.md): the same commands as MCP tools for AI agents.
- [operations.md](operations.md): the log events and error IDs behind an exit code.
- [configuration.md](configuration.md): the settings that `set` changes.
- [README.md](README.md): every document with one sentence.
