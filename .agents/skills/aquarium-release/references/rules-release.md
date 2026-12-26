# Release (REL)

Where the build takes its files from and how they are updated, which files a release carries as its toolchain, how the
base image and uv are mirrored, how the CI runs, how every milestone gets its version, how a version is published, and
how projects receive updates of the Aquarium rules. Load this file for the setup step, package and toolchain updates,
the end of every milestone, publishing and standards updates.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## REL-01 The toolchain in every release: only what has no dependable source, as delivered, never changed

**Rule.** The build takes packages from their registries and Python and the tools from their vendors (CTR-05). Every
release `vX.Y.Z` (REL-07) carries the complete toolchain of its state as attachments, a pre-release and a patch without
a toolchain change too: `<name>-vX.Y.Z-toolchain-x86-64.tar` and `…-arm64.tar` with the files the build takes from the
release, `…-sources.tar` with the source packages and `…-sbom.tar.zst` with the SBOMs the licenses require (REL-04),
`…-toolchain.json` listing every file (tool, version, architecture, kind, SHA-256, source, archives) and `SHA256SUMS`
of the attachments. `scripts/update_toolchain release vX.Y.Z` bundles them from the local toolchain, the unchanged
files taken from the newest published release; `fetch` loads only the archive of its architecture and checks it against
`SHA256SUMS` and every file against its entry — always from `vX.Y.Z` first (exclusively on a published release tag or
with `--release-only`), falling back to the newest published regular release for unchanged files when `vX.Y.Z` is not
published yet, and for newly updated archived files ahead of the next release to the staged files (REL-02) and to
published pre-releases, never to an upstream source URL. A project on GitHub that does not publish (REL-07) keeps the
files outside the small zone in a release `toolchain-<date>` of its own and its source packages and SBOMs in
`toolchain-<date>-sources`, both marked as not latest (`scripts/update_toolchain upload`, SET-07). The archives hold
only the files that have no dependable source. A source is dependable when it keeps every published version at a fixed
address: PyPI, the npm registry, snapshot.debian.org, nodejs.org, or a vendor's release page that publishes checksums.
An archive GitHub makes of a tag is not one: the vendor publishes no checksum for it, and GitHub does not promise the
same bytes for ever. From the start two things are archived: Playwright's browser, because its download server makes no
promise to keep old builds, and the source archive of an SQLite extension the image builds (DAT-11), as GitHub's
archive of its tag with the SHA-256 recorded at the first download; in a project also a program
or file whose source may change or vanish (REL-03).

The build never reads the source packages and SBOMs.

Packages and programs the project adds go into its lock files and `targets.toml`, and into the archives only when
they have no dependable source; a very large file comes from its source (REL-03).

Every archived file is stored exactly as the vendor delivers it, with its SHA-256 in `config/build/targets.toml`; an
archive is a plain tar of the files (the SBOMs, which are text, compressed with zstd), so every file inside stays the
vendor's byte for byte. A published release is never changed: a new toolchain comes with the next version, so that
checksums stay valid and older program versions stay buildable. An entry that names a `release` of its own is loaded
from that release. Old releases stay as REL-05 says. There is no Git LFS (GitHub templates do not support it).

**Why.** A file whose source may vanish needs an archive, or its version can no longer be built. Archiving only those
keeps the releases small, and package updates build without a release of their own. The toolchain of a version
beside its code in one release means a version builds from its own release, with a handful of attachments instead of
hundreds of files. Vendor archives keep symbolic links and permissions and can be checked against the
vendor's checksums. Immutable releases keep every past build reproducible. The full reasoning is in `docs/build.md`
(PRI-15).

**Rejected alternatives.** "Archive every package and tool": a release reaches GitHub's limit of 1000 files, every
update needs a new release before it builds, and projects would therefore update less often. "Git LFS": not available
for template repositories, and its quotas limit downloads. "Repack the archives": the vendor's checksums would no
longer apply. "Replace files in a release": every older build breaks. "A toolchain release of its own beside the
versions": two releases per version, and a toolchain whose state nobody can tell from the version. "A pre-release that
holds only the new files": it looks like a release and is none, and once published it can never be completed.

---

## REL-02 Updates: lock files, Dependabot and `update_toolchain`

**Rule.** Packages are added, updated and removed in the dev container with their package managers, never by editing a
lock file:

| Packages | Commands | Lock file |
| --- | --- | --- |
| Python | `uv add <name>==<version>` (`--dev` for the dev group), `uv lock --upgrade-package <name>`, `uv remove <name>` | `uv.lock` |
| npm | `npm install --save-exact <name>@<version>`, `npm uninstall <name>` | `frontend/package-lock.json` |

Direct dependencies are pinned exactly (`==` in `pyproject.toml`, exact versions in `package.json`), and the waiting
time applies (CTR-05). In a project on GitHub, Dependabot reports new versions of Python packages (ecosystem `uv`), npm
packages (`frontend/`) and the pinned GitHub Actions, grouped per ecosystem with a 5-day cooldown like the waiting time;
`scripts/setup apply` writes its settings to `.github/dependabot.yml` from the template in `aquarium-main`, and a
project without GitHub has none. A security fix does not wait (CTR-05): when the npm audit, pip-audit or a Dependabot
alert names an advisory for a package in a lock file, the agent updates that package at once to the smallest version
that fixes it, in a change of its own without other updates, and names the advisory in the commit message. Dependabot's
security updates are not under the cooldown either: GitHub applies it to version updates only. The base image, uv and
the database servers are not Dependabot's: their digests live in `config/build/targets.toml` and follow
`scripts/update_toolchain` and `scripts/mirror_images`; the pre-commit hooks are the dev image's own tools (`repo:
local`). Dependabot pull requests receive a read-only token and change only the lock or pinning files; with the GitHub
CI they build the dev image from those files in the CI cache without pushing an image. A Dependabot pull request is
merged only after a green `scripts/gates verify` (not on `check` alone), in the CI or, without GitHub CI, on the user's
machine on its branch, and for major updates after reviewing breaking changes.

Python, the tools, the browser and the Debian snapshot are versions in `config/build/targets.toml`. After one of them
changes (a new Playwright in `uv.lock` brings a new browser), `scripts/update_toolchain update` loads the new files,
checks them against the vendor's checksums and rewrites their entries and the source packages that go into the
release's `…-sources.tar` (REL-04). Running `scripts/update_toolchain check-released` afterward verifies whether the CI
and other machines can load every `from = "release"` file, from a published release or pre-release or from the staged
files; if an archived file changed ahead of the next release, `scripts/update_toolchain stage --confirm` (with the
owner's permission, GIT-10) stages it: into Git of the project's repository as a commit of its own under
`refs/toolchain/<SHA-256>`, where no branch and no tag leads and no clone loads it, so CI and other machines can fetch
it without touching upstream sources. The full bundle goes with the next release (`scripts/update_toolchain release
vX.Y.Z`, REL-01), and `stage` then removes what a release holds; a project on GitHub that does not publish uploads them
into a `toolchain-<date>` of its own (`scripts/update_toolchain upload`, W4, only with permission, SET-07). Every run
also checks whether the newest Python version has become possible (QUA-01). After decoupling (SET-07), the agent offers
on updates to take over newer Aquarium versions of these entries.

A file the project brings itself, such as a program behind a tool adapter (PRI-12, SEC-02) or a model file, is added
with `scripts/update_toolchain add`, one call per architecture: it loads the file from its https source, checks it
against the vendor's SHA-256 (recorded on first download when the vendor publishes none, which the agent says) and
writes its entry with the project's own tool name and the `from` that REL-03 decides. `update` leaves such entries
unchanged and keeps every entry's `from`.

**Why.** Lock files turn every update into a reviewable change that builds at once, and the waiting time and the
cooldown give others time to find a compromised release. Python and the tools change rarely and have no lock file of
their own, so `targets.toml` keeps their checksums.

**Rejected alternatives.** "A toolchain release for every package update": Dependabot's pull requests would stay red
until someone uploaded it, and projects would update less often. "Edit a lock file by hand": its checksums would no
longer come from the registry. "Update at once, without the cooldown": see CTR-05; only a security fix does.

**Applies when.** Every dependency update.

---

## REL-03 Source or archive, and the size zones of archived files

**Rule.** Every file in `config/build/targets.toml` comes either from its source (`from = "source"`) or from an archive
(`from = "release"`, or committed to Git). The packages of the lock files come from their registries (CTR-05), except
for the narrow self-provided packages below.

- **From its source** when the source is dependable (REL-01); this is the default. Only in the `fetch` stage (CTR-04),
  always with SHA-256, source and checksum in `targets.toml`; every later stage runs without network, and the container
  never downloads at runtime.
- **Archived** when the source is not dependable, also a source archive whose vendor publishes no checksum, such as
  GitHub's archive of a tag (its SHA-256 is recorded at the first download). Where an archived file lives depends on
  `permissions` (SET-07) and on its size; the zones apply per file and per architecture:

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every archived file below 50 MiB and all of them together below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the attachments of the next release (a project that does not publish: its own `toolchain-<date>`) | local Git |
| Large | above the threshold: a file of 500 MiB or more, or more than 2 GiB of archived files per architecture | the attachments, as long as the archive of the architecture stays below 2 GiB (REL-10), **or** from its source | local Git **or** from its source |
| Very large | a file of 2 GiB or more | only from its source, because GitHub release files must be smaller than 2 GiB (REL-10) | from its source; local Git only with the user's explicit consent, which rules out uploading the full history later (FIN-10) |

Only archived files beyond those of the Aquarium template count. If they exceed 2 GiB in total, the largest files count
as large first, until the rest is below 2 GiB. In the large zone the choice is the user's (a preference, PRI-09); in
autonomous mode it is fixed: from its source. "Local first" moves, at the upload, every archived file outside the small
zone to the attachments of the next release (while the project does not publish: its own `toolchain-<date>`) or, in the
large zones, to its source (FIN-10).

A file from its source loses only the archive guarantee: if the source disappears, that version can no longer be
rebuilt (images already in `ghcr.io` and the `.tar` archives remain). The same holds for the packages of the lock
files. When the agent takes a file from a source that is not dependable, it says so openly, and the choice is recorded
as an ADR. The license check is unchanged (LIC-02).

**Model files** (for example AI weights) follow the same rules: from a model hub with a fixed revision and SHA-256 they
come from their source, loaded in `fetch`, never at container start.

**Self-provided packages.** By exception, a package that would normally come from PyPI or npm may be archived with the
toolchain of the release (`from = "release"`) when a holistic review of adoption, maintainer base, currency and fit to
current versions meets one of five grounds — **age alone is never a reason**:

1. no dependable registry or official download path, or pieces gathered from unofficial places;
2. uncertain foundation (alpha or pre-stable status with minimal adoption that the program still relies on);
3. unmaintained for at least three years with no maintained replacement chosen, **and** it works with current versions
   only through the program's own glue code;
4. the package runs dubious installers of its own during installation;
5. the registry's wheel links a library in statically whose license the program cannot meet in that form, such as an
   LGPL library a user must be able to replace.

Every self-provided package requires the user's approval and a license that permits redistribution (LIC-02, REL-04). It
is archived unmodified as a finished installable artifact (a wheel or binary per architecture, or built from the
unmodified upstream source in a disposable container when no wheel exists or for ground 5, there against the shared
library of the Debian snapshot, which then goes into the group `runtime` of `[debian_packages]`) with its `LICENSE` (and
`NOTICE`, if any) beside it. Fixes go into the program's own glue code first. Where STK-08 calls for a change inside the
package, that change is the reason to provide it, without one of the five grounds: the unchanged upstream source plus
one patch file from `config/build/patches/`, built in a disposable container, with a local version label
(`1.4.2+patched.1`), a note of the change beside the license, a test that fails without it and an ADR. Its `[[file]]`
entry in `targets.toml` records the SHA-256 and `reason`, `[tool.uv.sources]` (with a comment in `pyproject.toml`)
points exclusively to the local toolchain path with no fallback to the registry, `docs/build.md` lists every
self-provided package with its fixed fields including an exit condition, and a structural test keeps `targets.toml`,
`pyproject.toml` and `docs/build.md` in agreement. Security audits (`pip-audit`, `npm audit`) still check the package by
name and version, and every package update reviews whether an exception can return to its registry.

**Why.** A dependable source already keeps every version; archiving it again costs storage and a release for every
update. A source that may vanish needs an archive, and the zones keep that archive within the limits of Git and GitHub.
For very large files, archiving every version costs storage and upload time out of proportion to the benefit for some
users, so they choose; above 2 GiB per file GitHub leaves no choice. The full reasoning, with its costs, is in
`docs/build.md` (PRI-15).

**Rejected alternatives.** "Always a release": overhead for files that have a dependable source or fit into Git.
"Always Git": breaks GitHub's limits for larger sets. "Download large files at container start": the image would no
longer be complete, and every start would depend on the source. "Git LFS": not available for template repositories
(REL-01).

**Applies when.** Setup step, adding a tool, file or model, upload, toolchain updates.

---

## REL-04 Mirrors of the base image and uv, and the Debian sources

**Rule.** `scripts/mirror_images` copies the Debian base image and the uv image by digest into the project's registry
(`ghcr.io/<owner>/…`); without GitHub, `scripts/mirror_images --save` keeps a `.tar` per image and architecture in the
local toolchain (SET-08). For
every base image and Debian snapshot the attachment `…-sources.tar` of the release (REL-01) contains the Debian source
packages of exactly the versions in the images that are handed out: the base image and the group `runtime`, not the
dev stage's groups and the compiler of `native`, which never leave the build machine; `…-sbom.tar.zst` holds an SBOM
of the base image per architecture. The program's images refer to them. The source archives of npm packages under a weak copyleft license whose files the build uses go there
too (`[npm_sources]` in `targets.toml`). This follows the usual interpretation of the license obligations and is not
legal advice.

**Why.** Distributing an image distributes every component of every layer, including the base's GPL components, which
come with source obligations. Shipping the sources ourselves is the safe way to meet them, whichever way the packages
entered the build.

**Rejected alternatives.** "Point to the Debian archive": considered sufficient only for non-commercial distribution,
and the archive does not promise to keep every version forever.

**Applies when.** Setup step, base image and snapshot updates, releases.

---

## REL-05 Old releases stay; deleting one is the user's decision

**Rule.** Old releases stay with their attachments: older versions build from them, and handed-out images need their
sources (REL-04). When the user wants to free space, or a new `toolchain-<date>` of a project that does not publish was
uploaded, the agent lists the releases with their attachments, size and the program versions that need them (a
release is needed while the `targets.toml` of a kept program version names it or takes its attachments, REL-01), and
asks: keep all, or delete up to which version? It names which program versions would then no
longer be buildable (their finished images stay available). It deletes only after an explicit yes (W1), and the choice
goes into the decision log. In autonomous mode all versions are kept and the question is asked in the closing milestone
(AUT-10). Archived files kept in Git are never deleted, because that would require rewriting history.

**Why.** Old toolchains cost storage but keep old versions reproducible. Only the user can weigh that.

**Rejected alternatives.** "Keep everything forever": storage grows without limit. "Delete automatically": an
irreversible step without consent.

**Applies when.** A new `toolchain-<date>` release, or the user's wish to free space.


---

## REL-06 CI on every push, native runners for both architectures

**Rule.** A project on GitHub uses the GitHub CI only when the user chose it (PLN-05 `ci`); without it, `scripts/setup
apply` removes `.github/workflows/ci.yml`. The CI runs `scripts/gates` (QUA-14) on every push, pull request and tag,
with native GitHub-hosted runners for each chosen architecture (x86-64 and ARM64):

- **Feature branch pushes and pull requests** run `scripts/gates check` against the merge-base with the target branch
  (the CI writes that tree into `.git/aquarium/green`); in the public profile in three jobs side by side per
  architecture (`--part unit`, `integration` and `image`, of about the same time), in the private one in one job.
  `check` started by hand on `main` itself tests everything. What runs stays decided in one place (`scripts/gates`);
  the workflow uses no path filters, because a skipped workflow reports no status and would leave a required check
  pending.
- **Pushes to `main`**, where a milestone ends, run `scripts/gates verify`; **version tags**, which a release takes
  over, run `scripts/gates full`. Both are split across parallel jobs (`checks`, `tests`, `browser`, `image`) and test
  with the package of `config/build/gates.toml`.
- **Aquarium Core's tests** run only when Aquarium Core changed (QUA-14): each job writes the tree of the last green CI
  run on `main` into `.git/aquarium/core-green` and `verify-green` when that commit is an ancestor; without one,
  `scripts/gates` compares with the setup commit.
- **Mutation testing**, when the test package has it (`heavy` and `complete`, QUA-11), runs as its own parallel job on
  one Linux runner, on the files changed against the merge-base (pull requests and branches) or the previous commit of
  `main`, never against a state before the setup commit, within 60 minutes; a project never runs `--all`, and without
  any earlier state it mutates nothing. With `light` and `standard`, the job does not run.
- **Private profile brake:** the repository variable `AQUARIUM_CI_PROFILE` (`private` or `public`) keeps private
  repositories within their free runner minutes (REL-10). When unset, private repositories default to `private` and
  public repositories to `public`. In `private`, branch pushes and pull requests run on x86-64 only; in `public`, on
  every chosen architecture. `main`, version tags and `release.yml` always run every chosen architecture.
- **One status:** the job `CI status` sums up the run for a required check. A failed job makes it red, whatever was
  canceled beside it. Pushes to branches and pull requests cancel the older run of the same branch, a push and the
  pull request of its branch in one group; such a canceled run counts as replaced only when a newer run of the same
  branch and repository started after it and before its jobs were canceled, on another commit or as the other event
  on the same one. A run canceled by hand or after its time limit is red, and so is one whose time of cancellation or
  repository GitHub does not name. Runs on `main` and tags are never canceled: a canceled one is red.

- **Steps as a script:** every step of the workflows with more than two lines is a command of `scripts/workflow.py`,
  which runs the same on a computer with the step's variables; `release.yml` takes it from its own commit, so that an
  older tag is released by the steps of the workflow that releases it, and a job that may only read runs it before it
  checks out the tag, never after (the tag's code never runs beside it where the cache of the default branch can be
  written). Only the job that publishes keeps its few lines: it runs no code of the repository (SEC-11). A failed job
  uploads its logs as the artifact `logs-*` (containers, the runner, the failed tests); a run started by hand with
  `debug` opens, in a failed job, a terminal on the runner for 15 minutes, for the one who started it and only with
  their SSH keys on GitHub. The agent reproduces a red job locally first and asks the user before a run with `debug`
  (`docs/development.md`).
- **A red job does not end a run:** when a job turns red while others still run, the agent lets the run go on to its end
  and pushes nothing meanwhile. Only the finished run shows whether something else is red too or all the rest is green;
  then the agent fixes every cause, commits, and pushes once. No job of a matrix stops the others (`fail-fast: false`).

Without GitHub CI the agent runs the same gates locally and names any architecture it could not check (REV-03).

**Why.** Native runners test what is shipped, at native speed. Splitting `verify` and `full` into parallel jobs keeps
feedback fast, leaving selection in `scripts/gates` avoids missing status checks, and the private profile protects
free-plan minutes without giving up full multi-arch coverage on `main` and releases. Leaving out an unchanged Aquarium
Core and mutating only changed files keeps a run within minutes, which is what users with free minutes can pay for.

**Rejected alternatives.** "One architecture in the CI, trust the other": architecture-specific wheels and binaries
break exactly there. "Path filters on the workflow": a skipped workflow reports no status check. "The CI for every
project on GitHub": the user pays with minutes and may prefer the local gates. "Mutation of every file on `main` or
before a release": an hour of runners for files that did not change.

**Applies when.** Repositories with GitHub CI.

---

## REL-07 Publishing a version: only when the project publishes, started for its tag

**Rule.** A version is published only when `permissions` says so (publishing yes, which needs GitHub, PLN-05), and
every time only after the user's yes or within a standing go for it (GIT-10). A project that does not publish has versions (REL-08) and no releases,
no pre-releases and no published image.

Pushing a tag publishes nothing. Publishing starts the release workflow for an existing tag `vX.Y.Z` (`gh workflow run
release.yml -f tag=vX.Y.Z`; `-f dry_run=true` runs the same checks and builds without publishing); the workflow:

1. checks out the repository with full tag history (`fetch-depth: 0`), checks that the tag equals the version in
   `pyproject.toml` at its commit (compared normalized for pre-releases, REL-08), and builds every later job from that
   checked commit, never from the tag's name again;
2. runs `scripts/gates full` (QUA-14) with the tag's test package on native runners for every chosen architecture,
   unless the CI already ran green for the tag (then it takes that run, in a dry run too); with the `external-access`
   block the full gates include `scripts/api_stability.py` against the previous stable tag; a release runs no mutation
   testing (QUA-11);
3. builds the multi-arch image, pushes it to `ghcr.io`, creates the `.tar` archives (CTR-14);
4. creates `SHA256SUMS` and the SBOM (syft);
5. creates artifact attestations, verifiable with `gh attestation verify` (public repositories; skipped in private
   repositories on Free, Pro and Team plans, REL-10);
6. in a separate publishing job with write permissions that runs no code of the repository (SEC-11), creates the release
   as a draft with notes from the version's entry in `CHANGELOG.md`, grouped by kind, each group in the order of its
   commits (git-cliff, `cliff.toml`), in the documentation languages, English first (DOC-08); whether each change also
   names its author and pull request is the user's choice, offered once (`guide-publishing.md` §4). The image tags
   `X.Y`, `X` and `latest` and GitHub's "Latest" go only to the highest stable version of their range: a fix of an older
   line moves none of the newer ones. A pre-release is a GitHub pre-release with only its own image tag, never `X.Y`,
   `X` or `latest` (REL-08);
7. then `scripts/update_toolchain release vX.Y.Z --confirm` attaches the toolchain, the sources of bundled GPL
   binaries among it (REL-01, LIC-04), and checks every attachment; the draft is published only after that and the
   user's yes. GitHub sets "Latest" when the draft is published, not when it is created.

The gates and the build run per architecture on GitHub-hosted runners, or on runners of the project's own
(self-hosted) when the repository variables `RELEASE_RUNNER_X86_64` and `RELEASE_RUNNER_AARCH64` name them: one label
or a JSON list of labels; any other value stops the release. Validating the tag and publishing always run on
GitHub-hosted runners, so the tag check, the separate job with the write permissions (SEC-11) and the draft that waits
for the user's yes stay the same whichever runner builds. A runner of the project's own is the user's choice and
machine (`guide-publishing.md` §3); the workflow never clears it as it clears a GitHub-hosted one.

**Why.** A release built only by the workflow, from a tag that matches the version, is reproducible and provable.
Separating the tag from the release lets every milestone carry its version on GitHub without publishing each one.

**Rejected alternatives.** "Releases built on a developer machine": unverifiable. "Every pushed tag is a release":
every milestone would be published, whether the user wants it or not. "Releases for every project": a program that
stays private or local has no one to deliver to.

**Applies when.** Projects that publish, at every version the user decides to publish.
---

## REL-08 A version at every milestone end, by SemVer; publishing chosen by the user

**Rule.** Every version is `MAJOR.MINOR.PATCH` (Semantic Versioning). The agent sets a version at the end of every
milestone (GIT-07), in every variant and every mode, without asking: also when the user does not care, because the
versions make the work traceable. What a number means is fixed:

| Part | Raised when | Users of the previous version |
| --- | --- | --- |
| MAJOR | a breaking change: commands, the API, settings, the data or the behavior change so that users must adapt something, or old data, settings or calls may no longer work | must act; the changelog says what to do |
| MINOR | a new function; everything that worked before works unchanged | update without changes |
| PATCH | a fix, a security fix, a small internal correction, without a new function | update without changes |

- **The part to raise** is an expert question with a rule: the agent derives it from the commits since the last
  version (`!` or `BREAKING CHANGE:` → MAJOR, in 0.x MINOR; `feat` → MINOR; only `fix`, `perf`, `refactor`, `docs`,
  `build`, `ci`, `test`, `chore` → PATCH, GIT-08) and names the commits that decide it. Only `chore(playground)`
  since the last version: no version.
- **Reset.** When a part is raised, every part to its right starts again at 0: `1.0.0` → `1.0.1` (fix) → `1.1.0` (new
  function) → `2.0.0` (breaking change).
- **The way to the first version.** The setup step writes `0.0.0`. Until the closing milestone of the scope every
  milestone gets the next 0.x version by the commits (`0.1.0`, `0.2.0`, `0.2.1` …); while MAJOR is 0, the interface is
  not stable yet and a breaking change comes with a MINOR step. The closing milestone sets the version of the scope
  (PLN-19): `1.0.0` for a usable program, the next 0.x for a trial, `1.0.0-<stage>.1` for a pre-release. `1.0.0` is
  the promise that the public interface stays stable; from then on only a MAJOR step may break it. After that, every
  milestone of an extension cycle takes the next number by the commits.
- **The `v`.** The version is `1.0.1`; the `v` is the convention for the Git tag and the release (`v1.0.1`), never part
  of `pyproject.toml`, the image tag or the changelog heading.
- **Pre-releases,** only in projects that publish: a stage and a counter after a hyphen: `1.0.0-alpha.1` (early,
  functions may still change), `1.0.0-beta.1` (all functions there, being tried), `1.0.0-rc.1` (release candidate:
  only fixes until the release). They are always older than the release itself: `1.0.0-alpha.1` < `1.0.0-alpha.2` <
  `1.0.0-beta.1` < `1.0.0-rc.1` < `1.0.0`. In `pyproject.toml` the same version is written by PEP 440 (`1.0.0a1`,
  `1.0.0b1`, `1.0.0rc1`); the tag check compares the normalized versions (REL-07). A pre-release is published as a
  GitHub pre-release, its image gets only its own tag, never `X.Y`, `X` or `latest`. Commands and settings may still
  change between pre-releases; user data is migrated all the same.

**What the user decides, only in a project that publishes** (PRI-09; a project that does not publish is asked none
of this):

| Decision | Kind | When |
| --- | --- | --- |
| the scope, and with it a pre-release as the first version and its stage (PLN-19) | preference | planning |
| whether the milestone's version is published, as a release or as a pre-release (and its stage) | preference, all options as equals | at the end of every milestone, before the version step, so that a pre-release gets its number |
| raising more than the commits require (for example a MAJOR for a large redesign) | preference | before the version step; a smaller number than the commits require is never allowed |
| whether the release page also names the author and pull request of every change, welcomes new contributors and links the full comparison (`guide-publishing.md` §4) | preference, all options as equals | once, before the first release |

In autonomous mode the agent sets the versions, publishes nothing and asks the collected questions about publishing in
the closing milestone (AUT-10).

**The changelog.** `CHANGELOG.md` gets the version's entry in its version step, generated with git-cliff from the
Conventional Commits (GIT-08), grouped by type; `chore(playground)` stays out. Every breaking change and every
migration of user data is named with what users must do; the part of each further documentation language is written
by the agent (DOC-06).

**Why.** Versions make every approved state findable, comparable and revertable by its number, whether or not anyone
else ever sees the program. Users of a published program decide about updates by the number: it must say reliably
whether they can update without thinking or must act. Whether and in which form a version goes out is the user's
choice about their own program; what the number means is a fixed rule, so that every Aquarium program can be read
the same way.

**Rejected alternatives.** "Date-based versions": they say nothing about compatibility. "Versions only when
publishing": a local program would have no fixed points in its history. "Ask the user about every version": the
number follows a rule, and a user who does not publish has nothing to decide. "The agent picks the kind of release":
whether a version is tried as a pre-release first depends on the user's users and appetite for risk. "Lowering the
part when a breaking change seems small": a breaking change is breaking for the user who hits it.

**Applies when.** Setup step (`0.0.0`), the end of every milestone, and every publication.
---

## REL-09 Updating and rolling back a deployment

**Rule.** Published images are tagged `X.Y.Z`, `X.Y`, `X` and `latest` (pre-releases only with their own tag, REL-08); the
deployment files (CTR-12) name a fixed `X.Y.Z` or `X` tag. An update is: pull the new image and restart; in a project
that does not publish, `docker load` of the version's `.tar` (CTR-14), the new tag `localhost/<program>:X.Y.Z` in the
file, and restart. Pending migrations run automatically after a backup (DAT-04). A rollback is: start the previous image and restore the backup
made before the migration, because an older program refuses a newer database (exit code 6). `docs/installation.md`
describes both for every chosen deployment target.

**Why.** Users update by changing a tag in their NAS interface. They need a documented way back that does not depend
on luck.

**Rejected alternatives.** "Down-migrations": rarely tested, and they can lose data that only the newer version
understood.

**Applies when.** Every published version; `docs/installation.md`.

---

## REL-10 GitHub pitfalls

**Rule.** The agent knows and documents these pitfalls:

- Publishing is irreversible: no tag, push or release without permission (GIT-10).
- Template repositories cannot use Git LFS (REL-01).
- Release files must be smaller than 2 GiB each, and a release holds at most 1000 files; there is no limit on the
  total size of a release.
- GitHub replaces special characters in release file names with a period (`~` in Debian versions becomes `.`); the
  local file keeps its name, and downloads use the stored one.
- A release marked as not latest still shows as "Latest" while the repository has no other release.
- Deleting a release with hundreds of files often fails with a server error; an interrupted upload is therefore
  continued in its draft (`--clobber`) instead of being deleted and started again.
- The archive of an architecture reaches GitHub's limit of 2 GiB: `bundle` stops and names it, and the largest archived
  files then come from their source (REL-03). Nothing splits an archive, and `fetch` reads one archive per
  architecture.
- Packages in `ghcr.io` have their own visibility; a public repository does not make its packages public.
- Artifact attestations are available only for public repositories on the Free, Pro and Team plans (private
  repositories require GitHub Enterprise Cloud); in private repositories the release workflow skips them and the release
  notes say so.
- Branch protection, push protection for secret scanning and private vulnerability reporting are not available for
  private repositories on the Free plan; GIT-11, SEC-12 and REL-11 apply where available, and gaps are named in the
  report.
- Runner resources and limits: public repositories get free, unlimited standard runners (4 vCPU, 16 GB RAM, 14 GB SSD
  for x86-64 and ARM64). Private repositories on the Free plan get 2 vCPU, 8 GB RAM, 14 GB SSD billed against the
  included 12 USD/month allowance (roughly 2,000 min on x86-64 or 2,400 min on ARM64); `ghcr.io` storage is currently
  free, and the Actions cache is capped at 10 GB per repository (entries unused for 7 days are evicted; the CI keeps
  one dev image per architecture and lock state). The CI runs only when the user chose it (PLN-05 `ci`); the agent
  uses the private profile (`AQUARIUM_CI_PROFILE`, REL-06) to stay within the plan and says so.
- Dependabot pull requests receive a read-only `GITHUB_TOKEN` and only Dependabot secrets (never repository Actions
  secrets), so CI jobs on Dependabot pull requests cannot push images and build the dev image into the Actions cache
  instead (REL-02).

**Why.** Each of these has cost real projects a failed release or an unintended exposure.

**Rejected alternatives.** "Discover them when they happen": some cannot be undone.

**Applies when.** Repositories on GitHub.

---

## REL-11 Mandatory open-source files

**Rule.** The files depend on what the project does:

| Files | When |
| --- | --- |
| `LICENSE` (the user's license, LIC-01), `CHANGELOG.md`, `THIRD_PARTY_NOTICES.md` | always |
| `.github/dependabot.yml` (written by the setup step, REL-02) | with GitHub |
| `.github/workflows/ci.yml` | with GitHub, when the user chose the GitHub CI (PLN-05 `ci`) |
| `.github/workflows/release.yml`, `SECURITY.md` (with private vulnerability reporting enabled where GitHub offers it, which is for public repositories) | when the project publishes |
| `.github/zizmor.yml` | while the project has a workflow (`ci.yml` or `release.yml`) |

`CONTRIBUTING.md` is optional. The setup step removes what the project's `permissions` and `ci` do not need and names
every removed file in its report.

**Why.** These files are what users, contributors and security researchers look for first; a project that stays on
one machine needs only the ones that describe it.

**Rejected alternatives.** "Add them when the project goes public": they are part of the core and tested from the
start. "Every file in every project": a local program would carry workflows that never run. "Dependabot's settings
in the template's `.github/`": the template repository itself would receive the update pull requests meant for
projects.
---

## REL-12 Standards updates

**Rule.** Every project records its Aquarium version in `[standards]` of `targets.toml`, with the template's address,
license and copyright line, which `--version` and the page "About" name (LIC-01). `scripts/update_standards apply` (with
`--version`, `--from <template checkout>`, also outside the project, or `--dry-run`) fetches newer versions read-only
from the template repository, checks the skill's `SHA256SUMS` and replaces only template-owned files: the skill, the
pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md` and the chat package. It respects pruned
blocks and unused AI tools and does not restore them; a template-owned file that is a link in the project is left alone
and named. The agent recognizes new versions (REL-13), recommends the update and asks; the user decides. **An update
goes from one version to the next, and none is ever skipped:** Aquarium guarantees only the way from the release
directly before. A project that is several releases behind takes them one after the other, each one whole, with its code
changes, green gates and commits, before the next begins; `check` offers only the next one, and `apply --version`
refuses a later one. Release candidates do not count as versions here. The update never changes code, so every version
that fixes or changes the code of Aquarium Core, a patch or a minor one too, lists the steps for existing projects under
`### Code changes` in its changelog entry, security fixes marked and first; each says in brackets whom it concerns
(`[all]`, `[Reef]`). `scripts/update_standards code` lays Aquarium's code before and after out in Git, as this project
has it, so that Git merges the difference and shows where the project changed the same lines. The agent carries them out
after the update as a step of its own, security fixes before anything else. Code changes that a major version requires
run as a milestone of their own, following the `### Migration` section. Standards versions follow SemVer: major = code
migration needed, minor = new rules, options or blocks, patch = clarifications and fixes.

**Why.** The rules and Aquarium Core improve over time; projects should benefit, a security fix within days, without
losing their own decisions or code.

**Rejected alternatives.** "Straight to the newest version": every jump would be a way of its own that nobody has tried.
"Merge the whole template": project code would be overwritten. "Never update": projects keep rules whose defects are
already fixed. "Code steps only with a major version": a security fix in Aquarium Core would wait for the next major
version.

**Applies when.** A newer Aquarium version exists.

---

## REL-13 Update check against the template on GitHub

**Rule.** At the start of every session and every extension cycle the agent checks, read-only through the public
releases of the template repository (`scripts/update_standards check`), whether a newer Aquarium version exists. If so,
it proposes it with a summary of the changes: "Load the update? yes/no". The user decides. A declined version is
recorded (`scripts/update_standards decline <version>`, stored in `declined` in `[standards]` of `targets.toml`) and not
offered again until a newer one is out. Then the next version is offered, also when it is the declined one, since the
way to the newer one leads through it (REL-12); `scripts/update_standards apply` without `--version` takes that one too.
Without network access the check is skipped with a short note; a private template repository answers only with
`GH_TOKEN` set, and the check says so and names the read-only way through `gh` signed in on the host (`gh release view
-R <repository> --json tagName`). The check can be switched off (`update_check = false` in `[standards]`).

**Why.** Users do not watch the template repository. A short check at natural starting points keeps projects current
without nagging.

**Rejected alternatives.** "Check on every message": noise. "Never check": fixes never reach existing projects.

**Applies when.** Session start and extension cycle start.
