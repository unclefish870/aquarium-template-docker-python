# Deployment files: writing and testing them

How the agent writes the file for each deployment target the user runs, and how it proves the file works before the
user tries it. The binding rule is CTR-12 in [rules-container.md](rules-container.md), with SET-06 in `aquarium-setup`.

## 1. Before writing

Collect what every file needs; most of it is in `records/plan.md` and the repository:

| Item | From |
| --- | --- |
| program name and image: `ghcr.io/<owner>/<program>` when the project publishes, otherwise `localhost/<program>` (CTR-14) | `pyproject.toml`, `permissions`, the owner |
| the tag | the version to run, `X.Y.Z` or the major `X` as the user chose (REL-09); never `latest` |
| the targets | `deployment_targets` (PLN-02) |
| the secrets | the table in `docs/configuration.md` that applies to the program's blocks |
| the external folders | `external_paths` in `config/backend/app_config.yaml`, with `read_only` |
| the variables | `config/build/environment.toml` |
| the ports | `8080`; `8081` with `external-access` |
| the external database | block `external-db` and `db_password_way` (SEC-05) |
| the memory limit | the user's answer (§6) |

The table of systems in CTR-12 is the reference for format, menus and paths. If the system on the user's machine shows
something else (a menu moved, a field renamed), what the user sees wins: the agent adapts the file, proves it with the
start test (§7) and notes the difference in `docs/installation.md`.

## 2. The list every file meets

Image with a fixed tag · no command · port `8080` (and `8081`) · `/config` local · `/data` required ·
every external folder (`:ro` when read-only) · secrets as read-only files at `/run/secrets/<name>` · the user ID that
owns the folders · `TZ`, the two caps, only names of `environment.toml` · read-only root, `tmpfs` `/tmp` 128 MiB and
`/run/aquarium` `size=33%,mode=1777`, `shm_size` 1 GiB, all capabilities dropped, `no-new-privileges`, 60 seconds to
stop · the image's health check · the web interface's link · restart `unless-stopped` or the system's equivalent ·
Docker's log file at most three files of 10 MB (`json-file`), unless the system limits it itself (Unraid does) ·
a memory limit only on a yes · the caps among the advanced settings, empty, each with one line on what it does.

## 3. Files in Compose form

`deploy/compose/compose.yaml` is the base for every system that takes a Compose file:

```yaml
# <Program> with Docker Compose: docker compose up -d. Values from .env beside this file (.env.example in the
# repository); secrets as files in .secrets/. docs/installation.md explains each setting.
services:
  app:
    image: ghcr.io/<owner>/<program>:1.0.0
    # Without publishing: image: localhost/<program>:1.0.0 and pull_policy: never (CTR-14).
    # The owner of the folders of CONFIG_PATH and DATA_PATH; 10001:0 for Docker's named volumes.
    user: "10001:0"
    read_only: true
    tmpfs:
      - /tmp:size=128m
      - /run/aquarium:size=33%,mode=1777
    shm_size: 1g
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    environment:
      TZ: ${TZ:-Etc/UTC}
      # Optional caps, empty: the program fits web workers and jobs to the machine alone.
      WEB_MAX_WORKERS: ${WEB_MAX_WORKERS:-}
      JOBS_MAX_PARALLEL: ${JOBS_MAX_PARALLEL:-}
    volumes:
      - ${CONFIG_PATH:-config}:/config        # a local disk, never a share
      - ${DATA_PATH:-data}:/data              # also a share; holds the backups
      # - /media/photos:/media/photos:ro      # each entry of external_paths
    # Each secret the user sets, as a file in .secrets/ (docs/configuration.md, Secrets):
    # secrets:
    #   - backup_signing_key
    stop_grace_period: 60s
    ports:
      - ${HOST_BIND:-127.0.0.1}:${HOST_PORT:-8080}:8080
    restart: unless-stopped
    logging:                                  # Docker's log file grows without end unless limited
      driver: json-file
      options:
        max-size: 10m
        max-file: "3"

volumes:
  config:
  data:

# secrets:
#   backup_signing_key:
#     file: ./.secrets/backup_signing_key
```

Switch on only the secrets the user sets: Compose refuses to start when a named file is missing, and the program can
do without most of them (it generates `backup_signing_key` itself). The other systems change only what their table in
CTR-12 names:

| System | Changes against the base |
| --- | --- |
| TrueNAS SCALE (`deploy/truenas/compose.yaml`) | fixed host paths below a dataset (`/mnt/<pool>/<program>/config`, …/data); `user: "568:568"`; no `.env`, so values stand in the file; secrets as files below the dataset |
| Synology (`deploy/synology/compose.yaml`) | host paths below `/volume1/docker/<program>/` and a shared folder for `/data`; the user's IDs (`id <user>` on the NAS); `docs/installation.md` lists every folder to create first, as Container Manager creates none |
| Portainer (`deploy/portainer/compose.yaml`) | the `${NAME:-default}` stay, their values go into the stack's environment variables; host paths absolute |
| CasaOS (`deploy/casaos/compose.yaml`) | `name: <program>`, host paths below `/DATA/AppData/<program>/`, and a top-level `x-casaos` block (below) |
| Docker Compose (`deploy/compose/compose.yaml`) | the base above |

```yaml
x-casaos:
  architectures: [amd64, arm64]      # the architectures of [toolchain]
  main: app
  index: /
  port_map: "8080"
  title:
    en_us: <Program>
  icon: https://raw.githubusercontent.com/<owner>/<program>/main/<path to the icon>
```

Where a system refuses top-level `secrets:`, a read-only mount of the file to `/run/secrets/<name>` is the same for
the program.

## 4. The Unraid file

`deploy/unraid/<program>.xml`, installed through Docker → Add Container with its raw address as `TemplateURL`. In a
project that does not publish, `Repository` is `localhost/<program>:X.Y.Z` (loaded with `docker load` first),
`TemplateURL`, `Support` and `Project` are left out, `Icon` stays empty, and `docs/installation.md` says to copy the file to
`/boot/config/plugins/dockerMan/templates-user/my-<program>.xml`; Unraid's update check then shows "not available",
which is expected:

```xml
<?xml version="1.0"?>
<Container version="2">
  <Name><program></Name>
  <Repository>ghcr.io/<owner>/<program>:1.0.0</Repository>
  <Network>bridge</Network>
  <WebUI>http://[IP]:[PORT:8080]/</WebUI>
  <Icon>https://raw.githubusercontent.com/<owner>/<program>/main/<path to the icon></Icon>
  <Overview>One paragraph: what the program does.</Overview>
  <Category>Tools:</Category>
  <Support>https://github.com/<owner>/<program>/issues</Support>
  <Project>https://github.com/<owner>/<program></Project>
  <TemplateURL>https://raw.githubusercontent.com/<owner>/<program>/main/deploy/unraid/<program>.xml</TemplateURL>
  <ExtraParams>--user 99:100 --read-only --tmpfs /tmp:size=128m --tmpfs /run/aquarium:size=33%,mode=1777 --shm-size 1g --cap-drop ALL --security-opt no-new-privileges:true --stop-timeout 60</ExtraParams>
  <Config Name="Web interface" Target="8080" Default="8080" Mode="tcp" Type="Port" Display="always" Required="true" Mask="false" Description="Port of the web interface">8080</Config>
  <Config Name="Program data" Target="/config" Default="/mnt/cache/appdata/<program>" Mode="rw" Type="Path" Display="always" Required="true" Mask="false" Description="On the pool by its own path, never /mnt/user">/mnt/cache/appdata/<program></Config>
  <Config Name="Data and backups" Target="/data" Default="/mnt/user/<program>" Mode="rw" Type="Path" Display="always" Required="true" Mask="false" Description="A share, best on another disk than the program data">/mnt/user/<program></Config>
  <Config Name="Time zone" Target="TZ" Default="Etc/UTC" Mode="" Type="Variable" Display="always" Required="false" Mask="false" Description="For example Europe/Berlin">Etc/UTC</Config>
  <Config Name="Web workers (cap)" Target="WEB_MAX_WORKERS" Default="" Mode="" Type="Variable" Display="advanced" Required="false" Mask="false" Description="Empty: the program decides; a number caps the web workers, at least 2"></Config>
  <Config Name="Jobs at a time (cap)" Target="JOBS_MAX_PARALLEL" Default="" Mode="" Type="Variable" Display="advanced" Required="false" Mask="false" Description="Empty: the program decides; a number caps the jobs, at least 1"></Config>
</Container>
```

- One `Config` per port, path, variable and secret; a secret is a `Path` with `Target="/run/secrets/<name>"`,
  `Mode="ro"`, the file on the server readable only by `root` and the container's user.
- Restart is Unraid's autostart switch on the Docker tab; `docs/installation.md` tells the user to switch it on.
- A memory limit is `--memory <value>` at the end of `ExtraParams`, only on a yes.

## 5. The external database

With the block `external-db`, the program's file gets `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the
password by `db_password_way`: the secret `db_password`, or the variable `DB_PASSWORD` (`Mask="true"` on Unraid, a
stack variable in Portainer, `.env` with Compose). Unless the user already runs a server, the one they chose comes
along, from its image by digest as in `compose.database.yaml`: a second service in the same Compose file, in an
internal network without a published port; on Unraid a second file `deploy/unraid/<program>-db.xml` with its data in
`/mnt/cache/appdata/<program>-db`, both containers in a custom Docker network created once, `DB_HOST` the server's
container name. The start test runs both together. A SQLite file needs no second container: its folder is one more
mount, on a local disk (on Unraid `/mnt/cache/…`, never `/mnt/user/…`), and `DB_NAME` its path in the container.

## 6. The memory limit

Ask before writing, as a preference (PRI-09), with both sides:

> Should the container get a memory limit? **With one**, the program keeps itself within that share and steps down at
> 85% of it; if memory still runs out, only a process of this container ends and the program restarts it, and other
> containers notice nothing. **Without one**, the program measures against the whole machine's free memory and yields
> late; when the machine runs out, the system may end the largest process, possibly another container or a service of
> the NAS. A limit that is too low keeps the program in its emergency mode or ends large jobs.

On a yes, measure: the peak of `docker stats --no-stream` during the start test (§7) and the load test, plus half of
it; the user confirms the value. It goes in as `mem_limit` (Compose) or `--memory` (Unraid). `docs/installation.md`
explains the limit and where to change it, with or without one.

## 7. The start test

For every new or changed file, until all three steps pass. The test names everything after `deploytest` and removes
only what it made.

**1. Syntax.**

```bash
docker compose -f deploy/<target>/compose.yaml config --quiet
scripts/dev python3 -c 'from defusedxml.ElementTree import parse
root = parse("deploy/unraid/<program>.xml").getroot()
need = ["Name", "Repository", "Network", "WebUI", "Icon", "Overview", "Category", "ExtraParams"]
need += ["Support", "Project", "TemplateURL"]   # only in a project on GitHub
print([n for n in need if root.find(n) is None] or "ok")'
```

**2. Start with the same parameters.** Build the image and give it the file's name, make empty folders owned by the
file's user, and point only the host paths at them:

```bash
image=ghcr.io/<owner>/<program>:1.0.0   # without publishing: localhost/<program>:1.0.0
docker compose build app && docker tag "$(docker compose config --images app)" "$image"
work=$(mktemp -d)
docker run --rm --user 0 --entrypoint sh -v "$work:/w" "$image" -c 'mkdir -p /w/config /w/data /w/secrets && chown -R 568:568 /w'
sed "s#/mnt/<pool>/<program>#$work#g" deploy/truenas/compose.yaml > "$work/compose.yaml"
docker compose -p deploytest -f "$work/compose.yaml" up -d
```

For Unraid, translate the XML into the `docker run` Unraid builds: each `Port` → `-p <value>:<Target>`, each `Path`
→ `-v <value>:<Target>[:ro]`, each `Variable` → `-e <Target>=<value>`, then `ExtraParams`, then the `Repository`:

```bash
docker run -d --name deploytest --network bridge -p 18080:8080 \
  -v "$work/config:/config" -v "$work/data:/data" -e TZ=Etc/UTC \
  --user 99:100 --read-only --tmpfs /tmp:size=128m --tmpfs /run/aquarium:size=33%,mode=1777 --shm-size 1g \
  --cap-drop ALL --security-opt no-new-privileges:true --stop-timeout 60 "$image"
```

**3. Result.**

```bash
c=<container>   # docker compose -p deploytest ps -q app, or deploytest
until [ "$(docker inspect --format '{{.State.Health.Status}}' "$c")" != starting ]; do sleep 2; done
docker inspect --format '{{.State.Health.Status}}' "$c"                 # healthy
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<port>/health   # 200
docker exec "$c" find /config -not -user <uid> -print -quit              # prints nothing
time docker stop "$c"; docker inspect --format '{{.State.ExitCode}}' "$c"   # well below 60 s, and 0 (137 = killed)
```

Then remove what the test made: `docker compose -p deploytest -f "$work/compose.yaml" down -v` (or `docker rm
deploytest`), the folders through the image as root as they were made
(`docker run --rm --user 0 --entrypoint rm -v "$work:/w" "$image" -rf /w/config /w/data /w/secrets`), then `$work`
and the extra tag. A step that fails is fixed in the file, and the three steps run again.

## 8. `docs/installation.md`

One section per target, written for the user of that system: where to install (the menu path), each field with its
value and why (`/config` local, `/data` a share, the user ID), the folders to create first, the secrets and how to put
them on the system, the memory limit, the first start (the setup code in the log), updating (a new tag), going back
(the previous tag and the backup the update made), removing (what stays on the disks). The Docker Desktop license note
and the Linux environment per host come at the top (CTR-01).

## 9. Keeping the files right

- A run setting that changes (a volume, an external folder, a secret, a variable, a port) changes every file in
  `deploy/` and `compose.yaml` in the same commit, and each file passes §7 again (SET-06).
- A new target is a step of its own: its row of CTR-12 (or, for a system not in the table, its form as the user
  shows it), the file, the test, its section in `docs/installation.md`.
- A new release changes the tag in every file (`aquarium-release`).
