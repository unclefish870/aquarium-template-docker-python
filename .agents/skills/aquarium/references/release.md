# Release (REL)

Where the build takes its files from and how they are updated, which files are archived in toolchain releases, how the
base image and uv are mirrored, how the CI and releases run, and how projects receive updates of the Aquarium rules.
Load this file for the setup step, package and toolchain updates, releases and standards updates.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## REL-01 Toolchain release: only what has no dependable source, as delivered, never changed

**Rule.** The build takes packages from their registries and Python and the tools from their vendors (CTR-05). A
toolchain release `toolchain-<date>` in the repository, marked as not latest, holds only the files that have no
dependable source. A source is dependable when it keeps every published version at a fixed address: PyPI, the npm
registry, snapshot.debian.org, nodejs.org, or a vendor's release page that publishes checksums. An archive GitHub
makes of a tag is not one: the vendor publishes no checksum for it, and GitHub does not promise the same bytes for
ever. In the Aquarium template two things are archived: Playwright's browser, because its download server makes no
promise to keep old builds, and the source archive of sqlite-multiwriter, from which the image builds the extension
(DAT-11), as GitHub's archive of its tag with the SHA-256 recorded at the first download; in a project also a program
or file whose source may change or vanish (REL-03).

The source packages and the SBOMs that the licenses require (REL-04) go into a separate release
`toolchain-<date>-sources`, also marked as not latest; the build never reads it.

The Aquarium template repository archives what Aquarium itself needs. Packages and programs a project adds go into its
lock files and `targets.toml`, and into its own toolchain release only when they have no dependable source; a very
large file comes from its source (REL-03).

Every archived file is stored exactly as the vendor delivers it, with its SHA-256 in `config/build/targets.toml`. A
toolchain release is never changed or overwritten: a new version always goes into a new release, so that checksums stay
valid and older program versions stay buildable. An update release holds only the files that changed; every entry in
`targets.toml` names the release that holds its file. The toolchain releases of the Aquarium template repository are
never deleted; a project deletes its own old toolchain releases only as REL-05 allows. There is no Git LFS (GitHub
templates do not support it).

**Why.** A file whose source may vanish needs an archive, or its version can no longer be built. Archiving only those
keeps the releases small and far below GitHub's limit of 1000 files per release (REL-10), and package updates build
without a release of their own. Vendor archives keep symbolic links and permissions and can be checked against the
vendor's checksums. Immutable releases keep every past build reproducible. The full reasoning is in `docs/build.md`
(PRI-15).

**Rejected alternatives.** "Archive every package and tool": a release reaches GitHub's limit of 1000 files, every
update needs a new release before it builds, and projects would therefore update less often. "Git LFS": not available
for template repositories, and its quotas limit downloads. "Repack the archives": the vendor's checksums would no
longer apply. "Replace files in a release": every older build breaks.

**Applies when.** Always.

---

## REL-02 Updates: lock files, Dependabot and `update_toolchain`

**Rule.** Packages are added, updated and removed in the dev container with their package managers, never by editing a
lock file:

| Packages | Commands | Lock file |
| --- | --- | --- |
| Python | `uv add <name>==<version>` (`--dev` for the dev group), `uv lock --upgrade-package <name>`, `uv remove <name>` | `uv.lock` |
| npm | `npm install --save-exact <name>@<version>`, `npm uninstall <name>` | `frontend/package-lock.json` |

Direct dependencies are pinned exactly (`==` in `pyproject.toml`, exact versions in `package.json`), and the waiting
time applies (CTR-05). Dependabot reports new versions of Python packages (ecosystem `uv`), npm packages and actions,
with a cooldown of 5 days like the waiting time; its pull requests change only the lock files and build as they are.

Python, the tools, the browser and the Debian snapshot are versions in `config/build/targets.toml`. After one of them
changes (a new Playwright in `uv.lock` brings a new browser), `scripts/update_toolchain update` loads the new files,
checks them against the vendor's checksums and rewrites their entries and the source packages of the sources release
(REL-04). New files without a dependable source go into a new toolchain release with `scripts/update_toolchain upload`
(W4, only with permission). Every run also checks whether the newest Python version has become possible (QUA-01). After
decoupling (SET-07), the agent offers on updates to take over newer Aquarium versions of these entries.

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
longer come from the registry. "Update at once, without the cooldown": see CTR-05.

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
| Medium | above the small zone, up to the threshold | the project's own toolchain release | local Git |
| Large | above the threshold: a file of 500 MiB or more, or more than 2 GiB of archived files per architecture | the toolchain release **or** from its source | local Git **or** from its source |
| Very large | a file of 2 GiB or more | only from its source, because GitHub release files must be smaller than 2 GiB (REL-10) | from its source; local Git only with the user's explicit consent, which rules out uploading the full history later (FIN-10) |

Only archived files beyond those of the Aquarium template count. If they exceed 2 GiB in total, the largest files count
as large first, until the rest is below 2 GiB. In the large zone the choice is the user's (a preference, PRI-09); in
autonomous mode it is fixed: from its source. "Local first" moves, at the upload, every archived file outside the small
zone to the project's own release or, in the large zones, to its source (FIN-10).

A file from its source loses only the archive guarantee: if the source disappears, that version can no longer be
rebuilt (images already in `ghcr.io` and the `.tar` archives remain). The same holds for the packages of the lock
files. When the agent takes a file from a source that is not dependable, it says so openly, and the choice is recorded
as an ADR. The license check is unchanged (LIC-02).

**Model files** (for example AI weights) follow the same rules: from a model hub with a fixed revision and SHA-256 they
come from their source, loaded in `fetch`, never at container start.

**Self-provided packages.** By exception, a package that would normally come from PyPI or npm may be archived in the
toolchain release (`from = "release"`) when a holistic review of adoption, maintainer base, currency and fit to current
versions meets one of four grounds — **age alone is never a reason**:

1. no dependable registry or official download path, or pieces gathered from unofficial places;
2. uncertain foundation (alpha or pre-stable status with minimal adoption that the program still relies on);
3. unmaintained for at least three years with no maintained replacement chosen, **and** it works with current versions
   only through our own glue code;
4. the package runs dubious installers of its own during installation.

Every self-provided package requires the owner's approval and a license that permits redistribution (LIC-02, REL-04).
It is archived unmodified as a finished installable artifact (a wheel or binary per architecture, or built from the
unmodified upstream source in a disposable container when no wheel exists) with its `LICENSE` (and `NOTICE`, if any)
beside it. Fixes stay in our own glue code, never inside the package. Its `[[file]]` entry in `targets.toml` records
the SHA-256 and `reason`, `[tool.uv.sources]` (with a comment in `pyproject.toml`) points exclusively to the local
toolchain path with no fallback to the registry, `docs/build.md` lists every self-provided package with its fixed
fields including an exit condition, and a structural test keeps `targets.toml`, `pyproject.toml` and `docs/build.md`
in agreement. An npm package is not self-provided yet; one would be archived as its unmodified tarball with the same
fields. Security audits (`pip-audit`, `npm audit`) still check the package by name and version, and every package
update reviews whether an exception can return to its registry.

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
every base image and Debian snapshot the sources release `toolchain-<date>-sources` (REL-01) contains the Debian source
packages of exactly the versions the build installs, the runtime packages included, and an SBOM; the program's images
refer to them. The source archives of npm packages under a weak copyleft license whose files the build uses go there
too (`[npm_sources]` in `targets.toml`). This follows the usual interpretation of the license obligations and is not
legal advice.

**Why.** Distributing an image distributes every component of every layer, including the base's GPL components, which
come with source obligations. Shipping the sources ourselves is the safe way to meet them, whichever way the packages
entered the build.

**Rejected alternatives.** "Point to the Debian archive": considered sufficient only for non-commercial distribution,
and the archive does not promise to keep every version forever.

**Applies when.** Setup step, base image and snapshot updates, releases.

---

## REL-05 Toolchain versions in project releases: the keep/delete question

**Rule.** Whenever a new toolchain release is uploaded (REL-02), the agent lists all toolchain releases with content,
size and the program versions that need them (a release is needed while the `targets.toml` of a kept program version
names it, REL-01), and asks: keep all, or delete up to which version? It names which program versions would then no
longer be buildable (their finished images stay available). It deletes only after an explicit yes (W1), and the choice
goes into the decision log. In autonomous mode all versions are kept and the question is asked in the closing milestone
(AUT-10). Archived files kept in Git are never deleted, because that would require rewriting history.

**Why.** Old toolchains cost storage but keep old versions reproducible. Only the user can weigh that.

**Rejected alternatives.** "Keep everything forever": storage grows without limit. "Delete automatically": an
irreversible step without consent.

**Applies when.** New toolchain releases.


---

## REL-06 CI on every push, native runners for both architectures

**Rule.** The CI runs the gates (QUA-14) on every push, with native GitHub-hosted runners for each chosen architecture
(x86-64 and ARM64 runners are available for public and private repositories; in private repositories they count
against the free minutes). Mutation testing runs in the CI on Linux. Without GitHub the agent runs the same gates
locally and names any architecture it could not check (REV-03).

**Why.** Native runners test what is shipped, at native speed.

**Rejected alternatives.** "One architecture in the CI, trust the other": architecture-specific wheels and binaries
break exactly there.

**Applies when.** Repositories with GitHub CI.

---

## REL-07 Release flow, triggered by a tag

**Rule.** A tag `vX.Y.Z` triggers the release workflow:

1. The tag must equal the version in `pyproject.toml` (compared normalised for pre-releases, REL-08).
2. All gates on native runners for every chosen architecture.
3. Build the multi-arch image, push it to `ghcr.io`, create the `.tar` archives (CTR-14).
4. Create `SHA256SUMS` and the SBOM (syft).
5. Create artifact attestations, verifiable with `gh attestation verify` (REL-10 for private repositories).
6. Create the release with notes from `CHANGELOG.md`, in the documentation languages, English first (DOC-08).
7. Attach the sources of any bundled GPL binaries (LIC-04).

Tags are created only with permission (GIT-10).

**Why.** A release built only by the workflow, from a tag that matches the version, is reproducible and provable.

**Rejected alternatives.** "Releases built on a developer machine": unverifiable. "Milestone tags": tags mean releases
here (GIT-07).

**Applies when.** Every release.

---

## REL-08 SemVer and changelog with git-cliff

**Rule.** Versions follow SemVer: major for incompatible changes, including user data, settings and the CLI; minor for
new functions; patch for fixes. Every migration of user data is noted in the changelog. `CHANGELOG.md` is generated
with git-cliff from the Conventional Commits; a German part, if German is a documentation language, is written by the
agent (DOC-06).

The first version follows from the scope (PLN-19): `0.1.0` for trial versions, `1.0.0` otherwise. A pre-release is
written `1.0.0-beta.N` in the Git tag (`v1.0.0-beta.N`), the image tag and the release, and `1.0.0bN` in
`pyproject.toml` (PEP 440); the tag check compares the normalised versions (REL-07). It is published as a GitHub
pre-release, and its image gets only its own tag, never `X.Y`, `X` or `latest`; without GitHub it is a local tag with
the `.tar` archives (CTR-14). Commands and settings may still change between pre-releases; user data is migrated all
the same.

**Why.** Users decide about updates by the version number; the changelog tells them what changed and whether their
data will be migrated.

**Rejected alternatives.** "Date-based versions": they say nothing about compatibility.

**Applies when.** Every release.

---

## REL-09 Updating and rolling back a deployment

**Rule.** Images are tagged `X.Y.Z`, `X.Y`, `X` and `latest` (pre-releases only with their own tag, REL-08); the
deployment files (CTR-12) name a fixed `X.Y.Z` or `X` tag. An update is: pull the new image and restart; pending
migrations run automatically after a backup (DAT-04). A rollback is: start the previous image and restore the backup
made before the migration, because an older program refuses a newer database (exit code 6). `docs/installation.md`
describes both for every chosen deployment target.

**Why.** Users update by changing a tag in their NAS interface. They need a documented way back that does not depend
on luck.

**Rejected alternatives.** "Down-migrations": rarely tested, and they can lose data that only the newer version
understood.

**Applies when.** Every release; `docs/installation.md`.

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
  continued as a draft instead of being deleted and started again.
- Packages in `ghcr.io` have their own visibility; a public repository does not make its packages public.
- Artifact attestations are available only for public repositories on the Free, Pro and Team plans; in private
  repositories the release workflow skips them and the release notes say so.
- Branch protection, push protection for secret scanning and private vulnerability reporting are not available for
  private repositories on the Free plan; GIT-11, SEC-12 and REL-11 apply where available, and gaps are named in the
  report.
- In private repositories, Actions minutes are limited; the agent keeps the CI matrix within the user's plan and says
  so.

**Why.** Each of these has cost real projects a failed release or an unintended exposure.

**Rejected alternatives.** "Discover them when they happen": some cannot be undone.

**Applies when.** Repositories on GitHub.

---

## REL-11 Mandatory open-source files

**Rule.** Every repository has `LICENSE` (MIT), `SECURITY.md` (with private vulnerability reporting enabled on GitHub
where available, which is for public repositories), `.github/workflows/ci.yml`, `.github/workflows/release.yml`,
`.github/dependabot.yml`, `CHANGELOG.md` and `THIRD_PARTY_NOTICES.md`. `CONTRIBUTING.md` is optional.

**Why.** These files are what users, contributors and security researchers look for first.

**Rejected alternatives.** "Add them when the project goes public": they are part of the core and tested from the
start.

**Applies when.** Always.

---

## REL-12 Standards updates

**Rule.** Every project records its Aquarium version in `[standards]` of `targets.toml`, with the template's address,
license and copyright line, which `--version` and the page "About" name (LIC-01). `scripts/update_standards apply`
(with `--version`, `--from <template checkout>`, also outside the project, or `--dry-run`) fetches newer versions
read-only from the template repository, checks the
skill's `SHA256SUMS` and replaces only template-owned files: the skill, the pointer files of the AI tools in use, the
template-owned blocks of `AGENTS.md` and the chat package. It respects pruned blocks and unused AI tools and does not
restore them; a template-owned file that is a link in the project is left alone and named. The agent recognises new versions (REL-13), recommends the update and asks; the user decides. Code changes
that a new version requires run as a milestone of their own, following the migration notes in the standards changelog.
Standards versions follow SemVer: major = code migration needed, minor = new rules, options or blocks, patch =
clarifications.

**Why.** The rules improve over time; projects should benefit without losing their own decisions or code.

**Rejected alternatives.** "Merge the whole template": project code would be overwritten. "Never update": projects
keep rules whose defects are already fixed.

**Applies when.** A newer Aquarium version exists.

---

## REL-13 Update check against the template on GitHub

**Rule.** At the start of every session and every extension cycle the agent checks, read-only through the public
releases of the template repository (`scripts/update_standards check`), whether a newer Aquarium version exists. If so,
it proposes it with a summary of the changes: "Load the update? yes/no". The user decides. A declined version is
recorded (`scripts/update_standards decline <version>`, stored in `declined` in `[standards]` of `targets.toml`) and
not offered again. A decline holds for exactly that version: the newest one not declined is offered, also a minor
version after a declined major, and `scripts/update_standards apply` without `--version` never takes a declined one.
Without network access the check is skipped with a short note; a private template repository answers only with
`GH_TOKEN` set, and the check says so. The check can be switched off (`update_check = false` in `[standards]`).

**Why.** Users do not watch the template repository. A short check at natural starting points keeps projects current
without nagging.

**Rejected alternatives.** "Check on every message": noise. "Never check": fixes never reach existing projects.

**Applies when.** Session start and extension cycle start.
