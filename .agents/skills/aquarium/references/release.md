# Release (REL)

How the toolchain is supplied and updated, how the base image is mirrored, how the CI and releases run, and how
projects receive updates of the Aquarium rules. Load this file for the setup step, toolchain updates, releases and
standards updates.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## REL-01 Toolchain release: contents, archives as delivered, never changed

**Rule.** Everything the build needs is supplied as a toolchain release `toolchain-<date>` in the repository, marked
as not latest:

- runtime archives (python-build-standalone) per architecture,
- wheels for runtime and development,
- tool binaries per architecture,
- Node.js and the npm packages, and Playwright's browser,
- Debian packages (`.deb`) that the base image lacks, taken from the Debian snapshot archive at a fixed point in time:
  for the dev stage (git, and the system libraries of Playwright's browser) and, marked as runtime packages, for the
  runtime stage where the program needs them (CA certificates, time zone data; CTR-05).

The source packages and the SBOM that the licenses require (REL-04) go into a separate release
`toolchain-<date>-sources`, also marked as not latest; the build never reads it. Splitting by purpose keeps each
release below GitHub's limit of 1000 files (REL-10).

The Aquarium template repository ships everything Aquarium itself needs (its toolchain). Packages and programs a
project adds go into the project's own toolchain and image, by the same rules; files above the size threshold may
instead come directly from their source (REL-03).

Every file is stored exactly as the vendor delivers it, with its SHA-256 in `config/build/targets.toml`. A toolchain
release is never changed or overwritten: a new version always goes into a new release, so that checksums stay valid
and older program versions stay buildable. An update release holds only the files that changed; every entry in
`targets.toml` names the release that holds its file. The toolchain releases of the Aquarium template repository are
never deleted; a project deletes its own old toolchain releases only as REL-05 allows. There is no Git LFS (GitHub
templates do not support it).

**Why.** Vendor archives keep symbolic links and permissions, can be checked against the vendor's published checksums
and are much smaller than unpacked trees. Immutable releases make every past build reproducible. Why Aquarium bundles
everything instead of installing from package indexes is explained in `docs/build.md` (PRI-15).

**Rejected alternatives.** "Git LFS": not available for template repositories, and its quotas limit downloads. "Repack
the archives": the vendor's checksums would no longer apply. "Replace files in a release": every older build breaks.

**Applies when.** Always.

---

## REL-02 `update_toolchain` and Dependabot

**Rule.** Dependabot reports new versions of Python packages, npm packages and actions. Its pull requests stay red
until `scripts/update_toolchain` has run: the script fetches the new files, verifies them against the vendor's
checksums, uploads a new toolchain release (W4, only with permission) and updates `targets.toml` and the hashes in
`requirements*.txt`. Every run also checks whether the newest Python version has become possible (QUA-01). After
decoupling (SET-07), the agent offers on updates to take over newer Aquarium toolchain data.

A file the project brings itself, such as a program behind a tool adapter (PRI-12, SEC-02) or a model file, is added
with `scripts/update_toolchain add`, one call per architecture: it loads the file from its https source, checks it
against the vendor's SHA-256 (recorded on first download when the vendor publishes none, which the agent says) and
writes its entry with the project's own tool name. `update` leaves such entries unchanged and keeps every entry's `from`
(REL-03).

**Why.** Dependabot notices updates; only the toolchain makes them buildable. Keeping its pull requests red until then
prevents a merge that cannot build.

**Rejected alternatives.** "Let Dependabot's pull requests build from PyPI": the offline build guarantee (CTR-05)
would be gone.

**Applies when.** Every dependency update.

---

## REL-03 Toolchain location and size zones

**Rule.** Where a file of the project's toolchain lives depends on `permissions` (SET-07) and on its size. The zones
apply per file and per architecture:

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every file below 50 MiB and the whole set below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the project's own toolchain release | local Git |
| Large | above the threshold: a file of 500 MiB or more, or more than 2 GiB of additional packages per architecture | the toolchain release **or** directly from the source | local Git **or** directly from the source |
| Very large | a file of 2 GiB or more | only directly from the source (for example the GPU runtime packages, CTR-09), because GitHub release files must be smaller than 2 GiB (REL-10) | directly from the source; local Git only with the user's explicit consent, which rules out uploading the full history later (FIN-10) |

"Additional packages" are those beyond the Aquarium toolchain. If they exceed 2 GiB in total, the largest files count
as large first, until the rest is below 2 GiB. In the large zone the choice is the user's (a preference, PRI-09); in
autonomous mode it is fixed: directly from the source. "Local first" moves, at the upload, every file outside the
small zone to the project's own release or, in the large zones, to its source (FIN-10).

**Directly from the source** means: only in the `fetch` stage (CTR-04), always with a checksum (SHA-256, wheels with
`--require-hashes`), source and checksum in `config/build/targets.toml`; every later stage runs without network, and
the container never downloads at runtime. Only the archive guarantee is lost: if the source disappears, that version
can no longer be rebuilt (images already in `ghcr.io` and the `.tar` archives remain). The agent says so openly, and
the choice is recorded as an ADR. The license check is unchanged (LIC-02).

**Model files** (for example AI weights) follow the same zones: loaded in `fetch` with SHA-256, never at container
start.

**Why.** Small sets are simplest in Git; larger sets would make every clone slow and hit GitHub's file size limits.
For very large packages and models, archiving every version costs storage and upload time out of proportion to the
benefit for some users, so they choose; above 2 GiB per file GitHub leaves no choice. The full reasoning, with its
costs, is in `docs/build.md` (PRI-15).

**Rejected alternatives.** "Always a release": overhead for projects whose toolchain is a few wheels. "Always Git":
breaks GitHub's limits for larger sets. "Download large files at container start": the image would no longer be
complete, and every start would depend on the source. "Git LFS": not available for template repositories (REL-01).

**Applies when.** Setup step, adding a package or model, upload, toolchain updates.

---

## REL-04 Base image mirror and Debian sources

**Rule.** `scripts/mirror_base_image` copies the Debian base image by digest into the project's registry
(`ghcr.io/<owner>/…`); without GitHub, a `.tar` per architecture goes into the local toolchain (SET-08). For every
mirrored base image the sources release `toolchain-<date>-sources` (REL-01) contains the Debian source packages of the
exact versions, including those of the runtime packages, and an SBOM; the program's images refer to them. This follows the usual interpretation of the license
obligations and is not legal advice.

**Why.** Distributing an image distributes every component of every layer, including the base's GPL components, which
come with source obligations. Shipping the sources ourselves is the safe way to meet them.

**Rejected alternatives.** "Point to the Debian archive": considered sufficient only for non-commercial distribution,
and the archive does not keep every version forever.

**Applies when.** Setup step, base image updates, releases.

---

## REL-05 Toolchain versions in project releases: the keep/delete question

**Rule.** On every toolchain update the agent lists all toolchain releases with content, size and the program versions
that need them (a release is needed while the `targets.toml` of a kept program version names it, REL-01), and asks: keep
all, or delete up to which version? It names which program versions would then no longer be buildable (their finished
images stay available). It deletes only after an explicit yes (W1), and the choice goes into the decision log. In
autonomous mode all versions are kept and the question is asked in the closing milestone (AUT-10). A toolchain kept in
Git is never deleted, because that would require rewriting history.

**Why.** Old toolchains cost storage but keep old versions reproducible. Only the user can weigh that.

**Rejected alternatives.** "Keep everything forever": storage grows without limit. "Delete automatically": an
irreversible step without consent.

**Applies when.** Toolchain updates.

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
deployment templates recommend a fixed `X.Y.Z` or `X` tag. An update is: pull the new image and restart; pending
migrations run automatically after a backup (DAT-04). A rollback is: start the previous image and restore the backup
made before the migration, because an older program refuses a newer database (exit code 6). Without the `backup`
block there is no such backup and therefore no rollback after a migration (DAT-04). `docs/installation.md` describes
both for every chosen deployment target.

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

**Rule.** Every project records its Aquarium version in `[standards]` of `targets.toml`. `scripts/update_standards`
fetches newer versions read-only from the template repository and replaces only template-owned files: the skill, the
pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md` and the chat package. It respects
pruned blocks and unused AI tools and does not restore them. The agent recognises new versions (REL-13), recommends
the update and asks; the user decides. Code changes that a new version requires run as a milestone of their own,
following the migration notes in the standards changelog. Standards versions follow SemVer: major = code migration
needed, minor = new rules, options or blocks, patch = clarifications.

**Why.** The rules improve over time; projects should benefit without losing their own decisions or code.

**Rejected alternatives.** "Merge the whole template": project code would be overwritten. "Never update": projects
keep rules whose defects are already fixed.

**Applies when.** A newer Aquarium version exists.

---

## REL-13 Update check against the template on GitHub

**Rule.** At the start of every session and every extension cycle the agent checks, read-only through the public
releases of the template repository, whether a newer Aquarium version exists. If so, it proposes it with a summary of
the changes: "Load the update? yes/no". The user decides. A declined version is recorded (`declined` in `[standards]`
of `targets.toml`) and not offered again; the next newer one is. Without network access the check is skipped with a
short note. The check can be switched off (`update_check = false` in `[standards]`).

**Why.** Users do not watch the template repository. A short check at natural starting points keeps projects current
without nagging.

**Rejected alternatives.** "Check on every message": noise. "Never check": fixes never reach existing projects.

**Applies when.** Session start and extension cycle start.
