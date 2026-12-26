# Operations

## Overview

For operators: how the installed program runs day by day: what it logs, its exit codes, its jobs and schedules, its
health, status and measurements, its capacity, its emergency modes and its web interface. Installing it, with its
volumes, secrets, updates and the way back, a new computer, other systems and a reverse proxy, is in
[installation.md](installation.md); what to do when something goes wrong is in
[troubleshooting.md](troubleshooting.md); how it is built is in [architecture.md](architecture.md).

## Logs

The program logs to stderr. `docker logs <container>` and the log views of Unraid, TrueNAS and Portainer show it.
Docker keeps it in at most three files of 10 MB (`logging:` in `compose.yaml`); without such a limit Docker's log
file grows as long as the container runs.
With `set log.files true`, it also writes two files to `/config/logs`: `app.log` with every event from the level in
`log.level`, and `error.log` with warnings and errors including the full traceback. Both rotate by size
(`log.file_max_bytes`, `log.file_count`). Every process of `serve` writes the same two files, the web workers, the
worker process and the jobs; a lock file next to each (`.app.log.lock`, `.error.log.lock`) makes them rotate together,
so no line is lost or lands in an old file.

Every event is one line in logfmt, readable and filterable with `grep`:

```text
ts=2026-10-22T09:30:05.123+02:00 level=error event=command_failed error=file_unreadable path=/data/x error_id=E-3F9A
```

Levels: `debug` for details, `info` for runs, phases and changes, `warning` for skipped items, `error` for failed
operations, `critical` when the program aborts. Granian, the web server, writes a few lines of its own in its own form
(`[INFO]`, `[WARNING]`); its warnings that are only noise stay out of the log. Its warning "Killing worker-1 after it
refused to gracefully stop" appears only when a web worker really ran on past its time to end, for example with an
answer that still flowed, which the Steward continues on another worker. One exception: when Granian replaces a worker
at its memory limit, the warning can also name a worker that ended on its own; it is harmless there. Commands show
warnings and above on stderr, `-v` adds `info`, `-vv` adds `debug`, `-q` shows errors only. `serve` logs at `log.level`.
Secret values never appear in the log.

## Error IDs

Every error and every unexpected failure gets a short ID such as `E-3F9A`. The message names it; `type error E-3F9A`
shows the full record with its traceback, also without log files (see Diagnosis), or search for it in `docker logs` or
in `/config/logs/error.log`. A rejected input, such as a path outside the allowed folders, is no program error: its
message explains what to change, without an ID.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | success |
| `1` | unexpected error; for `health`: unhealthy |
| `2` | wrong invocation, or a confirmation was needed without a terminal and without `--yes` |
| `3` | configuration or settings error |
| `4` | error of an external tool or another system boundary, for example the file system |
| `5` | invalid input data |
| `6` | data from a newer program version |
| `7` | the operation cannot run now |
| `130` | aborted by the user |

## Log events

| Event | Level | When |
| --- | --- | --- |
| `run_started` | info | a command starts: version, architecture, Python, command, arguments, configuration sources |
| `run_finished` | info | a command ends: exit code, duration in `ms`, items `done`, `skipped` and `failed` |
| `command_rejected` | info | a command was rejected because of its input, for example an invalid value |
| `command_failed` | error | a command failed with a known error, with `error_id` |
| `unexpected_error` | critical | an unexpected error, with `error_id` and traceback |
| `settings_migrated` | info | the start check gave stored values of a renamed setting its new key `renamed_to` |
| `settings_changed` | info | `set` stored or reset a value |
| `settings_key_ignored` | warning | the start check found a stored setting it ignores, because it is unknown, not stored in that scope, or invalid; `scope` and `subject` say whose it is |
| `settings_exported` | info | `export setting` wrote `values` values in effect to `file` in /data/exports |
| `settings_imported` | info | `import setting` or `import preference` took over `values` values from `file`; `skipped` were left out |
| `settings_received` | info | an uploaded settings document was stored in /data/exports as `file` |
| `preferences_exported` | info | `export preference` wrote the `values` preferences of the user `user` to `file`, to download |
| `data_volume_set_up` | info | the empty data volume was marked as this program's (`folder`) |
| `data_volume_folder_created` | info | a folder of the data volume was created with its marker (`folder`) |
| `data_volume_accepted` | warning | another data volume than the config volume belonged to was taken because `ACCEPT_NEW_DATA_VOLUME` is set |
| `update_started` | info | the data of another version (`from_version`) is migrated to `version`, after the backup `backup` |
| `update_finished` | info | every database is migrated; the data now belongs to `version` |
| `update_rolled_back` | error | a migration of the update to `version` failed; the databases were put back (`reason`) |
| `update_failed_mode` | critical | `serve` answers every request with 503 and the failed update until it is stopped |
| `log_files_unavailable` | warning | the log files could not be opened; the program logs to stderr only (`reason`) |
| `secret_from_environment` | warning | a secret was read from a plain environment variable instead of a file |
| `migration_applied` | info | a database migration was applied: `database`, and `migration` (Django's, `<app>.<name>`; the external database's revision, `0001`) or `version` (the reference database's) | |
| `external_db_not_migrated` | warning | the start could not migrate the external database (`database`), which is `unavailable` or `too_new`; the program goes on, the commands that need it fail | <!-- aquarium:block external-db --> |
| `external_db_old_tables` | warning | a restore of the external database on MariaDB or MySQL is complete, but the old tables it keeps meanwhile could not be removed (`tables`: how many); they take room until the next restore removes them | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers --> |
| `account_deleted` | info | a user was deleted with `del user`: `user`, `signed_out` | |
| `account_cleanup_failed` | error | a module's cleanup hook failed after `del user` deleted an account and retired its name; the remaining cleanups still ran, and this one stays due: the worker's upkeep runs it again until it ran (logged once per process), and `status` shows it until then; notifies by default: `user`, `cleanup`, `detail` | |
| `account_role_changed` | info | a user got another role with `edit user`: `user`, the old role `before`, the new `role`; it runs what the new role grants from its next request on | |
| `role_created` | info | a custom role was created with `new role`: `role`, the number of its `commands` | |
| `role_changed` | info | `edit role` changed what a custom role grants: `role`, the commands `allowed` and `denied`, each separated by commas | |
| `role_renamed` | info | a custom role got a new name with `ren role`: the old `role`, the new one `renamed_to`; its users keep it | |
| `role_deleted` | info | a custom role that no user had was deleted with `del role`: `role` | |
| `two_factor_enabled` | info | a user switched their second factor on: `user` | <!-- aquarium:block two-factor --> |
| `two_factor_disabled` | info | a second factor was switched off with `del two-factor`: `user` | <!-- aquarium:block two-factor --> |
| `two_factor_unreadable` | warning | a second factor cannot be decrypted, after a restore without the key that signs the logins (`web.backup_key`); it counts as off and the user sets it up again: `user` | <!-- aquarium:block two-factor --> |
| `recovery_code_used` | info | a user signed in with a recovery code: `user`, `left` | <!-- aquarium:block two-factor --> |
| `vault_entry_changed` | info | a user's access data for another service was stored, replaced or removed: `user`, `need` (its name in `vault.needs`), `action` (`stored`, `replaced`, `removed`) and `by` (the user, or `terminal`); never the login name or the secret | <!-- aquarium:block user-secrets --> |
| `vault_entry_unreadable` | warning | a user's access data cannot be decrypted, after a restore without the key that signs the logins (`web.backup_key`); it counts as not stored and the user stores it again: `user`, `need` | <!-- aquarium:block user-secrets --> |
| `access_created` | info | an access from outside was created with `new access`, or as an MCP connection on the consent page: `user`, `access`, `kind`, `role` and `by` (the user who created it, or `terminal`); for a connection `reason=consent` and `replaced` (whether it replaced the user's earlier connection with that client); never the token or secret | <!-- aquarium:block external-access --> |
| `access_first_used` | info | an access from outside made its first call: `user`, `access` | <!-- aquarium:block external-access --> |
| `access_refused` | warning | a call through an access from outside was refused: `reason` (`unknown` for a missing, wrong or revoked token or client secret, `expired`, `inactive` user, `throttled` address, an `address` an access never reaches, a command outside its `role`, a token for the other door (`resource`: one for `/mcp` at the API or the other way round), an MCP client that tried to register itself while `mcp.open_registration` is off (`registration`) or too often (`throttled`)), with `user` and `access` once the access is known, `client` or `path` or `command`; never the token | <!-- aquarium:block external-access --> |
| `access_revoked` | info | an access from outside was revoked: `user`, `access`, `kind`, `role` and `reason` (`revoked` with `del access`, then also `by`; `user_deleted` when its user was deleted); an MCP connection takes its user's tokens of its client along | <!-- aquarium:block external-access --> |
| `access_without_https` | warning | an access from outside called from another machine without HTTPS: its token travels in clear text (SEC-07); once per process and access: `user`, `access`, `client`, `via` (`direct`: not through a trusted proxy; `proxy`: through one that spoke plain HTTP to the client or did not send `X-Forwarded-Proto`) | <!-- aquarium:block external-access --> |
| `mcp_call` | info | an MCP tool was called (MCP-04): `tool`, `profile` (locally) or `user` and `access` (over the network), every argument as `arg_<name>` without secrets, `exit_code` and `ms` | <!-- aquarium:block external-access --> |
| `mcp_started` | info | `mcp` started serving a client over standard input and output: `profile` | <!-- aquarium:block external-access --> |
| `mcp_stopped` | info | the client of `mcp` went away: `profile` | <!-- aquarium:block external-access --> |
| `mcp_client_registered` | info | an MCP client registered itself over the network while `mcp.open_registration` is on (RFC 7591): `client` (the address), `client_name` (its own claim) | <!-- aquarium:block external-access --> |
| `shipped_loaded` | info | the catalog or the texts changed and were loaded into the core database: `loaded` | |
| `data_pruned` | info | the clean-up removed what the program keeps only for a while (DAT-17): counts of `events`, `audit`, `request_answers` (stored answers of requests by their ID), `job_output`, `jobs`, `leftovers` (temporary files of killed processes on `/config`), `part_files` (part files of interrupted writes on `/data` and in the external folders, a day old), `uploads` (unfinished uploads), `results` (the oldest kept results beyond `cache.files_max_mb`) and `sessions`, `account_cleanups` (cleanups of deleted accounts that were still due and ran now), `mcp_clients` (clients nobody allowed within a week), `oauth_rows` (expired OAuth tokens, codes and rotated refresh tokens; the name avoids "token", which the log masks), `approvals` (ended requests of the example module, a week after their time was over; waiting ones whose time is over are marked expired first), and of the waiting backups and exports it `delivered` | |
| `data_capped` | warning | the clean-up removed the oldest rows of a table beyond its number bound (`log.events_keep_max`, `log.audit_keep_max`, `jobs.keep_max`), before their days were over, because a flood filled it: `table` (`event`, `audit` or `job`), `removed` and `most`; for `audit` it is the notice that entries of the security trail went | |
| `audit_failed` | error | the core database refused an audit entry outside the transaction of its change (the command line, a job, a call that failed, a change outside both databases, or moving the entry of a change of the program database out of `program_audit`); the process keeps the entry, or leaves it in `program_audit`, and writes it again every five seconds. Logged once, until every entry is written; notifies by default: `command` (the first), `detail`. In a request that changed the core database the entry is part of the change: the request fails and changes nothing | |
| `audit_lost` | error | an audit entry the core database refused could not be written before its process ended, did not fit among the 1 000 a process keeps, or was refused for itself (a constraint it breaks, so it would be refused every time): the whole entry is here instead, `at`, `actor`, `way`, `command`, `arguments` (secrets masked), `exit_code`, `error`, `changes`, `access`, and for one refused for itself `detail`; a staged entry of a change of the program database that can no longer be read is logged with its text as `entry` and `detail` `unreadable`, and removed; notifies by default | |
| `event_spool_dropped` | warning | a process that writes no database (such as `serve`, the Watcher or a Steward) kept its events in a spool file in memory, and nobody took them for a long time (a restore that lasts, a database that stays locked): the file is full at 2 MiB, the newer events were dropped, `dropped` says how many and `spool` which file; the process also wrote `event_spool_full` on its error output when it began; the same event with `spool` `queue` comes from a process with a database that held more than 2 000 events in memory, during a restore or while the database refused them, and dropped the newer ones; a refusal it writes as `event_table_failed` on its error output, once until a write succeeds again | |
| `followup_failed` | warning | a write that follows the commit of a request (such as when an access was last used) failed; the change itself stands: `detail` | |
| `request_repeated` | info | the Steward sent a request again that had already committed; it got its stored answer and changed nothing twice: `request_id` | |
| `request_conflict` | info | the commit of a request or an MCP tool call lost against another writer; it was rolled back and answered 503, the Steward sends it again with the same request ID: `call` (such as `POST /api/v1/…` or `mcp <tool>`), `tables` (what it wrote, `database.table`) | |
| `request_two_databases` | error | a request or an MCP tool call wrote the core database besides a change of the program database; an error of the program, the second commit could fail after the first: `call` | |
| `upkeep_failed` | warning | the regular upkeep of the databases failed; the worker process tries again later: `detail` | |
| `executor_failed` | error | a round of the job executor failed, for example on a database that stayed locked; the next round tries again, with the traceback under the error ID | |
| `metrics_failed` | warning | a process could not write its counters for `/metrics`; it keeps them and writes them with the next ones, five seconds later. Logged once, until a write succeeds again: `detail` | |
| `call_counts_failed` | warning | a process could not write the counts of the API calls into the core database; it tries again in five seconds, and keeps the counts meanwhile. Logged once, until a write succeeds again: `detail` | |
| `cache_failed` | error | the cache the processes share (`/run/aquarium/cache`) could not be read or written; the request or command fails, the program never works without it: `file`, `detail` | | <!-- aquarium:part rack-cache -->
| `cache_nearly_full` | warning | the rack cache holds `used` bytes, at least 80% of the `most` it may hold (half its tmpfs `tmpfs`); once full, it drops the entries used least long ago. Logged once, again after it fell below 70%. Give `/run/aquarium` more room if it stays there (`size=33%` is a third of the host's memory) | | <!-- aquarium:part rack-cache -->
| `cache_entry_refused` | warning | the rack cache held an entry the program never writes, such as a pickled one; it was removed without being read, and the value is built anew from the database. Someone with write access to the cache folder put it there: `file`, `detail` | | <!-- aquarium:part rack-cache -->
| `reference_built` | info | the reference database was built from its seeds: `rows` | |
| `reference_kept` | warning | the dev container kept a reference database changed since its last build, although a seed is newer; `scripts/reference.py dump` saves the changes | |
| `job_queued` | info | a long-running command became a job in the queue, or `cont job`/`retry job` put one back: `job`, `command`, `way` or `continued`, `retried` | |
| `job_merged` | info | an identical job of the same user, the terminal or the schedules was still waiting; the call got that job instead of a new one: `job`, `command`, `way` | |
| `job_requeued` | info | the worker process put an interrupted job of a repeatable command back into the queue at its start: `job`, `command` | |
| `job_started` | info | the job process of an item job started on its items: `job`, `task` | |
| `job_finished` | info | a job ended: `state`, `done`, `skipped`, `failed`, `pending`, `ms` | |
| `job_item_failed` | warning | an item of a job failed and the job went on: `item`, `error`; unexpected errors at level error with `error_id` | |
| `job_end_not_recorded` | warning | a finished job's task could not record its end (`task`, `error`), for example its database was away; the job stays finished; unexpected errors at level error with `error_id` | |
| `job_stop_requested` | info | `stop job` asked a job to stop | |
| `job_waiting` | warning | a job asked for a person's approval and waits; notifies by default: `job`, `command`, `question` (the text's key, never its values) | |
| `job_decided` | info, warning when expired | the question of a waiting job is answered: `job`, `decision` (`approved`, `rejected`, or `expired` when nobody answered in time) | |
| `job_time_limit` | warning | a job ran longer than the time limit of its command and is stopped: `job`, `seconds` | |
| `job_retry` | warning | a job failed with exit code 4 for a reason a later attempt may pass and is tried again after a pause: `job`, `command`, `attempt`, `seconds`, `error`, `error_id` | |
| `schedule_changed` | info | a schedule was made, changed, held, unheld or deleted (`new`, `edit`, `hold`, `unhold`, `del`): `schedule`, `change` | |
| `schedule_queued` | info | the clock queued a run of a due schedule, or `run schedule` one now: `schedule`, `job`, `manual` | |
| `schedule_skipped` | warning | a schedule was due while its last run still waited or ran; this time is skipped: `schedule`, `job` | |
| `schedule_refused` | error | a due schedule did not run: its command line no longer fits the catalog, its owner no longer exists (the schedule is then held) or may not run it, or its run could not be queued (`reason` is the message key, `clock` for an unexpected error); it moves on to its next time; notifies by default: `schedule`, `reason` | |
| `schedule_failed` | error | a run of a schedule ended failed, stopped by its time limit, or interrupted; notifies by default: `schedule`, `job`, `state`, `exit_code`, `error_id` | |
| `job_interrupted` | info | the shutdown ended a job, or a worker process that started after a crash ended one its predecessor left (`exit_code` empty); it counts as interrupted: `job`, `exit_code` | |
| `job_process_failed` | error | a job process ended without finishing or stopping its job, for example after a crash: `job`, `exit_code`, `reason` | |
| `job_output_failed` | warning | the database refused the output of a job, for example while it stayed locked; the job runs on, and its lines wait (2 000 at most) to be stored with the next ones. Lines that found no room are missing from the stored output, and a line where they are missing says how many; lines the database refuses for themselves (a constraint) are dropped and named the same way, and lines still waiting when the job ends during the refusal are not stored. The container's log has them all. Logged once per job: `job`, `detail` | |
| `job_undone` | info | `undo job` brought back the files of a job: `restored`, `removed` | |
| `tool_failed` | warning | an external program failed: `tool`, `returncode`, shortened `stderr`, `item` | |
| `tools_recorded` | info | the start found other tools or another system than the last one and replaced the tool directory: `tools` (how many) | |
| `tool_unusable` | warning | the start that replaced the tool directory found an external program it cannot use; jobs that need it do not start: `tool`, `path`, `state` (`missing`, `failed`: it did not answer as expected, `unfit`: its version does not fit) | |
| `tools_not_recorded` | warning | the tool directory could not be written, for example because its file in `/config/documents/` is damaged; `status` shows the last record: `error` | |
| `documents_not_written` | warning | the writer of the documents could not write a file, for example because it is damaged or `/config` is full; the processes whose changes it held get the error; an error of the writer itself is logged as error with its stack: `group`, `error`, `changes` | |
| `scribe_started` | info | the Scribe, the one writer of the program's documents, takes changes on its socket: `socket` | | <!-- aquarium:variant reef -->
| `backup_created` | info | a backup was created: `backup`, `reason`, `files`, `size`, `removed`, `waiting` (it waits on `/config` for `/data`) | |
| `backup_failed` | error | a backup failed: `backup`, `reason`, `error` | |
| `backup_dropped` | warning | a backup that waited on `/config` for `/data` was removed, because more than `backup.keep` waited and it was the oldest: `backup`, `keep` | |
| `backup_restored` | info | a backup was restored: `backup`, `files`, `safety_backup` | |
| `restore_checked` | info, warning, error | once a backup was restored, one module's check compared its restored records with what `/data` holds: `backup`, `check`, `checked`, `missing`, `changed`, `unrecorded`; a warning when anything does not match, an error with its stack and `error_id` when the check failed, while the restore stands (BAK-08) | |
| `backup_other_key` | warning | a restored backup was signed by another key than this installation's (`backup.signature: soft`): `backup`, `fingerprint`; expected after setting up anew, otherwise a sign that someone changed it | |
| `outbox_waiting` | warning | a backup or export made on `/config` could not be delivered to `/data` yet, for example while a NAS share is away; the worker tries again in its clean-up round: `kind`, `file`, `detail` | |
| `outbox_delivered` | info | a waiting backup or export reached `/data` and was read back: `kind`, `file` | |
| `upload_started` | info | an upload began (`transfer`): `upload`, `purpose`, `size`, `user` | |
| `upload_finished` | info | an upload was complete and its purpose took the file: `upload`, `purpose`, `size`, `user`, and `sha256` when the purpose wrote the file through the file gateway | |
| `upload_failed` | warning | the purpose refused a complete upload, for example a file that is no backup; the file is removed: `upload`, `purpose`, `error` | |
| `upload_canceled` | info | an upload was canceled in the browser, or the clean-up removed one that got no piece for `transfer.unfinished_hours`: `upload`, `purpose`, `reason` | |
| `download_started` | info | a download began (`transfer`), also a continued one: `purpose`, `file`, `start`, `size`, `user` | |
| `list_exported` | info | `export <object>` wrote a list as a CSV file to download: `list`, `rows`, `file`, `user` (empty in the terminal) | |
| `notification_failed` | warning | a notification could not be sent: `title` | |
| `password_changed` | info | the password of the user `user` was set, wherever it was set; `signed_out` other sessions of the user ended | |
| `web_started` | info | `serve` answers on `port` (and with access from outside MCP on `mcp_port`); `cores` and `quota` as measured, `workers` started (2), `most_workers` the cores allow (one per core), `threads` per worker at most, `steward_requests` the web's Steward holds at once by the memory (a tenth of it, 8 MiB each, 32 to 256; with access from outside `mcp_steward_requests` for MCP's, a fortieth, 8 to 64; the memory regulator keeps what they may hold free), and, where the processes share a cache, the size of its tmpfs and what it may hold of that (half) | |
| `web_stopped` | info | `serve` ended after `docker stop` or Ctrl+C | |
| `process_restarted` | warning | a child of `serve` (`child`: `web-<n>`, `worker`, `mcp`, `steward`, `steward-mcp` or `steward-cli`) ended with `exit_code` and starts again after `pause` seconds | |
| `steward_gave_up` | error | a Steward found no worker that answered a request within a minute (`why` `deadline`), or the kernel's OOM killer ended its worker three times (`why` `memory`: memory runs short in the container, no fault of the request), and answered it 503 with `Retry-After`; the app says the program is recovering: `request_id`, `method`, `path`, `tries`, `why` | |
| `steward_poison_request` | error | a request ended a worker twice; the Steward sends it no more and answers 500 with its request ID. An end by the Watcher after a freeze or by the kernel's OOM killer does not count: `request_id`, `method`, `path`, `tries` | |
| `steward_answer_broken` | warning | a worker ended in the middle of an answer that had begun and the Steward could not continue it (no download with `Range`, no stream of events, or the file changed); the caller's connection ended with it: `request_id`, `method`, `path` | |
| `steward_answer_resumed` | info | a worker ended in the middle of a download or a stream of events; the Steward continues it on another worker with `Range` or `Last-Event-ID`: `request_id`, `method`, `path` | |
| `steward_complained` | warning | a request has waited five seconds in a Steward; it writes the complaint file for `serve` until none waits that long: `request_id`, `seconds` | |
| `steward_call_restarted` | warning | the process of a command line ended in the middle, by `signal`; the command line's Steward lets it start again with the same request ID, and a change it made already is not made twice: `request_id`, `call`, `kind`, `signal`, `tries`, `why` (`ended`, `recovered` after the Watcher ended it, `memory` after the kernel's OOM killer did) | |
| `steward_call_not_restarted` | warning | the process of a call ended in the middle, by `signal`, and it is not started again: a session, a line of the shell, a job or a command that reads the standard input, or a call the kernel's OOM killer ended three times; the command line reports it with its request ID: `request_id`, `call`, `kind`, `signal`, `tries`, `why` | |
| `steward_call_poison` | error | a call ended its process twice, not counting ends by the Watcher or by the kernel's OOM killer; it is not started again, the command line reports it with its request ID: `request_id`, `call`, `kind`, `signal`, `tries`, `why` | |
| `steward_call_lost` | warning | the process of a call ended without reporting it, for example killed together with the command line that started it; the Steward gives it up: `request_id`, `call`, `kind` | |
| `steward_call_unmarked` | warning | the command line could not tell the Steward which process runs its command; the command runs all the same, but the request watch does not see it, and ends no freeze of it. Also written on the command line's error output: `request_id`, `pid`, `detail` | |
| `process_failed` | error | a child ended too often within ten minutes; `serve` stops, Docker's restart policy takes over | |
| `memory_stage` | warning | the memory emergency mode changed to `stage` with `workers` web workers (`reason`, `used`, `limit`, `pressure`) | |
| `memory_budget` | info | the memory regulator shrank the caches: `freed` bytes, the `need` (`anon` and `shmem`), the `aim`, the `limit`, the `pressure`, whether every cache holds its least (`exhausted`) and the `budget` per unit of each kind | |
| `capacity_step` | info | the capacity regulator changed the web workers: `change` `up`, `down` or `renew`, `reason` (`queue`, `threads`, `low_load`, `lifetime`, `memory`, `emergency`), the `worker` drained or renewed, `workers` wanted now, and what it measured: `busy`, `short` (of those, the requests whose answers did not flow yet), `queue_seconds`, `cpu_pressure`, `web_cores` | |
| `capacity_limited` | info | the load wants more web workers, but the regulator holds back: `status` `most` (one per core, or the emergency mode's cap), `cpu_full` or `memory_short`, with `workers`, `most`, `cap`, `cpu_pressure`, `throttled`, `memory_used`, `memory_limit`; once each time it begins | |
| `worker_drained` | info | `serve` drains a web worker the regulator named: `step` `begun` (the Steward sends it nothing new) or `ended` (SIGTERM once nothing but answers that flow was open, or after 15 seconds; those answers continue on another worker): `child`, `seconds`, `open`, `streams` | |
| `restore_switch` | info | `serve` switches the databases of a restore its job prepared: `step` `begun` (the Stewards hold the requests, every process with a database ends), `switching` (the switch runs in a child of its own: `processes` it waited for, `seconds`) or `ended` (every process starts again: `exit_code`, `seconds`); a switch that does not begin within two minutes is given up with `step` `given_up` as an error, and the data stays as it was | |
| `watcher_started` | info | the Watcher of every process with a database started (`generation`) | |
| `watcher_process_ended` | warning | a registered process ended without its clean exit, killed or crashed; the Watcher probes the database at once; a web worker `serve` drained and ended is not reported: `pid`, `command`, `net` (`pidfd`, `look`, `start`), `memory` (the kernel's OOM killer ended it: its `oom_kill` count rose; the Stewards then count no step toward a poison request), `stacks` of a crash | |
| `watcher_frozen` | error | the database did not answer the Watcher's probe within a second, and neither the disk nor the processor held it back, or they did for 15 seconds; it ends every registered process, their owners start them again: `reason`, `processes`, `generation` | |
| `watcher_recovered` | warning | the database answers again after a freeze: `seconds`, `generation` | |
| `watcher_failed` | error | the database froze too often within ten minutes (`freezes`, `seconds`); `serve` stops, Docker's restart policy takes over | |
| `watcher_request_stuck` | error | a request or command ran beyond its limit; the Watcher logged the stacks of its process and ended exactly that one, the Steward sends it again: `request_id`, `pid`, `seconds`, `limit`, `halted` (the process froze: stopped by a signal, or it wrote no stacks when asked; no fault of the request, it does not count toward a poison request), `graced` (it ran on through the grace of 5 s the Watcher gives every overdue request after it ended a frozen process, as a request may wait behind the write lock the frozen one held), `stacks` | |
| `watcher_unhealthy` | warning | a Granian no longer answered over its socket, and the Steward got neither new answers nor bytes of answers from it; the Watcher ended it with its workers, `serve` starts it again; a worker `serve` drains is never ended so: `child`, `pid`, `failures` | |
| `watcher_lifetime_ended` | warning | a web worker's Granian ran longer than 25 hours, an hour beyond its usual renewal, which the load held back; the Watcher ended it with its workers, also while answers flowed, `serve` starts it again and the Steward continues those answers on another worker: `child`, `pid`, `hours` | |
| `watcher_orphan_ended` | warning | a web worker lived on after its Granian was killed; the Watcher ended it, `serve` had started a new Granian already: `pid`, `parent` | |
| `watcher_complaint` | warning | a Steward's request waits long; the Watcher probes at once: `door`, `request_id`, `seconds` | |
| `watcher_probe_failed` | warning | the database probe answered with an error, no freeze: `check`, `detail` | |
| `watcher_probe_late` | warning | the database probe did not answer within a second, but that is no freeze. Either the disk or the processor held it back, and the Watcher waited on for the answer, 15 seconds at most (`detail`; logged once until an answer comes in time again), or the memory is under pressure, and only a second late probe in a row counts as a freeze (`detail`, `memory_pressure`) | |
| `watcher_heartbeat_failed` | error | a beat of the Watcher's heartbeat failed unexpectedly, with its traceback; the heartbeat goes on and probes again at the next beat. Logged once until a beat succeeds again | |
| `watcher_probe_unended` | warning | a database probe the Watcher killed had still not ended when the Watcher closed it, for example stuck in the kernel under memory pressure; it is kept until it ends, never dropped while it runs: `pid` | |
| `watcher_kill_refused` | error | the Watcher may not end a process, for example one of another user: `pid`, `why` | |
| `web_request` | info | a request of the web interface: `method`, `path` without query string, `status`, `ms`; `/health` is not logged | |
| `browser_error` | error | the Vue app reported an error no view caught: `kind` (`vue`, `error`, `rejection`), the message as `error`, `stack`, `page`, the user `user`, and the `error_id` the app shows; addresses without query string | |
| `browser_errors_dropped` | warning | more than 60 errors of browsers came in one minute; this process logs no more of them until the minute is over | |
| `web_setup_code` | warning | no user exists yet: `code` is the one-time code for the first setup in the browser, which also offers to restore one of the `backups` found, valid until it is done or the program restarts; an error instead when `log.level` hides warnings, so that it always shows; only in the container log, never in the event table or a backup | |
| `setup_restore` | info | the setup page queued the restore of `backup` as `job`, because no user exists yet | |
| `login_succeeded` | info | a browser signed in: `client`, with Django `user` | |
| `login_failed` | warning | a wrong password, user name, one-time code or second factor: `client`, `form` (`login`, `setup`, `confirmation`, `second_factor`, `two_factor_setup`); every failure doubles the wait before the next attempt | |
| `proxy_not_trusted` | warning | a request named a client in `X-Forwarded-For`, but came from an address outside `web.trusted_proxies`, so the program kept that address (SEC-07); once per process and address: `client` | |
| `request_rejected` | warning | a request was refused: `reason` (`host`: a host name not in `web.allowed_hosts`; `csrf`: a missing or wrong CSRF token), `path` | |
| `account_created` | info | a user was created, on the setup page or with `new user`: `user`, its `role` | |
| `outgoing_call` | info | a call to a service outside the program answered (UI-20): `connection`, `method`, `path` without query string, `status`, `ms`, `attempts`, and `bytes` for a streamed transfer (logged when the stream ends); never a header, the body or the secret |
| `outgoing_failed` | warning | a call to a service outside the program failed: the same fields (with `bytes` if a stream failed after starting) and `failure` (`status` for an error status, otherwise the kind of error) |
| `connection_created` | info | an administrator created a named connection for a `multiple` need with `new connection`: `connection`, `need`, `address`, `auth` |
| `connection_changed` | info | an administrator set a connection with `edit connection` (`need`, `address`, `auth`) or its secret (`secret=set`, never the secret): `connection` |
| `connection_deleted` | info | a connection's values and secret set in the app were forgotten or a named instance was deleted: `connection`, `need` |
| `connection_secret_unreadable` | warning | a secret kept in the app cannot be decrypted, after a restore without the key that signs the logins (`web.backup_key`): `owner` (`connection:<name>` or `webhook:<name>`); set it again |
| `webhook_created` | info | a webhook was created: `webhook`, `address`, `events`; never its secret |
| `webhook_deleted` | info | a webhook was deleted with its deliveries: `webhook` |
| `webhook_delivered` | info | a delivery reached its webhook: `webhook`, `event`, `delivery` (the `webhook-id`), `status`, `attempts` |
| `webhook_failed` | warning | a delivery failed after its last try: `webhook`, `event`, `delivery`, `status`, `error`, `attempts`; it can notify itself |
| `retry_scheduled` | info | a call to the outside failed for a moment and is tried again: the working data on a share, the external database, a notification or an external program; with `call`, `attempt`, `seconds` (the pause) and `cause` (the kind of error). Whoever gives up logs its own warning or error | |
| `external_message` | any | a message from a library, with `logger` and `msg` |

## Jobs

Every long-running command is a job in one queue in the core database: `backup`, `verify`, `restore`, `export <object>`,
`undo job` and batch work started with `run <task>`. The worker process of `serve` runs each job in a process of its
own; a job that runs longer than the time limit of its command is stopped and says so. How many run at a time follows
the machine, at most 8: a job starts when the cores the web does not use, the memory and the CPU and I/O pressure of the
container leave room for what earlier runs of its command needed; with nothing running the next job always starts.
`JOBS_MAX_PARALLEL` may lower the most (Capacity, below). `restore` runs alone. The slots are shared fairly: interactive
work before schedules, then the user with the fewest running jobs, taking turns; one user alone gets every slot. In the
memory emergency mode new jobs start one at a time, at its last stage not at all. An identical job of the same user who
still waits takes a second call instead of a new job. `backup` and `verify` that fail with exit code `4` (an outside
tool or target) are tried twice more, after 1 and 5 minutes; `type job` lists the failed attempts and what the job's
process used: while it runs the share of a core and the memory of its process tree now (measured every 5 seconds), once
it ended the average share and the peak; the job and status pages show the same, and the jobs page the jobs of the last
day on the lanes of the slots in use at a time. An user stops only their own jobs; administrators and the terminal stop
every job. The CLI queues the command and waits for its job: it shows the result and ends with the exit code as if the
command ran at once, and Ctrl+C stops the job. Without `serve`, the CLI starts the job process itself. Before the core
database is at the program's version, `backup`, `verify` and `restore` run at once, so that a roll-back after a failed
update always works. Through the API, a long-running command answers `202` with its job ([api.md](api.md)).

A job whose command needs a person's approval asks its question and waits, without a process and beyond restarts. The
status page and the job's page show the question with **Approve** and **Reject**; `type job <id>` shows it with the
command that answers it: `approve job <id> --request <question>`, with `--input <text>` where something must be entered,
or `reject job <id>`. The job's own user and administrators answer it, never a call from outside. A question nobody
answers in time (a day, unless the command says otherwise) stops the job, `job_waiting` notifies by default, and
`dir job --status waiting` lists what waits. After a restore no job waits any more: start it again.

Batch work saves its progress about every two seconds; how many items it works on at a time follows the measured
throughput. `stop job <id>` lets it finish the items it is working on and save its state, and takes a waiting job out of
the queue; `cont job <id>` puts it back, `retry job <id>` also repeats the failed items. At `docker stop` every running
job gets `jobs.shutdown_grace` seconds to end, then it is killed; it counts as `interrupted`, and a job of a command
that may run again (`backup`, `verify`, `export <object>`, `undo job`, `run <task>`) is queued again at the next start.
A job whose process ended otherwise, for example after a crash, also shows as `interrupted`; `run` of the same task
names it. `dir job` lists the jobs, `type job <id>` shows one with its failed items or its error. A job with failed
items ends with the exit code of its worst failure (`1` before `4` before `5`), a stopped one with `130`. `compose.yaml`
gives a stopping container 60 seconds.

A restore brings back the job list of the backup's time: the restore is entered again as finished, and the jobs that
were waiting or running then are marked stopped, so that none of them runs by itself.

## Schedules

A schedule runs a command line at set times: `new schedule nightly "30 2 * * *" --command "verify <name>"`. The time is
a cron string in local time (`TZ`), or `@hourly`, `@daily`, `@weekly`, `@monthly`, `every 15m`, `every 6h`. The worker
process of `serve` looks every 30 seconds and queues each due run as a job; a schedule never runs twice at once, and
times missed while the program was down run once. On the night the clocks go back, a daily time runs once. A user
schedules what it may run itself and changes its own schedules; administrators every one. A command that deletes data
shows its dry run and asks before the schedule is made. `dir schedule` shows the next time and the last run,
`dir job --schedule <name>` every run, `run schedule <name>` runs one now. `hold schedule <name>` holds a schedule
back, `unhold schedule <name>` lets it run again from its next time. The backup is the preset schedule `backup`, held
at first ([backup.md](backup.md)). A failed run logs `schedule_failed` and notifies.

## Health check

`health` checks that `/config` is writable, `/data` is still the data volume of the config volume (`data_volume`: it
reads the marker files and writes nothing, so a NAS share that dropped out shows here before the next backup fails), the
settings can be read, every child of `serve` runs (`processes`: the web workers, the worker process, the Stewards and
the others; a web worker being drained counts neither way) and the web's Steward answers `/health` over HTTP within two
seconds (`web`), so that a web that runs but hangs counts as unhealthy too. It prints `healthy`, or `unhealthy` with the
failed checks, and exits with `0` or `1`; if the program cannot even start, the failed check is `start`. Each external
folder (`external_paths`) has its own check named after it, `external:<name>`: it is shown, but the program stays
healthy without it, and `health` names it as not reachable. While `serve` starts it is unhealthy; Docker's start period
covers that. The container runs it as its Docker `HEALTHCHECK`. `/health` in the web runs the same checks without `web`.

An external folder on a WebDAV or SFTP server is asked at most every half minute. `status` shows its free space as
"free space not told" on WebDAV, and "not reachable" while its server does not answer.

## Status

`status` shows version, platform, language, whether log files are on, and the free space of `/config`, `/data` and each
external path. It warns when `/data`, which holds the backups, is on the same disk as `/config`, and shows what
`/config` holds, largest first. It names each deleted user whose module cleanups have not all run yet, with the cleanups
still due (`cleanups_due` in `status --json`): `del user` names the cleanups that run after the deletion, and one that
fails stays due until the worker's upkeep ran it. Who is no administrator sees the cleanups without the user name. Then
the web server and the Regulator (Capacity and memory, below):

- the usable cores and the CPU quota; the web workers now and their range (2 to one per core, or fewer with a cap), the
  threads per worker at most and of all workers now; the jobs at most at a time (the program's limit, or
  `JOBS_MAX_PARALLEL`),
- the state of the capacity regulator (steady, waits for a new web worker, drains one, CPU full …) and its last step
  with the reason,
- the memory in use against the limit with its pressure, what the caches hold against the budget the memory regulator
  allows, and the stage of the memory emergency mode,
- Halo 2, the rack cache, with its entries, and what it may hold of its tmpfs `/run/aquarium`, <!-- aquarium:part rack-cache -->
- how many requests the web's Steward (and MCP's) holds at once by the memory, the shared memory `/dev/shm` in use, the
  waiting and failed changes of the documents, and the processes the Watcher watches with those that ended without a
  clean exit,
- the last 24 hours, measured once a minute while `serve` runs: the memory at most, the highest stage of the emergency
  mode, the most jobs at once and the requests; and the jobs that ended in that time.

Without `serve` it shows what the cores allow. `status --json` and `GET /api/v1/status` give the same, with the web
server under `server`.

Before the web server it shows what the last start recorded ([data.md](data.md#documents)): the versions of Django and
Granian and the base image of the program's image, then every external program with its version, its path and whether
it is ready, missing, did not answer as expected or does not fit. A program that is not ready stops only the jobs that
need it; the start that found it logs `tool_unusable`. `status --json` has the record under `system` and `tools`.

Each single need of `connections.needs` and each named connection of a `multiple` need is listed with whether it
answered (`connections` in `status --json`, `connection_up` and `connection_seconds` on `/metrics` per connection name);
one that does not answer, or is not set up, never makes `health` fail. Each is asked at most every 30 seconds, eight at
a time; a status waits 5 seconds for them, and one not done by then shows its last state or `being checked` (`reachable`
`null`, no `connection_up` in that scrape), its answer coming with a later status.

## Measurements

`/metrics` shows the program's measurements as plain text, in the format Prometheus reads, for administrators only.
Every name starts with the program's name (`<program>_`):

| Part | Series | Labels |
| --- | --- | --- |
| requests per URL pattern, method and status: count, seconds together and the longest | `requests_*` | `route`, `method`, `status` |
| write transactions of each database, from their start to the commit with every try, and the tries lost against another writer with the time they cost | `sqlite_commits_*`, `sqlite_retries_*` | `database` |
| operations of the rack cache that waited for a locked shard, and entries it refused | `cache_waits_*`, `cache_refused_*` | `operation` | <!-- aquarium:part rack-cache -->
| jobs waiting and running, the finished runs per command with their time, the jobs at most and the cores the web leaves them | `jobs`, `job_run*`, `jobs_most`, `jobs_ceiling`, `job_cores` | `state`, `command` |
| the Stewards: requests taken, sent again, held for a free worker, given up after a minute, poison requests, too large ones, answers continued on another worker, their waits and the places busy | `steward_*` | `door` (`web`, `mcp`) |
| the Watcher: processes watched, ends without a clean exit, crashes, freezes and recoveries, stuck requests, workers that answered no more or ran 25 hours | `watcher_*` | |
| the Regulator: cores, CPU quota and throttling, CPU pressure, web workers now, least, most, wanted, draining and capped, threads | `cores`, `cpu_*`, `web_workers*`, `web_threads*`, `regulator_*` | |
| memory: in use, the limit, the aim, what is kept free for the Stewards, the pressure, the stage of the emergency mode; per kind of cache what it holds, its budget, its hits and misses | `memory_*` | `cache`, and `halo` (`1`, `2`) for Aquarium Halo |
| the shared memory `/dev/shm` | `shm_*` | |
| the tmpfs of the rack cache and its entries | `cache_tmpfs_bytes`, `cache_rack_*` | | <!-- aquarium:part rack-cache -->
| the Scribe: changes taken, bundles and files written, failures, the queue and the time spent writing | `scribe_*` | | <!-- aquarium:variant reef -->
| what each entry of `/config` takes | `config_bytes` | `part` |
| the Core Web Vitals the browsers measured of the interface: count, values together in seconds (`CLS` its score) and the largest | `web_vitals_*` | `name`, `rating` |

The counted series, such as the requests, the write transactions and the web vitals, are counted by every process and
added to the table `metric` in the core database every five seconds, so they are the sum over all web workers, the
worker process and the jobs, and survive a restart; a process that is killed loses the counts of its last seconds. A
process that opens no database, such as a Steward or the Watcher, keeps its counts in its state file, and they start
again with the container. The rest is what the Watcher measured last. `/metrics` needs a signed-in
administrator like every page; a monitoring tool that cannot sign in reads `status --json` instead. `dir metric` lists
the counted series in a terminal, and the metrics view of the administration shows them with the web vitals first.

## Audit log

Every command that changes or deletes data is recorded: who, when, through which way (`cli`, `web`, `api`, `mcp`,
`schedule`), with its arguments (secret ones masked) and its result. `set`, `import setting` and
the schedule commands add each value they changed, before and after. `dir audit` lists the entries, newest first,
filtered with `--command "del user"`, `--user` and `--via`; the audit view of the administration shows the same, with
the changes word by word or, for long values, in the diff view. `log.audit_keep_days` sets how long entries stay.

## Diagnosis

What went wrong, and when, can be read from the running program, by a person in a terminal or by a script or an agent
through the API, as far as the program keeps it:

| Command | Shows | Level | Kept |
| --- | --- | --- | --- |
| `status` | version, free space, web server, Regulator, memory and caches, Stewards, Watcher, documents, external programs, the last 24 hours | `read` | now |
| `health` | the checks of the Docker health check | `read` | now |
| `dir event` | warnings, errors and job events, newest first | `operate` | `log.events_keep_days` (90 days), at most `log.events_keep_max` (100 000) |
| `type error <ID>` | one error with its fields and its masked traceback | `operate` | as `dir event` |
| `dir job`, `type job <n>` | jobs, their failed items, error and output | `read` | `jobs.keep_days` (90 days), at most `jobs.keep_max` (10 000 ended), output `jobs.output_keep_days` (14 days) |
| `dir audit` | who changed what, before and after | `admin` | `log.audit_keep_days` (365 days), at most `log.audit_keep_max` (1 000 000) |
| `dir metric` | the counted series (Measurements, above), such as requests and write transactions, summed | `admin` | counts only grow |

`dir event` filters with `--level` (that level and above), `--event`, `--error-id`, and `--since` and `--until`, which
take a time such as `2026-10-29T13:00` (local time unless it names a zone) or a span back such as `30m`, `12h` or
`7d`; `export event` writes the same rows as CSV. Secret values are masked before anything is stored, so neither the
fields nor a traceback ever show one. For example:

```text
dir event --level error --since 12h
dir event --event job_finished --since 7d --json
type error E-3F9A
```

The roles `operate` and `admin` may read the events, a custom role if it allows `dir event` and `type error`; so may an
access from outside with such a role (UI-18).

Whether the computer itself is fit, its Docker engine, kernel, memory, clock, room on the disks and the project's
leftovers in Docker, `scripts/doctor` checks on the host, before the first start and whenever the program stops for a
reason the commands above do not show: [installation.md](installation.md#checking-a-computer).

<!-- aquarium:begin block external-access -->
An AI agent on the same computer reads them through a local MCP server with the profile `operate` or `admin`:
`docker exec -i <container> aquarium mcp --profile operate`. With the default profile `read` it sees `status`, `health`
and the jobs, but not `dir_event` and `type_error`. A tool that fails names its error ID and the `type_error` call that
shows it. Setting up an agent: [mcp.md](mcp.md).
<!-- aquarium:end block external-access -->

## Capacity and memory

The program fits itself to the machine, and there is nothing to set (CTR-16). Every second the Watcher measures the
usable cores (the CPU affinity and the container's CPU quota, the smaller one, rounded up), the memory the container
cannot give back (`anon` and `shmem` of its cgroup: the tmpfs `/run/aquarium` and `/dev/shm` count in full, the page
cache of files does not) against its limit, and the pressure of CPU, memory and I/O. Without a memory limit the limit
is what the container uses and what the host has available, so that the other services of the host come first. On
hosts with cgroup v1, older NAS systems, it reads the files of v1.

**Web workers.** The program starts with two web workers and runs between two and one per usable core, each with up to
32 threads. The capacity regulator adds one, one at a time, when requests waited for a free worker longer than two
seconds, when more than 80% of the places are busy, or when the web workers kept 0.9 cores each busy for 30 seconds;
only while the CPU has room and the memory stays below 70% with one more worker. After a step it waits until the new
worker answers and ten seconds more; only the first step after the start needs no such pause. It removes one when the
load fits into one fewer for 15 seconds: the Steward sends the oldest worker nothing new, `serve` ends it once its
requests are done, and an answer that still flows continues on another worker. A worker that ran a day, or whose memory
grew beyond 768 MiB, is renewed: a new one first, the old one drained once the new one answers. Each step is the event
`capacity_step`; `capacity_limited` tells when the load wants more workers than the regulator may start.

**Jobs.** The jobs get the cores the web does not use now, at most 8 at a time (Jobs, above). The web comes first: no
job starts beside the running ones while the web wants more workers and the CPU is full.

**Memory.** The memory regulator gives every cache a budget, so that the memory in use stays between 75% and 80% of the
limit, less what the Stewards may hold at once. Above that it frees at once what lies above: Halo 1, the blade cache,
first, then the documents' caches, then SQLite's page cache, each down to its least (`memory_budget`).
Halo 2, the rack cache, comes last. <!-- aquarium:part rack-cache -->
Below that share, it slowly grows the caches that are full. What the caches hold above their least counts as
room for one more web worker or job. In a small container the caches stay near their least from the start: little
memory means small caches, as intended. Only when every cache holds its least and the memory is still short does the
emergency mode follow (Emergency modes, below).

**An optional cap** lowers a limit and changes nothing else.
`JOBS_MAX_PARALLEL` is the most jobs at a time (never below 1).
`WEB_MAX_WORKERS` is the most web workers (never below 2). <!-- aquarium:part worker-limit -->
A cap is empty by default; `compose.yaml` passes it from `.env`. A value above what the program measured changes
nothing, and the regulator goes on up and down within the cap. For a smaller share of the host, Docker's own limits come
first, `cpus:` and `mem_limit:` in Compose (`--cpus`, `--memory`): the program measures them and fits everything to
them, the caches included, while a cap only limits the one number.

**The sizes in memory.** Two folders lie in memory and count toward the container's memory; their sizes are only
ceilings and reserve nothing:

| Folder | Size | Holds |
| --- | --- | --- |
| `/run/aquarium` (tmpfs) | `size=33%`, a third of the host's memory, at least 64 MiB | the sockets, the marks of running requests, the state files of `serve` and the Watcher |
| `/run/aquarium/cache` | at most half of `/run/aquarium` | the cache the processes share | <!-- aquarium:part rack-cache -->
| `/dev/shm` (`shm_size`) | `1g` | the files the processes of a database share; every process checks at its start that those of three databases fit whole |
| `/tmp` (tmpfs) | `128m` | the temporary files of the tools, and in `aquarium-work/` the temporary databases of large intermediate data and the local copies of remote files for a tool, which leave three quarters of it free (DAT-08, SEC-02) |

## Emergency modes

The program keeps running when something runs short, with less, and says so; it never loses data for it.

**Memory.** When every cache holds its least (Capacity and memory, above) and more than 85% of the limit is still in
use, or tasks waited for memory more than 10% of the last minute, for 60 seconds, the Watcher steps down one stage,
at most every ten minutes; after ten minutes below 70% without that pressure it steps up again:

| Stage | What changes |
| --- | --- |
| `0` | normal |
| `1` | new jobs start one at a time |
| `2` | one web worker less than run now, and one less at each further step, never below 2; the capacity regulator drains it |
| `3` | no new job starts; running ones go on |

It never stops a running job itself. If the memory still runs out, the kernel ends a process of the container, `serve`
starts it again, and the Steward sends its requests again to another worker. Each change is logged as `memory_stage`
with the reason and the measurements, and notifies when the event is among `notifications.events`; `status`, the
status page and its memory chart, and `/metrics` (`memory_stage`) show the stage. A container that reaches stage 3
often needs more memory.

**A web worker that ends or hangs.** The caller notices nothing but a longer wait: the Steward sends the request again
with the same request ID to another worker, and a request that changed data already gets its stored answer instead of
running twice. The Watcher ends a process that froze within about ten seconds and `serve` starts it again. A request
that found no worker that answered within a minute gets 503 with `Retry-After`; one that ended a worker twice is a
poison request and gets 500 with its request ID (`steward_poison_request`), and is not sent again.

**A failed update.** Every request gets 503 with a page that names both versions and the backup
([installation.md](installation.md#updates)).

**A missing volume.** Without its `/data` the program does not start, with a message that names what is wrong
([installation.md](installation.md#volumes)); a share that drops out while it runs makes backups and exports wait in the
outbox on `/config` (`outbox_waiting`), and the worker delivers them once the share is back.
<!-- aquarium:begin block external-db -->

**The external database away.** The program runs on; only the commands that need it fail
([installation.md](installation.md#external-database)).
<!-- aquarium:end block external-db -->

## Load test

The load test of the verify and full gates (`scripts/load_test.py`) runs against the image for as long as the test
package says (QUA-14): 30 seconds with `heavy` and `complete`, 10 with `standard`, none with `light`. 16 users poll the
events with `after` and ETag, read the status and the job list, change a setting with the version they read and now and
then start a backup. It fails on any 5xx, on any answer other than the expected ones (412 when another user changed the
setting first), on a job that ran twice or failed, on a lost event, when `/metrics` did not count every request, and
when the 95th percentile of a kind of request is above the limit of the architecture, or three times that limit for the
setting change and the backup: each request that changes data runs as one transaction with its answer (exactly once),
and changes of the core database at the same time run one after the other, here all of the same setting. A kind needs at
least 50 requests for a 95th percentile of its own; the backup, started only now and then (about 15 times in 30
seconds), counts with the setting changes in one percentile of all changes. Measured over 30 seconds with two web
workers (`--cpus 2`):

| Architecture | Requests per second | p95 of the slowest kind | Limit of the gate (p95) |
| --- | --- | --- | --- |
| x86-64 | 201 | 0.38 s (job list) | 1 s, changes 3 s |
| ARM64 | 227 | 0.43 s (setting change) | 2 s, changes 6 s |

## Web interface

`serve` starts the web interface on port 8080 of the container. The image runs it when the container gets no command;
`compose.yaml` publishes the port on `127.0.0.1` only. First a short-lived process brings the databases up to date; then
the web's Steward listens on the port and sends every request to one of the web workers, each a Granian with Django on a
socket of its own, 2 at the start and up to one per usable core by the load (Capacity and memory, above), next to the
worker process for jobs and schedules ([architecture.md](architecture.md#processes)). The Steward takes a request body
of at most 8 MiB (larger uploads come in pieces) and refuses a larger one with 413. `docker stop` ends it cleanly, also
during the migrations of the start: the Steward takes no more requests while the workers finish theirs, running jobs get
the signal and save their state, and the ones that can be repeated run again after the next start. It logs at
`log.level`.

Every page needs a sign-in; `/health` (for proxies), `/llms.txt` (for AI agents), the program's icon `/icon.svg` (and
`/icon-alert.svg`, the same with a red dot) and the app's service worker `/app/sw.js` do not, nor, with an installable
app, its manifest and icons: they hold nothing but the program's name and look. After the sign-in the browser goes back
to the page it asked for, otherwise into the app. Wrong passwords make the next attempt wait longer each time, up to a
minute, and the page counts the wait down; nobody is locked out. The first sign-in is set up as `web.password_setup`
says: with `code`, the page asks for the one-time code that the event `web_setup_code` writes to the container log at
every start while the setup is open, then for the name and the password, whose rules it checks while they are typed;
with `terminal`, only a command in the container does it (below); with `first_visit`, the first visitor does it.

The interface answers to `localhost` and to IP addresses. Other host names, for example `nas.local`, go into
`web.allowed_hosts` (`set web.allowed_hosts nas.local` or `WEB_ALLOWED_HOSTS`, in effect after a restart); a request
with an unknown name is refused (`request_rejected`). The app's first page, **Status** (`/app/`), shows the system
(cores, web workers and threads, memory, the stage of the emergency mode, the free space of the volumes), the jobs
that run, wait for their turn or for an approval, or were interrupted, the last backup and where it went, and the recent warnings and errors with their error
IDs.
Below, charts show the last 24 hours: memory with the stages of the emergency mode, jobs and requests, minute by
minute as the worker process measured them while `serve` ran (gaps where it did not), and the jobs that ended per hour
by outcome; a bar leads to those jobs. Each chart shows its data as a table on request.
The pages **Jobs**, **Schedules** and **Backups** (administrators) do what `dir job`, `stop job`, `cont job`, `retry
job`, `approve job`, `reject job`, the schedule commands, `backup`, `verify` and `restore` do; a restore shows what it would replace first. A job's
page shows what its process wrote, while it runs too; only the job's user and administrators see that output, which
the program keeps for `jobs.output_keep_days`. During a restore every page shows a maintenance
page, which returns to where it was by itself once the restore is done. An unexpected error shows its error ID with a
button that copies it; over plain HTTP, where browsers allow no copying, the button selects it.

The interface has users, each with exactly one role. The first one has `admin`: administrators change the settings, make
and restore backups, continue and stop every job, see the recent events and manage users and roles. `operate`, a new
user's role, runs and stops their own jobs, imports and schedules; `read` only looks. A custom role, created on the
administration's "Roles" page or with `new role`, grants the commands an administrator ticks, of any level, for example
only reading the audit log or only making backups; managing users and roles always stays with `admin`. Every user sees
only what their role grants and changes their own password, theme and language on the "My profile" page (from the user's
menu), the password after typing the current one. Users are managed with the program's commands, in the terminal as an
administrator: `docker exec -i <container> aquarium new user <name> --role admin` creates a user (the password is asked
twice, or read from one line of standard input), `dir user` lists them, `edit user <name> --role <role>` gives one
another role from its next request on, `edit password <name>` replaces a forgotten password and signs the user out
everywhere, `del user <name>` deletes one, never the last administrator. `dir role`, `type role <role>`,
`new role <role> --like <role> --allow '<command>,…'`, `edit role <role> --allow … --deny …`, `ren role` and `del role`
manage the custom roles; a role that users still have stays. With `terminal` this is how the first user is created. In
the web interface and the API these commands need the signed-in user's password again, which counts for five minutes;
wrong attempts wait like failed sign-ins, and the waits are kept in the database, across restarts and for every process.
`manage` runs only Django's maintenance commands `migrate`, `showmigrations`, `check` and `clearsessions`; every other
one, `createsuperuser` and `changepassword` too, is refused with the command to use instead. Users, sessions and the
sign-in throttle are kept in the core database, whose migrations run at the start, after a backup.
<!-- aquarium:begin block two-factor -->

With two-factor sign-in, a user sets up their second factor in the web interface: `new two-factor` shows a QR code
for an authenticator app, `edit two-factor --code <code>` switches it on with the first code and shows ten recovery
codes once. If a device is lost, `docker exec <container> aquarium del two-factor <name> --yes` switches the user's
second factor off. On the sign-in page, such a user types the code of their app, or one of the recovery codes, after
the password; wrong codes wait like wrong passwords, and the right password does not start their count again.
`web.two_factor_admins` makes it mandatory for administrators: one without a second factor sets it up on the sign-in
page right after the password, before the first session (QR code, first code, recovery codes). The secret is encrypted
with the key that signs the logins: after a restore without that key (`web.backup_key` off) on a new computer, the
second factors are off (`two_factor_unreadable`) and the users set them up again.
<!-- aquarium:end block two-factor -->
<!-- aquarium:begin block user-secrets -->

What the program signs in with at another service for a user, that user stores on the page "My access data" of their
profile: the login name and the password, token or key. Everyone sees and changes only their own, administrators too;
the secret is never shown again. In the terminal, `docker exec -it <container> aquarium edit user-secret <name> --user
<user>` stores it for a user and `del user-secret` removes it. A deleted user takes theirs along. After a restore on
another computer without the key that signs the logins (`web.backup_key` off), the page asks to store them again
(`vault_entry_unreadable`).
<!-- aquarium:end block user-secrets -->

On the page **Events** (administrators), a filter narrows the recent events by text and level as you type; the counts
and the table follow at once. The app switches between its views without loading a new page; a link to a view, or a
reload, opens that view.

**Commands** in the app's bar, or Ctrl+K (⌘K on a Mac), open a search over the app's views and the commands they offer;
the arrow keys choose, Enter opens. `?` shows every keyboard shortcut. The sun, moon or screen icon chooses the
theme: light, dark, or as the device is set. The choice belongs to the user and follows them to every browser and
every page after signing in; the sign-in, error and maintenance pages show the theme the app showed last in that
browser, else the device's. In the terminal `set ui.theme dark --user <name>`
sets it.

When the program cannot be reached, for example during a restart, the app says "No connection to the program –
reconnecting …" and asks again, first every two seconds, then less often; once the program answers, the app loads its
data again, without reloading the page, so nothing typed is lost. While a backup is being restored, the app says so
and comes back by itself once the restore is done. When the program runs a new version, the app says so and loads it
only when you click **Reload**.
<!-- aquarium:begin block installable-app -->

### Installing the app

The program can be installed as an app with its own window and icon. How far a browser goes depends on HTTPS, which a
reverse proxy in front gives the program ([installation.md](installation.md#reverse-proxy-and-https); the proxy belongs
in `web.trusted_proxies`). Through such a proxy Chrome and Edge install it as a real app, with its service worker:

| Browser | Over HTTPS, or on `localhost` | Over plain HTTP |
| --- | --- | --- |
| Chrome, Edge (Windows, macOS, Linux, ChromeOS) | the install icon in the address bar, or menu → "Install …"; the app opens in its own window, its shortcuts are in the icon's menu | menu → "Cast, save and share" → "Create shortcut", with "Open as window" |
| Chrome on Android | menu → "Install app" or "Add to home screen" | menu → "Add to home screen", a bookmark that opens in the browser |
| Safari on macOS | File → "Add to Dock" | the same |
| Safari on iPhone and iPad | Share → "Add to Home Screen" | the same |
| Firefox | on Android menu → "Add to home screen"; on the desktop not every version installs apps | on Android the same, as a bookmark |

Over HTTPS, or on `localhost`, the app registers a service worker at every visit, installed or not: it keeps the app's
own files, so the app opens without a connection and says that the program cannot be reached; it never keeps data, the
sign-in or the error pages, so signing out leaves nothing behind. A new version waits until you click **Reload** in the
app. The app never sends push messages; for messages to the phone use the notifications
([configuration.md](configuration.md)). If the block is removed later, a browser that installed the app removes its
service worker by itself at its next visit. Below a path of a shared host name (`web.base_path`) the installed app and
its service worker belong to that path.
<!-- aquarium:end block installable-app -->
## See also

- [installation.md](installation.md): volumes, secrets, updates and the way back, other systems, the reverse proxy.
- [troubleshooting.md](troubleshooting.md): every known problem with what helps, and the limits.
- [configuration.md](configuration.md): every setting named here, with its default.
- [backup.md](backup.md): backups, also before an update.
- [security.md](security.md): the threat model and its known limits.
- [cli.md](cli.md): every command with its exit codes.
- [README.md](README.md): every document with one sentence.
