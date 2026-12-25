---
name: aquarium-container
description: "The image and environment of an Aquarium program: Docker on each host, the multi-stage Dockerfile (only fetch has network), adding a Debian package, tool or model file, the toolchain and mirrored base image, compose.yaml and its run settings (variables, secrets, volumes, user IDs, hardening), the dev container and scripts/dev, deployment files (Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, Docker Compose) and their start test, multi-arch images, delivery. Use when: changing the Dockerfile, .dockerignore, a Compose file, .devcontainer/ or config/build/targets.toml; adding anything the image must contain; adding a variable, a secret, a port or a mounted folder; writing or changing a file in deploy/; the build, dev container or container start fails; helping a user set up Docker on Windows, macOS or Linux. Not for: run time, logs, health, capacity, doctor (aquarium-operations), choosing a package or tool (aquarium-stack), where data lives in /config and /data (aquarium-data), publishing (aquarium-release)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-container

How the program becomes one image, runs as one container and is developed in one. Three things matter most:

1. **Only `fetch` touches the network.** Every file the build installs is pinned with its checksum, loaded and checked
   in the stage `fetch`; every later stage builds with `--network=none`, the final stage only copies, and the container
   never downloads anything (CTR-04, CTR-05). A change that needs the network anywhere else is the wrong change.
2. **One container, the same everywhere.** `serve` as its process, `/config` local, `/data` mandatory, secrets as files
   under `/run/secrets`, read-only, no capabilities, `tmpfs` for `/tmp` and `/run/aquarium`, `shm_size: 1g`, 60 seconds
   to stop, Docker's log file limited (CTR-10, CTR-12, CTR-13). Every deployment file carries exactly these settings
   and is tested by starting it.
3. **Development happens in the container.** The host needs Docker with buildx and Git; Python, uv, npm and the tools
   live in the dev image, and `scripts/dev` runs them there (CTR-01, CTR-11). Never install a tool on the host to get
   past a problem.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. What the processes do once the container runs is in `aquarium-operations`; which
package or tool to take, and its license, in `aquarium-stack`.

## 1. When a change touches the container

| The change | Where | Section |
| --- | --- | --- |
| a Python or npm package | `pyproject.toml` / `uv.lock`, `frontend/package.json` / `package-lock.json`, through the dev container | §4, [guide-image.md](references/guide-image.md) §3 |
| a system library or program from Debian | a group of `[debian_packages]` in `config/build/targets.toml` | §4, [guide-image.md](references/guide-image.md) §3 |
| a program or model file from its vendor | `scripts/update_toolchain add`, then the stage that installs it | §4, [guide-image.md](references/guide-image.md) §4 |
| a stage, a `COPY`, a label, the health check | `Dockerfile`, `.dockerignore`, the structural tests | §3, [guide-image.md](references/guide-image.md) §2 |
| a variable, a secret, a port, a mounted folder | `compose.yaml`, `config/build/environment.toml`, `.env.example`, every file in `deploy/` | §5, [guide-run.md](references/guide-run.md) |
| the dev container, an editor's dev container | `compose.dev.yaml`, `.devcontainer/`, `scripts/dev` | §6, [guide-dev.md](references/guide-dev.md) |
| a deployment target, the memory limit | `deploy/<target>/`, `docs/installation.md` | §7, [guide-deploy.md](references/guide-deploy.md) |
| a host without Docker, a Mac, Windows | the user's machine, with consent | §6, [guide-dev.md](references/guide-dev.md) §1 |
| a build, dev container or start that fails | the message, the stage, the event in the log | §8, [guide-run.md](references/guide-run.md) §6 |
| what a Dockerfile instruction, Compose field or Docker command does | – | [guide-reference.md](references/guide-reference.md) |

## 2. The files

| File | Holds | Changed by |
| --- | --- | --- |
| `Dockerfile` | the stages `uv`, `toolchain`, `fetch`, `system`, `native`, `deps`, `frontend`, `build`, `dev`, `runtime` | the agent, rarely; a new tool or file gets its own lines (§4) |
| `.dockerignore` | an allow list: `*` first, then only what the Dockerfile copies or mounts | the agent, when the Dockerfile takes a new path (a test checks both agree) |
| `config/build/targets.toml` | base image, uv, Python, tools, Debian snapshot and groups, every archived file with SHA-256 | `scripts/update_toolchain`, `scripts/mirror_images`; by hand only a version or a group |
| `compose.yaml` | the program as it runs on a target: one service `app` with the hardening | the agent with every run setting (§5) |
| `compose.dev.yaml`, `.devcontainer/` | the dev container: the stage `dev`, the source at `/app`, the host user's ID | rarely |
| `compose.database.yaml` | with the block `external-db`: the password as a Docker secret, PostgreSQL, MariaDB and MySQL in the profiles `postgres`, `mariadb` and `mysql` | the agent, with the block |
| `config/build/environment.toml`, `.env.example` | every value a user may put into `.env`, with its help, type and default | the agent, with every new variable (a test compares them with `compose.yaml`) |
| `toolchain/` | the local cache of archived files (browser, source archive of sqlite-multiwriter, kept images); ignored by Git but its `README.md` and `.dockerignore` | `scripts/update_toolchain fetch`, which `scripts/dev` runs |
| `deploy/<target>/` | one file per deployment target the user chose (SET-06) | the agent, in the setup step and with every run setting (§7) |

## 3. The stages

`fetch` loads and checks everything: Python by `sha256sum`, the tools by `scripts/fetch_toolchain.py` against
`targets.toml`, the Debian groups with apt from the fixed snapshot (its only source), `uv.lock` into two copies of the
runtime (without and with the dev group), `package-lock.json` with `npm ci`. `system` installs the group `runtime` with
`dpkg`; `native` builds sqlite-multiwriter with the compiler, which goes nowhere else; `deps` adds the runtime;
`frontend` builds the Vue app; `build` adds the program, the reference database, the licenses, the bytecode and removes
pip; `dev` is `system` with the dev runtime, the tools and the browser; `runtime` only copies, sets user `10001:0`, the
labels, `EXPOSE 8080`, the `HEALTHCHECK` and `ENTRYPOINT ["python3", "-m", "app"]` with `CMD ["serve"]`.

When changing the Dockerfile:

- **Every `RUN` after `fetch` starts with `--network=none`** and reads what it needs from `/fetch` by a bind mount.
- **The final stage gets no `RUN`.** What the image needs is prepared in `build` (or `system` for Debian packages) and
  copied.
- **Forced duplicates stay equal:** `BASE_IMAGE` and `UV_IMAGE` with `[base_image]` and `[uv]`, the labels with
  `pyproject.toml`, `.dockerignore` with every source of the build context; the structural tests compare them.
- **Block content between markers.** Lines that belong to a building block (`external-access`) stand between
  `# aquarium:begin block <name>` and `# aquarium:end block <name>`, so that `scripts/prune` removes them.
- **No `latest`, no tag without a digest, no `ADD <url>`, no `curl` outside `fetch`, no `pip`, no `apt-get` after
  `fetch`.**
- **Every Dockerfile instruction, build option, Compose field and Docker command** a program needs, with its meaning
  and its use here, is in [guide-reference.md](references/guide-reference.md). One that is not there is not needed;
  if a change seems to need it, stop and explain why to the user (PRI-05).

Reading, changing and checking the Dockerfile: [guide-image.md](references/guide-image.md).

## 4. Adding something to the image

| What | How | Lands in |
| --- | --- | --- |
| a Python package | `scripts/dev uv add <name>==<version>` (`--dev` for a tool of development); the block's list in `blocks.toml`; license check | the runtime from `uv.lock`, only wheels |
| an npm package | `scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'`; `blocks.toml`; license check | `node_modules` of `fetch`, only the built files reach the image |
| a library or program from Debian | its name in the group `runtime` of `[debian_packages]`, or a new group for the dev stage; `scripts/update_toolchain update` | `system` (and so every stage), or `dev` only |
| a program from its vendor | `scripts/update_toolchain add --tool <name> --arch <arch> --license <SPDX> --version <v> <url>` once per architecture (`--arch any` for one file; from its source by default), then a `RUN --network=none` in `build` that unpacks it from `/fetch/tools/` to `/opt/aquarium/bin/`, its license to `/opt/aquarium/licenses/<name>/`; the license inventory lists it from its entry | the image, called by its absolute path through the tool runner |
| a model file | as a program, with `--kind model`; it arrives in `/fetch/models/` | `build`, read-only under `/opt/aquarium` |
| a file without a dependable source | `--from release`; archived by the size zones (REL-03) | through the build context `toolchain` |

Then: build (`scripts/dev true` builds the dev stage; the image through `docker compose build` or the image gates),
check that the program finds it, write its wrapper and its row in `docs/security.md` (`aquarium-security`), and its
license in the inventory (`aquarium-stack`; a copyleft program also needs its source, `add --kind source`, LIC-04). Prefer Debian's package when
Debian has a version that fits: its license and source come with the Debian inventory and the sources attachment of the release.
Step by step, with an example: [guide-image.md](references/guide-image.md) §3–§4.

## 5. Run settings

`compose.yaml` is the reference every deployment file copies. A run setting changes in every place at once, in one
commit (SET-06):

| Setting | Changes together |
| --- | --- |
| a variable the user may set | `compose.yaml` `${NAME:-default}`, `config/build/environment.toml`, `.env.example`, every file in `deploy/`, `docs/installation.md` |
| a setting's environment variable (`settings.xml`, `docs/configuration.md`) the deployment should offer | the same as any variable, with the setting's own default from `settings.xml`: a variable that is set, even empty, wins over every stored value for everyone; offer only what the user wants fixed |
| a secret | `secrets:` at the service and at the end of `compose.yaml` (or `compose.database.yaml`), read through `SecretsReader`, every file in `deploy/` as `/run/secrets/<name>`, `docs/configuration.md` |
| a folder outside the program | `external_paths` in the program's configuration, a mount in `compose.yaml` (`:ro` when read-only), every file in `deploy/`, `docs/data.md` |
| a port | `ports:` with `${HOST_BIND:-127.0.0.1}`, `EXPOSE`, every file in `deploy/` |

- **Never a secret in `.env`, `environment:` or the image**; the one exception is `DB_PASSWORD` when the user chose it
  (SEC-05). `.env` reaches Compose only, never the container (no `env_file:`).
- **`/config` stays local** (a named volume or a local disk; the program refuses shares and FUSE), **`/data` is
  required** and may be a share (CTR-13).
- **Any user ID works**; the image's default is `10001:0`, volumes keep group `0` writable. Never an entry point that
  changes owners as root.
- **Never weaken the hardening** to get a start through: `read_only`, `cap_drop: ALL`, `no-new-privileges`, the two
  `tmpfs`, `shm_size: 1g`, `stop_grace_period: 60s` stay (SEC-10).

Walk-through of `compose.yaml`, adding each kind, volumes and owners, troubleshooting: [guide-run.md](references/guide-run.md).

## 6. Development environment

- **`scripts/dev [command]`** runs a command in the dev container with the host user's ID, a shell without one. Before,
  it loads missing toolchain files, rebuilds the stage `dev` when its inputs changed and activates the Git hooks.
  Inside the dev container it runs the command directly.
- **On the host:** `scripts/gates` (it starts the code gates in the dev container and runs the image gates with the
  host's Docker), `scripts/update_toolchain`, `scripts/mirror_images`, `scripts/doctor`, `scripts/finish secrets`, Git.
  **In the dev container:** Python, uv, npm, pytest, ruff, mypy, Vitest, Biome, gitleaks, Playwright.
- **No Docker socket in the dev container**, never; `.secrets/` is covered by an empty `tmpfs` there (SEC-06).
- **The interface with hot reload:** `scripts/dev scripts/vue.py dev`, on `127.0.0.1:5173` only.
- **A new package reaches the dev container with the next `scripts/dev`**, which rebuilds the image; uv never
  installs into the running container (`UV_NO_SYNC`).
- **Editors:** `.devcontainer/` uses the image that `scripts/dev --prepare` builds.

The platform per host, editors, worktrees, failures of the dev image: [guide-dev.md](references/guide-dev.md).

## 7. Deployment targets

The template ships no deployment file. In the setup step the agent writes one per target the user runs
(`deployment_targets`) into `deploy/<target>/`, by the list and the table of systems in CTR-12. Before writing, it asks whether the user wants a memory limit (a preference, PRI-09,
with both sides explained). Each file passes the three steps of CTR-12 before it counts as done: its syntax, a start with
the same parameters (the local image under the file's name, empty folders for the host paths), and the result
(`healthy`, `/health` 200, the files of `/config` owned by the file's user, `docker stop` without a kill).

Skeletons per system, the translation of the Unraid XML, the test as commands, `docs/installation.md`:
[guide-deploy.md](references/guide-deploy.md).

## 8. Checks

| Check | Proves | Command |
| --- | --- | --- |
| structural tests | pins equal, `.dockerignore` admits every source, labels match, environment listing matches Compose, Debian snapshot is the only source | part of `scripts/gates fast` |
| image build | the Dockerfile builds offline after `fetch`, for this architecture | `docker compose build app` |
| ldd gate | every bundled binary finds its libraries in the image and the dev image | part of the image gates |
| end-to-end tests | the image starts, serves, stops cleanly; the file gateway against a WebDAV and an SFTP server; with `external-db` against PostgreSQL, MariaDB and MySQL | `tests/e2e/run`, `serve`, `storage`, `database` through the image gates |
| image gates | build, ldd gate, end-to-end tests, load test | `scripts/gates check` (without the load test) and `verify` when the change reaches the image, `full` always, on the host |
| deployment files | §7 | by hand, per file |

The image gates run only on the host. Before a run of more than a few minutes, the agent names its duration (QUA-14).
A failing build is read from the stage it names: `fetch` (a source, a checksum, the snapshot), `native` (the
extension's libraries), `build` (the multiwriter pair, the settings schema, the reference database), `dev` (the
browser). Common failures and their fixes: [guide-image.md](references/guide-image.md) §6.

## 9. Architectures and delivery

The image is built for the architectures of `[toolchain] architectures` (CTR-06): locally for this machine's, the other
in the CI on a native runner (QEMU emulation locally only when it works there). A program ships three ways: the
Dockerfile; in a project that publishes the image in `ghcr.io` with a fixed version and a `.tar` per published version;
in one that does not, the local image `localhost/<program>:X.Y.Z` and a `.tar` per version in `dist/` for `docker load`
on the system (CTR-14). Publishing needs the user's yes every time (GIT-10); the steps are in `aquarium-release`.

## 10. Commands

| Command | Does |
| --- | --- |
| `scripts/dev [command]`, `scripts/dev --prepare`, `scripts/dev --no-build <command>` | the dev container; only build it; use the existing image (after a version bump) |
| `docker compose up -d --build`, `docker compose down` | the program from this repository, permanently; stop it and keep the volumes |
| `docker compose exec app <program> <command>` | a command in the running container (the program's name from `pyproject.toml`) |
| `docker compose run --rm app <command>` | a command while the program is stopped; refused while it runs (CTR-10) |
| `docker compose logs -f app`, `docker compose ps` | the log; the state and health |
| `docker compose -f <file> config --quiet` | validates a Compose file without printing its values |
| `docker history <image>`, `docker image inspect <image>` | layers and sizes; user, labels, health check |
| `scripts/update_toolchain fetch\|verify\|update\|add\|upload` | the archived files; after a new version; a new tool; the upload (only with permission) |
| `scripts/mirror_images --save\|--load\|--confirm` | base image and uv as files or in the project's registry (SET-08) |
| `scripts/gates check`, `verify`, `full` | the code gates, and on the host the image gates |
| `scripts/doctor` | checks the host before the first start (`aquarium-operations`) |

## 11. Rules of this area

| Rule | In one sentence |
| --- | --- |
| CTR-01 | A Linux environment with Docker: Linux as it is, WSL2 on Windows, a Linux VM on macOS, presented as equals |
| CTR-02 | Every stage on `debian:13-slim` by digest; uv from its image by digest; the project's own mirrors |
| CTR-03 | Python from python-build-standalone, checked; the runtime leaves out `_dbm` and Tk |
| CTR-04 | The fixed stages; only `fetch` has network; the final stage only copies; no pip, uv, compiler or curl in the image |
| CTR-05 | Install only what is pinned and checked, after 5 days of waiting; no fallback source; Debian groups |
| CTR-06 | Multi-arch for the chosen architectures, native runners in the CI |
| CTR-07 | `/app` read-only, bytecode precompiled, read-only root, `tmpfs` for temporary files |
| CTR-08 | `tzdata` as a Python package; the time zone through `TZ` |
| CTR-09 | CPU only; a GPU is said to be impossible with this template, early |
| CTR-10 | The container runs `serve` with a `HEALTHCHECK`; commands by `docker exec`; one container per `/config`; ldd gate |
| CTR-11 | Development in the dev container through `scripts/dev`; no Docker socket; `.secrets/` hidden |
| CTR-12 | One file per deployment target by a fixed list, each tested by starting it; the memory limit only on request |
| CTR-13 | `/config` local and checked, `/data` mandatory with markers, secrets under `/run/secrets`, any user ID |
| CTR-14 | Delivery: the Dockerfile; with publishing the `ghcr.io` image, without the local `localhost/<program>`; a `.tar` per version |
| CTR-17 | Everything of the project in Docker has an expiry date; doctor names what expired, the user decides; never other programs' objects |

All in [rules-container.md](references/rules-container.md). Close by: SEC-05, SEC-06, SEC-10 (in `aquarium-security`);
CTR-15, CTR-16, LOG (in `aquarium-operations`); DAT-05, DAT-11, DAT-18 (in `aquarium-data`); SET-06, SET-07, SET-08
(in `aquarium-setup`); REL-01, REL-03, REL-04, REL-09 (in `aquarium-release`); STK, LIC (in `aquarium-stack`); UI-10
(in `aquarium-frontend`); QUA-14 (in `aquarium-testing`).

## 12. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `FROM python:3.13-slim`, `FROM node:22` | `debian:13-slim` by digest, Python from python-build-standalone, Node.js only in `fetch` and `frontend` |
| `pip install -r requirements.txt`, `RUN --mount=type=cache` for pip | `uv.lock` installed in `fetch`; nothing to cache later, every later stage is offline |
| `RUN apt-get update && apt-get install …` in any stage | a group of `[debian_packages]`; apt runs only in `fetch`, against the snapshot |
| `npm install` in the Dockerfile | `npm ci` from `package-lock.json` in `fetch`, without install scripts |
| `ADD https://…`, `curl` in a later stage, a model loaded at start | `scripts/update_toolchain add`, loaded and checked in `fetch` |
| a `.dockerignore` that lists what to leave out | an allow list: `*`, then only the paths the Dockerfile takes |
| `ARG TOKEN`, `ENV API_KEY`, `--mount=type=secret` for a private index | the build needs no credentials: PyPI and npm only; a package without a public source is self-provided (REL-03) |
| `RUN useradd app` and `USER app` | `USER 10001:0`; any user ID the platform sets works |
| an entry point with `chown` and `gosu` | owners are set on the host; the program stops with a message that names `--user` |
| `image: myprog:latest`, `restart: always` | a fixed version (`X.Y.Z` or `X`), `unless-stopped` |
| `env_file: .env`, a password in `environment:` | values only through `${NAME:-default}`; secrets as files (SEC-05) |
| `/config` on `/mnt/user/…` or an NFS share | `/config` local (`/mnt/cache/appdata/<program>` on Unraid); only `/data` may be a share |
| a host cron job or Unraid's User Scripts for a schedule | schedules are data of the program; the container runs `serve` |
| a second container (`docker compose run`) next to the running one | `docker compose exec app …`; a second one on the same `/config` is refused |
| a health check with `curl`, a sidecar for it | the image's `HEALTHCHECK` with `python3 -m app health`; never switched off |
| `docker compose down -v` to "start fresh" | deletes the program's data; `docker compose down` keeps the volumes (`aquarium-security` §9) |
| the Docker socket in the dev container for the image tests | `scripts/gates` runs them on the host |
| `pip install` or `brew install` on the host to run a test | `scripts/dev <command>` |
| `--gpus all`, a CUDA image | CPU only (CTR-09) |
| `develop.watch`, a bind mount of `src/` into the program's container | the dev container has the source at `/app`; the program's image is always built |

## 13. Never

- Network in any stage but `fetch`; a download at container start or at run time.
- A package, image, tool or file without its pin and checksum; a tag without a digest; `latest`.
- pip, uv, a compiler or curl in the final image; a `RUN` in the stage `runtime`.
- A secret in the Dockerfile, the image, `.env` (but `DB_PASSWORD`), `environment:` or a deployment file.
- `/config` on a share; `/data` optional; a scheduler of the host.
- A looser hardening, a disabled health check, root as the container's user, a Docker socket in any container.
- A deployment file that was not started with its own parameters.
- A GPU, as an option or for one tool.
- `docker compose down -v`, `docker volume rm`, `docker system prune` without the user's yes.

## 14. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-reference.md](references/guide-reference.md) | any Dockerfile instruction, build option, Compose field or Docker command: what it does and how this template uses it |
| [references/guide-image.md](references/guide-image.md) | changing the Dockerfile or `.dockerignore`; adding a package, a Debian package, a tool or a model file; a failing build; checking the image |
| [references/guide-run.md](references/guide-run.md) | a variable, a secret, a port or a mounted folder; volumes and user IDs; the external database's Compose file; a container that does not start |
| [references/guide-dev.md](references/guide-dev.md) | setting up Docker on a host; the dev container, editors, worktrees; a dev image that does not build |
| [references/guide-deploy.md](references/guide-deploy.md) | writing or changing a file in `deploy/`; the memory limit; the start test; `docs/installation.md` |
| [references/rules-container.md](references/rules-container.md) | the binding rules of platform, base image, runtime, stages, pins, architectures, read-only, time zone, CPU, health check, dev container, deployment targets, volumes and delivery (CTR) |
