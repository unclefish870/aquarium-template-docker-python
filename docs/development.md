# Development

## Overview

For developers and their AI agents: where the work runs (the dev container), how to open it from each kind of
computer and editor, how AI tools, trust prompts and post-edit hooks work here, what differs on a Mac, the gates and
the tests, the work on the interface, the playground for trials, and the way to a new module, use case or adapter.
Setting up the computer itself is in [installation.md](installation.md); how the image is built and kept current is in
[build.md](build.md); how the program is structured is in [architecture.md](architecture.md).
Developing Aquarium itself follows [CONTRIBUTING.md](../CONTRIBUTING.md) and [MAINTAINING.md](../MAINTAINING.md). <!-- aquarium:template -->

## The dev container

The computer needs only Docker (with Compose and buildx) and Git ([installation.md](installation.md)). Everything
else is in the stage `dev` of the Dockerfile, with the same packages and tools as the image: the tests run against
exactly what ships. `compose.dev.yaml` runs it with the source mounted at `/app`:

| What | Where |
| --- | --- |
| Python with the development packages | `/opt/python`, `PYTHONPATH=/app/src` |
| uv, actionlint, gitleaks, syft, zizmor, Biome | `/opt/tools/bin` |
| oasdiff | `/opt/tools/bin` | <!-- aquarium:block external-access -->
| Node.js and npm | `/opt/node`; the packages in `node_modules` of `frontend/`, which `scripts/vue.py` installs |
| the browser of the tests | `/opt/playwright` |
| the SQLite extensions the program loads | `/opt/aquarium`, as in the image |
| the user | the host user's ID, so that files written to `/app` keep their owner; home `/home/dev` |
| `/config`, `/data` | empty folders, so that the program runs here too (`python3 -m app <command>`) |
| `.secrets/` | covered by an empty folder in memory: development packages never see the agent's secrets |
| Docker | none: no socket, no client; the image gates run on the host |

`scripts/dev` is the way in from the host:

| Command | What it does |
| --- | --- |
| `scripts/dev` | opens a shell in the dev container |
| `scripts/dev <command>` | runs one command, then the container is gone; files written to `/app` stay |
| `scripts/dev scripts/vue.py dev` | the interface with hot reload on `http://localhost:5173/`, published on the host's `127.0.0.1` only |
| `scripts/dev --paths <command>` | takes the folders after `--from` and `--target` relative to where you are; a folder outside the project is mounted at its own path |
| `scripts/dev --prepare` | only loads the toolchain, activates the Git hooks and builds the dev image (for editors) |
| `scripts/dev --no-build <command>` | runs in the existing dev image without rebuilding it, after a version change that cannot be built yet ([build.md](build.md#python-the-tools-the-browser-and-the-debian-snapshot)) |

Before every command, `scripts/dev` loads missing toolchain files (`scripts/update_toolchain fetch`), points Git to the
hooks in `scripts/hooks`, creates `.secrets/` with mode 700, and rebuilds the dev image when its inputs changed; the
first build takes a few minutes. Inside the dev container it runs the command directly. In a Git worktree it also
mounts the repository's shared Git folder, so Git, the hooks and the gates work there too.

**What runs where:**

| On the host | In the dev container |
| --- | --- |
| `git`; the Git hook, which starts the fast gates in the dev container | `pytest`, ruff, mypy, uv, npm, Vitest, Biome, Playwright, pre-commit |
| `scripts/gates`: the code gates in the dev container, the image gates itself | `scripts/vue.py`, `scripts/licenses`, `scripts/generate_docs.py`, `scripts/migrations.py` |
| `scripts/update_toolchain`, `scripts/mirror_images`, `scripts/doctor` | the program: `python3 -m app <command>` |
| `docker compose up` for the program | |
| `scripts/finish secrets`, which must see `.secrets/` | |

## Editors

| Editor | How |
| --- | --- |
| VS Code | the extension "Dev Containers", then "Reopen in Container". `.devcontainer/devcontainer.json` runs `scripts/dev --prepare` first and uses the image it built, as the user `dev` with the host user's ID, in `/app`, with the Python, Ruff, mypy, Vue, Biome and TOML extensions and port 5173 forwarded |
| JetBrains IDEs | their dev container support opens the same `.devcontainer/devcontainer.json` |
| any other editor | edit the files on the host, run every command with `scripts/dev` |

`.editorconfig` gives every editor the indentation, line endings and line limits that ruff, Biome and the gates use.

The editor never builds the dev image itself: its build adds a generated Dockerfile outside the project, which Docker
Compose refuses without an extra permission, so `scripts/dev --prepare` builds it.

- **Windows:** keep the project in the Linux file system of WSL and start the editor from there (VS Code: `code .` in
  the Ubuntu window, in the project's folder); then open the dev container.
- **A full Linux VM on a Mac** (UTM, Parallels Desktop, VMware Fusion): the project lives in the VM; VS Code connects
  with "Remote - SSH" and opens the dev container there.
- **A signpost on the host:** an AI tool started on Windows or macOS opens a folder there and would find nothing. On
  request the agent writes a small signpost folder, for example `Projects\<program>` in the Windows user folder: its
  `AGENTS.md` leads every agent started there to the project, and a double-click on `Open <program>.cmd` opens VS Code
  in it (SET-05).

## AI tools and hooks

- **Trusting the project folder.** Many AI coding tools and editors ask whether you trust a repository before they
  apply its instructions, path hints, hooks or tool settings. Review the repository once and accept that trust prompt
  when you open it; without trust, the tool ignores `AGENTS.md`, the skills, the path hints and the hooks below.
- **Instructions and path hints.** `AGENTS.md` and `.agents/skills/` are the single source of all rules (DOC-11,
  DOC-12). Tools that need a pointer file (`CLAUDE.md`, `GEMINI.md`, `QWEN.md`, `.github/copilot-instructions.md`,
  `.aider.conf.yml`) or path-scoped hints (`aquarium-*` files under `.claude/rules/`, `.github/instructions/` and
  `.cursor/rules/`) receive thin pointers only, never rule text. The setup step removes the files of tools the project
  does not use (SET-05).
- **Post-edit formatting and linting hook.** `scripts/agent_format.py` runs after an agent edits a file, wired for
  Claude Code (`.claude/settings.json`), Antigravity (`.agents/hooks.json`) and Gemini CLI (`.gemini/settings.json`).
  It checks only the edited file: Python with `ruff format` and `ruff check --fix`, CSS/JavaScript/JSON/TypeScript with
  Biome. An import or a variable not used yet is reported, never removed, since the next edit may use it. Inside the
  dev container it runs directly; on the host it runs with the host's `python3` (3.9 or newer) in the existing dev
  image without fetching or building, and skips silently without such a `python3`, when Docker is unavailable, when
  the dev image has not been built yet or when Docker does not answer within 20 seconds (a container that ran out of
  time is removed). Remaining lint findings are reported back to the agent so it fixes them before moving on.
- **Start hook.** In Aquarium's own repository and its forks, `scripts/maintain/session_start.py` tells the agent at <!-- aquarium:template -->
  the start of a session whether it develops Aquarium or builds a program with it, and which rules apply (section 0 <!-- aquarium:template -->
  of `AGENTS.md`); the setup step removes it with its hooks. <!-- aquarium:template -->
- **Locks.** In Aquarium's own repository, a push, a new pull request and a run by hand go through only when their <!-- aquarium:template -->
  state is green here (`scripts/maintain/check_push.py`, run by the `pre-push` hook), and the commands of an agent that <!-- aquarium:template -->
  go past the checks are refused (`scripts/maintain/guard_command.py`): `MAINTAINING.md`, "Locks". The setup step <!-- aquarium:template -->
  removes them too. <!-- aquarium:template -->
- **Permissions and standards updates.** `.claude/settings.json` denies reading or editing `.env` and `.secrets/**` with
  Claude's file tools (while keeping `.env.example` readable); a shell command is not covered by these rules, so Claude
  asks before any command beyond the three it allows: `scripts/doctor`, `scripts/gates fast` and `scripts/gates check`.
  The secrets themselves stay in `.secrets/`, readable only by their owner (SEC-06). `scripts/update_standards apply`
  updates skills, pointer files and `aquarium-*` path hints, and leaves `.claude/settings.json` and
  `.gemini/settings.json` untouched so project-specific permissions and hooks stay intact.
- **Chat package.** For pure chatbots (Custom GPTs, ChatGPT projects, Gemini Gems, Claude projects, Perplexity
  projects), `chat/core.md` holds the core instruction (at most 8,000 characters) and four generated knowledge files
  hold the full skill pack (including Traps), rule index and Markdown templates (`scripts/chat_package.py`, DOC-13).
  Setup notes live in `chat/README.md`; `scripts/update_standards apply` keeps `chat/` in sync with `.agents/skills/`.

## On a Mac

The Linux environment of a Mac is a VM ([installation.md](installation.md#the-linux-environment-per-computer)). Four
things differ from Linux and Windows:

- **Architecture.** Apple Silicon is ARM64. The dev image and the program's image are built for ARM64 and run
  natively; an x86-64 image runs only emulated and slowly (with Colima through Rosetta, `--vz-rosetta`). Run the
  terminal and the Docker tool natively, not under Rosetta: `scripts/doctor` warns when the Docker engine runs on
  another architecture than the computer. The reference images of the visual comparison are kept per architecture
  (`tests/browser/screenshots/<architecture>/`, [The tests](#the-tests)).
- **Upper and lower case.** The file system of macOS ignores case by default: `Readme.md` and `README.md` are one file
  there and two on Linux. A structural test fails when two paths of the repository differ only in case
  (`test_no_two_paths_differ_only_in_case`), so a name that would clash on a Mac never gets in.
- **CPU, memory and disk.** Building the images and running the gates need more than most of these tools give by
  default. Colima starts with 2 CPUs, 2 GiB of memory and 100 GiB of disk; the command in
  [installation.md](installation.md#the-linux-environment-per-computer) gives it 4 CPUs and 8 GiB. Other tools set
  this in their settings. `scripts/doctor` checks the memory and the free space the engine sees.
- **The mounted source.** The dev container reads the project from macOS through the VM. With `virtiofs` this is
  fast; with older ways of sharing, the tests and the build are much slower. Colima uses it with
  `--vm-type vz --mount-type virtiofs`; with another tool, choose `virtiofs` where its settings offer a choice.

<!-- aquarium:begin template -->
## Variants

Aquarium is a family of variants ([terms.md](terms.md#aquarium-and-its-family)): Reef today, Cove and Atoll later.
None is the base of another ([ADR 0020](decisions/0020-three-variants-side-by-side.md)).

| Where | What |
| --- | --- |
| at its normal place | everything the variants share, once |
| `variants/<name>/` | only what this variant has for itself, under the path it has in a project (`variants/reef/src/app/platform/database.py`) |
| `[part.<name>]` in `config/build/blocks.toml` | what only some variants have: a function or an adapter, with the variants that have it, its files, packages, tools and texts, and the block it belongs to, if any |
| `variants = [...]` on a `[block.<name>]` there | the variants that offer the building block; without the line, every one |
| a marker `aquarium:part <name>` | lines of a shared file for a part: at the end of a line, or `aquarium:begin part <name>` to `aquarium:end part <name>`; the comment `aquarium:without <name> <line>` holds the line a program without the part has instead |
| a marker `aquarium:variant <name>` | lines of a shared file for one variant, in the same two forms; `aquarium:variant layout` marks what only the two source folders need |
| `[variant.<name>]` in `config/build/blocks.toml` | the variant's files, its packages, its files of the toolchain, its texts, and the `names` no other variant may show |
| `variants/parts.toml` | the register of the files below `variants/`: what each is for, why it is not shared, and its files per variant |

**A file lies at exactly one place.** Python reads `src/` and `variants/reef/src/` as one package, since the folders both
have in common carry no `__init__.py`; so do the tests, mypy, the linters and the image. Nothing is copied or put
together to work on it: edit the file where it lies, and use `scripts/gates` and `scripts/dev` as always.

**Shared or per variant?** Shared, as long as that takes little work and little risk: as it is, or with a few marked
lines. Where files would have to be taken apart for it, each variant has its own.

**A variant without a function.** What a variant does not have is a part: today the rack cache, the cap on the web
workers and the database servers of `external-db`, which Reef and Atoll have, as they alone offer the building block
`external-access`. Nobody is asked about a part; it comes and goes with the variant, or with its block. A part ends at
the files and lines that need it, and what a program without it still needs stays shared, such as a SQLite file as the
external database or the document at `/api/openapi.json`.

**A change reaches every variant.** `scripts/maintain/variant_parts.py check` runs with the tests of the template, so
before every push and every merge. As soon as two variants have a part, a change to one of them fails until the others
have it too, or until it is confirmed as that variant's alone, with the reason:

```bash
scripts/dev python3 scripts/maintain/variant_parts.py confirm "database access" --why "Cove has no log to fold"
```

The pull request says the same for its reader in the section `## Variants`, which `check_pr.py` asks for from the second
variant on.

**A project holds one variant.** The setup asks only about building blocks the chosen variant offers. It moves the
variant's files to their normal place and removes exactly what `blocks.toml` gives to others: `variants/`, the other
variants, and the parts and blocks this one does not have, each with its files, lines, packages, texts and tests. It
writes `variant` into `[standards]` of `config/build/targets.toml` and the checksums of the skills anew. It searches for
nothing: that the register is complete, the template proves once for every program.

- `tests/template/test_variants.py` settles a copy on a made-up second variant that has none of the parts and fails when
  a line of the code, the tests, the documents or the rules still names a part or something of Reef.
- `tests/template/test_pruned_variant.py` runs the static checks and the tests of a program without the parts, so a part
  used in shared code without a mark turns red there.

Every document and every rule speaks of every variant or marks its lines. Where the variants differ in how, the shared
text names what they have in common, such as "the writer of the documents", and the marked lines name how Reef does it.

**Adding a variant:**

1. Add `[variant.<name>]` to `config/build/blocks.toml`, its name to the `variants` of every part and block it has, and
   its files to every entry of `variants/parts.toml`; an entry it does not have gets an empty list. The tests of the
   register name what is missing.
2. Write its own files below `variants/<name>/`, with the same functions and classes the shared code calls in the others.
3. Mark the lines of the shared files that are not for it with the variants they are for.
4. Where a document or a rule has marked lines of another variant, write its own beside them, with its own marker.
5. Let the gates and the plan of the CI (`scripts/workflow.py`) run for each variant a change touches, each laid out as
   a project has it (`scripts/prune.py --variant <name>` in a copy); with a single variant there was nothing to choose.
6. Before its first release, set up a test project with it (`scripts/maintain/probe_project.py`): its gates are green and
   nothing of the others is in it.
<!-- aquarium:end template -->

## The gates
<!-- aquarium:begin template -->

The template and the projects made from it test differently. The template proves Aquarium Core for every project, so
it runs everything; a project tests what it changes, with the test package its user chose (QUA-14, REL-06):

| | The Aquarium template's own repository | A project made from the template |
| --- | --- | --- |
| when its CI runs | the short `check` on every pull request (at most 10 minutes); `check` over everything after a merge to `main` (at most 30); `full` with the whole mutation suite on the pull request of a release (at most 60), never on that of a candidate; always both architectures | on every push, pull request and version tag, when the user chose the GitHub CI |
| `check` | on a pull request four parts side by side on each architecture: the fast gates without their tests and three slices of the unit tests; after a merge every part of the gates, in ten slices on each architecture and four on x86-64 alone | three parts side by side in a public repository |
| after a merge to `main` | `check` over everything | `verify`; `full` on version tags |
| test package | `light` on a pull request, `complete` after a merge and on the pull request of a release | the user's choice in `config/build/gates.toml` |
| Aquarium Core's tests | all of them, every run | only when the project changed Aquarium Core |
| mutation testing | every file (`--all`), 18 parallel shards, within 60 minutes | only the changed files, minutes, with the packages `heavy` and `complete`; never `--all` |
| release | `standards-release.yml`; `release.yml` never publishes there | `release.yml`, without mutation testing, without the gates when the tag's CI ran green |
<!-- aquarium:end template -->

The GitHub workflows hold no logic of their own: every step of more than two lines is a command of
`scripts/workflow.py`, which runs the same on a computer with the variables the step sets, for example
`EVENT_NAME=pull_request PR_BASE_SHA=<commit> python3 scripts/workflow.py green` (REL-06). When a job of the CI turns
red:

1. If the job failed in its first step, "Check out repository", GitHub could not be reached: no test ran, the
   job has no logs, and running its failed jobs again is enough (`gh run rerun <run> --failed`).
2. Otherwise run the same part locally: the job's name shows it, `scripts/gates check --part <part>`,
   `scripts/gates verify --part <part>` or `scripts/gates full --part <part>`.
3. Download the artifact `logs-<job>-<number>-<attempt>` of the run: the runner's state, every container with its log,
   the kernel's messages and the tests that failed last (`gh run download <run> -p 'logs-*'`).
4. Only when a failure shows on GitHub's runner alone: start the CI by hand with `debug`
   (`gh workflow run ci.yml --ref <branch> -f debug=true`). A job that fails then opens a terminal on its runner for
   15 minutes, for the one who started the run and only with their SSH keys on GitHub; the address stands in the log
   of the step, and `touch /tmp/continue` ends it sooner. It runs over tmate's servers: never type a secret there.

`scripts/gates` runs the same checks locally and in the CI (QUA-14), in five levels. The code gates run in the dev
container; the image gates need Docker and run on the host.

| Level | When | Budget |
| --- | --- | --- |
| `scripts/gates fast` | before every commit (the pre-commit hook) | ≤ 3 min |
| `scripts/gates check` | after every step | ≤ 4 min, about 5 more when the change reaches the image |
| `scripts/gates verify` | at the end of a milestone | ≤ 10 min |
| `scripts/gates full` | before a release and in the closing milestone; it says first that it takes long | ≤ 15 min |
| `scripts/gates mutation` | at the end of a milestone, with the test package `heavy` or `complete` | – |

The budgets are measured on the maintainers' machines; on another machine a level can take more or less time.

**Nothing runs twice on the same files.** Each level consists of parts, which the table below names, and ends with
their times. A green part keeps its state in `.git/aquarium/parts/`: a hash of every file it can depend on, with the
level and the test package. While these are the same, no level and no commit hook runs it again, and a level whose parts
are all green on one state is a whole green run. Files that a part does not read are named in `leaves_out` in
`scripts/gates`, such as `docs/` for the integration tests; any other file, also a new one, runs the part again, and a
test that reads a file its part leaves out fails. pip-audit and npm audit count for a day, as their sources change
without the project.

After a red level and its fix, run the same command again: it goes on with the red part, those not reached yet and those
the fix concerns. While fixing, `scripts/gates verify --failed` runs the fast gates and then only the Python and browser
tests that failed on their last run; it records no green state.

**Side by side.** With 8 threads and 15 GB of memory (as Docker sees them) `verify` and `full` run three lanes at the
same time: the tests; Vitest with the audits; the image with its tests. On a smaller computer they run one after the
other. The tests that need the machine for themselves and the load test come last, alone. How many tests run at a time
follows the threads and the memory: one per thread with 1.5 GB each, those with a browser one per two threads with 3 GB
each, at most 8.

One `check`, `verify`, `full` or `mutation` runs on a machine at a time: a second one, from another agent, worktree or
project, waits until the first has ended (with `flock`, which Linux and WSL have); a `check` or `verify` with nothing
changed ends at once, unless `--package` now asks for more than the last green run tested.

`config/build/gates.toml` holds one choice of the project, its test package, asked at setup and changed at any time
(QUA-14); `scripts/gates full --package heavy` takes another one for one run:

| Package | Properties | Coverage limits (QUA-10) | Automatic browser checks of the project's pages | Load test | Mutation testing of the changed files (QUA-11) | Stress tests (`deep`) |
| --- | --- | --- | --- | --- | --- | --- |
| `light` | 50 examples | shown only | – | – | – | – |
| `standard` | 50 examples | yes | yes | 10 s | – | – |
| `heavy` | 200 examples | yes | yes | 30 s | yes | – |
| `complete` | 1,000 examples | yes | yes | 30 s | yes | when Aquarium Core changed |

A `gates.toml` of an older version with `depth`, `coverage` and `mutation` stops the gates until `package = "…"`
stands there instead: the user chooses which one.

With every test package `check`, `verify` and `full` leave out Aquarium Core's pytest tests (`core`, `block.*` and
`language.*` in `config/build/blocks.toml`) while no file of Aquarium Core has changed since `.git/aquarium/core-green`
(`scripts/setup apply` records the starting state; without the record the setup commit counts; a green `verify` or
`full` that ran them updates it, never `check`, which runs a selection; the CI takes it from the last green run on
`main`). Coverage then checks only the project's own modules (`[project]`). Markdown in `docs/`, `AGENTS.md`, the
generated files and the registers a new command, text, file or test choice changes (`src/app/catalog/commands.py`,
`config/frontend/i18n/*.json`, `config/build/gates.toml`) do not count as a change. A new package, module in
`config/build/blocks.toml`, setting group, place of the data map, entry of `config/build/facts_in_code.toml` or section of `config/backend/app_config.yaml` counts
only by what it changes of Aquarium Core's own entries (`scripts/core_changed.py`). A new module is wired in the
project's own files: `src/app/wiring.py`, `src/app/entrypoints/cli/render_project.py`, `frontend/src/project/routes.ts`,
`tests/support/project_pages.py`, `tests/support/project_stores.py` and `tests/support/project_strategies.py`. A change
to the frontend or to those pages runs the browser checks of every page anyway, except with the package `light`. A
changed version of a package or any other change to Aquarium Core runs its tests again, and `verify` and `full` then
take noticeably longer. `fast` (all unit, contract and structural tests), the project's own pytest tests, Vitest, the
audits, the image build and the end-to-end tests run at their levels as before. Only the template itself runs every
test, with `complete`. <!-- aquarium:template -->

**`scripts/gates fast`**, before every commit, runs the hooks of `.pre-commit-config.yaml` on every file, also on files
not yet committed:

| Check | What it finds |
| --- | --- |
| ruff check, ruff format | errors, unsafe calls (`S` rules), style; the format of the Python code |
| Biome | errors and the format of CSS, JavaScript, TypeScript and JSON |
| `scripts/vue.py check` | ESLint with the rules of accessibility and regular expressions, stylelint (tokens only), `vue-tsc`, type coverage, knip and dependency-cruiser ([The interface](#the-interface)) |
| mypy strict | types of the Python code |
| import-linter | the dependency rules of the layers (ARC-05, [architecture.md](architecture.md)) |
| deptry, vulture, typos | declared and imported packages agree, no unused code, no misspellings ([The tests](#the-tests)) |
| pytest | the unit, contract and structural tests, in parallel |
| `scripts/current_state.py` | `AGENTS.md` "Current state" keeps its required fields; in the commit hook of a configured project also that the commit updates it (an amend against the commit before; not the first commit, merge, rebase, cherry-pick, revert, or a commit of only `playground/` or `records/`); the gates check only the form (GIT-12, DOC-11) |
| gitleaks | secrets in the files |
| actionlint, zizmor | syntax, expressions and security issues in the GitHub workflows and Dependabot's settings (SEC-11) |
| `scripts/api_stability.py` | with oasdiff, a breaking change of the API against the last stable version ([api.md](api.md), UI-18) | <!-- aquarium:block external-access -->

While its hooks run, pre-commit sets the changes that are not staged aside as a patch in `.git/aquarium/pre-commit`
and puts them back after; a run that was stopped hard leaves the patch there, and `git apply <patch>` brings the
changes back (the hook names the file). After the pre-commit hook, the `commit-msg` hook checks the form of the
message (GIT-08, `scripts/commit_message.py`): with the host's `python3` when it is 3.9 or newer, else in the dev
container. Both hooks are in `scripts/hooks/`, which `scripts/dev` activates, together with a `pre-push` hook, which
checks nothing itself in a project. Since `core.hooksPath` points there, Git leaves `.git/hooks` alone: a hook of your
own there with the same name (`commit-msg`, `pre-commit`, `pre-push`), executable, runs after the project's hook,
`pre-commit` only after green gates. It can add a check, never skip one.

**`scripts/gates check`** runs the fast gates and then only what the change since the last green `check`, `verify` or
`full` can break. It compares the files Git would commit now with the state that last passed, which it keeps as a Git
tree in `.git/aquarium/green` (never in the index or a commit); without one it runs everything. This table has a row for
every part, with what makes it due:

| Part | What it holds | `check` runs it after a change to |
| --- | --- | --- |
| `static` | the hooks of `fast` without their tests | anything |
| `quick` | the unit, contract and structural tests that read no text of the repository | anything but texts: Markdown, `docs/`, the skills and their pointers |
| `texts` | those that read the texts | anything |
| `integration` | the integration tests, among them Schemathesis against every operation of the API ([The tests](#the-tests)) | Python code, the tests, `config/`, `reference/`, the Python packages, a script these tests use |
| `programs` | the unit and integration tests that start processes or a program of their own | the same |
| `vitest` | the tests of the interface | a file of the interface: the tests that import it; its configuration, packages, texts or tokens, the web templates: all of them |
| `browser` | the browser tests | the interface, the web entry point, the kernel, the settings, the interface's texts and tokens, the browser tests and their helpers |
| `serial` | the tests that need the machine for themselves | of the browser tests what `browser` names; the builds of the interface: its packages, `vite.config.ts`, `blocks.toml`, `targets.toml`, its texts and tokens; the workers under load: the web entry point, the platform, the processes of `serve`; the temporary databases: `src/native/`, `scratch.py`; a helper: the tests that use it |
| `pruned` | the program without each of its parts that can go, and without German | a line one of these copies has, in a file that also holds lines it lacks; the packages; what makes the copies | <!-- aquarium:template -->
| `image` | the image build and the ldd gate | the Dockerfile, Compose, the packages, the toolchain, `src/native/`, the scripts the build uses, `scripts/gates` |
| `image-run` | the image as it ships, with every command | the same, how the program starts, every entry point (`src/app/entrypoints/`), `tests/e2e/run` |
| `image-serve` | `serve` in the image, with the load test (in a project not in `check`) | the same as `image-run`, the capacity and the memory of `serve`, the load test, `tests/e2e/serve` |
| `image-storage` | the file gateway against real servers | the same as `image`, the file gateway, `tests/e2e/storage` with the tests it runs and their helpers |
| `image-database` | the relational database gateway against real databases | the same as `image`, the gateway, the Compose files and settings of the databases, `tests/e2e/database` with the tests it runs and their helpers | <!-- aquarium:block external-db -->
| `audits` | pip-audit and npm audit | nothing: `verify` and `full` run it |
| `history` | the license audit, the secrets in every commit, the API against the last stable version | nothing: `verify` and `full` run it |

Three rules keep the choice safe (`scripts/gates`, "What a change makes due"):

- **In doubt everything.** A file of a kind the table does not know runs every part, and where the script cannot tell
  for certain which tests of a part a change reaches, the whole part runs. Only a change of nothing but tests runs less:
  the changed tests and those that use a changed helper (`scripts/affected.py`).
- **Nothing is lost.** `verify` runs every part at the end of a milestone, those of the image when the change reaches
  it, and `full` every one before a release; with GitHub CI, `verify` also runs after every merge to `main`.
- **The table is tested.** A part without a row turns a structural test red, and so does a test that reads a file its
  part leaves out.
<!-- aquarium:begin template -->

In the template, the run on `main` after every merge runs every part of the table, whatever the change
([the template's CI](../maintaining/release.md#the-ci-of-the-template)).
<!-- aquarium:end template -->

`--part` runs one part of `check`, so that the CI of a public repository runs the parts side by side in about the same
time; it records no state. `unit` holds `static`, `quick`, `texts`, `programs`, `vitest` and `serial`, `integration`
holds `integration` and `browser`, and `image` those of the image.
<!-- aquarium:begin template -->
In the template, a fourth one, `pruned`, holds the part of that name.
<!-- aquarium:end template -->

**`scripts/gates verify`**, at the end of a milestone, and **`scripts/gates full`**, before a release and in the closing
milestone, run the fast gates and the stages below. The image gates, from the image build on, always run in `full`; in
`verify` they run when the change since the last green `verify` or `full` (a Git tree in `.git/aquarium/verify-green`)
reaches the image, and without such a state. A `verify` with nothing changed since then ends at once. A green `full`
also keeps its state in `.git/aquarium/full-green`. In a project, `check` runs the image gates without the load test.

| Stage | What it checks |
| --- | --- |
| every test with coverage, Hypothesis with the examples of the test package | in parallel and in a random order; the tests marked `heavy` (their own `serve` and browser, or a build of the interface) fewer at a time; the tests marked `serial` at the end, one at a time |
| coverage | at least 90% of the kernel and of the domain and application layers (QUA-10), with the package `light` shown only; while Aquarium Core's tests are left out, of the project's modules |
| Vitest with coverage | the Vue components and modules, with the limits in `vite.config.ts`, except with `light` |
| pip-audit, npm audit | known vulnerabilities of every locked package (SEC-13, [security.md](security.md)) |
| `scripts/licenses audit` | license class matrix (LIC-02) for every component, compiled-in ones included, approved weak-copyleft entries, the source archives of copyleft programs from their vendor, `[[native_wheel]]` entries for the locked versions, the user's own decisions (`[[user_decision]]`, reported as warnings, PRI-08), and freshness of `THIRD_PARTY_NOTICES.md` and the component directory in `reference/seed/` (LIC-05, QUA-14) |
| gitleaks over the history, `.secrets/` ignored | secrets in any commit (SEC-06) |
| `scripts/api_stability.py` | with oasdiff, no breaking change of the API against the last stable version before this one ([api.md](api.md), UI-18) | <!-- aquarium:block external-access -->
| image build and ldd gate | the image builds; every bundled program finds its libraries (CTR-10) |
| `tests/e2e/run` | the image as it ships: start, volumes, user IDs, read-only, every command |
| `tests/e2e/serve` | `serve` over HTTP: health, cache headers, a stop during a job, large files, the memory emergency mode and the load test for the seconds of the test package ([operations.md](operations.md#load-test)) |
| `tests/e2e/storage` | the file gateway against a real WebDAV and a real SFTP server (`rclone serve`, only for this test) |
| `tests/e2e/database` | the relational database gateway against a real one of every external database the program supports | <!-- aquarium:block external-db -->

**`scripts/gates mutation`** changes the code line by line and checks that a test notices (QUA-11): mutmut for kernel,
domain and application, Stryker for the TypeScript modules (`frontend/stryker.config.json`), each with at least 80% of
the mutants killed. It takes the files changed since its own last green run (`.git/aquarium/mutation-green`, recorded by
`scripts/setup apply` for the starting state, so Aquarium Core is mutated only where the project changes it); with the
test packages `light` and `standard` it ends at once. A project without a recorded run and without a setup commit
mutates nothing the first time and records its state; the next run takes what changed after it. `--all` takes every
file, which lasts about an hour: the template's own test before its releases; a project's `scripts/gates` refuses it.
Stryker leaves out values computed once at load (`ignoreStatic`); a module without logic is excluded with a `// Stryker
disable` comment that says why.

A gate that fails names the stage. Fix the cause and repeat that stage, not the whole run.

## The tests

The tests are sorted by level, each in its folder of `tests/` (QUA-09):

| Folder | What it tests | With |
| --- | --- | --- |
| `unit/` | the domain and the use cases | the fakes of `tests/fakes/`, no input or output |
| `contract/` | the same cases against the fake and the real adapter of a port | so that a fake never says something the adapter does not do |
| `integration/` | the real adapters with the bundled tools | temporary folders, small files |
| `structure/` | rules about the repository itself (QUA-13) | the files and their metadata |
| `browser/` | the interface in the browser | the program's own `serve` and the test browser |
| `e2e/` | the program in its image | a real start with real volumes, on the host |

The tests a program ships are short: a new test adds seconds to the gates, never a long run (QUA-09).

pytest runs the tests in the dev container, in a random order, each with a limit of five minutes and without any
connection except to the computer itself (QUA-09).

| Command | What it does |
| --- | --- |
| `scripts/dev pytest tests/unit` | runs a folder, a file or one test |
| `scripts/dev pytest -n 8 -m "not serial and not heavy"` | runs the tests in parallel, as the gates do |
| `scripts/dev pytest -n 4 -m heavy` | runs the tests with their own `serve` and browser or a build of the interface, four at a time; the interface is built once for all of them |
| `scripts/dev pytest -m serial` | runs the tests that need the machine or a shared file for themselves, one at a time: web workers under load, the build into the interface's folder, the changed `sw.js`, the line of the temporary databases in `/dev/shm` |
| `scripts/dev pytest --randomly-seed=<seed> …` | repeats the order of an earlier run, which names its seed in its first lines |
| `scripts/dev pytest -p no:randomly …` | runs the tests in the order of their files |
| `scripts/dev pytest tests/browser/test_screens.py --update-screenshots` | writes the reference images of the visual comparison anew for this machine's architecture (`tests/browser/screenshots/<architecture>/`), after a change of the look that is meant; look at each before it is committed. A missing reference is written and fails once; an image that differs goes to `frontend/reports/screenshots/` with its changes in red |

A test that only fails in some orders depends on what another test left behind. Run it again with the seed of the
failed run, and fix the test that leaves something behind, not the order.

**Schemathesis** tests the API against its document (UI-18): `tests/integration/test_api_schema.py` generates calls of
every operation of `docs/openapi.json`, valid and invalid, and sends them to the program in-process, signed in as an
administrator. No answer may be a server error, each must match its status code, headers and schema, and invalid
input and a call without the sign-in or with a wrong one must be refused. Each operation is a test of its own
(`-k "dir/job"`); a finding names the call as `curl`. Its settings are in `tests/support/schema_calls.py`: 50 calls per
operation, 200 at full strength; the operations that need the external database at once are left out (the relational
database gateway part of the image gates has one). "Every call the schema allows succeeds" is off: the catalog checks
more than a schema can say (a dry run before `confirm`, `If-Match`, the rules of names and paths).
<!-- aquarium:begin block external-access -->

`tests/integration/test_outside_api_schema.py` calls every operation open from outside the same way, with the token
of an access of the role `operate` instead of the session.
<!-- aquarium:end block external-access -->

Three checks of the fast gates look at the Python code as a whole (QUA-16); each is configured in `pyproject.toml`:

| Command | What it does |
| --- | --- |
| `scripts/dev vulture` | names functions, classes, constants and fields of `src/` and `scripts/` that nothing uses; a use in a test alone does not count. Delete what it finds; what a framework calls by its name goes into `ignore_names`, in the group with its reason |
| `scripts/dev deptry src scripts` | compares the imports with the dependencies of `pyproject.toml`: an import without a dependency, a dependency without an import, a development package in the program |
| `scripts/dev typos` | finds common misspellings in every text file; a word that is right goes into the word list `[tool.typos.default.extend-words]` |

## The interface

`frontend/` holds the Vue sources: `package.json` with exact versions, `package-lock.json` with the integrity checksum
of every package, and the configuration of Vite, TypeScript, ESLint and Vitest. `scripts/vue.py` installs the npm
packages from the npm registry whenever `node_modules` does not match the lock file (`npm ci`, without install
scripts), then runs the command:

| Command | What it does |
| --- | --- |
| `scripts/dev scripts/vue.py build` | builds the app with its page `index.html`, the stylesheet and `icons.svg` into `src/app/entrypoints/web/static/build/vue/`, as the image has them, and writes a Brotli and a gzip copy beside each file they make smaller |
| `scripts/dev scripts/vue.py dev` | starts `serve` and Vite's dev server in front of it, with hot reload, on `http://localhost:5173/`; Ctrl+C ends both |
| `scripts/dev scripts/vue.py check` | ESLint, stylelint, `vue-tsc`, type coverage, knip and dependency-cruiser; part of the fast gates, and of a commit that changes `frontend/`. knip leaves out `axe-core` (`knip.json`): the browser tests load it from `node_modules`, no frontend code imports it |
| `scripts/dev scripts/vue.py test` | Vitest with coverage; fails below the limits in `vite.config.ts` except with the test package `light` (QUA-10); part of the verify and full gates |
| `scripts/dev scripts/vue.py related [<file>…]` | Vitest without coverage, only the tests that import one of the files (paths below `frontend/`), all without files; part of the check gates |
| `scripts/dev scripts/vue.py mutation [<file>…]` | Stryker changes the TypeScript modules line by line and runs the tests that cover the line, only the given modules if named; fails below the limit in `frontend/stryker.config.json` (QUA-11); part of the mutation gates |
| `scripts/dev scripts/vue.py treemap` | builds once more and draws `frontend/reports/treemap.html`: which package takes how much of which built file |
| `scripts/dev scripts/vue.py audit` | `npm audit`: known vulnerabilities of every locked package, except those `config/build/audit_exceptions.toml` accepts ([security.md](security.md)); part of the verify and full gates (SEC-13) |

`dev` is the one way to work on the interface: Vite answers its own files under `/static/build/vue/` and the app's
page under `/app/`, and passes every other address to `serve`, so pages, API, cookie and CSRF work as in production,
on one origin. `scripts/dev` publishes the port on the host's `127.0.0.1` only; an editor's dev container forwards it.
Only in development mode, and only for pages that come through the dev server, Django links its sources and allows
inline styles and `data:` images, which the dev server needs. The data of this `serve` lives in the dev container and
is gone with it; set up the first user with the code from its log. To see the result exactly as in the image, run
`build` and open the program without the dev server. How the build turns the sources into the files the image serves
is in [build.md](build.md#how-the-interface-is-built).

## The playground

`playground/` is the place to try two or three variants of a function, a module or a look before deciding which one
the program gets (PLN-20). Each trial is a folder `playground/<topic>/` with a `README.md`: the question, the
criteria, the variants and the result. Its code is thrown away:

- Only gitleaks checks it; the other gates, the image (`.dockerignore`), the building blocks and `scripts/prune` leave
  it out. Code in the playground may import the program; the program never imports the playground (a structural
  test).
- It works with test data and simulated services. A package for a trial is installed only after its license check,
  into a folder of the topic that Git ignores, and is removed with the topic.
- The result goes into `records/decisions.md` (designs: `records/design/`) or an ADR. The chosen variant is then
  built again properly in the program, test first; playground code never moves into the program.
- The topic's folder is deleted in a commit of its own; the history keeps the trial. The closing milestone checks that
  `playground/` is empty or missing (`scripts/finish check`).

## A new module, use case or adapter

[architecture.md](architecture.md) holds the structure every new piece fits into; this section only names where to
start.

| New | Where | Details |
| --- | --- | --- |
| a function (a command) | a use case in its module, an entry in the catalog `src/app/catalog/commands.py`, the wiring in `src/app/wiring.py`, its output in `src/app/entrypoints/cli/render_project.py`, the texts in `config/frontend/i18n/`, then `scripts/dev scripts/generate_docs.py` | [A new function](architecture.md#a-new-function) walks each step; the CLI, the API and the other ways get the command from the catalog |
| a module | `src/app/modules/<name>/` with `domain/`, `application/use_cases/`, `application/ports/` and `adapters/`; its line in the contract "modules are independent" in `pyproject.toml`; its files in `[project]` of `config/build/blocks.toml`; its `wire_<name>` in `WIRINGS` of `src/app/wiring.py`; with tables, an app in `DJANGO_APPS` there | [Modules](architecture.md#modules) and [Layers](architecture.md#layers); a structural test fails when the module is missing from the contract |
| an adapter | the port in `application/ports/` of the module, named after what the module needs; the adapter in `adapters/`; its fake in `tests/fakes/`; one contract test in `tests/contract/` that runs the same cases against both | [Ports and adapters](architecture.md#ports-and-adapters) |
| tables | the models in the module's app, then `scripts/dev scripts/migrations.py new <app> "<what it changes>"`; each table's bound in `tests/support/project_stores.py` | [Migrations](data.md#migrations) |
| a view | its folder `frontend/src/<module>/`, its route and its entry in the sidebar (below `/admin/`: its tile) in `frontend/src/project/routes.ts`, its address in `tests/support/project_pages.py` | [The interface](architecture.md#the-interface); `router.ts` and `AppNav.vue` take them in |
<!-- aquarium:begin block example -->

The module `example` shows each of these pieces in working code: domain, use case, port, adapter, fake, contract
test, a job, a tool and its own tables. The setup step removes it.
<!-- aquarium:end block example -->

## Checking

- `scripts/dev true` builds the dev image, if needed, and ends without an error: the dev container works.
- `scripts/gates fast` ends green on an unchanged checkout: the tools, the hooks and the tests agree with the
  computer.
- `scripts/dev scripts/vue.py dev` shows the program on `http://localhost:5173/`, with the setup page on the first
  start.

## Good practice

- Run every tool through `scripts/dev`, never with `sudo` and never as root: files written as root in the project
  then belong to root on the host.
- Call the tools by name in the dev container (`biome`, the tools in `node_modules/.bin` of `frontend/`);
  `npx <name>` for a tool that is not among the packages of `frontend/` downloads a stranger's package and runs it.
- Start Vitest and npm through `scripts/vue.py`, never from the project root, which would create a second
  `node_modules/` there.
- After a package was added, leave a running shell and call `scripts/dev` again, which rebuilds the dev image.
- Run only the tests a change touches while working, and the gate of the level when a step ends.
- The source stays writable in the dev container, so a compromised development package could change scripts and
  hooks that later run on the host. The pinned and checked packages with their waiting time and a review of every
  change to `scripts/` are the protection there (CTR-11).

## Development and operation

| | Dev container | Installation |
| --- | --- | --- |
| the program | the sources of the checkout, `/app/src` | the image, read-only |
| development mode | on: the program runs from a Git checkout | off |
| the workbench `/app/styleguide` | in a build in the dev container, with its development packages | not in the image; the address answers 404 |
| `/config` and `/data` | empty folders in the container, gone with it; the program does not check that `/data` is a volume | volumes that keep the data ([installation.md](installation.md#volumes)) |
| the reference database | built by the program when it is missing or older than its seed ([data.md](data.md#reference-data)) | built by the image build |
| ports | `5173` for the dev server, on the host's `127.0.0.1` only | as `compose.yaml` publishes them ([installation.md](installation.md#ports-and-addresses)) |
| secrets | `.secrets/` hidden | Docker secrets in `/run/secrets` ([installation.md](installation.md#secrets-with-docker-compose)) |
| the user | the host user's ID | `10001` |

## See also

- [installation.md](installation.md): the computer, Docker and the Linux environment, and installing the program.
- [architecture.md](architecture.md): the layers, modules, ports and adapters a change fits into.
- [build.md](build.md): how the image is built, where every file comes from, and keeping the packages current.
- [data.md](data.md): the databases, their tables and migrations.
- [security.md](security.md): the threat model every new input is added to.
- [troubleshooting.md](troubleshooting.md): the dev container and the build when something fails.
- [README.md](README.md): every document with one sentence.
