# Changelog

All notable changes to Aquarium are documented in this file.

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
