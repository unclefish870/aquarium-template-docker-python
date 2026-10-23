# Building blocks (BLK)

What every project keeps, which parts of the template are optional building blocks, and how blocks are removed and
restored. "Building blocks" are removable parts of the template; "modules" are only the business modules of the
program (ARC-02). Load this file for the start round, discovery, the plan and the setup step.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## BLK-01 Core: always present, never pruned

**Rule.** The core is part of every project and is never removed:

- the modular hexagon with `bootstrap.py` and the import-linter contracts (ARC),
- error hierarchy, exit code enum, log event enum, `AppPaths`, `Settings` (`app.kernel`),
- loaders for TOML, YAML (including `logging.yaml`) and JSON (i18n), logging (logfmt, error ID, stderr), the secrets
  reader (`app.platform`),
- XML user settings with the command `set`,
- the command catalog, the CLI with its output module, `--help`, `--version`, `health`, `status`, `--json`, and the
  interactive shell (CLI),
- tests on four levels with fakes, and the structural tests (doc drift, parity, bilingual, blocks, pointer files),
- all program documents, Dockerfile, Compose files, dev container, CI, release workflow, Dependabot, pre-commit,
- `AGENTS.md`, the skill and the chat package.

Only mandatory tools are part of the template; project-specific tools (for example ExifTool) are added in the project
(PRI-07).

**Why.** These parts are what makes a program an Aquarium program. Every rule assumes they exist.

**Rejected alternatives.** "Make everything optional": rules would need exceptions for every missing part, and agents
could no longer rely on anything.

**Applies when.** Always.

---

## BLK-02 Building blocks and what each contains

**Rule.** The template contains these building blocks. The mandatory item `building_blocks` (PLN-05) decides which
stay; the agent recommends from the confirmed requirements.

| Block | Contains | Keep when |
| --- | --- | --- |
| `backup` | backup, verify, list, restore, clean-up, scheduler, backup page (BAK) | default; removed only on explicit refusal (BLK-04) |
| `backup-encryption` | AES-GCM encryption of backups with `cryptography`, password from a Docker secret | the user chooses encryption (requires `backup`) |
| `mcp` | MCP server generated from the catalog (MCP) | default; removed only on explicit refusal |
| `user-db` | user SQLite with migrations and `dump` | the program keeps relational state; with `web-django` too, for the tables of the blocks (Django's own database has Django's migrations, DAT-04) |
| `reference-db` | reference database built from CSV seeds | the program ships reference data (requires `user-db`) |
| `tinydb` | TinyDB for schemaless documents | the program keeps truly schemaless documents (DAT) |
| `jobs` | job table, `run`, `stop`, `resume`, `retry`, SIGTERM handling | the program has batch work (requires `user-db`) |
| `parallel` | parallel processing and the benchmark script | parallelism is considered (`data_volume`; requires `jobs`) |
| `data-protection` | originals backup, undo log, `undo job` | the program changes, overwrites or deletes data (`data_protection`; requires `jobs`) |
| `tool-adapter` | calling an external program through `subprocess` | the program uses an external program |
| `notifications` | notifications through Apprise | the user wants notifications (`notifications`) |
| `web` | what both web blocks share: `serve` with Waitress, htmx, styles, host check, secret key, login throttle, `/llms.txt` | goes with the web block that stays (requires `web-flask` or `web-django`) |
| `web-flask` | Flask with `security.py`, one password, login, settings, status and backup pages | browser interface without the Django criteria (UI-01; requires `web`) |
| `web-django` | Django with WhiteNoise, accounts with the administrator role, login, router, admin, settings, status and backup pages, `manage` | browser interface with at least one Django criterion (requires `web`) |
| `vue` | Vue islands with Vite and TypeScript, ESLint, `vue-tsc` and Vitest; Node.js and the npm packages in the build only | the Vue criteria for islands are met (UI-08; requires `web`) |
| `vue-app` | the Vue app with Vue Router and Pinia, one page under `/app/` behind the same login | the Vue criteria for the app are met (UI-08; requires `vue`) |
| `playwright` | Playwright and its browser in the dev container | the program has a web interface (requires `web`) |
| `gpu` | GPU variant of the base image | `gpu` is answered with yes |

At most one of `web-flask` and `web-django` stays; `web` stays with it and goes when both go. Deployment target
templates and AI tool pointer files are entries in the same manifest; they are kept or removed by SET-05 and SET-06.

**Why.** Larger programs share most of their needs, but not all of them. Shipping every block ready-made and removing
the unused ones is faster and more consistent than building each from scratch.

**Rejected alternatives.** "Generate blocks on demand": generated code differs from session to session; shipped blocks
are tested in the template CI. "Tiers instead of blocks": tiers bundle needs that do not belong together.

**Applies when.** Planning (choice) and the setup step (pruning).

---

## BLK-03 `blocks.toml` assigns every file exactly once

**Rule.** `config/build/blocks.toml` is the manifest of all blocks. For each block it lists: files (paths or globs),
lines in `requirements*.txt`, tests, documentation sections, import-linter contracts, toolchain entries, its npm
packages, its texts (prefixes of the i18n keys), the names core files may use only on lines marked for it, the blocks
it requires, and whether it is default-kept or template-only. A structural test assigns every file of the repository to
exactly one owner: the core, one block, or template-only. `playground/` is outside the manifest and untouched by
`scripts/prune` (PLN-20).

**Why.** Pruning and restoring are only reliable if the manifest is complete. The test turns "complete" from a promise
into a fact.

**Rejected alternatives.** "Folder per block": blocks touch shared files (`requirements.txt`, `pyproject.toml`,
documents), which a folder cannot express.

**Applies when.** Always; every file added to the project is assigned (usually to the core).

---

## BLK-04 Default-kept blocks are removed only on explicit refusal

**Rule.** The blocks `backup` and `mcp` stay unless the user explicitly refuses them. The agent recommends keeping
them and names what is lost if they go; for `backup` that includes the backup before every migration and the rollback
after an update (DAT-04, REL-09).

**Why.** Every program that owns data needs backup and restore, and every program benefits from being usable by AI
agents. Users rarely ask for either, but they miss both when they are gone.

**Rejected alternatives.** "Ask like any other block": an unasked default-off would remove them from almost every
project.

**Applies when.** Planning and the setup step.

---

## BLK-05 Prune and restore from the same template version

**Rule.** `scripts/prune` removes blocks (SET-03) and restores them: `scripts/prune --restore <block>` takes the
block's files and entries from the template version recorded in `[standards]` of `targets.toml`, reading the template
repository. It never mixes template versions. The restored block is then adapted to the project like any other code,
in a planned step.

**Why.** Needs change; a removed block must come back exactly as it was tested, matching the rest of the project.

**Rejected alternatives.** "Restore from the newest template": the block could depend on core changes the project does
not have yet; updating is a separate step (REL-12). "Rewrite the block by hand": the tested version already exists.

**Applies when.** The setup step and any later need for a removed block.
