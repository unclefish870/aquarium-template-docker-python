# Publishing a version

Only for a project that publishes: `permissions` says so in planning (PLN-05), which needs GitHub. A project that
stays local or private skips this file entirely: it has versions ([guide-versions.md](guide-versions.md)) and nothing
else; nobody asks it about releases or pre-releases.

The binding rules are REL-07, REL-09, REL-10 and REL-11 ([rules-release.md](rules-release.md)), GIT-10 (permission,
`aquarium-workflow`), CTR-14 (delivery, `aquarium-container`) and QUA-14 (gates, `aquarium-testing`).

## 1. The question at the milestone end

After the functional check and before the version step (the answer can change the number), the agent asks, all
options as equals and none marked:

> M4 is checked. The commits since `v1.3.2` call for **1.4.0** (new function: export to CSV).
> - Publish it as the release `1.4.0`: users get it as the newest version, also through `latest`.
> - Publish it as the pre-release `1.4.0-<stage>.1`: only for those who ask for exactly this version. Stage: alpha
>   (functions may still change), beta (all functions there, being tried) or rc (only fixes until the release).
> - Not now: `1.4.0` gets its tag and can be published later.

- **Raising further** only when it matters, for example after a large redesign without a formal break: "The commits
  call for 1.4.0; you may make it 2.0.0 to signal the size of the change." A lower number is never offered.
- **After a pre-release** the next milestone asks again: the next pre-release of the same stage, a later stage, or the
  release.
- **Autonomous mode:** the version is set as always, nothing is published, and the question waits for the closing
  milestone (AUT-10).
- The answer goes into `records/decisions.md`.

## 2. The readiness check

Before publishing, the agent runs every item and records PASS, WARN or FAIL with one line of evidence each. A FAIL
stops the publication; a WARN is named to the user.

| Check | How | FAIL when |
| --- | --- | --- |
| The tag | `git rev-parse vX.Y.Z`; the version in `pyproject.toml` at that commit | missing, or not equal (normalized for a pre-release) |
| Gates | `scripts/gates full` (tell the user that it takes long), and `scripts/gates mutation` when the test package has it (QUA-14), green on the tagged commit | either red or not run on it |
| CI | with the GitHub CI: `gh run list --branch main --limit 5`; without it: `scripts/gates full` on the tagged commit | the run of the tagged commit is not green |
| Architectures | the chosen architectures checked natively by the CI (REL-06) | one not checked and not named |
| Review | all passes of `aquarium-review` (its guide-passes §2) over the changes since the last published version, the closing milestone's review when it covers them | a blocking finding open, or no review of these changes |
| Breaking changes | [guide-compatibility.md](guide-compatibility.md) §3 against the last published version | a break without its migration row |
| API (block `external-access`) | `scripts/dev python3 scripts/api_stability.py` (also in `fast`, `verify` and `full`) | a breaking change inside `/api/v1/` |
| MCP (block `external-access`) | review client setups and tool tables in `docs/mcp.md` (MCP-06) | a client setup or tool list is outdated |
| Changelog | the version's entry by [guide-changelog.md](guide-changelog.md) §2 to §6, with highlights (§4) when the version brings something users should hear about | missing or incomplete |
| Documentation | generated references current (fast gate); `docs/installation.md` has update and rollback for every deployment target (REL-09); new functions in `docs/user-guide.md` | an item missing |
| Licenses | `scripts/licenses audit` (in `verify` and `full`) | a class not allowed or a decision missing |
| Open-source files | REL-11: `LICENSE`, `CHANGELOG.md`, `THIRD_PARTY_NOTICES.md`, `SECURITY.md`, `.github/workflows/release.yml`; on GitHub `.github/dependabot.yml`; with the GitHub CI `.github/workflows/ci.yml` | one missing |
| Toolchain | every `release` named in `config/build/targets.toml` exists with its files | a file only local that the build needs |
| Permission | `permissions` allows publishing, and the user said yes to this version (GIT-10) | no yes |

Report the verdict first, **GO**, **GO with notes** or **NO-GO**, then the table, then every FAIL with its fix (file,
command or decision). Short: one line per row.

## 3. Publishing

```bash
gh workflow run release.yml -f tag=vX.Y.Z                  # publish (or add -f dry_run=true to check without publishing)
gh run list --workflow release.yml --limit 1      # its id
gh run watch <id>
```

The workflow checks the tag against the version, runs the gates on native runners unless the CI already ran green
for the tag, builds and pushes the multi-arch image to `ghcr.io`, creates the `.tar` archives, `SHA256SUMS`, the SBOM
and the attestations, and creates the release with the notes from the version's changelog entry, a pre-release as a
GitHub pre-release (REL-07). The agent waits for its end and reads a failure in full, not only its last lines.

A dry run (`-f dry_run=true`) builds the images and archives for every chosen architecture without publishing; in a
private repository that costs runner minutes, and the gates on top when the tag's CI was not green. The agent offers it
only when the user wants to see the build before publishing, with its cost, and the user decides.

**On a runner of your own.** A project that wants its images built on its own machine, for example a private program
whose image the server pulls from `ghcr.io`, registers a self-hosted runner for the repository and names it in a
repository variable per architecture (REL-07):

```bash
gh variable set RELEASE_RUNNER_X86_64 --body release-x64                          # one label
gh variable set RELEASE_RUNNER_AARCH64 --body '["self-hosted", "linux", "arm64"]'  # or a JSON list of labels
gh variable delete RELEASE_RUNNER_X86_64                                         # back to GitHub-hosted
```

The gates and the build then run there; validating the tag and publishing stay on GitHub-hosted runners, so the tag
check, the separate job with the write permissions and the draft that waits for the user's yes do not change. Setting
a variable is a change to the repository's settings: the agent proposes it and runs it only after the user's yes
(GIT-10). The runner needs:

- Linux on the architecture it builds, with Docker Engine and buildx, Git, Bash and `gh` or `curl`, and at least
  12 GiB free on `/`; the workflow checks the space and never deletes anything on it;
- registration for this repository only, ideally ephemeral (a fresh runner for every job), on a machine that holds
  nothing else worth protecting: the job runs the project's code and holds a token that may push its images;
- in a public repository, never a label the CI uses as well: the release starts only by hand, the CI on pull requests.

## 4. The release notes

The release page is written from the changelog, nothing by hand on GitHub:

- the head: the description from `[tool.app.repository]` in `pyproject.toml` (DOC-08);
- the version's entry, in the documentation languages, English first;
- for a pre-release, a line that it is one and what may still change;
- in a private repository, a line that the attestations are missing (REL-10).

A release page is not edited after publishing; a correction goes into the next version.

**A fuller page, on offer.** Before the first release, the agent asks the user once whether the page should also name
the author and the pull request of every change (`… by @name in #42`, the short hash for a commit without one), welcome
new contributors and link the full comparison with the previous version (REL-08). It offers this as one choice among
equals and recommends neither; the answer goes into the plan. Wanted, it comes from git-cliff's GitHub integration:
`[remote.github]` in `cliff.toml` with the repository, the commit's GitHub user and pull request in the template of the
changes. git-cliff reads GitHub in the version step, which runs in the dev container, and needs a token in
`GITHUB_TOKEN` to do so; the dev container keeps the user's tokens out (SEC-06), so the agent explains this and agrees
with the user how the token reaches that one command, before setting anything up. The entry is checked with `scripts/dev
git-cliff --unreleased --tag vX.Y.Z` before the version step. Not wanted, `cliff.toml` stays as it ships. A project
without GitHub or that does not publish is never asked (REL-11). The page carries no emojis either way.

## 5. Verifying

```bash
gh release view vX.Y.Z                                              # notes, assets, pre-release flag
docker buildx imagetools inspect ghcr.io/<owner>/<program>:X.Y.Z    # every chosen architecture
gh attestation verify <file>.tar --repo <owner>/<program>           # public repositories only (REL-10)
```

- The image tags: `X.Y.Z`, `X.Y`, `X` and `latest` for a release; only `X.Y.Z-<stage>.N` for a pre-release.
- The assets: a `.tar` per architecture, `SHA256SUMS`, the SBOM.
- The package's visibility in `ghcr.io` is what the user wants; a public repository does not make it public. The
  first publication asks the user (GIT-10).
- **Report:** version, link to the release, what is in it (highlights, breaking changes), what was checked, every
  gap (an architecture not checked, attestations missing in a private repository, a plan limit).

## 6. When something goes wrong

| What happened | What to do |
| --- | --- |
| The workflow stopped before anything was published (tag and version differ, a gate red) | report it; the version stays unpublished; fix it in the next milestone and publish that version |
| Something was published (an image, a release) and is wrong | the version is spent: never move the tag, never overwrite the image; fix and publish the next PATCH; the user decides whether the wrong release is marked or deleted |
| The upload of assets broke off | continue it into the same release; do not delete and start over (REL-10) |
| A deployment fails after the update | REL-09: put the previous image back; after a successful migration also `restore` the backup the update made (`docs/installation.md`) |
| A security fix is urgent | a short milestone with only the fix, its gates and its version, then publish it; the waiting time of a package is skipped only by its one-time switch (`aquarium-stack`) |

## 7. After publishing

- REL-01: the toolchain attached to the draft with `scripts/update_toolchain release vX.Y.Z --confirm`, every
  attachment checked, before the draft is published.
- The milestone report names the published version and its link; the next commit's "Current state" does too.
