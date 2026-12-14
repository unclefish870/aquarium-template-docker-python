# Changelog

All notable changes to Aquarium are documented in this file.

## [1.1.1] - 2026-12-13

### Highlights

This version fixes what a program built on Aquarium found: the setup code after a lost commit, a restore whose
job number the backup already holds, and a setup run again after an interruption. Load it and carry out its code
changes next.

### Fixed

- **The setup code outlives a lost commit:** the one-time code is used up only with the commit that made the first
  account; when that commit is lost, the request comes again with the same code and makes exactly one account.
- **A restore whose job number the backup holds:** the restored data may already hold the number of the running
  restore, which then goes on under a new one. `restore` waits for that number and reports the result instead of a
  missing job (BAK-04).
- **The preview of an archive while a job runs:** reading who signed an archive works while a job runs; checking and
  restoring still wait for it.
- **Setup after an interruption:** setup checks the license inventory before it changes anything, and a run after an
  interrupted one gives the project the same files as a single run (SET-01).
- **The code changes of 1.0.1** name the other files of Aquarium Core as well, among them the test of the chat package;
  those of 1.1.0 name the German texts.
- **The API page in the browser tests:** the contrast check and the reference test see every operation, also when
  Swagger UI draws only the visible part of a long list (UI-14).
- **`scripts/update_toolchain`** reads the SBOM archive in the dev container and needs no `zstd` on the host.

### Added

- **Services that keep a live session:** the only exception to jobs that can start again, and how a module talks to
  a service with a protocol or a file format of its own (DAT-10).
- **A preset schedule that starts active:** for public data the program needs from its first start, owned by no
  account, with an example and its test (DAT-16).
- **A fifth ground to build a package from its source archive:** a static library whose license cannot be met, built
  against the shared library of Debian instead (REL-03).
- **One browser journey per main task,** with a partial success and what comes next, when the project chose browser
  tests.
- **The full run of setup at the end of the first milestone,** when the user moves it there (SET-13).
- **A standing go:** the user may let one kind of step go ahead within a named scope, recorded in `AGENTS.md`, until
  they withdraw it (GIT-10, REL-07, REV-05).
- **A signpost on the host:** for a project in WSL or a Linux VM, the agent offers a small folder on Windows or macOS
  whose `AGENTS.md` leads every AI tool started there to the project, with a starter for VS Code (SET-05).
- **Before you start:** honest notes on time, computing power and cost for anyone new to building with AI agents, in
  English and German, linked at the top of the README.

### Code changes

Carry these steps out in a project built with 1.1.0 (one built with an older version carries out the steps of each
version in between first), as one step of their own (`fix(core): apply the code changes of Aquarium 1.1.1`). The files
come from the tag `v1.1.1` of the template (`git -C <template checkout> show v1.1.1:<path>`, or the release's source
archive).

1. **The files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.1.0 v1.1.1 -- src tests scripts
   docs Dockerfile` lists them: take each changed (`M`) and new (`A`) file whose owner in `config/build/blocks.toml`
   of `v1.1.1` is Aquarium Core, a building block the project kept, or a UI language it has. A file the project changed
   itself: merge the change in, never overwrite it. Among them are `src/app/entrypoints/web/sign_in.py` (the setup
   code), `src/app/entrypoints/jobs.py`, `src/app/modules/jobs/application/executor.py`,
   `src/app/platform/restore_handover.py` and `src/app/entrypoints/cli/run.py` (the number of a restore),
   `src/app/modules/backup/application/use_cases/restore_backup.py` (the preview), `scripts/setup.py` and
   `scripts/update_toolchain`, and `src/app/bootstrap.py` (the project's own wiring stays in `src/app/wiring.py`).
   `pyproject.toml` has nothing to take: its new line under `[tool.typos.files]` names a page of the template that
   setup removes.
2. `scripts/gates check`, then the commit with "Current state" (GIT-12). Nothing to migrate: documents, backups and
   settings stay as they are.

## [1.1.0] - 2026-12-13

### Highlights

The program's working data can now live in MariaDB, MySQL or a SQLite file as well as in PostgreSQL, and a backup takes
any of the four along in one form that restores into any other: a program can start on a SQLite file and move to a
server later. External folders can be on WebDAV and SFTP servers, behind the same file gateway as a mounted folder.
Django 6.1.4 closes seven advisories: load this version now and carry out its security step first.

### Security

- **Django 6.1.4 (seven advisories, two of them high):** the high ones are SQL injection through lookups and a file
  write through `RasterField`. Aquarium Core uses none of the affected paths, but a module of a project may, and the
  full gates refuse 6.1.3. django-stubs and django-stubs-ext go to 6.1.3.

### Added

- **MariaDB, MySQL and SQLite as the external database:** `DB_DIALECT` chooses `postgresql+psycopg` (default),
  `mariadb+pymysql` (from 10.11), `mysql+pymysql` (from 8.4) or `sqlite`, a file on a local disk (network and FUSE
  file systems are refused). The four behave the same for a module: one contract, one chain of revisions, one list of
  column types. MariaDB and MySQL cannot take back a changed table, so they migrate only with `migrate external`.
  `compose.database.yaml` has the profiles `mariadb` and `mysql` beside `postgres` (DAT-02, DAT-13).
- **Column types that come back as written:** `app.platform.gateways.relational_gateway.types` holds the types every
  model uses (`ShortText`, `Exact`, `BigNumber`, `FloatNumber`, `JsonValue`, `Bytes` and the rest); a value that does
  not fit is refused, never cut, and a test keeps models and revisions to them (DAT-13).
- **Backups of every external database, and moving to another one:** the backup's second part reads each of the four
  databases from one moment, in ten kinds of columns with one form each, and restores into any other. MariaDB and
  MySQL keep the old tables beside the new ones and take them back after a failure; if the server or the program
  ends in between, a marker names the backup to restore, the program refuses to work with half a database, and
  `status` says so (`restore_interrupted`). Foreign keys on the same table and in a circle need no `DEFERRABLE` (BAK-02,
  BAK-04, BAK-09).
- **External folders on WebDAV and SFTP servers:** an entry of `external_paths` can name a connection to a file server
  instead of a mounted folder. Writes are atomic through a part file, names are checked, links are refused, and the
  health is checked every half minute. SFTP signs in with a password or a key (a key only as a Docker secret) and
  trusts only a pinned host key; `sftp://user@host/` is the server's root, without the slash the user's home. The
  status page and `status` show such a folder's reach `remote` and whether it knows its free space and can set the
  times of a file (DAT-01, UI-20, STK-06).
- **Calls to other services in every program:** the one way out, the connections with their webhooks and the remote
  folders are part of Aquarium Core and no longer the building block `external-connections` (BLK-01, BLK-02, PLN-05).
- **Releases on runners of the project's own:** `release.yml` builds on the runners named by `RELEASE_RUNNER_X86_64`
  and `RELEASE_RUNNER_AARCH64`; validating the tag and publishing stay on GitHub-hosted runners (REL-07).

### Changed

- **`DB_PORT` defaults to 0,** the usual port of the database: 5432 for PostgreSQL, 3306 for MariaDB and MySQL.
- **Whole numbers are `BigNumber`:** `Integer` is no longer among the allowed column types, `Mapped[int]` maps to
  `BigNumber`, and `BigNumber` refuses what 64 bits cannot hold. `FloatNumber` and `JsonValue` replace `Double` and
  `JSON`, which each database keeps in its own way; JSON holds up to 30 levels, as MariaDB 10.11 holds no more.
- **The part of a backup with the external database has a new form.** This version does not read the one of 1.0, and
  1.0 does not read the new one; `restore <name> --internal-only` restores `/config` in both directions. A column, a
  sequence or a type that only one database has fails the backup by name instead of being left out.
- **Answers that may grow:** the kinds of sign-in of a connection (new: `password`, `key`) and the reach of a folder
  (new: `remote`) carry `x-extensible-enum` in the API document; a client of the API accepts values it does not know.
- **The README** names every kind of storage the file gateway supports (local folders, mounted shares such as SMB/CIFS
  and NFS, WebDAV, SFTP) and the four databases, and explains how to change the database and keep the data.

### Fixed

- **Docker access first:** `scripts/dev` stops before loading anything when the engine does not answer this user and
  says how to check it; `scripts/doctor` names the root rights of the `docker` group too (CTR-01).
- **A private template:** `update_standards check` names `gh release view` on the host as the way to read its
  releases (REL-13).
- **Connections:** an address with an open bracket is refused as invalid; the dialog for a key kept as a Docker secret
  offers only Close.
- **Restores of an external database** have one commit point, also after a lost answer, a new connection or a repeated
  attempt.
- **The workbench:** the example table fits its card.
- **MCP with Cursor:** `docs/mcp.md` says how to keep the token so that Cursor sends it: Cursor leaves a variable whose
  name ends in `_TOKEN` or `_KEY` unresolved.

### Code changes

Carry these steps out in a project built with 1.0.1 (one built with 1.0.0 carries out the steps of 1.0.1 first). The
files come from the tag `v1.1.0` of the template (`git -C <template checkout> show v1.1.0:<path>`, or the release's
source archive). The security step comes first, as a commit of its own (`fix(core): update Django to 6.1.4`); the
others follow as one step (`fix(core): apply the code changes of Aquarium 1.1.0`).

1. **Security: Django 6.1.4.** In `pyproject.toml`, `django==6.1.4` and in the dev group `django-stubs==6.1.3`; then
   `scripts/dev --no-build uv lock --upgrade-package django-stubs --upgrade-package django-stubs-ext` (a plain
   `uv lock` keeps the older django-stubs-ext of an existing lockfile) and `scripts/licenses generate`.
   `grep -A1 -E '^name = "django-stubs(-ext)?"$' uv.lock` shows 6.1.3 for both. In
   `src/app/modules/connections/adapters/models.py`, `sealed_secret` is typed
   `models.BinaryField[bytes | None, bytes | memoryview | None]`, as the new stubs read it; every reader already turns
   it into bytes. The project's own nullable `BinaryField` columns take the same type. `scripts/gates fast`, then the
   commit.
2. **Make a backup before the next steps** and keep it: once the code of step 3 is in, only `/config` of it can be
   restored (`restore <name> --internal-only`).
3. **The files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.0.1 v1.1.0 -- src frontend/src
   frontend/tests tests scripts docs .github Dockerfile` lists them: take each changed (`M`) and new (`A`) file whose
   owner in `config/build/blocks.toml` of `v1.1.0` is Aquarium Core, a building block the project kept, or a UI
   language it has; remove the deleted ones (`D`). A file the project changed itself: merge the change in, never
   overwrite it. Among them are the new revision
   `src/app/modules/connections/adapters/migrations/0003_connection_host_key.py`, which the next start applies, and
   `src/app/bootstrap.py` (the project's own wiring stays in `src/app/wiring.py`). A project that still wires its own
   parts in `src/app/bootstrap.py` moves them into `src/app/wiring.py` first; `tests/structure/test_databases.py` and
   `tests/structure/test_repository.py` check that wiring and run in step 8. The markers of the block
   `external-connections` are gone in `v1.1.0`: remove them from the project's own files too, its translated manuals
   included.
4. **A project that removed the block `external-connections`** gets it back, as it is part of Aquarium Core now: take
   every path the block had in `config/build/blocks.toml` of `v1.0.1` (the module `connections`, the
   `platform/outgoing*.py` files, `frontend/src/connections/` and their tests) from `v1.1.0`, with its texts.
5. **The shared files, by hand, keeping the project's own entries:**
   - `pyproject.toml`: the packages `asyncssh==2.24.2`, `pymysql==1.2.4`, `sshfs==2026.11.1` and `webdav4==0.11.0`;
     `requests`, `httpx` and `anyio` without the marker of the block; the mypy override for `pymysql`, `pymysql` in
     `DEP002`, and the new names in the vulture list, all as in `v1.1.0`;
   - `config/build/blocks.toml`, `config/build/licenses.toml` (EPL-2.0 and asyncssh), `config/build/targets.toml`
     (`[mariadb]`, `[mysql]`, `[rclone]`), `config/build/environment.toml`, `config/build/blocked.toml`,
     `config/build/data_map.toml`, `config/backend/app_config.yaml` and `config/settings/settings.xml`, as in `v1.1.0`;
   - `.env.example` (`DB_DIALECT`, `DB_PORT=0`), `compose.yaml` and `compose.database.yaml`;
   - `config/frontend/i18n/en.json` and every other language the project has (`config/frontend/i18n/de.json` when
     it kept German): the new and changed keys of `v1.1.0`.

   Then `scripts/dev --no-build uv lock`, `scripts/licenses generate` and `scripts/dev python
   scripts/generate_docs.py` (it writes `docs/cli.md`, `docs/openapi.json` and `frontend/src/api/generated.ts`).
6. **The project's own models:** every column takes its type from `app.platform.gateways.relational_gateway.types`
   (DAT-13): `BigNumber` instead of `Integer` (also for `Mapped[int]`), `FloatNumber` instead of `Double`, `JsonValue`
   instead of `JSON`, nothing from `sqlalchemy.dialects`. A column, a sequence or a type that only PostgreSQL has
   fails the backup; replace it with one of the list. Each change is a revision of its own (`scripts/dev
   scripts/external_migration.py new "<what it changes>"`); `tests/unit/platform/test_relational_gateway_tables.py`
   checks models and revisions.
7. **Settings:** a project that set `DB_PORT` keeps its value; 0 now means the database's usual port. Code of the
   project that reads the sign-in kind of a connection or the reach of a folder accepts the new values `password`,
   `key` and `remote`, and values it does not know.
8. `scripts/gates full` (it runs the file area contract against a WebDAV and an SFTP server, and with the block
   `external-db` the database contract against MariaDB, MySQL, PostgreSQL and SQLite), then the commit with "Current
   state" (GIT-12). Make a new backup at once: it is the first one in the new form.

## [1.0.1] - 2026-12-11

### Highlights

Aquarium Core no longer uses orjson: four published advisories against orjson 3.13.0 have no fixed version, and
Python's own `json` now writes and reads the documents, the blade cache and the scribe's lines, strictly and in the same
format. Load this version now and carry out its code changes next.

### Security

- **orjson replaced (PYSEC-2026-4403, PYSEC-2026-4404, PYSEC-2026-4405, PYSEC-2026-4406):** a hash collision in
  orjson's key cache could read one key as another, compact writing and nested arrays could write past the end of a
  buffer, and a released memoryview could be read. `files.encode_json` and `files.decode_json` take its place, on
  Python's C encoder and decoder; regression tests cover all four.

### Fixed

- **Values JSON cannot hold back:** writing now refuses NaN and infinity (orjson wrote `null` and lost the value), and
  reading keeps integers beyond 64 bits exact (orjson turned them into an inexact float). Keys that are no text,
  integers beyond 64 bits, lone surrogates and nesting deeper than 254 levels are refused as before.
- **Planned functions in the functional specification:** an entry written in the plan before its function is built
  starts with `- **Planned:** M3-S2`, and the doc drift test lets it stand without a command until that step builds
  it; with English and German, each language part is checked at its level, and headings in code blocks are not
  counted (DOC-05, DOC-06).
- **Python's own exceptions are no text keys:** the text test no longer reads the message of `TypeError("…")`,
  `json.JSONDecodeError("…", …)` and Python's other exceptions as a text key (UI-15).

### Added

- **Setup removes the template's own parts of the documents:** parts of `docs/` that speak only about the template
  carry nameless `aquarium:template` markers, and `scripts/setup apply` removes them (SET-04, SET-11).
- **Copyleft vendor programs with their sources:** a program added from its vendor may be under a copyleft license
  when the complete source of its shipped version goes into every release (`update_toolchain add --kind source`,
  LIC-04); PRI-08 names the duty and lets the user decide.
- **The gates skip Aquarium Core's tests while Core is unchanged:** a project's wiring lives in files of its own
  (`src/app/wiring.py`, `frontend/src/project/routes.ts`), and `check` and `full` leave Core's tests out until a file
  of Core changes (QUA-14); `prune --restore` merges a block back in three ways.

### Code changes

Carry these steps out in a project built with 1.0.0: steps 1 to 6 as one step of their own (`fix(core): replace
orjson`), step 7 as another (`fix(core): apply the code changes of Aquarium 1.0.1`). The files come from the tag
`v1.0.1` of the template (`git -C <template checkout> show v1.0.1:<path>`, or the release's source archive).

1. Take `src/app/platform/files.py`, `src/app/platform/documents.py`, `src/app/platform/cache_blade.py`,
   `src/app/platform/scribe.py` and `src/app/kernel/program.py` from `v1.0.1`. A project that changed one of them
   merges the change in: `encode_json` and `decode_json` replace every `orjson.dumps` and `orjson.loads`; the
   documents' files use `encode_json(tables, indented=True)`; a write error is `TypeError`, a read error
   `json.JSONDecodeError`.
2. Take the tests `tests/unit/platform/test_files.py`, `tests/unit/platform/test_documents.py`,
   `tests/structure/test_texts.py`, `tests/structure/test_documentation.py` and `tests/structure/test_licenses.py`
   from `v1.0.1`. Change three more by hand, as they hold other changes since 1.0.0:
   - `tests/unit/platform/test_scribe.py`: remove `import orjson` and replace `orjson.loads` by `json.loads`;
   - `tests/structure/test_repository.py`: remove `"orjson"` from `TOOL_NAMES`;
   - `tests/unit/scripts/test_licenses_script.py`: replace `python-orjson.txt` by `python-certifi.txt`, and in
     `_BUNDLED`, in `_bundled` and in the tests that read them every `orjson` by `granian`.
3. Remove orjson: the line `"orjson==3.13.0"` in `pyproject.toml`, `"orjson"` in the requirements of
   `config/build/blocks.toml`, its `[[approved_weak_copyleft]]` entry in `config/build/licenses.toml`; then
   `scripts/dev --no-build uv lock`, `scripts/update_toolchain update` (it writes `config/build/bundled_runtime.toml`
   without orjson's crates) and `scripts/licenses generate`.
4. `git grep -n orjson -- src config pyproject.toml uv.lock THIRD_PARTY_NOTICES.md reference` finds nothing more; a
   project's own code that called orjson calls `encode_json` and `decode_json` instead. The name stays in the
   changelog, in `tests/structure/test_licenses.py`, which checks that it is gone, and as sample data in
   `tests/unit/scripts/test_toolchain_update.py`.
5. A value that held NaN or infinity was stored as `null` before; it is now refused with `TypeError`. Search the
   project's own writes for such floats and decide each one.
6. Mark every entry of `docs/functional-spec.md` whose function is not built yet with `- **Planned:** <step>` as its
   first line (DOC-05). Add the row "The program's own JSON" of `docs/security.md` in `v1.0.1` to the project's
   `docs/security.md`.
7. **The other files of Aquarium Core** (template markers, the source archives of tools, the Core tests):
   `git -C <template checkout> diff --name-status v1.0.0 v1.0.1 -- src frontend/src frontend/tests tests scripts docs
   config Dockerfile` lists them: take each changed (`M`) and new (`A`) file whose owner in `config/build/blocks.toml`
   of `v1.0.1` is Aquarium Core, a building block the project kept, or a UI language it has; remove the deleted ones
   (`D`). A file the project changed itself: merge the change in, never overwrite it. Among them is
   `tests/unit/scripts/test_chat_package.py`: without it, its expectation of 1.0.0 stops the commit.
8. `scripts/gates check`, then the commit with "Current state" (GIT-12). Existing documents, backups and caches stay
   readable: the format is the same.

## [1.0.0] - 2026-12-09

### Highlights

This is the first release of Aquarium. It is made for mid-sized programs that are meant to stay: a complete web app
with a command line and an API, on your home server or NAS. Aquarium brings a tested core for the part underneath and
a rule set that tells your AI agent how to build your program on it.

![The parts of Aquarium drawn as an aquarium: the light, the pump, the filter, the glass wall, the hatch, the thermostat, the pipes and your program inside](https://github.com/unclefish870/aquarium-template-docker-python/raw/v1.0.0/.github/readme/aquarium-tank.png)

**A core that keeps running.** Aquarium Core supervises every process, ends one that hangs and sends its request
again. It fits web workers, jobs and caches to the cores and the memory of the machine, every internal store has a
bound and a clean-up, and a backup comes before every update.

**One command catalog, four ways in.** Every function of your program is a command: in the web app, in the Aquarium
CLI and its shell, in an HTTP API with an OpenAPI document, and, with the block `external-access`, over MCP for AI
agents.

![The status page: cores, web workers, memory, the emergency mode, three running jobs with their progress and the volumes](https://github.com/unclefish870/aquarium-template-docker-python/raw/v1.0.0/.github/readme/aquarium-status-light.png)

**Rules for your agent.** 23 Aquarium skills with 299 numbered rules tell your agent how to plan, build, test and ship
your program, each rule with its reason and the alternatives that were rejected. Every tool that reads `AGENTS.md` and
`.agents/skills/` finds them; Claude Code, Gemini CLI, Qwen Code, GitHub Copilot and Aider get a small pointer file of
their own, and a chat package in `chat/` serves chat assistants.

**Ten building blocks.** `two-factor`, `backup-encryption`, `external-access`, `external-connections`, `external-db`,
`installable-app`, `feedback`, `dashboard`, `sortable` and `panes` are shipped and tested like the rest. One command
removes a block your program does not use, with its code, tests, packages and texts.

**A build you can repeat.** Every file is pinned with its checksum, new package versions wait 5 days, and the container
never downloads anything. This release carries the complete toolchain as attachments, with the source packages and SBOMs
the licenses require.

![The Aquarium CLI in a terminal: the banner with the version, a backup, the lists of jobs and schedules, and a mistyped command with its hints](https://github.com/unclefish870/aquarium-template-docker-python/raw/v1.0.0/.github/readme/aquarium-cli.png)

### Added

- **Aquarium Core:** Python 3.15, Django 6.1, Granian 2.8, Vue 3.5 and Tabler 1.7 in one supervised container;
  SQLite with several writers (`sqlite-multiwriter`), bounded caches on tmpfs (`diskcache`), a memory regulator with
  an emergency mode, one job queue with schedules, resumable uploads and streamed downloads, signed backups with a
  check and a restore.
- **The program's frame:** a web app in light and dark, English and German, with a status page, jobs, schedules,
  backups, users and roles, settings, events, an audit log and a command palette; the Aquarium CLI with `--json` and
  `--dry-run`; an HTTP API generated from the same commands; notifications; logs with error IDs and `/metrics`.
- **Gateways:** the relational database gateway for working data in an external database (PostgreSQL, block
  `external-db`) and the file gateway for working files in local folders and mounted shares.
- **Building blocks:** the ten blocks above, each removable with `scripts/prune`.
- **Supply chain:** a pinned Debian snapshot, `python-build-standalone`, `uv.lock` and `package-lock.json`, a 5-day
  cooldown for new versions, SHA-256 checks in the `fetch` stage, a license inventory, and the toolchain with the source
  packages and SBOMs the licenses require attached to every release.
- **Rules and skills:** 23 Aquarium skills under `.agents/skills/`, the instruction files of the AI tools, and the
  chat package under `chat/`.
- **Gates:** `scripts/gates` with `fast`, `check`, `full` and `mutation`; this release passed `full` on x86-64 and on
  ARM64 and `mutation --all`.
