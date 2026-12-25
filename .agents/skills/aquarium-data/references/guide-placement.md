# Guide: where each piece of data lives

How to decide, for every piece of data, which side of the border it is on, whether it is data at all or code, and
which store holds it. Not binding by itself; the rules are DAT-01, DAT-02, DAT-03, DAT-07, DAT-09, DAT-13, DAT-15 and
FMT-01 in `rules-persistence.md` and `rules-data-formats.md`. Decide before the code: the answer goes into the plan
(`working_data`, `data_retention`, `backup` in PLN-05) and into the data map.

## 1. Two sides, and why the border is fixed

| | Program data, inside | Working data, outside |
| --- | --- | --- |
| Where | `/config`: `core.sqlite`, `program.sqlite`, `documents/`, `program/<module>/`, keys | `/data/<folder>/`, external paths, the program's own external database |
| Size | small, bounded by rules (DAT-17) | as large as the user's work; bounded only as the user decided |
| Belongs to | the program, this installation | the user |
| Backup | always, in every archive (BAK-02) | the program's own external database always; files as the user decided (BAK-08) |
| On update | migrated after a backup (DAT-04) | never touched by an update |
| Who reaches it | the Sanctum: Django's ORM, the Scribe, `ConfigFiles` | the gateways: the file gateway, the relational database gateway |
| Without the program | worthless; it describes this program's state | still valuable; other tools open it |

The border keeps a backup of the program small and fast, lets an update replace and migrate the program's state
without risk for the user's work, and keeps the user's work readable without the program. Mixing the two breaks all
three: a backup of `/config` that carries gigabytes of photos, an update that migrates the user's records, a NAS folder
the user cannot read because its meaning is in a table inside the container.

## 2. The four questions

Ask them in this order for every new piece of data; the first answer that fits decides.

1. **Is it the user's content, or made for the user?** The user would want to keep it, open it with another tool,
   search it, or take it along to another program. → **working data, outside.**
2. **Does the program need it to run, or does it say how the program behaves?** Without it the program would not
   start, would refuse work, or would work differently. → **program data, inside.**
3. **Is it derived from other data?** It follows its source, and lies in a folder or table of its own, marked as
   derived (it can be made again, so it may go when space is short).
4. **Is it both?** Split it. The content goes outside; what the program records to handle that content safely (which
   file came in, its SHA-256, which job made it, what an undo needs) stays inside.

A user typing something in is not the test: a user also types settings, rules and schedules, which are program data.
The test is what the data **is for**: content the program works on, or instructions and records of the program.

## 3. Cases

| Data | Side | Store | Why |
| --- | --- | --- | --- |
| an account, its role, its password hash, its two factors | inside | `core.sqlite` | the program's frame |
| a session, a sign-in attempt | inside | `core.sqlite`, Halo 2 for the sessions | the program's frame |
| a setting of the program, of a role or of an account | inside | table `setting`, defined in `settings.xml` | says how the program behaves (FMT-07) |
| an account's dashboard layout | inside | document in `documents/dashboard.tinydb` | an account's preference, a whole document |
| patterns a checksum job leaves out | inside | `program.sqlite`, table of the module | a rule users keep to steer a job |
| a connection to another service, a webhook | inside | `core.sqlite` (UI-20) | how the program reaches out |
| a schedule, a job, its status, duration and exit code | inside | `core.sqlite` | the program's own work |
| a job's result file, a generated report | outside | `/data/<folder>/` | made for the user |
| a request that waits for an approval and is data of its own (one job's question is kept with the job) | inside | `program.sqlite` | the program's own work in progress (DAT-10) |
| the audit log, events, metrics | inside | `core.sqlite` | the program's records about itself |
| a search index over the module's own records (its rules, its bookkeeping) | inside | FTS5 table in `program.sqlite` | derived from program data |
| a note, an invoice, a customer, a booking the user writes | outside | external database (block `external-db`), or files under `/data` | the user's content |
| the categories or tags of those records | outside, with the records | the same external database | part of the content; the user would want them along |
| an uploaded photo, a scanned PDF, an imported CSV | outside | `/data/<folder>/` through the file gateway | the user's content |
| the path, size and SHA-256 of an uploaded file, written when it came in | inside | `program.sqlite` (`file_fingerprint` in the example) | the program's bookkeeping, to see a changed file (BAK-08) |
| a catalog of photos with their metadata that the user browses and searches | outside | external database | content derived from content, used as content |
| thumbnails and previews | outside | `/data/<folder>/` of their own | derived from working data |
| a search index of documents the user keeps | outside | PostgreSQL's full-text search, or SQLite on a local `/data` only | derived from working data (DAT-01) |
| copies of originals before a job changes them, the undo log of a job | copies outside (`/data/originals/`), the log inside | file gateway; table of the module | safeguard of DAT-12: the copy is content, the log is the program's record |
| an export of a list | neither kept | `/config/outbox/downloads/`, five minutes | handed over, then gone (DAT-06) |
| a backup | outside, fixed | `/data/backups/` | only the backup function writes there (BAK-05) |
| the tool directory and the system profile | inside | document in `documents/system.tinydb` | the program's record of its environment |
| the measured version and checksum of a tool | inside, a copy | a kept result in `documents/results.tinydb` | expensive to measure, cheap to make again (DAT-18) |
| units, currencies, tax rates, country codes, media types the program ships | inside, read only | the reference database from seeds | shipped lookup data (DAT-09) |
| the texts of the interface | inside | Git is the source, the start mirrors them into `core.sqlite` | the code reads them from the database |
| a password of another service, a key | neither | a Docker secret (SEC-05); generated keys under `/config/keys/` | never in a table, a document or a setting |
| a folder of another program (a photo library, a share of scans) | outside, not the program's | an external path, `read_only` when only read | never cleaned up, never locked (DAT-01) |
| a table of another system's database | outside, not the program's | a foreign database behind a port | never migrated, never backed up (DAT-13) |

When a case is not in the table, write the four answers into the plan, and ask the user where the answer depends on
how they will use the data (would they open it with another tool?). Never decide "inside, it is simpler".

## 4. Typical programs

- **A tool that sorts and checks files** (photos, scans, documents): the files lie under `/data` or in an external
  path; what the user keeps about them as content (albums, tags, ratings) is working data in the external database;
  the program's bookkeeping (what was imported, its SHA-256, which job changed what, the undo log) is in
  `program.sqlite`; the rules the user sets for the jobs (folders, patterns, naming schemes) are settings or a
  program table; thumbnails go to a folder of their own under `/data`.
- **A program that keeps records** (bookkeeping, inventory, a collection): every record, every category of them, every
  attachment is working data in the external database and under `/data`; the program keeps its accounts, settings,
  jobs and its rules for imports and reports inside; shipped lookups (currencies, units, tax rates) are reference data.
- **A program that watches or fetches** (a service, a feed, a device): the connection and its schedule are inside; what
  it fetches for the user is working data; its own state of the last fetch (a cursor, an ETag, the time) is program
  data in a table of the module, bounded to one row per source.

## 5. Data or code

DAT-15 makes everything the program keeps for itself or needs to know at runtime data, kept in the internal databases.
The code holds the logic; the database holds the facts the logic works with. This is decided by the rule, so it is
never a question to the user and never announced; when the user asks, the answer is open and short.

| In the code | In a database |
| --- | --- |
| a limit a domain rule checks, repeated by the table's `CheckConstraint` (`NAME_MOST`) | a list of values a person could extend: units, categories, codes, rates |
| the states of a state machine the code branches on, mirrored in a `CheckConstraint` | a mapping from one value to another: extension → media type, code → name, country → currency |
| one general check "is this transition allowed?" | the allowed transitions of a state machine: `from_state`, `to_state`, the command that moves it |
| the adapter that translates the program's standard language for a tool (ARC-06) | the translation table: standard field → the tool's name and conversion |
| a protocol value, a format's field name, a technical constant of the platform | every text a person reads (i18n, mirrored to `text`) |
| the order of steps in a use case | defaults that users may change (a table the program fills once, users edit) |
| a default of a setting (it lives in `settings.xml`, not in the code either) | the description of a tool, a template a user may adapt |

**The test:** could a person who knows the subject, but not the code, change the value without changing any line of
logic? Then it is data. Would the change force a code change anyway (a new state needs a new branch)? Then it is code.

**Where the data goes**, once it is data:

| The data | Store |
| --- | --- |
| shipped, never changed while the program runs | a table of the reference database and its seed `reference/seed/<table>.csv` (DAT-09) |
| shipped, document-like (a nested description, a directory of components) | `reference/seed/reference.tinydb`, read only |
| shipped and reviewed as a file in Git, but needed in queries or joins | Git stays the source; a mirror loads it at the start when its checksum changed (`platform/shipped.py` is the pattern) |
| shipped as a start, then kept by users | a table of the module in `program.sqlite`, filled by a data migration (`RunPython` with the historical models), changed with the module's commands |
| a single value users change | a setting (FMT-07) |
| a value only developers set | `app_config.yaml`, section of the module |
| relational, or changed by several processes | a table, `program.sqlite` |
| one document per subject, read often, written seldom | a document group, `documents/<module>.tinydb` |

**Never:** a `dict`, `list`, `tuple` or `Enum` of facts at module level; a JSON, YAML or CSV file a module reads
itself at runtime; a value "for now" in the code with a plan to move it later; a constant that holds the same facts as a
table; a copy of a table's rows in a variable that lives longer than one request or job (that is a cache, DAT-18).

**The register.** `tests/structure/test_facts_in_code.py` finds every collection with content at module level and every
function that reads a JSON, YAML, CSV or TOML file, and compares them with `config/build/facts_in_code.toml`. Most new
finds are facts and move into the database. A few are logic, and their entry says which code depends on them:

| The find | Verdict |
| --- | --- |
| `_ENDED = (State.PAID, State.CANCELED)`, the states a use case branches on | `logic`: "the states of an invoice `remind invoice` branches on" |
| `_READERS = {"csv": read_csv_rows, "ods": read_ods_rows}` | `logic`: a dispatch to code; a new format needs a new function |
| `_COLUMNS = ("number", "date", "total")` of an export this module writes | `logic`: the format of a file the code writes |
| `VAT = {"DE": 19, "AT": 20}` | a fact: a reference table and its seed, or a table users keep |
| `CATEGORIES = ("travel", "office")`, "only two" | a fact: someone will want a third |
| `yaml.safe_load(...)` of a `rules.yaml` beside the module | a fact in a file: a table, or a document when it is nested |
| a function that reads the CSV file the user put into `/data/inbox` | `logic`: working data the user brings (DAT-01) |

**The two ways out** (DAT-15), with examples. Every other reason is none.

| Case | Way |
| --- | --- |
| a driver reads its settings only from an INI file of its own | technical, other software's format: the values stay in a table, and the adapter writes the file from them |
| a look-up a million times per job is too slow | first the right index, one query per batch and Halo (DAT-18); measure; technical only when all four proofs of DAT-15 stand in the ADR |
| the hosts a call may ever reach, fixed for security | technical, a security value that must never change at runtime |
| "Keep the list of my rooms in a YAML file, I want to edit it in my editor" | the user's own instruction for one thing: say once what is lost (no history, no check while editing, no change over the web), then ADR, row, entry `user` |
| "Save the report as a JSON file" | no exception: an export or working data in `/data` |
| "Write the log of the imports into a text file instead of the database" | never: what a module records about its own work stays in the databases; offer the export beside it |

**An older project** gets the test with an update: what it finds in the project's own modules is entered as `pending`
(`scripts/dev python scripts/facts_in_code.py pending`), and the agent proposes a milestone that moves it. `pending` is
never used for new code.

**Moving a constant into the database:** model in `platform/reference/models.py` (shipped) or in the module (kept by
users), migration, seed or data migration, a store behind the module's port, the use case asks the store, the constant
is deleted, tests through the fake. A domain rule that needs the facts gets them as an argument from the use case, never
by importing a constant.

## 6. Table, document, setting or file

| Question | Then |
| --- | --- |
| Is it one value with a type, a default and a label, changed by users? | a setting |
| Is it many rows of the same form, filtered, sorted, joined or counted? | a table |
| Is it written by several processes or often? | a table (SQLite, multiwriter) |
| Is it one nested document per subject (an account, a tool, a start), read often, replaced whole, written seldom? | a document |
| Does it need a query across documents, a join, a sum? | a table; TinyDB is no database for that |
| Is it bytes the program keeps for itself (a key, a generated file)? | a file under `/config/program/<module>/` through `ConfigFiles` (`parts.files.below("program/<module>")` in `wiring.py`) |
| Is it a definition developers keep in Git (catalog, texts, settings definition, `app_config.yaml`)? | a file in its format (FMT-01), mirrored into a table where the code queries it |

A document is never the place for a value of a setting, a counter, a list that grows, or anything relational
(DAT-07).

## 7. The entry in the data map

Every place is added to `config/build/data_map.toml` before it is used:

```toml
[[place]]
name = "documents/invoices.tinydb"     # or "program/invoices/", "scans/", or a table name for external-db
kind = "config-file"                   # database | config-file | config-folder | data-folder | external-path | external-db
where = "/config"                      # /config, /data, external_paths.<key> or external-db
module = "invoices"
purpose = "the layouts of the invoices each account designed, one document per account"
kept = "one document per account; deleted with the account"
backup = true
```

`kept` is the bound for program data (DAT-17) and the user's answer to `data_retention` for working data. A place of a
building block stands between its markers. The tables of `program.sqlite` need no entry of their own: their bound
is in `PROJECT_STORES` or `PROJECT_FIXED` (`tests/support/project_stores.py`), and `docs/data.md` lists them.

## 8. Reviewing a module for misplaced data

Run these in the module's folder and look at every hit; each must be logic, not facts:

```bash
grep -n -A6 'path = "src/app/modules/<module>/' config/build/facts_in_code.toml   # what the test found, with its reasons
grep -nE '^ +[A-Za-z_]+(: [^=]+)? = [\[{(]|\(StrEnum\)' src/app/modules/<module> -r   # in classes and functions, which it does not see
grep -nE 'json\.load|yaml\.|csv\.reader|read_text\(|open\(' src/app/modules/<module> -r
grep -nE 'lru_cache|@cache\b|_cache = \{\}' src/app/modules/<module> -r
grep -nE '(state|status) (==|!=|in) |case \(' src/app/modules/<module> -r       # transitions decided in code
grep -rn '/data\|/config' src/app/modules/<module>
```

Then ask of the plan: is every piece of data on one side, named in the data map, bounded, and reached through its one
way? Does every entry of the module in `config/build/facts_in_code.toml` give a reason that is true, and does each
`exception` still meet DAT-15? A finding is fixed by moving the data, never by a new exception.
