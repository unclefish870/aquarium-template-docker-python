# Container (CTR)

Aquarium programs run exclusively as Docker containers. This file covers the platform prerequisite, the base image,
the build, the development container, the deployment targets and the delivery. Load it for the setup step, the build
infrastructure and every release.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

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
The agent may help set up the platform; system-wide installations, for example with Homebrew, happen only with the
user's explicit consent (AUT-09).

**macOS.** Which Linux VM to use is a preference (PRI-09): the agent presents the options as equals, each with a short
explanation, its license and its consequences, and marks none.

| Model | Options |
| --- | --- |
| VM in the background: Docker commands run on macOS, the tool manages the VM | Colima (MIT, free for everyone, Docker Engine), Docker Desktop (proprietary; free only for personal use, education, non-commercial open source and small businesses), OrbStack (proprietary; free only for personal use and non-commercial education), Rancher Desktop (Apache-2.0, with the `dockerd` engine) |
| Full Linux VM, the counterpart to WSL2 | UTM (Apache-2.0), Parallels Desktop (proprietary, paid), VMware Fusion (proprietary, free); the editor connects with VS Code Remote-SSH |

If a Docker solution is already set up on the Mac, the agent does not ask (a fact); it only points out that
solution's license. The license terms are checked against the vendor's current terms when `docs/installation.md` is
written.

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

**Applies when.** Always.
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

**Applies when.** Always.

---

## CTR-04 Multi-stage Dockerfile; only `fetch` has network, the runtime stage only copies

**Rule.** The Dockerfile has these stages:

| Stage | Does |
| --- | --- |
| `uv` | uv from its official image by digest (CTR-02); later stages copy only its binary |
| `toolchain` | the local toolchain folder as a build context (`additional_contexts`), from which `fetch` takes the files without a dependable source (REL-01) |
| `fetch` | the only stage with network: loads Python and the tools from their vendors and checks each SHA-256, installs the Python packages of `uv.lock` with uv into two copies of the runtime (without and with the dev group), installs the npm packages of `package-lock.json` with `npm ci`, loads the Debian packages from the fixed snapshot with apt, and takes the few files without a dependable source from the local toolchain (REL-01), which `scripts/dev` fills before every build; very large packages and model files come from their source (REL-03) |
| `system` | the base image with the Debian runtime packages, installed with `dpkg` (CTR-05) |
| `native` | `system` with the C compiler, which builds the SQLite extension sqlite-multiwriter (DAT-11) from its source archive for the target architecture, without network; only the extension, its license and NOTICE and an SPDX SBOM go on, the compiler never reaches the image or the dev stage, and the extension may need nothing but the C library (ldd gate, CTR-10) |
| `deps` | `system` with the runtime and the runtime packages from `fetch` |
| `frontend` | builds the Vue app, the stylesheet and `icons.svg` with Node.js and the npm packages from `fetch`; only the built files with hashed names and the manifest go on (UI-10) |
| `build` | precompiles bytecode, builds the reference database, takes the built frontend files and the extension from `native`, and removes pip |
| `dev` | `system` with the runtime that has the dev group, the extension from `native`, uv, the tools, the other Debian packages and the browser; used by the dev container (CTR-11) |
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

**Applies when.** Always.

---

## CTR-05 Install only what is pinned and checked, after a waiting time

**Rule.** Everything the build installs is pinned in the repository and checked before it is used:

| What | Source | Pinned and checked by |
| --- | --- | --- |
| Python packages | PyPI, the only index; a self-provided package from the toolchain release (REL-03) | `uv.lock` with the SHA-256 of every file; `uv sync --frozen`, only wheels (`no-build`) |
| npm packages | the npm registry | `frontend/package-lock.json` with the integrity checksum of every package; `npm ci` without install scripts (UI-10) |
| Debian packages | the Debian snapshot archive (main and security) at the point in time of `[debian_packages]` in `targets.toml` | apt with Debian's signed package index; installed later with `dpkg`, without network |
| Python, Node.js and the tools | the vendor's release | version, address and SHA-256 per architecture in `targets.toml` |
| Files without a dependable source, such as the Playwright browser and self-provided packages (REL-03) | the toolchain release (REL-01) | SHA-256 in `targets.toml` |
| Base image and uv | their official images, mirrored (SET-08) | digest (CTR-02) |

- **Waiting time.** A package that is added or updated takes only versions published at least 5 days earlier:
  `exclude-newer = "5 days"` in `[tool.uv]` of `pyproject.toml` and `min-release-age=5` in `frontend/.npmrc`. The lock
  files themselves are installed as they are (`uv sync --frozen`, `npm ci`). A security update or other deliberate
  decision may skip the wait for one package with a one-time command-line switch (`uv add` or `uv lock --upgrade-package`
  with `--exclude-newer-package <name>=false`; npm: `npm install --save-exact --min-release-age=0`), never by leaving a
  temporary exception in `pyproject.toml`, with the reason in `records/decisions.md`.
- **No fallback.** The snapshot is apt's only source, uv uses only PyPI (and for a self-provided package only its
  file of the toolchain release, through `[tool.uv.sources]`, REL-03) and npm only its registry. A source that cannot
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
build before anyone noticed. "Fall back to the current Debian archive when the snapshot is down": the build would take
packages nobody pinned. "Load model files when the container starts": the start would depend on the network and on a
source that may change or vanish; the image would no longer be complete.

**Applies when.** Always.

---

## CTR-06 Multi-arch images

**Rule.** The image is built for the architectures chosen in `architecture` (PLN-02): `linux/amd64`, `linux/arm64` or
both, published as one multi-arch image. The CI builds each architecture on a native runner; locally the other
architecture is built with QEMU emulation.

**Why.** NAS systems and small servers run on both architectures. One image name that works everywhere is what users
expect.

**Rejected alternatives.** "Separate image names per architecture": users would have to pick the right one. "Emulation
in the CI": many times slower and less representative than native runners.

**Applies when.** Always.

---

## CTR-07 No writes to the program directory; read-only file system

**Rule.** The program lives in `/app`, which is read-only. Bytecode is precompiled in the build (`compileall`), and
the program never writes bytecode at runtime. The container runs with a read-only root file system; data goes only to
the volumes (CTR-13) and temporary files, with the cache the processes share (DAT-18), to a `tmpfs` at `/tmp` with a
size limit (128 MiB in `compose.yaml`); it counts toward the container's memory.

**Why.** A read-only program cannot be modified by a compromised process, and every write that matters is visibly on a
volume.

**Rejected alternatives.** "Writable program directory for caches": hides state in the container layer, which is lost
on every update.

**Applies when.** Always.

---

## CTR-08 Bundled tzdata, identical time zones, `TZ`

**Rule.** `tzdata` is installed as a Python package (pinned in `pyproject.toml` and `uv.lock`), and `zoneinfo` uses
only this database. The container's local time zone is set with the environment variable `TZ`; every deployment
template offers it.

**Why.** Slim images often lack a system time zone database, and system databases differ between hosts. The bundled
one makes time calculations identical everywhere.

**Rejected alternatives.** "Install the system `tzdata` package": its version depends on the base image, not on the
project.

**Applies when.** Always.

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
same checks without asking itself. The ldd gate in the full gates checks every bundled binary against the libraries of
the base image.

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

**Applies when.** Always.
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

**Applies when.** Always.

---

## CTR-12 Deployment targets: files written by fixed rules

**Rule.** The template brings no file for any deployment target. For each target the user runs
(`deployment_targets`, PLN-02) the agent writes one file into `deploy/<target>/` in the setup step (SET-06). Every
file runs the program as `compose.yaml` does and meets the same list:

| Item | Content |
| --- | --- |
| Image | `ghcr.io/<owner>/<program>` with a fixed tag `X.Y.Z` or `X` (REL-09), never `latest` |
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
| Caps | `WEB_WORKERS_MAX` and `JOBS_MAX_PARALLEL` as optional fields, empty, among the system's advanced settings (on Unraid a `Config` with `Display="advanced"`), each with one line on what it does (CTR-16); empty means the program decides alone |

Per system:

| System | File | Installed through | Specifics |
| --- | --- | --- | --- |
| Unraid | `deploy/unraid/<program>.xml`, `<Container version="2">` | Docker → Add Container, with `TemplateURL` pointing to the raw file in the repository | `Name`, `Repository`, `Network` `bridge`, `WebUI` `http://[IP]:[PORT:8080]/`, `Icon`, `Overview`, `Category`, `Support`, `Project`; one `Config` per port, path and variable; `/config` defaults to `/mnt/cache/appdata/<program>` (the pool path, never `/mnt/user`), `/data` to a share; secrets as `Path` with `Mode` `ro`; `ExtraParams` with `--user 99:100`, the hardening and `--stop-timeout 60` |
| TrueNAS SCALE | `deploy/truenas/compose.yaml` | Apps → Discover Apps → Custom App → Install via YAML | host paths below a dataset, `/mnt/<pool>/…`; user `568:568` (`apps`), which must own the datasets |
| Synology | `deploy/synology/compose.yaml` | Container Manager → Project → Create | host paths below `/volume1/docker/<program>/` and a shared folder; user: the IDs of a DSM user (`id <user>`); Container Manager creates no folder, so the documentation lists every folder to create first |
| Portainer | `deploy/portainer/compose.yaml` | Stacks → Add stack | variables in the stack's environment, no `.env` |
| CasaOS | `deploy/casaos/compose.yaml` with a top-level `x-casaos` | App Store → Custom Install → Import | `x-casaos` with `main` (the program's service), `index` `/`, `port_map` (the web port), `architectures`, title and icon; host paths below `/DATA/AppData/<program>/` |
| Docker/Compose | `deploy/compose/compose.yaml` | `docker compose up -d` | `compose.yaml` with `image:` instead of `build:`; host paths and port from `.env` as there |
| Another system | as its current documentation says | – | the same list; the agent reads the system's documentation before writing the file |

**External database** (block `external-db`, DAT-13). The program's file gets `DB_HOST`, `DB_PORT`, `DB_NAME` and
`DB_USER` as variables, and the password as the user chose (`db_password_way`, SEC-05): the file at
`/run/secrets/db_password`, or the variable `DB_PASSWORD` whose value the user enters on the system (on Unraid a
`Config` with `Mask="true"`, in Portainer a stack variable; with plain Compose in `.env`, SEC-05). Unless the user
already runs a server, the PostgreSQL server comes with it, from the official image by digest as in
`compose.database.yaml` (`config/build/targets.toml`): on the Compose systems as a second service in the same file, as
there; on Unraid as a second XML, `deploy/unraid/<program>-db.xml`, with its data in `/mnt/cache/appdata/<program>-db`
(local, like `/config`), no published port, both containers in a Docker network of their own (`Network` a custom
network, created once) and `DB_HOST` the server's container name, and its password by the same way
(`POSTGRES_PASSWORD_FILE` or `POSTGRES_PASSWORD`). The start test runs both containers together.

Formats and menus of these systems change: the agent checks the values above against the vendor's current
documentation when it writes a file, and follows it where it differs.

**Memory limit.** The agent asks whether the user wants a memory limit for the container (a preference, PRI-09) and
explains both sides: with a limit, the emergency mode (CTR-16) steps down at 85 % of the container's own share, and if
memory still runs out the kernel ends a process of this container, which `serve` restarts, while the other containers
of the host notice nothing; without a limit, the emergency mode measures against the free memory of the whole
machine and steps down late, and the kernel may end the largest process of the host, which can be another container
or a service of the system; a limit that is too low keeps the program in the emergency mode or ends large jobs. Only
on a yes does a limit go into the files (`mem_limit` in Compose, `--memory` in Unraid's `ExtraParams`), with the value
the agent measured (the peak of `docker stats` in the start test below and in the load test, plus 50 %) and the user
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
folder. The deployment files (CTR-12) set the user ID that owns the volumes' folders, and `docs/operations.md` shows the
standard split: `/config` local (on Unraid in the cache pool under `appdata`), `/data` on the NAS.

**Why.** SQLite with WAL needs working `fcntl` locks and shared memory, which network file systems do not provide
reliably; refusing to start is the only protection that cannot be overlooked. A small, fixed set of mount points works
the same way on every deployment target. A NAS share that failed to mount leaves an empty folder in the container;
without the markers the program would quietly write its backups there and lose them with the container.

**Rejected alternatives.** "Only warn about a network share": an overlooked warning can cost the data. "A local working
copy written back to the NAS": data is lost between two synchronisations. "Configurable program paths": every template
and document would need to explain them. "An entry point that changes ownership as root": the container would have to
start as root, against `cap_drop: ALL` and `no-new-privileges`.

**Applies when.** Always.
---

## CTR-14 Delivery: Dockerfile, `ghcr.io` image, `.tar` archive

**Rule.** A program is delivered three ways: the Dockerfile in the repository (the recipe), the image in the GitHub
Container Registry `ghcr.io` (convenient updates), and an image archive `.tar` per release (offline installation with
`docker load`). Publishing follows `permissions` (GIT-10).

**Why.** Different users need different ways in: some build themselves, most pull, some have no internet access on the
target.

**Rejected alternatives.** "Docker Hub": rate limits and a separate account; `ghcr.io` sits next to the repository.
"Registry only": no offline path.

**Applies when.** Releases.

---

## CTR-15 `serve` supervises the processes; the Steward and the Watcher

**Rule.** `myprog serve` is PID 1. It holds the instance lock (`flock` on `/config/.instance.lock`), so that a second
`serve` on the same config volume does not start; it starts the Watcher first and runs a short-lived child, which
brings the databases up to date and makes the one-time setup code, so that PID 1 never loads Django (an error there
ends `serve` with the child's exit code). Then it supervises its children:

| Child | Does |
| --- | --- |
| the Watcher | watches every process with a database and runs the regulators (CTR-16); opens no database |
| the command line's Steward | announces the calls of the command lines, the lines of the shell, the jobs and the runs of schedules, on a Unix socket |
| the Scribe | the one writer of the documents (DAT-07) |
| `web-1`, `web-2` … | one Granian with Django per web worker, WSGI, each on a Unix socket of its own (UI-02) |
| the worker process | the clock loop and the job runner (DAT-10) |
| MCP, with the block `external-access` | a Granian with MCP over the network on its socket (ASGI), and MCP's Steward on port 8081 (MCP-05) |
| the web's Steward | the one listener on the published port 8080 |

`serve`:

- passes SIGTERM and SIGINT on, from its first moment, also during the migrations of its start, which roll back: the
  Stewards on the ports first, so that they take no more requests while the workers finish theirs, the Watcher, the
  Scribe and the command line's Steward last; the worker process gives running jobs `jobs.shutdown_grace` (45 s,
  below the `stop_grace_period` of 60 s of the deployment files) before they are stopped and marked interrupted,
- collects every child that ended, orphans too (it is PID 1; no `tini`),
- restarts a crashed child with a growing pause, and ends after five restarts within ten minutes, so that Docker's
  restart policy takes over; a child the Watcher ended starts again at once and counts as no crash,
- starts and drains the web workers as the capacity regulator decides (CTR-16, UI-02), and switches the files of a
  restore while no process has them open (BAK-04),
- writes a state file into the run folder in memory, for `health`, `status`, `/metrics`, the job slots, the Stewards
  and the Watcher; the children find the program's paths in an environment variable that the program itself never
  reads. The run folder (the sockets, the marks, the spools, the state files) lies on the tmpfs `/run/aquarium` with
  the rights of `/config`'s group (folders `0770`, sockets `0660`), so that a command of another user ID of the group
  reaches the Stewards and no other user does.

While `serve` does not run, as with `docker compose run --rm app <command>`, the command line's parent starts a
deputy for the length of the command: the command line's Steward, the Watcher and the Scribe. Several commands share
one deputy; the last that ends stops it.

**The Steward.** One per way in, a Granian with one worker: the web's on the published port, sending to the web
workers, MCP's on its port, sending to MCP's Granian. It never opens a database: its counts go to a file for
`/metrics` (label `door`), its warnings and errors to a spool (LOG-09). For every request it:

- takes the whole body first, at most 8 MiB in memory; a larger one gets 413 at once and never half. An upload comes
  in pieces of at most 8 MiB (UI-19), and the worker refuses a body without a length (`chunked`) with 411 (SEC-08),
- gives it a new request ID (`X-Request-Id`, a random number of 63 bits, as 16 hexadecimal digits, so that the rows of
  requests at the same time land on different pages) and the caller's address; the caller can set neither,
- sends it to the worker with the fewest short requests open, and holds it while no worker has a place, for example
  while one restarts. A worker gets at most four short requests, whose answers do not flow yet, and at most one fewer
  than its threads in all, so that the Watcher's `/health` always gets through; answers that flow take the other
  places, and short requests never wait behind them. A place that frees goes to the request that waited longest, and
  the first ones in line are woken at once. A drained worker gets nothing new,
- counts a request whose thread waits outside the program, at a gateway, not as a short one: every gateway to the
  outside, the relational database gateway, `outgoing` and every one that comes, reports its waits on the worker's
  waiting board (`platform/waiting_board.py`), so that a worker whose requests wait for another service takes further
  ones instead of the regulator starting workers only to wait,
- passes on only an answer the program marked as its own that is not 503. Any other end, a worker that ended or a 503
  of a worker (a commit that lost, a restore), is sent again with the same ID, and so is a request the program has
  not begun after two seconds, once per request (it may only be late, and its copies would add to the load); a worker
  never runs a request twice itself,
- gives up after 60 seconds without the beginning of an answer with 503, `Retry-After` and the request ID; a request
  that ended a worker twice, a poison request, gets 500 with the request ID and is not sent again. Its own errors are
  problem details (RFC 9457) of the types `urn:aquarium:recovering` (503), `urn:aquarium:poison-request` (500) and
  `urn:aquarium:too-large` (413), which the Vue app recognizes. A worker the Watcher ended because it froze, answered
  no more or was frozen meanwhile (`halted`) does not count towards a poison request, nor does an end by the kernel's
  OOM killer; after three of those the Steward answers 503 with `Retry-After`. When the connection to a worker breaks
  while it still seems to run, the Steward looks for up to a second whether it ends, so that the Watcher's judgement
  counts,
- streams an answer that has begun to the caller as it comes, without a limit of its length: a program may send for
  days. When the worker ends in the middle, the Steward continues a download with `Range` and `If-Match` on its strong
  `ETag`, and a stream of events with `Last-Event-ID`, on another worker; every answer that flows must allow one of the
  two (`test_streams.py`), and what cannot, such as an export made while it is sent, is a job that writes a file,
  which is then downloaded (DAT-06). The Steward holds at most 1 MiB of one event: a stream with a longer one is
  passed on as it comes and no longer continued.

The Steward holds as many requests at once as their bodies fit into a share of the container's memory: the web's
10 %, between 32 and 256, MCP's 2.5 %, between 8 and 64, the most of each without a limit; the memory regulator keeps
that much free (CTR-16), and further requests wait in the kernel.

**Exactly once.** Every request that may change data (`POST`, `PUT`, `PATCH`, `DELETE`) and every tool call of MCP over
the network runs as one transaction with its answer: the answer, with every header and cookie, is stored under its ID
in the commit of its change, in its main database (the program database when it wrote there, else the core
database), and what it writes into the other one follows the commit (`platform/once.py`, DAT-03). A request that comes
again finds its answer and gets it as it was, without running again; an answer of 500 or more rolls everything back
and stores nothing; a commit that lost answers 503 with `Retry-After: 0`, and the Steward sends it again. Such a
request runs on the thread's second connections (DAT-14). The answers are kept for an hour (DAT-17).

The command line works the same way. Its parent announces each command to the command line's Steward, gets a request
ID and runs the command as its child in the same terminal; jobs and the runs of schedules are announced too. A command
that changes data stores its exit code and its result in the commit of its change. When the child ends in the middle,
killed by a signal, the parent starts it again with the same ID, and a change made already shows its stored answer.
It is not started again when what went out cannot be taken back: a command that reads the standard input or a secret
from a pipe, an export without `--json` that wrote its file to the standard output, or a call that ended its process
twice. While `serve` switches the files of a restore, a new call waits (503) until the switch is over. A command line
that is PID 1 itself, as in `docker run --rm`, handles SIGTERM, which the kernel would otherwise ignore for PID 1. Without
announcement run only `--help`, `--version`, `health`, `serve`, and `restore` while `serve` is stopped.

**The Watcher.** Every process with a database registers itself before it opens one (`platform/watched.py`), with its
start time, so that a process ID used again is never taken for it. The Watcher watches each four ways:

1. a `pidfd`: the kernel tells it at once that a registered process ended (CTR-10);
2. every tenth of a second it looks whether each still runs, a second net;
3. a heartbeat every two seconds: a probe process reads the databases within a second, and every web worker's Granian
   answers `/health` over its own socket within two seconds; a worker whose answers delivered bytes since the last
   heartbeat counts as answering, as its `/health` may wait behind a worker the Steward keeps full;
4. the request watch: every request and every call has its mark; one that runs longer than ten seconds, or a call
   longer than its limit, has its stacks written to the log, and exactly its process is ended hard. A process that
   froze, stopped by a signal or writing no stacks when asked, ran nothing of the request meanwhile (`halted`); once
   a process ended as frozen, the other overdue requests get five seconds more, as they may wait behind the write
   lock it held.

A hard end has its stacks logged and the database probed at once; a probe that gets no answer means a frozen
database, and the Watcher ends every registered process (multiwriter finishes the commits of dead processes itself)
for their owners to start again. A web worker whose Granian answers no more is ended, but never one that has not
answered once since its start, nor one `serve` drains. As a last net it ends a web worker that ran for 25 hours, also
while its answers flow: the regulator renews workers after a day, but only while the load lets it. The marks of a
process that ended stay 30 seconds, so that the Steward reads which requests it ran. Five freezes within ten minutes
end `serve` (`failed`), so that Docker's restart policy takes over. While a restore switches the files, the Watcher
probes nothing and ends every registered process that is still there after five seconds (`restoring`, BAK-04).

**Why.** One supervisor that knows every process keeps the web interface available when a job crashes, and the
instance lock prevents two schedulers from running the same schedule twice. With every process writing the databases
at once (DAT-11), a process may end or freeze in the middle of a request; the Steward makes that invisible to the
caller, the request IDs make sending again harmless, and the Watcher notices a process that hangs within seconds
instead of never. The caller only waits longer.

**Rejected alternatives.** "A process manager such as supervisord or s6": a further program in the image for what a
small, tested supervisor does. "Threads instead of processes": a crash or a stuck job would take the web interface with
it. "Granian alone on the port": a worker that ends takes its requests with it, and the caller gets an error for a
fault that is not the caller's. "A limit on how long an answer may flow": a program may send for days; the workers are
protected instead (the 25 hours, the heartbeat). "Send a request again without its ID": a change would be made twice.

**Applies when.** Always.

---

## CTR-16 The Regulator: web workers, jobs and memory fitted to the machine

**Rule.** The Watcher measures once a second what the container has and uses, and runs the Regulator on it: the
capacity regulator (`platform/regulator.py`) and inside it the memory regulator (`platform/memory_regulator.py`,
DAT-18) and the emergency mode. Both are pure code without clock or files, tested with readings alone. The Watcher
writes what they decided into its state file; `serve` starts and drains the web workers by it, the job slots read the
cores it leaves them (DAT-10), and every process applies the budgets of its caches itself.

**What it reads.** The usable cores are the CPU affinity and the cgroup quota, the smaller value, rounded up; a
hyperthread counts as a core. The memory used is what the container cannot give back, `anon` and `shmem` of its
cgroup (the tmpfs and `/dev/shm` count in full, the page cache of files does not); the limit is the container's, and
without one what the container uses and what the host has available, so that the other services of the host come
first. The pressure of CPU, memory and I/O comes from the container's cgroup, else from `/proc/pressure`. On hosts with
cgroup v1 (older NAS systems) it reads the v1 files (`memory.limit_in_bytes`, `cpu.cfs_quota_us`); only without them
does it work with the machine's memory and cores.

**The web workers** run between two and one per usable core, each with 32 threads (UI-02); the program starts with
two:

- **Up**, one worker at a time, for one of two reasons. The places: requests waited for a free worker longer than two
  seconds, or more than 80 % of the places are busy, of the short ones (four per worker, CTR-15) or of all of them
  (its threads less one), either way at most as many as the Steward holds. Or the CPU, slow to rise: the web workers
  used 0.9 cores each for 30 seconds, and the next step for the CPU waits a minute. Either way only while the CPU has
  room and the memory stays below 70 % with one more worker. Then it waits until the new worker answers and ten seconds
  more; only the first step after the start needs no such pause.
- **A full CPU** gets no further worker: less than one core free for 15 seconds, the quota throttling more than 10 %
  of the time, or, as an emergency brake, a pressure on the CPU above 60 %.
- **Down**, one worker at a time and quickly: when the load fits into one worker fewer by every measure (half of the
  others' places of each kind, none waiting, the CPU of the web below 0.6 cores per worker on one fewer) for
  15 seconds, and 15 seconds after the last step. The oldest worker is drained: the Steward sends it nothing new,
  `serve` ends it once its requests are done, and the answers that flow continue on another worker (CTR-15).
- **Renewal:** a worker that ran a day, or whose memory grew beyond 768 MiB, is replaced, a new one first and the old
  one drained once the new one answers, five minutes apart; the Watcher's 25 hours are the net behind it (CTR-15).
- **The web first:** the jobs get the cores the web does not use now, and none beside those that run while the web
  wants more workers and the CPU is full.

**Optional caps.** Two variables of the deployment, empty by default, lower a limit and change nothing else:
`WEB_WORKERS_MAX` (`web.workers_max`) the most web workers, never below two, and `JOBS_MAX_PARALLEL`
(`jobs.max_parallel`) the most jobs at a time, never below one; a value above what the program measured changes
nothing, and the regulator goes on up and down within the cap. The first choice for a smaller share of the host stays
Docker's own limit (`cpus:`, `mem_limit:`), which the program measures. The deployment files of every target carry
both as optional fields, empty (CTR-12).

**The memory regulator** gives every cache its budget (DAT-18): the aim lies between 75 and 80 % of the limit, less
what the Stewards may hold at once (CTR-15). Above it, or while tasks wait for memory, it frees at once what lies above
the aim, from the caches in their order (Halo 1, the documents' caches, SQLite's page cache, Halo 2), each down to its
least, and steps again only after five seconds, by when the processes applied it. Below 75 % it grows the caches that
are full, by at most 1 % of the limit every ten seconds, shared by their hits per byte. What the caches hold above
their least counts as room for one more web worker or job, since they give it back.

**The emergency mode** follows only when every cache holds its least and the memory is still short: above 85 % of the
limit, or 10 % of the time tasks waited for memory, for a minute:

| Stage | Measure |
| --- | --- |
| normal | workers and jobs as above |
| 1 | new jobs start only one at a time; running jobs go on |
| 2 | one web worker fewer than run now, and one fewer with each further step, never fewer than two; the drained worker finishes its requests |
| 3 | no new jobs start; a clear warning |

It changes one stage at a time and at most once every ten minutes, and returns only after ten minutes of relief (below
70 %); while only two web workers run, stage 2 has none to take, and stage 1 steps down to 3 at once. It never stops running jobs itself; if memory still runs out, the kernel ends a process and `serve` or Granian
starts it again (CTR-15), whose requests the Steward sends again. Every change is an event, a log entry, visible on the
status page and in `/metrics`, and a notification when the event is among `notifications.events` (UI-16).

Thresholds and waiting times are constants in the code, backed by the load test and the measurements (QUA-14), never
settings beyond the two caps.

**Why.** Small NAS devices run many containers with little memory; large servers have cores to spare. A fixed number of
workers is wrong for both, and for the same host at another hour. Measuring every second fits the program to what the
machine gives now: caches give back memory first, workers come and go by the load, and only when nothing is left to
give does the program step down in a controlled way instead of being ended by the kernel at an arbitrary moment.

**Rejected alternatives.** "A fixed number of workers, or one measured at start": wrong for every host but one, and for
the same host under another load. "Settings for the thresholds": values that are hard to choose and easy to get wrong;
the measurements back the constants. "Only a warning": the program would still be ended by the kernel. "Hand open
connections over with `net.ipv4.tcp_migrate_req`": the Steward holds the requests instead, and the setting stops the
container from starting on kernels older than 5.14. "A cap that also raises the limit": a value above the machine only
makes workers wait for the CPU.

**Applies when.** Always.
