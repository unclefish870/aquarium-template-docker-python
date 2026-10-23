# Container (CTR)

Aquarium programs run exclusively as Docker containers. This file covers the platform prerequisite, the base image,
the build, the development container, the deployment targets and the delivery. Load it for the setup step, the build
infrastructure and every release.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## CTR-01 Platform prerequisite: a Linux environment with Docker

**Rule.** Aquarium builds Linux containers and ships only Linux files: the Ubuntu base, Python, wheels and programs for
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
| Full Ubuntu VM, the counterpart to WSL2 | UTM (Apache-2.0), Parallels Desktop (proprietary, paid), VMware Fusion (proprietary, free); the editor connects with VS Code Remote-SSH |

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
user's situation. "Support Podman as an equal target": possible later as a project decision; the templates and tests
are written for Docker.

**Applies when.** Always; the macOS part when the host is a Mac.

---

## CTR-02 Base image: Ubuntu LTS by digest

**Rule.** The base image is the current Ubuntu LTS release, pinned by digest in `config/build/targets.toml`. A new
project first uses the Aquarium mirror and then its own copy (SET-08). This is an owner decision.

**Why.** One base for every program, including GPU programs, whose official vendor stacks (NVIDIA CUDA, AMD ROCm) are
built on Ubuntu; a predictable two-year rhythm with five years of updates (more with Ubuntu Pro); the same
distribution as the GitHub runners that build and test; current system libraries as a buffer for tool binaries;
chiselled images as a hardening path without changing the base.

**Rejected alternatives.** "Debian": works well, but GPU programs would need a second base and therefore a case
distinction. "Alpine": musl would double the build matrix for compiled packages and tools. "scratch or distroless": no
C library or shell for the bundled tools and the health check.

**Applies when.** Always.

---

## CTR-03 Runtime: python-build-standalone

**Rule.** Python comes from python-build-standalone, the version pinned in `targets.toml` (QUA-01), one archive per
architecture in the toolchain. The distribution's `python3` is not used.

**Why.** The exact Python version is independent of the Ubuntu release, new versions are available immediately, and
the build contains no GPL components (libedit instead of readline, `_gdbm` disabled).

**Rejected alternatives.** "Ubuntu's `python3`": the version is tied to the Ubuntu release and lags behind. "The
official `python` Docker image": based on Debian, which would mean a second base (CTR-02).

**Applies when.** Always.

---

## CTR-04 Multi-stage Dockerfile; the runtime stage only copies

**Rule.** The Dockerfile has these stages:

| Stage | Does |
| --- | --- |
| `fetch` | takes the toolchain files from the local toolchain (a cache that `scripts/update_toolchain fetch` fills from the toolchain release on the host; `scripts/dev` runs it before every build) and, for very large packages and model files under REL-03, downloads them directly from their source; verifies every SHA-256 |
| `deps` | unpacks the runtime, installs `requirements.txt` with `pip install --no-index --require-hashes` |
| `frontend` | for the Vue blocks: builds the islands and the app with Node.js and the npm packages from `fetch`; only the built files go on (UI-10) |
| `build` | precompiles bytecode, builds the reference database and takes the built frontend files |
| `dev` | adds `requirements-dev.txt` and the development tools; used by the dev container (CTR-11) |
| `runtime` | the final image: only `COPY` from earlier stages, the non-root user, `HEALTHCHECK` for web containers |

Only `fetch` may reach the network; every later stage builds with the network disabled. The final image contains no
pip, no compiler and no curl, and it never downloads anything at start or at runtime, model files included.

**Why.** Separating fetching from building makes the build reproducible and verifiable; a final stage that only copies
ships nothing that was needed only for building. The full reasoning is in `docs/build.md` ("Why Aquarium bundles
everything", PRI-15).

**Rejected alternatives.** "One stage with cleanup at the end": the removed tools stay in earlier layers. "Install
from PyPI in the build": see PRI-15.

**Applies when.** Always.

---

## CTR-05 Install only from the toolchain, with hashes; very large files from their source

**Rule.** Everything the build installs comes from the toolchain, verified by SHA-256: the runtime, Python wheels
(`--no-index --require-hashes`), tool binaries, Ubuntu packages for the dev stage (`dpkg`, never `apt-get`), and for
frontend blocks Node.js and the npm packages (`npm ci --offline`, UI-10). Nothing is downloaded from package indexes
during the build.

There are two exceptions. Files above the size threshold of REL-03 (very large packages and model files such as AI
weights) may come directly from their source, only in the `fetch` stage, always with the SHA-256 and the source
recorded in `config/build/targets.toml` (wheels with `--require-hashes`). The GPU variant may build on the vendor's
base image (CTR-09). Every stage after `fetch` stays without network.

This applies to the build and the image without exception. Installing in the development environment and the
playground follows PRI-15.

**Why.** A build that only uses verified, archived files produces the same image years later, regardless of what
happens to PyPI, npm or a vendor's download page. For very large files, storing them in a release costs more than the
archive guarantee is worth to some users, and above 2 GiB per file GitHub cannot store them at all (REL-10). The full
reasoning is in `docs/build.md` (PRI-15).

**Rejected alternatives.** "Pin versions and download at build time": pins do not protect against vanished or replaced
files. "Load model files when the container starts": the start would depend on the network and on a source that may
change or vanish; the image would no longer be complete.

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
the volumes (CTR-13) and temporary files to a `tmpfs` at `/tmp`.

**Why.** A read-only program cannot be modified by a compromised process, and every write that matters is visibly on a
volume.

**Rejected alternatives.** "Writable program directory for caches": hides state in the container layer, which is lost
on every update.

**Applies when.** Always.

---

## CTR-08 Bundled tzdata, identical time zones, `TZ`

**Rule.** `tzdata` is installed as a Python package (versioned in `requirements.txt`), and `zoneinfo` uses only this
database. The container's local time zone is set with the environment variable `TZ`; every deployment template offers
it.

**Why.** Slim images often lack a system time zone database, and system databases differ between hosts. The bundled
one makes time calculations identical everywhere.

**Rejected alternatives.** "Install the system `tzdata` package": its version depends on the base image, not on the
project.

**Applies when.** Always.

---

## CTR-09 GPU variant

**Rule.** If the program needs GPU acceleration (`gpu`), the `gpu` block replaces the base with the GPU vendor's
Ubuntu-LTS-based image (NVIDIA CUDA or AMD ROCm); the base stays Ubuntu. The vendor image is referenced by digest but
not mirrored into the toolchain release because of its size. Its license (CUDA is proprietary) is a W3 decision of the
project (PRI-08).

**Why.** GPU libraries must match the vendor's stack; using the vendor's image is the supported way.

**Rejected alternatives.** "Install CUDA into our base": large, fragile and against the vendor's support model.

**Applies when.** The `gpu` block is kept.

---

## CTR-10 CLI containers per job, web containers with `HEALTHCHECK`; ldd gate

**Rule.** CLI containers run per job (`docker run --rm` with volumes). Web containers run permanently and have a
`HEALTHCHECK` that calls `myprog health` with the bundled runtime (no curl). The ldd gate in the full gates checks
every bundled binary against the libraries of the base image.

**Why.** A health check is meaningful only for a running service. The ldd gate catches a tool binary that needs a
library the base image does not have before a user does.

**Rejected alternatives.** "curl in the health check": a tool in the image only for that. "Keep CLI containers
running": idle containers consume memory and hide failed jobs.

**Applies when.** Always.

---

## CTR-11 Development environment in the container

**Rule.** Development runs in the container: the `dev` stage of the Dockerfile, the Compose service `dev` in
`compose.dev.yaml`, and `.devcontainer/` for editors that support dev containers. `scripts/dev` runs a command there
with the host user's ID, so files in the mounted source keep their owner. The code gates and the pre-commit hooks run
in the dev container, with the same toolchain as the build; the Git hook on the host starts them there. The dev
container gets no Docker socket: `scripts/gates` starts on the host, runs the code gates in the dev container and
builds and checks the images with the host's Docker (QUA-14). An empty folder covers `.secrets/` in the dev container,
so development packages never see the agent's secrets (SEC-06). In a Git worktree, `scripts/dev` also mounts the
repository's shared Git folder, so Git, the hook and the gates work there too.

The source stays writable in the dev container. A compromised development package could therefore still change
scripts and hooks that later run on the host; the verified toolchain (CTR-05) and the review of every change to
`scripts/` are the protection there, and the agent names this remaining risk when asked about the dev container.

**Why.** Tests then run against exactly the packages and tools that are shipped, and a new developer or agent needs
nothing but Docker and Git.

**Rejected alternatives.** "A virtual environment on the host": different Python, different tools, different results.
"Mount the Docker socket into the dev container": everything in it, a compromised development package included, could
control the host as root.

**Applies when.** Always.

---

## CTR-12 Deployment targets and their templates

**Rule.** `deploy/` contains a template for every deployment target (`deployment_targets`); the setup step keeps only
the chosen ones (SET-06):

| Target | Template |
| --- | --- |
| Unraid | XML template with `<Container version="2">`, at least `Name` and `Repository`, plus `Category`, `Icon`, `Overview`, `Project`, `Support`, `TemplateURL` and the `WebUI` link for web containers |
| TrueNAS SCALE | Compose YAML for "Install via YAML" |
| Synology | Compose project for Container Manager |
| Portainer | Compose stack |
| CasaOS | Compose file with CasaOS metadata |
| Plain Docker | Compose variants in `deploy/compose/` (web service, CLI per job) |

Every template sets the volumes, `TZ`, the user ID, the secrets as files (SEC-05) and, for web containers, the health
check and the web UI link. The template CI validates the templates.

**Why.** Users install through their NAS's own mechanism. A tested template for each makes the first start work.

**Rejected alternatives.** "A generic `docker run` line in the README": every NAS user then translates it into their
system by hand, with mistakes.

**Applies when.** Always.

---

## CTR-13 Volumes: `/data`, `/backups`, secrets under `/run/secrets`

**Rule.** The container uses the volume `/data` for program data (DAT-05) and `/backups` for backups (BAK-05). Secrets
are mounted read-only as files under `/run/secrets/<name>` (SEC-05). Processed data outside the program (DAT-01), for
example a NAS share, is mounted at a container path the user chooses; each such path is configured in YAML with its
purpose and whether it is read-only, prepared in the deployment templates and documented in `docs/installation.md`.
The image runs with whatever user ID the platform sets (`user:` in Compose, the NAS's user settings); the templates
document which user ID needs write access to the volumes. Every user ID in group 0 shares a named volume: the image's
default user is `10001:0`, the volumes keep new files in group 0 (setgid bit), and the program creates files and
folders writable for their group (umask `007`).

**Why.** A small, fixed set of mount points works the same way on every deployment target.

**Rejected alternatives.** "Configurable program paths": every template and every document would need to explain them;
this is accepted only for processed data, whose location the user knows best. "An entry point that changes ownership
as root": the container would have to start as root.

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
