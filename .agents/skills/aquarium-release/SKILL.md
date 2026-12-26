---
name: aquarium-release
description: "Versions, publishing and standards updates of an Aquarium program: a SemVer version at every milestone end, with changelog entry and tag; 0.0.0 through 0.x to the scope's version; breaking changes; CHANGELOG.md with git-cliff; publishing only if the project publishes; updating and rolling back a deployment; the toolchain in every release; open-source files; the update check, applying or declining a newer version, what is new. Use when: a milestone ends and gets its version; choosing or checking a version number; writing the changelog or a migration section; deciding whether a change is breaking; publishing a version or pre-release; the update check at session start or extension cycle; a newer Aquarium version is offered, applied or declined; a toolchain release was uploaded; a deployment is updated or rolled back. Not for: packages, Python, Node.js, toolchain (aquarium-stack); the image (aquarium-container); commits, branches, merges, permissions (aquarium-workflow); the closing checklist (aquarium-closing)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-release

How the program gets its versions, how a version is published when the project publishes, and how the project takes
in newer Aquarium versions. Three things matter most:

1. **Every milestone ends with a version, in every project.** The agent derives the number from the commits by SemVer
   (REL-08), writes it into `pyproject.toml` with its changelog entry, and tags it `vX.Y.Z`; no question, also when
   the user does not care, because versions make the work traceable. The setup step writes `0.0.0`; the milestones
   count up through 0.x; the closing milestone sets the version of the scope (`1.0.0` for a usable program).
2. **Publishing is separate, and only for a project that publishes.** A tag publishes nothing. Only when `permissions`
   says the project publishes does the agent ask at a milestone end whether this version goes out, as a release or a
   pre-release; then it starts the release workflow for the tag (REL-07), after the user's yes (GIT-10). A project
   that stays local or private has versions and no releases, no pre-releases and no questions about them.
3. **Standards updates are offered, never forced.** At every session start and every extension cycle the agent runs
   `scripts/update_standards check`, proposes a newer Aquarium version with a summary, and the user decides; `apply`
   replaces only template-owned files, and code changes a new version requires run as a milestone of their own
   (REL-12, REL-13).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Updating packages, Python and the toolchain is in `aquarium-stack`; commits,
branches and permissions are in `aquarium-workflow`.

## 1. When a task touches versions, publishing or updates

| The situation | What to do | Section |
| --- | --- | --- |
| a milestone's functional check passed | the version step: number, changelog entry, tag; with GitHub the merge | §3, [guide-versions.md](references/guide-versions.md) |
| the closing milestone of the scope | its version by the scope: `1.0.0`, the next 0.x, or `1.0.0-<stage>.1` | §2, [guide-versions.md](references/guide-versions.md) |
| a change renames, removes or changes something users rely on | check it against the public surface; keep it compatible or make it a breaking change | §4, [guide-compatibility.md](references/guide-compatibility.md) |
| the changelog entry, a migration section | git-cliff for the generated part; the agent writes migration, the other language parts and highlights | §5, [guide-changelog.md](references/guide-changelog.md) |
| a milestone ends in a project that publishes | ask whether this version goes out, as a release or a pre-release; then publish with the user's yes | §6, [guide-publishing.md](references/guide-publishing.md) |
| the session starts, an extension cycle starts | `scripts/update_standards check`; a newer version is proposed | §7, [guide-standards.md](references/guide-standards.md) |
| the user says yes or no to a newer Aquarium version | `apply` (after `--dry-run`) or `decline`; then tell what is new | §7, [guide-standards.md](references/guide-standards.md) |
| a new `toolchain-<date>` was uploaded, or the user wants space back | the keep/delete question (REL-05) | §8 |
| a deployment is updated, an update failed, the user wants the previous version | REL-09 and `docs/installation.md` | §9 |

## 2. Versions

MAJOR for a breaking change users must adapt to, MINOR for a new function, PATCH for a fix; the table with what each
means for the users of the previous version is REL-08's.

- **From the commits:** `!` or `BREAKING CHANGE:` → MAJOR (in 0.x MINOR); `feat` → MINOR; only `fix`, `perf`,
  `refactor`, `docs`, `build`, `ci`, `test`, `chore` → PATCH; only `chore(playground)` → no version. The agent names
  the commits that decide it. A smaller number than the commits require is never set.
- **Reset:** raising a part sets every part to its right to 0 (`1.2.4` → `1.3.0` → `2.0.0`).
- **The way to the first version:** `0.0.0` after the setup step; every milestone the next 0.x (`0.1.0`, `0.2.0`,
  `0.2.1` …), where a breaking change is a MINOR step; the closing milestone the version of the scope (PLN-19):
  `1.0.0` for a minimal version, single modules or the full version, the next 0.x for a trial, `1.0.0-<stage>.1` for
  a pre-release. After that, SemVer as above in every extension cycle.
- **Pre-releases,** only in a project that publishes: `1.0.0-alpha.1` < `1.0.0-beta.1` < `1.0.0-rc.1` < `1.0.0`; in
  `pyproject.toml` by PEP 440 (`1.0.0a1`, `1.0.0b1`, `1.0.0rc1`).
- **The `v`** belongs only to the Git tag and the release (`v1.2.0`), never to `pyproject.toml`, the image tag or
  the changelog heading.
- **The one place of the version** is `[project].version` in `pyproject.toml`; the program, the "About" page and the
  image labels read it from there.

| The agent decides, in every project | The user decides, only in a project that publishes |
| --- | --- |
| the number of every version, by the commits; the version of the closing milestone, by the scope | whether a version goes out; a release or a pre-release and its stage; raising more than the commits require |

How to read the commits, the version step and the examples: [guide-versions.md](references/guide-versions.md).

## 3. The version step at every milestone end

After the positive functional check (GIT-05), in every variant and every mode:

1. **The number** from the commits since the last version tag (§2); in a project that publishes, first the question
   of §6, because a pre-release changes the number.
2. **The changelog entry** with git-cliff, then the migration section for a breaking change and the part of each further
   documentation language (§5).
3. **The commit** `chore(version): set version X.Y.Z` with the version in `pyproject.toml`, the changelog, the
   deployment files when they name a fixed version, and "Current state" (GIT-12); its `Refs:` names the milestone.
4. **The tag:** `git tag -a vX.Y.Z -m "M<n>: <milestone title>"`, without GitHub on that commit on `main`; with
   GitHub after the merge of the pull request on the merge commit, pushed with the branch (GIT-07). A tag publishes
   nothing.
5. **In a project that does not publish, the archive:** the image of this commit named `localhost/<program>:X.Y.Z`
   and saved as `dist/<program>-X.Y.Z-<arch>.tar` for `docker load` on the system (CTR-14).

No version when the milestone brought only `chore(playground)` commits. Details and the cases in between:
[guide-versions.md](references/guide-versions.md).

## 4. Breaking or not

The public surface of an Aquarium program is everything users, their scripts and their systems rely on: commands,
options, `--json` output and exit codes (`docs/cli.md`); the HTTP API below `/api/v1/` and the MCP tools
(`docs/openapi.json`); setting keys and environment variables (`docs/configuration.md`,
`config/build/environment.toml`); the data and its migrations; the layout of `/config` and `/data`; the deployment
files (ports, volumes, secrets, user ID); the event names and error IDs of `docs/operations.md`.

- **Compatible:** something added with a default that keeps the old behavior; a fix of behavior that was clearly
  wrong; a new look.
- **Breaking:** something removed or renamed, a meaning changed, a default of behavior changed, an input refused
  that used to work, a manual step needed after the update. A rename is always breaking: there are no aliases
  (CLI-08).
- **Data is never broken:** user data is migrated forward automatically at start (DAT-04), in every version; a
  version never asks users to convert data by hand.
- **The API with the block `external-access`** promises no breaking change inside `v1`; the gate compares
  `docs/openapi.json` with the last version from `1.0.0` on (`scripts/api_stability.py`), and a breaking change waits for `/api/v2/`.

When in doubt it is breaking. The surface table, how to find what changed since the last tag, and how to keep a
change compatible: [guide-compatibility.md](references/guide-compatibility.md).

## 5. The changelog

- `CHANGELOG.md` gets the entry of every version in its version step, generated with git-cliff from the Conventional
  Commits (GIT-08), grouped by type; `chore(playground)` stays out. The generated lines are not rewritten.
- Every breaking change names what users must do (the `BREAKING CHANGE:` footer); the version with a break gets a
  section `### Migration` with every step, before and after.
- With a documentation language besides English the agent writes its part of every version (DOC-06).
- A version's block is never edited after its tag.

How to write the entries, the migration section, the other language parts and highlights:
[guide-changelog.md](references/guide-changelog.md).

## 6. Publishing (only a project that publishes)

`permissions` says whether the project publishes (PLN-05; only with GitHub). If it does not, this section does not
apply: no releases, no pre-releases, no image in `ghcr.io`, no question.

If it does:

- **At every milestone end, before the version step,** the user chooses, all options as equals: publish this version
  as a release; publish it as a pre-release `X.Y.Z-<stage>.N` (alpha, beta, rc); or not now. A version not published
  now can be published later from its tag.
- **Ready:** `scripts/gates full` green (say first that it takes long), and `scripts/gates mutation` when the test
  package has it (QUA-14), the license audit, the documentation, `docs/installation.md` with update and rollback
  (REL-09), the open-source files (REL-11).
- **Publish,** after the user's yes: `gh workflow run release.yml -f tag=vX.Y.Z`. The workflow checks tag against
  version, runs the gates on native runners, builds and pushes the multi-arch image, creates the `.tar` archives,
  `SHA256SUMS`, the SBOM and the attestations, and writes the release from the changelog entry (REL-07).
- **Afterward:** check the release page, the image tags and the package's visibility; report version, link, content
  and any gap (REL-10).
- **Autonomous mode:** versions as always; nothing published; the questions about publishing wait for the closing
  milestone (AUT-10).

The readiness check, the release notes, verifying, and what to do when something goes wrong:
[guide-publishing.md](references/guide-publishing.md).

## 7. Standards updates and what is new

```bash
scripts/update_standards check                     # session start, extension cycle (REL-13)
scripts/update_standards apply --version X.Y.Z --dry-run
scripts/update_standards apply --version X.Y.Z      # after the user's yes (REL-12)
scripts/update_standards decline X.Y.Z              # after the user's no
```

- **Check:** offline or `update_check = false` → one short note, nothing else; a private template answers only with
  `GH_TOKEN`. A newer version → the summary of its changes and "Load the update? yes/no"; the user decides.
- **Apply:** replaces the skills, the pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md`
  and the chat package; pruned blocks and unused tools stay away; project code is never touched. Afterward
  `scripts/gates fast`, and a commit of its own.
- **What is new:** the agent tells the user once, in plain words and in the working language, what the new version
  brings for this project, from the changelog the command prints; the steps under `### Code changes` (also in a
  PATCH or MINOR, security fixes first) become a step of their own, a MAJOR version's migration notes a milestone of
  their own in the plan.
- **Decline:** holds until a newer version is out; then the next one is offered, also when it was declined.

The conversation, the dry run, the report, links, new `AGENTS.md` blocks and the migration milestone:
[guide-standards.md](references/guide-standards.md).

## 8. The toolchain in the release

Every release `vX.Y.Z` carries the toolchain of its state as six attachments: one archive per architecture with what
the build takes, the source packages, the SBOMs, the list of every file and `SHA256SUMS` (REL-01, REL-03, REL-04).
`scripts/update_toolchain release vX.Y.Z` bundles them and, with `--confirm` and the user's yes, attaches them to the
draft the release workflow made; a published release is never changed. A project on GitHub that does not publish
keeps its files outside the small zone in a `toolchain-<date>` of its own (`upload`, SET-07). Updating Python, the
tools, the browser or the Debian snapshot is in `aquarium-stack`; a file for the image in `aquarium-container`.

Old releases stay. When a new `toolchain-<date>` was uploaded, or the user wants space back, the agent lists the
releases with their attachments, size and the program versions that need them, and asks: keep all, or delete up to
which version? It names the versions that would no longer be
buildable, deletes only after an explicit yes, and records the choice (REL-05). In autonomous mode everything is kept
and the question waits for the closing milestone. Archived files in Git are never deleted.

## 9. Updating and rolling back a deployment

Published images are tagged `X.Y.Z`, `X.Y`, `X` and `latest` (a pre-release only with its own tag); without publishing
the image is `localhost/<program>:X.Y.Z` from the version's `.tar` (CTR-14). The deployment files name a fixed `X.Y.Z`
or `X`, never `latest` (CTR-12). An update is: the new image (pulled, or `docker load` of the `.tar`), restart; the program backs up
and migrates by itself (DAT-04). If a migration fails, the databases are put back and the program serves a page that
names both versions: put the previous image back, nothing to restore. Back after a successful update: the previous
image with `restore` of the backup the update made, then start it (REL-09, `docs/installation.md`). Down-migrations do
not exist.

## 10. Commands

| Command | Does |
| --- | --- |
| `git describe --tags --abbrev=0 --match 'v[0-9]*'` | the last version tag |
| `git log --no-merges --format='%h %s' vX.Y.Z..HEAD` | the commits that decide the next number |
| `scripts/dev git-cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md` | writes the version's entry above the older ones |
| `git tag -a vX.Y.Z -m "M<n>: <title>"` | the version's tag; pushed with GitHub, publishes nothing |
| `docker save -o dist/<program>-X.Y.Z-<arch>.tar localhost/<program>:X.Y.Z` | the archive of a version in a project that does not publish (CTR-14) |
| `scripts/dev python3 scripts/api_stability.py` | the API against the last version from `1.0.0` on (block `external-access`) |
| `scripts/gates verify`, `scripts/gates mutation` | every milestone end; mutation on the changed files when the test package has it |
| `scripts/gates full` | before a version is published, and in the closing milestone |
| `gh workflow run release.yml -f tag=vX.Y.Z`, `gh run watch <id>` | publishes a version (project that publishes, with the user's yes) |
| `gh release view vX.Y.Z` | the published release |
| `scripts/update_standards check / apply / decline` | the standards update (§7) |

## 11. Rules of this area

| Rule | In one sentence |
| --- | --- |
| REL-01 | Every release carries its toolchain: only files without a dependable source, as delivered, never changed |
| REL-02 | Packages through the package managers and lock files; Dependabot; `update_toolchain` for the rest |
| REL-03 | Every file from its source or an archive; the size zones of archived files; self-provided packages |
| REL-04 | Mirrors of the base image and uv; the Debian sources of the handed-out images and SBOMs in the release |
| REL-05 | Old releases stay; deleting up to a version only after the keep/delete question and a yes |
| REL-06 | CI on every push, native runners for every chosen architecture |
| REL-07 | Publishing only in a project that publishes, after the user's yes; the release workflow started for a tag |
| REL-08 | A version at every milestone end by SemVer from the commits; 0.0.0 → 0.x → the scope's version; the user decides only about publishing |
| REL-09 | Image tags; update and rollback of a deployment, documented per target |
| REL-10 | The GitHub pitfalls: irreversible publishing, limits, visibility, plan gaps |
| REL-11 | The open-source files: always, with GitHub, when publishing |
| REL-12 | Standards updates go version by version, none skipped, and replace only template-owned files; migrations as a milestone |
| REL-13 | The update check at session start and extension cycle; a decline holds until a newer version is out |

All in [rules-release.md](references/rules-release.md). Close by: GIT-02, GIT-05, GIT-07, GIT-08, GIT-09, GIT-10,
AUT-10 (in `aquarium-workflow`); PLN-05, PLN-19 (in `aquarium-planning`); CTR-12, CTR-14 (in `aquarium-container`);
DAT-04 (in `aquarium-data`); DOC-06, DOC-08 (in `aquarium-documentation`); QUA-14 (in `aquarium-testing`); UI-18,
CLI-08 (in `aquarium-backend`); FIN-10 (in `aquarium-closing`).

## 12. Traps

| Habit from elsewhere | Here |
| --- | --- |
| "versions only when we release" | every milestone ends with a version, in every project |
| "the user does not publish, so ask whether they want a version" | the version is set without asking; only publishing is the user's choice |
| `1.0.0` in `pyproject.toml` from the first day | `0.0.0` after the setup step; `1.0.0` at the closing milestone of a usable program |
| "a tag is a release", a workflow on every pushed tag | a tag marks a version; publishing starts the workflow for a tag, with a yes |
| asking a local project "release or beta?" | not asked: a project that does not publish has no releases |
| `version = "v1.2.0"`, an image tag `v1.2.0`, a heading `## v1.2.0` | the `v` only in the Git tag and the release |
| `1.0.0-beta1` or `1.0.0b1` as the tag | `v1.0.0-beta.1` as the tag, `1.0.0b1` in `pyproject.toml` |
| a version picked by feel, or by the date | the commits decide the part; it is never lowered |
| "only a small break, so a MINOR" | a breaking change is MAJOR (in 0.x MINOR), however small |
| an alias for a renamed command or option | no aliases (CLI-08): a rename is breaking |
| a milestone branch in a project without GitHub | `main` directly; the tag marks the milestone (GIT-02) |
| building and uploading the release from the developer machine | only the release workflow (REL-07) |
| a changelog block rewritten after its tag | published and tagged blocks stay; a correction goes into the next version |
| a down-migration for the rollback | the previous image and the backup the update made (REL-09) |
| `latest` in a deployment file | a fixed `X.Y.Z` or `X` |
| copying a newer template over the project, or a `git merge` of the template | `scripts/update_standards apply`: only template-owned files |

## 13. Never

- A milestone closed without its version, or a version number lower than the commits require.
- A question about releases or pre-releases in a project that does not publish.
- A push, a published version, a registry upload or a deletion of a release without the user's permission.
- A published version without green gates at the level agreed for a release (QUA-14), or built outside the release
  workflow.
- A tagged version, an image or a changelog block changed afterward; a pushed tag moved or reused.
- A breaking change without its migration steps in the changelog; a version that asks users to convert data by hand;
  a down-migration.
- A breaking change of the API inside `/api/v1/` with the block `external-access`.
- A standards update applied without the user's yes, or project code changed by it; a declined version offered again before a newer one is out; a version skipped.
- A release or its attachments deleted without the keep/delete question and an explicit yes.

## 14. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-versions.md](references/guide-versions.md) | a milestone ends; choosing the number; the way through 0.x; the version step and its tag |
| [references/guide-compatibility.md](references/guide-compatibility.md) | a change to something users rely on; deciding whether a change is breaking; finding what changed since the last version |
| [references/guide-changelog.md](references/guide-changelog.md) | the changelog entry, the migration section, the other language parts, highlights |
| [references/guide-publishing.md](references/guide-publishing.md) | a project that publishes: the question at the milestone end, the readiness check, publishing, verifying, a failed release |
| [references/guide-standards.md](references/guide-standards.md) | the update check, applying or declining a newer Aquarium version, telling the user what is new, a migration milestone |
| [references/rules-release.md](references/rules-release.md) | the binding rules of versions, publishing, the toolchain of releases and standards updates (REL) |
