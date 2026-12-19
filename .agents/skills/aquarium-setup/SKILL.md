---
name: aquarium-setup
description: "The setup step M1-S1 that turns the template into the user's project: the start check, scripts/setup check and apply from the approved plan with its flags, report and leftovers, pruning blocks, template-only files, pointer files and interface languages, decoupling toolchain and base images per Git variant, LICENSE and copyright line, the program name and the ASCII banner, the deployment files, the documentation skeleton, AGENTS.md and records/, the gates and the one setup commit. Use when: the plan is approved and M1-S1 starts; running scripts/setup or scripts/prune for the setup; a setup step stopped halfway or ended red; drawing the banner; the program is renamed; another machine of a local project needs its kept images. Not for: planning and the mandatory items (aquarium-planning); what differs in a conversion's setup step (aquarium-conversion; load both); removing or restoring a block later (aquarium-architecture); deployment files in detail (aquarium-container); later steps (aquarium-workflow)."
license: MIT
metadata:
  version: "1.3.0"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-setup

The first step of every project, M1-S1: the approved plan turns the template into the user's program, in one planned
pass, ending green in one commit. Three things matter most:

1. **The plan decides, nothing is guessed.** Every value the setup writes comes from the approved plan or from the
   user: the blocks to prune, the name, the owner, the license, the variant, the languages. A value the plan does not
   hold is asked, never inferred from the Git author or a likely default (SET-09, PLN-05).
2. **The script first, by hand only what it lists.** `scripts/setup apply` prunes, decouples and writes in one
   repeatable pass; its `next:` lines are the agent's list. Blocks are never removed by hand, a leftover is never
   ignored (SET-03).
3. **Every layer says the same, and the end is proven.** The name, the license and the languages are written in many
   files; each part ends with a search that finds no old value. The step ends with the gates green, one commit and a
   report that names what was not verified (SET-13).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The plan and its mandatory items are in `aquarium-planning`; the blocks in
`aquarium-architecture`; the deployment files in `aquarium-container`; versions and the toolchain in the release in
`aquarium-release`; a conversion's differences in `aquarium-conversion`.

## 1. When a task touches the setup

| The situation | What to do | Section |
| --- | --- | --- |
| the plan is approved; M1-S1 begins | the flow, from the start check to the report | §2, [guide-apply.md](references/guide-apply.md) |
| `scripts/setup check` or `apply` reports a problem, or ends with exit 1 or 2 | the tables of messages and their causes | [guide-apply.md](references/guide-apply.md) §2, §5, §6 |
| `apply` is done; its `next:` lines remain | the work by hand, in that order | §3, [guide-finishing.md](references/guide-finishing.md) |
| where the archived files and the images live now; an upload with permission | the variants of SET-07 and SET-08 | §4, [guide-decoupling.md](references/guide-decoupling.md) |
| the program name, the banner, the license | SET-09, SET-10 | §5, [guide-finishing.md](references/guide-finishing.md) |
| a conversion reaches M1-S1 | this flow with the differences of CNV-06 | `aquarium-conversion` §8 |
| a block was pruned by mistake | `scripts/prune --restore`, then the setup again | [guide-apply.md](references/guide-apply.md) §7 |
| the program is renamed later | SET-10 again: name, banner, the search of §5 | [guide-finishing.md](references/guide-finishing.md) §2, §3 |
| a further machine of a local project | `scripts/mirror_images --save` there | [guide-decoupling.md](references/guide-decoupling.md) §3 |

## 2. The flow (SET-01)

1. **Before.** The plan carries the user's approval (PLN-14). `git status` and the history: the template commit, the
   planning records, nothing else; changes the agent did not make are named and left alone. Work on `main` (local
   only, local first) or on `milestone/m1-<slug>` (full GitHub) (GIT-02, GIT-03). `scripts/doctor` on the host: a
   failure is fixed first, and a build cache without a limit is set up now with the user (`aquarium-operations` §9),
   before the builds of the setup fill the disk; expired items of the project in Docker (CTR-17) are shown to the
   user and removed with their yes.
2. **Check the start (SET-02):** `scripts/setup check --plan records/plan.md`. It finds a remote to the template, a
   damaged `[standards]`, an open mandatory item and a block table that contradicts the answers. The conditions it
   cannot see (data changed, further targets, notifications, data amount) the agent checks against PLN-05.
3. **Dry run:** `scripts/setup apply --from-plan records/plan.md --description "…" --owner "…"
   --backup-working-data yes|no --dry-run`. Compare every pruned block, pointer file, removed GitHub file and archived
   file with the plan; anything unexpected is cleared now.
4. **Run** the same without `--dry-run`. It prunes the unused blocks, `example` and `example-db`, the template-only
   files and parts of the documents, the pointer files of unused AI tools and an unused interface language (SET-03 to
   SET-05, SET-11); sets name, version `0.0.0`, description, license and owner (SET-09, SET-10); writes the project's
   source into `docs/installation.md` (SET-11); decouples toolchain and images (SET-07, SET-08);
   writes `LICENSE`, the project README, the document skeleton, `AGENTS.md` sections 1, 6 (a summary the agent
   completes, DOC-11) and 9, and the missing `records/` (SET-11, SET-12); removes the GitHub files that `permissions`
   and `ci` do not need and writes Dependabot's settings for a project on GitHub (REL-11, REL-02); writes the depth,
   the coverage limits and mutation testing of `testing` into `config/build/gates.toml` (QUA-14); records Aquarium
   Core's green state; formats the files the pruning changed and relocks `uv.lock` and `package-lock.json`. Exit 1
   means leftovers: remove each, run again until exit 0.
5. **By hand,** in the order of the `next:` lines (§3).
6. **Check:** `scripts/setup check`, `scripts/dev scripts/generate_docs.py`, `scripts/gates full` (SET-13, QUA-14).
7. **"Current state" and the one commit:** `chore(setup): set up <program_name> from Aquarium vX.Y.Z` with
   `Refs: M1-S1`, including the archived files kept in Git and `records/` (GIT-08, GIT-12).
8. **Report** to the user (§3, last line), then the next step from the plan.

The setup step runs once. Extension cycles never repeat it (PLN-18); a later block comes with `scripts/prune
--restore` (BLK-05).

## 3. What the script does, what the agent does

| Part | `scripts/setup apply` | The agent |
| --- | --- | --- |
| blocks, template-only files, pointer files, interface language | prunes them by the plan, reports leftovers | removes every leftover; checks the selection in the dry run |
| name, version, description, license, owner | `pyproject.toml`, `Dockerfile` labels, README, `AGENTS.md`; the program's command in the examples of `compose.yaml` and `docs/` | `topics`, `description_de`, `homepage` (DOC-08); the search for a missed example; the banner |
| `LICENSE` | the five shipped texts, or any other from `--license-file inbox/<file>`, with the copyright line | asks the user for the text of another license; reads the result once |
| toolchain and images | entries, `.gitignore`, `.tar` files for the local variants | `git add` of the kept files; the uploads with permission (full GitHub) |
| documents | the skeleton's first lines; the list of documents to bring into two languages | what the plan already says; the form of DOC-06; `docs/backup.md` by BAK-08; README and `AGENTS.md` sections 7, 8 |
| deployment targets | – | one file per target in `deploy/<target>/`, tested (SET-06, CTR-12) |
| `records/` | the missing files and folders | commits the planning records for the first time |
| GitHub files, test choices | removes `ci.yml` without `ci`, `release.yml` without publishing, Dependabot's settings without GitHub, `zizmor.yml` without a workflow; writes `.github/dependabot.yml` with GitHub; writes `depth`, `coverage`, `mutation` to `config/build/gates.toml`; records `core-green` and `mutation-green` | compares `removed:` and `gates.toml` with the plan; tells the user which files went |
| proof | – | the checks, "Current state", the commit, the report |

The report names: the program and `0.0.0`; the blocks pruned and kept in the user's words; license and owner; whether
the project uses the GitHub CI and the GitHub files that went; the test choices; where the toolchain and the images
live; the deployment files and how each was tested; what waits for permission; what was not
verified, and why. Each statement rests on a command of this step.

## 4. Decoupling in brief (SET-07, SET-08)

| | Local only | Local first (until the upload) | Full GitHub |
| --- | --- | --- | --- |
| archived files | all in Git | all in Git | small zone in Git, the rest in the project's `toolchain-<date>` release |
| base image and uv | `.tar` per image and architecture in `toolchain/images/`, outside Git | the same | the project's registry `ghcr.io/<owner>/<repo>/…` |
| needs permission | nothing | nothing until the upload (FIN-10) | `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` |

The digests stay the same: the image is identical before and after. Until the uploads of full GitHub, the archived
files outside Git exist only on this machine; "Current state" says so when the user postpones them. Details and every
command: [guide-decoupling.md](references/guide-decoupling.md).

## 5. Name, banner, license

- **Name (SET-10).** The image, the repository, the command and the metadata carry `program_name`; the internal package
  stays `app`. `apply` writes the program's command into the examples of `compose.yaml` and `docs/`;
  `scripts/dev scripts/generate_docs.py` writes `docs/cli.md` anew; the search in
  [guide-finishing.md](references/guide-finishing.md) §2 proves that no example was missed. What names the template,
  not the program,
  stays: the paths `/opt/aquarium`, `/run/aquarium`, `/dev/shm/aquarium`, the labels `aquarium.*`, the variables
  `AQUARIUM_*`, the stored prefix `aquarium sealed 1:`, the markers, the skills, `[standards]`, the template's notice.
  `apply` writes the one-line description as `program.description` into `config/frontend/i18n/en.json`; the agent
  translates it in the other languages' files, as `apply` lists them.
- **Banner (SET-10, CLI-05).** The agent draws the program's name in `src/app/banner.txt` itself: printable ASCII, at
  most 60 columns and 10 lines, no trailing spaces; the last line `><(((o> built with Aquarium` stays unchanged or
  goes, as the user decides. A structural test fails while the template's picture remains. Example and fitting a long name:
  [guide-finishing.md](references/guide-finishing.md) §3.
- **License (SET-09, LIC-01).** `LICENSE` holds the full text of the user's license with `Copyright (c) <year>
  <owner>`, the owner as the user wrote it; the template's MIT notice stays in `THIRD_PARTY_NOTICES.md` and the README.
  Every license is possible: the five shipped texts by name, any other with `--license <SPDX identifier>
  --license-file inbox/<file>` from the full text the user puts there.

## 6. Commands

| Command | Does |
| --- | --- |
| `scripts/setup check --plan records/plan.md` | the start conditions and the plan's mandatory items and block table (SET-02, PLN-05, BLK-02) |
| `scripts/setup apply --from-plan records/plan.md --description "…" --owner "…" --backup-working-data yes\|no [--dry-run]` | the whole automatic part of M1-S1; flags win over the plan |
| `… --license <SPDX identifier> --license-file inbox/<file>` | a license other than the five shipped texts (SET-09) |
| `scripts/prune [--dry-run] <block>…`, `--template-only`, `--pointer <tool>`, `--without-language de` | the pruning parts alone (the setup calls it) |
| `scripts/prune --restore <block>` | a block back from the template version in `[standards]` (BLK-05) |
| `scripts/mirror_images --save` | the images as files on this machine (local variants) |
| `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` | the uploads of full GitHub, with permission |
| `scripts/dev scripts/generate_docs.py` | `docs/cli.md` and the API documents with the program's name |
| `scripts/dev pytest tests/structure/test_banner.py` | the banner's form |
| `scripts/gates full` | the proof of the step (QUA-14) |

## 7. Rules of this area

| Rule | In one sentence |
| --- | --- |
| SET-01 | M1-S1 is always the setup step, once, after plan approval, in a fixed order |
| SET-02 | The start is checked: template commit, no remote to the template, `[standards]` complete |
| SET-03 | Unused blocks go with `scripts/prune`, never by hand, with no leftover |
| SET-04 | Template-only files go; the project README replaces the template's |
| SET-05 | Only the pointer files of the AI tools the user named stay |
| SET-06 | One tested file per chosen deployment target in `deploy/<target>/`, changed together with the run settings |
| SET-07 | The archived files leave the Aquarium release: into Git or the project's own release, by variant and size |
| SET-08 | The base image and uv leave the Aquarium copies: the project's registry or kept files, same digests |
| SET-09 | `LICENSE` with the user's license and the owner's copyright line; the template's notice stays |
| SET-10 | The program name where users see it, the banner drawn by the agent; the package stays `app` |
| SET-11 | The documentation skeleton in the chosen languages; `AGENTS.md` project sections from the plan |
| SET-12 | `records/` completed and committed for the first time |
| SET-13 | The setup ends with the gates green and one commit |

All in [rules-setup-milestone.md](references/rules-setup-milestone.md). Close by: PLN-05, PLN-14, PLN-18, PLN-19 (in
`aquarium-planning`); BLK-02 to BLK-05 (in `aquarium-architecture`); CTR-12 (in `aquarium-container`); REL-02, REL-03,
REL-08 (in `aquarium-release`); LIC-01, LIC-05 (in `aquarium-stack`); DOC-03, DOC-04, DOC-06, DOC-08, DOC-11 (in
`aquarium-documentation`); GIT-02, GIT-03, GIT-08, GIT-09, GIT-10, GIT-12 (in `aquarium-workflow`); QUA-14 (in
`aquarium-testing`); CLI-05 (in `aquarium-backend`); BAK-08 (in `aquarium-data`); CNV-06 (in `aquarium-conversion`);
FIN-10 (in `aquarium-closing`).

## 8. Traps

| Habit from elsewhere | Here |
| --- | --- |
| set up first, plan later | the plan decides what goes; the setup runs after approval (SET-01) |
| the Git author name as the copyright owner | asked; the Git name is only a suggestion (SET-09) |
| `rm -r` of a block's folder | `scripts/prune`: its packages, texts, contracts, tests and docs go with it (SET-03) |
| "the leftover does no harm" | removed, until `apply` ends with exit 0 |
| editing `uv.lock` or `package-lock.json` by hand | the package manager relocks them; `apply` and `prune` do it |
| `figlet` for the banner, or keeping the aquarium | drawn by the agent within the form; the test fails on the template's picture |
| replacing every "aquarium" with the program's name | `apply` names the command in the examples; paths, labels, variables and the sealed prefix stay |
| "only MIT, Apache, GPL, AGPL or proprietary are possible" | every license; another one from its full text in `inbox/` (SET-09) |
| writing a license text from memory | the text from the license's own source, put into `inbox/` by the user |
| renaming the package `app` | it stays; only the user-facing name changes (SET-10) |
| keeping the template's `topics` and description | the program's own, in `pyproject.toml` (DOC-08) |
| a commit per setup action | one commit; the intermediate states do not build (SET-13) |
| `git add -A` with the toolchain | only the archived files `.gitignore` lets through, by name; never the `.tar` images |
| uploading the toolchain or mirroring the images "while at it" | only with the user's go within `permissions` (GIT-10) |
| copying a deployment file from the internet | written for the program and tested on the target's terms (SET-06, `aquarium-container`) |
| deleting the setup skill afterward | it stays: part of the standards and their checksums |
| "done" while an architecture or Docker was not available | "done except", named, the user decides |

## 9. Never

- A setup before plan approval, or a second setup in a later cycle.
- A value written that the plan or the user did not give: owner, license, name, repository, variant.
- A block, a template-only file or a pointer file removed by hand; a leftover kept; `blocks.toml` edited to hide one.
- An upload, a mirror, a push or a change on GitHub without the user's permission.
- The template's notice removed from `THIRD_PARTY_NOTICES.md` or the README.
- A gate weakened or skipped to make the setup green; the step reported done with a red or unrun gate.
- A secret read or written during the setup; `.env` stays untouched.

## 10. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-apply.md](references/guide-apply.md) | running `scripts/setup check` and `apply`: where each value comes from, the dry run, the report, the messages, running again, `scripts/prune` |
| [references/guide-finishing.md](references/guide-finishing.md) | the work after `apply`: the name everywhere, the banner, the license, the documents, the deployment files, the checks, the commit, the report |
| [references/guide-decoupling.md](references/guide-decoupling.md) | where the archived files and the images live by variant; `--save`, the uploads with permission, later machines |
| [references/rules-setup-milestone.md](references/rules-setup-milestone.md) | the binding rules of the setup step (SET) |
| `aquarium-main/assets/templates/` | the templates `apply` writes from: `project-README.md`, `records/` files, `licenses/` |
