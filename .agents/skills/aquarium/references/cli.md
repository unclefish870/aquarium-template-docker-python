# Command line (CLI)

The Aquarium command standard: one command catalog, Linux structure with DOS verbs, one name per thing, the same
commands in single calls, the interactive shell and the MCP server. Load this file whenever a command is planned,
added or changed. `myprog` stands for the program name (SET-10).

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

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

**Applies when.** Always.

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

**Applies when.** Always.

---

## CLI-03 Command form: Linux structure, DOS verbs

**Rule.** Every command has this form:

```text
myprog [global options] <verb> [<object>] [<arguments>] [--options]
```

- Everything lowercase; names of several words use hyphens (`--keep-last`, `photo-album`).
- The verb comes first, then the object. A DOS verb if one fits exactly; otherwise a standard verb (CLI-04); otherwise
  a new English verb (CLI-10).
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

**Why.** Linux conventions make the commands work with pipes, scripts and every tool that expects them. DOS verbs are
short, well known and unambiguous, and they give every program the same vocabulary.

**Rejected alternatives.** "Subcommand per object (`myprog job list`)": the object-first form multiplies verbs per
object and invites different verbs for the same action. "Pure Unix verbs (`ls`, `rm`)": cryptic for users without a
Linux background.

**Applies when.** Every command.

---

## CLI-04 Fixed verbs and their meaning

**Rule.** These verbs have a fixed meaning, which is never reinterpreted:

| Verb | Origin | Meaning |
| --- | --- | --- |
| `dir` | DOS | list objects of a type, in pages (CLI-06); `--sort name\|date\|size`, `--reverse`, `--limit`, `--after`, `--since`, `--until`, type-specific filters |
| `type` | DOS | show one object completely |
| `new` | – | create an object |
| `edit` | DOS | change fields of an object (`--field value`) |
| `del` | DOS | delete an object (confirmation) |
| `copy` | DOS | duplicate an object |
| `move` | DOS | move an object to another place or group |
| `ren` | DOS | rename an object |
| `find` | DOS | search objects by text or properties |
| `tree` | DOS | show a hierarchy |
| `set` | DOS | settings: `set` (all), `set <key>`, `set <key> <value>`, `set <key> --reset`; `--role <role>` or `--user <name>` for one role or account (FMT-10) |
| `backup`, `restore`, `verify` | DOS | create, restore, verify a backup |
| `run` | – | start a defined task or pipeline as a job |
| `stop` | – | cancel a running job |
| `resume`, `retry` | – | continue a job; retry its failed items |
| `undo` | – | reverse the recorded changes of a job (data protection, DAT-12) |
| `import`, `export` | – | take data in from outside; give data out (`export <object>`: every row of `dir <object>` as CSV, DAT-06) |
| `migrate` | – | bring a database outside `/config` to the revisions of this version (`migrate external`, DAT-13) |
| `health`, `status` | Linux/Docker | state for the health check (exit code and a short line only); overview like the status page |
| `serve`, `shell`, `mcp`, `manage` | – | web server, interactive shell, MCP server (only with the block `external-access`, MCP-01), Django's maintenance commands (UI-04) |

**Why.** A verb that means the same everywhere is learned once. Fixed meanings also let agents guess commands
correctly.

**Rejected alternatives.** "Let each project choose its verbs": every program would speak a dialect.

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

`--version` prints the version line `myprog 1.4.2 (Aquarium 1.0.0, Python 3.14.8)`, the Aquarium version from
`[standards]` (REL-12). In a terminal the program's banner `src/app/banner.txt` stands above it, and the line speaks
in the tone of MS-DOS (`myprog Version 1.4.2 (…)`, CLI-12); never with `--json` or `-q`, in a pipe or in a log. The banner is printable ASCII, LF, no tabs or trailing spaces, at most 60 columns and
10 lines; its last line is always `><(((o> built with Aquarium`, above it only a picture or the program's name, no
other words (SET-10). It is the one `.txt` of the program (FMT-03); a structural test keeps its form.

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

**Applies when.** Always.

---

## CLI-10 Creating project-specific commands

**Rule.** Every new command is created in these steps and recorded in the plan (function ID, acceptance criteria):

1. **Action and object:** what does the user do, and to what? One command does exactly one action on exactly one
   object type.
2. **Verb, in this order:** (a) a verb from CLI-04 whose fixed meaning fits exactly; (b) otherwise a new English verb:
   one word, imperative, lowercase, no abbreviation, not a synonym of an existing verb. Forbidden, for example: `ls`,
   `list`, `show`, `get`, `rm`, `remove`, `create`, `add`, `update`, `start`, `cancel`, `clear`. A new verb is added
   to the project's verb table in `docs/cli.md` and then means the same for every object type.
3. **Object type:** singular, lowercase, hyphenated. An existing type is reused; a new type is registered with a
   description in the catalog. Commands without an object (for example `backup`) only when there is exactly one
   target.
4. **Arguments:** identifiers and paths as positional arguments, at most two. Everything else as `--option`.
5. **Options:** reuse existing option names with the same meaning (`--status`, `--since`, `--until`, `--limit`,
   `--after`, `--sort`, `--reverse`, `--input`, `--output`, `--all`, `--name`). New options long and hyphenated, without a short
   form. No `--force`. No yes/no values as positional arguments.
6. **Classify:** permission level (`read`, `operate`, `admin`), changes data yes/no, deletes yes/no, confirmation
   yes/no, data protection; whether it changes a record several people may change, which then carries a version
   (UI-18); whether it is expensive enough for a limit of API calls.
7. **Register in the catalog** (CLI-02); parser, shell command, MCP tool, help and documentation follow.
8. **Test:** parser test, parity test, JSON schema test, confirmation and `--yes` tests for changing commands, doc
   drift test.

**Why.** A fixed procedure makes commands created by different agents in different sessions look as if one person
designed them.

**Rejected alternatives.** "Name commands case by case": that is how `list`, `ls` and `show` end up side by side.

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

**Applies when.** Always.

---

## CLI-12 The look: a modern Linux CLI with DOS flavour

**Rule.** The CLI looks and behaves like a modern Linux tool (`gh`, `uv`, `cargo`); the wording of MS-DOS lives in its
messages as a quiet easter egg, never in how it is operated (exit codes, streams, `--json` and `NO_COLOR` stay the
Linux standard, CLI-05, CLI-06).

- **Colors:** meaning colors only (green success, red errors, yellow warnings, dim for side notes), plus **one accent
  color** for the banner, command names, options, IDs and the prompt. The accent never carries a meaning. It is the
  dark value of `color-accent` in `config/frontend/ui.json`, repeated once in the CLI output module; a structural test
  keeps both equal (PRI-13). Terminals with fewer colors get the nearest ones.
- **One place:** only the CLI output module uses `rich`, and it builds a colored line from text parts, never from a
  markup string; file names and values from outside are escaped as in the log (SEC-01) and cannot steer the terminal
  or forge markup. Help lines carry roles (heading, accent, dim) that the output module paints; documents and tests
  read the same lines as plain text.
- **Flair only for people:** banner, the marks ✔ and ✖, color and the DOS tone appear only at a terminal, never with
  `--json` or `-q`, in a pipe or in a log; `NO_COLOR` and `--no-color` switch the colors off. The words carry the
  meaning, so nothing is lost without the flair. `serve` writes no flair to the container log, only its banner.
- **Help:** the program's own lines from the catalog and i18n; headings bold, commands, verbs and options in the
  accent color, objects plain, separators and placeholders dim. The help of the program is compact by verb: one line
  per verb in catalog order, a command without an object with its summary, a verb with objects listing them with `·`;
  a long list continues indented and is never cut. Details come with `myprog <verb> --help`. Without any argument at a
  terminal the program shows the banner, name and version, the usage and three hints (`--help`, `status`, `shell`),
  no list of commands; without a terminal the same text without banner and color. The exit code stays 2.
- **Errors and hints:** `Error:` and the message in one line, then `Hint:` lines with what to do next. Sizes are
  written for people (`1.2 GB`), never as raw bytes.
- **The DOS flavour is a fixed list.** A pattern is added here first:

| Occasion | Message |
| --- | --- |
| unknown command | `Error: Bad command or file name: 'dri'`, then `Hint: Did you mean 'myprog dir'?` |
| unknown option | `Error: Invalid switch: --frobnicate` |
| confirmation (CLI-07) | `Are you sure (Y/N)?` (German: `Sind Sie sicher (J/N)?`), Y and J in capitals like N |
| what the answer would do | above the question, if the preview counts: `Warning: 17 file(s) will be changed!` |
| `--version` at a terminal | `myprog Version 1.4.2 (…)` below the banner |
| `status` | one row per part that can be up or down: `✔ volume data  READY  /data · 12.4 GB free`, `✖ …  NOT READY`, `✔ web  ONLINE`; a part that is off by design (the web interface without `serve`) has no mark and says `OFFLINE` |
| after a `dir` list | on stderr: `214 file(s) · 1.2 GB` (a count, and the size where there is one) |
| a long job at a terminal | a bar on stderr: `64 percent completed  1,532/2,391`, gone when the job ends |
| job ended | `✔ Job 61 is finished.` / `✖ Job 61 failed; type job 61 shows why.` |
| a job that did not go through | `Hint:` lines for `resume job`, `retry job` and, once something changed, `undo job` |
| `cls` in the shell | an empty screen, then the banner |

The marks ✔ and ✖, the footer and the bar are flair: a pipe, `-q` and a log get the state words (`READY`, `ONLINE`) and
the counts in the report, never the marks.

**Why.** A tool that looks like the ones people use every day needs no learning, and a little DOS wording gives the
program a face without costing anyone a script: everything a script reads stays as it was. One accent color from the
web theme makes the program recognizable in both interfaces. Keeping every use of `rich` in one module is how foreign
text is kept from turning into markup or control codes.

**Rejected alternatives.** "Typer or `rich-argparse`": a second place that defines commands, or a help the catalog does
not produce (CLI-02). "DOS byte counts and a prompt `Abort, Retry, Fail?`": the first is unreadable today, the second
blocks scripts and the web interface. "Colors from the terminal theme only": the program would have no recognizable
color. "Flair in pipes and logs": it breaks parsers and fills logs with control codes.

**Applies when.** Every command and message of the CLI and the shell.
