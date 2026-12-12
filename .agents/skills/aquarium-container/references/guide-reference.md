# Docker reference: Dockerfile, build, Compose and commands

Everything about Docker an agent needs for an Aquarium program, in the form this template uses it. Look things up
here, not in memory and not on the web: an instruction, flag or field that is not here is one an Aquarium program does
not need. If a change seems to need one anyway, the agent stops and explains to the user why (PRI-05). The binding
rules are CTR-01 to CTR-14 in [rules-container.md](rules-container.md); how the template's own files use what follows
is in [guide-image.md](guide-image.md), [guide-run.md](guide-run.md) and [guide-deploy.md](guide-deploy.md).

## 1. Dockerfile instructions

| Instruction | What it does | Here |
| --- | --- | --- |
| `FROM <image>@sha256:<digest> AS <name>` | starts a stage on an image or an earlier stage; `FROM <stage>` builds on a stage of the same file, `FROM scratch` on nothing | every image by digest from `ARG BASE_IMAGE`/`UV_IMAGE`; every stage named, never addressed by number |
| `ARG NAME[=default]` | a value for the build only. An `ARG` before the first `FROM` is usable only in `FROM` lines; a stage that needs it declares `ARG NAME` again. Its value shows in `docker history` wherever a `RUN` used it | the two image pins; `ARG TARGETARCH` in the stages that branch per architecture (§3). Never a secret |
| `ENV NAME=value` | stays in the image and in every container made from it; later stages inherit it | only in `runtime` and `dev`: `PATH`, `PYTHONPATH`, the `PYTHON*` switches, `HOME=/tmp` |
| `RUN` | runs a command and stores the changed files as a layer | after `fetch` always `RUN --network=none`, mostly as a heredoc (below); never in `runtime` |
| `COPY <src> <dest>` | copies from the build context; `--from=<stage or context>` from a stage or a named context; `--chown=<uid>:<gid>` sets the owner (numeric IDs, since the names of `/etc/passwd` may not exist); `--chmod=<mode>` the mode | every path of the context must be admitted by `.dockerignore` (§4); `runtime` takes everything with `COPY --from=build` |
| `ADD` | like `COPY`, but also loads URLs and unpacks local tar archives by itself | never: a download belongs to `fetch` with its checksum, an archive is unpacked explicitly |
| `WORKDIR /path` | sets the folder of later instructions and of the container, and creates it | `/app` |
| `USER <uid>:<gid>` | the user of later `RUN`s and of the container | `USER 10001:0` in `runtime`, numeric; any ID the platform sets works (CTR-13) |
| `EXPOSE <port>` | documents a port; it publishes nothing (that is `ports:` in Compose) | `8080`; `8081` with `external-access` |
| `HEALTHCHECK [options] CMD [...]` | a command Docker runs in the container; exit code 0 is healthy. Options and their defaults: `--interval=30s`, `--timeout=30s`, `--start-period=0s`, `--start-interval=5s`, `--retries=3`. Failures within the start period do not count; one success ends it. Only the last `HEALTHCHECK` of the final stage counts; `HEALTHCHECK NONE` switches it off | `--interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python3", "-m", "app", "health"]`; never switched off (CTR-10) |
| `ENTRYPOINT [...]`, `CMD [...]` | the program and its default arguments. In exec form (a JSON array, double quotes) the program is process 1 and receives the stop signal itself; in shell form (`CMD serve`) `/bin/sh -c` is process 1 and the program never sees the signal. Arguments after the image name in `docker run`, and `command:` in Compose, replace `CMD`; `--entrypoint` and `entrypoint:` replace `ENTRYPOINT` | `ENTRYPOINT ["python3", "-m", "app"]`, `CMD ["serve"]`; always exec form |
| `LABEL key="value"` | metadata of the image (`org.opencontainers.image.*` are the common keys) | title, description, version, licenses, source from `pyproject.toml` (a structural test compares them); never `created` or `revision` |
| `STOPSIGNAL` | the signal `docker stop` sends first (default `SIGTERM`) | not set: `serve` stops on `SIGTERM` |
| `VOLUME`, `ONBUILD`, `SHELL`, `MAINTAINER` | an anonymous volume per container; instructions run in a later image; another shell; an old author field | never: volumes come from the run settings (CTR-13) |

**Heredocs.** `RUN <<'EOF' … EOF` runs the lines between as one script with `/bin/sh`. The quoted delimiter passes the
text to the shell unchanged; `ARG` and `ENV` values are in the shell's environment and expand when it runs. The
template starts every heredoc with `set -eu`, so that a failing line and an unset variable stop the build.

**`RUN` options.** `--network=none` (no network at all), `default`, or `host`. `--mount=type=<type>,…` makes something
visible to this one `RUN` only, never stored in a layer:

| Type | Use | Here |
| --- | --- | --- |
| `bind,from=<stage or context>,source=<path>,target=<path>` | files of a stage, a named context or the build context, read-only (`rw` allows writes that are thrown away) | every stage after `fetch` reads `/fetch` this way |
| `cache,target=<path>` | a folder kept between builds, for a package manager's downloads | not needed: later stages are offline, `fetch` cleans its own caches |
| `secret,id=<id>` | a credential as a file under `/run/secrets/<id>` for this `RUN` | never: the build needs no credentials (PyPI and npm only; REL-03) |
| `ssh` | the host's SSH agent for this `RUN` | never |
| `tmpfs,target=<path>` | an empty folder in memory | when a step needs scratch space that must not land in a layer |

## 2. How the build caches

- Each instruction is one step. A step is taken from the cache while its instruction text and its inputs are the same:
  for `COPY` the checksums of the copied files, for `RUN` the command text and the bind mounts. **A step that runs
  again runs every later step of its stage again**, and every stage built on it.
- A `RUN` does not notice that a file on the internet changed: only the pin and checksum in `targets.toml` change the
  step, which is why every download is pinned (CTR-05).
- So: what changes rarely comes first, the program's code last. In the template `fetch` depends only on the lock files
  and `targets.toml`; a change of code rebuilds `build` and `runtime` only (guide-image.md §5).
- `docker compose --progress=plain build app` shows each step, `CACHED` where it was taken from the cache;
  `docker buildx du` shows the size of the build cache, `docker system df` the space of images, containers, volumes
  and cache.

## 3. Architectures

- BuildKit sets `TARGETPLATFORM` (`linux/amd64`, `linux/arm64`), `TARGETOS`, `TARGETARCH` (`amd64`, `arm64`) and
  `BUILDPLATFORM` by itself; a stage sees them only after `ARG TARGETARCH` (or the other name) inside the stage. The
  template's `fetch` and `dev` branch on it and stop with a message on any other value.
- A build without `--platform` builds for the machine it runs on. `docker buildx build --platform linux/arm64 …` on an
  x86-64 machine needs QEMU emulation, which is slow and not a reliable judge; the template builds each architecture
  natively, the other one in the CI (CTR-06).
- `docker image save --platform <platform> -o <file>.tar <image>` writes one architecture of an image as a file;
  `docker load -i <file>.tar` reads it on the target (CTR-14).

## 4. Build context and `.dockerignore`

- The build context is the folder given to the build (`.` here); only its files can be copied or bind-mounted.
  A **named context** adds a second folder under a name: `additional_contexts: {toolchain: ./toolchain}` in Compose,
  `--build-context toolchain=toolchain` with `docker buildx build`; the Dockerfile reads it with
  `--from=toolchain` like a stage.
- `.dockerignore` at the root of a context decides what the build sees. Patterns are relative to that root; `*`
  matches within one folder, `**` across folders; a line starting with `!` admits again; **the last matching line
  wins**. The template's file is an allow list: `*` first, then one `!<path>` per path the Dockerfile takes. A path
  missing there fails the build with `not found`, and a structural test reports it first. The named context
  `toolchain` has its own `.dockerignore`.

## 5. Compose files

**Form.** `compose.yaml` without a `version:` key (Compose warns that it is obsolete). The project name is the
folder's name unless `name:` or `-p` sets one; containers, volumes and networks carry it as prefix.

**Variables.** In a Compose file:

| Form | Value |
| --- | --- |
| `${NAME}` | the value, empty when unset (with a warning) |
| `${NAME:-default}` | the default when `NAME` is unset **or empty** |
| `${NAME-default}` | the default only when `NAME` is unset |
| `${NAME:?message}` | stops with the message when `NAME` is unset or empty |
| `$$` | a literal `$` |

The values come from the shell first, then from the file `.env` beside the Compose file. `.env` only fills the Compose
file: the container sees a value only through `environment:` (the template never uses `env_file:`, SEC-05).
`.env` holds `NAME=value` lines and `#` comments. `COMPOSE_FILE` in `.env` names the Compose files to combine, separated
by `:` (on Windows `;`), which is how `compose.database.yaml` is switched on; `docker compose config --environment`
shows the values that were used.

**Several files.** `-f a.yaml -f b.yaml` (or `COMPOSE_FILE`) merges them in order: single values of the later file
win; `environment:`, `labels:` and other mappings merge by key; `ports:` and `tmpfs:` add up; `volumes:` merge by the
path in the container; `command:` and `entrypoint:` are replaced whole.

**Service fields an Aquarium program uses:**

| Field | Meaning | Here |
| --- | --- | --- |
| `build: {context, target, additional_contexts}` | how Compose builds the image | `context: .`, `target: runtime`, the context `toolchain` |
| `image:`, `pull_policy:` | the image to run; `never` takes only a local image | deployment files use `image:` with a fixed tag; a local image with `pull_policy: never` (CTR-12) |
| `read_only: true` | root file system read-only: a write outside volumes and `tmpfs` fails with `Read-only file system` | always (CTR-07) |
| `tmpfs: ["/tmp:size=128m", …]` | a folder in memory, counted toward the container's memory; `size=` in bytes, `k`, `m`, `g` or `%` of the host's memory, `mode=` its rights | `/tmp:size=128m`, `/run/aquarium:size=33%,mode=1777` |
| `shm_size:` | the size of `/dev/shm` (Docker's default is 64 MiB) | `1g` (DAT-11) |
| `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]` | no Linux capabilities; no process may gain rights (setuid) | always (SEC-10) |
| `user: "<uid>:<gid>"` | the user the container runs as, instead of the image's `USER` | the IDs that own the folders on the system (CTR-12) |
| `environment:` | variables of the container, as a mapping | only names from `config/build/environment.toml`, each as `${NAME:-default}` |
| `volumes:` | short form `<source>:<target>[:ro]`: a source with `/` or `.` is a folder of the host (bind mount), a plain name a named volume (declared under top-level `volumes:`) | `/config`, `/data`, external folders (`:ro` when read-only) |
| `ports:` | `[<host IP>:]<host port>:<container port>`; without a host IP the port is open on every interface of the host | `${HOST_BIND:-127.0.0.1}:${HOST_PORT:-8080}:8080` |
| `secrets:` | at the service the names, at the top level each with `file:` (a file of the host) or `environment:`; mounted read-only at `/run/secrets/<name>` | every secret (SEC-05) |
| `stop_grace_period:` | how long `docker stop` waits after the stop signal before it kills (default 10 s) | `60s` |
| `restart:` | `no`, `always`, `on-failure[:n]`, `unless-stopped` | `unless-stopped` |
| `healthcheck:` | replaces the image's health check (`test`, `interval`, `timeout`, `retries`, `start_period`, `start_interval`, `disable: true`) | not set: the image's check applies; never `disable` |
| `depends_on: {<service>: {condition: service_healthy}}` | start order: `service_started` (default), `service_healthy`, `service_completed_successfully` | the program after its database server in `compose.database.yaml` |
| `profiles: [<name>]` | a service starts only with `--profile <name>` or `COMPOSE_PROFILES=<name>` in `.env` | PostgreSQL in the profile `postgres`, MariaDB in `mariadb`, MySQL in `mysql` |
| `mem_limit:` | the container's memory limit | only on the user's yes (CTR-12) |
| `x-<name>:` at the top level | an extension Compose ignores; systems read their own (`x-casaos`) | CasaOS |

**Behavior that matters here:**

- **Named volume or folder of the host.** An empty named volume is filled with what the image has at that path, owner
  included, on its first use; a folder of the host is used as it is, with its owner. That is why the template's
  volumes are writable for group `0`, and why a folder of the host must belong to the user the container runs as
  (CTR-13).
- **Published ports pass the host's firewall.** Docker writes its own packet rules, so a firewall such as `ufw` does
  not block a published port. Only the host IP in `ports:` keeps a port local (`127.0.0.1` by default here).
- **Health and restarts.** The health status is `starting`, `healthy` or `unhealthy`. Docker restarts a container by
  its `restart:` policy only when its process ends; an `unhealthy` container keeps running. `unless-stopped` restarts it
  after an exit and after a reboot of the host, unless the user stopped it.
- **Stopping.** `docker stop` sends `SIGTERM`, waits the grace period, then sends `SIGKILL`. Exit code `143` means it
  ended on `SIGTERM`, `137` on `SIGKILL` (a kill, or the memory limit: `OOMKilled` in `docker inspect`).

## 6. Commands

| Command | Does |
| --- | --- |
| `docker compose up -d [--build] [--wait]` | starts in the background; `--build` builds first; `--wait` returns when the services are healthy |
| `docker compose down` | stops and removes containers and network; volumes stay (`-v` deletes them, `aquarium-security` §9) |
| `docker compose stop`, `start`, `restart` | stops, starts or restarts without removing |
| `docker compose ps [-a]`, `docker compose logs -f -n 100 [-t] app` | state and health; the last 100 log lines and the following ones, with `-t` timestamps |
| `docker compose exec [-T] [-u <uid>] [-e NAME=value] app <command>` | a command in the running container; `-T` without a terminal (in scripts) |
| `docker compose run --rm [--no-deps] app <command>` | a new container for one command, removed after; refused here while the program runs (CTR-10) |
| `docker compose --progress=plain build [--no-cache] [--pull] app` | builds the image, every step visible; `--no-cache` builds every step again; `--pull` asks the registry for the base images |
| `docker compose config --quiet`, `--services`, `--images`, `--environment` | validates the file without printing its values; lists services, images, the variables used |
| `docker compose -f <file> --profile <name> …`, `docker compose -p <name> …` | another file, a profile, another project name |
| `docker buildx build --build-context toolchain=toolchain --target runtime [--platform <p>] [--load] .` | the build without Compose; `--load` puts the result into the local images |
| `docker inspect --format '{{.State.Health.Status}}' <container>` | the health status; `'{{json .State.Health}}'` the last checks with their output |
| `docker inspect --format '{{.State.ExitCode}} {{.State.OOMKilled}}' <container>` | why a container ended |
| `docker image inspect <image>`, `docker history <image>` | user, labels, health check, entry point; the layers and their sizes |
| `docker stats --no-stream` | memory and CPU of every running container, once |
| `docker image save --platform <p> -o <file>.tar <image>`, `docker load -i <file>.tar` | an image as a file, and back |
| `docker system df`, `docker buildx du` | the space Docker uses, the build cache |

Commands that delete (`down -v`, `volume rm`, the `prune` commands, `rm -f`) need the user's yes after the agent said
exactly what is lost (`aquarium-security` §9).
