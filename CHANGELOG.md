# Changelog

All notable changes to Aquarium are documented in this file.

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

Carry these steps out in a project built with 1.0.0, as one step of their own (`fix(core): replace orjson`). The
files come from the tag `v1.0.1` of the template (`git -C <template checkout> show v1.0.1:<path>`, or the release's
source archive).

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
7. `scripts/gates check`, then the commit with "Current state" (GIT-12). Existing documents, backups and caches stay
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
