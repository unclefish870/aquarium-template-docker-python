# Who may do what

Authorization for every command, page and API address the agent adds. Signing in, sessions and the throttle are the
template's (SEC-09) and need nothing from a module; deciding who may run a command on which record is the module's.
The binding rules are SEC-09, UI-02 to UI-04 and UI-18; the catalog's flags are in `aquarium-backend`.

## 1. The catalog decides first

Every command passes the same check on every way (CLI, web, API, MCP, schedule) before its use case runs: the
requester's role must grant it. Answer these questions for each new command, and set the flags:

| Question | Answer → flag |
| --- | --- |
| Does it only show? | `level=Level.READ` |
| Does it run the program's work (start a job, add a record of one's own)? | `level=Level.OPERATE` |
| Does it change the program, its settings, or things of other accounts? | `level=Level.ADMIN` |
| Does every account do it for itself (its own password, its own preferences)? | `grant=Grant.OWN` |
| Does it manage accounts or roles? | `grant=Grant.MANAGE`, the fixed role `admin` alone |
| Do its records belong to someone? | `requester=True`, and the owner check in the use case (§2) |
| Does it change how someone signs in (password, second factor, accesses)? | `reauthenticate=True` |
| Does it delete or overwrite? | `deletes_data=True`, `confirm=True`; `--dry-run` comes with `changes_data` (CLI-07) |
| Does it change a record others may change at the same time? | `versioned=True`: the API needs `If-Match`, an old version is `412` |
| Is it expensive to answer? | `calls_per_minute=<n>` per account |
| Must an access from outside or MCP never reach it? (block `external-access`) | `inside_only=True` |

Choose the lowest level that fits. The fixed roles grant by level (`read` ⊂ `operate` ⊂ `admin`); a custom role grants
the commands an administrator lists for it, so a new command is in no custom role until someone adds it.

## 2. The owner check in the use case

The catalog says whether the role may run the command at all; the use case says whether it may do it **to this
record**. The pattern of the template (`stop_job.py`, `show_jobs.py`, `manage_schedules.py`):

```python
def __call__(self, photo: int, *, requester: Requester, dry_run: bool = False) -> PhotoReport:
    current = self._photos.get(photo)
    if current is None:
        raise PhotoNotFoundError("photo_not_found", photo=photo)
    if not requester.admin and current.owner != requester.account:
        raise NotAllowedError("not_allowed")
    ...
```

- **Check before the effect:** before reading the record's content, before a dry run reports, before anything is
  queued. A queued job runs for the one who queued it, so the check belongs to the command that queues it; a schedule
  runs its command only while its owner may still run it (the clock checks the catalog again at each run).
- **Decide what a list shows:** shared records (the job list shows every job; only the output and stopping are the
  owner's) or private ones (an account's uploads). Private ones are filtered by owner in the store for everyone but
  administrators, and a count, an export and a search follow the same filter; filtering after loading everything
  leaks through counts and timing. The plan names which records are private.
- **An ID from the client is a claim.** Look the record up, then check; never act on the ID alone (insecure direct
  object reference). A batch checks every element.
- **Nothing from the request sets an owner or a role:** the owner is `requester.account`; a payload field named
  `owner`, `role` or `admin` is not an argument of the command.
- **The terminal** (`requester.terminal`, no account) counts as an administrator. A command that needs an account of
  its own (one's own password) is refused there with the command that names the account.
- **Not found or not allowed:** the template's commands answer `NotAllowedError` (403) for a record of someone else
  that the requester may know exists, as a job in a shared list. Where the existence itself is private (another user's
  upload), the answer is "not found" (404), as `transfer` does.

## 3. Confirmation and deletion

- **`reauthenticate`:** in the web and the API the account types its own password again, valid for five minutes in
  that session; the terminal counts as confirmed; never an MCP tool, never through an access from outside (MCP-02,
  UI-18).
- **Deleting** needs `--dry-run` or `--yes` (the API: `dry_run` or `confirm`); the dry run shows exactly what would go.
- **The last administrator** is never deleted and never loses `admin`; no account changes its own role. The template
  keeps both; a module never offers a way around them.
- **Deleting an account** runs every module's `AccountCleanup` (DAT-03): a module with records of accounts registers
  one that removes or reassigns them, and says which.

## 4. Pages and API addresses

- **Everything needs the sign-in** except the view names in `PUBLIC` (`entrypoints/web/middleware.py`). A module adds
  nothing there; a public address of a program is a decision for the user with an ADR, and its row in
  `docs/security.md`.
- **The API follows from the catalog** (`/api/v1/<command>`): a reading command is `GET`, `del` is `DELETE`, every
  other change `POST`, all with the CSRF token from the browser. A module writes no view of its own for a command.
- **Administration pages** of the Vue app sit below `/admin/` with `meta.admin`; the router hides them, the API refuses
  their commands to other roles anyway.
- **The interface only hides:** `may(grants, "newPhoto")` (`frontend/src/app/rights.ts`) decides whether a button
  shows; it is never the check.

## 5. Agents and programs from outside

- **MCP** offers commands up to its profile's level, never a `reauthenticate` command, never passwords, second factors
  or accesses (MCP-02). A setting an administrator keeps for people is marked `change="person"` in `settings.xml`:
  an agent's `set` leaves it as it is.
- **An access from outside** (block `external-access`) runs at most what its role and its user's role both grant now,
  never `admin`, never `inside_only` or `reauthenticate` commands (UI-18). Details: `aquarium-external-access`.

## 6. The audit

Every command with `changes_data` or `deletes_data` is written to the audit log with the account, the access and the
way (`cli`, `web`, `api`, `mcp`, `schedule`), its arguments with secrets masked, and for settings the value before and
after (LOG-14). A module gets this from its flags; it never writes the audit itself and never leaves a change
unflagged to keep the audit quiet.

## 7. Tests

For each command with an owner, three tests at least, named by what they prove:

- `test_an_account_<verb>s_only_its_own_<object>s`: another account's record is refused (and not changed).
- `test_an_administrator_<verb>s_every_<object>`: administrators and the terminal reach every record.
- for private records, `test_the_list_shows_an_account_only_its_own_<object>s`: the list, the count and the export
  are filtered.

And where they apply: the role that is not granted gets `403` through the API (`tests/integration/test_api_program.py`
has the pattern); a `reauthenticate` command without a fresh confirmation is refused; a schedule of an owner who lost
the right is held.

## 8. Checklist for a new command

- [ ] Level and grant are the lowest that fit; a command for other accounts' things is `admin`.
- [ ] Records with an owner: `requester=True`, the check before the effect; private records filtered in the store.
- [ ] No owner, role or right comes from the request's data.
- [ ] Sign-in-related: `reauthenticate`; deleting: `deletes_data`, `confirm`, a dry run that tells the truth.
- [ ] Concurrent changes: `versioned`; expensive: `calls_per_minute`.
- [ ] The interface hides what the role does not grant; the server refuses it anyway, and a test proves that.
