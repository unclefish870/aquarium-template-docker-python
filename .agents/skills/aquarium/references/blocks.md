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
- the web interface (UI-01): `serve` supervising Granian with Django and the worker process, the sign-in islands and
  the error pages with htmx (UI-03), the Vue app with the base of the package (STK-02), the HTTP API generated from the catalog, the
  workbench, accounts and sign-in protection, Playwright,
- the core database, the job system with queue and schedules, backup, and the MCP server,
- tests on four levels with fakes, and the structural tests (doc drift, parity, documentation languages, blocks, pointer files),
- all program documents, Dockerfile, Compose files, dev container, CI, release workflow, Dependabot, pre-commit,
- `AGENTS.md`, the skill and the chat package.

Only the package is part of the template (STK-01); project-specific tools (for example ExifTool) are added in the project
(STK-06).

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
| `backup-encryption` | AES-GCM encryption of backups with `cryptography`, password from a Docker secret | the user chooses encryption |
| `reference-db` | reference database built from CSV seeds | the program ships reference data |
| `tinydb` | TinyDB for document-like program information | the program keeps document-like, mostly read program information (DAT-07) |
| `parallel` | parallel processing inside a job and the benchmark script | parallelism is considered (`data_amount`) |
| `data-protection` | originals backup, undo log, `undo job` | the program changes, overwrites or deletes data (`data_protection`) |
| `tool-adapter` | calling an external program through `subprocess` | the program uses an external program |
| `external-db` | the database arm (DAT-13): SQLAlchemy, Alembic, `psycopg` (LGPL, LIC-02) on Debian's `libpq5`, its revisions, `migrate external`, the second part of the backup, `compose.database.yaml` with PostgreSQL in the profile `postgres`, the e2e test against PostgreSQL | the program keeps working data in an external database (`working_data`); keeping it is the user's decision for the LGPL driver |
| `example-db` | the example's own table in the external database (`dir checksum-run`) and a reader of a foreign database by reflection, the reference for both (ARC-08) | goes with `example` in the setup step, or with `external-db` |
| `notifications` | notifications through Apprise | the user wants notifications (`notifications`) |
| `two-factor` | TOTP sign-in with recovery codes, QR code with `segno`, the two-factor step on the sign-in island and in the account | the user chooses two-factor sign-in (`two_factor`) |
| `charts` | Apache ECharts with vue-echarts, imported per chart type, the canvas renderer and tooltips drawn into it (CSP, SEC-08), theme from `ui.json` in light and dark, `aria` and `decal` on, the data also as a table (UI-14), NOTICE in the license collection, the charts of the status page (UI-13) | the program shows charts |
| `sortable` | `SortableList`: a list the user puts in order with `useSortable` and SortableJS, dragged by a handle, the same by keyboard (Space, the arrow keys, Escape), every step announced in a live region (UI-14), sliding on the spring of the modern layer | the program has lists the user orders |
| `dashboard` | an arrangeable dashboard with GridStack in one wrapper component, layout per user | the user arranges tiles |
| `panes` | resizable panes with splitpanes | screens with list and detail or log and controls side by side |
| `logview` | log and output view with ansi_up inside TanStack Virtual: colours as classes on the tokens of `ui.json`, never HTML or inline styles, display only; a job's output on its page | the program shows tool or job output |
| `installable-app` | the Vue app as an installable app: the web app manifest (name, description, colours of `ui.json`, icons drawn from `icon.svg`, shortcuts), and the service worker from vite-plugin-pwa, which keeps only the app's shell, never the API, the sign-in or the error pages, and takes a new version only when the user reloads; it works only over HTTPS or on `localhost`; without the block `/app/sw.js` is a service worker that removes itself | the user wants the program as an app (`installable_app`) |
| `api-docs` | the administration page "API" with Swagger UI in one wrapper, read-only in operation, its own stylesheet on the tokens (UI-18) | administrators want the API reference in the browser |
| `tour` | guided tour with driver.js after setup | the program has a first-run tour |
| `confetti` | canvas-confetti at the end of long actions the user started | the program has such moments |
| `feedback` | sounds and speech through native browser APIs, opt-in per user | the program gives audible feedback |
| `gpu` | GPU runtime as the vendors' Python packages on the Debian base (CTR-09) | `gpu` is answered with yes |

Every block brings its workbench section and its tests (STK-03). Deployment target templates and AI tool pointer files
are entries in the same manifest; they are kept or removed by SET-05 and SET-06.

**Why.** Larger programs share most of their needs, but not all of them. Shipping every block ready-made and removing
the unused ones is faster and more consistent than building each from scratch.

**Rejected alternatives.** "Generate blocks on demand": generated code differs from session to session; shipped blocks
are tested in the template CI. "Tiers instead of blocks": tiers bundle needs that do not belong together.

**Applies when.** Planning (choice) and the setup step (pruning).

---

## BLK-03 `blocks.toml` assigns every file exactly once

**Rule.** `config/build/blocks.toml` is the manifest of all blocks. For each block it lists: files (paths or globs),
its Python packages (for `pyproject.toml`, runtime and dev group), tests, documentation sections, import-linter
contracts, its entries in `targets.toml`, its npm packages, its texts (prefixes of the i18n keys), the names core files
may use only on lines marked for it, the blocks it requires, and whether it is template-only. A structural test assigns
every file of the repository to exactly one owner: the core, one block, or template-only. `playground/` is outside the
manifest and untouched by `scripts/prune` (PLN-20).

**Why.** Pruning and restoring are only reliable if the manifest is complete. The test turns "complete" from a promise
into a fact.

**Rejected alternatives.** "Folder per block": blocks touch shared files (`pyproject.toml`, `uv.lock`, `package.json`,
documents), which a folder cannot express.

**Applies when.** Always; every file added to the project is assigned (usually to the core).

---

## BLK-04 Building blocks follow the plan; unused ones go at the end

**Rule.** The agent recommends the building blocks from the confirmed requirements; the user's answer to
`building_blocks` (PLN-05) is recorded in the plan. The setup step removes the blocks that are not needed (SET-03). A
block kept for a requirement that was dropped, or that turned out unused, is removed in the closing milestone (FIN-06)
with everything that belongs to it. A block that becomes necessary later is restored (BLK-05), never replaced by
another tool (STK-05).

**Why.** Shipping every block ready-made and removing the unused ones keeps programs complete where they need it and
lean where they do not. Removing late leftovers at the end catches what the plan could not foresee.

**Rejected alternatives.** "Keep every block just in case": unused code still has to be understood, secured and
updated. "Remove blocks only in the setup step": requirements change during the build.

**Applies when.** Planning, the setup step and the closing milestone.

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
