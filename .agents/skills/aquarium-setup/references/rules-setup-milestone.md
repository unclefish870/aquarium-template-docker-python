# Setup milestone (SET)

The setup step M1-S1 turns the template into this project: it checks the start, decouples the project from the
template's base image and toolchain, removes everything the project does not need, and names the project. Load this
file together with the building blocks (`aquarium-architecture`), `aquarium-release` and `aquarium-container` for M1-S1.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## SET-01 M1-S1 is always the setup step

**Rule.** The first step of the first milestone of every project is the setup step M1-S1. It runs once, after plan
approval, on `main`, or with GitHub on the branch of milestone M1 (GIT-02, GIT-03), in this order:

1. Check the start (SET-02).
2. Decouple the base image (SET-08).
3. Prune unused building blocks (SET-03), remove template-only files (SET-04) and pointer files of unused AI tools
   (SET-05).
4. Decouple the toolchain (SET-07).
5. Add the copyright line (SET-09), set the program name (SET-10) and write the files for the deployment targets
   (SET-06).
6. Create the documentation skeleton and fill the project-owned sections of `AGENTS.md` (SET-11).
7. Complete `records/` (SET-12).
8. Run the gates of a milestone end and commit once (SET-13).

`scripts/setup check --plan records/plan.md` does step 1 and checks that every mandatory item of PLN-05 that applies
is answered and that the building blocks agree with the answers. `scripts/setup apply` does steps 2 to 7 in one pass:
it reads the plan by the keys of its rows, in any working language; flags win over the plan, and a choice that neither
gives stops it (the owner, the one-line description and `--backup-working-data` always come as flags). It relocks
`uv.lock` and `package-lock.json`, adds `[project]` to `config/build/blocks.toml` for the project's files (BLK-03),
removes the GitHub files that `permissions` and `ci` do not need and writes Dependabot's settings for a project on
GitHub (REL-11, REL-02), writes the test package of `testing` into `config/build/gates.toml`, records the starting
Aquarium Core state in `.git/aquarium/core-green` and `mutation-green` (QUA-14), and ends with exit 1 while leftovers
of a pruned block remain. What is left for the agent it lists: the banner, the files of the deployment targets, the
documents of the skeleton, the commit.

The setup step never runs again, not even in extension cycles (PLN-18).

**Why.** The template carries everything any project might need. Removing and adapting it in one planned step, in a
fixed order, leaves every project in the same clean starting state and keeps the setup out of the feature commits.

**Rejected alternatives.** "Remove unused parts when they get in the way": they would be tested, updated and misread
until then. "Set up before planning": what to remove depends on the answers to the mandatory items.

**Applies when.** Every new project, once. A conversion runs it with the differences of CNV-06.

---

## SET-02 Check the start: template commit, no remote to the template

**Rule.** A project starts in one of three ways (described in the template README):

- "Use this template" on GitHub (with GitHub),
- `gh repo create --template` (with GitHub),
- download, `git init` and a first commit `chore: start from Aquarium vX.Y.Z` (local only).

The setup step checks that:

- the history starts with the template commit and contains no foreign work,
- no remote points to the template repository `unclefish870/aquarium-template-docker-python`,
- `[standards]` in `config/build/targets.toml` names the template version the project started from.

If a remote points to the template repository (for example, after a plain `git clone`), the agent explains the problem
and removes the remote with the user's consent.

**Why.** A remote to the template would send the project's commits to the wrong place, or fail every push. Knowing the
exact template version is what makes standards updates (REL-12) and restoring building blocks (BLK-05) possible.

**Rejected alternatives.** "Work in a clone of the template": the clone keeps the template as `origin`, and the
template's own history mixes with the project's.

**Applies when.** M1-S1.

---

## SET-03 Prune unused building blocks with `scripts/prune`

**Rule.** Building blocks the project does not need are removed with `scripts/prune`: the asked blocks the user
answered with no, and the blocks by need that the list `building_blocks` of the plan does not name (BLK-02, BLK-04). The script reads `config/build/blocks.toml` (BLK-03) and removes everything that belongs to the
block: files, its Python packages (out of `pyproject.toml`, then `uv lock`, so that `uv.lock` follows), tests,
documentation sections, import-linter contracts and entries in `targets.toml`, the npm packages with their lock
entries, and the block's workbench section (STK-03). Afterward it checks that no orphans remain and formats the files it
changed with the project's ruff and Biome, as the fast gate expects them. Blocks are never removed by hand. The base is
never removed (BLK-01); blocks that turn out unused later go in the closing milestone (BLK-04).

**Why.** A building block is spread across code, tests, configuration and documentation. Removing it by hand always
leaves something behind. The manifest and the script make removal complete and repeatable, and restoring a block later
reverses exactly what was removed (BLK-05).

**Rejected alternatives.** "Delete the block's folder": requirements, tests, contracts and documentation would stay
behind. "Keep all blocks and ignore unused ones": see PRI-11.

**Applies when.** M1-S1.

---

## SET-04 Remove template-only files

**Rule.** The files listed under `[template_only]` in `blocks.toml` are removed in the setup step: the tests of the
template itself (the matrix of pruned block combinations, its README and release checks), the workflow and script of the
template's own releases (`standards-release.yml`, `scripts/standards_release.py`), the template's README with its
pictures, its notes before the start and its page on Aquarium Core, its security policy, its issue forms
(`.github/ISSUE_TEMPLATE/`), the tools that maintain Aquarium (`scripts/maintain/`), the rules for developing Aquarium
itself (`CONTRIBUTING.md`, `MAINTAINING.md` with `maintaining/`, `CODE_OF_CONDUCT.md`, the pull request template) and
the knowledge base of Aquarium itself (`docs/why.md`, `docs/terms.md`, `docs/decisions/`). The template README is
replaced by the project README built from the template `.agents/skills/aquarium-main/assets/templates/project-README.md`
(DOC-04), the template's `SECURITY.md` by the project's skeleton (SET-11, REL-11). The parts of the shipped documents in
`docs/` that speak only about the template (how Aquarium itself is developed, the choice of a template and its variants,
the checks of the template's own repository) stand between the HTML comments `aquarium:begin template` and
`aquarium:end template`, or end their line with the HTML comment `aquarium:template`. These markers have no name and
stand nowhere else but in section 0 of `AGENTS.md`, the switch between developing Aquarium and building with it, and in
`scripts/gates`, where each of the two is a `#` comment alone on its line. The start hook of that switch goes too: the
keys that `settings` of `[template_only]` names in the agents' settings files.

`scripts/prune` removes them together with the unused blocks (`--template-only`). A restore of a block and an update
of the standards never bring them back (BLK-05, REL-13).

**Why.** These files serve the Aquarium template repository, not the project. Left in place they would run template
workflows in the project's CI and present the template instead of the program.

**Rejected alternatives.** "Disable them instead of removing them": disabled files still confuse readers and agents.

**Applies when.** M1-S1.

---

## SET-05 Remove pointer files of unused AI tools

**Rule.** Only the pointer files, path hints and tool settings of the AI tools the user named (`ai_tools`, PLN-02) stay.
As of December 2026:

| AI tool | Pointer, path hints and settings | Skills |
| --- | --- | --- |
| Claude Code | `CLAUDE.md` (`@AGENTS.md`), `.claude/rules/aquarium-*.md`, `.claude/settings.json` | pointer skills `.claude/skills/aquarium-*/SKILL.md` |
| Gemini CLI | `GEMINI.md` (`@AGENTS.md`), `.gemini/settings.json` | `.agents/skills/` natively |
| Qwen Code | `QWEN.md` (`@AGENTS.md`) | `.agents/skills/` natively |
| GitHub Copilot | `.github/copilot-instructions.md` (VS Code, Coding Agent and CLI also read `AGENTS.md`; other surfaces need the file), `.github/instructions/aquarium-*.instructions.md` | `.agents/skills/` natively |
| Cursor | `.cursor/rules/aquarium-*.mdc` (reads `AGENTS.md` natively) | `.agents/skills/` natively |
| Aider | `.aider.conf.yml` (`read:` `AGENTS.md` and `aquarium-main/SKILL.md`) | via `read:` |
| Codex, Antigravity, Windsurf, Cline, Kiro, TRAE, Grok Build and others that read `AGENTS.md` | none (`.agents/hooks.json` stays in the core) | `.agents/skills/` natively |

If the user names a tool that is not listed, it is treated like the last row: `AGENTS.md` is the open standard for
instruction files and `.agents/skills/` for skills. Only when the user says the tool does not read `AGENTS.md`, and
names the file the tool reads instead, the agent adds a pointer file there with the same content as the others (DOC-12).

**A signpost on the host.** When the project lives in WSL or in a full Linux VM, an AI tool started on Windows or
macOS opens a folder of the host and finds nothing there. The agent offers once to write a signpost folder on the host
(suggested: `Projects\<program>` in the Windows user folder) from the template `signpost.md`: its `AGENTS.md` names the
project's Linux path and the way to open it; beside it stand only the pointer files of the tools above and, on Windows,
a starter for VS Code. It holds no code and no secrets and is not part of the repository. The answer goes into
`records/decisions.md`; the agent renews the signpost when the name, the path or the tools change
([guide-finishing.md](guide-finishing.md) §10).

**Why.** Every pointer file is one more file in the repository. Only the tools the user really uses need their tool-specific
files. The signpost costs the repository nothing and spares the user the way into WSL or the VM at every new session.

**Rejected alternatives.** "Keep all pointer files, they are harmless": they clutter the repository and suggest the
project supports tools nobody uses. "Remove all and rely on `AGENTS.md`": several tools do not read it reliably across
all surfaces, or use their own path-hint and settings files.

**Applies when.** M1-S1; again when the user starts using a new AI tool; the signpost also once in a project in WSL or
a Linux VM that has none.

---

## SET-06 Write the files for the chosen deployment targets

**Rule.** After the program name is set (SET-10), the agent writes one file per chosen deployment target
(`deployment_targets`) into `deploy/<target>/`, by the list and the table of CTR-12, asks about the memory limit
there, and tests each file with the three steps of CTR-12. `docs/installation.md` describes the installation on each
of them (DOC-03). `compose.yaml` and `compose.dev.yaml` always stay, because development, local runs and the gates use
them. When a run setting changes (a volume, an external path, a secret, a variable, a port), every file in `deploy/`
changes in the same commit and is tested again. A new deployment target is added in a step of its own.

**Why.** The files need the program's name and image, and they must be right on the first start; testing them where
they are written catches a wrong path or user ID before the user does. Changing all of them with the run settings
keeps them from drifting apart.

**Rejected alternatives.** "Ship templates and keep only the chosen ones": the template would carry files for systems
it cannot test, and they age quietly (CTR-12). "Write the files at the first release": the setup step already knows
everything they need, and the user can install from the first build on.

**Applies when.** M1-S1; every change of the run settings; a new deployment target.

---

## SET-07 Decouple the toolchain

**Rule.** A new project first builds with the Aquarium entries: its packages come from the registries anyway (CTR-05),
but its archived files (the Playwright browser) come from the attachments of the Aquarium release. In the setup step the agent
decouples it:

1. After pruning, remove every entry in `config/build/targets.toml` that is no longer needed; `scripts/prune` has
   already removed the packages of the pruned blocks from `pyproject.toml` and `frontend/package.json` with their lock
   files (SET-03).
2. Store the remaining archived files according to `permissions`:

| Variant | Where the archived files live |
| --- | --- |
| Local only | in the local Git repository, by the size zones of REL-03 |
| Local first, then GitHub | in the local Git repository; at the upload, files outside the small zone move to the attachments of the next release (while the project does not publish: its own `toolchain-<date>`) or, in the large zones, to their source (REL-03); a file above 100 MiB in the history rules out uploading the full history (FIN-10) |
| Full GitHub | small zone (every file below 50 MiB, the whole set below 100 MiB): directly in Git; otherwise the project's own toolchain release `toolchain-<date>` in its own repository, created with `scripts/update_toolchain upload` (W4, only with permission), or for the large zones the source (REL-03) |

Files with a dependable source need nothing more. No Git LFS (GitHub templates do not support it). Afterward the
project no longer depends on the Aquarium release. `scripts/setup apply` does this: no entry keeps the
template's `release`; the archived files that go into Git are let in by `.gitignore` (the rest of `toolchain/` stays
ignored), with the project's own repository as `[toolchain] repository` (`local/<name>` for local only); the other
files go into the project's own release with `scripts/update_toolchain upload`, or, once it publishes, into the
attachments of each of its releases (`release vX.Y.Z`, REL-01). On updates the agent offers to take
over newer Aquarium entries (REL-02).

**Why.** A project that keeps building from someone else's release breaks the day that release changes or disappears.
Decoupling makes the project self-sufficient while keeping the convenience of a ready-made start.

**Rejected alternatives.** "Keep using the Aquarium release": the project would depend on a repository it does not
control. "Always put the archived files into Git": large sets make every clone slow and hit GitHub's file limits.

**Applies when.** M1-S1; the upload part in the closing milestone of "local first".

---

## SET-08 Decouple the base image

**Rule.** The project first uses the Aquarium copies of the Debian base image and of the uv image. Right at the start
of the setup step the agent decouples them, keeping the same digests:

| Variant | Where the images live |
| --- | --- |
| Local only, and local first until the upload | `[toolchain] images = "local"`: one `.tar` per image and architecture in `toolchain/images/` (`scripts/mirror_images --save`), loaded before every build |
| With GitHub | `[toolchain] images = "registry"`: mirrored into the project's own registry with `scripts/mirror_images --confirm` (W4, only with permission) |

`scripts/setup apply` sets `[toolchain] images` and, for the local variants, keeps the images as files right away. A
kept `.tar` holds the image's own index with its digest and the blobs of one architecture. The `.tar` files stay
outside Git (Git ignores `toolchain/`, SET-07): another machine of the project keeps its own with
`scripts/mirror_images --save`, which fetches them again by the same digests.
`scripts/update_toolchain fetch` (which `scripts/dev` runs before every build, and the image gates) loads them into
Docker for `docker run` and unpacks them as OCI layouts; the build takes the base image and uv from these layouts as
named contexts under the exact `FROM` of the Dockerfile, because BuildKit asks the registry for an image pinned by
digest even when Docker holds it. A missing or different file stops the build. The source packages and the SBOM of the
base image (REL-04) go with it.

**Why.** Same reason as the toolchain (SET-07): the project must build without depending on the template repository.
Keeping the digests guarantees that decoupling changes nothing in the image.

**Rejected alternatives.** "Pull `debian` from Docker Hub and uv from its vendor's registry": tags move, and rate
limits and availability are outside the project's control. "Commit the kept `.tar` files": an image with all its
layers is large (about 100 MB for the base image and uv, several hundred with PostgreSQL), every new base image adds
as much to the history for good, and GitHub refuses a push with a file over 100 MiB; the digests already pin the
images, and the build needs PyPI, npm and the Debian snapshot from the network anyway.

**Applies when.** M1-S1, and again after a new base image or uv (`scripts/mirror_images --save`); mirroring for
"local first" happens at the upload (FIN-10).

---

## SET-09 `LICENSE` and the project owner's copyright line

**Rule.** In the setup step the agent writes `LICENSE` with the license the user chose (LIC-01) and the project
owner's line `Copyright (c) <year> <name>`, the name from the plan's `copyright_owner` (PLN-05), never inferred from
the Git author. `LICENSE` holds the full text of the license, never a pointer to it:
`scripts/setup apply` writes it from `.agents/skills/aquarium-main/assets/templates/licenses/` (MIT, Apache-2.0,
GPL-3.0-only, AGPL-3.0-only, and `LicenseRef-Proprietary` for a program that is not open source); for any other
license the user puts its full text into `inbox/`, and `apply` writes `LICENSE` from it with
`--license <SPDX identifier> --license-file inbox/<file>`, the owner's line in place of the text's copyright line with a placeholder, or above the text. The template's own line moves with the template's MIT text into
`THIRD_PARTY_NOTICES.md` (LIC-05).

**Why.** The project owner's work needs its own license and line; the template's notice must stay with the program as
its MIT license requires.

**Rejected alternatives.** "Keep the template's `LICENSE` and add a line": it would put the user's program under MIT
whatever the user chose. "Drop the template's notice": violates the MIT license.

**Applies when.** M1-S1.
---

## SET-10 Set the program name

**Rule.** `program_name` sets the image name, the repository name, the command name, the metadata in `pyproject.toml`,
the OCI image labels and the repository description in `pyproject.toml` (DOC-08); a program kept in local Git only
names no repository there, and the labels that point to one stay empty. `scripts/setup apply` also writes the
program's command into the examples of `compose.yaml` and `docs/` that show the template's `aquarium <command>`; what
names the template, not the program (paths such as `/opt/aquarium`, the labels `aquarium.*`, the variables
`AQUARIUM_*`, the stored prefix `aquarium sealed 1:`), stays. The internal Python package stays `app`. Setting the description on GitHub (`gh repo edit`) needs permission. `scripts/setup apply` also writes the one-line
description as `program.description` into the English texts, beside the name at the start of the command line and in
the web app's manifest; the agent translates it in the other interface languages. The agent replaces the template's picture
in `src/app/banner.txt` with the program's name in ASCII letters, drawn by itself without a tool such as `figlet`,
within the banner's form (CLI-05). The last line `><(((o> built with Aquarium` comes with the template; the user
decides whether it stays, and kept, it stays last and unchanged. A structural test fails while a
program of another name still shows the template's picture.

**Why.** One internal package name keeps every import, contract, test and pattern identical across all Aquarium
projects, so rules and canonical patterns apply without translation. The user-facing name lives where users see it.

**Rejected alternatives.** "Rename the package to the program name": every file, import and contract changes, and the
canonical patterns no longer match the code.

**Applies when.** M1-S1; again if the program is renamed.

---

## SET-11 Create the documentation skeleton in the chosen languages

**Rule.** The setup step turns the documentation skeletons (DOC-03) into the project's documents, in the
documentation languages the user chose (DOC-06): English only, English with further languages in one file, or one
other language; `[tool.app.docs] languages` in `pyproject.toml` records the choice, and a language without headings
gets a table in `config/build/doc_headings.toml`. Without German as an interface language (`ui_languages`, UI-15), the
step removes `config/frontend/i18n/de.json` and adapts the tests that switch to German; a language besides English and
German it wires like German, with its texts as a copy of the English ones for the step of the plan that translates
them.
Documents of pruned blocks are already gone (SET-03). `scripts/setup apply` creates the documents of DOC-03 the
template does not bring, in the chosen form and in the frame of DOC-03, adds their rows to the map `docs/README.md`,
and lists the template's documents that still need the form. What the template's documents say only about the
template went with its markers (SET-04); `apply` writes the project's source into the first steps of
`docs/installation.md`: the clone of its repository, or for local only its folder. The agent words what is left for
the program, and fills the project-owned sections of `AGENTS.md` that the approved plan already answers (DOC-11).

**Why.** Documentation is part of every step (DOC-09). With the skeleton in place from the start, every step only
fills in its own section.

**Rejected alternatives.** "Write the documentation at the end": it is then written from memory, not from the work.

**Applies when.** M1-S1.

---

## SET-12 Complete `records/`

**Rule.** The project records (DOC-02) are created in the first session, because the requirements summary and the plan
live there (PLN-09, PLN-10). The setup step completes the structure (`README.md`, `sessions/`, `requirements.md`,
`plan.md`, `decisions.md`, `inbox-index.md`, `design/` (PLN-16), `reviews/`, `reports/`,
`standards-feedback.md`) and commits it for the first time. During the build, `records/` is in Git in every variant;
what happens to it at the end depends on the variant (FIN-09). The records are written only in the working language.

**Why.** The plan must exist before approval, so the records cannot wait for the setup step. Their first commit
belongs to the setup step, the first commit after the template commit (GIT-02).

**Rejected alternatives.** "Commit the planning records before plan approval": drafts the user has not approved would
enter the history, and with GitHub `main` receives only milestone merges. Way A of a conversion is the one exception:
the work moves into another repository, and one commit there carries it (CNV-01, GIT-12).

**Applies when.** First session and M1-S1.

---

## SET-13 Setup ends with the gates green and one commit

**Rule.** The setup step ends with the gates of a milestone end green (`scripts/gates verify` with the test package the
user chose in `config/build/gates.toml`, QUA-14), including the block, orphan and pointer-file tests, the build for
every chosen architecture and a start with `health`. What could not run on this machine is named in the report and in
"Current state". The user may move that run to the end of the first milestone (a decision in `records/decisions.md`):
the setup step then ends with `scripts/gates check` green, and "Current state" names the `verify` run as open until
then. It is one commit: `chore(setup): set up <program_name> from Aquarium vX.Y.Z` with `Refs: M1-S1`.

**Why.** A clean, green starting point means every later failure belongs to later work. One commit makes the setup
reviewable as a whole and keeps it separate from the first feature.

**Rejected alternatives.** "One commit per setup action": the intermediate states do not build.

**Applies when.** M1-S1.
