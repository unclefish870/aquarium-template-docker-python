# Build and toolchain

How the image is built, why it brings everything with it, where the files it is built from live, and how they are
kept current.

## Why Aquarium bundles everything

The image contains everything the program needs, and the build installs only from a fixed set of files with known
checksums, the toolchain. That is unusual: most projects install from PyPI and other package indexes while they
build. The reasons come in three levels, followed by the costs.

### What you get: a finished image

- **It starts in seconds.** Nothing is downloaded or compiled at start; large libraries are already in place.
- **Its parts were tested together.** System libraries and Python packages are fixed and were tested as one set.
- **It runs offline.** The container never downloads anything, at start or at runtime, model files included.
- **Nothing unpredictable happens at start.** The program files are read-only (CTR-07); what runs is what was tested.

You never install anything for the program: no `pip install`, no system package, no setup script (PRI-15).

### Why the build installs only from the toolchain

- **Reproducible.** The same commit builds the same image years later, offline, because every file is archived with
  its SHA-256 and every build stage after `fetch` runs without network (CTR-04, CTR-05).
- **Supply chain.** Version pins do not protect against a malicious new release of a package or against a package of
  the same name from the wrong index. The toolchain changes only through a reviewed update, never during a build.
- **Availability.** Sources move or disappear: download pages change, projects change hands, packages are yanked. A
  toolchain release keeps every file the build needs (REL-01).
- **One set for the license audit.** The licenses are checked for exactly the files that are built in (LIC-02).
- **Old versions stay buildable.** Toolchain releases are never changed or overwritten.
- **The CI resolves nothing.** It builds from the same files as your computer.

### Why not the usual alternatives

| Alternative | Why not |
| --- | --- |
| A lock file with hashes | Proves that a file is genuine, not that it is still available. |
| An own package mirror or proxy | One more service to run and secure. |
| Git LFS | Not available for GitHub template repositories, and its quotas limit downloads. |
| Everything in the repository | GitHub's file size limits, and every clone becomes slow. |

### What it costs

- **Storage and upkeep.** Every new version of a package means new files in a new toolchain release
  (`scripts/update_toolchain`). Dependabot reports updates; its pull requests stay red until the toolchain is updated
  (REL-02).
- **A large first download.** The template's own toolchain holds about 1.2 GB for both architectures (about 0.6 GB
  for one), plus about 0.9 GB of source packages that only the license obligations need. A developer loads only
  their own architecture, once; the build caches it.
- **Very large files.** For packages or model files of several gigabytes, archiving every version costs more than it
  is worth to some users, and GitHub cannot store files of 2 GiB or more at all. Above a threshold such files may come
  directly from their source instead (see the size zones below).

### Incidents that show the risk

- **ultralytics, December 2024.** Attackers compromised the project's GitHub Actions workflows, including a poisoned
  build cache, and published versions 8.3.41 and 8.3.42 with a cryptocurrency miner to PyPI; versions 8.3.45 and
  8.3.46 followed through a PyPI API token that had not been revoked. Anyone installing the newest version during the
  build received the miner. Source: [PyPI blog](https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/).
- **PyTorch nightly, 25 to 30 December 2022.** A package named `torchtriton` on PyPI took precedence over the
  dependency of the same name on PyTorch's own index; it read SSH keys and files and sent them away. Pins on the
  PyTorch package did not help. Source:
  [PyTorch blog](https://pytorch.org/blog/compromised-nightly-dependency/).
- **python-build-standalone, December 2024.** The project that supplies the Python runtime moved from its author to
  Astral; its repository is now `astral-sh/python-build-standalone`. Nothing went wrong, but every download address
  changed. Sources:
  [Gregory Szorc](https://gregoryszorc.com/blog/2024/12/03/transferring-python-build-standalone-stewardship-to-astral/),
  [Astral](https://astral.sh/blog/python-build-standalone).

## The toolchain

### What it contains

| Kind | Content | Folder |
| --- | --- | --- |
| `python` | Python from python-build-standalone, per architecture (CTR-03) | `python/` |
| `wheel` | Python packages for runtime and development, per architecture where needed | `wheels/` |
| `tool` | bundled programs such as gitleaks, syft, Biome, Node.js | `tools/` |
| `browser` | the Chrome Headless Shell for Playwright | `browsers/` |
| `deb` | Debian packages the base image lacks: the group `runtime` for the final image (CA certificates), the others for the dev stage only (git, the browser's libraries) | `debs/` |
| `npm` | the npm packages of `frontend/package-lock.json`, only those that install on Linux with glibc | `npm/` |
| `model` | model files, if the program has any | `models/` |
| `source`, `sbom` | source packages and SBOMs for the licenses; never read by the build | `sources/` |

Every file is stored exactly as its vendor delivers it, checked against the checksum the vendor publishes: PyPI for
wheels, the GitHub release for tools and Python, `SHASUMS256.txt` for Node.js, the signed Debian index for packages and
sources, the integrity values of the lock file for npm packages. Chrome for Testing publishes no checksum: the x86-64
file is compared with Google's own copy, and the ARM64 file is recorded when it is first loaded. A file whose source
address did not change must keep its checksum.

### Where it lives

- **Toolchain releases** of the repository: `toolchain-<date>` with the files for the build, and
  `toolchain-<date>-sources` with the source packages and SBOMs (REL-01, REL-04). A release holds at most 1000 files,
  which is why they are separate. An update release holds only the files that changed; every entry in
  `targets.toml` names the release of its file. Releases are never changed; a new version goes into a new release.
- **The local cache `toolchain/`.** Git ignores it except its `README.md` and `.dockerignore`.
  `scripts/update_toolchain fetch` fills it from the releases, with `gh` (private repositories too) or `curl`, and
  loads a damaged file again.

### How the build uses it

The Dockerfile reads `toolchain/` as the named build context `toolchain`; its `.dockerignore` keeps the source
packages out, because the build never reads them. The `fetch` stage checks every file of the target architecture
against `targets.toml` and stops when files are missing or damaged, naming all of them. Only `fetch` may reach the
network, for files taken directly from their source. All later stages build without network (CTR-04).

```bash
docker buildx build --build-context toolchain=toolchain --target runtime .
```

`compose.yaml`, `compose.dev.yaml`, `scripts/dev` and `scripts/gates` pass the context themselves, and `scripts/dev`
runs `scripts/update_toolchain fetch` before every build.

## `config/build/targets.toml`

The single source for versions, checksums and sources of everything the build uses (PRI-13). Written by
`scripts/update_toolchain`, read by the Dockerfile, the scripts and the structural tests.

| Section | Content |
| --- | --- |
| `[standards]` | the Aquarium version the project is built with (REL-12) |
| `[python]` | Python version, python-build-standalone build and flavour |
| `[base_image]` | Debian release, codename, glibc, the digests, the mirror |
| `[toolchain]` | the repository that holds the toolchain releases; the architectures the project builds, the only ones whose files are loaded |
| `[tools]` | versions of the bundled programs; the browser follows the Playwright pin |
| `[debian_packages]` | snapshot time and the package groups (`runtime` for the final image, the others per tool) |
| `[[file]]` | one entry per file: `name`, `kind`, `tool`, `arch`, `sha256`, `size`, `source`, `from`, `release` |

`from` says where the build takes the file: `release` (the toolchain, through the local cache), `source` (directly
from its source in `fetch`, large zones only) or `sources` (never; for the licenses). An entry without `release` is
not uploaded yet. `update` keeps `from`, also for a new version of the same package or tool. A file the project adds
itself, such as a program called through a tool adapter, gets an entry of its own tool through
`scripts/update_toolchain add`; `update` leaves it unchanged. Other sections come before the `[[file]]` entries.

## Size zones and files directly from their source

Where a file of the project's toolchain lives depends on its size and on whether the project uses GitHub (REL-03).
The zones apply per file and per architecture.

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every file below 50 MiB and the whole set below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the project's toolchain release | local Git |
| Large | a file of 500 MiB or more, or more than 2 GiB of additional packages per architecture | the toolchain release or directly from the source | local Git or directly from the source |
| Very large | a file of 2 GiB or more | only directly from the source, or a GPU vendor image that contains it | directly from the source |

**Directly from the source** means: only in the `fetch` stage, always with SHA-256 and source in `targets.toml`, never
at container start. The archive guarantee is lost: if the source disappears, that version can no longer be rebuilt,
though images already published remain. The choice is recorded as an ADR. Model files follow the same zones.

## Keeping the toolchain current

All commands run on the host; parts that need Python run in the dev container by themselves.

| Command | What it does |
| --- | --- |
| `scripts/update_toolchain fetch [--arch x86_64\|aarch64\|all]` | loads missing and damaged files from the releases into `toolchain/` (default: this computer's architecture) |
| `scripts/update_toolchain verify [--arch …]` | checks the SHA-256 of every file the build takes from `toolchain/` |
| `scripts/update_toolchain update` | brings the toolchain to the pins and versions: wheels, tools, Python, the browser, npm packages, Debian packages, sources and SBOMs; rewrites `requirements*.txt`, `frontend/package-lock.json` and `targets.toml`; reports a newer Python (QUA-01) |
| `scripts/update_toolchain add --tool <name> --arch <arch> [--kind tool\|model] [--sha256 <hex>] [--from release\|source] <url>` | adds a file the project brings itself, one call per architecture: loads it, checks it against the vendor's SHA-256 (recorded on first download without one) and writes its entry; the stage that needs the file then copies it from `/fetch` |
| `scripts/update_toolchain upload [--confirm]` | uploads the files that are in no release yet; without `--confirm` it only shows what it would upload; an interrupted upload continues on the next run |
| `scripts/mirror_base_image [--confirm]` | copies the base image by digest into the project's registry (SET-08) |

After a Dependabot pull request or a new pin:

```bash
scripts/update_toolchain update
scripts/gates full
scripts/update_toolchain upload            # shows what would be published
scripts/update_toolchain upload --confirm  # only with the owner's permission (GIT-10)
```

`update` resolves every requirements file completely and offline before it writes anything; a missing dependency
stops it with the package's name. `update` and the `fetch` stage repeat server errors and lost connections up to
eight times; Debian files fall back to the security archive and then to Debian's main archives under the same path. On another computer, before the new
files are uploaded, `scripts/dev` cannot fetch them; `update` then still runs and loads them itself.

## The app with Vue

`frontend/` holds the Vue sources: `package.json` with exact versions, `package-lock.json` with the integrity checksum
of every package, and the configuration of Vite, TypeScript, ESLint and Vitest. `scripts/vue.py` installs the npm
packages offline from `toolchain/npm/` whenever `node_modules` does not match the lock file (`npm ci --offline`,
without install scripts), then runs the command:

| Command | What it does |
| --- | --- |
| `scripts/dev scripts/vue.py build` | builds the app with its page `index.html`, the stylesheet and `icons.svg` into `src/app/entrypoints/web/static/build/vue/`, as the image has them |
| `scripts/dev scripts/vue.py dev` | starts `serve` and Vite's dev server in front of it, with hot reload, on `http://localhost:5173/`; Ctrl+C ends both |
| `scripts/dev scripts/vue.py check` | ESLint and `vue-tsc`; part of the fast gates, and of a commit that changes `frontend/` |
| `scripts/dev scripts/vue.py test` | Vitest; part of the full gates |
| `scripts/dev scripts/vue.py audit` | `npm audit`: known vulnerabilities of every locked package, except those `config/build/audit-exceptions.toml` accepts (`docs/security.md`); part of the full gates (SEC-13), the one command that asks the registry |

The build writes every file with a content hash in its name and lists them in `.vite/manifest.json`; Django links
the stylesheet, `icons.svg` and the pages' script from there, serves the app's page `index.html` (built from
`frontend/index.html`, which links the app's files itself) for every address below `/app/`, and serves the hashed
files with
`Cache-Control: max-age=315360000, public, immutable`, so browsers keep them until a new build changes the name.
The stylesheet is Bootstrap 5.3 built from Sass (`frontend/src/styles/`): `frontend/build/tokens.ts` turns the tokens
of `config/frontend/ui.json` into Bootstrap's Sass variables before Bootstrap is compiled, and checks them as the
program's start check does; `frontend/build/styles.ts` lists the Bootstrap parts and utilities that are used.
Bootstrap's images in the stylesheet become files of their own (`frontend/build/data-urls.ts`), because the content
security policy refuses `data:` addresses. `icons.svg` holds the Lucide icons that the page templates name with
`{% icon "name" %}` (`frontend/build/icons.ts`). The app takes the texts under `offline` of every i18n file into its
build (`frontend/src/app/connection.ts`): it needs them to say that the program cannot be reached, when the API
cannot deliver texts. The program's icon is `config/frontend/icon.svg`, served as `/icon.svg` on every page.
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
the first account with the code from its log. To see the result exactly as in the image, run `build` and open the
program without the dev server.

The Dockerfile runs the same build in a stage of its own, `frontend`, with Node.js and the npm packages from `fetch`;
only the built files go on to `build`, so Node.js, `node_modules` and the sources never reach the image, and a change of
the Python sources does not build the frontend again. The build is never committed; without it the pages show what the
server renders.
The app lives under `/app/`: the server answers every address below it with the same page, and Vue Router shows the
view. The page holds no data; the app reads the session and the texts from the API (`docs/api.md`).
A new npm package goes into `package.json` with an exact version and into the `npm` list of its block in
`config/build/blocks.toml`; then `scripts/update_toolchain update` brings the lock file up to date and loads the
packages (PRI-07, with license check). If a download or check fails, the old lock file is put back. A package under a
weak copyleft license whose files are in the toolchain release gets its source archive in `[npm_sources]` of
`targets.toml` (REL-04).

## The base image, its sources and SBOM

The base image is `debian:13-slim`, pinned by its index digest (CTR-02). A new project first uses the
Aquarium copy and then its own, with the same digest (SET-08). Distributing an image distributes every component of
every layer, including GPL components of the base. The sources release therefore contains the source packages of the
exact versions in the base image and in the Debian packages of the toolchain, and an SPDX SBOM of the base image per
architecture (REL-04, LIC-05). This follows the usual interpretation of the license obligations and is not legal
advice.

## Releases

A program is delivered three ways: the Dockerfile in the repository, the image in `ghcr.io`, and an image archive
`.tar` per release for offline installation (CTR-14). Images are multi-arch for the chosen architectures (CTR-06).
Toolchain releases and the base image mirror are separate from program releases and are marked as not latest. Every
publication needs the owner's permission (GIT-10).

## Standards updates

The project records its Aquarium version in `[standards]`. `scripts/update_standards` fetches newer versions of the
rules from the template repository and replaces only template-owned files; pruned blocks stay pruned (REL-12). The
agent recommends an update when one is available; the owner decides.
