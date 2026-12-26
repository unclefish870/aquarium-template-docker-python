# Build and toolchain

## Overview

For developers and maintainers: how the image is built, why it brings everything with it, where the build takes its
files from, what is archived, how the interface is built, how it is all kept current, the scripts for setup, building
blocks, licenses and closing, and releases and standards updates. How the program itself is structured is in
[architecture.md](architecture.md); the dev container, the gates and the tests are in [development.md](development.md).

## Why the image brings everything

The image contains everything the program needs, and the build installs only what the repository pins: Python and
npm packages through their lock files, Debian packages from a fixed point in time of the Debian archive, Python and
the tools with the SHA-256 of their vendor's file. New versions wait 5 days before a build may take them. The reasons
come in three levels, followed by the costs.

### What you get: a finished image

- **It starts in seconds.** Nothing is downloaded or compiled at start; large libraries are already in place.
- **Its parts were tested together.** System libraries and Python packages are fixed and were tested as one set.
- **It runs offline.** The container never downloads anything, at start or at runtime, model files included.
- **Nothing unpredictable happens at start.** The program files are read-only (CTR-07); what runs is what was tested.

You never install anything for the program: no `pip install`, no system package, no setup script (PRI-15).

### Where the build takes its files from

| What | Source | Pinned by | Checked by |
| --- | --- | --- | --- |
| Python packages | PyPI, the only index (except self-provided packages below, REL-03) | `pyproject.toml` and `uv.lock` | the SHA-256 of every file in `uv.lock`; only wheels, never a build from source |
| Self-provided packages | the attachments of the release, never the registry (REL-03) | `targets.toml` (`kind = "wheel"`, `kind = "license"`) and `[tool.uv.sources]` in `pyproject.toml` | the SHA-256 in `targets.toml` and `uv.lock`; `LICENSE` (and `NOTICE`, if any) beside the wheel |
| npm packages | the npm registry | `frontend/package.json` and `package-lock.json` | the integrity checksum of every package in the lock file |
| Debian packages | snapshot.debian.org at the time in `[debian_packages]` | the snapshot time and the package groups in `targets.toml` | Debian's signed package index |
| Python (python-build-standalone), Node.js, actionlint, gitleaks, syft, zizmor | the vendor's release | version and address in `targets.toml` | the SHA-256 in `targets.toml`, compared with the vendor's own checksums when it was entered |
| Biome | the npm registry, as the npm package `@biomejs/biome` | `package-lock.json` | as every npm package |
| The Playwright browser (dev stage only) | the attachments of the release | `targets.toml` | the SHA-256 in `targets.toml` |
| sqlite-multiwriter, built in the stage `native` | its source archive (GitHub's archive of the tag) with [Aquarium's patch](#self-provided-packages), kept in the attachments of the release because the vendor publishes no checksum for it | version and address in `targets.toml` | the SHA-256 in `targets.toml`; at every start, the version of the extension and of SQLite against `[sqlite_multiwriter]` | <!-- aquarium:variant reef -->
| scratchvfs, Aquarium's own SQLite extension, built in the stage `native` | `src/native/scratchvfs.c` of this repository, compiled against SQLite's own header | the repository | every compiler warning stops the build; every start loads it |
| oasdiff (dev stage only) | the vendor's release | version and address in `targets.toml` | as gitleaks and syft | <!-- aquarium:block external-access -->
| Base image and uv | `debian:13-slim` and `ghcr.io/astral-sh/uv`, mirrored | the digest in `targets.toml` and the Dockerfile | the digest |

Everything is loaded in the `fetch` stage, the only stage with network. Every later stage builds with
`--network=none` from what `fetch` loaded and checked, and the final stage only copies (CTR-04, CTR-05).

### Why lock files, checksums and a waiting time

- **Exactly what was tested.** The lock files and `targets.toml` name every file with its checksum. A file that was
  replaced or damaged at its source stops the build; nothing is resolved anew during a build (`uv sync --frozen`,
  `npm ci`).
- **A waiting time against compromised releases.** A new or updated package takes only versions published at least
  5 days earlier (`exclude-newer = "5 days"` in `[tool.uv]` of `pyproject.toml`, `min-release-age=5` in
  `frontend/.npmrc`). Most malicious releases are found and pulled within hours or a few days, before a build can take
  them. A security fix never waits: when an audit or Dependabot reports an advisory for a package, of any severity,
  the smallest version that fixes it is taken at once for that one package (below).
- **One index per kind.** uv knows only PyPI, npm only its registry, apt only the snapshot. A package of the same name
  on another index cannot slip in, and there is no fallback: a source that cannot be reached stops the build.
- **Nothing runs while installing.** npm runs no install scripts, and uv builds no package from source (`no-build`).
- **One set for the license audit.** The licenses are checked for exactly the packages that are locked (LIC-02).
- **The CI resolves nothing.** It builds the same lock files as your computer.

### What is still archived, and why

A source is dependable when it keeps every published version at a fixed address: PyPI, the npm registry,
snapshot.debian.org, nodejs.org, a vendor's release page with checksums. What has no such source is archived in the
attachments of every release `vX.Y.Z` (REL-01):

- **The Playwright browser** of the dev stage: its download server makes no promise to keep old builds.
- **The source archive of sqlite-multiwriter**, which the stage `native` builds the SQLite extension from: GitHub makes <!-- aquarium:variant reef -->
  its archive of a tag anew on request and gives no checksum for it, so the archive is kept with its own. <!-- aquarium:variant reef -->
- **What a project adds without a dependable source**, such as a program from a personal server or a self-provided
  package (REL-03).
- **The source packages and SBOMs** of the images that are handed out, because distributing an image brings source
  obligations, whichever way a package entered it (REL-04).

The base image and uv are copied by digest into the project's own registry (SET-08), so that a moved tag or a
deleted image upstream changes nothing.

### Self-provided packages

By exception to installing from PyPI or npm (REL-03), a package may be archived unmodified in the attachments of the
release (`from = "release"`) with its license files beside it when a holistic review (adoption, maintainer base,
currency and fit to current versions — age alone is never a reason) meets one of five grounds: (1) no dependable
registry or official download path, (2) uncertain alpha/pre-stable foundation with minimal adoption, (3) unmaintained
for at least three years with no maintained replacement chosen and working only with our glue code, (4) dubious
installers run during installation, or (5) a wheel that links a library in statically whose license the program cannot
meet in that form, then built from the unchanged source archive against the shared library of the Debian snapshot. A
package that had to be changed inside (STK-08: a fix around it does not work, costs far more, or is impossible, and the
license allows the change) needs none of these grounds: it is built from the unchanged source plus one patch file in
`config/build/patches/<package>-<version>.patch`, with a version label of its own (`1.4.2+patched.1`), and listed here
with the change as its reason. The build takes each entry only from the local toolchain, a Python package through
`[tool.uv.sources]` with no fallback to the registry. `pip-audit` still checks every Python package by name and version.
Nothing checks the SQLite extension this way, so every update of it starts with the changelog of its authors. Every
package update reviews whether an exception can return to its registry or to its unchanged archive; a structural test
keeps `config/build/targets.toml`, `pyproject.toml`, the patches and this table in agreement.

| Package | Origin & SHA-256 | Reason | License | Glue / wrapper | Date | Exit condition |
| --- | --- | --- | --- | --- | --- | --- |
| `adaptive-concurrency` 0.1.1 | `https://files.pythonhosted.org/packages/7b/09/01e9e52f299563317fc4cdf5d78e70eced9f15811365636ce3a6ed4a9262/adaptive_concurrency-0.1.1-py3-none-any.whl` · `05e598ddb3ebbe443b04d5fc1834b407ef040a382385f0c30e9e9f424507bc3c` | Ground 2: alpha release (`Development Status :: 3 - Alpha`) with single author and minimal adoption | Apache-2.0 (`LICENSE` and `NOTICE` in wheel metadata and beside the wheel in the attachments of the release) | `src/app/platform/parallel.py` (`WorkerTuner`) | 2026-11-28 | Return to PyPI once the package reaches a stable release (>= 1.0) with established adoption, or replace it behind `WorkerTuner`. |
| `tinydb-smartcache` 2.0.0 | `https://files.pythonhosted.org/packages/08/c4/2190b0c9a5ed5f9791df94ccc4596982bad46842356af67144597d65db06/tinydb_smartcache-2.0.0-py3-none-any.whl` · `c162fe6c558bb73ff1e6b33b168807ea87063e47e2b85cb9e84c12d4354aa7c8` | Ground 3: unmaintained since 2020-08-25, no maintained replacement chosen, works with TinyDB 4.9 only through our glue code | MIT (`LICENSE` in wheel metadata and beside the wheel in the attachments of the release) | `variants/reef/src/app/platform/documents.py` (`DocumentTable`) | 2026-11-28 | Return to PyPI if active maintenance compatible with current TinyDB resumes, or adopt a maintained query-caching alternative. | <!-- aquarium:variant reef -->
| `sqlite-multiwriter` 0.7.0+patched.2 | `https://github.com/sqliteai/sqlite-multiwriter/archive/refs/tags/0.7.0.tar.gz` · `e98d8c1afd4511053b02ce8d89a22525cca0b6d5660d7447413f3404d3ccbc65` | Changed inside (STK-08), because no code around the extension solves these nine errors reliably. (1) With several processes, only the one that folds the log into the database let go of the folded, deleted log files. Every other process kept up to 128 of 16 MB for each database, and their disk space with them. Now the background thread of every process lets go of them once a second. (2) With more than 2 GB of log, a reader that paused between two checks could get the bytes of another log file. Now the checks have the right order. (3) SQLite 3.55.0 hands over a page before its header, no longer after it, and every commit reported success and wrote nothing. Now both orders work. (4) A new log file was filled in writes of 1 MB, and because of that a commit of one row sent 300 KB to the disk on average. Now it is filled in pieces of 16 KB, and the same commit sends 20 KB. (5) A process that was killed while it began the first log file, or a power failure then, left a file without a header, and the extension refused the database as malformed from then on, although nothing was wrong with it. Now such a log is begun anew. (6) A process that opened a database while the last one closed it went on with the size the file had before, and found it malformed. Now it takes the size once it holds the lock. (7) A process was killed in the middle of a commit while the shared index was full, which a long read can cause: the process that finished the commit for it found no room, and every later commit failed until all processes had closed the database. Now the commit waits for room, and commits are refused as busy until then. (8) Two threads used the mark of the next fold without a lock. Now it is atomic. (9) An empty list was sorted through a null pointer, which C does not define. Now it is not sorted. The patch is `config/build/patches/sqlite-multiwriter-0.7.0.patch`; its first lines describe each change. | Apache-2.0 (`LICENSE`, `NOTICE` and the note of the change `CHANGES` in `/opt/aquarium/licenses/sqlite-multiwriter/`) | `variants/reef/src/app/platform/database_engine.py`; the stage `native` applies the patch and builds it; tests in `variants/reef/tests/unit/platform/test_database_engine.py` fail without each change but (2), (7), (8) and (9), which have tests of the extension itself, part of the patch | 2026-12-25 | Build the archive as it is (a version without the label) once a release of the extension has all nine corrections. | <!-- aquarium:variant reef -->

### What it costs

- **Rebuilding an old version depends on the registries.** PyPI, npm and snapshot.debian.org keep their versions, but
  an owner can still delete a package, and a vendor can delete a release. Then that one version can no longer be
  built from its commit. Published images stay usable all the same: in `ghcr.io` and as the `.tar` of every release
  (CTR-14).
- **The first build needs the internet** to reach the registries; later builds come from Docker's cache.
- **New versions arrive 5 days late**, except a security fix, which comes at once.
- **Very large files**, such as model weights of several gigabytes, come from their source as well; GitHub cannot
  store files of 2 GiB or more (see the size zones below).

### Why not the usual alternatives

| Alternative | Why not |
| --- | --- |
| Archive every package in releases of the repository | A release holds at most 1000 files, so a growing project needs ever more releases, and every update needs a new release before it builds; projects would update less often. |
| Install the newest versions during the build, without lock files | The result depends on the day of the build, and a replaced or confused package goes unnoticed. |
| A custom package mirror or proxy | One more service to run and secure. |
| Git LFS | Not available for GitHub template repositories, and its quotas limit downloads. |
| Everything in the repository | GitHub's file size limits, and every clone becomes slow. |

### Incidents that show the risk

- **ultralytics, December 2024.** Attackers compromised the project's GitHub Actions workflows, including a poisoned
  build cache, and published versions 8.3.41 and 8.3.42 with a cryptocurrency miner to PyPI; versions 8.3.45 and
  8.3.46 followed through a PyPI API token that had not been revoked. Anyone installing the newest version during the
  build received the miner. Source: [PyPI blog](https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/).
- **PyTorch nightly, 25 to 30 December 2022.** A package named `torchtriton` on PyPI took precedence over the
  dependency of the same name on PyTorch's own index; it read SSH keys and files and sent them away. Pins on the
  PyTorch package did not help. It was online for about five days, which is why the waiting time is 5 days and why the
  build knows only one index. Source: [PyTorch blog](https://pytorch.org/blog/compromised-nightly-dependency/).
- **python-build-standalone, December 2024.** The project that supplies the Python runtime moved from its author to
  Astral; its repository is now `astral-sh/python-build-standalone`. Nothing went wrong, and GitHub forwards the old
  addresses, but it shows that a source can move. Sources:
  [Gregory Szorc](https://gregoryszorc.com/blog/2024/12/03/transferring-python-build-standalone-stewardship-to-astral/),
  [Astral](https://astral.sh/blog/python-build-standalone).

## The toolchain

The toolchain is everything in `config/build/targets.toml`: Python, the tools, the Debian snapshot and the archived
rest. Python and npm packages are not part of it; their lock files pin them.

### What is archived

| Kind | Content | Folder |
| --- | --- | --- |
| `browser` | the Chrome Headless Shell for Playwright, per architecture | `browsers/` |
| `tool`, `model` | the source archives the stage `native` builds from, and programs and model files the project adds without a dependable source (`from = "release"`) | `tools/`, `models/` |
| `wheel`, `license` | wheels of self-provided packages, unmodified or with a recorded change (STK-08), and their `LICENSE` / `NOTICE` files beside them (`from = "release"`, REL-03) | `wheels/` |
| `source`, `sbom` | source packages and SBOMs for the licenses; never read by the build | `sources/` |

Every file is stored exactly as its vendor delivers it, checked against the checksum the vendor publishes: the GitHub
release for tools and Python, `SHASUMS256.txt` for Node.js, the signed Debian index for source packages. Chrome for
Testing publishes no checksum: the x86-64 file is compared with Google's own copy, and the ARM64 file is recorded when
it is first loaded. A file whose source address did not change must keep its checksum.

### Where it lives

- **Every release `vX.Y.Z`** carries the toolchain of its version as six attachments (REL-01, REL-04):

  | Attachment | Holds |
  | --- | --- |
  | `<name>-vX.Y.Z-toolchain-x86-64.tar`, `…-arm64.tar` | the files the build takes from the release, per architecture; `fetch` loads only its own |
  | `<name>-vX.Y.Z-sources.tar` | the Debian source packages of the base image and the group `runtime`, the npm sources |
  | `<name>-vX.Y.Z-sbom.tar.zst` | an SPDX SBOM of the base image per architecture |
  | `<name>-vX.Y.Z-toolchain.json` | every file with its tool, version, architecture, kind, SHA-256, source and the archives it lies in |
  | `SHA256SUMS` | the SHA-256 of every attachment |

  The archives hold the files unchanged; `fetch` checks an archive against `SHA256SUMS` and every file against its
  entry. A published release is never changed; a new toolchain comes with the next version. An entry that names a
  `release` of its own is loaded from that release. A project on GitHub that does not publish keeps the files outside
  the small zone in a release `toolchain-<date>` of its own (`upload`, SET-07).
- **The local cache `toolchain/`.** Git ignores it except its `README.md` and `.dockerignore`.
  `scripts/update_toolchain fetch` fills it from the releases, with `gh` (private repositories too) or `curl`, and loads
  a damaged file again. For the template that is the browser of this computer's architecture, about 120 MB, and the
  source archives of the stage `native`, about 3 MB.

### How the build uses it

The `fetch` stage sets the Debian snapshot as apt's only source and stops when it cannot be reached. It loads Python
and checks it with `sha256sum` before anything from it runs; `scripts/fetch_toolchain.py` then loads the tools from
their vendors, checks every file against `targets.toml`, and resolves the Debian package groups with apt against the
base image of the target architecture. uv installs `uv.lock` into two copies of the runtime, without and with the dev
group, and `npm ci` installs `package-lock.json`. All later stages build without network.

The `native` stage installs the group `native` (the C compiler) on top of the runtime packages and builds the SQLite
extensions, hardened. scratchvfs, which keeps the temporary databases of large intermediate data and their sort files in
their place (DAT-08), comes from `src/native/scratchvfs.c`, with every warning as an error. Only the extensions, their
licenses and an SPDX SBOM of each go on to `/opt/aquarium/` in the image and the dev stage; the compiler and the C
source go nowhere else. The build stops when an extension needs any library but the C library, and when scratchvfs does
not load.
<!-- aquarium:begin variant reef -->

sqlite-multiwriter comes from its source archive with the patch in `config/build/patches/`, with its license, its NOTICE
and a note of the change beside it, and scratchvfs is compiled against the SQLite header of that archive. The build also
stops when the lines of the patch do not match, and when sqlite-multiwriter and the SQLite of the bundled Python are not
the pair `[sqlite_multiwriter]` names.
<!-- aquarium:end variant reef -->

The Dockerfile reads `toolchain/` as the named build context `toolchain`; only the dev stage takes something from it
(the browser), and its `.dockerignore` keeps the source packages out. A missing or damaged file stops the build,
naming every such file.

```bash
docker buildx build --build-context toolchain=toolchain --target runtime .
```

`compose.yaml`, `compose.dev.yaml`, `scripts/dev` and `scripts/gates` pass the context themselves, and `scripts/dev`
runs `scripts/update_toolchain fetch` before every build.

## `config/build/targets.toml`

The single source for versions, checksums and sources of everything the build uses besides the lock files (PRI-13).
Written by `scripts/update_toolchain`, read by the Dockerfile, the scripts and the structural tests.

| Section | Content |
| --- | --- |
| `[standards]` | the Aquarium version the project is built with (REL-12) |
| `[python]` | Python version, python-build-standalone build and flavor; the modules and paths the runtime image leaves out (`_dbm` with Berkeley DB under the Sleepycat license, the Tk stack; CTR-03) |
| `[base_image]` | Debian release, codename, glibc, the digests, the mirror |
| `[uv]` | the uv image, its version and digest, the mirror |
| `[toolchain]` | the repository whose releases hold the toolchain; the architectures the project builds, the only ones whose files are loaded and for which `uv.lock` resolves; `images`, where the images of the build live: `"registry"` (the mirrors) or `"local"` (files in `toolchain/images/`, SET-08) |
| `[tools]` | versions of the bundled programs; the browser follows the Playwright pin of `uv.lock` |
| `[sqlite_multiwriter]` | the version of the SQLite extension (with a label such as `+patched.1` the build applies the patch of that version), its license, and the SQLite version it was tested with; the start refuses any other pair | <!-- aquarium:variant reef -->
| `[debian_packages]` | the snapshot time and the package groups: `runtime` for the final image, `native` for the compiler of the stage `native`, the others for the dev stage |
| `[vendored.htmx]` | the file committed under `static/vendor/` with its checksum (UI-03) |
| `[npm_sources]` | source archives of npm packages under a weak copyleft license, for the sources attachment of the release (REL-04) |
| `[[file]]` | one entry per file: `name`, `kind`, `tool`, `arch`, `sha256`, `size`, `source`, `from`, `release` |

`from` says where the build takes the file: `source` (from the vendor in `fetch`), `release` (from the toolchain,
through the local cache) or `sources` (never; for the licenses). An entry without `release` comes from the attachments
of the release vX.Y.Z of the version; `release` names a `toolchain-<date>` of a project that does not publish (REL-07).
`update` keeps `from`, also for a new version of the same tool. A file the project adds itself, such as a program
called through a tool adapter, gets an entry of its own tool through `scripts/update_toolchain add`; `update` leaves
it unchanged. Such a program under a copyleft license needs its complete source of exactly the shipped version in the
release (LIC-04): `scripts/update_toolchain add --kind source` enters it with `kind = "source"`, `from = "sources"`
and the program's `version`, and it goes into the sources attachment; without it the license audit fails. `update`
keeps these entries too. Debian's package of a program brings its source. Other sections come before the `[[file]]`
entries.

## Size zones and files from their source

Every file in `targets.toml` with a dependable source comes from it. A file without one is archived, and where depends
on its size and on whether the project uses GitHub (REL-03). The zones apply per file and per architecture.

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every archived file below 50 MiB and all of them below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the attachments of the project's release | local Git |
| Large | a file of 500 MiB or more, or more than 2 GiB of archived files per architecture | the attachments of the release or from its source | local Git or from its source |
| Very large | a file of 2 GiB or more | only from its source | from its source |

**From its source** means: only in the `fetch` stage, always with SHA-256 and source in `targets.toml`, never at
container start. If the source disappears, that version can no longer be rebuilt, though images already published
remain. Taking a file from a source that is not dependable is recorded as an ADR. Model files follow the same rules.

## Keeping packages and tools current

All commands start on the host; what needs Python, uv or npm runs in the dev container.

### Python and npm packages

| Command | What it does |
| --- | --- |
| `scripts/dev uv add <name>==<version>` | adds a runtime package, pinned exactly, and updates `uv.lock`; `--dev` for a development tool |
| `scripts/dev uv lock --upgrade-package <name>` | moves one package to the newest version older than 5 days |
| `scripts/dev uv remove <name>` | removes a package and what only it needed |
| `scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'` | adds or updates an npm package with an exact version and updates `package-lock.json` |

A new package also goes into the list of its block in `config/build/blocks.toml` (`requirements`, `requirements_dev` or
`npm`) and needs a license check (PRI-07, LIC-02). The dev container gets it with its next start, because `scripts/dev`
builds the image again. In a project on GitHub, Dependabot proposes updates of the Python and npm packages and the
pinned GitHub Actions, grouped per ecosystem with a cooldown of 5 days; its security updates come at once, since GitHub
applies the cooldown to version updates only. `scripts/setup apply` writes its settings to `.github/dependabot.yml`.
With the GitHub CI, its pull requests build the dev image from their updated lock files in the CI cache; each is merged
only after a green `scripts/gates verify`, in the CI or on the user's machine (REL-02). The base image and uv follow
`config/build/targets.toml` through `scripts/update_toolchain` and `scripts/mirror_images`. The WebDAV and SFTP server
of `tests/e2e/storage` (rclone) is pinned there too, but has no mirror and no kept file: Docker takes it from its
official image, and only the tests use it.
<!-- aquarium:begin block external-db -->

PostgreSQL follows the same file with a mirror of its own; MariaDB and MySQL are pinned there like rclone. <!-- aquarium:part database-servers -->
<!-- aquarium:end block external-db -->

**Skipping the 5-day wait for one package** (always for a security fix, which updates only that package and nothing
else; for another deliberate decision with its reason in `records/decisions.md`) uses a one-time command-line switch
instead of editing `pyproject.toml` or `frontend/.npmrc`, so nothing temporary has to be removed later. The lock file
pins the chosen version with its checksums and the build installs from it as it is (`uv sync --frozen`, `npm ci`):

```bash
scripts/dev uv add --exclude-newer-package <name>=false <name>==<version>
scripts/dev uv lock --upgrade-package <name> --exclude-newer-package <name>=false
scripts/dev bash -c 'cd frontend && npm install --save-exact --min-release-age=0 <name>@<version>'
scripts/dev bash -c 'cd frontend && npm update <name> --package-lock-only --min-release-age=0'  # only in the lock file
```

### Python, the tools, the browser and the Debian snapshot

| Command | What it does |
| --- | --- |
| `scripts/update_toolchain fetch [--arch x86_64\|aarch64\|all] [--release-only]` | loads missing and damaged archived files into `toolchain/` (never from upstream sources; out of a release, only these files instead of the whole archive, wherever the server allows it): first from the published release of the version (`vX.Y.Z`), falling back to the newest published regular release for unchanged files when `vX.Y.Z` is not published yet, and for newly updated files ahead of the next release to the staged files (`stage`) and published pre-releases (`vX.Y.Z-rc.N`); `--release-only` (and a checkout on a published release tag) disables fallbacks |
| `scripts/update_toolchain verify [--arch …]` | checks the SHA-256 of every file the build takes from `toolchain/` |
| `scripts/update_toolchain check-released [--arch …]` | checks (read-only) that the CI and every other computer can load each `from = "release"` file in `targets.toml`, for all architectures: from a published release or pre-release, or from the staged files; exits 1 naming every file that has to be staged first |
| `scripts/update_toolchain stage [--confirm]` | stages the `from = "release"` files that no release holds yet, so that the CI and other computers can load them before the release that will carry them: each goes into Git of `[toolchain] repository` as a commit of its own under `refs/toolchain/<SHA-256>`, in parts of 45 MB, where no branch and no tag leads and no clone loads it; removes the staged files a release holds by now; without `--confirm` it only shows both (GIT-10) |
| `scripts/update_toolchain update` | after a new version in `[python]` or `[tools]`, a new Playwright in `uv.lock` or a new snapshot: loads and checks the new files, rewrites their entries in `targets.toml` and the source packages and SBOMs of the handed-out images, and writes the two license inventories per architecture (LIC-05): `config/build/debian_runtime.toml`, the Debian packages of the image with their licenses, and `config/build/bundled_runtime.toml`, what the runtime wheels and CPython compile in (the Rust crates from each wheel's SBOM, the libraries of a wheel without one from its `[[native_wheel]]` entry in `config/build/licenses.toml`, the libraries in CPython from python-build-standalone's full archive), each with the license files it ships with, equal texts kept once (a crate's from its archive on crates.io, checked against the index's checksum, or from its repository at the fixed commit; a crate of a wheel's own source distribution under the wheel's license files); stops at a compiled wheel without an SBOM or an entry for its version and at a component without a license text; reports a newer Python (QUA-01) |
| `scripts/update_toolchain add --tool <name> --arch <arch> [--kind tool\|model] [--license <SPDX> --version <v>] [--sha256 <hex>] [--from source\|release] <url>` | adds a file the project brings itself, one call per architecture: loads it, checks it against the vendor's SHA-256 (recorded on first download without one) and writes its entry, from its source unless `--from release` archives it (REL-03); a program needs `--license` and `--version`, from which the license inventory lists it; the stage that needs the file then copies it from `/fetch` |
| `scripts/update_toolchain add --kind source --tool <name> --arch any --version <v> [--sha256 <hex>] <url>` | adds the complete source archive of a program the project added, for exactly the version it ships (LIC-04): it goes into the sources attachment of every release, never into the image; the source of another version of the same program goes |
| `scripts/update_toolchain release vX.Y.Z [--confirm]` | bundles the attachments of the release `vX.Y.Z` (the version of `pyproject.toml`) from `toolchain/`, the unchanged files from the newest published release; with `--confirm` attaches them to the draft the release workflow made and checks each (REL-07) |
| `scripts/update_toolchain upload [--confirm]` | a project on GitHub that does not publish: uploads the files that are in no release yet into a `toolchain-<date>` of its own; without `--confirm` it only shows what it would upload; an interrupted upload continues on the next run |
| `scripts/mirror_images [--confirm]` | copies the base image and uv by digest into the project's registry (SET-08); with `[toolchain] images = "local"` (the upload of local first, FIN-10) it first points the mirrors at the project's registry and then sets `"registry"` |
| `scripts/mirror_images --save` | local only and local first: keeps each image as one `.tar` per architecture in `toolchain/images/`, with its own index digest (SET-08); `scripts/setup apply` runs it, and it runs again after a new base image or uv and on every other machine of the project, because the `.tar` files stay outside Git |
| `scripts/mirror_images --load` | loads the kept images that Docker lacks and unpacks them as OCI layouts the build takes by the same digest (`toolchain/images/compose.<service>.yaml`); `scripts/update_toolchain fetch` runs it |

After a new version in `targets.toml`:

```bash
scripts/update_toolchain update
scripts/update_toolchain check-released
# Only if check-released exits 1 (a `from = "release"` file changed ahead of the next release):
scripts/update_toolchain stage            # preview only
scripts/update_toolchain stage --confirm  # only with the owner's permission (GIT-10)
scripts/gates verify
scripts/update_toolchain release v1.4.0            # at the next release: shows its attachments
scripts/update_toolchain release v1.4.0 --confirm  # only with the owner's permission (GIT-10)
```

`update` and the `fetch` stage repeat server errors and lost connections up to eight times; Debian source files fall
back to the security archive and then to Debian's main archives under the same path. `scripts/update_toolchain fetch`
never falls back to an upstream source for `from = "release"` files; before a release is published, `stage` provides
newly updated archived files to CI and other computers through Git. No release is made for them: one always carries
every attachment (REL-01), and a published one can never be completed later.

## Scripts for setup, building blocks, licenses and closing

These scripts also start on the host and run their Python parts in the dev container, except where a row says
otherwise.

| Command | What it does |
| --- | --- |
| `scripts/prune <block>… [--without-language <code>] [--pointer <tool>] [--template-only] [--dry-run] [--no-lock]`, `scripts/prune --restore <block>… [--from <path>]` | removes building blocks, an interface language, the pointer of an AI tool or the template-only files and the parts of the documents that speak only about the template, with everything that belongs to them, formats the files it changed and relocks; `--restore` brings them back from the template version in `[standards]` (its tag, or the copy after `--from`, which must carry the same skill checksums); exit 1 while leftovers remain (SET-03, BLK-05) |
| `scripts/licenses generate\|audit\|collect` | writes `THIRD_PARTY_NOTICES.md` and the component directory in `reference/seed/` from shipped components, audits all licenses against `config/build/licenses.toml`, or collects the image license bundle (LIC-01, LIC-02, LIC-05); reads only the repository and the dev container, and stops when a source is missing or out of date (the Debian inventory, the inventory of what the binaries compile in, the npm packages, the extension's license) |
| `scripts/setup check [--plan records/plan.md]`, `scripts/setup apply [--from-plan records/plan.md] [flags] [--dry-run]` | `check` verifies the start (SET-02) and that every mandatory item of PLN-05 that applies is answered; `apply` carries out steps 2 to 7 of M1-S1 (SET-01): pruning with relocking, program name and the version `0.0.0` (REL-08), the program's command in the examples, decoupling with the archived files in Git or the project's release (SET-07), `LICENSE` with its full text (any other license than the five shipped ones from `--license-file inbox/<file>`), project README, the documents of DOC-03, `AGENTS.md`, `records/`, the notices; the plan is read by its keys, flags win, and `--owner`, `--description` and `--backup-working-data` are always given; `--dry-run` lists every file it would write |
| `scripts/convert prepare --from <template> --target <repo>\|check\|screens` | assists conversions (CNV-01, CNV-05, CNV-06, CNV-11): `prepare` copies template files (with `--template-owned-only` the skills, `AGENTS.md`, the pointers and `records/`) into an existing repository (Way A) without overwriting a file or writing through a link and sets `[standards]`, `check` verifies conversion preconditions and `records/conversion/`, and `screens` builds side-by-side PNG comparisons of old vs. rebuilt UI screens; the folders after `--from` and `--target` count from where the command runs, also outside the project (`scripts/dev --paths`) |
| `scripts/finish check` | the read-only checks of the clean-up in the closing milestone (FIN-01, FIN-06 to FIN-09): building blocks against `records/plan.md` (unused, gone, unverified, used but not planned), the purpose table of the building blocks (STK-02), the structural tests for blocked tools and documentation drift, template leftovers, what stays, TODO and FIXME comments, suggestions left in the plan, the banner, the playground, the inbox, the records; exit 1 while anything is open |
| `scripts/finish blocks [--remove [<block>…]]`, `scripts/finish clean --apply` | remove the blocks the plan does not keep (or the named ones), the reference blocks and the template-only files through `scripts/prune`; `--dry-run` shows what would go |
| `scripts/finish inbox [--delete]` | lists `inbox/` and `inbox/processed/` against `records/inbox-index.md`; `--delete` removes both after the one question to the user (FIN-07) |
| `scripts/finish secrets` | on the host with its `python3` (3.9 or newer; `scripts/finish_secrets.py` uses only the standard library), because the dev container does not see `.secrets/` (SEC-06): mode, Git and Docker ignore, and any secret value that leaked into a file, never printed (FIN-08) |
| `scripts/finish records [--apply] [--variant …]` | checks the records for completeness and credentials; `--apply` takes them out of Git for the GitHub variants of `permissions` (FIN-09) |

## How the interface is built

`scripts/vue.py build` ([development.md](development.md#the-interface)) and the image's `frontend` stage build the Vue
sources of `frontend/` the same way. The build writes every file with a content hash in its name and lists them in
`.vite/manifest.json`; Django links the stylesheet, `icons.svg` and the pages' script from there, serves the app's page
`index.html` (built from `frontend/index.html`, which links the app's files itself) for every address below `/app/`, and
serves the hashed files with `Cache-Control: max-age=315360000, public, immutable`, so browsers keep them until a new
build changes the name. The stylesheet is built from Sass (`frontend/src/styles/site.scss`): Tabler's Sass from the
package `@tabler/core`, with the Bootstrap 5.3 it ships, then BootstrapVueNext's few rules and the template's own
partials. `frontend/build/tokens.ts` turns the tokens of `config/frontend/ui.json` into a Sass module
(`aquarium:tokens`) and checks them as the program's start check does; `frontend/src/styles/_config.scss` sets Tabler's
and Bootstrap's variables from it before they are compiled. `frontend/src/styles/_tabler.scss` lists the parts of Tabler
that are used, `_utilities.scss` the utilities that stay (spacing, alignment, grid). `frontend/build/styles.ts` gives
every custom property that is not a token Bootstrap's prefix `--bs-`, repeats the dark mode for a device set to dark,
and removes Tabler's theme switches. The stylesheet is built for browsers with `light-dark()` (`cssTarget` in
`vite.config.ts`: Chrome and Edge 123, Firefox 120, Safari 17.5, all since 2024), so that a part of the page with a
color mode of its own, such as a dark pane in a light page, gets its own colors for fields and surfaces.
`frontend/tests/build/classes.test.ts` checks that every class of the Vue components and the Django pages exists in the
stylesheet. Tabler's documentation of the loaded parts, for the version in the lock file, is in
`docs/reference/tabler/`. Geist and Geist Mono come from `@fontsource-variable`, Latin only. Images in the stylesheet
become files of their own (`frontend/build/data-urls.ts`), because the content security policy refuses `data:`
addresses. `icons.svg` holds the Lucide icons that the page templates name with `{% icon "name" %}`
(`frontend/build/icons.ts`). The app takes the texts under `offline` of every i18n file into its build
(`frontend/src/app/connection.ts`): it needs them to say that the program cannot be reached, when the API cannot deliver
texts. The program's icon is `config/frontend/icon.svg`, served as `/icon.svg` on every page, and as `/icon-alert.svg`
with a red dot in the color of errors, the tab's icon after one of the user's jobs failed.

After Vite, `build` compresses every file of the build with Brotli and gzip (`.br` and `.gz` beside it, kept only when
at least 5% smaller; pictures other than SVG, fonts and archives are left as they are). WhiteNoise sends Brotli, else
gzip, as the browser accepts, with `Content-Encoding` and `Vary: Accept-Encoding`, and the file itself to any other
browser, so a request costs no compression. The image's `build` stage compresses `static/vendor/` (htmx) the same way.

Only a build in the dev container holds the workbench `/app/styleguide` and its development packages (Faker, Color.js):
`vite.config.ts` sets `__WORKBENCH__` from `AQUARIUM_DEV_CONTAINER`, and the image's `frontend` stage builds without
it. Faker and Color.js get chunks of their own, which only the workbench loads.
<!-- aquarium:begin block installable-app -->

With the installable app, `frontend/build/installable-app.ts` adds the service worker, which vite-plugin-pwa writes with
Workbox as `sw.js` into the build: it lists the hashed files of the app and its page, which it keeps, and nothing
else; Django serves it as `/app/sw.js`, so that its scope is the app. A step after it adds the worker's listener for a
click on a notification the app showed through it, which Workbox leaves no place for: the click brings a window of the
app forward, which opens the address the notification names. The same plugin puts the links to the manifest
and the home screen icon and the frame's color in light and dark into the app's page. Django writes the manifest
itself (`/manifest.webmanifest`) from the program's name, its texts and `ui.json`. The PNG icons in
`config/frontend/app-icons/` are drawn from `icon.svg` by `scripts/dev python scripts/app_icons.py`, with the dev
container's Chromium; run it after every change of the icon and commit the PNGs. `scripts/vue.py dev` runs without a
service worker, because its files change with every save; to try the service worker, run `scripts/vue.py build` and
open the program over `localhost`.
<!-- aquarium:end block installable-app -->

The Dockerfile installs the npm packages from the same lock file in its `fetch` stage and runs the same build in a stage
of its own, `frontend`, without network; only the built files go on to `build`, so Node.js, `node_modules` and the
sources never reach the image, and a change of the Python sources does not build the frontend again. The build is never
committed; without it the pages show what the server renders. The app lives under `/app/`: the server answers every
address below it with the same page, and Vue Router shows the view. The page holds no data; the app reads the session
and the texts from the API ([api.md](api.md)). A new npm package is added with `npm install --save-exact` as shown above
and goes into the `npm` list of its block in `config/build/blocks.toml` (PRI-07, with license check). A package under a
weak copyleft license whose files the build uses gets its source archive in `[npm_sources]` of `targets.toml` (REL-04).

## The base image, uv, the sources and SBOM

The base image is `debian:13-slim`, pinned by its index digest (CTR-02); uv comes from its official image, also by
digest. A new project first uses the Aquarium copies and then its own, with the same digests
(`scripts/mirror_images`, SET-08): with GitHub in its own registry, local only and local first as one `.tar` per image
and architecture in `toolchain/images/`, outside Git (another machine keeps its own with `scripts/mirror_images --save`
by the same digests). Before every build those are loaded into Docker and unpacked as OCI layouts,
and the build takes the base image and uv from them under the exact name of the Dockerfile's `FROM`: BuildKit asks the
registry for an image pinned by digest even when Docker holds it, so a loaded image alone would not keep the build
offline. Distributing an image distributes every component of every layer, including GPL
components of the base. Every release therefore carries the source packages of the exact versions in the base image
and of the Debian packages of the group `runtime`, and an SPDX SBOM of the base image per
architecture (REL-04, LIC-05). This follows the usual interpretation of the license obligations and is not legal
advice.

## Releases

A program is delivered three ways: the Dockerfile in the repository, the image in `ghcr.io`, and an image archive
`.tar` per release for offline installation (CTR-14). Images are multi-arch for the chosen architectures (CTR-06).
The toolchain goes with every release as its attachments (REL-01); only the image mirrors and the `toolchain-<date>` of
a project that does not publish are releases of their own, marked as not latest. Every publication needs the owner's
permission (GIT-10).

The release workflow runs its gates and builds on GitHub-hosted runners, or on runners of the project's own named by
the repository variables `RELEASE_RUNNER_X86_64` and `RELEASE_RUNNER_AARCH64` (one label or a JSON list of labels);
checking the tag and publishing always stay on GitHub-hosted runners (REL-07).

## Standards updates

The project records its Aquarium version in `[standards]` of `config/build/targets.toml` (REL-12, REL-13).
`scripts/update_standards` reads the template repository's releases and replaces only template-owned files (the skills,
the pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md` and the chat package); pruned
building blocks, languages and unused AI tool pointers stay removed, and project code is never touched.

| Command | What it does |
| --- | --- |
| `scripts/update_standards check [--include-prerelease] [--force] [--json]` | default command: read-only check against GitHub releases; skips cleanly when offline or when `update_check = false`, names a private template (it needs `GH_TOKEN`, or `gh` signed in on the host reads the newest release), and offers the version that follows the project's own (REL-13) |
| `scripts/update_standards apply [--version <ver>] [--from <path>] [--include-prerelease] [--dry-run]` | verifies every skill's `SHA256SUMS`, replaces template-owned files (never through a link), updates `[standards]` and prints changelog/migration notes (REL-12); takes the next version and refuses one that skips a release; `--from` may lie outside the project |
| `scripts/update_standards decline <version> ...` | records these versions in `[standards].declined` so they are not offered again until a newer one is out (REL-13) |

Standards releases follow SemVer: **major** = code migration needed in existing projects (planned as a milestone of its
own following the migration notes in the release), **minor** = new rules, options or building blocks, **patch** =
clarifications and fixes. The update never changes code: every release that fixes or changes the code of Aquarium
Core, a patch or a minor one too, lists the steps for existing projects under `### Code changes` in its changelog
entry, security fixes marked and first, and the agent carries them out as a step of its own. The agent recommends an
update when one is available; the owner decides.

**Updates go from one version to the next.** Aquarium guarantees only the way from the release directly before. A
project that is several releases behind takes them one after the other, each with its code changes and green gates
before the next; no version is skipped.

## See also

- [architecture.md](architecture.md): the layers, modules and processes the build packs.
- [security.md](security.md): the supply chain in the threat model.
- [installation.md](installation.md): updating a running installation, and the way back.
- [development.md](development.md): the dev container, the gates and the tests.
- [README.md](README.md): every document with one sentence.
