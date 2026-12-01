# Logging: events, levels, fields, errors

How a module tells the operator what happened, without telling the user too much or a secret to anyone. The binding
rules are in [rules-logging.md](rules-logging.md) (LOG); this file is how to follow them in the program's code.

## 1. Which channel

| Who needs it | Channel | How |
| --- | --- | --- |
| the user, now | a message | the use case returns a result or raises an error with its message key; the renderer and i18n say it (`aquarium-backend`) |
| the user, while a job runs | progress | the job counts its items; the CLI shows the bar (`Output.progress`), the app the job's progress |
| the user, later, by a notification | an event in `notifications.events` | a log event like any other; the user chooses which notify (UI-16) |
| an operator or the agent, tracing a run | the log | an event of the enum with its fields |
| anyone asking "who changed this?" | the audit log | the catalog writes it for every `changes_data` and `deletes_data` command (LOG-14) |

The log is never read back by the program: a job's state, an undo, a count the interface shows live in the database
(LOG-01). Something the program must remember is a row, not a line.

## 2. A log call

```python
import logging

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class ImportContacts:
    def __call__(self, file: str) -> ImportReport:
        logger.info(Event.CONTACTS_IMPORT_STARTED, extra={"file": file})  # a member the module added
        ...
        logger.warning(
            Event.CONTACTS_ROW_SKIPPED, extra={"file": file, "row": number, "reason": "email_invalid"}
        )
```

The line it writes:

```text
ts=2026-11-30T21:40:05.123+01:00 level=warning event=contacts_row_skipped file=export.csv row=212 reason=email_invalid
```

- **The message is the event**, the fields carry everything else. The formatter writes `ts`, `level` and `event` first,
  then the fields in the order given; it quotes a value with a space, `=` or `"` and escapes control characters, so a
  value never breaks the line (LOG-03). Never format a value into a text yourself.
- **The application layer logs too**, with the same `logging` and `Event` from the kernel; it imports nothing of the
  platform (ARC-05). The domain does not log: it returns or raises.
- **A library's own lines** keep their text and come out as `event=external_message` with `logger` and `msg`. Its
  noise is quieted in the `loggers:` part of `config/backend/logging.yaml`, as Django's is, never by a filter in code.

## 3. Fields

| Kind | Name | Value |
| --- | --- | --- |
| what was acted on | `file`, `item`, `job`, `backup`, `connection`, `user`, `access` | its name or ID, never its content |
| why | `reason`, `error` | a fixed key (`email_invalid`, the error's `message_key`), never a sentence |
| how much | `count`, `done`, `skipped`, `failed`, `rows`, `files` | a number |
| how long, how large | `ms`, `seconds`, `bytes`, `size` | a number in the unit of its name |
| an address | `host`, `port`, `scheme` | never the path or the query: they often hold a token (LOG-11) |

- Names are short, lower case with `_`, the same for the same thing in every event (`file`, not `filename` here and
  `path` there). Look at the table "Log events" in `docs/operations.md` before inventing one.
- **Names `LogRecord` keeps raise `KeyError`:** `name`, `msg`, `args`, `module`, `filename`, `lineno`, `levelname`,
  `message`, `process`, `thread` and the rest. Take `user`, `file`, `source` instead.
- **A secret never goes into a field.** The `SecretFilter` masks every value the secrets reader registered and every
  field whose name contains `password`, `secret`, `token`, `api_key`, `credential`, `authorization` or `cookie`; it
  cannot mask what it does not know, such as a token a service returned. Leave it out.
- **Personal data only as much as the event needs:** the user's name for an access, never an e-mail address, a phone
  number or a record's content.
- **One event per thing that happened**, not per line of code: a loop over 80 000 items writes `debug` per item at
  most, and the counts once at the end (`run_finished` has `done`, `skipped`, `failed` from the result's
  `item_counts()`).

## 4. The level

| Level | When | Our examples |
| --- | --- | --- |
| `debug` | per item, per tool call, with arguments and time; off by default | a tool's arguments, an item's duration |
| `info` | a run starts or ends, a phase changes, a checkpoint at a fixed interval, a change of configuration | `run_started`, `job_finished`, `backup_created`, `migration_applied`, `settings_changed` |
| `warning` | something was skipped or refused and the run goes on; a limit was reached | `job_item_failed`, `settings_key_ignored`, `data_capped`, `memory_stage`, `notification_failed` |
| `error` | an operation failed; the program goes on | `command_failed`, `backup_failed`, `watcher_frozen` |
| `critical` | the program or the command aborts | `unexpected_error` |

Commands show `warning` and above, `-v` adds `info`, `-vv` `debug`, `-q` errors only. `serve` writes from
`log.level` (`info`; the setting needs a restart). A warning that comes every second is noise: say it once with a count,
or once per process and cause (`proxy_not_trusted` per address).

## 5. Errors and error IDs

- **An error that ends the command is raised, not logged.** The entry point logs it once: a known error as
  `command_failed` (`error`, with the error's key and fields), anything else as `unexpected_error` (`critical`, with
  the traceback), each with an error ID such as `E-3F9A`, and shows the ID to the user with where the log is (ARC-10).
  Logging it in the module as well writes it twice under two IDs.
- **Log an error yourself** only when the run goes on (an item of a job failed: the runner logs `job_item_failed`), or
  when the failure is an event of its own the user may want to hear of (`backup_failed`, then `raise`).
- **Every `error` and `critical` record gets its ID by itself** (`ErrorIdFilter` in `logging.yaml`). A module never
  makes one.
- **A traceback only where it helps:** `exc_info=True` for the unexpected; a known error has its key and fields.
- **The event table keeps them:** warnings, errors and job events go also to `core.sqlite`, with the masked traceback
  (LOG-09); `type error E-3F9A` shows one, also when the log files are off and the container's log has rotated.
- **Errors of the Vue app** are reported by the app itself (`POST /api/v1/errors`) and logged as `browser_error` with
  an ID; a component that catches an error and shows nothing hides it from both.

## 6. Adding an event

1. **A member in `src/app/kernel/events.py`**, upper case, its value the same in lower case, beside the events of its
   area. An event of a building block ends its line with `# aquarium:block <name>` or stands between the block's
   begin and end markers, so that `scripts/prune` removes it with the block.
2. **A row in the table "Log events" of `docs/operations.md`:** `| \`name\` | level | when, with each field |` and an
   empty last cell, or `<!-- aquarium:block <name> -->` there for a block's event. `test_every_log_event_is_documented`
   compares the table with the enum.
3. **A test with `caplog`** that the event comes with its fields and without the secret (LOG-12):

   ```python
   from conftest import logged

   def test_a_skipped_row_is_logged_with_its_reason(importer, caplog: pytest.LogCaptureFixture) -> None:
       caplog.set_level(logging.INFO)
       importer("export.csv")
       assert logged(caplog, Event.CONTACTS_ROW_SKIPPED) == {
           "file": "export.csv", "row": 212, "reason": "email_invalid"
       }
       assert "secret-value" not in caplog.text
   ```

4. **If the user should hear of it:** offer it for `notifications.events` in the plan (UI-16), and for webhooks in
   `connections.webhook_events` (`aquarium-backend`, guide-outside). Only events with names and numbers go out.

An event is renamed or removed like an interface: users filter by it, and their `notifications.events` and webhooks
name it. A rename changes those lists in `app_config.yaml` with it and gets a line in the changelog
(`aquarium-release`).

## 7. What the program already logs

A module does not log again what the platform logs for it:

| Already logged | By |
| --- | --- |
| a command's start and end, its exit code, duration and item counts | `run_started`, `run_finished` |
| a refused input; a failed or unexpected command | `command_rejected`, `command_failed`, `unexpected_error` |
| every web request with method, path without query, status and duration | `web_request` (LOG-10), `/health` left out |
| a job's queueing, start, end, failed items, time limit, interruption | the `job_*` events |
| a call to another service, its failure, a retry | `outgoing_call`, `outgoing_failed`, `retry_scheduled` |
| a tool that failed or is missing | `tool_failed`, `tool_unusable` |
| a change of data with its values | the audit log |

## 8. Reading the log

- **Where:** `docker compose logs -f app`, the log view of the NAS; with `set log.files true` (restart) also
  `/config/logs/app.log` and `/config/logs/error.log` with tracebacks as blocks. All processes of `serve` write the
  same stream.
- **Filter by event or field:** `docker compose logs --since 2h app | grep 'event=job_' | grep 'level=error'`;
  `grep 'error_id=E-3F9A'`. Granian writes a few lines of its own form (`[WARNING]`); they are not events.
- **From the event table instead of the log:** `dir event --level warning --since 12h`, `dir event --event
  job_finished --since 7d --json`, `type error E-3F9A`; for an agent through the API or MCP with the role `operate`.
- **More detail for one command:** `-vv` on the command line; for `serve`, `set log.level debug` and a restart, and
  back to `info` afterwards: `debug` writes per item.
