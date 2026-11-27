# Operations

How to run the program: its volumes, updates and the way back, a new computer, other systems and Unraid, what it
logs, its exit codes, its health, its emergency modes and what to do when something goes wrong. How it is built:
docs/architecture.md.

## Logs

The program logs to stderr. `docker logs <container>` and the log views of Unraid, TrueNAS and Portainer show it.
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
answer that still flowed, which the Steward continues on another worker. Commands show warnings and above on stderr, `-v` adds `info`, `-vv`
adds `debug`, `-q` shows errors only. `serve` logs at `log.level`. Secret values never
appear in the log.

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
| `account_deleted` | info | a user was deleted with `del user`: `user`, `signed_out` | |
| `account_cleanup_failed` | error | a module's cleanup hook failed after `del user` deleted an account and retired its name; the remaining cleanups still ran, and this one stays due: the worker's upkeep runs it again until it ran (logged once per process), and `status` shows it until then; notifies by default: `user`, `cleanup`, `detail` | |
| `account_role_changed` | info | a user got another role with `edit user`: `user`, the old role `before`, the new `role`; it runs what the new role grants from its next request on | |
| `role_created` | info | an own role was created with `new role`: `role`, the number of its `commands` | |
| `role_changed` | info | `edit role` changed what an own role grants: `role`, the commands `allowed` and `denied`, each separated by commas | |
| `role_renamed` | info | an own role got a new name with `ren role`: the old `role`, the new one `renamed_to`; its users keep it | |
| `role_deleted` | info | an own role that no user had was deleted with `del role`: `role` | |
| `two_factor_enabled` | info | a user switched their second factor on: `user` | <!-- aquarium:block two-factor --> |
| `two_factor_disabled` | info | a second factor was switched off with `del two-factor`: `user` | <!-- aquarium:block two-factor --> |
| `two_factor_unreadable` | warning | a second factor cannot be decrypted, after a restore without the key that signs the logins (`web.backup_key`); it counts as off and the user sets it up again: `user` | <!-- aquarium:block two-factor --> |
| `recovery_code_used` | info | a user signed in with a recovery code: `user`, `left` | <!-- aquarium:block two-factor --> |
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
| `data_pruned` | info | the clean-up removed what the program keeps only for a while (DAT-17): counts of `events`, `audit`, `request_answers` (stored answers of requests by their ID), `job_output`, `jobs`, `leftovers` (temporary files of killed processes on `/config`), `part_files` (part files of interrupted writes on `/data` and in the external folders, a day old), `uploads` (unfinished uploads), `file_cache` (its oldest entries beyond `cache.files_max_mb`) and `sessions`, `account_cleanups` (cleanups of deleted accounts that were still due and ran now), `mcp_clients` (clients nobody allowed within a week), `oauth_rows` (expired OAuth tokens, codes and rotated refresh tokens; the name avoids "token", which the log masks), `approvals` (ended requests of the example module, a week after their time was over; waiting ones whose time is over are marked expired first), and of the waiting backups and exports it `delivered` | |
| `data_capped` | warning | the clean-up removed the oldest rows of a table beyond its number bound (`log.events_keep_max`, `log.audit_keep_max`, `jobs.keep_max`), before their days were over, because a flood filled it: `table` (`event`, `audit` or `job`), `removed` and `most`; for `audit` it is the notice that entries of the security trail went | |
| `audit_failed` | error | the core database refused an audit entry outside the transaction of its change (the command line, a job, a call that failed, a change outside both databases, or moving the entry of a change of the program database out of `program_audit`); the process keeps the entry, or leaves it in `program_audit`, and writes it again every five seconds. Logged once, until every entry is written; notifies by default: `command` (the first), `detail`. In a request that changed the core database the entry is part of the change: the request fails and changes nothing | |
| `audit_lost` | error | an audit entry the core database refused could not be written before its process ended, did not fit among the 1 000 a process keeps, or was refused for itself (a constraint it breaks, so it would be refused every time): the whole entry is here instead, `at`, `actor`, `way`, `command`, `arguments` (secrets masked), `exit_code`, `error`, `changes`, `access`, and for one refused for itself `detail`; a staged entry of a change of the program database that can no longer be read is logged with its text as `entry` and `detail` `unreadable`, and removed; notifies by default | |
| `event_spool_dropped` | warning | a process that writes no database (`serve`, the Watcher, the Scribe, a Steward) kept its events in a spool file in memory, and nobody took them for a long time (a restore that lasts, a database that stays locked): the file is full at 2 MiB, the newer events were dropped, `dropped` says how many and `spool` which file; the process also wrote `event_spool_full` on its error output when it began; the same event with `spool` `queue` comes from a process with a database that held more than 2 000 events in memory, during a restore or while the database refused them, and dropped the newer ones; a refusal it writes as `event_table_failed` on its error output, once until a write succeeds again | |
| `followup_failed` | warning | a write that follows the commit of a request (such as when an access was last used) failed; the change itself stands: `detail` | |
| `request_repeated` | info | the Steward sent a request again that had already committed; it got its stored answer and changed nothing twice: `request_id` | |
| `request_conflict` | info | the commit of a request or an MCP tool call lost against another writer; it was rolled back and answered 503, the Steward sends it again with the same request ID: `call` (such as `POST /api/v1/…` or `mcp <tool>`), `tables` (what it wrote, `database.table`) | |
| `request_two_databases` | error | a request or an MCP tool call wrote the core database besides a change of the program database; an error of the program, the second commit could fail after the first: `call` | |
| `upkeep_failed` | warning | the regular upkeep of the databases failed; the worker process tries again later: `detail` | |
| `executor_failed` | error | a round of the job executor failed, for example on a database that stayed locked; the next round tries again, with the traceback under the error ID | |
| `metrics_failed` | warning | a process could not write its counters for `/metrics`; it keeps them and writes them with the next ones, five seconds later. Logged once, until a write succeeds again: `detail` | |
| `call_counts_failed` | warning | a process could not write the counts of the API calls into the core database; it tries again in five seconds, and the counts stay in Halo 2, the rack cache, meanwhile. Logged once, until a write succeeds again: `detail` | |
| `cache_failed` | error | the cache the processes share (`/run/aquarium/cache`) could not be read or written; the request or command fails, the program never works without it: `file`, `detail` | |
| `cache_nearly_full` | warning | the rack cache holds `used` bytes, at least 80 % of the `most` it may hold (half its tmpfs `tmpfs`); once full, it drops the entries used least long ago. Logged once, again after it fell below 70 %. Give `/run/aquarium` more room if it stays there (`size=33%` is a third of the host's memory) | |
| `cache_entry_refused` | warning | the rack cache held an entry the program never writes, such as a pickled one; it was removed without being read, and the value is built anew from the database. Someone with write access to the cache folder put it there: `file`, `detail` | |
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
| `tools_not_recorded` | warning | the tool directory could not be written, for example because `/config/documents/system.tinydb` is damaged; `status` shows the last record: `error` | |
| `documents_not_written` | warning | the Scribe could not write a file of documents, for example because it is damaged or `/config` is full; the processes whose changes it held get the error; an error of the Scribe itself is logged as error with its stack: `group`, `error`, `changes` | |
| `scribe_started` | info | the Scribe, the one writer of the program's documents, takes changes on its socket: `socket` | |
| `backup_created` | info | a backup was created: `backup`, `reason`, `files`, `size`, `removed`, `waiting` (it waits on `/config` for `/data`) | |
| `backup_failed` | error | a backup failed: `backup`, `reason`, `error` | |
| `backup_dropped` | warning | a backup that waited on `/config` for `/data` was removed, because more than `backup.keep` waited and it was the oldest: `backup`, `keep` | |
| `backup_restored` | info | a backup was restored: `backup`, `files`, `safety_backup` | |
| `backup_other_key` | warning | a restored backup was signed by another key than this installation's (`backup.signature: soft`): `backup`, `fingerprint`; expected after setting up anew, otherwise a sign that someone changed it | |
| `outbox_waiting` | warning | a backup or export made on `/config` could not be delivered to `/data` yet, for example while a NAS share is away; the worker tries again in its clean-up round: `kind`, `file`, `detail` | |
| `outbox_delivered` | info | a waiting backup or export reached `/data` and was read back: `kind`, `file` | |
| `upload_started` | info | an upload began (`transfer`): `upload`, `purpose`, `size`, `user` | |
| `upload_finished` | info | an upload was complete and its purpose took the file: `upload`, `purpose`, `size`, `user`, and `sha256` when the purpose wrote the file through the file gateway | |
| `upload_failed` | warning | the purpose refused a complete upload, for example a file that is no backup; the file is removed: `upload`, `purpose`, `error` | |
| `upload_cancelled` | info | an upload was cancelled in the browser, or the clean-up removed one that got no piece for `transfer.unfinished_hours`: `upload`, `purpose`, `reason` | |
| `download_started` | info | a download began (`transfer`), also a continued one: `purpose`, `file`, `start`, `size`, `user` | |
| `list_exported` | info | `export <object>` wrote a list as a CSV file to download: `list`, `rows`, `file`, `user` (empty in the terminal) | |
| `notification_failed` | warning | a notification could not be sent: `title` | |
| `password_changed` | info | the password of the user `user` was set, wherever it was set; `signed_out` other sessions of the user ended | |
| `web_started` | info | `serve` answers on `port` (and with access from outside MCP on `mcp_port`); `cores` and `quota` as measured, `workers` started (2), `most_workers` the cores allow (one per core), `threads` per worker at most, `steward_requests` the web's Steward holds at once by the memory (a tenth of it, 8 MiB each, 32 to 256; with access from outside `mcp_steward_requests` for MCP's, a fortieth, 8 to 64; the memory regulator keeps what they may hold free), `cache_tmpfs` the size of the rack cache's tmpfs and `rack_cache_most` what the cache may hold of it (half) | |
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
| `watcher_process_ended` | warning | a registered process ended without its clean exit, killed or crashed; the Watcher probes the database at once; a web worker `serve` drained and ended is not reported: `pid`, `command`, `net` (`pidfd`, `look`, `start`), `memory` (the kernel's OOM killer ended it: its `oom_kill` count rose; the Stewards then count no step towards a poison request), `stacks` of a crash | |
| `watcher_frozen` | error | the database did not answer the Watcher's probe in time; it ends every registered process, their owners start them again: `reason`, `processes`, `generation` | |
| `watcher_recovered` | warning | the database answers again after a freeze: `seconds`, `generation` | |
| `watcher_failed` | error | the database froze too often within ten minutes (`freezes`, `seconds`); `serve` stops, Docker's restart policy takes over | |
| `watcher_request_stuck` | error | a request or command ran beyond its limit; the Watcher logged the stacks of its process and ended exactly that one, the Steward sends it again: `request_id`, `pid`, `seconds`, `limit`, `halted` (the process froze: stopped by a signal, or it wrote no stacks when asked; no fault of the request, it does not count towards a poison request), `graced` (it ran on through the grace of 5 s the Watcher gives every overdue request after it ended a frozen process, as a request may wait behind the write lock the frozen one held), `stacks` | |
| `watcher_unhealthy` | warning | a Granian no longer answered over its socket, and the Steward got neither new answers nor bytes of answers from it; the Watcher ended it with its workers, `serve` starts it again; a worker `serve` drains is never ended so: `child`, `pid`, `failures` | |
| `watcher_lifetime_ended` | warning | a web worker's Granian ran longer than 25 hours, an hour beyond its usual renewal, which the load held back; the Watcher ended it with its workers, also while answers flowed, `serve` starts it again and the Steward continues those answers on another worker: `child`, `pid`, `hours` | |
| `watcher_orphan_ended` | warning | a web worker lived on after its Granian was killed; the Watcher ended it, `serve` had started a new Granian already: `pid`, `parent` | |
| `watcher_complaint` | warning | a Steward's request waits long; the Watcher probes at once: `door`, `request_id`, `seconds` | |
| `watcher_probe_failed` | warning | the database probe answered with an error, no freeze: `check`, `detail` | |
| `watcher_probe_late` | warning | the database probe did not answer in time while the memory is under pressure; only a second late probe in a row counts as a freeze: `detail`, `memory_pressure` | |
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
| `outgoing_call` | info | a call to a service outside the program answered (UI-20): `connection`, `method`, `path` without query string, `status`, `ms`, `attempts`, and `bytes` for a streamed transfer (logged when the stream ends); never a header, the body or the secret | <!-- aquarium:block external-connections --> |
| `outgoing_failed` | warning | a call to a service outside the program failed: the same fields (with `bytes` if a stream failed after starting) and `failure` (`status` for an error status, otherwise the kind of error) | <!-- aquarium:block external-connections --> |
| `connection_created` | info | an administrator created a named connection for a `multiple` need with `new connection`: `connection`, `need`, `address`, `auth` | <!-- aquarium:block external-connections --> |
| `connection_changed` | info | an administrator set a connection with `edit connection` (`need`, `address`, `auth`) or its secret (`secret=set`, never the secret): `connection` | <!-- aquarium:block external-connections --> |
| `connection_deleted` | info | a connection's values and secret set in the app were forgotten or a named instance was deleted: `connection`, `need` | <!-- aquarium:block external-connections --> |
| `connection_secret_unreadable` | warning | a secret kept in the app cannot be decrypted, after a restore without the key that signs the logins (`web.backup_key`): `owner` (`connection:<name>` or `webhook:<name>`); set it again | <!-- aquarium:block external-connections --> |
| `webhook_created` | info | a webhook was created: `webhook`, `address`, `events`; never its secret | <!-- aquarium:block external-connections --> |
| `webhook_deleted` | info | a webhook was deleted with its deliveries: `webhook` | <!-- aquarium:block external-connections --> |
| `webhook_delivered` | info | a delivery reached its webhook: `webhook`, `event`, `delivery` (the `webhook-id`), `status`, `attempts` | <!-- aquarium:block external-connections --> |
| `webhook_failed` | warning | a delivery failed after its last try: `webhook`, `event`, `delivery`, `status`, `error`, `attempts`; it can notify itself | <!-- aquarium:block external-connections --> |
| `retry_scheduled` | info | a call to the outside failed for a moment and is tried again: the working data on a share, the external database, a notification or an external program; with `call`, `attempt`, `seconds` (the pause) and `cause` (the kind of error). Whoever gives up logs its own warning or error | |
| `external_message` | any | a message from a library, with `logger` and `msg` |

## Jobs

Every long-running command is a job in one queue in the core database: `backup`, `verify`, `restore`,
`export <object>`, `undo job` and batch work started with `run <task>`. The worker process of `serve` runs each job in a process of its
own; a job that runs longer than the time limit of its command is stopped and says so. How many run at a time follows
the machine, at most 8: a job starts when the cores the web does not use, the memory and the CPU and I/O pressure of
the container leave room for what earlier runs of its command needed; with nothing running the next job always starts.
`JOBS_MAX_PARALLEL` may lower the most (Capacity, below). `restore` runs alone.
The slots are shared fairly: interactive work before schedules, then the user with the fewest running jobs, taking
turns; one user alone gets every slot. In the memory emergency mode new jobs start one at a time, at its last stage
not at all. An identical job of the same user who still waits takes a second call instead of a new job. `backup`
and `verify` that fail with exit code `4` (an outside tool or target) are tried twice more, after 1 and 5 minutes;
`type job` lists the failed attempts and what the job's process used: while it runs the share of a core and the
memory of its process tree now (measured every 5 seconds), once it ended the average share and the peak; the job and
status pages show the same, and the jobs page the jobs of the last day on the lanes of the slots in use at a time. An
user stops only their own jobs; administrators and the terminal stop every
job. The CLI queues the command and waits for its job: it shows the result and ends
with the exit code as if the command ran at once, and Ctrl+C stops the job. Without `serve`, the CLI starts the job
process itself. Before the core database is at the program's version, `backup`, `verify` and `restore` run at once,
so that a roll-back after a failed update always works. Through the API, a long-running command answers `202` with its
job (docs/api.md).

Batch work saves its progress about every two seconds; how many items it works on at a time follows the measured
throughput. `stop job <id>` lets it finish the items it is
working on and save its state, and takes a waiting job out of the queue; `cont job <id>` puts it back,
`retry job <id>` also repeats the failed items. At `docker stop` every running job gets `jobs.shutdown_grace` seconds
to end, then it is killed; it counts as `interrupted`, and a job of a command that may run again (`backup`, `verify`,
`export <object>`, `undo job`, `run <task>`) is queued again at the next start. A job whose process ended otherwise, for example
after a crash, also shows as `interrupted`; `run` of the same task names it. `dir job` lists the jobs, `type job <id>`
shows one with its failed items or its error. A job with failed items ends with the exit code of its worst failure
(`1` before `4` before `5`), a stopped one with `130`. `compose.yaml` gives a stopping container 60 seconds.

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
at first (docs/backup.md). A failed run logs `schedule_failed` and notifies.

## Volumes

The container needs two volumes. `/config` holds the program's own data and must be local: on a network share the program
refuses to start (on Unraid the cache pool under `appdata`). `/data` holds the backups and your working data
(docs/data.md) and may be a NAS share; put it on another disk than `/config`, so that the backups survive that disk.

`/data` is required: the program does not start without it. Its folders are fixed by the program
(`data.folders`, docs/data.md); `backups/` is always there:

```text
/data
├── .aquarium      the identity of this data volume
├── backups/       the signed backups of /config
├── exports/       exported and uploaded settings documents
├── files/         your working data
└── originals/     copies of files before a job changed them, for undo job
```

The first start sets up an empty `/data`: a marker file `.aquarium` in it, which holds its identity, and one in
each folder. `/config/data.id` records which data volume the config volume belongs to. At every start the program refuses, with a
message that names the folder, a data volume that is not mounted (`data_volume_not_mounted`: the share is missing, and the
program would otherwise write into the container), not writable for the container's user (`data_volume_not_writable`),
holds files but no marker, has a folder without its marker (`data_volume_marker_missing`), or is another data volume than the
config volume belongs to (`data_volume_changed`). After a deliberate move to a new data volume, start once with
`ACCEPT_NEW_DATA_VOLUME=true`; the program then takes it (`data_volume_accepted`). A new installation on the same data volume
finds the backups there (docs/backup.md).

The image runs as user `10001` in group `0`, and with any other user ID as well (`--user`); no entry point changes
owners as root. Named volumes need nothing: their folders belong to group `0`, and the program creates everything
group-writable. On folders of the host (bind mounts), the user the container runs as must own them, or its group
must: on Unraid, whose shares belong to `nobody:users`, set "Extra Parameters" to `--user 99:100`.

A backup is made whole on `/config` first, in `/config/outbox/`, and only then copied to `/data/backups` and read back;
the newest one stays on `/config` as a local copy (docs/data.md). So `/config` needs room for the data about three
times over: the snapshot, the new archive and the local copy, less after compression. A backup checks the free space
first and stops with `config_volume_full` before it copies anything. While `/data` cannot be reached, a backup waits in
the outbox (`outbox_waiting`) and the worker delivers it as soon as `/data` is back. At most `backup.keep` backups
wait there: a further one removes the oldest waiting one (`backup_dropped`), so plan room for that many archives if
`/data` may stay away for long.

## Secrets with Docker Compose

Every secret the program reads (docs/configuration.md, Secrets) is a file at `/run/secrets/<name>`. With Compose,
write it into `.secrets/<name>` beside `compose.yaml` (Git and the image build ignore that folder) and name it twice in
`compose.yaml`, at the service and once at the end, for example `backup_password`:

```yaml
services:
  app:
    secrets:
      - backup_password

secrets:
  backup_password:
    file: ./.secrets/backup_password
```

Without Swarm, Docker mounts the file as it is: it must be readable for the container's user (`chmod 644`), and the
folder `.secrets/` closed to other users of the host (`chmod 700`). After changing a secret, restart the container
(`docker compose restart app`). A secret without its file counts as not set. On Unraid, add each file as a path
(Unraid, below).

<!-- aquarium:begin block external-db -->
## External database

The program's own external database (docs/data.md) is switched on in `.env` (copy `.env.example`):

- **With the PostgreSQL server of `compose.database.yaml`:** `COMPOSE_FILE=compose.yaml:compose.database.yaml`,
  `COMPOSE_PROFILES=postgres`, `DB_HOST=db`; `DB_NAME` and `DB_USER` name the database and its user, which the
  server creates at its first start. The server runs with the program, without a published port, in a network of its
  own, and keeps its data in the volume `database`.
- **With a server you already run:** only `COMPOSE_FILE=compose.yaml:compose.database.yaml` and `DB_HOST`, `DB_PORT`,
  `DB_NAME`, `DB_USER` of that server. Give the program a user of its own that owns its database, never a
  superuser.

The program migrates its tables at every start. With `DB_MIGRATE=command` it leaves that to an administrator's
`migrate external` and refuses to work on tables of an older version until then.

The password reaches the program in one of two ways; both are fine, choose one:

- **As a file**, the Docker secret `db_password`: with Compose write it into `.secrets/db_password`. Docker mounts it
  as it is, so the file must be readable for the containers (`chmod 644`) and the folder `.secrets/` closed to other
  users of the host (`chmod 700`). On Unraid and in Portainer, add the file as a path to `/run/secrets/db_password`,
  read only (docs/configuration.md, Secrets). `docker inspect`, the container's template and its processes never
  show it.
- **As the variable `DB_PASSWORD`**, in the field of the system where the container's variables are set (Unraid's
  template, the stack or app in Portainer, TrueNAS, Synology or CasaOS). One field and done, as with many programs;
  `docker inspect` and the stored template show it. With Compose, `DB_PASSWORD` goes into `.env` (the only secret
  `.env` may hold; `chmod 600 .env`, never commit it), and `compose.database.yaml` takes it as its comment shows:
  `DB_PASSWORD: ${DB_PASSWORD:?set DB_PASSWORD in .env}` for the program, `POSTGRES_PASSWORD` the same for the
  server, the secret `db_password` removed.

The file wins when both are set; an empty variable counts as not set. Set the other variables (`DB_HOST`, `DB_PORT`,
`DB_NAME`, `DB_USER`) in the same place on systems without `.env`.

Each process of the program (the web workers, the worker process, every job process) keeps up to
`external_db.pool_size` connections open and opens up to `external_db.max_overflow` more for a moment. All of them
together may reach processes × (`pool_size` + `max_overflow`); keep that below the server's `max_connections`
(PostgreSQL: 100 by default), with room for other clients.

While the database cannot be reached, the program runs on: `status`, the status page and `/metrics` name it, `health`
stays healthy, and only the commands that need it fail (`external_db_unavailable`, exit code `4`). A backup needs it
(docs/backup.md): start the database before an update, so that the backup before the update can export it. Each
backup also needs room on `/config` for the export of the database's tables.

<!-- aquarium:end block external-db -->
## Updates

**Updating.** Start the new image as a new container on the same volumes. With the `compose.yaml` of this repository,
which builds the image, fetch the new version of the source and run `docker compose up -d --build`; with a Compose file
that names a published image (`image: ghcr.io/<owner>/<program>:<tag>`), `docker compose pull` and
`docker compose up -d`. On Unraid, change the version in the field Repository and press "Apply" (Unraid, below). Any
other tool that replaces the container works as well; give the old container time to end (`--stop-timeout 60`, as
`stop_grace_period` in `compose.yaml`), so that a running job saves its state. The program needs nothing else: it
notices the new version itself at its start.

**What happens.** The new version starts on the config volume of the previous one. It compares its version with the
one in `/config/program.version`, makes a backup with the reason `update` (docs/backup.md, Before an update), and then
migrates (event `update_started`); the external database is migrated last, under the same guard (docs/data.md). Because
the previous container ended cleanly, that backup holds exactly the state before the update.

**When an update fails.** If a migration fails, the databases are put back as they were (`update_rolled_back`, which
notifies), and `serve` keeps running in an emergency mode (`update_failed_mode`): every request gets 503 with a page
that names both versions and the backup, `health` reports unhealthy, and every command stops with exit code `6`. Put
the previous image back; its data is unchanged, nothing needs to be restored. Starting the new version again tries the
update again, without a second backup.

**Going back after a successful update.** The previous version refuses data that a newer one migrated: its container
stops with exit code `6` at each start and serves nothing. Stop it, and restore the backup the update made, named after
the previous version (`myprog-1.3.2-backup-….tar.gz`), with the previous image in a container of its own on the same
volumes; `restore` reads data of any version. With Compose: `docker compose run --rm app restore <name>`; otherwise
`docker run --rm -it -v <config>:/config -v <data>:/data <previous image> restore <name>`. Then start the previous
version as usual. Everything changed since the update is lost with it.

## A new computer

To move the program, or after the loss of `/config`: start the image on an empty `/config` and the same `/data`. As
long as there is no user, the setup page offers, after the one-time code from the container log, to restore one of
the backups in `/data/backups`, or one uploaded in the browser; then you sign in with the restored users
(docs/backup.md, Restoring into a new installation). An empty `/config` takes the data volume it finds; the restore
keeps that record. Settings from environment variables and
Docker secrets are not in a backup: set them on the new computer as before. Without the Docker secret
`backup_signing_key` the new installation has a new key, and with `backup.signature: strict` it asks you to confirm
the fingerprint of the old one.

## Checking a computer

`scripts/doctor` checks a computer before the first start, on the host, not in a container. It covers Linux (Debian,
Ubuntu, Fedora, Arch and their relatives), Windows with WSL2 and macOS with a Linux VM. The kernel, the architecture,
the memory and the clock come from the Docker engine, since on macOS and with Docker Desktop the containers run in a VM
and the VM is what counts. Every line says `ok`, `note`, `warning` or `failed`, with the fix for this system below a
warning or a failure; it exits with `1` only when a check failed.

| Check | Fails or warns when |
| --- | --- |
| the system | WSL1, or Windows without WSL: it stops at once and names the way to WSL2 |
| Git, Docker, Compose, buildx | one is missing, Docker is Podman, or the engine does not answer (no rights, not started); the fix names the packages of the distribution |
| kernel | older than 5.3, which the Watcher needs (failed) |
| architecture | the engine is neither x86-64 nor ARM64 (failed); the engine differs from the computer, so the images run emulated (warning) |
| memory | the engine has less than 1 GiB: below it, the program does not run stably (failed) |
| clock | the engine's clock is more than 5 seconds off the computer's, or under WSL off Windows' (warning) |
| space | less than 10 GiB free for the project, 30 GiB for the Docker engine, 40 GiB when both share one file system (warning) |
| notes | the license of Docker Desktop or OrbStack, rootless Docker, SELinux in Docker, a project on a Windows drive under WSL |

## Running on another system

Every system that runs containers (a NAS, Portainer, CasaOS, plain Docker) needs the same settings, only in its own
fields:

| Setting | Value |
| --- | --- |
| Image | the program's image with a fixed version, for example `ghcr.io/<owner>/<program>:1.4.0`, never `latest` |
| Command | none: the image starts the web interface and runs the jobs and schedules itself; no scheduler of the host is needed |
| Port | container port `8080` to a free port of the host |
| `/config` | a folder on a local disk of the host, never a share (Volumes, above) |
| `/data` | a folder or share for the backups and your working data, best on another disk than `/config` |
| User | the user ID and group ID that own both folders, if the system sets one (for example `99:100` on Unraid, `568:568` for the apps of TrueNAS SCALE) |
| `TZ` | your time zone, for example `Europe/Berlin` |
| Secrets | each one as a read-only file at `/run/secrets/<name>` (docs/configuration.md, Secrets) |
| Stop timeout | 60 seconds, so that a running job may end and save its state |
| tmpfs `/run/aquarium` | `size=33%` with the mode 1777, as `compose.yaml` mounts it: the cache every process shares; the size is only a ceiling, a third of the host's memory, which the kernel measures at each start and which reserves nothing (the memory regulator gives the cache at most half of it), at least 64 MiB; the program does not start without it (`cache_not_tmpfs`) |
| Shared memory (`shm_size`) | `1g`, as `compose.yaml` sets it: the database engine maps the files its processes share into `/dev/shm`; a ceiling that reserves nothing. Docker's own 64 MiB are too little: the program does not start below the files of three databases whole (`shm_too_small`) |
| Caps | `WEB_WORKERS_MAX` and `JOBS_MAX_PARALLEL`, optional and empty (Capacity and memory, above) |
| Health check | keep the one of the image; the system then shows whether the program is healthy |

The systems that take a Compose file take the settings as `compose.yaml` writes them, with `image:` and the fixed
version instead of `build:`:

| System | Where | Specifics |
| --- | --- | --- |
| TrueNAS SCALE | Apps → Discover Apps → Custom App → Install via YAML | host paths below a dataset, `/mnt/<pool>/…`; user `568:568` (`apps`), which must own the datasets |
| Synology | Container Manager → Project → Create | host paths below `/volume1/docker/<program>/` and a shared folder; user: the IDs of a DSM user (`id <user>`); Container Manager creates no folder, so create the folders of `/config` and `/data` first |
| Portainer | Stacks → Add stack | the variables in the stack's environment, as there is no `.env` |
| Unraid | below | |

**Memory limit.** A container may get a limit for its memory (`mem_limit` in Compose, `--memory` on Unraid under
"Extra Parameters"). With a limit, the memory regulator keeps the program within its own share and gives back what the
caches hold first (Capacity and memory, below), and if the memory still runs out, only a process of this container
ends and the program restarts it; the other containers notice nothing. Without a limit, the program measures against
what it uses and what the host has available, so it yields to the other services early, but when the machine runs
out, the system may end any of its processes, another container included. A limit that is too low keeps the program in its emergency mode or ends large jobs: if you set one, take
the peak that `docker stats` shows under normal use and add half of it.

## Unraid

The program runs as one container from the Docker tab ("Add Container"):

| Field | Value |
| --- | --- |
| Repository | the program's image with its version, for example `ghcr.io/<owner>/<program>:1.4.0`; for an update, change the version here and press "Apply" (a fixed version never shows "update ready") |
| Network type | `bridge` |
| Port | container port `8080` to a free port of the server |
| Path `/config` | a folder on the pool by its own path, `/mnt/cache/appdata/<program>`; never `/mnt/user/…`, whose FUSE file system the program refuses for `/config` (`config_volume_fuse`), and never a share of another server |
| Path `/data` | a share, for example `/mnt/user/<program>`, on another disk than `/config`, so that the backups survive that disk |
| Extra Parameters | `--user 99:100`, so that files on the shares belong to `nobody:users`; `--tmpfs /run/aquarium:size=33%,mode=1777`, the cache every process shares, without which the program does not start (the size is a ceiling, a third of the host's memory, at least 64 MiB); `--shm-size 1g`, the shared memory of the database engine (a ceiling as well); `--stop-timeout 60`, so that a running job may end and save its state before the container stops (Docker waits only 10 seconds otherwise) |
| Variable `TZ` | your time zone, for example `Europe/Berlin` |
| Variable `WEB_ALLOWED_HOSTS` | the server's name, for example `tower.local`, if you open the program by name |
| Variables `WEB_WORKERS_MAX`, `JOBS_MAX_PARALLEL` | optional caps among the advanced settings, empty by default (Capacity and memory) |

Unraid knows no Docker secrets. Put each secret into a file on the server, readable only by `root` and the container's
user, and add it as a path to `/run/secrets/<name>`, read only (docs/configuration.md, Secrets). The container's log
(the icon's menu → Logs) shows the one-time code of the first setup.

## Health check

`health` checks that `/config` is writable, `/data` is still the data volume of the config volume (`data_volume`: it reads the
marker files and writes nothing, so a NAS share that dropped out shows here before the next backup fails), the
settings can be read, every child of `serve` runs (`processes`: the web workers, the worker process, the Stewards and
the others; a web worker being drained counts neither way) and the web's Steward answers `/health` over HTTP within two
seconds (`web`), so that a web that runs but hangs counts as unhealthy too. It prints `healthy`, or `unhealthy` with the failed checks, and exits with `0` or `1`; if the program
cannot even start, the failed check is `start`. Each external folder (`external_paths`) has its own check named after it,
`external:<name>`: it is shown, but the program stays healthy without it, and `health` names it as not reachable. While `serve` starts it is unhealthy; Docker's start period covers that.
The container runs it as its Docker `HEALTHCHECK`. `/health` in the web runs the same checks without `web`.

## Status

`status` shows version, platform, language, whether log files are on, and the free space of `/config`, `/data` and each external path.
It warns when `/data`, which holds the backups, is on the same disk as `/config`, and shows what `/config` holds, largest first.
It names each deleted user whose module cleanups have not all run yet, with the cleanups still due (`cleanups_due` in
`status --json`): `del user` names the cleanups that run after the deletion, and one that fails stays due until the
worker's upkeep ran it. Who is no administrator sees the cleanups without the user name. Then the web server and the Regulator (Capacity and memory, below):

- the usable cores and the CPU quota; the web workers now and their range (2 to one per core, or fewer with
  `WEB_WORKERS_MAX`), the threads per worker at most and of all workers now; the jobs at most at a time (the program's
  limit, or `JOBS_MAX_PARALLEL`),
- the state of the capacity regulator (steady, waits for a new web worker, drains one, CPU full …) and its last step
  with the reason,
- the memory in use against the limit with its pressure, what the caches hold against the budget the memory regulator
  allows, the ceiling of the tmpfs `/run/aquarium` and what Halo 2, the rack cache, may hold of it, and the stage of
  the memory emergency mode,
- how many requests the web's Steward (and MCP's) holds at once by the memory, the shared memory `/dev/shm` in use,
  the rack cache with its entries, the Scribe's waiting and failed changes, and the processes the Watcher watches with
  those that ended without a clean exit,
- the last 24 hours, measured once a minute while `serve` runs: the memory at most, the highest stage of the emergency
  mode, the most jobs at once and the requests; and the jobs that ended in that time.

Without `serve` it shows what the cores allow. `status --json` and `GET /api/v1/status` give the same, with the web
server under `server`.

Before the web server it shows what the last start recorded (`docs/data.md`, Documents): the versions of Django and
Granian and the base image of the program's image, then every external program with its version, its path and whether
it is ready, missing, did not answer as expected or does not fit. A program that is not ready stops only the jobs that
need it; the start that found it logs `tool_unusable`. `status --json` has the record under `system` and `tools`.

Each single need of `connections.needs` and each named connection of a `multiple` need is listed with whether it answered (`connections` in `status --json`, `connection_up` and `connection_seconds` on `/metrics` per connection name); one that does not answer, or is not set up, never makes `health` fail. Each is asked at most every 30 seconds, eight at a time; a status waits 5 seconds for them, and one not done by then shows its last state or `being checked` (`reachable` `null`, no `connection_up` in that scrape), its answer coming with a later status. <!-- aquarium:block external-connections -->

## Measurements

`/metrics` shows the program's measurements as plain text, in the format Prometheus reads, for administrators only.
Every name starts with the program's name (`<program>_`):

| Part | Series | Labels |
| --- | --- | --- |
| requests per URL pattern, method and status: count, seconds together and the longest | `requests_*` | `route`, `method`, `status` |
| write transactions of each database, from their start to the commit with every try, and the tries lost against another writer with the time they cost | `sqlite_commits_*`, `sqlite_retries_*` | `database` |
| operations of the rack cache that waited for a locked shard, and entries it refused | `cache_waits_*`, `cache_refused_*` | `operation` |
| jobs waiting and running, the finished runs per command with their time, the jobs at most and the cores the web leaves them | `jobs`, `job_run*`, `jobs_most`, `jobs_ceiling`, `job_cores` | `state`, `command` |
| the Stewards: requests taken, sent again, held for a free worker, given up after a minute, poison requests, too large ones, answers continued on another worker, their waits and the places busy | `steward_*` | `door` (`web`, `mcp`) |
| the Watcher: processes watched, ends without a clean exit, crashes, freezes and recoveries, stuck requests, workers that answered no more or ran 25 hours | `watcher_*` | |
| the Regulator: cores, CPU quota and throttling, CPU pressure, web workers now, least, most, wanted, draining and capped, threads | `cores`, `cpu_*`, `web_workers*`, `web_threads*`, `regulator_*` | |
| memory: in use, the limit, the aim, what is kept free for the Stewards, the pressure, the stage of the emergency mode; per kind of cache what it holds, its budget, its hits and misses | `memory_*` | `cache`, and `halo` (`1`, `2`) for Aquarium Halo |
| the shared memory `/dev/shm`, the tmpfs of the rack cache and its entries | `shm_*`, `cache_tmpfs_bytes`, `cache_rack_*` | |
| the Scribe: changes taken, bundles and files written, failures, the queue and the time spent writing | `scribe_*` | |
| what each entry of `/config` takes | `config_bytes` | `part` |
| the Core Web Vitals the browsers measured of the interface: count, values together in seconds (`CLS` its score) and the largest | `web_vitals_*` | `name`, `rating` |

The counted series, the requests, the write transactions, the waits of the rack cache and the web vitals, are counted
by every process and added to the table `metric` in the core database every five seconds, so they are the sum over
all web workers, the worker process and the jobs, and survive a restart; a process that is killed loses the counts of
its last seconds. The Stewards, the Watcher and the Scribe open no database: their counts come from their state files
and start again with the container. The rest is what the Watcher measured last. `/metrics` needs a signed-in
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
| `status` | version, free space, web server, Regulator, memory and caches, Stewards, Watcher, Scribe, external programs, the last 24 hours | `read` | now |
| `health` | the checks of the Docker health check | `read` | now |
| `dir event` | warnings, errors and job events, newest first | `operate` | `log.events_keep_days` (90 days), at most `log.events_keep_max` (100 000) |
| `type error <ID>` | one error with its fields and its masked traceback | `operate` | as `dir event` |
| `dir job`, `type job <n>` | jobs, their failed items, error and output | `read` | `jobs.keep_days` (90 days), at most `jobs.keep_max` (10 000 ended), output `jobs.output_keep_days` (14 days) |
| `dir audit` | who changed what, before and after | `admin` | `log.audit_keep_days` (365 days), at most `log.audit_keep_max` (1 000 000) |
| `dir metric` | requests, write transactions and their lost tries, waits of the rack cache, web vitals, summed | `admin` | counts only grow |

`dir event` filters with `--level` (that level and above), `--event`, `--error-id`, and `--since` and `--until`, which
take a time such as `2026-10-29T13:00` (local time unless it names a zone) or a span back such as `30m`, `12h` or
`7d`; `export event` writes the same rows as CSV. Secret values are masked before anything is stored, so neither the
fields nor a traceback ever show one. For example:

```text
dir event --level error --since 12h
dir event --event job_finished --since 7d --json
type error E-3F9A
```

The roles `operate` and `admin` may read the events, an own role if it allows `dir event` and `type error`; so may an
access from outside with such a role (UI-18).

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

**Web workers.** The program starts with two web workers and runs between two and one per usable core, each with up
to 32 threads. The capacity regulator adds one, one at a time, when requests waited for a free worker longer than two
seconds, when more than 80 % of the places are busy, or when the web workers kept 0.9 cores each busy for 30 seconds;
only while the CPU has room and the memory stays below 70 % with one more worker. After a step it waits until the
new worker answers and ten seconds more; only the first step after the start needs no such pause. It removes one when the load fits
into one fewer for 15 seconds: the Steward sends the oldest worker nothing new, `serve` ends it once its requests are
done, and an answer that still flows continues on another worker. A worker that ran a day, or whose memory grew beyond
768 MiB, is renewed: a new one first, the old one drained once the new one answers. Each step is the event
`capacity_step`; `capacity_limited` tells when the load wants more workers than the regulator may start.

**Jobs.** The jobs get the cores the web does not use now, at most 8 at a time (Jobs, above). The web comes first: no
job starts beside the running ones while the web wants more workers and the CPU is full.

**Memory.** The memory regulator gives every cache a budget, so that the memory in use stays between 75 and 80 % of the
limit, less what the Stewards may hold at once. Above that it frees at once what lies above, Halo 1, the blade cache,
first, then the documents' caches, SQLite's page cache and Halo 2, the rack cache, last, each down to its least
(`memory_budget`); below it, it slowly grows the caches that are full. What the caches hold above their least counts as
room for one more web worker or job. In a small container the caches stay near their least from the start: little
memory means small caches, as intended. Only when every cache holds its least and the memory is still short does the
emergency mode follow (Emergency modes, below).

**Two optional caps** lower a limit and change nothing else: `WEB_WORKERS_MAX`, the most web workers (never below 2),
and `JOBS_MAX_PARALLEL`, the most jobs at a time (never below 1). Both are empty by default; `compose.yaml` passes them
from `.env`. A value above what the program measured changes nothing, and the regulator goes on up and down within the
cap. For a smaller share of the host, Docker's own limits come first, `cpus:` and `mem_limit:` in Compose (`--cpus`,
`--memory`): the program measures them and fits everything to them, the caches included, while a cap only limits the
one number.

**The sizes in memory.** Two folders lie in memory and count towards the container's memory; their sizes are only
ceilings and reserve nothing:

| Folder | Size | Holds |
| --- | --- | --- |
| `/run/aquarium` (tmpfs) | `size=33%`, a third of the host's memory, at least 64 MiB | the rack cache, which may hold at most half of it, the sockets, the marks of running requests and the state files of `serve` and the Watcher |
| `/dev/shm` (`shm_size`) | `1g` | the files the processes of a database share (multiwriter); every process checks at its start that those of three databases fit whole |
| `/tmp` (tmpfs) | `128m` | the temporary files of the tools |

## Emergency modes

The program keeps running when something runs short, with less, and says so; it never loses data for it.

**Memory.** When every cache holds its least (Capacity and memory, above) and more than 85 % of the limit is still in
use, or tasks waited for memory more than 10 % of the last minute, for 60 seconds, the Watcher steps down one stage,
at most every ten minutes; after ten minutes below 70 % without that pressure it steps up again:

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

**A failed update.** Every request gets 503 with a page that names both versions and the backup (Updates, above).

**A missing volume.** Without its `/data` the program does not start, with a message that names what is wrong
(Volumes, above); a share that drops out while it runs makes backups and exports wait in the outbox on `/config`
(`outbox_waiting`), and the worker delivers them once the share is back.
<!-- aquarium:begin block external-db -->

**The external database away.** The program runs on; only the commands that need it fail (External database, above).
<!-- aquarium:end block external-db -->

## Load test

The load test of the full gate (`scripts/load_test.py`) runs against the image: 16 users for 30 seconds, each polling
the events with `after` and ETag, reading the status and the job list, changing a setting with the version it read and
now and then starting a backup. It fails on any 5xx, on any answer other than the expected ones (412 when another
user changed the setting first), on a job that ran twice or failed, on a lost event, when `/metrics` did not count
every request, and when the 95th percentile of a kind of request is above the limit of the architecture, or three times
that limit for the setting change and the backup: each request that changes data runs as one transaction with its
answer (exactly once), and changes of the core database at the same time run one after the other, here all of the
same setting. A kind needs at least 50 requests for a 95th percentile of its own; the backup, started only now and
then (about 15 times a run), counts with the setting changes in one percentile of all changes. Measured with two web workers (`--cpus 2`):

| Architecture | Requests per second | p95 of the slowest kind | Limit of the gate (p95) |
| --- | --- | --- | --- |
| x86-64 | 201 | 0.38 s (job list) | 1 s, changes 3 s |
| ARM64 | 227 | 0.43 s (setting change) | 2 s, changes 6 s |

## Troubleshooting

Every refusal names what is wrong and what to do; the key in the first column is the event or error in the log.

| What you see | Why | What to do |
| --- | --- | --- |
| the container stops at once: `config_volume_network`, `config_volume_fuse`, `config_volume_unsafe` | `/config` is on a network share, a FUSE file system or one whose file locks fail; the databases would get damaged | put `/config` on a local disk or a named volume (Unraid: `/mnt/cache/appdata/…`) |
| the container or a command stops at once: `shm_too_small`, `shm_unusable` | `/dev/shm` is smaller than the database engine's shared files need, Docker's own 64 MiB for example, or it cannot be measured | give the container `shm_size: 1g` as `compose.yaml` does (`docker run --shm-size 1g`) |
| the container or a command stops at once: `kernel_too_old` | the host's kernel is older than 5.3, which the Watcher needs (pidfd) | update the host's operating system |
| a command stops at once: `database_other_container` | processes of another container work with the same `/config`; each container keeps its own shared files of the databases, so two would spoil them | run the command in the container that runs: `docker exec <container> aquarium …`; never start a second container on the same volumes |
| the container or a command stops at once: `cache_not_tmpfs`, `cache_tmpfs_too_small` | `/run/aquarium` is not a tmpfs of at least 64 MiB, for example its line is missing from the container's settings | mount it as `compose.yaml` does: `tmpfs` `/run/aquarium:size=33%,mode=1777` |
| `cache_folder_foreign` | a command runs as a user ID that is neither the owner of the rack cache nor in its group, for example `docker exec --user` with another ID; the program works with the cache or not at all | run it as the container's user: `docker exec <container> …` without `--user`, or with the user and group the message names |
| `multiwriter_folder_foreign`, `multiwriter_folder_unsafe`, `multiwriter_folder_unusable` | `/dev/shm/aquarium`, where the processes share the files of the databases, belongs to another user and group, has other rights, or cannot be made | as for the rack cache: run commands as the container's user; restart the container, `/dev/shm` starts empty |
| `cache_folder_unsafe`, `cache_unusable` | the rack cache's folder is no plain folder with the rights 0770, or a probe on it failed | restart the container: the tmpfs starts empty; the message names the cause |
| `cache_failed` | the rack cache failed while the program ran; the request or command failed | the event `cache_failed` names the cause; restart the container, which empties the cache |
| `config_volume_not_writable`, `data_volume_not_writable` | the container's user cannot write the folder | give the folder to that user, or start with `--user` set to the folder's owner (Volumes) |
| `data_volume_not_mounted` | `/data` is not mounted, for example the share is missing | mount it; the program never writes into the container instead |
| `data_volume_marker_missing` | `/data` holds files but is not this program's, or a folder lost its marker | mount the right volume; an empty volume is set up by itself |
| `data_volume_changed` | `/data` is another volume than the config volume belongs to | mount the right one, or after a deliberate move start once with `ACCEPT_NEW_DATA_VOLUME=true` |
| `config_volume_full` | too little room on `/config` for a backup or an upload | free space, or give the volume more; `status` shows what `/config` holds |
| `outbox_waiting` | `/data` cannot be reached right now | nothing: the backup or export waits on `/config` and is delivered once `/data` is back |
| every page answers 503 with two versions | an update failed and was rolled back | put the previous image back (Updates) |
| `request_rejected` with `reason=host` | the program was opened by a name it does not know | add the name to `web.allowed_hosts` (Web interface) |
| `proxy_not_trusted`, or the status page says the program saw plain HTTP | the reverse proxy's address is not in `web.trusted_proxies`, or it sends no `X-Forwarded-For` | add the address the event names, or the proxy's network ([Reverse proxy and HTTPS](#reverse-proxy-and-https)) |
| below a path, pages without their look, or 404 for the app | the proxy cuts the path off (`web.base_path`) | let it pass the path as it came: Caddy `handle`, not `handle_path`; Traefik without `StripPrefix`; nginx `proxy_pass` without a path ([Under a path](#under-a-path-of-a-shared-host-name)) |
| `request_rejected` with `reason=csrf` behind a reverse proxy | the proxy's name is no trusted origin | add the proxy's name to `web.allowed_hosts`, with its port when the proxy answers on another than 443, for example `nas.local:8443` |
| a forgotten password | – | `docker exec -it <container> aquarium edit password <name>` |
| a lost device with the second factor | – | `docker exec <container> aquarium del two-factor <name> --yes`, then set it up again | <!-- aquarium:block two-factor -->
| the setup page asks for a code | no user exists yet | the code is the event `web_setup_code` in the container's log |
| `memory_stage` warnings | the container runs short of memory although every cache holds its least (Emergency modes) | give the container more memory |
| a request answers 503 with `Retry-After` (`urn:aquarium:recovering`), `steward_gave_up` | no web worker answered within a minute, or the kernel's OOM killer ended its workers three times | wait and send it again; the log names the cause. With OOM ends, give the container more memory |
| a request answers 500 with a request ID (`urn:aquarium:poison-request`), `steward_poison_request` | the request ended a web worker twice | report it with the request ID; the log holds the stacks of both ends |
| an upload answers 413 (`urn:aquarium:too-large`) | a request body above 8 MiB; the program's own uploads come in pieces | send large files through the upload of the interface or the API (docs/api.md) |
| `watcher_frozen`, `watcher_request_stuck` | a process or a request hung; the Watcher logged its stacks and ended it, `serve` started it again | nothing, the request was sent again; if it repeats, report the stacks from the log |
| `watcher_failed`, the container restarts | the database froze five times within ten minutes | look at the events before it; often the memory or the disk of `/config` |
| a job does not start: a tool is `missing` or `unfit` | an external program the job needs is not there or of another version | `status` names it; the start that found it logged `tool_unusable` |
| `access_refused`, or `401` with `invalid_token` for a script or agent | its token is missing, wrong, expired or revoked | a new token: a client gets one at `/o/token/`, a personal access token needs a new access ([api.md](api.md)) | <!-- aquarium:block external-access -->
| `access_without_https` | a token travelled from another machine without HTTPS | put the program behind a reverse proxy with HTTPS (Reverse proxy and HTTPS) | <!-- aquarium:block external-access -->
| an MCP client's sign-in says it is not allowed | neither `mcp.client_ids` nor `mcp.open_registration` lets it in | an administrator sets one of them ([mcp.md](mcp.md)) | <!-- aquarium:block external-access -->
| below a path an MCP client finds no way to sign in | the proxy does not send `/.well-known/oauth-…/<path>` to the program | add the two rules (MCP and accesses from outside, Under a path) | <!-- aquarium:block external-access -->
| `outgoing_host_refused`, `outgoing_redirect_refused` | the connection's address leads to the container itself, a cloud's metadata or a reserved address, or the service redirected elsewhere or away from HTTPS | correct the address on the page "Connections"; a service in the home network is allowed | <!-- aquarium:block external-connections -->
| `outgoing_unreachable` with `ConnectError`, the service has HTTPS | the service may have a self-signed certificate | give its certificate authority as the Docker secret `connection_<name>_ca` ([configuration.md](configuration.md)) | <!-- aquarium:block external-connections -->
| `outgoing_too_slow` | a streamed transfer fell below the minimum average rate (default 64 KiB/s over 60 s) | check the network or the remote service; an adapter for a legitimately slow link can pass a lower `min_rate` | <!-- aquarium:block external-connections -->
| `outgoing_stream_in_request` | a transfer larger than 10 MiB ran inside a web or MCP worker | run large transfers in a queued job or from the command line (DAT-10) | <!-- aquarium:block external-connections -->
| `outgoing_option_refused` | a library tried to pass `verify=False`, a client certificate (`cert`) or a proxy (`proxies`) through `RequestsAdapter` | remove that option in the adapter; certificate verification and `trust_env=False` are always enforced by the connection | <!-- aquarium:block external-connections -->
| a connection is "not reachable" on the status page | the service is down, or the address or the secret is wrong | `type connection <name>` checks it now and names the answer | <!-- aquarium:block external-connections -->
| `connection_secret_unreadable` | a restore without the key that signs the logins (`web.backup_key`) cannot read the secrets set in the app | enter a connection's secret again with `edit connection-secret`; delete a webhook and create it anew, and give its receiver the new secret | <!-- aquarium:block external-connections -->
| `webhook_failed` | the receiver did not answer `2xx` after the last try | check the receiver; `dir webhook` shows the deliveries with their answer | <!-- aquarium:block external-connections -->
| any other error with an ID such as `E-3F9A` | an unexpected failure | search the ID in the container's log or `/config/logs/error.log` (Error IDs) and report it with that record |

## Web interface

`serve` starts the web interface on port 8080 of the container. The image runs it when the container gets no command;
`compose.yaml` publishes the port on `127.0.0.1` only. First a short-lived process brings the databases up to date;
then the web's Steward listens on the port and sends every request to one of the web workers, each a Granian with
Django on a socket of its own, 2 at the start and up to one per usable core by the load (Capacity and memory, above),
next to the worker process for jobs and schedules (docs/architecture.md, Processes). The Steward takes a request body
of at most 8 MiB (larger uploads come in pieces) and refuses a larger one with 413. `docker stop` ends it cleanly, also
during the migrations of the start: the Steward takes no more requests while the workers finish theirs, running jobs
get the signal and save their state, and the ones that can be repeated run again after the next start. It logs at
`log.level`.

Every page needs a login; `/health` (for proxies), `/llms.txt` (for AI agents), the program's icon `/icon.svg` (and
`/icon-alert.svg`, the same with a red dot) and the app's service worker `/app/sw.js` do not, nor, with an installable app, its manifest and icons: they hold nothing
but the program's name and look. After the sign-in the
browser goes back to the page it asked for, otherwise into the app. Wrong passwords make the next attempt wait longer
each time, up to a minute, and the page counts the wait down; nobody is locked out. The first login is set up as
`web.password_setup` says: with `code`, the page asks for the one-time code that the event `web_setup_code` writes to
the container log at every start while the setup is open, then for the name and the password, whose rules it checks
while they are typed; with `terminal`, only a command in the container does it (below); with `first_visit`, the first
visitor does it.

The interface answers to `localhost` and to IP addresses. Other host names, for example `nas.local`, go into
`web.allowed_hosts` (`set web.allowed_hosts nas.local` or `WEB_ALLOWED_HOSTS`, in effect after a restart); a request
with an unknown name is refused (`request_rejected`). The app's first page, **Status** (`/app/`), shows the system
(cores, web workers and threads, memory, the stage of the emergency mode, the free space of the volumes), the running,
waiting and interrupted jobs, the last backup and where it went, and the recent warnings and errors with their error
IDs.
Below, charts show the last 24 hours: memory with the stages of the emergency mode, jobs and requests, minute by
minute as the worker process measured them while `serve` ran (gaps where it did not), and the jobs that ended per hour
by outcome; a bar leads to those jobs. Each chart shows its data as a table on request.
The pages **Jobs**, **Schedules** and **Backups** (administrators) do what `dir job`, `stop job`, `cont job`, `retry
job`, the schedule commands, `backup`, `verify` and `restore` do; a restore shows what it would replace first. A job's
page shows what its process wrote, while it runs too; only the job's user and administrators see that output, which
the program keeps for `jobs.output_keep_days`. During a restore every page shows a maintenance
page, which returns to where it was by itself once the restore is done. An unexpected error shows its error ID with a
button that copies it; over plain HTTP, where browsers allow no copying, the button selects it.

The interface has users, each with exactly one role. The first one has `admin`: administrators change the
settings, make and restore backups, continue and stop every job, see the recent events and manage users and roles.
`operate`, a new user's role, runs and stops their own jobs, imports and schedules; `read` only looks. An own role,
made on the page "Roles" of the administration or with `new role`, grants the commands an administrator ticks, of any
level, for example only reading the audit log or only making backups; managing users and roles always stays with
`admin`. Every user sees only what their role grants and changes their own password, theme and language on the page "My
user" (from the user's menu), the password after typing the current one. Users are managed with the program's
commands, in the terminal as an administrator: `docker exec -i <container> aquarium new user <name> --role admin`
creates a user (the password is asked twice, or read from one line of standard input), `dir user` lists them,
`edit user <name> --role <role>` gives one another role from its next request on, `edit password <name>` replaces a
forgotten password and signs the user out everywhere, `del user <name>` deletes one, never the last administrator.
`dir role`, `type role <role>`, `new role <role> --like <role> --allow '<command>,…'`, `edit role <role> --allow … --deny
…`, `ren role` and `del role` manage the own roles; a role that users still have stays. With `terminal` this is how
the first user is created. In the web interface and the API these commands need the user's own password again,
which counts for five minutes; wrong attempts wait like failed sign-ins, and the waits are kept in the database,
across restarts and for every process. `manage` runs only Django's maintenance commands `migrate`, `showmigrations`,
`check` and `clearsessions`; every other one, `createsuperuser` and `changepassword` too, is refused with the command to
use instead. Users, sessions and the sign-in throttle are kept in the core database, whose migrations run at
the start, after a backup.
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

The program can be installed as an app with its own window and icon. How far a browser goes depends on HTTPS, which
a reverse proxy in front gives the program ([Reverse proxy and HTTPS](#reverse-proxy-and-https); the proxy belongs in
`web.trusted_proxies`). Through such a proxy Chrome and Edge install it as a real app, with its service worker:

| Browser | Over HTTPS, or on `localhost` | Over plain HTTP |
| --- | --- | --- |
| Chrome, Edge (Windows, macOS, Linux, ChromeOS) | the install icon in the address bar, or menu → "Install …"; the app opens in its own window, its shortcuts are in the icon's menu | menu → "Cast, save and share" → "Create shortcut", with "Open as window" |
| Chrome on Android | menu → "Install app" or "Add to home screen" | menu → "Add to home screen", a bookmark that opens in the browser |
| Safari on macOS | File → "Add to Dock" | the same |
| Safari on iPhone and iPad | Share → "Add to Home Screen" | the same |
| Firefox | on Android menu → "Add to home screen"; on the desktop not every version installs apps | on Android the same, as a bookmark |

Over HTTPS, or on `localhost`, the app registers a service worker at every visit, installed or not: it keeps the
app's own files, so the app opens without a connection and says that the program cannot be reached; it never keeps data, the sign-in or the error pages, so signing out
leaves nothing behind. A new version waits until you click **Reload** in the app. The app never sends push messages;
for messages to the phone use the notifications (`docs/configuration.md`). If the block is removed later, a browser
that installed the app removes its service worker by itself at its next visit. Below a path of a shared host name
(`web.base_path`) the installed app and its service worker belong to that path.
<!-- aquarium:end block installable-app -->
## Reverse proxy and HTTPS

For access from other machines, put a reverse proxy with HTTPS in front of port 8080 of the container; `compose.yaml`
publishes it on `127.0.0.1` only. The program itself speaks plain HTTP: the certificate, HSTS and the redirect from
HTTP to HTTPS belong to the proxy. Tell the program two things, both in effect after a restart:

- the host name in `web.allowed_hosts`, with its port when the proxy answers on another than 443, for example
  `nas.local:8443`;
- the proxy's address in `web.trusted_proxies` (`set web.trusted_proxies 172.18.0.0/16` or `WEB_TRUSTED_PROXIES`).

Only a request from a trusted proxy may name the client's address (`X-Forwarded-For`) and say that the client used
HTTPS (`X-Forwarded-Proto`); the program reads nothing else of the proxy, neither `X-Forwarded-Host` nor `Forwarded`.
Then the sign-in throttle and the audit log see each client instead of the proxy, the cookies of the sign-in are
`Secure`, and every address the program names starts with `https://`. A browser in the home network may still open
the program directly over plain HTTP; its cookies are then not `Secure`.

| Where the proxy runs | `web.trusted_proxies` |
| --- | --- |
| a container in the same Docker network, for example in the same `compose.yaml` | the network's subnet: `docker network inspect <network>`, `Subnet`, for example `172.18.0.0/16`; give the network a fixed subnet (`ipam`) if it must not change |
| the NAS's own proxy, or one on the host, in front of the published port | the gateway of the container's network, where those requests come from: `docker network inspect bridge`, `Gateway`, for example `172.17.0.1` |
| another machine | its address |

Never list the whole home network: any device in it could then name another address and pass the sign-in throttle
with each guess. A request with `X-Forwarded-For` from an address that is not listed keeps its own address, and the
program logs `proxy_not_trusted` once with that address; if it is the proxy's, add it. When the browser reached the
program over HTTPS but the program saw plain HTTP, the status page tells administrators.

The proxy must pass `Host` unchanged and send `X-Forwarded-For` and `X-Forwarded-Proto`; the program takes the scheme
only together with the address. Caddy and Traefik send both by default, nginx only with the lines below.

**Uploads.** A web worker reads a request body as it arrives, and a slow upload holds one of its threads meanwhile. A
proxy that takes the whole body first and then passes it on at once spares the program: nginx does so by default,
Caddy and Traefik only when told (below). An upload comes in pieces of `transfer.chunk_mb` (8 MB); the proxy's limit
for a request body must let a piece through, and nginx allows only 1 MB unless `client_max_body_size` says more.

```text
# Caddy
nas.example.org {
    reverse_proxy app:8080 {
        request_buffers 16MB
    }
}
```

```text
# nginx
location / {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 16m;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app.rule=Host(`nas.example.org`)
traefik.http.routers.app.middlewares=app-buffer
traefik.http.middlewares.app-buffer.buffering.maxRequestBodyBytes=16000000
traefik.http.services.app.loadbalancer.server.port=8080
```

### Under a path of a shared host name

When the proxy serves several programs on one host name, the program can live below a path of its own, for example
`https://nas.example.org/aquarium/`. Set the path in `web.base_path` (`set web.base_path /aquarium` or
`WEB_BASE_PATH`, at the next start) and let the proxy pass the path on **as it came**: the program takes it off
itself. A proxy that cuts it off (Caddy's `handle_path`, Traefik's `StripPrefix`, nginx with a path after the
address in `proxy_pass`) leaves the program without its pages' addresses. Directly at the container the program
still answers without the path: Docker's health check asks `/health`, and the home network may open
`http://nas:8080/`. Below the path the cookies of the sign-in hold for that path only, so another program on the same
host name never gets them. One image serves every path; the path is never part of the build.

```text
# Caddy
nas.example.org {
    @aquarium path /aquarium /aquarium/*
    handle @aquarium {
        reverse_proxy app:8080 {
            request_buffers 16MB
        }
    }
}
```

```text
# nginx
location /aquarium/ {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 16m;
}
location = /aquarium {
    return 301 /aquarium/;
}
```

```text
# Traefik (labels of the service): no StripPrefix
traefik.http.routers.app.rule=Host(`nas.example.org`) && (Path(`/aquarium`) || PathPrefix(`/aquarium/`))
traefik.http.routers.app.middlewares=app-buffer
traefik.http.services.app.loadbalancer.server.port=8080
```

The first segment of the path may not be one of the program's own addresses (`/app`, `/api`, `/static`, `/login`, …);
the start says so.
<!-- aquarium:begin block external-access -->

### MCP and accesses from outside

Other programs and AI agents reach the program through two ports of the container: the web interface and the API on
**8080**, MCP over the network on **8081** (`/mcp`, [mcp.md](mcp.md)). `compose.yaml` does not publish 8081; the line
is there, commented out. The proxy sends `/mcp` to 8081 and everything else to 8080, under one host name; MCP trusts
the same proxies as the web.

A bearer token travels in every request: without HTTPS anyone on the network can read it. A call through an access
from another machine without HTTPS still works, but logs `access_without_https` (`via=direct`: not through a trusted
proxy; `via=proxy`: the proxy spoke plain HTTP to the client, or did not send `X-Forwarded-Proto`) and the status page
warns. The MCP server is stateless and answers in JSON, so the proxy needs no settings for streams.

```text
# Caddy: before the rest
handle /mcp* {
    reverse_proxy app:8081
}
```

```text
# nginx: beside location /
location = /mcp {
    proxy_pass http://app:8081;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app-mcp.rule=Host(`nas.example.org`) && Path(`/mcp`)
traefik.http.routers.app-mcp.service=app-mcp
traefik.http.services.app-mcp.loadbalancer.server.port=8081
```

A request with a host name outside `web.allowed_hosts`, or from a web page of another site (`Origin`), is refused, as
the web interface refuses it.

**Under a path.** With `web.base_path` MCP answers at `/aquarium/mcp`, and the proxy sends that address to 8081. An
MCP client looks for the way to sign in at the root of the host, with the path behind (RFC 8414, RFC 9728):
`/.well-known/oauth-authorization-server/aquarium` and `/.well-known/oauth-protected-resource/aquarium/mcp`. The proxy
sends both to 8080, before a rule of another program on the same host name takes `/.well-known/`; without them no MCP
client signs in. A script with a token of an access needs neither.

```text
# Caddy: before the rest of the host name
@aquarium-mcp path /aquarium/mcp
handle @aquarium-mcp {
    reverse_proxy app:8081
}
@aquarium-oauth path /.well-known/oauth-authorization-server/aquarium /.well-known/oauth-protected-resource/aquarium*
handle @aquarium-oauth {
    reverse_proxy app:8080
}
```

```text
# nginx: beside location /aquarium/
location = /aquarium/mcp {
    proxy_pass http://app:8081;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
location ~ ^/\.well-known/oauth-(authorization-server|protected-resource)/aquarium(/|$) {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app-mcp.rule=Host(`nas.example.org`) && Path(`/aquarium/mcp`)
traefik.http.routers.app-mcp.service=app-mcp
traefik.http.services.app-mcp.loadbalancer.server.port=8081
traefik.http.routers.app-oauth.rule=Host(`nas.example.org`) && (Path(`/.well-known/oauth-authorization-server/aquarium`) || PathPrefix(`/.well-known/oauth-protected-resource/aquarium`))
traefik.http.routers.app-oauth.service=app
```
<!-- aquarium:end block external-access -->
