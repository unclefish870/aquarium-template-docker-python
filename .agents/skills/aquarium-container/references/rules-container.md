# Container (CTR)

Aquarium programs run exclusively as Docker containers. This file covers the platform prerequisite, the base image,
the build, the development container, the deployment targets and the delivery. Load it for the setup step, the build
infrastructure and every release.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CTR-01 Platform prerequisite: a Linux environment with Docker

**Rule.** Aquarium builds Linux containers and ships only Linux files: the Debian base, Python, wheels and programs for
x86-64 and ARM64. Docker needs a Linux kernel. The user therefore provides a Linux environment:

| Host | Linux environment |
| --- | --- |
| Linux | nothing more |
| Windows | WSL2 |
| macOS | a Linux VM |

On the host only Docker (with buildx) and Git are needed; development runs in the container on every host (CTR-11).
A `python3` of 3.9 or newer on the host is optional: the post-edit hooks of the agent tools and the `commit-msg` hook
use it when it is there, and otherwise skip or run in the dev container; only `scripts/finish secrets` needs it, as
`.secrets/` is hidden in the container (SEC-06).

The host scripts (every Bash script in `scripts/`, the Git hooks, `tests/e2e/`) run in the host's own bash, on macOS
bash 3.2 with the BSD tools: nothing newer than bash 3.2 (no `mapfile`, associative arrays, case conversions or
`[[ -v ]]`), an array that may be empty expanded as `${name[@]+"${name[@]}"}` (bash 3.2 ends on an empty one under
`set -u`), no option only GNU's tools know (`sed -i`, `realpath`, `date -d`, `stat -c`, `grep -P`) outside a container;
`tests/structure/test_host_scripts.py` holds them to it. Under SELinux the dev container's project mount carries `:z`.

The agent may help set up the platform; system-wide installations, for example with Homebrew, happen only with the
user's explicit consent (AUT-09).

**macOS.** Which Linux VM to use is a preference (PRI-09): the agent presents the options as equals, each with a short
explanation, its license and its consequences, and marks none.

| Model | Options |
| --- | --- |
| VM in the background: Docker commands run on macOS, the tool manages the VM | Colima (MIT, free for everyone, Docker Engine), Docker Desktop (proprietary; free only for personal use, education, non-commercial open source and small businesses), OrbStack (proprietary; free only for personal use and non-commercial education), Rancher Desktop (Apache-2.0, with the `dockerd` engine) |
| Full Linux VM, the counterpart to WSL2 | UTM (Apache-2.0), Parallels Desktop (proprietary, paid), VMware Fusion (proprietary, free); the editor connects with VS Code Remote-SSH |

If a Docker solution is already set up on the Mac, the agent does not ask (a fact); it only points out that
solution's license as the table states it; `docs/installation.md` takes the license notes from this table.

**Documentation.** README and `docs/installation.md` state the Linux environment per host system and the license note
on Docker Desktop (Docker Engine itself is open source). `docs/development.md` names the macOS pitfalls: Apple Silicon
is ARM64 and runs x86-64 images only emulated; the macOS file system does not distinguish upper and lower case by
default (a structural test forbids paths that differ only in case, QUA-13); the VM needs enough CPU, memory and disk
for builds; bind mounts should use `virtiofs`. With Colima that means `--vm-type vz --mount-type virtiofs`,
`--vz-rosetta` for x86-64 images, and more CPU and memory than its defaults. Editor ways: VS Code "Dev Containers",
JetBrains dev containers, otherwise `scripts/dev`.

**Why.** One platform for development, build and operation removes the "works on my machine" class of problems. The
Linux environment runs the same images that the NAS runs. Naming it plainly saves macOS and Windows users from
discovering it through a failed build.

**Rejected alternatives.** "Native development on Windows or macOS": every host would differ from the build and the
target. "Recommend one macOS solution": licenses, costs and working styles differ, and which fits depends on the
user's situation. "Support Podman as an equal target": possible later as a project decision; the rules and tests
are written for Docker.

**Applies when.** Always; the macOS part when the host is a Mac.

---

## CTR-02 Base image: `debian:13-slim` by digest

**Rule.** Every stage of the Dockerfile builds on the official `debian:13-slim` image, pinned by digest in
`config/build/targets.toml`. What the slim image lacks and the program needs (for example the CA certificates) comes as
Debian packages from a fixed Debian snapshot (CTR-05). uv, which installs the Python packages, comes from its official
image, also by digest (`[uv]` in `targets.toml`). A new project first uses the Aquarium mirrors and then its own copies
(SET-08). This is an owner decision.

**Why.** A small, very stable base with long security support, the base of most official language images, supported
by Playwright for the browser tests. Python does not come from the distribution (CTR-03), so the base only has to
provide a C library, a few system packages and a shell for the bundled tools and the health check.

**Rejected alternatives.** "Ubuntu LTS": larger, and nothing the template needs is missing from Debian. "The official
`python` image": Python would come from a second source and be tied to the image's release (CTR-03). "Alpine": musl
would double the build matrix for compiled packages and tools. "scratch or distroless": no C library or shell for the
bundled tools and the health check.

---

## CTR-03 Runtime: python-build-standalone

**Rule.** Python comes from python-build-standalone, the version pinned in `targets.toml` (QUA-01), one archive per
architecture, loaded from the vendor's release in the `fetch` stage and checked against its SHA-256 in `targets.toml`.
The distribution's `python3` is not used. The runtime image leaves out what a server program never uses and what would
bind it: the parts `[python] leave_out_modules` and `leave_out_paths` name (`_dbm` with Berkeley DB under the
Sleepycat license, which obliges every program that uses it to publish its source, and the Tk stack); a name that
matches nothing stops the build. `dbm.sqlite3` and `dbm.dumb` stay, and the dev image keeps everything.

**Why.** The exact Python version is independent of the Debian release, new versions are available immediately, and
the runtime contains no GPL or source-binding components (libedit instead of readline, `_gdbm` disabled, `_dbm` left
out).

**Rejected alternatives.** "Debian's `python3`": the version is tied to the Debian release and lags behind. "The
official `python` Docker image": Python would be tied to the image's release, and the build would need a second way to
provide it.

---

## CTR-04 Multi-stage Dockerfile; only `fetch` has network, the runtime stage only copies

**Rule.** The Dockerfile has these stages:

| Stage | Does |
| --- | --- |
| `uv` | uv from its official image by digest (CTR-02); later stages copy only its binary |
| `toolchain` | the local toolchain folder as a build context (`additional_contexts`), from which `fetch` takes the files without a dependable source (REL-01) |
| `fetch` | the only stage with network: loads Python and the tools from their vendors and checks each SHA-256, installs the Python packages of `uv.lock` with uv into two copies of the runtime (without and with the dev group), installs the npm packages of `package-lock.json` with `npm ci`, loads the Debian packages from the fixed snapshot with apt, and takes the few files without a dependable source from the local toolchain (REL-01), which `scripts/dev` fills before every build; very large packages and model files come from their source (REL-03) |
| `system` | the base image with the Debian runtime packages, installed with `dpkg` (CTR-05) |
| `native` | `system` with the C compiler, which builds the SQLite extensions for the target architecture, without network: Aquarium's own scratchvfs (DAT-08) from `src/native/`, and a third-party extension from its source archive, with a patch from `config/build/patches/` when it has one (STK-08); only the extensions, the license, NOTICE and note of the change of each third-party one and an SPDX SBOM of each go on, the compiler never reaches the image or the dev stage, and an extension may need nothing but the C library (ldd gate, CTR-10) |
| `deps` | `system` with the runtime and the runtime packages from `fetch` |
| `frontend` | builds the Vue app, the stylesheet and `icons.svg` with Node.js and the npm packages from `fetch`; only the built files with hashed names and the manifest go on (UI-10) |
| `build` | precompiles bytecode, builds the reference database, takes the built frontend files and the extensions from `native`, and removes pip |
| `dev` | `system` with the runtime that has the dev group, the extensions from `native`, uv, the tools, the other Debian packages and the browser; used by the dev container (CTR-11) |
| `runtime` | the final image: only `COPY` from earlier stages, the non-root user, `HEALTHCHECK` for web containers |

Only `fetch` may reach the network; every later stage builds with the network disabled and installs only what `fetch`
loaded and checked. The final image contains no pip, no uv, no compiler and no curl, and it never downloads anything at
start or at runtime, model files included.

**Why.** Separating fetching from building puts every contact with the outside into one stage, where everything is
checked against the lock files and `targets.toml`; a final stage that only copies ships nothing that was needed only
for building. The full reasoning is in `docs/build.md` ("Why the image brings everything", PRI-15).

**Rejected alternatives.** "One stage with cleanup at the end": the removed tools stay in earlier layers. "Install each
package in the stage that uses it": every such stage would need the network, and the places where the build could take
in something unchecked would multiply.

---

## CTR-05 Install only what is pinned and checked, after a waiting time

**Rule.** Everything the build installs is pinned in the repository and checked before it is used:

| What | Source | Pinned and checked by |
| --- | --- | --- |
| Python packages | PyPI, the only index; a self-provided package from the attachments of the release (REL-03) | `uv.lock` with the SHA-256 of every file; `uv sync --frozen`, only wheels (`no-build`) |
| npm packages | the npm registry | `frontend/package-lock.json` with the integrity checksum of every package; `npm ci` without install scripts (UI-10) |
| Debian packages | the Debian snapshot archive (main and security) at the point in time of `[debian_packages]` in `targets.toml` | apt with Debian's signed package index; installed later with `dpkg`, without network |
| Python, Node.js and the tools | the vendor's release | version, address and SHA-256 per architecture in `targets.toml` |
| Files without a dependable source, such as the Playwright browser and self-provided packages (REL-03) | the attachments of the release (REL-01) | SHA-256 in `targets.toml` |
| Base image and uv | their official images, mirrored (SET-08) | digest (CTR-02) |

- **Waiting time.** A package that is added or updated takes only versions published at least 5 days earlier:
  `exclude-newer = "5 days"` in `[tool.uv]` of `pyproject.toml` and `min-release-age=5` in `frontend/.npmrc`. The lock
  files themselves are installed as they are (`uv sync --frozen`, `npm ci`).
- **A security fix never waits.** When the npm audit, pip-audit or a Dependabot alert names an advisory, of any
  severity, for a package in a lock file, that package is updated at once to the smallest version that fixes it,
  without the waiting time, on its own and without other updates (REL-02); its checksums, the audits, the license audit
  and the tests apply as always. The wait is skipped for that package with a one-time command-line switch: `uv add` or
  `uv lock --upgrade-package <name>` with `--exclude-newer-package <name>=false`; npm `npm install --save-exact
  <name>@<version> --min-release-age=0`, or for a package only the lock file names `npm update <name>
  --package-lock-only --min-release-age=0`. Never by leaving a temporary exception in `pyproject.toml` or
  `frontend/.npmrc`. Any other decision to skip the wait for one package goes the same way, with its reason in
  `records/decisions.md`.
- **No fallback.** The snapshot is apt's only source, uv uses only PyPI (and for a self-provided package only its
  file of the release's attachments, through `[tool.uv.sources]`, REL-03) and npm only its registry. A source that cannot
  be reached stops the build (apt with `--error-on=any`); nothing falls back to a moving archive or another index.
- **Debian runtime packages.** What the program needs from Debian at runtime (for example the CA certificates) is in
  the group `runtime` of `[debian_packages]` and goes into the stage `system`; the other groups go only into `dev`. A
  test checks that every package the image adds to the base image belongs to `runtime` or its dependencies.
- **Very large files.** Very large packages and model files (for example AI weights) come from their source in `fetch`
  with SHA-256 (REL-03).

Every stage after `fetch` stays without network, and nothing is downloaded at container start or at runtime. This
applies to the build and the image without exception. Installing in the development environment and the playground
follows PRI-15.

**Why.** Lock files with checksums make the build install exactly what was tested, and a replaced or damaged file stops
it. The waiting time keeps out most compromised releases, which are usually found and pulled within hours or a few
days. The registries keep every published version, so a commit builds the same image as long as they do, and published
images stay usable in any case. The full reasoning, with its costs, is in `docs/build.md` (PRI-15).

**Rejected alternatives.** "Archive every package in a release of our own": GitHub allows 1000 files per release, every
update would need a new release before it builds, and projects would update less often (REL-01). "Pin versions without
checksums": a replaced file would go unnoticed. "Take a new version at once": a compromised release would reach the
build before anyone noticed. "Let a security fix wait as well": a published advisory is a known hole that anyone can
read about, while a compromised release is a possible one; the fix touches one package, and the audits and tests check
it. "Fall back to the current Debian archive when the snapshot is down": the build would take
packages nobody pinned. "Load model files when the container starts": the start would depend on the network and on a
source that may change or vanish; the image would no longer be complete.

---

## CTR-06 Multi-arch images

**Rule.** The image is built for the architectures chosen in `architecture` (PLN-02): `linux/amd64`, `linux/arm64` or
both, published as one multi-arch image. The CI builds and tests each architecture on a native runner (REL-06); locally
the other architecture is built with QEMU emulation where it works reliably. Where local emulation does not carry
(for example x86-64 emulation on some ARM64 hosts), the CI checks the other architecture; without CI, the agent names
that architecture as unchecked in the report (REV-03).

**Why.** NAS systems and small servers run on both architectures. One image name that works everywhere is what users
expect.

**Rejected alternatives.** "Separate image names per architecture": users would have to pick the right one. "Emulation
in the CI": many times slower and less representative than native runners.

---

## CTR-07 No writes to the program directory; read-only file system

**Rule.** The program lives in `/app`, which is read-only. Bytecode is precompiled in the build (`compileall`), and
the program never writes bytecode at runtime. The container runs with a read-only root file system; data goes only to
the volumes (CTR-13), temporary files to a `tmpfs` at `/tmp` with a size limit (128 MiB in `compose.yaml`), and the
cache the processes share (DAT-18) to a `tmpfs` at `/run/aquarium` (`size=33%`, a ceiling that reserves nothing);
both count toward the container's memory.

**Why.** A read-only program cannot be modified by a compromised process, and every write that matters is visibly on a
volume.

**Rejected alternatives.** "Writable program directory for caches": hides state in the container layer, which is lost
on every update.

---

## CTR-08 Bundled tzdata, identical time zones, `TZ`

**Rule.** `tzdata` is installed as a Python package (pinned in `pyproject.toml` and `uv.lock`), and `zoneinfo` uses
only this database. The container's local time zone is set with the environment variable `TZ`; every deployment
template offers it.

**Why.** Slim images often lack a system time zone database, and system databases differ between hosts. The bundled
one makes time calculations identical everywhere.

**Rejected alternatives.** "Install the system `tzdata` package": its version depends on the base image, not on the
project.

---

## CTR-09 CPU only; no GPU support

**Rule.** An Aquarium program computes on the CPU only, also inside the tools the agent brings into it. The agent
builds no use of a GPU: no vendor image, no GPU runtime packages, no devices passed into the container, not as an
option and not for a single tool; a tool that could use a GPU runs in its CPU mode. When the user wants a GPU, the
agent says so openly, in the start round or as soon as it comes up: it is not possible with this template, and GPU
support is planned as an extension of Aquarium.

**Why.** GPU support is a world of its own: drivers from the host, vendor packages with their own licenses, images
several times the size, and tests that need the hardware. Built halfway, it fails on the user's device, where nobody
can test it. One base that runs everywhere stays single (STK-01), and naming the limit early lets the user choose
another way before the plan is made.

**Rejected alternatives.** "GPU for a single tool, with a fallback to the CPU": an untested path per vendor in every
program that tries it. "Prepare the GPU without its packages (detection, a setting, deployment files)": code and
settings for something the program cannot do. "Say nothing and build on the CPU": the user learns it when the program
is slow.

**Applies when.** Always; whenever a GPU is named or a tool could use one.

---

## CTR-10 The program container runs `serve` with a `HEALTHCHECK`; ldd gate

**Rule.** Every program container runs permanently with `myprog serve` as its main process (CTR-15); CLI commands run
inside it with `docker exec` and use the same data. The image has a `HEALTHCHECK` that calls `myprog health` with the
bundled runtime (no curl); it reports unhealthy while `serve` starts, when the web server or the worker process is not
running, and when the web does not answer its `/health` over HTTP within two seconds. The web's own `/health` runs the
same checks without asking itself. The ldd gate, one of the image gates, checks every bundled binary against the
libraries of the base image.

One container works with the data of a config volume at a time: a second container on the same `/config`, also one
of `docker compose run`, is refused while a process of the first works with the databases (DAT-11). Every process that
opens a database checks the host first and refuses to start with a clear message: a kernel of at least 5.3 (the
Watcher learns of every ended process through a `pidfd`, CTR-15), and a `/dev/shm` that holds the shared files of three
databases whole (DAT-11; `shm_size: 1g` in the deployment files, CTR-12). `scripts/doctor` checks the kernel of the
host's Docker engine before the first start.

**Why.** Every program has a web interface and schedules (UI-01), so it is always a running service; one container per
program keeps the data, the schedules and the queue in one place. The ldd gate catches a tool binary that needs a
library the base image does not have before a user does. A host that lacks what the processes need fails at the
start with its reason, not later in the middle of a write.

**Rejected alternatives.** "A container per CLI job": schedules and the queue would need a second scheduler on the
host, and two containers on the same volume do not share the files of the databases in memory. "curl in the health
check": a tool in the image only for that. "Poll for ended processes instead of `pidfd`": an end is noticed late, and
a new process with the same number could be taken for the old one.

---

## CTR-11 Development environment in the container

**Rule.** Development runs in the container: the `dev` stage of the Dockerfile, the Compose service `dev` in
`compose.dev.yaml`, and `.devcontainer/` for editors that support dev containers. `scripts/dev` runs a command there
with the host user's ID, so files in the mounted source keep their owner. The code gates and the pre-commit hooks run
in the dev container, with the same packages and tools as the build; the Git hook on the host starts them there. The
dev container gets no Docker socket: `scripts/gates` starts on the host, runs the code gates in the dev container and
builds and checks the images with the host's Docker (QUA-14). An empty folder covers `.secrets/` in the dev container,
so development packages never see the agent's secrets (SEC-06). In a Git worktree, `scripts/dev` also mounts the
repository's shared Git folder, so Git, the hook and the gates work there too.

The source stays writable in the dev container. A compromised development package could therefore still change scripts
and hooks that later run on the host; the pinned and checked packages with their waiting time (CTR-05) and the review
of every change to `scripts/` are the protection there, and the agent names this remaining risk when asked about the
dev container.

**Why.** Tests then run against exactly the packages and tools that are shipped, and a new developer or agent needs
nothing but Docker and Git.

**Rejected alternatives.** "A virtual environment on the host": different Python, different tools, different results.
"Mount the Docker socket into the dev container": everything in it, a compromised development package included, could
control the host as root.

---

## CTR-12 Deployment targets: files written by fixed rules

**Rule.** The template brings no file for any deployment target. For each target the user runs
(`deployment_targets`, PLN-02) the agent writes one file into `deploy/<target>/` in the setup step (SET-06). Every
file runs the program as `compose.yaml` does and meets the same list:

| Item | Content |
| --- | --- |
| Image | a project that publishes (REL-07): `ghcr.io/<owner>/<program>` with a fixed tag `X.Y.Z` or `X` (REL-09); a project that does not: the locally built `localhost/<program>:X.Y.Z`, brought to the system as a `.tar` (CTR-14), with `pull_policy: never` in Compose; never `latest` |
| Command | none: the image starts `serve` (CTR-10). Never a scheduler of the host (cron, Unraid's User Scripts, the NAS's task scheduler): schedules are data of the program |
| Ports | container port `8080` to a free port of the host; with the block `external-access` also `8081` (MCP) |
| `/config` | a local path of the system (table below), never a network share or a FUSE file system (CTR-13) |
| `/data` | required; may be a share, best on another disk than `/config`, so that the backups survive it |
| External paths | every entry of `external_paths`, a `read_only` one with `:ro` (`Mode` `ro` on Unraid) |
| Secrets | every secret as a read-only file at `/run/secrets/<name>` (SEC-05), never as a variable; only the password of the external database as the user chose (`db_password_way`) |
| User | the user ID and group ID that own the folders on the system (table below) |
| Variables | `TZ`, the two caps below, and only names listed in `config/build/environment.toml` |
| Hardening | as `compose.yaml`: read-only root file system, `tmpfs` `/tmp` of 128 MiB and `/run/aquarium` of a third of the host's memory (`size=33%`, `mode=1777`, the rack cache, DAT-18), `/dev/shm` of 1 GiB (`shm_size`, the shared files of the databases, DAT-11), all capabilities dropped, `no-new-privileges`, 60 seconds to stop; the sizes are ceilings that reserve nothing |
| Health check | the image's `HEALTHCHECK`, never switched off |
| Web UI link | wherever the system knows one |
| Restart | `unless-stopped` or the system's equivalent |
| Memory limit | only when the user wants one (below) |
| Caps | `WEB_MAX_WORKERS` and `JOBS_MAX_PARALLEL` as optional fields, empty, among the system's advanced settings (on Unraid a `Config` with `Display="advanced"`), each with one line on what it does (CTR-16); empty means the program decides alone |

Per system:

| System | File | Installed through | Specifics |
| --- | --- | --- | --- |
| Unraid | `deploy/unraid/<program>.xml`, `<Container version="2">` | Docker → Add Container, with `TemplateURL` pointing to the raw file in the repository; without GitHub the file is copied to the flash drive's user templates (`/boot/config/plugins/dockerMan/templates-user/`), without `TemplateURL` | `Name`, `Repository`, `Network` `bridge`, `WebUI` `http://[IP]:[PORT:8080]/`, `Icon`, `Overview`, `Category`, `Support`, `Project`; one `Config` per port, path and variable; `/config` defaults to `/mnt/cache/appdata/<program>` (the pool path, never `/mnt/user`), `/data` to a share; secrets as `Path` with `Mode` `ro`; `ExtraParams` with `--user 99:100`, the hardening and `--stop-timeout 60` |
| TrueNAS SCALE | `deploy/truenas/compose.yaml` | Apps → Discover Apps → Custom App → Install via YAML | host paths below a dataset, `/mnt/<pool>/…`; user `568:568` (`apps`), which must own the datasets |
| Synology | `deploy/synology/compose.yaml` | Container Manager → Project → Create | host paths below `/volume1/docker/<program>/` and a shared folder; user: the IDs of a DSM user (`id <user>`); Container Manager creates no folder, so the documentation lists every folder to create first |
| Portainer | `deploy/portainer/compose.yaml` | Stacks → Add stack | variables in the stack's environment, no `.env` |
| CasaOS | `deploy/casaos/compose.yaml` with a top-level `x-casaos` | App Store → Custom Install → Import | `x-casaos` with `main` (the program's service), `index` `/`, `port_map` (the web port), `architectures`, title and icon; host paths below `/DATA/AppData/<program>/` |
| Docker/Compose | `deploy/compose/compose.yaml` | `docker compose up -d` | `compose.yaml` with `image:` instead of `build:`; host paths and port from `.env` as there |
| Another system | `deploy/<target>/compose.yaml` when it takes Compose files, otherwise the system's own form, which the user shows (its import dialog or an example file) | as the user shows | the same list; what the system cannot express (for example secrets as files) the agent tells the user before writing, and `docs/installation.md` says it |

**External database** (block `external-db`, DAT-13). The program's file gets `DB_DIALECT`, `DB_HOST`, `DB_PORT`,
`DB_NAME` and `DB_USER` as variables, and the password as the user chose (`db_password_way`, SEC-05): the file at
`/run/secrets/db_password`, or the variable `DB_PASSWORD` whose value the user enters on the system (on Unraid a
`Config` with `Mask="true"`, in Portainer a stack variable; with plain Compose in `.env`, SEC-05). Unless the user
already runs a server, the one they chose comes with it, from the official image by digest as in
`compose.database.yaml` (`config/build/targets.toml`): on the Compose systems as a second service in the same file, as
there; on Unraid as a second XML, `deploy/unraid/<program>-db.xml`, with its data in `/mnt/cache/appdata/<program>-db`
(local, like `/config`), no published port, both containers in a Docker network of their own (`Network` a custom
network, created once) and `DB_HOST` the server's container name, and its password by the same way
(`POSTGRES_PASSWORD_FILE` or `POSTGRES_PASSWORD`; for MariaDB and MySQL as in `compose.database.yaml`). A SQLite file
has no server: its folder is a mount of its own on a local disk. The start test runs both containers together.

The table is the reference. If a system on the user's machine shows another menu or format, what the user sees wins:
the agent adapts the file, the start test below proves it, and `docs/installation.md` notes the difference.

**Memory limit.** The agent asks whether the user wants a memory limit for the container (a preference, PRI-09) and
explains both sides: with a limit, the emergency mode (CTR-16) steps down at 85% of the container's own share, and if
memory still runs out the kernel ends a process of this container, which `serve` restarts, while the other containers
of the host notice nothing; without a limit, the emergency mode measures against the free memory of the whole
machine and steps down late, and the kernel may end the largest process of the host, which can be another container
or a service of the system; a limit that is too low keeps the program in the emergency mode or ends large jobs. Only
on a yes does a limit go into the files (`mem_limit` in Compose, `--memory` in Unraid's `ExtraParams`), with the value
the agent measured (the peak of `docker stats` in the start test below and in the load test, plus 50%) and the user
confirmed. `docs/installation.md` explains the limit and where to set it in either case.

**Testing.** For every new or changed file the agent runs three steps and fixes the file until they pass:

1. **Syntax:** a Compose file with `docker compose -f <file> config --quiet`; the Unraid XML read with `defusedxml`
   (FMT-12), with every element of the table above present.
2. **Start with the same parameters:** build the image locally and tag it with the file's image name; replace only the
   host paths with empty folders owned by the file's user ID; start a Compose file as it is, and the Unraid XML as the
   `docker run` that Unraid builds from it (each `Config` → `-p`, `-v` or `-e`, then `ExtraParams`).
3. **Result:** the container becomes `healthy`, `/health` answers `200` on the host port, the files in `/config`
   belong to the file's user ID, and `docker stop` ends it without a kill; then everything is removed.

**Why.** There are more systems than a template can keep current, but the principle is the same on all of them: one
image, two volumes, secrets as files, a port, a health check. A fixed list and a fixed test make each file right, also
for a system that is not in the table.

**Rejected alternatives.** "A finished template for every system in the template": they age quietly, cannot all be
tested, and most of them are deleted in every project. "A generic `docker run` line in the README": every NAS user
then translates it into their system by hand, with mistakes. "Always a memory limit": a value the user did not choose
can stop the program's large jobs on a machine with memory to spare.

**Applies when.** The setup step (SET-06); every change of the run settings; a new deployment target.

---

## CTR-13 Volumes: `/config` local, `/data` with the backups, secrets under `/run/secrets`

**Rule.** The container uses fixed mount points:

| Path | Holds | May be a network share |
| --- | --- | --- |
| `/config` | the program's internal data (DAT-05) | **no**: a local named volume; at every start of `serve` and of every CLI command the program checks the file system type (`nfs`, `nfs4`, `cifs`, `smb3`, `9p`, `drvfs`, and FUSE such as Unraid's `/mnt/user`, whose pool path `/mnt/cache/...` works) and runs a self-test (an `fcntl` lock and `mmap` from two processes); if either fails, it refuses to start with a clear message and the solution |
| `/data` | mandatory: the backups in `backups/` (BAK-05) and the working data outside the program in the folders of `data.folders` (DAT-01) | yes; written atomically through a temporary file and a rename, backups with their checksum read back |
| `/run/secrets/<name>` | secrets, read-only (SEC-05) | – |

`/data` is checked at the start of `serve`, of every command that prepares the data and of the backup commands
(not `health`, `--help`, `--version`): it must be a mount of its own (`/proc/mounts`, not in the development
container), writable, and carry a marker file `.aquarium` in its root and in each of its folders. The root marker holds
the data volume's identity, which `/config/data.id` records. An empty data volume is set up at the first start (marker, then
`backups/` and the folders of `data.folders`, each with its marker); a folder that a newer version adds is created.
The program refuses to start, with a clear message, when the data volume is not mounted or not writable, holds foreign
content without a marker, has a folder without its marker, or is another data volume than the one the config volume belongs to;
after a deliberate change the environment variable `ACCEPT_NEW_DATA_VOLUME=true` accepts the new one. While the program
runs, `health` reads the markers (it writes nothing to the share) and is unhealthy when the data volume dropped out.

There is no setting to override the check of `/config`. The image runs with whatever user ID and group ID the platform
sets (`user:` in Compose, `--user 99:100` on Unraid, the NAS's user settings), without an entry point that changes
ownership; nothing in the image needs write access for a particular user. The image's default user is `10001:0`; the
volumes keep new files in their group (setgid bit), and the program creates files and folders writable for their group
(umask `007`). If `/config` is not writable, the program stops with a message that names `--user` and the owner of the
folder. The deployment files (CTR-12) set the user ID that owns the volumes' folders, and `docs/installation.md` shows the
standard split: `/config` local (on Unraid in the cache pool under `appdata`), `/data` on the NAS.

**Why.** SQLite with WAL needs working `fcntl` locks and shared memory, which network file systems do not provide
reliably; refusing to start is the only protection that cannot be overlooked. A small, fixed set of mount points works
the same way on every deployment target. A NAS share that failed to mount leaves an empty folder in the container;
without the markers the program would quietly write its backups there and lose them with the container.

**Rejected alternatives.** "Only warn about a network share": an overlooked warning can cost the data. "A local working
copy written back to the NAS": data is lost between two synchronizations. "Configurable program paths": every template
and document would need to explain them. "An entry point that changes ownership as root": the container would have to
start as root, against `cap_drop: ALL` and `no-new-privileges`.

---

## CTR-14 Delivery: Dockerfile, image, `.tar` archive

**Rule.** The Dockerfile in the repository is always the recipe. How the image reaches a system depends on whether
the project publishes (`permissions`, REL-07):

| Project | Image | Archive |
| --- | --- | --- |
| publishes | in the GitHub Container Registry `ghcr.io/<owner>/<program>`, by the release workflow (convenient updates) | a `.tar` per architecture attached to every published version (offline installation) |
| does not publish | built locally and named `localhost/<program>:X.Y.Z` | a `.tar` per version and architecture, written by the agent in the version step with `docker save` into `dist/` (outside Git), installed on the system with `docker load` |

The name `localhost/…` never reaches a public registry: a pull of it fails instead of fetching a stranger's image of
the same name, and the Compose files say `pull_policy: never`. The agent names the size of `dist/` in the milestone
report and deletes an older archive only after the user's yes. Publishing follows `permissions` (GIT-10).

**Why.** Different users need different ways in: some build themselves, most pull, some have no internet access on the
target, and a program that is never published still has to reach the user's own NAS.

**Rejected alternatives.** "Docker Hub": rate limits and a separate account; `ghcr.io` sits next to the repository.
"Registry only": no offline path, and nothing for a project that does not publish. "A plain local name such as
`<program>:1.2.0`": a pull, for example a system's update check, would look for it on Docker Hub, where anyone can own
that name.

**Applies when.** Every version.

---

## CTR-17 Everything of the project in Docker has an expiry date

**Rule.** Nothing of the project stays in Docker unchecked. `scripts/doctor` (and `scripts/doctor --space`, which
`scripts/gates` runs before every heavy run) holds every image, container, volume and network of the project to an
expiry date:

| Class | What | Valid |
| --- | --- | --- |
| pinned | an image whose digest `config/build/targets.toml` pins (base image, uv, the database servers, the test servers) | as long as it is pinned there |
| own | the project's dev and program images (`<project>-dev:latest`, `<project>-app:latest`) and the containers, volumes and networks of its Compose project | as long as they are the current ones |
| disposable | what a test run left behind (`aquarium-e2e-*`) | 7 days after it was made |
| expired at once | an older image of a pinned repository, an older build of the project, a nameless build of the program replaced by a newer one | – |

The same holds for the room Docker takes on every system, not only under WSL: the build cache has a limit (50 GB in
`daemon.json` or Docker's settings), the disk keeps room free, and a virtual disk that grows and does not give room
back by itself (WSL's `ext4.vhdx`, the disk file of the Docker VM on a Mac) is shrunk when it holds far less than its
size. On Linux with the Docker Engine there is no virtual disk: what Docker removes comes back at once, but the limit
and the expiry dates hold all the same. doctor names each expired item with the command that removes it and only
reports. The agent shows the user every warning, removes an item only after the user's yes, and never touches Docker
objects of other programs on the machine: doctor counts them and names none.

**Why.** Every build leaves layers, every aborted test run leaves containers and networks, and every new pin leaves the
old image behind. Without a date nobody looks at them again, until the disk is full and WSL or the VM stops in the
middle of a run. A date per class lets the check name exactly what may go, and keeps it to the project's own objects.

**Rejected alternatives.** "`docker system prune` now and then": it removes the objects of other programs on the same
machine as well and leaves the pinned images to be fetched again. "Remove expired items automatically": a removal is
the user's decision on their machine (AUT-09). "Only under WSL": the build cache and the virtual disk of a Mac grow
the same way, and a Linux disk fills up as well.

**Applies when.** Setting up a computer, before every heavy run of the gates, and whenever doctor runs.
