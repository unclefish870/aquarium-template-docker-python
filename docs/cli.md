# Command reference

Generated from the command catalog (`scripts/generate_docs.py`); do not edit.

## Command form

```text
aquarium [options] <verb> [<object>] [<arguments>] [--options]
```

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

Every verb has one fixed meaning (CLI-04); new verbs are added here.

| Verb | Meaning |
| --- | --- |
| `set` | show and change settings |
| `export` | give data out |
| `import` | take data in from outside |
| `health` | state for the health check |
| `status` | overview of the program's state |
| `dir` | list objects of a type |
| `shell` | start the interactive shell |
| `backup` | create a backup |
| `verify` | verify a backup |
| `restore` | restore a backup |
| `migrate` | bring a database to the revisions of this version |
| `type` | show one object completely |
| `stop` | cancel a running job |
| `resume` | continue a job |
| `retry` | retry the failed items of a job |
| `undo` | reverse the changes of a job |
| `run` | start a defined task as a job |
| `new` | create an object |
| `del` | delete an object |
| `edit` | change fields of an object |
| `ren` | rename an object |
| `serve` | start the web server |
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
| `--role` | the values of every user of this role: read, operate, admin or an own role |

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

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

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

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `admin`.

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

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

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
aquarium dir audit [--command <text>] [--user <text>] [--via cli|web|api|mcp|schedule] [--limit <integer>] [--after <text>]
```

| Argument | Meaning |
| --- | --- |
| `--command` | only this command, by its words, such as "del user" |
| `--user` | only this user's |
| `--via` | only those that came this way |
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

Writes every row of dir audit, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export audit [--command <text>] [--user <text>] [--via cli|web|api|mcp|schedule]
```

| Argument | Meaning |
| --- | --- |
| `--command` | only this command, by its words, such as "del user" |
| `--user` | only this user's |
| `--via` | only those that came this way |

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

Lists the series that /metrics counts, summed over every process: requests by URL pattern, method and status, waits for SQLite's write lock, and the Core Web Vitals the browsers measured of the interface. Each with how often, the average and the largest value. Administrators only.

```text
aquarium dir metric [--name request|sqlite_wait|web_vital] [--limit <integer>] [--after <text>]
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

Writes every row of dir metric, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export metric [--name request|sqlite_wait|web_vital]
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

Creates one archive in /data/backups with everything the program owns on /config except logs, caches and temporary files: the databases as a consistent snapshot, the settings and generated keys. The archive holds manifest.json and SHA256SUMS, so that it can be checked with sha256sum -c even without the program. The archive is made whole on /config first, then copied to /data/backups and read back; while /data cannot be reached, it waits on /config and is delivered later, and of the waiting backups only the newest backup.keep stay. Afterwards, older backups are removed according to backup.keep.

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

Writes every row of dir backup, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

Shows what a backup contains and what it replaces, and asks. Then backs up the current state and replaces the data on /config. Refuses while jobs are running, and refuses backups from a newer program version; an older backup is migrated afterwards. A changed backup is refused. A backup signed by another key than this installation's, such as one made before /config was lost, restores with a warning; with backup.signature: strict its fingerprint is confirmed first: the yes confirms it, with --yes --signed-by does, and with the Docker secret backup_signing_key only --signed-by. A backup with the external database brings it back too, in one transaction that commits only once /config is replaced; --internal-only leaves it as it is.

```text
aquarium restore [<name>] [--from <path>] [--signed-by <text>] [--internal-only]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the backup's file name in /data/backups; - reads the backup from the standard input (with --yes), for example docker exec -i \<container\> app restore - --yes \< backup.tar.gz |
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

Applies the revisions of this version that the program's external database lacks, all in one transaction, after a backup; --dry-run names them. The start does this itself unless external_db.migrate is command.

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

Lists the jobs, newest first, with their state and how many items are done, skipped, failed and pending. An interrupted job is one whose process ended without finishing it, for example after a crash; resume job continues it.

```text
aquarium dir job [--status queued|running|interrupted|stopped|failed|finished] [--schedule <text>] [--reverse] [--limit <integer>] [--after <text>] [--ended-after <text>] [--ended-before <text>]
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
aquarium dir job --status failed --ended-after 2026-10-29T13:00 --ended-before 2026-10-29T14:00
aquarium dir job --limit 5 --json
aquarium dir job --limit 5 --after aQAAAAI0Mg
aquarium dir job --schedule backup
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir job --help --json` shows the schema.

### `export job`

Export the jobs as CSV.

Writes every row of dir job, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

```text
aquarium export job [--status queued|running|interrupted|stopped|failed|finished] [--schedule <text>] [--reverse] [--ended-after <text>] [--ended-before <text>]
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

Shows a job's task, state, times, item counts, the arguments it was started with and its failed items with their messages. With --output also what its process wrote, as far as it is kept.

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

Asks a running job to stop. The job finishes the items it is working on and saves its state; resume job continues it later. An interrupted job is marked as stopped.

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

### `resume job`

Continue a job.

Continues a stopped or interrupted job with its pending items. Items that are done stay done.

```text
aquarium resume job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium resume job 3
```

Exit codes: `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`, `130`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium resume job --help --json` shows the schema.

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

Exit codes: `0`, `1`, `2`, `3`, `4`, `6`, `7`. Permission level: `operate`.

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

Writes every row of dir file, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

### `run checksum`

Write a checksum file for every file in a folder.

Writes \<file\>.sha256 next to every file below the folder, in the format of sha256sum, so that sha256sum -c can check the files later. Runs as a job: Ctrl+C or docker stop saves the progress, and resume job continues. An up-to-date checksum file is skipped; an outdated one is kept before it is replaced, so that undo job brings it back.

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

Writes every row of dir exclusion, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

Writes every row of dir checksum-run, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

Writes every row of dir user, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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
| `--role` | the user's role: read, operate, admin or an own role (dir role) |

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
| `--role` | the new role: read, operate, admin or an own role |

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

Lists the fixed roles read, operate and admin, then the own roles by name, each with the number of its users and of the commands an own role grants.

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

Writes every row of dir role, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> roles.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

Create an own role.

Creates an own role, empty, or granting what the role of --like grants, plus the commands of --allow. An own role may grant commands of any level, never the management of users and roles; every user still changes their own password and preferences. In the web interface you confirm your own password first.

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

Change what an own role grants.

Adds the commands of --allow to an own role and takes those of --deny, each a list separated by commas. Its users run what it grants from their next request on. The fixed roles never change. In the web interface you confirm your own password first.

```text
aquarium edit role <name> [--allow <text>] [--deny <text>]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the own role |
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

Rename an own role.

Gives an own role a new name; its users keep it. The fixed roles keep theirs. In the web interface you confirm your own password first.

```text
aquarium ren role <name> <new-name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the own role |
| `<new-name>` | its new name |

Examples:

```text
aquarium ren role auditor reviewer
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium ren role --help --json` shows the schema.

### `del role`

Delete an own role.

Deletes an own role that no user has; give its users another role first (edit user). Asks first; --dry-run shows what would happen. In the web interface you confirm your own password first.

```text
aquarium del role <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the own role |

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

Writes every row of dir schedule, with the same filters, as a CSV file: in English with commas, in German with semicolons, always UTF-8 with a byte order mark. It runs as a job; the web interface then downloads the file, and the CLI writes it to standard output, for example into a file with \> jobs.csv. The file waits only for the user who exported it and is removed once it was downloaded whole, or five minutes after it was written or a download last began.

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

Makes a schedule: the command runs as a job at the times given as a cron string in local time (TZ), or as @hourly, @daily, @weekly, @monthly, every 15m or every 6h. The command line is one the CLI takes, without the program's options; only commands that can be scheduled. A user schedules what they may run themselves. A command that deletes data shows its dry run and asks first. A schedule never overlaps itself; times missed while the program was down run once.

```text
aquarium new schedule <name> <when> --command <text> [--disabled]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule's name: lower-case letters, digits, - and _ |
| `<when>` | when it runs: a cron string such as "30 2 \* \* \*", or @daily, every 15m and the like |
| `--command` | the command line it runs, for example "run checksum /data/photos" |
| `--disabled` | make it switched off |

Examples:

```text
aquarium new schedule nightly @daily --command backup
aquarium new schedule photos "30 2 * * *" --command "run checksum /data/photos"
aquarium new schedule often "every 15m" --command backup --disabled
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium new schedule --help --json` shows the schema.

### `edit schedule`

Change a schedule.

Changes the time, the command line or whether a schedule runs. A user changes their own schedules, an administrator every one. A new command that deletes data shows its dry run and asks first. Through the API it needs the version read, as If-Match.

```text
aquarium edit schedule <name> [--when <text>] [--command <text>] [--enabled yes|no]
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the schedule |
| `--when` | the new time |
| `--command` | the new command line |
| `--enabled` | yes switches it on, no off |

Examples:

```text
aquarium edit schedule backup --enabled yes
aquarium edit schedule backup --when "0 4 * * *"
```

Exit codes: `0`, `1`, `2`, `3`, `5`, `6`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit schedule --help --json` shows the schema.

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
