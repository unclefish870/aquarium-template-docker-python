# Releases of Aquarium

How a version of Aquarium is prepared, checked and published. Every release needs the owner's confirmation before
its tag and before it is published ([MAINTAINING.md](../MAINTAINING.md#what-an-agent-may-do-for-a-maintainer)).

**These rules know no exception.** They hold for every release and every release candidate, always and in full, and
they stand only here: no note, plan or agreement elsewhere changes one. Whoever wants another rule changes it here
first, with an issue and a pull request of its own. What a script can check, it refuses.

## The two kinds of releases

There are two kinds, a release and a release candidate, and nothing else: no alpha, no beta, no release for the
toolchain, no release with single files. A candidate is a complete release. Only this differs:

| | Release | Release candidate |
| --- | --- | --- |
| version, tag, title | `X.Y.Z`, `vX.Y.Z`, "Aquarium vX.Y.Z" | `X.Y.Z-rc.N`, `vX.Y.Z-rc.N`, "Aquarium vX.Y.Z-rc.N", always with the dot |
| when | the owner asks for one | an archived file changed since the last release (below), or the owner asks for one |
| CI of its pull request | the long run: `full` and the whole mutation suite | the short check, never the long run |
| package check before it | yes | no, it belongs to the release |
| mark on GitHub | latest | pre-release, never latest; a project gets it only when it asks for one (`--include-prerelease`) |

Everything else is the same for both: the branch, the changelog entry, [the page](#the-page-of-a-release), all six
attachments, the checks, the draft and [the way it goes online](#4-publishing).

**When a release candidate has to come first.** An archived file is one the build takes from Aquarium's own releases
(`from = "release"` in `config/build/targets.toml`): sqlite-multiwriter, the browser of the tests, a package Aquarium
provides itself. When one of them changed since the last release, a candidate that holds it is published before the
release. `python3 scripts/standards_release.py level` says so and names the files, and `check` refuses the release until
a candidate held them. For `publish` only a candidate that is online counts, never a tag alone.

**A published release is final.** GitHub locks it: it takes no further file, its tag stays on its commit, and the name
of the tag is used up for good, even when the release is deleted. So everything is checked while it is a draft. A
mistake found later is fixed in the next candidate or the next patch.

## Rhythm

- A security report or advisory is assessed within 7 days. Its fix waits for nothing else and comes with the next
  release, with its code steps ([SECURITY.md](../SECURITY.md)): a patch, or the level that the other changes on `main`
  ask for ([the version](#the-version)).
- Packages (Python, npm, the Debian snapshot, the tools) change only in the package check before a release
  ([below](#2-the-package-check)) or as a security fix. There is no package round of its own: whoever wants one starts
  a release.
- Projects made from the template with GitHub get their package updates weekly from Dependabot as well (5 days of
  waiting time, security fixes at once).

## The version

**No version is ever skipped.** The next version is the last release raised by one level: after 1.3.0 comes 1.3.1,
1.4.0 or 2.0.0, and nothing else. The candidates of a version count from `rc.1` without a gap. A candidate is no
release: after 1.3.0 and 1.4.0-rc.1, the next release is still one of these three.

SemVer, as for every project (REL-08). The level follows from the changes since the last release, by this table; the
highest level found wins:

| Level | When the changes hold one of these |
| --- | --- |
| **major** (`X.0.0`) | a code migration in existing projects (`### Migration` in the changelog entry), for example the move from Bootstrap 5.3 to Bootstrap 6 once Bootstrap 6, BootstrapVueNext and Tabler all carry it; a breaking change of the HTTP API; a removed or renamed command of the Aquarium CLI (its verb or its object), setting or building block; a commit marked breaking (`!` or `BREAKING CHANGE:`) |
| **minor** (`X.Y.0`) | a new rule ID, building block, option, setting, command or endpoint; any `feat` commit |
| **patch** (`X.Y.Z`) | nothing of the above: fixes, clarifications, documents and package updates, security fixes included |

`python3 scripts/standards_release.py level` reads the changes since the last release tag, proposes the level and names
every reason. It takes the breaking changes of the API from `scripts/api_exceptions.toml`: the gates let no other one
pass (`scripts/api_stability.py`), so it speaks for commits whose gates are green. A removed option raises the level
only through its commit: whoever takes one away that scripts of the users may call marks the commit breaking.

`python3 scripts/standards_release.py check --version X.Y.Z` refuses a version that skips one and a version lower than
the proposal. The owner may choose a higher level, never a lower one. When a number rises, the numbers behind it go
back to 0 (after 1.2.4, new rules make 1.3.0).

## The page of a release

`python3 scripts/standards_release.py notes` writes the page of every release and every candidate, always in the same
form; nobody writes or changes one by hand. `check`, `notes` and `publish` refuse a page that breaks it
(`scripts/maintain/check_release_notes.py`), and `publish` writes it once more and refuses a draft whose page differs:

- **The parts,** each once and in this order: the banner, the kind, "Highlights", "What's Changed", "New Contributors"
  (only when there are some), the links to the full changelog and to all versions, "Updating an existing project",
  "Attachments", "Verify", "Release checks".
- **The headings** under "What's Changed", in this order, each only when it has something: Security, Migration, Code
  changes from the changelog entry; then the commits since the last release by their type: Added, Fixed, Performance,
  Changed, Documentation, Build and CI, Tests, Maintenance, Other. There is no other heading and no other name.
- **Nothing tells what Aquarium is.** The page begins with what is new; the README explains Aquarium.
- **A candidate lists everything since the last release,** never only what came since the candidate before it.
- **Every change** names `by @<account>` and its pull request `[#<n>]`.
- **The highlights** of a patch are at most two sentences without a picture; a minor release has at most two pictures, a
  major one three.

## The CI of the template

The template runs the same `ci.yml` as a project (REL-06), and the plan job knows the template by
`.github/workflows/standards-release.yml`, which the setup step removes. Here it runs three stages
([MAINTAINING.md](../MAINTAINING.md#a-piece-of-work-from-its-issue-to-its-merge)), each in parts side by side, within
the 20 jobs GitHub runs at once on a free account. Every pull request runs the short `check`, aiming at 5 minutes, at
most 10: on both architectures, in four parts each (`static`, the fast gates without their tests and Vitest; `unit-1/3`
to `unit-3/3`, the unit, contract and structural tests, every third test by name, `pytest --slice K/N`), with the test
package `light`, without integration tests and mutation testing. A push to `main`, after a merge, runs `check` on both
architectures over everything but the program without each of its blocks and without German, the stress tests (`deep`)
included, in ten parts each (`static`; `unit-1/2` and `unit-2/2`; `int-1/3` to `int-3/3`, the integration tests;
`heavy`, the browser tests and the tests with a program of their own; `serial`; `image-app` and `image-gateways`),
aiming at 15 minutes, at most 30; it blocks no pull request. Other pushes run nothing; the summary of such a push is
named `CI status (not run)`, so it never counts as the required `CI status`, and a push has a concurrency group of its
own, so it never cancels the run of its pull request; only a newer run of the same event replaces a canceled one.
Removing the template's own parts (`scripts/prune.py --template-only`, part of the setup step) gives a project one group
for both. The pull request of a release branch `release-X.Y.Z` of the repository itself runs `full` on both
architectures and `scripts/gates mutation --all` in 18 parallel shards, checked against the combined 80%, aiming at 45
minutes, at most 60; `full` started by hand does the same. The pull request of a candidate, `release-X.Y.Z-rc.N`, runs
the short check like every other one. `standards-release.yml` creates a release only for the squashed commit of a
release branch that held the newest `main`, whose head ran its suite green and whose run on `main` is green too.

| | The Aquarium template's own repository | A project made from the template |
| --- | --- | --- |
| when its CI runs | the short `check` on every pull request (at most 10 minutes); `check` over everything after a merge to `main` (at most 30); `full` with the whole mutation suite on the pull request of a release (at most 60), never on that of a candidate; always both architectures | on every push, pull request and version tag, when the user chose the GitHub CI |
| `check` | on a pull request four parts on each architecture: `static` and three slices of the unit tests; after a merge ten parts, without the pruned program | three parts; a project has no tests of the pruned program |
| after a merge to `main` | `check` over everything | `verify`; `full` on version tags |
| test package | `light` on a pull request, `complete` after a merge and on the pull request of a release | the user's choice in `config/build/gates.toml` |
| Aquarium Core's tests | all of them, every run | only when the project changed Aquarium Core |
| mutation testing | every file (`--all`), 18 parallel shards, within 60 minutes | only the changed files, minutes, with the packages `heavy` and `complete`; never `--all` |
| release | `standards-release.yml`; `release.yml` never publishes there | `release.yml`, without mutation testing, without the gates when the tag's CI ran green |

## How a fix reaches a project

`scripts/update_standards apply` replaces only the skills, the pointer files, the template-owned blocks of `AGENTS.md`
and the chat package, never code. Every release that fixes or changes the code of Aquarium Core, a patch or a minor one
too, therefore lists the steps for existing projects under `### Code changes` in its changelog entry: per step the
files, the change and how to check it, security fixes marked and first. Each step starts with whom it concerns, `1.
[all] …` or the variants by name, `2. [Reef] …`, `3. [Cove, Atoll] …`: an update shows a project only its own. One step
has the project bring in all files with `scripts/update_standards code`, which merges the difference between two
versions with Git; a project from before 1.5.0 first takes `scripts/update_standards`, `scripts/update_standards.py` and
`scripts/prune.py` from the new version. What Git cannot know gets a step of its own: files the project has to write
anew, names its own code uses, settings. `standards_release.py check` refuses a step without its brackets. A major
release adds `### Migration` and becomes a milestone of its own in a project. A project's agent notices the new version
at the start of a session, proposes it (security first) and carries out the code steps as a step of its own.

## 1. The scope

A release starts when the owner asks for one. Before anything else, the agent shows what it would hold and what is
still open:

1. `python3 scripts/maintain/release_scope.py` prints the pull requests merged on `main` since the last release tag, by
   their type, whether the code of Aquarium Core changed, and every open issue with its labels. On the newest `main`,
   `python3 scripts/standards_release.py level` proposes the level of the release ([the version](#the-version)) and
   says whether [a candidate has to come first](#the-two-kinds-of-releases). The agent shows both whole.
2. The agent asks which open issues are done before the release; the others stay open.
3. The release gets one issue of its own with the label `release`. It lists the scope: the chosen issues, the issue of
   the package check and the release branch. The release is planned there, never in a milestone on GitHub, and the pull
   request of the release branch closes it.
4. Then the chosen issues are done and merged, each through its own branch and pull request; issues that belong together
   share one ([MAINTAINING.md](../MAINTAINING.md#what-an-agent-may-do-for-a-maintainer)).

## 2. The package check

Before every release, after the scope and the issues chosen there, comes the package check: a labeled issue, a branch
and a pull request of its own. A candidate has none: it tries what is on `main`. The package check holds at least:

1. **What is newer.** Python (`uv tree --outdated --all-groups`, direct and transitive), npm (`npm outdated`),
   the toolchain in `config/build/targets.toml` (the Python patch release by QUA-01, Node, the tools, the browser to
   Playwright, the Debian snapshot) and the images. 5 days of waiting time, security fixes at once. Every update is
   routine or larger ([packages.md](packages.md#routine-and-larger-updates)):
   - **Routine updates** are done in this branch and tested, one step per package or group that belongs together. An
     obstacle in Aquarium's own tools (a script, a test, a setting) is fixed, not taken as a reason to wait.
   - **Every larger update** gets its own labeled issue at once, with what it needs and why. The agent lists these
     issues and asks the owner which are done before the release. Those are added to the issue of the release and
     come like its chosen issues ([the scope](#1-the-scope)), before the release branch; the others stay open.

   What stays behind is named with its reason in the pull request. **Never hold a package back quietly:** every finding
   and every package decision that is not completely clear-cut (especially any core, self-provided, or major update) is
   discussed with the maintainer immediately, and anything deferred past the release gets its own labeled issue at once
   so nothing is ever forgotten. A mirrored image (the base image, uv, PostgreSQL) needs a push to the registry, and
   with it the owner's confirmation.
2. **Every open Dependabot alert** of the repository (Security → Dependabot): read, fix, and after the merge check
   that GitHub closed it; otherwise close it with a link to the pull request.
3. Then `scripts/update_toolchain update`, `scripts/update_toolchain check-released`, `scripts/licenses generate`,
   and the checks of every branch: `scripts/gates fast`, before the commit `scripts/gates check` and `scripts/gates full
   --part checks` with the audits of the packages and licenses, which neither the CI of this pull request nor the one
   after its merge runs. The full gates and mutation testing run in the CI of the release pull request.
   **New archived files (mandatory):** the CI never downloads a `from = "release"` file from its original source.
   `scripts/update_toolchain check-released` checks that it can load each of them, for all architectures: from a
   published release or candidate, or from the staged files. When it exits 1 (after a new browser of Playwright, a new
   `sqlite-multiwriter` or a new package of our own), the files are staged **before the pull request is pushed**: show
   `scripts/update_toolchain stage`, get the owner's confirmation, and run `scripts/update_toolchain stage --confirm`.
   It puts each file into Git as a commit of its own under `refs/toolchain/<SHA-256>`, where no branch and no tag leads
   and no clone loads it. Then `check-released` exits 0. Staging replaces no candidate: the release still needs one
   ([when](#the-two-kinds-of-releases)).

How packages are updated is in [packages.md](packages.md). The package check is committed, pushed and merged, and its
merge run on `main` is green, before the release branch starts.

## 3. The release branch

The release itself is a commit `chore(release): prepare vX.Y.Z` on its own branch `release-X.Y.Z` with its own pull
request, never in the same commit or pull request as fixes or features, not even for a small patch. What the release
contains is on `main` before, through its own pull requests. The pull request closes the issue of the release
(`Closes #<n>`, [the scope](#1-the-scope)). A candidate goes the same way with its own version
(`chore(release): prepare vX.Y.Z-rc.N` on `release-X.Y.Z-rc.N`), and the issue of the release stays open. In all steps
below, `X.Y.Z` stands for its version too. When a check in the release branch (the gates, the end-to-end tests, the
checklist) finds a bug, it is fixed in the release branch and goes into the release pull request; then only the red
test and the stages that never ran are repeated, nothing from the start.

1. **Set the version everywhere:** `[standards].version` in `config/build/targets.toml`, `[project].version` in
   `pyproject.toml` (by PEP 440 for a candidate: `1.4.0rc1`), `metadata.version` in the `SKILL.md` of every skill in
   `.agents/skills/aquarium-*/` and of its pointer in `.claude/skills/aquarium-*/`
   (`scripts/dev python scripts/maintain/pointer_skills.py`), the version markers
   `<!-- aquarium:begin <block> vX.Y.Z -->` in `AGENTS.md` and in the `SKILL.md` of `aquarium-main`, the line "Built
   with" in `AGENTS.md`, the version line in `chat/core.md`, the version label in the
   `Dockerfile` (spelled as in `pyproject.toml`) and the examples in `.github/ISSUE_TEMPLATE/`.
2. **The rule set and what is generated from it** ([rules.md](rules.md#after-every-change-to-a-skill)): the rule index,
   the checksums, the form of the rules, the chat package; then `uv.lock` (`scripts/dev uv lock`), the documents
   (`scripts/dev python scripts/generate_docs.py`) and the license notices (`scripts/licenses generate`).
3. **The changelog:** the entry for `X.Y.Z` in `CHANGELOG.md`, with `### Code changes` whenever Aquarium Core changed
   and `### Migration` for a major release. It holds everything since the last release. The entry of a candidate becomes
   the entry of the next candidate or of the release: its heading gets the new version, and what came since is added.
4. **The checks before the release.** All that run locally have ended green before the branch is pushed for the first
   time, since its pull request starts the long run
   ([runs on GitHub](../MAINTAINING.md#what-an-agent-may-do-for-a-maintainer)):
   - `python3 scripts/standards_release.py check --version X.Y.Z`: the versions, the rules summary, `SHA256SUMS`, the
     changelog sections, [the version](#the-version) with its level, the candidate it needs and the form of
     [the page](#the-page-of-a-release). It checks against `HEAD`; before the commit, run it in a throwaway clone with a
     trial commit of the working tree;
   - `scripts/update_toolchain check-released`: the CI can load every `from = "release"` file, for all architectures
     (exit 0);
   - the client configurations in `docs/mcp.md` against their makers' documentation (MCP-06);
   - the pictures of the README, only when a change affects them (the logo, colors, fonts, a page they show):
     `python3 scripts/maintain/readme_pictures.py all`, and every picture looked at. A mistake in a picture is fixed as
     the very first item of the next branch;
   - `scripts/gates full` on both architectures and `scripts/gates mutation --all`: the CI runs them by itself on the
     pull request of the branch `release-X.Y.Z`, in about an hour; they are not run locally before, and a candidate
     does without them. The branch holds the newest `main` when it is merged, since the tag check of
     `standards-release.yml` accepts only the tree that ran green there;
   - a probe project: `python3 scripts/maintain/probe_project.py build <name> --encryption --external-db`, with a
     table of its own in the external database (model, revision, entry in the data map) and backup encryption on,
     and `scripts/gates full` in it on the host (x86-64 is enough). It shows what only a real project shows: values
     of the template left in tests, parts the setup step should have removed;
   - the update of existing projects: two more probe projects, one from the last release and one from v1.3.0, each with
     removed blocks (`--external-access no`), a module of its own and a changed file of Aquarium Core. Each is updated
     with the `scripts/update_standards apply` it has and the steps of the changelog, then one removed block is
     restored. The module and the change are still there, nothing of the update is missing, and `scripts/gates full` is
     green in both. When a step changes, the update is tried again from its start;
   - the attachments: `scripts/update_toolchain release vX.Y.Z` without `--confirm` bundles all six and uploads nothing;
   - **the proof:** `python3 scripts/maintain/release_proof.py X.Y.Z PROJECT PROJECT` with the folders of both probe
     projects. It checks that each is committed and was green with a whole `scripts/gates full` after the last change of
     the branch that is not only text, checks the attachments, and runs `standards_release.py check`, `scripts/gates
     check` and `scripts/gates full --part checks` itself; what was green there on the same files is not run again
     ([the gates](../docs/development.md#the-gates)). Without it the [lock](../MAINTAINING.md#locks) lets no release
     branch out. A new commit on the branch needs a new proof.

## 4. Publishing

The same steps for a release and for a candidate, in this order and none left out. They begin with the owner's
confirmation, after the release pull request is merged with squash and merge
(`gh pr merge <n> --squash --delete-branch`), cleaned up with `python3 scripts/maintain/after_merge.py --pr <n>`, and
its run on `main` is green:

1. **The tag.** Set `vX.Y.Z` on the squashed commit of the release pull request on `main` and push only that single tag
   (never `--tags`, never another form of name). The workflow `standards-release.yml` checks that the commit belongs to
   the release branch, holds the exact tree that its pull request's CI ran green (for a release with `Mutation scores`)
   and that the run on `main` is green, checks the versions and creates the release as a **draft** with its page.
2. **The attachments.** `scripts/update_toolchain release vX.Y.Z` shows all six; with the owner's confirmation
   `--confirm` attaches them to the draft and checks every one: the toolchain per architecture, the license sources, the
   SBOMs, the list of every file and `SHA256SUMS`.
3. **The check and the look.** On the commit of the tag, `python3 scripts/standards_release.py publish vX.Y.Z` checks
   the draft whole: version, title, mark, page, the six attachments with their checksums, every file of the toolchain,
   the CI. It changes nothing.
   Compare the page with the page of the release before, and show the owner the draft as it will stand on GitHub.
4. **Online.** Only with the owner's yes, to that draft or beforehand to the whole way of this one release:
   `python3 scripts/standards_release.py publish vX.Y.Z --confirm`. It repeats every check, puts the draft online and
   compares the result. This is the only way a release goes online, never `gh release edit` and never the web page.
5. **Afterward,** `scripts/update_toolchain stage` names the staged files the release holds now; `--confirm` removes
   them.

**A mistake in the draft** is never published and never repaired by hand on GitHub. With the owner's confirmation the
draft and its tag are deleted, the mistake is fixed in a new pull request of the same release branch, and the steps
begin again from the tag. The name of a tag is used up only once its release was online.

**Release pages are made where `gh` is signed in**, never in the dev container: a commit GitHub names no account or
pull request for stops `notes` with an error that names it.

**Never change what a tool wrote for a published text on your own**, even a sentence that looks wrong: ask the owner
before it is published. Never conclude from a decision a fact it does not state.
