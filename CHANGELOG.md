# Changelog

All notable changes to Aquarium are documented in this file.

## [1.5.0-rc.2] - 2026-12-26

### Highlights

Aquarium is becoming a family of three variants, Cove, Reef and Atoll, and today's template is its first one, Aquarium
Reef. Databases are safer: a commit counts as confirmed only once it is on the disk, and a process killed at the wrong
moment no longer locks the program out of its own databases. A change is checked much faster with the same safety, and
an existing project takes a new version with one merge.

### Security

- **Python 3.15.3** with SQLite 3.55.0, for the security fixes of the standard library, among them CVE-2026-16052 in
  `http.cookies` and CVE-2026-116566 in `socket.getaddrinfo`. Each fix was checked against 1.4.0: none closes a hole
  that someone outside could use there.
- **The image** takes `glibc` 2.41-12+deb13u6, which closes 8 CVEs, and `libzstd` 1.5.7+dfsg-1+deb13u1, which closes
  CVE-2026-124851, from the Debian snapshot of 2026-12-21.
- **`starlette` 1.11.2** bounds the backtracking of its route matching.

### Added

- **Variants:** the setup asks for the variant (`scripts/setup --variant`), with Reef as the first and only one so far.
  What the variants share lies once at its normal place, `variants/reef/` holds only Reef's own files, and
  `config/build/blocks.toml` names every part that not all of them have. The setup removes what belongs to the others.
  The page "About" and `--version` name the variant (BLK-03, SET-05, ADR 0020).
- **Updating the code of a project:** `scripts/update_standards code` lays out Aquarium's code before and after an
  update as the project has it, so that Git merges the difference and keeps the project's own changes. Each code step in
  the changelog says whom it concerns, `[all]` or a variant by name (REL-12).
- **Database first with a test of its own:** `tests/structure/test_facts_in_code.py` finds facts that stand in the code
  instead of a database, and `config/build/facts_in_code.toml` names the reason of each one that stays. DAT-15 knows two
  exceptions and no third: a technical one with fixed conditions, and the user's own instruction for one named thing.
- **Updates go from one version to the next.** Only the way from the release directly before is guaranteed.
  `scripts/update_standards check` offers the version that follows the project's own, and `apply --version` refuses to
  skip one (REL-12, REL-13).
- **Locks in Aquarium's own repository:** no push, no new pull request and no manual run on GitHub goes through before
  the short check is green locally, and manual release commands are refused. A project made from the template has none of
  them.

### Changed

- **`sqlite-multiwriter` 0.7.0 with one patch of Aquarium,** the first package that Aquarium changes itself (ADR 0019,
  `docs/build.md`). Each commit of one row sends 20 KB to the disk instead of 300, and a program writes a fifth more
  commits a second; small reads from a long log are about 5% slower with the new SQLite. The databases need no
  conversion, in either direction.
- **The gates** run in parts, side by side where the computer has room for it. A part that was green does not run again
  on the same files, a change runs only the parts and tests it can reach, and after a red part the same command goes on
  where it stopped. `scripts/gates full` of a project took 16 to 20 minutes and takes about 10. No test was left out
  (QUA-14).
- **Kept results, events that wait for a webhook and the details of running uploads** are in the databases instead of
  files of their own. Media types, the ways to sign in, the short forms of a schedule, the pairs of colors that are
  checked and the icons and shortcuts of the installed app are tables of the reference database. An update and the
  restore of an older backup take over what waits.
- **The version line names the variant:** `myprog 1.4.2 (Aquarium Reef 1.5.0, Python 3.15.3)`.
- **Schedules** such as `0 0 31 2 1` are accepted again: a day of the month that never comes, or a weekday. One that can
  never run is still refused (`croniter` 8.0.1).
- **Packages and toolchain:** Python packages (`croniter` 8.0.1, `starlette` 1.11.2; for development `playwright` 1.66.1
  and `schemathesis` 4.36.4), npm packages (`@tabler/core` 1.8.5, `@tanstack/vue-table` 9.3.3, `bootstrap-vue-next`
  1.5.1, `motion-v` 2.15.0; for development `knip` 6.57.0, `msw` 3.0.13, `vite` 8.4.5 and `vue-tsc` 3.4.4), `uv` 0.14.0,
  the browser of the tests (Chromium 161.0.8219.4), the Debian snapshot (`20261221T000000Z`), and the images of Debian
  13, PostgreSQL 19.0 and MySQL 9.7.4.
- **The mutation suite** is cut into parts by the time its files take, so the parts end at about the same time.
- **GitHub CI:** a run with a red job goes on to its end, so that everything red is known before the fix (REL-06).
- **The README** in both languages presents the family and helps to choose a variant.

### Fixed

- **A power failure** could lose a commit that was already confirmed.
- **"database disk image is malformed" after a hard end:** a process that was killed while it opened a database, or a
  power failure then, could lock the program out for good, although nothing was wrong with the database. It opens again
  now, also when an older version left it that way. The same error appeared when one process opened a database while the
  last one closed it.
- **A process killed during a commit** no longer stops the others: when the shared index was full at that moment, every
  commit failed until all processes had closed the database. Now they wait for room.
- **Disk space of old log files:** every process gives it back within a second, no longer only at its end. Until now it
  could be up to 2 GB for each process and database.
- **A wrong log file:** with more than 2 GB of log, a reader could get the bytes of another log file.
- **A restore while another process opens a database** no longer spoils the restored database, and several processes
  that open a new database at the same moment no longer meet `database is locked`.
- **A backup beside a starting process** no longer ends with an unexpected error. Every start checks `/config` with a
  file of its own for a moment, and a backup took it for data that was gone before it was copied. A restore no longer
  moves that file aside, which would have made the starting process refuse to start.
- **A file delivered, fetched or removed at the same moment** no longer spoils the list of the backups, a download or
  the clean-up of old files.
- **False freezes at a slow start:** the Watcher reads from the kernel what a late answer of the database waits for. For
  the disk or a processor it waits up to 15 seconds, instead of ending every process after one second (CTR-15).
- **Events of the Watcher, the Stewards and the Scribe,** such as `memory_stage`, could be chosen for a webhook but
  never reached one. Now they do.
- **An external database on MariaDB or MySQL:** a command no longer fails with `external_db_refused` when another
  process creates the first tables in the same moment.
- **Restoring a building block:** `scripts/prune --restore` no longer brings back lines of other blocks and languages
  the project left out, nor the template's command instead of the program's.
- **Projects without a building block:** one without `external-db` no longer keeps lines about it in `.env.example` and
  `pyproject.toml`, and two integration tests no longer fail without `external-access`. The setup leaves no cache folder
  of ruff behind.
- **`scripts/gates full`** no longer ends red in its last part, the tests that run alone.
- **The tests of the image** no longer fail in a project made from a release candidate: they compare the versions that
  the program names with the pinned ones.

### Code changes

Carry these steps out in a project built with 1.4.0, or with 1.5.0-rc.1, which then stands for 1.4.0 below. One built
with an older version takes every version before this one first, one after the other. The files come from the tag
`v1.5.0-rc.2` of the template. The steps belong together, since every start refuses any pair of the extension and SQLite
but the tested one: all of them are one step (`fix(core): apply the code changes of Aquarium 1.5.0-rc.2`).

1. [all] **The new tools first.** Take `scripts/update_standards`, `scripts/update_standards.py` and `scripts/prune.py`
   from the new version: the older ones do not know the variants and cannot merge the code. Then let the new tool write
   the rules once more, `scripts/update_standards apply --from <checkout of the tag>`: the older one leaves the markers
   of the variants in them. This belongs to the commit of the update.
2. [all] **Security and everything else, in one merge.** Lay out the code of both versions as the project has it, with
   an empty folder beside the project: `scripts/update_standards code --old 1.4.0 --target ../aquarium-code`. Put the
   three files of step 1 back, since the merge brings them too: `git checkout -- scripts/update_standards
   scripts/update_standards.py scripts/prune.py`. Then let Git merge the difference: `git fetch ../aquarium-code`, then
   `git cherry-pick --no-commit FETCH_HEAD`. Where both sides changed a file, show the user both and keep the project's
   change. In `[uv]` of `config/build/targets.toml` that is the project's `mirror`, with the new `index_digest`; the new
   image comes into the project's registry with the user's permission (`scripts/mirror_images --confirm`). The lock
   files are taken from Aquarium and fitted to the project, as section 5 of
   `.agents/skills/aquarium-release/references/guide-standards.md` says.
3. [Reef] **The archive of the extension.** Load `sqlite-multiwriter-0.7.0.tar.gz` from the address in `source` of its
   entry in `config/build/targets.toml` to `toolchain/tools/`, delete the one of 0.6.5, and check the new one with
   `scripts/update_toolchain verify`. Keep it where the project keeps the one of 0.6.5. In Git: write 0.7.0 instead of
   0.6.5 in its line in `.gitignore` and in its path under `[project]` in `config/build/blocks.toml`. In a release of
   the project, with the user's permission: `scripts/update_toolchain upload` when the project does not publish
   releases, or `scripts/update_toolchain stage` when it does, so that the archive stays staged until the next release.
4. [all] **The project's own code** that used what has another place or name now:
   - `FileCache`, `paths.file_cache` or `/config/cache`: `KeptResults` in `app.platform.results`; the count of the
     clean-up is called `results`.
   - `cron.normalize(text)` and `LocalCron(zone)` also take the short forms, from `app.platform.reference.facts`;
     `ConfigUploads` takes the files, the records and the clock; `start_checks` of the bootstrap is part of
     `at_this_version`.
   - `counted` and `COUNT` come from `app.platform.counting`.
   - A script that reads the output of `--version` takes the new form with the variant.
5. [Reef] **Own code with a renamed module or its own way to a database:** `app.platform.multiwriter` is
   `app.platform.database_engine`, `app.platform.scribe` is `app.platform.document_writer`, `tinydb_layouts` of the
   dashboard is `document_layouts`, `tinydb_tool_directory` of the system module is `document_tool_directory`, and
   `Write` comes from `app.platform.document_record`. Whatever opens one of the program's databases itself, past
   `app.platform.database`, holds `database_engine.opening()` around it; `tests/structure/test_transactions.py` names
   such a place.
6. [all] **Own facts and texts.** Colors, icons, shortcuts, ways to sign in and media types that the project added to
   the lists in the code go into the seeds in `reference/seed/`; a command of the project that changes schedules sets
   `changes_schedules` in the catalog. A UI language of the project's own gets the new keys of
   `config/frontend/i18n/en.json`.
7. [all] **What is written from them:** `scripts/update_toolchain update` (it loads Python 3.15.3 and writes its
   entries), `scripts/licenses generate`, `scripts/dev python scripts/generate_docs.py`, and `scripts/dev bash -c 'ruff
   check --fix-only --select I src tests scripts && ruff format src tests scripts'`, which puts the imports and the
   blank lines in order. Then `scripts/dev python scripts/facts_in_code.py pending` enters the facts it finds in the
   project's own modules as `pending`, so that nothing turns red; propose a milestone that moves them into the database.
8. [all] `scripts/gates full`, since this changes the foundation the data is stored on, then the commit with "Current
   state" (GIT-12). The migrations run at the next start; databases, documents, backups and settings stay as they are.

## [1.4.0] - 2026-12-24

### Highlights

A job can stop and wait until a person approves it. Every user can store their own sign-ins for other services, sealed
for them alone. External programs work on files of WebDAV and SFTP servers as if they were local. One of four test
packages decides how much the gates of a project test, and the new level `verify` ends a milestone.

### Security

- **Links on SFTP servers:** an area now checks every folder on the way and refuses a path through a linked folder.
  Before, files behind such a link could be read, copied, moved and deleted.
- **Packages:** `asyncssh` 2.25.0 and `pyyaml` 6.0.5 close the advisories their makers published, among them
  CVE-2026-142207 in PyYAML.

### Added

- **Jobs that wait for an approval:** a queued command with `approval=True` in the catalog asks with
  `ApprovalNeededError`. The job becomes `waiting` and its process ends, so it holds no slot and no lock. `approve job`
  and `reject job` answer it on the terminal, on the status page and on the page of the job; a question expires after 24
  hours unless the command says otherwise. Only the job's own user, an administrator or the terminal decides, never an
  access from outside or an AI agent. The event `job_waiting` can notify, and `archive file` of the example module
  shows the pattern (DAT-10, ADR 0016).
- **Sign-ins per user:** the new building block `user-secrets` with the module `vault`, the page "My access data" and
  the commands `dir`, `export`, `edit` and `del user-secret`. The program names in `vault.needs` what it asks its users
  for; each secret is sealed for one user and one entry and opened only for the user a function runs for (SEC-05, ADR
  0017).
- **Files of remote areas for external programs:** `parts.tool_files` gives a program the file of any area as a local
  file, a remote one as a private copy that is gone afterward, and takes its result back whole or not at all (SEC-02).
- **Test packages and the level `verify`:** a project chooses `light`, `standard`, `heavy` or `complete` in
  `config/build/gates.toml` instead of depth, coverage and mutation testing. `scripts/gates verify` ends a milestone,
  `full` is for a release and the closing milestone, and `--package` takes another package for one run (QUA-09 to
  QUA-14).
- **Changing a package:** when a fix around a package is not enough, the package itself may be changed if its license
  allows it (STK-08, REL-03, ADR 0018).
- **Tools for Aquarium's own releases:** `scripts/standards_release.py level` proposes the level of a release from its
  changes, `publish` puts a complete draft online and refuses every other one, and `scripts/maintain/release_scope.py`
  shows what a release would hold.

### Changed

- **Releases and release candidates of Aquarium are both complete:** the same page and the same six attachments. No
  version is skipped, and the level follows from the changes. `scripts/update_toolchain stage` replaces `prerelease`: a
  new archived file reaches the CI through Git, without a release (REL-01, REL-02).
- **Schedules with a day of the month and a weekday of a certain week,** such as `0 3 1 * mon#1`: both must fit now, as
  the notation says. Until now, the day of the month did not count (`croniter` 8).
- **SFTP servers that sign only with SHA-1,** which means an RSA key and OpenSSH before 7.2, are refused (`asyncssh`
  2.25).
- **Packages and toolchain:** updated Python packages (`asyncssh` 2.25.0, `croniter` 8.0.0, `cryptography` 51.0.1,
  `diskcache` 5.6.4, `mcp` 2.4.0, `pyyaml` 6.0.5, `starlette` 1.11.1; for development `hypothesis` 6.177.1,
  `import-linter` 2.18, `linkify-it-py` 2.2.3, `mypy` 2.5.0, `ruff` 0.17.8 and `schemathesis` 4.36.3), npm packages
  (`@codemirror/lang-yaml` 6.1.4, `@lucide/vue` 1.94.0, `@tabler/core` 1.8.4, `@tanstack/vue-virtual` 3.14.4, `pinia`
  4.1.1, `vue` 3.5.48, `vue-router` 5.7.6; for development `@stryker-mutator` 10.2.0, `@vitejs/plugin-vue` 6.1.2,
  `fast-check` 5.0.1, `knip` 6.56.2, `msw` 3.0.12, `sass` 2.2.0, `typescript-eslint` 8.76.0, `vite` 8.4.4 and `vue-tsc`
  3.4.3), Node 26.15.1, `syft` 1.58.0, `oasdiff` 1.46.0, the Debian snapshot (`20261219T000000Z`) and the MariaDB image
  of the tests.
- **The check of the API** counts a new field in an answer as growth, as the rule on API versions says
  (`scripts/api_stability.py`).
- **Accepted advisories:** CVE-2026-137940 in Pillow until 2027-01-31, since no fixed version exists and no code uses
  the affected part. The entries for `glob` and `diskcache` are gone; the rack cache still never unpickles (SEC-04).
- **Rules for maintainers:** a release starts with its scope, the package check has its own pull request, and a fixed
  table says which level a release has. The tech stack is not simply changed: only when it is really necessary, and only
  after the owner has agreed. Runs on GitHub are used sparingly: nothing is pushed before every local check is green, and
  what belongs together goes out in one push.

### Fixed

- **"My profile":** the fields for the design and the language stay locked until their choices are loaded; for a moment
  they could be empty.
- **IDs of approval requests:** hexadecimal, so that no command reads one as an option.
- **Tests in projects:** the spelling tests no longer depend on the languages of the program, the ports of the tests
  start at 10100, above those a browser refuses to open, and the file server tests pass on a server that hides links.
  A test of the external database no longer expects exactly one revision: it failed in a project without a table of its
  own there, and in one with a second revision.
- **The steady-load test** counts the log segments of the database against their own bound.
- **`scripts/update_toolchain release`** loads every file a computer lacks: it stopped after the first SBOM, and the
  bundle was refused as incomplete.

### Code changes

Carry these steps out in a project built with 1.3.0 (one built with an older version carries out the steps of each
version in between first). The files come from the tag `v1.4.0` of the template (`git -C <template checkout> show
v1.4.0:<path>`, or the release's source archive). What a file marks for a block the project does not have stays out:
everything from `aquarium:begin block <name>` to `aquarium:end block <name>`, and each line with `aquarium:block
<name>`. After that, `scripts/dev --no-build bash -c 'ruff check --fix-only --select I src tests scripts && ruff format
src tests scripts'` puts the imports and the blank lines in order. The security step comes first, as a commit of its
own (`fix(core): apply the security fixes of Aquarium 1.4.0`); the others follow as one step (`feat(core): apply the
code changes of Aquarium 1.4.0`).

1. **Security: links on SFTP servers, asyncssh and PyYAML.** Take `remote.py`, `sftp.py` and `webdav.py` in
   `src/app/platform/gateways/file_gateway/`, `tests/fakes/folder_store.py` and `tests/support/file_servers.py` from
   `v1.4.0`, with the block `external-db` also `tests/integration/test_external_db_backup.py`. In
   `config/build/licenses.toml`, take the entries of `cryptography` and `pyyaml` from there; then `scripts/dev
   --no-build uv add asyncssh==2.25.0 cryptography==51.0.1 pyyaml==6.0.5`, `scripts/update_toolchain update` and
   `scripts/licenses generate`. Verify with `scripts/gates check`, then commit.
2. **Ask the user two things:**
   - which test package the project takes. `package` replaces `depth`, `coverage` and `mutation` in
     `config/build/gates.toml`, and the gates stop until it stands there; the header of the file in `v1.4.0` says what
     each package tests (QUA-14);
   - whether the program should have the new block `user-secrets`, for functions that sign in at another service in the
     name of a user.
3. **The files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.3.0 v1.4.0 -- src frontend/src
   frontend/tests tests scripts docs` lists them: take each changed (`M`) and new (`A`) file whose owner in
   `config/build/blocks.toml` of `v1.4.0` is Aquarium Core, the new block `user-secrets`, a building block the project
   has, or a UI language it has; leave template-only files such as `scripts/maintain/` and `docs/decisions/` out. A
   file the project changed itself: merge the change in, never overwrite it. Among them are the new revision
   `src/app/modules/jobs/adapters/migrations/0003_a_job_that_waits_for_an_approval.py`, which the next start applies,
   `src/app/kernel/approval.py`, `src/app/platform/gateways/file_gateway/tool_files.py` and `src/app/project_parts.py`
   with `tool_files`. `src/app/wiring.py` and `src/app/entrypoints/cli/render_project.py` are the project's own: one
   that kept the block `example` takes over the lines with `MoveFileToArchive`, `parts.tool_files` and `archive_file`.
4. **The shared files, by hand, keeping the project's own entries:**
   - `config/build/blocks.toml` with the section `[block.user-secrets]`, `config/build/data_map.toml` (the places
     `work/` and `.work/`), `config/build/audit_exceptions.toml` (without the entries `v1.4.0` no longer has, or the
     audit stops) and `config/build/gates.toml` with the package from step 2;
   - `config/backend/app_config.yaml`: `job_waiting` in the list of `notifications.events`, and the section `vault`;
   - `config/frontend/i18n/en.json` and every other language the project has (`config/frontend/i18n/de.json` when it
     kept German): the new keys;
   - `.gitignore`: `.claude/settings.local.json`;
   - `frontend/.dependency-cruiser.mjs`: `user-secrets` in `BLOCKS`;
   - `pyproject.toml`: the new names in the vulture list (`tool_files`, `UserSecret` and `vault`), the text of the
     marker `deep`, and `app.modules.vault` in the list of modules.

   When the user does not want the block `user-secrets`, `scripts/prune user-secrets` now removes it whole.
5. **GitHub CI, when the project uses it:** take `.github/workflows/ci.yml` and `.github/workflows/release.yml` from
   `v1.4.0` and run `scripts/dev python scripts/prune.py --template-only`. On `main` the CI runs `verify` now, on a
   version tag `full`.
6. **Packages:** update the pinned packages in `pyproject.toml` and `frontend/package.json` to the versions in `v1.4.0`
   (keeping the project's own packages) and take `config/build/licenses.toml` and the values of `[tools]`,
   `[debian_packages]` and `[mariadb]` in `config/build/targets.toml` from there, with the block `external-db` also the
   image of `mariadb` in `compose.database.yaml`. Then run `scripts/dev --no-build uv lock`, `scripts/dev --no-build
   bash -c 'cd frontend && npm install'` (it writes `frontend/package-lock.json`), `scripts/update_toolchain update` (it
   writes `config/build/bundled_runtime.toml`), `scripts/licenses generate` and `scripts/dev python
   scripts/generate_docs.py`. In the project's own tests with `fast-check`: `import * as fc from "fast-check"` and
   `await fc.assert(…)`.
7. **The project's own code:** a schedule with a day of the month and a weekday of a certain week (`mon#1`, `l5`) runs
   only when both fit; whoever meant one of them removes the other. A wrapper of an external program gets its files from
   `parts.tool_files`, so that it also works on files of WebDAV and SFTP servers.
8. `scripts/gates full`, then the commit with "Current state" (GIT-12). Documents, backups and settings stay as they
   are.

## [1.3.0] - 2026-12-20

### Highlights

Aquarium is now public on GitHub under the MIT license, with its own three-stage CI, issue forms, a contributing guide,
maintainer rules and tools, and a knowledge base of its ideas, terms and architecture decisions. Workflow steps live in
`scripts/workflow.py`, packages and the toolchain are up to date, and fixes harden JSON nesting checks, SFTP under
unnamed user IDs, fresh-checkout reference database builds and CI reliability across x86-64 and ARM64.

### Security

- **Code scanning alerts closed:** removed quadratic backtracking in browser error URL stripping and JSON nesting
  scans, escaped the Vue app base path everywhere, limited the test HTTPS proxy to TLS 1.2 without header line breaks,
  and moved `scripts/workflow.py` execution in `.github/workflows/release.yml` before the tag checkout so release gates
  never run tag code in a job that writes to the default branch's cache.
- **Deep JSON nesting check:** `decode_json` in `src/app/platform/files.py` counts nesting depth directly against
  `JSON_DEPTH` instead of relying on Python's `RecursionError`, which does not fire on runners with an unlimited stack.
- **minimatch updated:** updated `minimatch` in `frontend/package-lock.json` and removed the resolved
  `GHSA-3924-r96c-gp9w` entry from `config/build/audit_exceptions.toml`.

### Added

- **Public repository and maintainer workflow:** added issue forms (`bug`, `rule-feedback`, `wish-or-question`), a pull
  request template, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `MAINTAINING.md` with `maintaining/`, a session-start
  check (`scripts/maintain/session_start.py`) for sessions developing Aquarium itself, and Aquarium's maintenance tools
  in `scripts/maintain/` (all template-only and removed from user projects by `scripts/setup apply`, SET-04).
- **Knowledge base:** added `docs/why.md`, `docs/terms.md` and 15 architecture decision records in `docs/decisions/`,
  including ADR 0004 listing Aquarium Core's exceptions to database-first. DAT-15 now requires a recorded deviation with
  a reason for any exception.
- **Three-stage CI and `scripts/workflow.py`:** pull requests run a short check on x86-64 and ARM64 (aiming at 5
  minutes, at most 10), merges to `main` run 20 parallel check jobs including stress tests and split image suites
  (`image-app` and `image-gateways`, aiming at 15 minutes, at most 30), and release pull requests run `full` plus the
  complete mutation suite in 18 shards (aiming at 45 minutes, at most 60). All multi-line logic of `ci.yml` and
  `release.yml` lives in `scripts/workflow.py`, failed jobs upload `logs-*` artifacts, and manual `debug` runs open a
  15-minute terminal on the runner (REL-06).
- **Approval moves as data:** moved approval state transitions of the example module from code into
  `reference/seed/approval_move.csv` and reference migration `0002_approval_move` (DAT-15).
- **Working language setting:** `scripts/setup` stores `[tool.app.records].language` in `pyproject.toml`, so the check
  for American English only inspects `records/` and `playground/` when the working language is English.

### Changed

- **Packages and toolchain:** updated Python development and test dependencies (`hypothesis 6.173.3`,
  `linkify-it-py 2.2.1`, `schemathesis 4.36.0`, plus transitive `filelock`, `jsonschema-rs`, `python-discovery`,
  `sse-starlette` and `virtualenv`), frontend npm packages (`@lucide/vue 1.91.0`, `bootstrap-vue-next 1.5.0`,
  `motion-v 2.14.1`, `vue-echarts 8.4.0`, `@biomejs/biome 2.6.11`, `eslint 10.17.0`, `jsdom 31.3.0`, `knip 6.56.0`,
  `type-coverage 2.31.3` and `vite 8.4.3`), `oasdiff 1.44.0`, and the Debian snapshot (`20261214T000000Z`, including
  OpenSSL `3.5.10-1~deb13u1`). Regenerated `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb`.
- **Personal Git hooks:** `scripts/hooks/commit-msg`, `scripts/hooks/pre-commit` and the new `scripts/hooks/pre-push`
  hand over to personal hooks in `.git/hooks`.
- **Maintainer squash-and-merge workflow:** switched Aquarium's own pull request merges to squash and merge
  (`gh pr merge <n> --squash --delete-branch` with PR title and commit details), updated
  `scripts/standards_release.py` (`pr-green`) to verify the squashed release commit's tree against the tested PR head,
  and updated `scripts/maintain/after_merge.py` to verify the merged head before cleaning up the local branch.
- **README (English and German):** describes Atoll as the planned asynchronous variant, adds a security responsibility
  note under the security section, restores the CI badge, and updates the release badge.
- **American English and spelling checks:** replaced British punctuation wording with "period" across rules, scripts
  and texts, expanded the British spelling check, excluded non-English document parts and glossary translations from the
  American English check, and updated CSV export descriptions in `config/frontend/i18n/en.json` and `de.json` to name
  each command's own example filename.

### Fixed

- **SFTP under unnamed user IDs:** `src/app/kernel/local_user.py` supplies a local user name when running as UID 10001
  or 1001 without `/etc/passwd` or `USER`, so `asyncssh` no longer raises `OSError` on connect.
- **Reference database on fresh checkouts:** processes that start without Django (`health`, `serve`, CLI deputy) build
  `reference/reference.sqlite` in a separate process (`--apart`) instead of configuring Django with only the
  `reference` app; `.gitignore` ignores `/reference/.reference.sqlite.*.tmp*`; `tests/support/databases.py` exposes
  `reference_database()` and `tests/contract/test_approval_store_contract.py` uses it so random test order never hits
  `FileNotFoundError` on a fresh checkout.
- **Mutation testing startup:** fixed `[tool.mutmut].also_copy` in `pyproject.toml` to copy `.github/workflows/` as a
  directory instead of a single file into a missing parent, and updated `scripts/python_mutation.py` to print
  `mutants.log` when a run produces zero mutants.
- **Setup, doctor, steward, memory regulator and restore:** adding a UI language after pruning pointers falls back
  cleanly in `scripts/setup.py`; `scripts/doctor` counts only the project's own images; the steward matches regional
  language tags such as `zh-Hans-CN` to `zh-hans`; the memory regulator reports exhaustion cleanly without keeping a
  stale reading across steps; failed job switches keep their call counts; restore checks stop within their limit; and
  the `mariadb_client.cnf` mount in `compose.database.yaml` carries `:ro,z` for SELinux.
- **Toolchain fetch before a release and SemVer pre-releases:** `scripts/update_toolchain fetch` now loads
  `from = "release"` files strictly from published releases (never upstream sources) in three stages: `v<version>`
  first (exclusive on published release tags or `--release-only`), then the newest published regular release for
  unchanged files while `v<version>` is not published yet (unblocking release pull requests and `release.yml`), then
  published SemVer pre-releases (`vX.Y.Z-rc.N`) for newly updated archived files. Added
  `scripts/update_toolchain check-released` and `prerelease vX.Y.Z-rc.N [--confirm]`, updated
  `.github/workflows/standards-release.yml` and `scripts/standards_release.py` so toolchain pre-releases skip the
  standards release build cleanly, and updated `scripts/update_standards.py` to skip toolchain pre-releases even under
  `--include-prerelease`.
- **Test and CI reliability:** fixed the FIFO turn-queue phase-lock in `tests/integration/test_crashes_program.py`, ran
  the memory test of `serve` with `--no-healthcheck`, skipped `serial` tests inside xdist workers (`tests/conftest.py`),
  stabilized child-process, ballast, throttle and scribe tests under load, and gated CI log gathering on a successful
  checkout.

### Code changes

Carry these steps out in a project built with 1.2.1 (one built with an older version carries out the steps of each
version in between first). The files come from the tag `v1.3.0` of the template (`git -C <template checkout> show
v1.3.0:<path>`, or the release's source archive). The security step comes first, as a commit of its own
(`fix(core): apply security fixes of Aquarium 1.3.0`); the others follow as one step (`fix(core): apply the code
changes of Aquarium 1.3.0`).

1. **Security: JSON nesting, URL stripping, base path escaping, release workflow and minimatch.** Take
   `src/app/platform/files.py`, `src/app/entrypoints/web/browser_errors.py`, `src/app/entrypoints/web/vue_app_views.py`,
   `tests/support/https_proxy.py`, `scripts/workflow.py` and (when using GitHub CI) `.github/workflows/release.yml` from
   `v1.3.0`, update `minimatch` in `frontend/package-lock.json` (`scripts/dev bash -c 'cd frontend && npm update
   minimatch --package-lock-only'`), and remove the resolved `GHSA-3924-r96c-gp9w` entry from
   `config/build/audit_exceptions.toml`. Verify with `scripts/dev python3 scripts/vue.py audit` and `scripts/gates
   fast`, then commit.
2. **The remaining files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.2.1 v1.3.0 -- src tests
   scripts docs reference/seed/approval_move.csv` lists them: take each changed (`M`) and new (`A`) file whose owner in
   `config/build/blocks.toml` of `v1.3.0` is Aquarium Core, a building block the project kept, or a UI language it has
   (leave template-only files such as `scripts/maintain/` and `docs/decisions/` out). A file the project changed
   itself: merge the change in, never overwrite it. Key additions and updates include `src/app/kernel/local_user.py`,
   `src/app/platform/memory_regulator.py`, `src/app/platform/reference/__init__.py`,
   `src/app/platform/reference/models.py`, `src/app/platform/reference/migrations/0002_approval_move.py`,
   `src/app/entrypoints/web/steward.py`, `src/app/entrypoints/jobs.py`, `src/app/modules/example/` (with
   `reference/seed/approval_move.csv`), `scripts/gates`, `scripts/python_mutation.py`, `scripts/setup.py`,
   `scripts/prune.py`, `scripts/doctor`, `scripts/update_toolchain`, `scripts/update_standards.py`,
   `scripts/hooks/pre-push`, `tests/conftest.py`, `tests/support/databases.py`,
   `tests/contract/test_approval_store_contract.py`, `tests/integration/test_crashes_program.py`, `tests/e2e/serve`,
   `tests/e2e/storage` and `docs/reference/tabler/`.
3. **GitHub CI workflow (when the project uses GitHub CI):** take `.github/workflows/ci.yml` from `v1.3.0` and run
   `scripts/dev python scripts/prune.py --template-only` (so `ci.yml` uses the project's single concurrency group
   without the template's `push-` prefix).
4. **Shared configuration and translation files, keeping the project's own entries:**
   - `.gitignore`: change `/reference/.reference.sqlite.*.tmp` to `/reference/.reference.sqlite.*.tmp*`;
   - `config/build/blocks.toml` and `config/build/targets.toml` (`oasdiff 1.44.0` and Debian snapshot
     `20261214T000000Z`);
   - `config/frontend/i18n/en.json` and `config/frontend/i18n/de.json` (plus any other UI language the project keeps):
     update the example CSV filenames in the `export_*` descriptions;
   - with the block `external-db`: change the `mariadb_client.cnf` volume mount in `compose.database.yaml` to `:ro,z`.
5. **Project settings and packages (`pyproject.toml`, `frontend/package.json`, `frontend/package-lock.json`):**
   - in `pyproject.toml`, add `[tool.app.records]` with the project's working language (`language = "en"` or another),
     add `"scripts/workflow.py" = "py312"` to `[tool.ruff].per-file-target-version`, update `[tool.mutmut].also_copy`
     to copy `.github/workflows/` as a directory, and align `[tool.typos.default]` language exclusions;
   - update the pinned Python and npm packages in `pyproject.toml` and `frontend/package.json` to the versions in
     `v1.3.0` (keeping the project's own packages unchanged), then run `scripts/dev --no-build uv lock`,
     `scripts/dev bash -c 'cd frontend && npm install'` (updating `frontend/package-lock.json`),
     `scripts/update_toolchain update`, `scripts/licenses generate` (updating `THIRD_PARTY_NOTICES.md` and
     `reference/seed/reference.tinydb`) and `scripts/dev python scripts/generate_docs.py` (updating `docs/cli.md`,
     `docs/openapi.json` and `frontend/src/api/generated.ts`).
6. **Verify:** run `scripts/gates full`, then commit with "Current state" (GIT-12). Documents, backups and settings
   stay as they are.

## [1.2.1] - 2026-12-17

### Highlights

A project can now add any language Django knows to the interface and the documents, beside English and German. The
packages and the toolchain are up to date, among them Tabler 1.8, htmx 4 and Pinia Colada 2, and a ReDoS advisory in
semver is closed at once: load this version now and carry out its security step first.

### Security

- **semver 6.3.2 (GHSA-rfgr-cjwv-66j6):** a regular expression in semver's range parsing could take very long on a
  crafted range (ReDoS). Six entries of semver 6.3.1 under Babel in `frontend/package-lock.json` go to 6.3.2, nothing
  else; the full gates refused 6.3.1.
- **Security fixes never wait:** an advisory of any severity with a fixed version is updated at once for its one
  package, without the waiting time of five days and without other updates, and never answered with an exception of
  the audit (CTR-05, REL-02, SEC-13).

### Added

- **Further languages:** setup takes any language code or name Django knows, for the interface, the documents and the
  conversation; English stays the standard and German ships ready. A new interface language is wired like German:
  its texts start as a copy of English, with an entry in `Language`, a choice of `ui.language` and its block in
  `config/build/blocks.toml`, and the plan translates it in the first milestone. `config/build/doc_headings.toml` holds
  the headings of each documentation language, a document takes one part per language, and the glossary comes with
  every documentation language but English. A structural test checks that every language is wired everywhere (UI-15,
  DOC-06, DOC-07, PLN-02, PLN-05, SET-11, FIN-05; new `guide-languages.md` in `aquarium-frontend`).
- **A server in the cloud:** `docs/installation.md` shows how the program runs on a rented server or a cloud VM, always
  as one container behind a reverse proxy; a second one is refused by the instance lock (`instance_running`). The
  troubleshooting page, the FAQ, the README and PLN-02 follow.
- **Limits for the workers:** the README says how to limit the program like any other container (`cpus:`,
  `mem_limit:`) and with the two optional caps `WEB_MAX_WORKERS` and `JOBS_MAX_PARALLEL`.
- **Networks of the end-to-end tests:** `tests/e2e/network` makes their internal networks, `AQUARIUM_TEST_SUBNET` gives
  them a range of their own, and a used-up address pool gets a hint.

### Changed

- **Packages and toolchain:** Python packages, among them apprise, django-oauth-toolkit, granian, psycopg and
  SQLAlchemy, and every npm package within its major; Pinia Colada 2, Tabler 1.8 with its offline reference and htmx 4
  (its configuration in `base.html`, `hx-headers:inherited` on the body). uv 0.13.14, Python build 20261201, Node
  26.15.0, Chromium 160, oasdiff 1.43.0, rclone 1.76.1 and a new Debian snapshot. uv resolves for CPython only, the
  Python of the image. TypeScript 7, Python 3.15.3, cryptography 51 and VueUse 15 wait until the packages around them
  support them.
- **The CSV export** takes its decimal mark from the texts (`export.decimal_mark`): a language with a decimal comma
  writes semicolons.
- **Swagger UI's version stamps** are badges on the tokens, readable on Tabler 1.8's light code blocks.
- **The Gemini CLI example** in `docs/mcp.md` reads the token from the environment (`${AQUARIUM_TOKEN}`) instead of
  keeping it in `settings.json`, and the Cursor example names `_SECRET` beside `_TOKEN` and `_KEY` among the endings
  of a variable that Cursor leaves unresolved.
- **WSL's disk:** `docs/installation.md`, `docs/troubleshooting.md` and `scripts/doctor` name
  `wsl --manage <distribution> --compact` first (WSL 3.0 and later), diskpart for older versions.
- **README, FAQ and policies** read more naturally; the FAQ says that a backup also holds the tables of an external
  database and explains the commands of the Aquarium CLI.

### Fixed

- **MariaDB's first start on a clock that jumps back:** MariaDB makes its own TLS certificate on its first start, and
  its entrypoint's client refused it as not yet valid when the computer's clock went back a moment later, as WSL's
  clock does on some computers. `config/database/mariadb_client.cnf` (`[client] skip-ssl`) lets the local client skip
  TLS over the socket; `compose.database.yaml` and `tests/e2e/database` mount it. The program's own connection is
  unchanged.
- **Generated tables in every language part:** `scripts/generate_docs.py` filled only the first generated table of a
  document; a document with an English and a German part kept an old table in the second, and the data map stopped.
- **The schema contract** takes the strategy for a result nested too deep for Hypothesis's general form from the
  project's own `tests/support/project_strategies.py`.
- **Text keys:** `sa.text(...)` of SQLAlchemy no longer counts as a text key.
- **Revisions of the external database** make only what is not there yet, so a run on MariaDB or MySQL passes again
  after an interruption (DAT-13, `guide-outside.md`, the revision template).
- **The WebDAV copy test** passes with a server that sets its own times at the change of a second.
- **The installable app** reads its base path through `createHref`, as vue-router 5.7 asks.
- **Tests:** the program imports without a warning, the throttle test holds its clock within one minute, the manifest
  test makes file names as Linux gives them, and the browser tests' dev servers start one per worker beside Vite's
  lock.

### Code changes

Carry these steps out in a project built with 1.2.0 (one built with an older version carries out the steps of each
version in between first). The files come from the tag `v1.2.1` of the template (`git -C <template checkout> show
v1.2.1:<path>`, or the release's source archive). The security step comes first, as a commit of its own
(`fix(core): update semver for GHSA-rfgr-cjwv-66j6`); the others follow as one step (`fix(core): apply the code
changes of Aquarium 1.2.1`).

1. **Security: semver 6.3.2.** `scripts/dev bash -c 'cd frontend && npm update semver --package-lock-only
   --min-release-age=0'` moves only the semver entries in `frontend/package-lock.json`; then `scripts/dev python3
   scripts/vue.py audit` (no semver advisory left) and `scripts/licenses audit`. A project whose lock file has no
   semver below 6.3.2 has nothing to do. `scripts/gates fast`, then the commit.
2. **The files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.2.0 v1.2.1 -- src frontend/src
   frontend/tests frontend/build tests scripts docs Dockerfile` lists them: take each changed (`M`) and new (`A`) file
   whose owner in `config/build/blocks.toml` of `v1.2.1` is Aquarium Core, a building block the project kept, or a UI
   language it has. A file the project changed itself: merge the change in, never overwrite it. Among them are
   `src/app/modules/transfer/domain/exports.py`, `src/app/modules/transfer/application/use_cases/exports.py` and
   `src/app/bootstrap.py` (the decimal mark of the export), `src/app/kernel/settings.py`,
   `src/app/entrypoints/web/templates/pages/base.html` with `src/app/entrypoints/web/static/vendor/htmx.min.js`
   (htmx 4), `frontend/src/installable-app/service-worker.ts`, `scripts/generate_docs.py`, `scripts/setup.py`,
   `tests/support/documents.py`, the new `tests/support/project_strategies.py` and the new `tests/e2e/network`.
3. **The shared files, by hand, keeping the project's own entries:**
   - `config/build/blocks.toml` and `config/build/licenses.toml`, as in `v1.2.1`; `config/build/doc_headings.toml` is
     new: take it and keep the table of each documentation language the project has;
   - `config/frontend/i18n/en.json` and every other language the project has (`config/frontend/i18n/de.json` when it
     kept German): the new key `export.decimal_mark` (`.` in English, `,` in German and every language that writes a
     decimal comma) and the descriptions of the `export` commands, which now say "with commas, or with semicolons in
     a language that writes a decimal comma";
   - `frontend/.npmrc`: the comment on `min-release-age` now says that a security fix never waits;
   - with the block `external-db`: the new `config/database/mariadb_client.cnf` and its line under `volumes:` of the
     `mariadb` service in `compose.database.yaml`.
4. **The packages, one package or group per step** as `aquarium-stack` guide-updates shows (waiting time, notes, license
   check): bring each package that `pyproject.toml`, `frontend/package.json` and `config/build/targets.toml` of
   `v1.2.1` pin to the version named there, the project's own packages unchanged; `pyproject.toml` and
   `scripts/setup.py` name `platform_python_implementation == 'CPython'` in the environments of uv. htmx 4, Pinia
   Colada 2 and Tabler 1.8 are majors: the project's own templates that rely on inherited `hx-*` attributes mark them
   `:inherited`, and its own styles are checked against Tabler 1.8 by its browser tests. Then `scripts/dev --no-build uv
   lock`, `scripts/update_toolchain update` (it writes `config/build/bundled_runtime.toml` and
   `config/build/debian_runtime.toml`), `scripts/licenses generate` and `scripts/dev python
   scripts/generate_docs.py` (it writes `docs/cli.md`, `docs/openapi.json` and `frontend/src/api/generated.ts`).
5. **Documents:** where the project still keeps the template's documents, it takes `docs/installation.md` ("A server in
   the cloud"), `docs/troubleshooting.md` (`instance_running`), `docs/mcp.md` (the Gemini CLI and Cursor examples) and
   `docs/faq.md`.
6. `scripts/gates full` (it runs the changed end-to-end tests), then the commit with "Current state" (GIT-12).
   Documents, backups and settings stay as they are.

## [1.2.0] - 2026-12-15

### Highlights

Docker no longer fills the disk unnoticed: `scripts/doctor` gives everything the project leaves in Docker an expiry
date, warns while the build cache has no limit, and the gates stop before a build when space runs short. A program can
run services of other vendors beside it, such as Gotenberg for PDF files, and after a restore it checks `/data` against
the restored records. Load it and carry out its code changes next.

### Added

- **Companion services:** a program can use services of other vendors that run beside it in containers of their own,
  such as Gotenberg for PDF files, Tika for the text of documents or Ollama for a language model, and calls them
  through their API as connections of outgoing. The template `compose.companion.yaml` in `aquarium-main` gives each
  one its own profile, an image pinned by digest, a read-only container without privileges or published port, a
  network without a way out and a health check; a structural test holds every `compose.<service>.yaml` of a project to
  these rules (UI-20).
- **Forms with files for another service:** `Multipart` in `app.platform.outgoing` sends fields and files, buffered for
  `call` and streamed for `stream`, again after a failure when it can seek (UI-20).
- **Room on the disk:** `scripts/doctor` warns while Docker's build cache has no limit and names the `daemon.json` entry
  for each Docker, warns above 100 GiB of cache, checks the Windows drive of WSL's disks under WSL2 and fails below
  15 GiB free. `scripts/gates` runs `scripts/doctor --space` before `full`, `mutation` and every image build. The log
  of every service is limited to three files of 10 MB in the Compose files, the companion template and the deploy
  list, held by a structural test. `docs/installation.md` shows the limit, the prune and how to give the room of WSL's
  virtual disk back to Windows.
- **Leftovers in Docker:** `scripts/doctor` gives every image, container, volume and network of the project an expiry
  date: pinned and own ones stay, test leftovers go after 7 days, older pins and builds at once; those of other
  programs are only counted. Under WSL2 it warns when the virtual disk is far larger than its content, on macOS it
  notes the disk of the VM (CTR-17).
- **A check after every restore:** modules register a quick check in `parts.restore_checks` (`RestoreCheck`, like
  `AccountCleanup`). Once the restored data is in place, the process that ends the restore compares `/data` with the
  restored records and names missing files, files of another size and unrecorded ones, with up to five examples and
  the command that compares a file whole. The restore stands and ends with exit code 0; the report shows in the
  terminal, in `--json`, in the job result and on the backups page, and the log has `restore_checked`. The example
  module checks its files (BAK-08).
- **Sums of exact decimals:** `exact_sum(column)` in `app.platform.gateways.relational_gateway.types` adds `Exact`
  columns digit by digit on every database; SQLite's own `SUM` loses cents behind large amounts (DAT-13).
- **Revisions of the external database:** a structural test refuses two revisions with one number, a lost
  `down_revision` and more than one head; the guides show how old columns move to the gateway's types, the project's
  own code around Alembic and parallel branches with revisions.
- **The gates:** `scripts/gates full --failed` runs only the tests that failed last; one `full` or `mutation` runs at a
  time on a computer (QUA-14).
- **Helper agents and local models:** single or multi-agent mode is a question in every mode, with speed against
  tokens, cost and limits, and no helper agent starts before the answer; helper agents work only on bounded parts, at
  most two at once, each with a brief, and calculation rules are fixed by worked examples first (AUT-04, AUT-12).
  Local models work without token costs, but slower, and may go in circles on complex tasks (PLN-02, Before you
  start).
- **A red run on `main` is fixed at once,** on `main` without GitHub and on `fix/<slug>` with it; every merged branch
  is deleted on GitHub and locally (GIT-07, GIT-09, GIT-13).

### Changed

- **A connection may wait up to 600 seconds** for its answer instead of 120; a web or MCP request still gets 8 seconds.
  The table of connections gets a revision for it.
- **A value no other database can hold** fails the backup of the external database with the name of its column; NaN
  and infinite numbers are refused as well.
- **The README** names no counts of skills and rules.

### Fixed

- **Backups of PostgreSQL's `NUMERIC` without precision** read the value digit by digit, so the backup before the
  migration that converts the column passes; `Exact` refuses NaN and Infinity read from the database (DAT-13).
- **The export** closes PostgreSQL's server cursor when it stops early.
- **Setup run again after it stopped:** the dry run and the run compare every document of the skeleton with
  `docs/README.md`, so a row the stopped run did not write comes in exactly once and the dry run names it (SET-01,
  DOC-03).
- **A restore while `serve` runs:** the command line waits while `serve` is still to switch the restore its job handed
  over, instead of reporting the job interrupted with exit code 1 (BAK-04); the command line's steward keeps a call
  whose process ended while its parent lives (DAT-11). A failure after the switch no longer completes the number of
  another job, and the backups page shows the last restore also with more than 20 jobs.
- **The host scripts run in the bash of macOS:** bash 3.2 and the BSD tools, without `mapfile`, `realpath` or
  `xargs -r`, and with empty arrays under `set -u`; a structural test holds every Bash script to it (CTR-01).
- **SELinux:** the project mount of the dev container, the extra mounts of `scripts/dev` and the temporary folders of
  the end-to-end tests carry `:z`; `scripts/doctor` only notes SELinux, and `docs/installation.md` shows `chcon` for
  host folders of `/config` and `/data`.
- **Random port clashes in the tests:** servers started by tests take a port below the kernel's ephemeral range, one
  slice per worker, from `tests/support/ports.py` (QUA-09).
- **The browser tests' clock** starts ten seconds before the present and holds there, so a slow computer no longer runs
  past the moment a test wants.
- **The end-to-end tests of the external database** no longer assume the example, one table, unencrypted backups or
  empty needs.
- **Tests in a project that encrypts its backups or keeps exact decimals:** the tests, the browser tests and the
  end-to-end tests give the program a backup password and read a backup encrypted or not; the tests of the external
  database that use the example's table belong to the block `example-db`; the steady load test writes schedules of
  Aquarium Core, not the example's exclusions; and the test of the revisions prepares SQLite as the gateway does, so
  that a revision with a column of `Exact` runs there too.
- **The code changes of 1.1.0** name the lock of django-stubs-ext, the project's own `BinaryField` columns, the wiring
  tests and the translated manuals.
- **Release notes:** `scripts/standards_release.py notes` stops when GitHub names no account or pull request for a
  commit, instead of writing the author's name and the short hash; `--without-github` allows that on purpose.

### Code changes

Carry these steps out in a project built with 1.1.1 (one built with an older version carries out the steps of each
version in between first), as one step of their own (`fix(core): apply the code changes of Aquarium 1.2.0`). The files
come from the tag `v1.2.0` of the template (`git -C <template checkout> show v1.2.0:<path>`, or the release's source
archive).

1. **The files of Aquarium Core.** `git -C <template checkout> diff --name-status v1.1.1 v1.2.0 -- src frontend/src
   frontend/tests tests scripts docs Dockerfile` lists them: take each changed (`M`) and new (`A`) file whose owner in
   `config/build/blocks.toml` of `v1.2.0` is Aquarium Core, a building block the project kept, or a UI language it has.
   A file the project changed itself: merge the change in, never overwrite it. Among them are the new revision
   `src/app/modules/connections/adapters/migrations/0004_connection_timeout_seconds.py`, which the next start applies,
   `src/app/project_parts.py` with the register `restore_checks`, `src/app/bootstrap.py`, `tests/conftest.py` and
   `tests/support/ports.py`. `src/app/wiring.py` is the project's own: a project that kept the block `example` takes
   over its lines with `CheckAfterRestore`.
2. **The shared files, by hand, keeping the project's own entries:**
   - `pyproject.toml`: the new names in the vulture list (`Multipart`; `exact_sum`, `inherit_cache`, `_sum` and
     `_sum_on_sqlite` in the block `external-db`);
   - `config/build/blocks.toml`, as in `v1.2.0`;
   - `compose.yaml` and `compose.database.yaml`: `logging:` with `json-file`, `max-size: 10m` and `max-file: "3"` for
     each service; `compose.dev.yaml`: `.:/app:z`;
   - `config/frontend/i18n/en.json` and every other language the project has (`config/frontend/i18n/de.json` when it
     kept German): the new keys `backup.checked_match`,
     `backup.checked_differs`, `backup.checked_command` and `backup.checked_failed`, the placeholder `{column}` in
     `error.external_backup_value`, and "1 to 600" in `command.new_connection.arguments.timeout`,
     `command.edit_connection.arguments.timeout` and `vue.connections.timeout_help`.

   Then `scripts/dev python scripts/generate_docs.py` (it writes `docs/cli.md`, `docs/openapi.json` and
   `frontend/src/api/generated.ts`).
3. **The project's own code:**
   - a sum of an `Exact` column is `exact_sum(column)`, never `func.sum`; a `Uuid` column is never a key to sort, page
     or compare by, as each database orders it its own way (DAT-13);
   - a module that records files on `/data` registers a `RestoreCheck` in `parts.restore_checks` (BAK-08);
   - the project's own Bash scripts follow CTR-01, and `tests/structure/test_host_scripts.py` names what breaks it;
   - a test of the project that starts a server takes its port from `free_port()` in `tests/support/ports.py`;
     `tests/structure/test_ports.py` finds a `free_port` of its own;
   - the project's own deploy files (`deploy/*/compose*.yaml`) get `logging:` as in `compose.yaml`.
4. **A project that carried out the code changes of 1.1.0 before this version** checks what they name now:
   `grep -A1 -E '^name = "django-stubs(-ext)?"$' uv.lock` shows 6.1.3 for both, otherwise
   `scripts/dev --no-build uv lock --upgrade-package django-stubs-ext`; its own nullable `BinaryField` columns are
   typed like `sealed_secret`; wiring still in `src/app/bootstrap.py` moves into `src/app/wiring.py`; markers of the
   block `external-connections` go from its translated manuals too.
5. **On every computer that builds,** run `scripts/doctor` once; when it names a missing limit of the build cache, set
   the `daemon.json` entry it shows and restart Docker as it says.
6. `scripts/gates full` (it runs the changed end-to-end tests), then the commit with "Current state" (GIT-12).
   Documents, backups and settings stay as they are.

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
