# Build and toolchain

How the image is built, why it brings everything with it, where the build takes its files from, what is archived,
and how it is all kept current.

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
| Self-provided packages | the toolchain release, never the registry (REL-03) | `targets.toml` (`kind = "wheel"`, `kind = "license"`) and `[tool.uv.sources]` in `pyproject.toml` | the SHA-256 in `targets.toml` and `uv.lock`; `LICENSE` (and `NOTICE`, if any) beside the wheel |
| npm packages | the npm registry | `frontend/package.json` and `package-lock.json` | the integrity checksum of every package in the lock file |
| Debian packages | snapshot.debian.org at the time in `[debian_packages]` | the snapshot time and the package groups in `targets.toml` | Debian's signed package index |
| Python (python-build-standalone), Node.js, gitleaks, syft | the vendor's release | version and address in `targets.toml` | the SHA-256 in `targets.toml`, compared with the vendor's own checksums when it was entered |
| Biome | the npm registry, as the npm package `@biomejs/biome` | `package-lock.json` | as every npm package |
| The Playwright browser (dev stage only) | the toolchain release | `targets.toml` | the SHA-256 in `targets.toml` |
| sqlite-multiwriter, built in the stage `native` | its source archive (GitHub's archive of the tag), kept in the toolchain release because the vendor publishes no checksum for it | version and address in `targets.toml` | the SHA-256 in `targets.toml`; at every start, the version of the extension and of SQLite against `[sqlite_multiwriter]` |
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
  them. A security update may skip the wait for its one package (below).
- **One index per kind.** uv knows only PyPI, npm only its registry, apt only the snapshot. A package of the same name
  on another index cannot slip in, and there is no fallback: a source that cannot be reached stops the build.
- **Nothing runs while installing.** npm runs no install scripts, and uv builds no package from source (`no-build`).
- **One set for the license audit.** The licenses are checked for exactly the packages that are locked (LIC-02).
- **The CI resolves nothing.** It builds the same lock files as your computer.

### What is still archived, and why

A source is dependable when it keeps every published version at a fixed address: PyPI, the npm registry,
snapshot.debian.org, nodejs.org, a vendor's release page with checksums. What has no such source is archived in a
toolchain release of the repository (REL-01):

- **The Playwright browser** of the dev stage: its download server makes no promise to keep old builds.
- **The source archive of sqlite-multiwriter**, which the stage `native` builds the SQLite extension from: GitHub makes
  its archive of a tag anew on request and gives no checksum for it, so the archive is kept with its own.
- **What a project adds without a dependable source**, such as a program from a personal server or a self-provided
  package (REL-03).
- **The sources release** with the Debian source packages and SBOMs, because distributing an image brings source
  obligations, whichever way a package entered it (REL-04).

The base image and uv are copied by digest into the project's own registry (SET-08), so that a moved tag or a
deleted image upstream changes nothing.

### Self-provided packages

By exception to installing from PyPI or npm (REL-03), a package may be archived unmodified in the toolchain release
(`from = "release"`) with its license files beside it when a holistic review (adoption, maintainer base, currency and
fit to current versions — age alone is never a reason) meets one of four grounds: (1) no dependable registry or
official download path, (2) uncertain alpha/pre-stable foundation with minimal adoption, (3) unmaintained for at least
three years with no maintained replacement chosen and working only with our glue code, or (4) dubious installers run
during installation. The build takes each entry only from the local toolchain (`[tool.uv.sources]`, no fallback to
the registry), while `pip-audit` still checks every package by name and version. Every package update reviews whether
an exception can return to its registry; a structural test keeps `config/build/targets.toml`, `pyproject.toml` and
this table in agreement.

| Package | Origin & SHA-256 | Reason | License | Glue / wrapper | Date | Exit condition |
| --- | --- | --- | --- | --- | --- | --- |
| `adaptive-concurrency` 0.1.1 | `https://files.pythonhosted.org/packages/7b/09/01e9e52f299563317fc4cdf5d78e70eced9f15811365636ce3a6ed4a9262/adaptive_concurrency-0.1.1-py3-none-any.whl` · `05e598ddb3ebbe443b04d5fc1834b407ef040a382385f0c30e9e9f424507bc3c` | Ground 2: alpha release (`Development Status :: 3 - Alpha`) with single author and minimal adoption | Apache-2.0 (`LICENSE` and `NOTICE` in wheel metadata and beside the wheel in the toolchain release) | `src/app/platform/parallel.py` (`WorkerTuner`) | 2026-11-28 | Return to PyPI once the package reaches a stable release (>= 1.0) with established adoption, or replace it behind `WorkerTuner`. |
| `tinydb-smartcache` 2.0.0 | `https://files.pythonhosted.org/packages/08/c4/2190b0c9a5ed5f9791df94ccc4596982bad46842356af67144597d65db06/tinydb_smartcache-2.0.0-py3-none-any.whl` · `c162fe6c558bb73ff1e6b33b168807ea87063e47e2b85cb9e84c12d4354aa7c8` | Ground 3: unmaintained since 2020-08-25, no maintained replacement chosen, works with TinyDB 4.9 only through our glue code | MIT (`LICENSE` in wheel metadata and beside the wheel in the toolchain release) | `src/app/platform/documents.py` (`DocumentTable`) | 2026-11-28 | Return to PyPI if active maintenance compatible with current TinyDB resumes, or adopt a maintained query-caching alternative. |

### What it costs

- **Rebuilding an old version depends on the registries.** PyPI, npm and snapshot.debian.org keep their versions, but
  an owner can still delete a package, and a vendor can delete a release. Then that one version can no longer be
  built from its commit. Published images stay usable all the same: in `ghcr.io` and as the `.tar` of every release
  (CTR-14).
- **The first build needs the internet** to reach the registries; later builds come from Docker's cache.
- **New versions arrive 5 days late**, unless a security update skips the wait on purpose.
- **Very large files**, such as model weights of several gigabytes, come from their source as well; GitHub cannot
  store files of 2 GiB or more (see the size zones below).

### Why not the usual alternatives

| Alternative | Why not |
| --- | --- |
| Archive every package in releases of the repository | A release holds at most 1000 files, so a growing project needs ever more releases, and every update needs a new release before it builds; projects would update less often. |
| Install the newest versions during the build, without lock files | The result depends on the day of the build, and a replaced or confused package goes unnoticed. |
| An own package mirror or proxy | One more service to run and secure. |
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
| `tool`, `model` | the source archive of sqlite-multiwriter, and programs and model files the project adds without a dependable source (`from = "release"`) | `tools/`, `models/` |
| `wheel`, `license` | unmodified wheels of self-provided packages and their `LICENSE` / `NOTICE` files beside them (`from = "release"`, REL-03) | `wheels/` |
| `source`, `sbom` | source packages and SBOMs for the licenses; never read by the build | `sources/` |

Every file is stored exactly as its vendor delivers it, checked against the checksum the vendor publishes: the GitHub
release for tools and Python, `SHASUMS256.txt` for Node.js, the signed Debian index for source packages. Chrome for
Testing publishes no checksum: the x86-64 file is compared with Google's own copy, and the ARM64 file is recorded when
it is first loaded. A file whose source address did not change must keep its checksum.

### Where it lives

- **Toolchain releases** of the repository: `toolchain-<date>` with the archived files for the build, and
  `toolchain-<date>-sources` with the source packages and SBOMs (REL-01, REL-04). An update release holds only the
  files that changed; every entry in `targets.toml` names the release of its file. Releases are never changed; a new
  version goes into a new release.
- **The local cache `toolchain/`.** Git ignores it except its `README.md` and `.dockerignore`.
  `scripts/update_toolchain fetch` fills it from the releases, with `gh` (private repositories too) or `curl`, and
  loads a damaged file again. For the template that is the browser of this computer's architecture, about 120 MB, and the source archive of
  sqlite-multiwriter, about 3 MB.

### How the build uses it

The `fetch` stage sets the Debian snapshot as apt's only source and stops when it cannot be reached. It loads Python
and checks it with `sha256sum` before anything from it runs; `scripts/fetch_toolchain.py` then loads the tools from
their vendors, checks every file against `targets.toml`, and resolves the Debian package groups with apt against the
base image of the target architecture. uv installs `uv.lock` into two copies of the runtime, without and with the dev
group, and `npm ci` installs `package-lock.json`. All later stages build without network.

The `native` stage installs the group `native` (the C compiler) on top of the runtime packages and builds the SQLite
extension sqlite-multiwriter from its source archive. Only the extension, its license and NOTICE and an SPDX SBOM go
on to `/opt/aquarium/` in the image and the dev stage; the compiler goes nowhere else. The build stops when the
extension needs any library but the C library, and when it and the SQLite of the bundled Python are not the pair
`[sqlite_multiwriter]` names.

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
| `[python]` | Python version, python-build-standalone build and flavour; the modules and paths the runtime image leaves out (`_dbm` with Berkeley DB under the Sleepycat license, the Tk stack; CTR-03) |
| `[base_image]` | Debian release, codename, glibc, the digests, the mirror |
| `[uv]` | the uv image, its version and digest, the mirror |
| `[toolchain]` | the repository that holds the toolchain releases; the architectures the project builds, the only ones whose files are loaded and for which `uv.lock` resolves; `images`, where the images of the build live: `"registry"` (the mirrors) or `"local"` (files in `toolchain/images/`, SET-08) |
| `[tools]` | versions of the bundled programs; the browser follows the Playwright pin of `uv.lock` |
| `[sqlite_multiwriter]` | the version of the SQLite extension, its license, and the SQLite version it was tested with; the start refuses any other pair |
| `[debian_packages]` | the snapshot time and the package groups: `runtime` for the final image, `native` for the compiler of the stage `native`, the others for the dev stage |
| `[vendored.htmx]` | the file committed under `static/vendor/` with its checksum (UI-03) |
| `[npm_sources]` | source archives of npm packages under a weak copyleft license, for the sources release (REL-04) |
| `[[file]]` | one entry per file: `name`, `kind`, `tool`, `arch`, `sha256`, `size`, `source`, `from`, `release` |

`from` says where the build takes the file: `source` (from the vendor in `fetch`), `release` (from the toolchain,
through the local cache) or `sources` (never; for the licenses). An entry without `release` is not uploaded yet.
`update` keeps `from`, also for a new version of the same tool. A file the project adds itself, such as a program
called through a tool adapter, gets an entry of its own tool through `scripts/update_toolchain add`; `update` leaves
it unchanged. Other sections come before the `[[file]]` entries.

## Size zones and files from their source

Every file in `targets.toml` with a dependable source comes from it. A file without one is archived, and where depends
on its size and on whether the project uses GitHub (REL-03). The zones apply per file and per architecture.

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every archived file below 50 MiB and all of them below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the project's toolchain release | local Git |
| Large | a file of 500 MiB or more, or more than 2 GiB of archived files per architecture | the toolchain release or from its source | local Git or from its source |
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

A new package also goes into the list of its block in `config/build/blocks.toml` (`requirements`,
`requirements_dev` or `npm`) and needs a license check (PRI-07, LIC-02). The dev container gets it with its next
start, because `scripts/dev` builds the image again. Dependabot proposes updates of both lock files, with a cooldown
of 5 days; its pull requests build as they are (REL-02).

**Skipping the 5-day wait for one package** (a security update that cannot wait, or another deliberate decision;
record the reason in `records/decisions.md`) uses a one-time command-line switch instead of editing `pyproject.toml`
or `frontend/.npmrc`, so nothing temporary has to be removed later. The lock file pins the chosen version with its
checksums and the build installs from it as it is (`uv sync --frozen`, `npm ci`):

```bash
scripts/dev uv add --exclude-newer-package <name>=false <name>==<version>
scripts/dev uv lock --upgrade-package <name> --exclude-newer-package <name>=false
scripts/dev bash -c 'cd frontend && npm install --save-exact --min-release-age=0 <name>@<version>'
```

### Python, the tools, the browser and the Debian snapshot

| Command | What it does |
| --- | --- |
| `scripts/update_toolchain fetch [--arch x86_64\|aarch64\|all]` | loads missing and damaged archived files from the releases into `toolchain/` (default: this computer's architecture) |
| `scripts/update_toolchain verify [--arch …]` | checks the SHA-256 of every file the build takes from `toolchain/` |
| `scripts/update_toolchain update` | after a new version in `[python]` or `[tools]`, a new Playwright in `uv.lock` or a new snapshot: loads and checks the new files, rewrites their entries in `targets.toml` and the source packages and SBOMs of the sources release, and writes the two license inventories per architecture (LIC-05): `config/build/debian_runtime.toml`, the Debian packages of the image with their licenses, and `config/build/bundled_runtime.toml`, what the runtime wheels and CPython compile in (the Rust crates from each wheel's SBOM, the libraries of a wheel without one from its `[[native_wheel]]` entry in `config/build/licenses.toml`, the libraries in CPython from python-build-standalone's full archive), each with the license files it ships with, equal texts kept once (a crate's from its archive on crates.io, checked against the index's checksum, or from its repository at the fixed commit; a crate of a wheel's own source distribution under the wheel's license files); stops at a compiled wheel without an SBOM or an entry for its version and at a component without a license text; reports a newer Python (QUA-01) |
| `scripts/update_toolchain add --tool <name> --arch <arch> [--kind tool\|model] [--sha256 <hex>] [--from release\|source] <url>` | adds a file the project brings itself, one call per architecture: loads it, checks it against the vendor's SHA-256 (recorded on first download without one) and writes its entry; the stage that needs the file then copies it from `/fetch` |
| `scripts/update_toolchain upload [--confirm]` | uploads the files that are in no release yet; without `--confirm` it only shows what it would upload; an interrupted upload continues on the next run |
| `scripts/mirror_images [--confirm]` | copies the base image and uv by digest into the project's registry (SET-08); with `[toolchain] images = "local"` (the upload of local first, FIN-10) it first points the mirrors at the project's registry and then sets `"registry"` |
| `scripts/mirror_images --save` | local only and local first: keeps each image as one `.tar` per architecture in `toolchain/images/`, with its own index digest (SET-08); `scripts/setup apply` runs it, and it runs again after a new base image or uv and on every other machine of the project, because the `.tar` files stay outside Git |
| `scripts/mirror_images --load` | loads the kept images that Docker lacks and unpacks them as OCI layouts the build takes by the same digest (`toolchain/images/compose.<service>.yaml`); `scripts/update_toolchain fetch` runs it |
| `scripts/prune <block>… [--without-language <code>] [--pointer <tool>] [--template-only] [--dry-run] [--no-lock]`, `scripts/prune --restore <block>… [--from <path>]` | removes building blocks, an interface language, the pointer of an AI tool or the template-only files with everything that belongs to them, and relocks; `--restore` brings them back from the template version in `[standards]` (its tag, or the copy after `--from`, which must carry the same skill checksums); exit 1 while leftovers remain (SET-03, BLK-05) |
| `scripts/licenses generate\|audit\|collect` | writes `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb` from shipped components, audits all licenses against `config/build/licenses.toml`, or collects the image license bundle (LIC-01, LIC-02, LIC-05); reads only the repository and the dev container, and stops when a source is missing or out of date (the Debian inventory, the inventory of what the binaries compile in, the npm packages, the extension's license) |
| `scripts/setup check [--plan records/plan.md]`, `scripts/setup apply [--from-plan records/plan.md] [flags] [--dry-run]` | `check` verifies the start (SET-02) and that every mandatory item of PLN-05 that applies is answered; `apply` carries out steps 2 to 7 of M1-S1 (SET-01): pruning with relocking, program name and the version `0.0.0` (REL-08), the program's command in the examples, decoupling with the archived files in Git or the project's release (SET-07), `LICENSE` with its full text (any other license than the five shipped ones from `--license-file inbox/<file>`), project README, the documents of DOC-03, `AGENTS.md`, `records/`, the notices; the plan is read by its keys, flags win, and `--owner`, `--description` and `--backup-working-data` are always given; `--dry-run` lists every file it would write |
| `scripts/convert prepare --from <template> --target <repo>\|check\|screens` | assists conversions (CNV-01, CNV-05, CNV-06, CNV-11): `prepare` copies template files (with `--template-owned-only` the skills, `AGENTS.md`, the pointers and `records/`) into an existing repository (Way A) without overwriting a file or writing through a link and sets `[standards]`, `check` verifies conversion preconditions and `records/conversion/`, and `screens` builds side-by-side PNG comparisons of old vs. rebuilt UI screens; the folders after `--from` and `--target` count from where the command runs, also outside the project (`scripts/dev --paths`) |
| `scripts/finish check` | the read-only checks of the clean-up in the closing milestone (FIN-01, FIN-06 to FIN-09): building blocks against `records/plan.md` (unused, gone, unverified, used but not planned), the purpose table of the building blocks (STK-02), the structural tests for blocked tools and documentation drift, template leftovers, what stays, TODO and FIXME comments, suggestions left in the plan, the banner, the playground, the inbox, the records; exit 1 while anything is open |
| `scripts/finish blocks [--remove [<block>…]]`, `scripts/finish clean --apply` | remove the blocks the plan does not keep (or the named ones), the reference blocks and the template-only files through `scripts/prune`; `--dry-run` shows what would go |
| `scripts/finish inbox [--delete]` | lists `inbox/` and `inbox/processed/` against `records/inbox-index.md`; `--delete` removes both after the one question to the user (FIN-07) |
| `scripts/finish secrets` | on the host with its `python3` (3.9 or newer; `scripts/finish_secrets.py` uses only the standard library), because the dev container does not see `.secrets/` (SEC-06): mode, Git and Docker ignore, and any secret value that leaked into a file, never printed (FIN-08) |
| `scripts/finish records [--apply] [--variant …]` | checks the records for completeness and credentials; `--apply` takes them out of Git for the GitHub variants of `permissions` (FIN-09) |

After a new version in `targets.toml`:

```bash
scripts/update_toolchain update
scripts/gates full
scripts/update_toolchain upload            # shows what would be published
scripts/update_toolchain upload --confirm  # only with the owner's permission (GIT-10)
```

`update` and the `fetch` stage repeat server errors and lost connections up to eight times; Debian source files fall
back to the security archive and then to Debian's main archives under the same path. On another computer, before new
archived files are uploaded, `scripts/dev` cannot fetch them; `update` then still runs and loads them itself.

## The gates

`scripts/gates` runs the same checks locally and in the CI (QUA-14), in four levels. The code gates run in the dev
container; the image gates need Docker and run on the host.

| Level | When | Budget |
| --- | --- | --- |
| `scripts/gates fast` | before every commit (the pre-commit hook) | ≤ 3 min |
| `scripts/gates check` | after every step | 1–5 min |
| `scripts/gates full` | at the end of a milestone and before a release | ≤ 15 min |
| `scripts/gates mutation` | at the end of a milestone; `--all` before a release and in the closing milestone | – |

**`scripts/gates fast`**, before every commit, runs the hooks of `.pre-commit-config.yaml` on every file, also on files
not yet committed:

| Check | What it finds |
| --- | --- |
| ruff check, ruff format | errors, unsafe calls (`S` rules), style; the format of the Python code |
| Biome | errors and the format of CSS, JavaScript, TypeScript and JSON |
| `scripts/vue.py check` | ESLint with the rules of accessibility and regular expressions, stylelint (tokens only), `vue-tsc`, type coverage, knip and dependency-cruiser (below) |
| mypy strict | types of the Python code |
| import-linter | the dependency rules of the layers (ARC-05, docs/architecture.md) |
| deptry, vulture, typos | declared and imported packages agree, no unused code, no misspellings (below) |
| pytest | the unit, contract and structural tests, in parallel |
| `scripts/current_state.py` | `AGENTS.md` "Current state" keeps its required fields; in the commit hook of a configured project also that the commit updates it (an amend against the commit before; not the first commit, merge, rebase, cherry-pick, revert, or a commit of only `playground/` or `records/`); the gates check only the form (GIT-12, DOC-11) |
| gitleaks | secrets in the files |
| `scripts/api_stability.py` | with oasdiff, a breaking change of the API against the last stable version (docs/api.md, UI-18) | <!-- aquarium:block external-access -->

**`scripts/gates check`** runs the fast gates and then only what the change since the last green `check` or `full` can
break. It compares the files Git would commit now with the state that last passed, which it keeps as a Git tree in
`.git/aquarium/green` (never in the index or a commit); without one it runs everything:

| A change to | adds |
| --- | --- |
| Python code, tests, `config/`, `reference/`, `scripts/`, the Python packages | the integration tests, in parallel, among them Schemathesis against every operation of the API (below); then those marked `heavy`, a few at a time |
| `frontend/` | Vitest for the tests that import a changed file; all of Vitest after a change to its configuration or to `config/frontend/` (tokens, texts) |
| the interface, the web entry point, the kernel, the interface's texts and tokens, the browser tests | the browser tests (`tests/browser/`) |
| the npm packages, `vite.config.ts`, `config/build/`, `config/frontend/`, or a file of the interface that marks a block | the bundle and prune checks of the interface |
| `config/build/`, the packages, `tests/support/blocks.py`, `tests/template/`, or a file that marks a part of `external-access` | in the template only: the program without `external-access`, which keeps nothing of it, and the unit and structural tests of that copy | <!-- aquarium:block external-access --> |
| `config/build/`, `pyproject.toml`, `uv.lock`, `tests/support/blocks.py`, `tests/template/`, or a file that marks a part of `external-connections` | in the template only: the program without `external-connections` (and so without `external-access`), which calls nothing outside, and the unit and structural tests of that copy | <!-- aquarium:block external-connections --> |
| the web entry point, the platform or the processes of `serve` | the web workers under load |
| the Dockerfile, Compose, the packages, the entry points, the processes of `serve`, `tests/e2e/` | the image build, the ldd gate and the end-to-end tests (on the host) |

**`scripts/gates full`**, at the end of a milestone and before a release, runs the fast gates and then, in this
order:

| Stage | What it checks |
| --- | --- |
| every test with coverage, Hypothesis at full strength | in parallel and in a random order; then the tests marked `heavy` (their own `serve` and browser, or a build of the interface) four at a time; then the tests marked `serial` one at a time |
| coverage | at least 90 % of the kernel and of the domain and application layers (QUA-10) |
| Vitest with coverage | the Vue components and modules, with the limits in `vite.config.ts` |
| pip-audit, npm audit | known vulnerabilities of every locked package (SEC-13, docs/security.md) |
| `scripts/licenses.py audit` | license class matrix (LIC-02) for every component, compiled-in ones included, approved weak-copyleft entries, `[[native_wheel]]` entries for the locked versions, and freshness of `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb` (LIC-05, QUA-14) |
| gitleaks over the history, `.secrets/` ignored | secrets in any commit (SEC-06) |
| image build and ldd gate | the image builds; every bundled program finds its libraries (CTR-10) |
| `tests/e2e/run` | the image as it ships: start, volumes, user IDs, read-only, every command |
| `tests/e2e/serve` | `serve` over HTTP: health, cache headers, a stop during a job, large files, the memory emergency mode and the load test (docs/operations.md) |
| `tests/e2e/database` | the relational database gateway against a PostgreSQL server | <!-- aquarium:block external-db -->

**`scripts/gates mutation`** changes the code line by line and checks that a test notices (QUA-11): mutmut for kernel,
domain and application, Stryker for the TypeScript modules (`frontend/stryker.config.json`), each with at least 80 %
of the mutants killed. It takes the files changed since its own last green run (`.git/aquarium/mutation-green`);
`--all` takes every file, which lasts about an hour. Stryker leaves out values computed once at load (`ignoreStatic`);
a module without logic is excluded with a `// Stryker disable` comment that says why.

A gate that fails names the stage. Fix the cause and repeat that stage, not the whole run.

## The tests

pytest runs the tests in the dev container, in a random order, each with a limit of five minutes and without any
connection except to the computer itself (QUA-09).

| Command | What it does |
| --- | --- |
| `scripts/dev pytest tests/unit` | runs a folder, a file or one test |
| `scripts/dev pytest -n auto -m "not serial and not heavy"` | runs the tests in parallel, as the check and full gates do |
| `scripts/dev pytest -n 4 -m heavy` | runs the tests with their own `serve` and browser or a build of the interface, four at a time; the interface is built once for all of them |
| `scripts/dev pytest -m serial` | runs the tests that need the machine or a shared file for themselves, one at a time: web workers under load, the build into the interface's folder, the changed `sw.js` |
| `scripts/dev pytest --randomly-seed=<seed> …` | repeats the order of an earlier run, which names its seed in its first lines |
| `scripts/dev pytest -p no:randomly …` | runs the tests in the order of their files |
| `scripts/dev pytest tests/browser/test_screens.py --update-screenshots` | writes the reference images of the visual comparison anew for this machine's architecture (`tests/browser/screenshots/<architecture>/`), after a change of the look that is meant; look at each before it is committed. A missing reference is written and fails once; an image that differs goes to `frontend/reports/screenshots/` with its changes in red |

A test that only fails in some orders depends on what another test left behind. Run it again with the seed of the
failed run, and fix the test that leaves something behind, not the order.

**Schemathesis** tests the API against its document (UI-18): `tests/integration/test_api_schema.py` generates calls of
every operation of `docs/openapi.json`, valid and invalid, and sends them to the program in-process, signed in as an
administrator. No answer may be a server error, each must match its status code, headers and schema, and invalid
input and a call without the sign-in or with a wrong one must be refused. Each operation is a test of its own
(`-k "dir/job"`); a finding names the call as `curl`. Its settings are in `tests/support/schema_calls.py`: 50 calls per
operation, 200 at full strength; the operations that need the external database at once are left out (the relational
database gateway part of the full gate has one). "Every call the schema allows succeeds" is off: the catalog checks
more than a schema can say (a dry run before `confirm`, `If-Match`, the rules of names and paths).
<!-- aquarium:begin block external-access -->

`tests/integration/test_outside_api_schema.py` calls every operation open from outside the same way, with the token
of an access of the role `operate` instead of the session.
<!-- aquarium:end block external-access -->

Three checks of the fast gates look at the Python code as a whole (QUA-16); each is configured in `pyproject.toml`:

| Command | What it does |
| --- | --- |
| `scripts/dev vulture` | names functions, classes, constants and fields of `src/` and `scripts/` that nothing uses; a use in a test alone does not count. Delete what it finds; what a framework calls by its name goes into `ignore_names`, in the group with its reason |
| `scripts/dev deptry src scripts` | compares the imports with the dependencies of `pyproject.toml`: an import without a dependency, a dependency without an import, a development package in the program |
| `scripts/dev typos` | finds common misspellings in every text file; a word that is right goes into the word list `[tool.typos.default.extend-words]` |

## The app with Vue

`frontend/` holds the Vue sources: `package.json` with exact versions, `package-lock.json` with the integrity checksum
of every package, and the configuration of Vite, TypeScript, ESLint and Vitest. `scripts/vue.py` installs the npm
packages from the npm registry whenever `node_modules` does not match the lock file (`npm ci`, without install
scripts), then runs the command:

| Command | What it does |
| --- | --- |
| `scripts/dev scripts/vue.py build` | builds the app with its page `index.html`, the stylesheet and `icons.svg` into `src/app/entrypoints/web/static/build/vue/`, as the image has them, and writes a Brotli and a gzip copy beside each file they make smaller |
| `scripts/dev scripts/vue.py dev` | starts `serve` and Vite's dev server in front of it, with hot reload, on `http://localhost:5173/`; Ctrl+C ends both |
| `scripts/dev scripts/vue.py check` | ESLint, stylelint, `vue-tsc`, type coverage, knip and dependency-cruiser; part of the fast gates, and of a commit that changes `frontend/`. knip leaves out `axe-core` (`knip.json`): the browser tests load it from `node_modules`, no frontend code imports it |
| `scripts/dev scripts/vue.py test` | Vitest with coverage; fails below the limits in `vite.config.ts` (QUA-10); part of the full gates |
| `scripts/dev scripts/vue.py related [<file>…]` | Vitest without coverage, only the tests that import one of the files (paths below `frontend/`), all without files; part of the check gates |
| `scripts/dev scripts/vue.py mutation [<file>…]` | Stryker changes the TypeScript modules line by line and runs the tests that cover the line, only the given modules if named; fails below the limit in `frontend/stryker.config.json` (QUA-11); part of the mutation gates |
| `scripts/dev scripts/vue.py treemap` | builds once more and draws `frontend/reports/treemap.html`: which package takes how much of which built file |
| `scripts/dev scripts/vue.py audit` | `npm audit`: known vulnerabilities of every locked package, except those `config/build/audit_exceptions.toml` accepts (`docs/security.md`); part of the full gates (SEC-13) |

The build writes every file with a content hash in its name and lists them in `.vite/manifest.json`; Django links
the stylesheet, `icons.svg` and the pages' script from there, serves the app's page `index.html` (built from
`frontend/index.html`, which links the app's files itself) for every address below `/app/`, and serves the hashed
files with
`Cache-Control: max-age=315360000, public, immutable`, so browsers keep them until a new build changes the name.
The stylesheet is built from Sass (`frontend/src/styles/site.scss`): Tabler's Sass from the package `@tabler/core`,
with the Bootstrap 5.3 it ships, then BootstrapVueNext's few rules and the template's own partials.
`frontend/build/tokens.ts` turns the tokens of `config/frontend/ui.json` into a Sass module (`aquarium:tokens`) and
checks them as the program's start check does; `frontend/src/styles/_config.scss` sets Tabler's and Bootstrap's
variables from it before they are compiled. `frontend/src/styles/_tabler.scss` lists the parts of Tabler that are
used, `_utilities.scss` the utilities that stay (spacing, alignment, grid). `frontend/build/styles.ts` gives every
custom property that is not a token Bootstrap's prefix `--bs-`, repeats the dark mode for a device set to dark, and
removes Tabler's theme switches. The stylesheet is built for browsers with `light-dark()` (`cssTarget` in
`vite.config.ts`: Chrome and Edge 123, Firefox 120, Safari 17.5, all since 2024), so that a part of the page with a
colour mode of its own, such as a dark pane in a light page, gets its own colours for fields and surfaces.
`frontend/tests/build/classes.test.ts` checks that every class of the Vue components
and the Django pages exists in the stylesheet. Tabler's documentation of the loaded parts, for the version in the
lock file, is in `docs/reference/tabler/`. Geist and Geist Mono come from `@fontsource-variable`, Latin only. Images
in the stylesheet become files of their own (`frontend/build/data-urls.ts`), because the content security policy
refuses `data:` addresses. `icons.svg` holds the Lucide icons that the page templates name with
`{% icon "name" %}` (`frontend/build/icons.ts`). The app takes the texts under `offline` of every i18n file into its
build (`frontend/src/app/connection.ts`): it needs them to say that the program cannot be reached, when the API
cannot deliver texts. The program's icon is `config/frontend/icon.svg`, served as `/icon.svg` on every page, and as `/icon-alert.svg`
with a red dot in the colour of errors, the tab's icon after one of the user's jobs failed.

After Vite, `build` compresses every file of the build with Brotli and gzip (`.br` and `.gz` beside it, kept only when
at least 5% smaller; pictures other than SVG, fonts and archives are left as they are). WhiteNoise sends Brotli, else
gzip, as the browser accepts, with `Content-Encoding` and `Vary: Accept-Encoding`, and the file itself to any other browser, so a request
costs no compression. The image's `build` stage compresses `static/vendor/` (htmx) the same way.

Only a build in the dev container holds the workbench `/app/styleguide` and its development packages (Faker, Color.js):
`vite.config.ts` sets `__WORKBENCH__` from `AQUARIUM_DEV_CONTAINER`, and the image's `frontend` stage builds without
it. Faker and Color.js get chunks of their own, which only the workbench loads.
<!-- aquarium:begin block installable-app -->

With the installable app, `frontend/build/installable-app.ts` adds the service worker, which vite-plugin-pwa writes with
Workbox as `sw.js` into the build: it lists the hashed files of the app and its page, which it keeps, and nothing
else; Django serves it as `/app/sw.js`, so that its scope is the app. The same plugin puts the links to the manifest
and the home screen icon and the frame's colour in light and dark into the app's page. Django writes the manifest
itself (`/manifest.webmanifest`) from the program's name, its texts and `ui.json`. The PNG icons in
`config/frontend/app-icons/` are drawn from `icon.svg` by `scripts/dev python scripts/app_icons.py`, with the dev
container's Chromium; run it after every change of the icon and commit the PNGs. `dev` runs without a service worker,
because its files change with every save; to try the service worker, run `build` and open the program over
`localhost`.
<!-- aquarium:end block installable-app -->

`dev` is the one way to work on the interface: Vite answers its own files under `/static/build/vue/` and the app's
page under `/app/`, and passes every other address to `serve`, so pages, API, cookie and CSRF work as in production,
on one origin. `scripts/dev`
publishes the port on the host's `127.0.0.1` only; an editor's dev container forwards it. Only in development mode,
and only for pages that come through the dev server, Django links its sources and allows inline styles and `data:`
images, which the dev server needs. The data of this `serve` lives in the dev container and is gone with it; set up
the first user with the code from its log. To see the result exactly as in the image, run `build` and open the
program without the dev server.

The Dockerfile installs the same lock file in its `fetch` stage and runs the same build in a stage of its own,
`frontend`, without network; only the built files go on to `build`, so Node.js, `node_modules` and the sources never
reach the image, and a change of the Python sources does not build the frontend again. The build is never committed;
without it the pages show what the server renders.
The app lives under `/app/`: the server answers every address below it with the same page, and Vue Router shows the
view. The page holds no data; the app reads the session and the texts from the API (`docs/api.md`).
A new npm package is added with `npm install --save-exact` as shown above and goes into the `npm` list of its block in
`config/build/blocks.toml` (PRI-07, with license check). A package under a weak copyleft license whose files the build
uses gets its source archive in `[npm_sources]` of `targets.toml` (REL-04).

## The base image, uv, the sources and SBOM

The base image is `debian:13-slim`, pinned by its index digest (CTR-02); uv comes from its official image, also by
digest. A new project first uses the Aquarium copies and then its own, with the same digests
(`scripts/mirror_images`, SET-08): with GitHub in its own registry, local only and local first as one `.tar` per image
and architecture in `toolchain/images/`, outside Git (another machine keeps its own with `scripts/mirror_images --save`
by the same digests). Before every build those are loaded into Docker and unpacked as OCI layouts,
and the build takes the base image and uv from them under the exact name of the Dockerfile's `FROM`: BuildKit asks the
registry for an image pinned by digest even when Docker holds it, so a loaded image alone would not keep the build
offline. Distributing an image distributes every component of every layer, including GPL
components of the base. The sources release therefore contains the source packages of the exact versions in the base
image and of the Debian packages the build installs from the snapshot, and an SPDX SBOM of the base image per
architecture (REL-04, LIC-05). This follows the usual interpretation of the license obligations and is not legal
advice.

## Releases

A program is delivered three ways: the Dockerfile in the repository, the image in `ghcr.io`, and an image archive
`.tar` per release for offline installation (CTR-14). Images are multi-arch for the chosen architectures (CTR-06).
Toolchain releases and the image mirrors are separate from program releases and are marked as not latest. Every
publication needs the owner's permission (GIT-10).

## Standards updates

The project records its Aquarium version in `[standards]` of `config/build/targets.toml` (REL-12, REL-13).
`scripts/update_standards` reads the template repository's releases and replaces only template-owned files (the skills,
the pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md` and the chat package); pruned
building blocks, languages and unused AI tool pointers stay removed, and project code is never touched.

| Command | What it does |
| --- | --- |
| `scripts/update_standards check [--include-prerelease] [--force] [--json]` | default command: read-only check against GitHub releases; skips cleanly when offline or when `update_check = false`, names a private template (it needs `GH_TOKEN`), and offers the newest version that is not declined (REL-13) |
| `scripts/update_standards apply [--version <ver>] [--from <path>] [--include-prerelease] [--dry-run]` | verifies every skill's `SHA256SUMS`, replaces template-owned files (never through a link), updates `[standards]` and prints changelog/migration notes (REL-12); without `--version` never a declined version; `--from` may lie outside the project |
| `scripts/update_standards decline <version>` | records exactly this version in `[standards].declined` so it is not offered again (REL-13) |

Standards releases follow SemVer: **major** = code migration needed in existing projects (planned as a milestone of its
own following the migration notes in the release), **minor** = new rules, options or building blocks, **patch** =
clarifications and fixes. The agent recommends an update when one is available; the owner decides.
