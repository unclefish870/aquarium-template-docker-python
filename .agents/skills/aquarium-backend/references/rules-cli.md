# Command line (CLI)

The Aquarium CLI, the command standard of every Aquarium program: one command catalog, Linux structure with fixed
verbs, one name per thing, the same commands in single calls, the interactive shell and the MCP server. Load this file
whenever a command is planned, added or changed. `myprog` stands for the program name (SET-10).

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CLI-01 The CLI is mandatory and complete

**Rule.** Every program has a CLI, and it is complete: everything the user can do in any interface (web, MCP) can also
be done with a CLI command. A parity test checks that every use case reachable from an interface has its command.
Every command supports `--json`.

**Why.** The CLI is the interface for scripts, schedulers, containers without a browser and AI agents. A function that
exists only in the web interface cannot be automated.

**Rejected alternatives.** "CLI only for batch functions": users then need the browser for tasks that a script could
do. "The web API is the automation interface": it needs a running server, authentication and HTTP; a command needs
none of that.

---

## CLI-02 One command catalog is the single source

**Rule.** Every command is defined once, in the command catalog (`app.catalog`): name, object type, arguments with
type, requirement and default, short and long description, at least one example, JSON output schema, possible exit
codes, permission level, whether it changes or deletes data, whether calling it again changes nothing more
(`idempotent`, MCP-03), whether it changes a record with a version, a
limit of API calls for an expensive command, and whether it is long-running: then it runs as a job (`queued`, with its
time limit and whether an interrupted job may run again, DAT-10). From the catalog are generated: the `argparse` parser, the shell
commands, the HTTP API with its OpenAPI document (UI-18), the MCP tools (MCP-01), `--help`, `--help --json`,
`docs/cli.md` and `docs/openapi.json`.

The parser is always built with `argparse` from the standard library.

**Why.** Five places that describe the same command drift apart within weeks. One catalog makes CLI, shell, MCP and
documentation agree by construction.

**Rejected alternatives.** "click or typer": third-party dependencies for what the standard library does, and their
decorators would become a second place that defines commands. "Hand-written `docs/cli.md`": it drifts (DOC-10).

---

## CLI-03 Command form: Linux structure, fixed verbs

**Rule.** Every command has this form:

```text
myprog [global options] <verb> [<object>] [<arguments>] [--options]
```

- Everything lowercase; names of several words use hyphens (`--keep-last`, `photo-album`).
- The verb comes first, then the object. A verb from CLI-04 whose fixed meaning fits exactly, the verbs for functions
  a program adds included; otherwise the way of CLI-10: an object type, a task or, last, a verb of the program's own.
- The object type is always singular (`job`, `backup`, `user`).
- Options in GNU style: `--name value` or `--name=value`; `--` ends the options; `-` stands for stdin or stdout.

Examples:

```text
myprog dir job --status failed --sort date
myprog type job 42 --json
myprog new user anna --role admin
myprog edit user anna --role viewer
myprog del job 42 --yes
myprog set log.level debug
myprog run import --input /media/scans --dry-run
myprog restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
```

**Why.** Linux conventions make the commands work with pipes, scripts and every tool that expects them. Fixed verbs
are short and unambiguous, and they give every program the same vocabulary.

**Rejected alternatives.** "Subcommand per object (`myprog job list`)": the object-first form multiplies verbs per
object and invites different verbs for the same action. "Shell verbs (`ls`, `rm`)": cryptic for users without a
Linux background.

**Applies when.** Every command.

---

## CLI-04 Fixed verbs and their meaning

**Rule.** These verbs have a fixed meaning, which is never reinterpreted:

| Verb | Meaning |
| --- | --- |
| `dir` | list objects of a type, in pages (CLI-06); `--sort name\|date\|size`, `--reverse`, `--limit`, `--after`, `--since`, `--until`, type-specific filters |
| `type` | show one object completely |
| `new` | create an object |
| `edit` | change fields of an object (`--field value`) |
| `del` | delete an object (confirmation) |
| `copy` | duplicate an object |
| `move` | move an object to another place or group |
| `ren` | rename an object |
| `find` | search objects by text or properties |
| `tree` | show a hierarchy |
| `set` | settings: `set` (all), `set <key>`, `set <key> <value>`, `set <key> --reset`; `--role <role>` or `--user <name>` for one role or account (FMT-10) |
| `backup`, `restore`, `verify` | create, restore, verify a backup |
| `run` | start a defined task or pipeline as a job |
| `stop` | cancel a running job |
| `cont`, `retry` | continue a job; retry its failed items |
| `hold`, `unhold` | hold a schedule back, so that it runs at none of its times; let it run again |
| `undo` | reverse the recorded changes of a job (data protection, DAT-12) |
| `import`, `export` | take data in from outside; give data out (`export <object>`: every row of `dir <object>` as CSV, DAT-06) |
| `migrate` | bring a database outside `/config` to the revisions of this version (`migrate external`, DAT-13) |
| `health`, `status` | state for the health check (exit code and a short line only); overview like the status page |
| `serve`, `shell`, `mcp`, `manage` | web server, interactive shell, MCP server (only with the block `external-access`, MCP-01), Django's maintenance commands (UI-04) |

**Verbs for functions a program adds.** The template builds one of these itself: `check`, in its example command
`check file`. A program that adds such a function takes its verb from here, with exactly this meaning, for every
object type alike. A verb is never stretched to do a neighbor's work, and no two verbs share a meaning: "Not the same
as" names the nearest verbs and what they do instead. A pair (`archive`, `retrieve`) is an action and its reversal.

*Recycle bin, versions and archive*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `undelete` | bring an object back from the program's recycle bin | `restore` (a whole backup), `undo` (the changes of a job), `revert` (an earlier version) | `myprog undelete photo 812` |
| `expunge` | empty the recycle bin for good: nothing in it can come back (confirmation) | `del` (one object, into the bin where there is one), `purge` (old versions) | `myprog expunge photo --yes` |
| `purge` | delete the older versions of an object and keep the newest ones (`--keep-last <n>`, confirmation) | `del` (the object itself), `expunge` (the recycle bin) | `myprog purge document 17 --keep-last 5` |
| `revert` | bring an object back to one of its earlier versions; the versions in between stay in its history | `undo` (the changes of a job), `restore` (a whole backup), `undelete` (from the bin) | `myprog revert document 17 --revision 4` |
| `archive`, `retrieve` | take an object out of everyday use: it leaves the default lists and stays readable; bring it back | `del` (gone), `hold` (a schedule), `backup` (a copy of everything) | `myprog archive project apollo` |
| `compact` | give back the space that deleted data of an object type left behind; the content stays exactly as it was | `purge`, `expunge` (delete content), `reindex` (an index) | `myprog compact mailbox inbox` |

*Protection and access*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `guard`, `unguard` | protect an object against changes and deletion; lift the protection | `hold` (the times of a schedule), `grant` (who may see it), `encrypt` | `myprog guard album summer-2026` |
| `grant`, `revoke` | give an account or a role access to one object; take the access back, also a link or a token given out | `edit user --role` (the role of an account), `publish` (people without an account), `assign` (responsibility) | `myprog grant album summer-2026 --user anna --access read` |
| `suspend`, `reinstate` | stop an account, a membership or a subscription from being used, its data kept; let it be used again | `del` (gone), `guard` (an object against changes), `hold` (a schedule) | `myprog suspend user mallory` |
| `encrypt`, `decrypt` | encrypt the content of an object with a key the user holds; decrypt it | `guard` (against changes), `compress` | `myprog encrypt document 17 --key family` |
| `sign` | sign an object with the key of an account; `check` tells whether its signatures still hold | `approve` (a decision in a review), `guard` | `myprog sign contract 2026-07 --key anna` |

*Review and work items*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `submit` | hand an object in for review; it stays unchanged until it is approved or rejected | `send` (a message), `publish` | `myprog submit expense 311` |
| `approve`, `reject` | accept a submitted object; send it back with a reason (`--reason`) | `sign`, `close` | `myprog reject expense 311 --reason "receipt missing"` |
| `close`, `reopen` | finish an open item (a task, a ticket, an order, a loan, a period); open it again | `del` (gone), `archive` (out of everyday use), `resolve` (a conflict) | `myprog close ticket 77` |
| `assign`, `unassign` | make an account responsible for an object; take the responsibility away | `grant` (access), `allocate` (a share of a limited resource) | `myprog assign ticket 77 --user anna` |
| `publish`, `unpublish` | make an object visible to people without an account of the program (a public link, a page, a feed); take it back | `grant` (accounts of the program), `export` (a file), `send` (one recipient) | `myprog publish album summer-2026` |

*Marks and order*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `tag`, `untag` | give objects a tag the user chooses; take it off | `classify` (by rules or a model), `flag`, `move` (into a group) | `myprog tag photo 812 --tag beach` |
| `flag`, `unflag` | mark an object for the attention of the people who review it; clear the mark | `tag` (sorting), `pin` (order) | `myprog flag comment 5120 --reason spam` |
| `pin`, `unpin` | keep an object at the top of its lists; let it take its usual place | `renum` (positions), `guard` | `myprog pin note 12` |
| `rate` | give an object a rating on the scale of its type | `tag`, `flag` | `myprog rate recipe 31 --stars 4` |
| `renum` | give the entries of an ordered list new position numbers, the order unchanged | `ren` (the name), `move` (the place), `swap` | `myprog renum playlist party` |
| `swap` | exchange the places of two entries of an ordered list | `move` (one entry), `renum` | `myprog swap track 4 7` |
| `shuffle` | put the entries of an ordered list in a random order | `renum`, `swap` | `myprog shuffle playlist party` |

*Joining, splitting, comparing*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `merge` | join two objects of one type into one: the second goes into the first, which stays (confirmation) | `collate` (compares, changes nothing), `link` (both stay), `copy` | `myprog merge contact 41 57` |
| `split` | divide one object into several of its type (by pages, by size, by a field) | `extract` (takes a part out, the object stays whole), `merge` | `myprog split document 17 --pages 1-3,4-9` |
| `link`, `unlink` | make a relation between two objects, which both stay as they are; remove the relation | `merge` (one remains), `connect` (an outside service) | `myprog link photo 812 --contact 41` |
| `collate` | compare two sources by a key: the pairs, and what is left on each side; changes nothing | `merge`, `reconcile` (records the pairs), `compare` (two versions) | `myprog collate invoice --input supplier.csv --by number` |
| `compare` | show the differences between two objects of one type or two versions of one object; changes nothing | `collate` (many entries by a key), `check` | `myprog compare document 17 --revision 3 --against 4` |
| `reconcile` | match the entries of two sources by a key and record each pair as settled; what is left stays open | `collate` (only reports), `merge` | `myprog reconcile payment --input payments.csv --by reference` |
| `resolve` | settle a conflict between two versions of an object by choosing the one that stays | `merge`, `close` (an open item), `revert` | `myprog resolve conflict 9 --keep theirs` |

*Many objects and derived data*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `replace` | change one field of every object a filter selects (filters as in `dir`; confirmation with the count, `--dry-run`) | `edit` (one object) | `myprog replace photo --field place --value Berlin --album trip --dry-run` |
| `reindex` | rebuild the index or search index of an object type | `compute` (values), `compact` (space) | `myprog reindex document` |
| `count` | count the objects a filter selects and print the number alone | `dir` (lists them), `sum` | `myprog count photo --album trip` |
| `sum`, `average` | add up one numeric field of the objects a filter selects; their mean; print the number alone | `count` (how many), `compute` (stores values) | `myprog sum expense --field amount --since 2026-01-01` |
| `compute` | calculate the derived values of objects (totals, statistics, scores) and store them | `sum` (prints one number), `reindex`, `render` | `myprog compute invoice --since 2026-11-01` |
| `render` | make the output form of an object (PDF, image, page) as a file; the object stays as it is | `convert` (the object's own format), `print`, `export` (data as CSV) | `myprog render invoice 2026-114 --output invoice.pdf` |
| `classify` | give objects categories by rules or a model | `tag` (chosen by the user) | `myprog classify mail --since 2026-11-01` |
| `summarize` | write a short summary of the text of an object | `sum` (adds numbers), `translate` | `myprog summarize document 17` |
| `translate` | translate the text of an object into another language | `convert`, the global option `--lang` (the language of the messages) | `myprog translate document 17 --into de` |
| `check`, `repair` | check the objects of a type against their own rules and report what is wrong, changing nothing; fix what `check` found | `verify` (a backup), `health` (the program), `reindex` | `myprog check document` |

*Content and formats*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `convert` | change the stored format of an object (an image to PNG, a document to PDF/A) | `render` (a file of the output form), `export` | `myprog convert photo 812 --format png` |
| `compress`, `expand` | make the stored content of an object smaller without loss; give it back its original size | `compact` (the free space of a type), `extract` | `myprog compress scan 17` |
| `extract` | take a part out of an object as an object of its own (a file from an archive, a page, the text of a scan); the object stays whole | `split` (divides all of it), `expand` | `myprog extract archive 3 --path invoices/2026-114.pdf` |
| `strip` | remove the metadata embedded in a file (location, camera, author) and keep its content | `anonymize` (fields of records), `redact` (visible content) | `myprog strip photo 812` |
| `anonymize` | replace the personal data in the fields of objects, so that no person can be named; the objects stay | `del` (gone), `strip`, `redact` | `myprog anonymize customer --until 2019-12-31` |
| `redact` | black out chosen parts of the visible content of a document for good | `strip`, `anonymize`, `edit` | `myprog redact document 17 --pages 2 --pattern IBAN` |
| `rotate`, `scale`, `crop`, `trim` | turn an image or a video; change its size; cut away its edges; cut away the start or the end of audio or video | `convert` (the format), `edit` (fields), `split` | `myprog rotate photo 812 --degrees 90` |

*People and the outside*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `send` | send an object or a message to one recipient (mail, chat, another service) | `wall` (everyone signed in), `publish`, `export` | `myprog send invoice 2026-114 --to customer@example.com` |
| `wall` | send a notice to every signed-in user | `send` (one recipient), a notification over the user's services (UI-16) | `myprog wall --text "Maintenance at 18:00"` |
| `invite` | invite a person to the program; the account comes when they accept | `new user` (made at once), `send` | `myprog invite user --email anna@example.com` |
| `subscribe`, `unsubscribe` | let an account be told of the changes to an object; stop it | `monitor` (live values), `send` | `myprog subscribe project apollo --user anna` |
| `connect`, `disconnect` | connect the program to an account at an outside service (sign in there, keep the access); remove the connection | `link` (between the program's own objects), `set` | `myprog connect calendar --service caldav` |
| `synchronize` | bring an object type and an outside service to the same state in both directions; conflicts wait for `resolve` | `import`, `export` (one direction), `copy` | `myprog synchronize contact --service carddav` |
| `ping` | ask an outside service or a device whether it answers, and how fast | `health`, `status` (the program itself) | `myprog ping printer office` |
| `discover` | look for devices or services the program could add (on the network, on a bus) | `find` (the program's own objects), `ping` (one that is known) | `myprog discover printer` |
| `allocate`, `deallocate` | give a share of a limited resource (seats, licenses, rooms, storage) to an account or an object; give it back | `assign` (responsibility), `avail` (shows what is free) | `myprog allocate seat --user anna --count 2` |
| `avail` | show free capacity: free dates, stock, space | `dir` (the objects themselves), `status` (the state of the program) | `myprog avail room --since 2026-12-01 --until 2026-12-07` |
| `renew` | extend the validity of something that expires (a subscription, a certificate, a token) | `defer` (a start or a due date) | `myprog renew certificate shop` |

*Media and devices*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `print` | send an object to a printer or a print queue | `render` (a file), `export` | `myprog print invoice 2026-114 --device office` |
| `plot` | draw values as a chart, at the terminal or into an image file | `render` (one object), `sum` | `myprog plot metric temperature --since 2026-11-01` |
| `play`, `record` | play an audio or video object on an output; record from an input into a new object | `run` (a task), `scan` | `myprog play track 4 --device kitchen` |
| `say` | speak a text aloud through a speech output | `play` (a recording), `send` | `myprog say --text "Dinner is ready" --device kitchen` |
| `scan` | read pages from a scanner into new objects | `import` (files), `record` | `myprog scan document --device office --count 3` |

*Money*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `post` | make a draft entry final in the ledger; afterward only a counter entry changes it | `publish` (makes something visible), `edit` | `myprog post entry 2026-1204` |
| `void` | cancel a posted document by a counter document; both stay in the books | `del`, `undo`, `refund` | `myprog void invoice 2026-114 --reason "issued twice"` |
| `charge`, `refund` | take a payment from a customer's payment method; pay it back, fully or in part | `post`, `void` | `myprog refund payment 908 --amount 12.50` |

*Jobs*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `step` | run exactly the next open item of a job, then stop it again | `cont` (all the rest), `skip`, `run` (a new job) | `myprog step job 42` |
| `skip` | pass over the next open item of a job; it counts as skipped, the job goes on | `step`, `retry`, `stop` | `myprog skip job 42` |
| `wait` | wait until a job has ended; the exit code says how it ended (ARC-11) | `type job` (the state now), `chain` | `myprog wait job 42` |
| `chain` | let a queued job start only when another has ended successfully | `run` (now), `wait` | `myprog chain job 43 --after-job 42` |
| `defer` | move the start of a queued job or the due date of an item to a later time | `hold` (a schedule), `nice`, `renew` | `myprog defer job 43 --at 2026-12-01T02:00` |
| `nice` | change the priority of a queued or running job | `stop` (cancels it), `hold` (a schedule), `defer` | `myprog nice job 42 --priority low` |
| `drain` | let a queue or a worker finish what it holds and take nothing new | `stop` (cancels), `hold` (a schedule) | `myprog drain queue imports` |
| `tail` | show the last lines of a job's output or a log; with `--follow` keep showing new ones | `type job` (all of it), `monitor` | `myprog tail job 42 --follow` |
| `monitor` | show live values (load, a queue, a device) at a terminal, refreshed until stopped; with `--json` one line of JSON per refresh | `status` (once), `tail` (lines of output) | `myprog monitor queue` |

**Why.** A verb that means the same everywhere is learned once. Fixed meanings also let agents guess commands
correctly, and the list for functions a program adds gives them the word for a common function before they invent
one.

**Rejected alternatives.** "Let each project choose its verbs": every program would speak a dialect. "Fixed verbs
only for what the template builds": every program would find its own word for a recycle bin or a bulk change.

**Applies when.** Every command.

---

## CLI-05 Global options

**Rule.** These options work with every command, also after the command:

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | help for the program or the command |
| `--version` | program version (global only); in a terminal below the banner |
| `-v`, `-vv` | more output: INFO, DEBUG logs on stderr |
| `-q` | errors only |
| `--json` | machine-readable output (CLI-06) |
| `-y`, `--yes` | confirm without asking (CLI-07) |
| `-n`, `--dry-run` | show exactly what would happen, change nothing |
| `--lang <code>` | language of messages |
| `--no-color` | no colors; the environment variable `NO_COLOR` does the same |

Only these options have short forms. There are no commands `help` or `ver` and no `/?`, in the shell neither. The one
exception to "also after the command" is `manage` (UI-04): every word after it goes to Django unchanged, so the
program's own options stand before it.

`--version` prints the version line `myprog 1.4.2 (Aquarium Reef 1.0.0, Python 3.15.3)`, the Aquarium version from
`[standards]` (REL-12). In a terminal the program's banner `src/app/banner.txt` stands above it, and the line speaks
in the Aquarium tone (`myprog Version 1.4.2 (…)`, CLI-12); never with `--json` or `-q`, in a pipe or in a log. The banner is printable ASCII, LF, no tabs or trailing spaces, at most 60 columns and
10 lines: a picture or the program's name, no other words, and below it the line `><(((o> built with Aquarium`,
which the template brings and the user may remove; kept, it stays the last line, unchanged (SET-10). It is the one `.txt` of the program (FMT-03); a structural test keeps its form.

**Why.** Users and scripts expect `--help` and `--version`. A small, fixed set of global options works the same in
every Aquarium program.

**Rejected alternatives.** "A `help` command next to `--help`": two names for one thing (CLI-08). "Short forms for
project options": they collide across programs and are hard to remember.

**Applies when.** Every command.

---

## CLI-06 Output, `--json` schema, exit codes

**Rule.**

- Data goes to stdout; messages, progress and logs go to stderr, so that output can be piped.
- `--json` prints the result in a fixed, versioned schema (`schema_version`), described in the catalog and tested.
  Descriptions in `--help --json` are always in English plus the UI languages.
- Exit codes follow ARC-11.
- **Lists come in pages:** every `dir` takes `--limit` and `--after <cursor>`, and its result names `next`, the
  cursor of the next page (`null` on the last); the human output names it on stderr. The cursor holds the sort key
  of the last entry, so a page starts behind it even when entries came or went (keyset, never an offset); stores
  read only the page. The CLI shows all without `--limit`; the API and MCP have a default and a maximum (UI-18).
- `NO_COLOR` is respected, and information never depends on color alone (CLI-12).
- Human output uses texts from i18n (UI-15); the CLI output module is the one place that writes user output.

**Why.** Separate channels and a stable JSON schema let scripts and agents rely on the output; a schema version lets
it evolve without breaking them. Pages keep long lists cheap for every way the same: the CLI, the API and MCP.

**Rejected alternatives.** "Parse the human output": it changes with every wording fix. "JSON without a schema
version": consumers cannot tell which form they are reading. "Pages by offset": an entry added or removed between
two calls shifts every later page, so entries are skipped or shown twice. "Pages only in the API": every page would
read the whole list.

**Applies when.** Every command.

---

## CLI-07 Confirmation and `--yes`; no silent destruction

**Rule.** Commands that delete or overwrite data ask for confirmation; a change the user can undo with the same command
(for example `set`) does not, nor does the clean-up after `backup`, which removes old backups as the user set it in
`backup.keep` (BAK-01). The warning names the scope and the effect ("2,314 files in /media/photos will be
overwritten"). Without a terminal and without `--yes`, the command aborts with exit
code 2. `--dry-run` shows exactly what would happen. There is no `--force`; confirmation always goes through `--yes`.
The chosen data protection (DAT) applies in addition. Over the HTTP API the confirmation is a dry run
followed by a call with `confirm: true`; the Vue app shows the preview in `confirm()` (UI-07, UI-18).

**Why.** Destruction must be deliberate. Aborting without a terminal makes a forgotten `--yes` in a script fail safely
instead of hanging or proceeding.

**Rejected alternatives.** "Proceed without asking when there is no terminal": a script typo could wipe data.
"`--force` next to `--yes`": two flags for one decision.

**Applies when.** Every command that deletes or overwrites data.

---

## CLI-08 One name per thing: no aliases, lowercase only

**Rule.** Every command, object type and option has exactly one name. No aliases, no synonyms, no uppercase, no
underscores or camelCase, no unlisted abbreviations, no hidden commands. Uppercase input in the shell produces a hint
with the correct lowercase name, not an alias.

**Why.** Aliases double what users, documentation, tests and agents have to know, and they make the parity and drift
tests ambiguous.

**Rejected alternatives.** "Aliases for convenience (`ls` for `dir`)": convenience for one user is confusion for the
next, and agents use whichever they saw first.

**Applies when.** Every command.

---

## CLI-09 Interactive shell

**Rule.** `myprog shell` starts an interactive shell with the same commands as single calls, without the program name.
The only shell-specific commands are `cls` (clear the screen) and `exit`. There are no other commands with the same
effect (no `clear`, `quit`, `bye`). In a terminal the shell greets with the banner (CLI-05), never in a pipe; `cls`
clears the screen and shows the banner again. The prompt is `myprog>`. At a terminal the shell edits its line with
`prompt_toolkit`: suggestions from the history as you type, the words that name a command highlighted, and a menu on
Tab with verbs, objects and options from the command catalog (CLI-02); a pipe reads plain lines. The shell is part of
the core.

**Why.** Users who work with the program for a while want a session instead of retyping the program name; with
identical commands, nothing new has to be learned.

**Rejected alternatives.** "A shell with its own command set": two vocabularies for one program. "No shell": the
container would have to be started for every single command. "`readline` from the standard library": no menu, no
suggestions, and no highlighting from the catalog.

---

## CLI-10 Creating project-specific commands

**Rule.** Every new command is created in these steps and recorded in the plan (function ID, acceptance criteria). The
steps always end with a command: a function is never left out, cut down or put off because no word seems to fit, and
it always ends up in the form of every other command.

1. **Action and object:** what does the user do, and to what? One command does exactly one action on exactly one
   object type.
2. **Verb, in this order; the first that fits exactly is taken, and only one:**
   1. a verb of CLI-04 whose fixed meaning fits exactly: the fixed verbs of its first table, then the verbs for
      functions a program adds. Where two seem to fit, "Not the same as" decides; a verb is never chosen for its
      sound;
   2. an object instead of a verb: an action that creates, changes or ends something with a life of its own (a
      booking, a loan, a comment, an invoice) makes that thing an object type with `new`, `edit`, `del` or `close`,
      never a verb of its own;
   3. a task instead of a verb: a process of several steps that the program runs by name is a task, started with
      `run <task>` as a job (DAT-10), never a verb of its own;
   4. a verb of the program's own whose meaning fits exactly (`OWN` in `app/catalog/verbs.py`);
   5. only then a new verb, made by step 3.
3. **A new verb**, made only when step 2 found none:
   - **Source, in this order:** the name of a POSIX utility that is a whole English word and whose purpose is this
     action; otherwise a plain English verb. Never an abbreviation: the only short verbs are those of CLI-04 (`cont`,
     `dir`, `del`, `ren`, `renum`, `avail`). Never a forbidden word of the table below, never a word for something a
     verb of CLI-04 already does.
   - **Form:** one word of the letters a to z, at least three, imperative, written out, American spelling; no hyphen,
     no digit, no program name in it. Its reversal, where the action has one, is made in the same step: `un` and the
     verb where English writes it so (`unlink`), otherwise the common opposite (`reopen`).
   - **The check for doubles,** complete, every time: the word is none of the verbs of CLI-04, of the program's own
     verbs and of the forbidden words. It means nothing one of them means: for each verb of near meaning one sentence
     names the difference, and where no difference can be named, that verb is taken instead and the new word is dropped.
     It is no object type, no argument or option name, no global option (CLI-05), no shell command (`cls`, `exit`) and
     no name of a part of Aquarium (Steward, Watcher, Regulator, Halo, Sanctum, gateway, Deputy and the names of the
     variant's own processes). It has no second common meaning in the program's own field that would read differently
     there (`post` is the ledger, never a message on a board).
   - **Record:** the verb goes into `OWN` in `app/catalog/verbs.py` with the sentences of the check, and its meaning
     into i18n as `verb.<name>` in every UI language (UI-15). From then on it means the same for every object type,
     and its meaning is never changed or widened. The catalog refuses a verb that is neither in CLI-04 nor in `OWN`,
     and every forbidden word; `docs/cli.md` lists the verbs with their meaning.
4. **Object type:** singular, lowercase, hyphenated. An existing type is reused with its meaning; a new type is
   registered with a description in the catalog. One name per thing across all modules: never a second type for the
   same thing, never one name for two things. Commands without an object (for example `backup`) only when there is
   exactly one target.
5. **Arguments:** identifiers and paths as positional arguments, at most two. Everything else as `--option`.
6. **Options:** reuse existing option names with the same meaning (`--status`, `--since`, `--until`, `--limit`,
   `--after`, `--sort`, `--reverse`, `--input`, `--output`, `--all`, `--name`, and those of the examples in CLI-04,
   such as `--user`, `--reason`, `--text`, `--device`, `--count`). New options long and hyphenated, without a short
   form, checked like a verb: never a second name for an existing option, never an existing name with a new meaning.
   No `--force`. No yes/no values as positional arguments. An option qualifies the action (which objects, where to,
   in which form); it never changes the action itself: no `--delete` on `edit`, no `--mode copy|move`, no verb in an
   option name.
7. **Putting it together:** the verb never carries an object or a second verb (`import-photos`, `dir-and-del`), and
   the object never carries a verb (`photo-export`). The same action on another object type takes the same verb
   (`archive photo`, `archive album`). A command that changes many objects selects them with the filters of `dir`,
   names their count in its confirmation and supports `--dry-run`. A command that only reads changes nothing. A module
   the agent builds follows the same steps: it brings object types, never a grammar of its own.
8. **Classify:** permission level (`read`, `operate`, `admin`), changes data yes/no, deletes yes/no, confirmation
   yes/no, data protection; whether it changes a record several people may change, which then carries a version
   (UI-18); whether it is expensive enough for a limit of API calls.
9. **Register in the catalog** (CLI-02); parser, shell command, MCP tool, help and documentation follow.
10. **Test:** parser test, parity test, JSON schema test, confirmation and `--yes` tests for changing commands, doc
    drift test; the catalog test checks every verb of the program against these rules.

**Forbidden words.** None of these is ever a verb; the verbs in the second column do their work. `restore` is the
backup only: an object comes back from the recycle bin with `undelete`.

| Never | Use |
| --- | --- |
| `ls`, `list`, `vdir`, `filter` | `dir` |
| `show`, `get`, `cat`, `view`, `display`, `info`, `inspect`, `open`, `preview` | `type` |
| `create`, `add`, `make`, `generate`, `register`, `bill`, `invoice`, `schedule` | `new` |
| `note`, `comment`, `annotate` | `new`, `edit` |
| `update`, `modify`, `change`, `alter`, `patch` | `edit` |
| `rm`, `remove`, `delete`, `unregister`, `trash`, `erase`, `destroy` | `del` |
| `duplicate`, `clone` | `copy` |
| `transfer`, `relocate` | `move`, `send` |
| `rename` | `ren` |
| `search`, `query`, `locate`, `grep` | `find` |
| `config`, `configure`, `setup` | `set` |
| `reset` | `set`, `revert` |
| `start`, `execute`, `exec`, `invoke`, `launch`, `trigger`, `queue`, `enqueue`, `batch` | `run` |
| `cancel`, `abort`, `kill`, `halt`, `terminate` | `stop` |
| `resume`, `continue`, `restart`, `rerun` | `cont`, `retry`, `unhold` |
| `pause`, `unpause`, `release` | `hold`, `unhold` |
| `enable`, `disable`, `activate`, `deactivate` | `unhold`, `hold`, `reinstate`, `suspend` |
| `recover`, `unerase` | `undelete` |
| `wipe`, `shred`, `empty`, `clear` | `expunge`, `del` |
| `combine`, `join`, `consolidate` | `merge` |
| `match` | `collate` |
| `rebuild`, `index` | `reindex` |
| `refresh`, `regenerate`, `reload` | `reindex`, `render`, `compute` |
| `calculate`, `recalculate`, `recompute`, `aggregate` | `compute` |
| `total`, `tally`, `measure` | `sum`, `count`, `average` |
| `bulk-edit` | `replace` |
| `protect`, `unprotect`, `lock`, `unlock`, `freeze`, `thaw`, `seal`, `unseal` | `guard`, `unguard` |
| `hide`, `unhide`, `retire`, `unarchive`, `recall`, `shelve` | `archive`, `retrieve` |
| `rollback` | `revert` |
| `checkpoint`, `snapshot` | `backup` |
| `share`, `unshare`, `allow`, `permit`, `authorize` | `grant`, `revoke` |
| `block`, `unblock`, `ban`, `unban` | `suspend`, `reinstate` |
| `confirm`, `accept`, `deny`, `decline`, `refuse` | `approve`, `reject` |
| `request` | `submit` |
| `complete`, `finish` | `close` |
| `deploy`, `unlist` | `publish`, `unpublish` |
| `follow`, `unfollow`, `watch`, `unwatch`, `mute`, `unmute` | `subscribe`, `unsubscribe`, `monitor` |
| `notify`, `message`, `mail`, `email`, `forward`, `broadcast`, `announce` | `send`, `wall` |
| `sync`, `mirror` | `synchronize` |
| `upload`, `download`, `load`, `save`, `fetch`, `pull`, `push`, `receive` | `import`, `export` |
| `attach`, `detach`, `bind`, `unbind` | `link`, `unlink`, `connect`, `disconnect` |
| `diff` | `compare` |
| `zip`, `unzip`, `pack`, `unpack`, `gzip`, `decompress`, `deflate`, `inflate` | `compress`, `expand` |
| `encode`, `decode`, `transcode`, `transform`, `format`, `build`, `compile`, `report` | `convert`, `render` |
| `resize` | `scale` |
| `turn` | `rotate` |
| `cut` | `crop`, `trim`, `split` |
| `validate`, `lint`, `test`, `analyze`, `fix`, `heal` | `check`, `repair` |
| `optimize`, `vacuum`, `defrag`, `squeeze`, `shrink`, `tidy`, `clean`, `cleanup` | `compact`, `purge`, `expunge` |
| `sort`, `order`, `reorder`, `arrange`, `randomize`, `exchange` | `renum`, `swap`, `shuffle`, `move` |
| `group`, `label`, `categorize` | `tag`, `classify`, `move` |
| `mark`, `unmark` | `flag`, `unflag` |
| `chart`, `graph`, `draw` | `plot` |
| `speak` | `say` |
| `capture` | `record`, `scan` |
| `detect`, `probe` | `discover`, `ping` |
| `book`, `reserve`, `allot`, `free` | `allocate`, `deallocate` |
| `settle` | `reconcile`, `close` |
| `claim`, `delegate` | `assign` |
| `mask`, `censor`, `scrub`, `pseudonymize` | `redact`, `anonymize` |
| `extend` | `renew` |
| `postpone`, `delay`, `snooze`, `reschedule` | `defer` |
| `prioritize`, `renice` | `nice` |
| `top` | `monitor` |

**Why.** A fixed procedure makes commands created by different agents in different sessions look as if one person
designed them. A large fixed vocabulary leaves a new word for the rare case, and the check for doubles keeps that word
from becoming a second name for an existing thing (CLI-08).

**Rejected alternatives.** "Name commands case by case": that is how `list`, `ls` and `show` end up side by side.
"The commands of a shell as the vocabulary": a shell has several words for one action (`ls`, `dir`, `vdir`),
abbreviations, and meanings that only the shell knows. "Leave a function out when no verb fits": the program would be
incomplete for the sake of a word.

**Applies when.** Every new or changed command.

---

## CLI-11 Discovery chain for AI agents

**Rule.** An AI agent must find the commands easily, and the way there is described exactly:

1. the README section "For AI agents and scripts", which names the next steps,
2. `docs/cli.md`, generated from the catalog,
3. `myprog --help --json`, with a fixed schema version,
4. OCI image labels pointing to the documentation and the command reference,
5. `/llms.txt` for programs with a web interface,
6. the MCP server's `tools/list` (MCP).

`AGENTS.md` names the same chain.

**Why.** Agents increasingly operate programs, not just build them. A known, documented chain lets any agent find the
full command set without reading code.

**Rejected alternatives.** "Agents can read the source": slow, error-prone and impossible from outside the container.

---

## CLI-12 The look: a modern Linux CLI in the Aquarium tone

**Rule.** The CLI looks and behaves like a modern Linux tool (`gh`, `uv`, `cargo`); the Aquarium tone lives in its
messages, never in how it is operated (exit codes, streams, `--json` and `NO_COLOR` stay the Linux standard, CLI-05,
CLI-06). The commands and messages are the Aquarium CLI's own: no text of the program says where a word or a phrase
comes from, and a structural test keeps it so.

- **Colors:** meaning colors only (green success, red errors, yellow warnings, dim for side notes), plus **one accent
  color** for the banner, command names, options, IDs and the prompt. The accent never carries a meaning. It is the
  dark value of `color-accent` in `config/frontend/ui.json`, repeated once in the CLI output module; a structural test
  keeps both equal (PRI-13). Terminals with fewer colors get the nearest ones.
- **One place:** only the CLI output module uses `rich`, and it builds a colored line from text parts, never from a
  markup string; file names and values from outside are escaped as in the log (SEC-01) and cannot steer the terminal
  or forge markup. Help lines carry roles (heading, accent, dim) that the output module paints; documents and tests
  read the same lines as plain text.
- **Flair only for people:** banner, the marks ✔ and ✖, color and the Aquarium tone appear only at a terminal, never
  with `--json` or `-q`, in a pipe or in a log; `NO_COLOR` and `--no-color` switch the colors off. The words carry the
  meaning, so nothing is lost without the flair. `serve` writes no flair to the container log, only its banner.
- **Help:** the program's own lines from the catalog and i18n; headings bold, commands, verbs and options in the
  accent color, objects plain, separators and placeholders dim. The help of the program is compact by verb: one line
  per verb in catalog order, a command without an object with its summary, a verb with objects listing them with `·`;
  a long list continues indented and is never cut. Details come with `myprog <verb> --help`. Without any argument at a
  terminal the program shows the banner, name and version, the usage and three hints (`--help`, `status`, `shell`),
  no list of commands; without a terminal the same text without banner and color. The exit code stays 2.
- **Errors and hints:** `Error:` and the message in one line, then `Hint:` lines with what to do next. Sizes are
  written for people (`1.2 GB`), never as raw bytes.
- **The Aquarium tone is a fixed list.** A pattern is added here first:

| Occasion | Message |
| --- | --- |
| unknown command | `Error: Bad command or file name: 'dri'`, then `Hint: Did you mean 'myprog dir'?` |
| unknown option | `Error: Invalid switch: --frobnicate` |
| confirmation (CLI-07) | `Are you sure (Y/N)?` (German: `Sind Sie sicher (J/N)?`), Y and J in capitals like N |
| what the answer would do | above the question, if the preview counts: `Warning: 17 files will be changed!` |
| `--version` at a terminal | `myprog Version 1.4.2 (…)` below the banner |
| `status` | one row per part that can be up or down: `✔ volume data  READY  /data · 12.4 GB free`, `✖ …  NOT READY`, `✔ web  ONLINE`; a part that is off by design (the web interface without `serve`) has no mark and says `OFFLINE` |
| after a `dir` list | on stderr: `214 files · 1.2 GB` (a count, and the size where there is one) |
| a long job at a terminal | a bar on stderr: `64 percent completed  1,532/2,391`, gone when the job ends |
| job ended | `✔ Job 61 is finished.` / `✖ Job 61 failed; type job 61 shows why.` |
| a job that did not go through | `Hint:` lines for `cont job`, `retry job` and, once something changed, `undo job` |
| `cls` in the shell | an empty screen, then the banner |

The marks ✔ and ✖, the footer and the bar are flair: a pipe, `-q` and a log get the state words (`READY`, `ONLINE`) and
the counts in the report, never the marks.

**Why.** A tool that looks like the ones people use every day needs no learning, and a few fixed phrases give every
Aquarium program the same face without costing anyone a script: everything a script reads stays as it was. One accent
color from the web theme makes the program recognizable in both interfaces. Keeping every use of `rich` in one module
is how foreign text is kept from turning into markup or control codes.

**Rejected alternatives.** "Typer or `rich-argparse`": a second place that defines commands, or a help the catalog does
not produce (CLI-02). "Sizes as raw byte counts": unreadable for people. "A prompt after a failed step that asks
whether to abort, retry or go on": it blocks scripts and the web interface. "Colors from the terminal theme only": the
program would have no recognizable color. "Flair in pipes and logs": it breaks parsers and fills logs with control
codes.

**Applies when.** Every command and message of the CLI and the shell.
