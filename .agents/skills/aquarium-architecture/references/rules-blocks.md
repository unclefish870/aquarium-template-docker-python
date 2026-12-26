# Building blocks (BLK)

What every project keeps, which parts of the template are optional building blocks, of which kind each is, and how
blocks are removed and restored. "Building blocks" are removable parts of the template; "modules" are only the business modules of the
program (ARC-02). Load this file for the start round, discovery, the plan and the setup step.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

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
  the error pages with htmx (UI-03), the Vue app with the base of the package (STK-02), the HTTP API generated from
  the catalog with its OpenAPI document and the TypeScript generator, signed in by the session, the workbench,
  accounts with their roles and sign-in protection, Playwright,
- the core database, the job system with queue and schedules, and backup,
- the reference database (DAT-09), the program's documents with the tool directory (DAT-07), parallel work
  inside a job (DAT-11), the protection of changed data with originals, undo log and `undo job` (DAT-12),
  notifications through Apprise (UI-16), the tool runner with one wrapper per external program (SEC-02), upload and
  download through `transfer` (UI-19), the CSV export of every list (DAT-06), charts and the log view (STK-02),
- the calls out (UI-20): the one way of `app.platform.outgoing` with its library bridges, the connections the program
  needs with their state on the status page, webhooks, the page "Connections", and folders on WebDAV and SFTP servers
  as remote areas of the file gateway (DAT-01),
- tests on four levels with fakes, and the structural tests (doc drift, parity, documentation languages, blocks, pointer files),
- all program documents, Dockerfile, Compose files, dev container, CI, release workflow, Dependabot, pre-commit,
- `AGENTS.md`, the skill and the chat package.

Only the package is part of the template (STK-01); project-specific tools (for example ExifTool) are added in the project
(STK-06).

**Why.** These parts are what makes a program an Aquarium program. Every rule assumes they exist.

**Rejected alternatives.** "Make everything optional": rules would need exceptions for every missing part, and agents
could no longer rely on anything. "The calls out as a block": the file gateway reaches folders on WebDAV and SFTP
servers through their connections, so a program without them would lose kinds of storage every program offers.

---

## BLK-02 Building blocks and what each contains

**Rule.** Everything that is neither a building block nor a part of the variant is the base: it comes with every
program, is never asked for and never removed (BLK-01, STK-02). A part (`[part.<name>]` in `config/build/blocks.toml`:
the rack cache, the cap on the web workers, the database servers of `external-db`) comes with the variant and is never
asked for either. What a rule says about a part or a block holds for the variants that have it. The building blocks are
of two kinds:

- **Asked.** A function that does not depend on what the program is for, like a preference. The agent asks for each of
  them in every planning, through its mandatory item (PLN-05), and the block follows the answer. Only where the
  confirmed requirements already call for the function is the question left out; `external_access` is asked always, in
  every variant that has the block. An asked block can be added or taken out again at any later time (BLK-05).
- **By need.** A tool for one particular function of the interface. It is never offered as a question of its own. The
  agent keeps it when the plan foresees a function that needs it and it fits the interface concept, and lists it with
  that function under `building_blocks` (PLN-05, BLK-04).

| Block | Contains | Kind | Kept when |
| --- | --- | --- | --- |
| `two-factor` | TOTP sign-in with recovery codes, QR code with `segno`, the two-factor step on the sign-in island and in the account | asked | the user chooses two-factor sign-in (`two_factor`) |
| `backup-encryption` | AES-GCM encryption of backups with `cryptography`, password from a Docker secret | asked | the user chooses encryption (`backup`) |
| `external-db` | the relational database gateway (DAT-13): SQLAlchemy, Alembic, `psycopg` (LGPL, LIC-02) on Debian's `libpq5`, `PyMySQL`, its revisions, `migrate external`, the second part of the backup, `compose.database.yaml` with PostgreSQL, MariaDB and MySQL in the profiles `postgres`, `mariadb` and `mysql`, the e2e test against all three; one block for all four databases, so that a backup can move the data between them | asked | the program keeps working data in an external database (`working_data`); keeping it is the user's decision for the LGPL driver |
| `installable-app` | the Vue app as an installable app: the web app manifest (name, description, colors of `ui.json`, icons drawn from `icon.svg`, shortcuts), and the service worker from vite-plugin-pwa, which keeps only the app's shell, never the API, the sign-in or the error pages, and takes a new version only when the user reloads; it works only over HTTPS or on `localhost`; without the block `/app/sw.js` is a service worker that removes itself | asked | the user wants the program as an app (`installable_app`) |
| `feedback` | tones, speech and notifications of the system through native browser APIs when one of the account's jobs ended, each opt-in per account (`ui.sounds`, `ui.speech`, `ui.notifications`) on the account's page; they follow the signals of the base (STK-02) | asked | the user wants accounts to hear or be notified when their jobs end (`feedback`) |
| `external-access` | access from outside as one: `django-oauth-toolkit` with `jwcrypto` (LGPL, LIC-02) and its tables in the core database, the second door with `Authorization: Bearer` below `/api/v1/`, personal access tokens and OAuth clients with their catalog commands and the pages "Accesses" in the signed-in user's profile and the administration (UI-18, SEC-09), the consent island (UI-03); the MCP server, locally over stdio and over the network in a second Granian process (MCP); the administration page "API" with Swagger UI in one wrapper, read-only in operation, its own stylesheet on the tokens (UI-18); and the promise of no breaking change inside `v1`, held by oasdiff in the fast gate (UI-18) | asked | other programs are to reach the program from outside (`external_access`); without it the API answers only the Vue app's session, and nothing of the three is left |
| `sortable` | `SortableList`: a list the user puts in order with `useSortable` and SortableJS, dragged by a handle, the same by keyboard (Space, the arrow keys, Escape), every step announced in a live region (UI-14), sliding on the spring of the modern layer | by need | the interface has a list whose order the user decides |
| `dashboard` | `DashboardGrid`: an arrangeable dashboard with GridStack in one wrapper component, by pointer and by keyboard, every step announced; the layout per account as a document of the module `dashboard` (`type`, `edit`, `del layout`, DAT-07) | by need | the interface has a view whose tiles the user arranges |
| `panes` | `PaneSplit`: resizable panes with splitpanes, the splitters named and moved by keyboard, the sizes kept in the browser, stacked on a narrow screen | by need | the interface has screens with list and detail or log and controls side by side |
| `user-secrets` | the module `vault`: what a user signs in with at another service, per user and sealed for this user in the core database; the catalog commands `dir`, `edit` and `del user-secret`, the page "My access data" in the signed-in user's profile, and `ProjectParts.vault`, with which a module of the program opens the entry of the user it runs for (SEC-05) | by need | a function signs in at another service as the user it runs for, not as the program |

`example-db` is no choice: the example's own table in the external database (`dir checksum-run`) and a reader of a
foreign database by reflection are the reference for both (ARC-08); it goes with `example` in the setup step, or with
`external-db`.

Every block brings its workbench section and its tests (STK-03). AI tool pointer files are entries in the same
manifest; they are kept or removed by SET-05.

**Why.** Larger programs share most of their needs, but not all of them. Shipping every block ready-made and removing
the unused ones is faster and more consistent than building each from scratch. The two kinds put each decision where
it can be made: whether sign-in needs a second factor or the program is installed as an app is the user's wish,
whatever the program does; whether a view needs a dashboard or a function needs a user's own access data follows from
the functions, which the plan knows.

**Rejected alternatives.** "Generate blocks on demand": generated code differs from session to session; shipped blocks
are tested in the template CI. "Tiers instead of blocks": tiers bundle needs that do not belong together. "Ask for
every block": the user would decide on tools for functions the program may not have. "Derive every block from the
concept": a wish that no requirement shows, such as tones at the end of a job, would never be offered.

**Applies when.** Planning (choice) and the setup step (pruning).

---

## BLK-03 `blocks.toml` assigns every file exactly once

**Rule.** `config/build/blocks.toml` is the manifest of all blocks. For each block it lists: its kind and the one
sentence it is explained with (BLK-02), files (paths or globs), its Python packages (for `pyproject.toml`, runtime and
dev group), tests, documentation sections, import-linter contracts, its entries in `targets.toml`, its npm packages
and top-level keys of `package.json`, its texts (prefixes of the i18n keys), the names core files may use only on lines
marked for it, the blocks it requires, and whether it is template-only. A structural test assigns every file of the
repository to exactly one owner: the core (`[core]`), the project (`[project]`: in the template the project's
wiring files it starts from, `src/app/wiring.py` and its kin (QUA-14); the setup step adds the project's own files,
modules and tests), one block, an optional interface language (`[language.<code>]`), the pointer
file of one AI tool (`[pointer.<tool>]`, SET-05), or template-only. `playground/` is outside the manifest and
untouched by `scripts/prune` (PLN-20).

**Why.** Pruning and restoring are only reliable if the manifest is complete. The test turns "complete" from a promise
into a fact.

**Rejected alternatives.** "Folder per block": blocks touch shared files (`pyproject.toml`, `uv.lock`, `package.json`,
documents), which a folder cannot express.

**Applies when.** Always; every file added to the project is assigned (to `[project]`, or to the block it belongs to).

---

## BLK-04 Building blocks follow the plan; unused ones go at the end

**Rule.** Which building blocks stay is decided in planning and recorded in the plan. An asked block follows the
user's answer to its mandatory item. The blocks by need are the agent's list under `building_blocks` (PLN-05), each
with the function that needs it; the user confirms the list with the plan, and the design phase confirms it for the
interface (PLN-16). The setup step removes the blocks that are not needed (SET-03). A block kept for a requirement that
was dropped, or that turned out unused, is removed in the closing milestone (FIN-06) with everything that belongs to
it. A block that becomes necessary later, or an asked block the user wants after all, is restored (BLK-05), never
replaced by another tool (STK-05).

**Why.** Shipping every block ready-made and removing the unused ones keeps programs complete where they need it and
lean where they do not. Removing late leftovers at the end catches what the plan could not foresee.

**Rejected alternatives.** "Keep every block just in case": unused code still has to be understood, secured and
updated. "Remove blocks only in the setup step": requirements change during the build.

**Applies when.** Planning, the setup step and the closing milestone.

---

## BLK-05 Prune and restore from the same template version

**Rule.** `scripts/prune` removes blocks (SET-03) and restores them: `scripts/prune --restore <block>` takes the
block's files and entries from the template version recorded in `[standards]` of `targets.toml`, reading the template
repository (its tag `v<version>`) or a local copy given with `--from <path>`. It never mixes template versions: the
source must name the same version and carry the same `SHA256SUMS` in every `.agents/skills/aquarium-*/` as the project.
A restore is the reverse of the prune: packages go back where they were, texts and keys in the template's order; a
file with marks of the restored block whose own owner is still removed stays away, and the script names it; the files
it changed it formats like the prune (SET-03). Besides
the blocks it takes `--without-language <code>`, `--pointer <tool>` and `--template-only` (not with `--restore`),
`--dry-run` and `--no-lock`; it never follows a link. The restored block is then adapted to the project like any
other code, in a planned step.

**Why.** Needs change; a removed block must come back exactly as it was tested, matching the rest of the project.

**Rejected alternatives.** "Restore from the newest template": the block could depend on core changes the project does
not have yet; updating is a separate step (REL-12). "Rewrite the block by hand": the tested version already exists.

**Applies when.** The setup step and any later need for a removed block.
