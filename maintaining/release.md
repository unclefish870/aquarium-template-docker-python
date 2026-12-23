# Releases of Aquarium

How a version of Aquarium is prepared, checked and published. Every release needs the owner's confirmation before
its tag and before it is published ([MAINTAINING.md](../MAINTAINING.md#what-an-agent-may-do-for-a-maintainer)).

## Rhythm

- A security report or advisory is assessed within 7 days and comes as a patch release with its code steps
  ([SECURITY.md](../SECURITY.md)).
- Packages (Python, npm, the Debian snapshot, the tools) change only in the package check before a release
  ([below](#2-the-package-check)) or as a security fix. There is no package round of its own: whoever wants one starts
  a release.
- Projects made from the template with GitHub get their package updates weekly from Dependabot as well (5 days of
  waiting time, security fixes at once).

## The version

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
only through its commit: whoever takes one away that scripts of the users may call marks the commit breaking. `check
--version` fails when the version is lower than the proposal; a higher one is the owner's choice.

The owner may make an exception. It stands on one line of its own, of at most 72 characters, in the message of the
release commit, where `check` reads it, and again under "What and why" in the release pull request:

```text
Release-Level-Exception: <reason>
```

When a number rises, the numbers behind it go back to 0 (after 1.2.4, new rules make 1.3.0). Pre-releases order
`-alpha.N` before `-beta.N` before `-rc.N` before the release.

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
minutes, at most 60; `full` started by hand does the same. `standards-release.yml` creates a release only for the
squashed commit of a release branch that held the newest `main` and whose head ran that whole suite green.

| | The Aquarium template's own repository | A project made from the template |
| --- | --- | --- |
| when its CI runs | the short `check` on every pull request (at most 10 minutes); `check` over everything after a merge to `main` (at most 30); `full` with the whole mutation suite on the pull request of a release (at most 60); always both architectures | on every push, pull request and version tag, when the user chose the GitHub CI |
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
files, the change and how to check it, security fixes marked and first. A major release adds `### Migration` and
becomes a milestone of its own in a project. A project's agent notices the new version at the start of a session,
proposes it (security first) and carries out the code steps as a step of its own.

## 1. The scope

A release starts when the owner asks for one. Before anything else, the agent shows what it would hold and what is
still open:

1. `python3 scripts/maintain/release_scope.py` prints the pull requests merged on `main` since the last release tag, by
   their type, whether the code of Aquarium Core changed, and every open issue with its labels. On the newest `main`,
   `python3 scripts/standards_release.py level` proposes the level of the release ([the version](#the-version)). The
   agent shows both whole.
2. The agent asks which open issues are done before the release; the others stay open.
3. The release gets one issue of its own with the label `release`. It lists the scope: the chosen issues, the issue of
   the package check and the release branch. The release is planned there, never in a milestone on GitHub, and the pull
   request of the release branch closes it.
4. Then the chosen issues are done and merged, each through its own branch and pull request; issues that belong together
   share one ([MAINTAINING.md](../MAINTAINING.md#what-an-agent-may-do-for-a-maintainer)).

## 2. The package check

Before every release, after the scope and the issues chosen there, comes the package check: a labeled issue, a branch
and a pull request of its own. It holds at least:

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
   and the checks of every branch: `scripts/gates fast`, before the commit `scripts/gates check`. The full gates and
   mutation testing run in the CI of the release pull request.
   **Automatic pre-release check (mandatory):** `scripts/update_toolchain check-released` checks every
   `from = "release"` file in `config/build/targets.toml` across all architectures against the published releases and
   SemVer pre-releases (`vX.Y.Z-rc.N`). When it exits 0, all archived files are already published and no pre-release is
   needed. When it exits 1 (for example after a Playwright browser update, a `sqlite-multiwriter` update, or a new
   self-provided wheel), a SemVer pre-release is required **before pushing the pull request** (CI never downloads
   `from = "release"` files from upstream sources): show `scripts/update_toolchain prerelease v<next>-rc.1`, get the
   owner's confirmation, and publish it with `scripts/update_toolchain prerelease v<next>-rc.1 --confirm` (marked as a
   pre-release, never latest, never offered as a standards update). Then rerun `scripts/update_toolchain check-released`
   to confirm exit 0 before pushing.

How packages are updated is in [packages.md](packages.md). The package check is committed, pushed and merged, and its
merge run on `main` is green, before the release branch starts.

## 3. The release branch

The release itself is a commit `chore(release): prepare vX.Y.Z` on its own branch `release-X.Y.Z` with its own pull
request, never in the same commit or pull request as fixes or features, not even for a small patch. What the release
contains is on `main` before, through its own pull requests. The pull request closes the issue of the release
(`Closes #<n>`, [the scope](#1-the-scope)). When a check in the release branch (the gates, the end-to-end tests, the
checklist) finds a bug, it is fixed in the release branch and goes into the release pull request; then only the red
test and the stages that never ran are repeated, nothing from the start.

1. **Set the version everywhere:** `[standards].version` in `config/build/targets.toml`, `[project].version` in
   `pyproject.toml` (normalized by PEP 440 for a pre-release), `metadata.version` in the `SKILL.md` of every skill in
   `.agents/skills/aquarium-*/` and of its pointer in `.claude/skills/aquarium-*/`
   (`scripts/dev python scripts/maintain/pointer_skills.py`), the version markers
   `<!-- aquarium:begin <block> vX.Y.Z -->` in `AGENTS.md` and in the `SKILL.md` of `aquarium-main`, the line "Built
   with" in `AGENTS.md` and the version line in `chat/core.md`.
2. **The rule set and what is generated from it** ([rules.md](rules.md#after-every-change-to-a-skill)): the rule index,
   the checksums, the form of the rules, the chat package.
3. **The changelog:** the entry for `X.Y.Z` in `CHANGELOG.md`, with `### Code changes` whenever Aquarium Core changed
   and `### Migration` for a major release.
4. **The checks before the release:**
   - `python3 scripts/standards_release.py check --version X.Y.Z`: the versions, the rules summary, `SHA256SUMS`, the
     changelog sections, and that the version is no lower than its changes ask for ([the version](#the-version)). It
     checks against `HEAD`; before the commit, run it in a throwaway clone with a trial commit of the working tree and
     the message of the release commit;
   - `scripts/update_toolchain check-released`: confirms that every `from = "release"` file across all architectures is
     already present in a published release or SemVer pre-release (exit 0; if exit 1, publish a SemVer pre-release
     `vX.Y.Z-rc.N` with the owner's confirmation first);
   - the client configurations in `docs/mcp.md` against their makers' documentation (MCP-06);
   - the pictures of the README, only when a change affects them (the logo, colors, fonts, a page they show):
     `python3 scripts/maintain/readme_pictures.py all`, and every picture looked at. A mistake in a picture is fixed as
     the very first item of the next branch;
   - the "Latest" mark: a regular release is latest, a pre-release or a helper release is not;
   - `scripts/gates full` on both architectures and `scripts/gates mutation --all`: the CI runs them by itself on the
     pull request of the branch `release-X.Y.Z`, in about an hour; they are not run locally before. The branch holds
     the newest `main` when it is merged, since the tag check of `standards-release.yml` accepts only the tree that
     ran green there;
   - a probe project: `python3 scripts/maintain/probe_project.py build <name> --encryption --external-db`, with a
     table of its own in the external database (model, revision, entry in the data map) and backup encryption on,
     and `scripts/gates full` in it on the host (x86-64 is enough). It shows what only a real project shows: values
     of the template left in tests, parts the setup step should have removed.

## 4. Publishing

With the owner's confirmation, after the release pull request is merged with squash and merge
(`gh pr merge <n> --squash --delete-branch`), cleaned up with `python3 scripts/maintain/after_merge.py --pr <n>`, and
its merge CI run on `main` is green:

1. Set the SemVer tag `vX.Y.Z` on the squashed commit of the release pull request on `main` and push only that single
   tag (never `--tags`, never non-SemVer tag names). The workflow `standards-release.yml` checks that the squashed
   commit belongs to `release-X.Y.Z`, holds the exact tree tested by the pull request's green CI run (including
   `Mutation scores`), checks the versions and creates the release as a **draft** with its page (logo, two sentences,
   highlights, "What's Changed", the attachments, "Verify", "Release checks"). Published toolchain pre-releases
   (`vX.Y.Z-rc.N` created by `scripts/update_toolchain prerelease` carrying the toolchain marker) skip
   `standards-release.yml` cleanly; code pre-releases without that marker still run the full checks.
2. `scripts/update_toolchain release vX.Y.Z` shows the attachments; with the owner's confirmation `--confirm`
   attaches them to the draft and checks every one. The toolchain, the license sources and the SBOMs go bundled with
   every release.
3. Only then the owner publishes the draft as latest: `gh release edit vX.Y.Z --draft=false --latest`.

**Release notes are made where `gh` is signed in**, never in the dev container: there
`python3 scripts/standards_release.py notes --version X.Y.Z --output <file>` falls back to Git names and short hashes
without a word. Before `gh release create` and before every `gh release edit --notes-file`, every change under
"What's Changed" must name `by @<account>` and a pull request `[#<n>]`:
`python3 scripts/maintain/check_release_notes.py <file>`; after publishing, `--tag vX.Y.Z` checks the page on GitHub.
Then compare the page with the page of the previous release.

**Never change what a tool wrote for a published text on your own**, even a sentence that looks wrong: ask the owner
before it is published. Never conclude from a decision a fact it does not state.
