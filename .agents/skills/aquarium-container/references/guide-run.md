# Running the container: settings, volumes, secrets, failures

How `compose.yaml` runs the program, how a run setting is added, how volumes and user IDs work, and what to do when a
container does not start. The binding rules are CTR-07, CTR-10, CTR-12 and CTR-13 in
[rules-container.md](rules-container.md), and SEC-05 and SEC-10 in `aquarium-security`.

## 1. `compose.yaml`, setting by setting

`compose.yaml` is the program as it runs on a target. Every deployment file (`guide-deploy.md`) copies these settings.

| Setting | Value | Why |
| --- | --- | --- |
| `build.target: runtime`, `additional_contexts.toolchain` | the final stage, with the local toolchain | the same image the gates test; a deployment file names the published image instead |
| `read_only: true` | the root file system is read-only | a compromised process cannot change the program (CTR-07) |
| `tmpfs: /tmp:size=128m` | temporary files of the tools | in memory, counted toward the container |
| `tmpfs: /run/aquarium:size=33%,mode=1777` | the rack cache every process shares (DAT-18) | a ceiling of a third of the host's memory that reserves nothing; the program refuses to start without it (`cache_not_tmpfs`) |
| `shm_size: 1g` | `/dev/shm` for the files the database engine shares between processes (DAT-11) | Docker's 64 MiB are too little (`shm_too_small`); a ceiling as well |
| `cap_drop: [ALL]`, `no-new-privileges:true` | no Linux capabilities, no way to gain any | nothing in the program needs them (SEC-10) |
| `environment:` | `TZ` and the optional caps, each as `${NAME:-default}` | values from `.env`, never a secret, never `env_file:` |
| `volumes:` | `${CONFIG_PATH:-config}:/config`, `${DATA_PATH:-data}:/data` | named volumes by default, a folder of the host when the user sets one (CTR-13) |
| `stop_grace_period: 60s` | time for `docker stop` | a job finishes its item and saves its state; `serve` counts on it |
| `ports:` | `${HOST_BIND:-127.0.0.1}:${HOST_PORT:-8080}:8080` | only this machine until the user chooses more (SEC-07) |
| `restart: unless-stopped` | back after a crash or a reboot | the program is a service, not a job |
| no `command:`, no `user:` | the image starts `serve` as `10001:0` | a deployment file sets `user:` to the owner of the host folders |

`compose.database.yaml` (block `external-db`) adds the password as the Docker secret `db_password` and, in the profile
`postgres`, `mariadb` or `mysql`, that server by digest in an internal network with no published port, always under the
name `db`. `.env` switches it on with `COMPOSE_FILE` and `COMPOSE_PROFILES`, and names MariaDB or MySQL in
`DB_DIALECT`.

## 2. Adding a run setting

**A variable the user may set** (an address, a path, a cap):

1. An entry in `config/build/environment.toml`: `help` (one line, what it does), `type` (one the structural test knows:
   `timezone`, `address`, `port`, `volume`, `cap`, `host`, `name` …; a new kind needs its check in
   `tests/structure/test_environment.py`), `default`.
2. `compose.yaml`: `NAME: ${NAME:-<default>}`, exactly with the listed default.
3. `.env.example`: `NAME=<default>`, with a comment line when it needs one.
4. Every file in `deploy/`, as the system names variables (an Unraid `Config` of `Type="Variable"`).
5. `docs/installation.md` or `docs/configuration.md`, where the user looks for it.
6. `scripts/dev pytest tests/structure/test_environment.py`.

A setting of `settings.xml` with an environment variable goes the same way, with the setting's own default: any value
that is set, even an empty one, wins over what users stored.

**A secret** (a key, a token, a password the program reads):

1. The program reads it by name through `parts.secrets` in `src/app/wiring.py` (`aquarium-security`, guide-secrets).
2. `compose.yaml`: `secrets: [<name>]` at the service, and at the end `secrets: <name>: file: ./.secrets/<name>`.
3. The file lives in `.secrets/` (`chmod 700` for the folder, `chmod 644` for the file, because Docker without Swarm
   mounts it as it is and the container's user must read it).
4. Every file in `deploy/`: a read-only file at `/run/secrets/<name>` (Unraid: a `Path` with `Mode` `ro`).
5. The table of secrets in `docs/configuration.md`.

Never `environment:`, `.env` or a build argument for a secret; `DB_PASSWORD` is the single exception the user may
choose (SEC-05).

**A folder outside the program** (photos on a share, scans to read):

1. An entry under `external_paths` in `config/backend/app_config.yaml`: the container path, `read_only`, the purpose
   (`aquarium-data`).
2. A mount in `compose.yaml`, `:ro` when it is read-only, with a variable for the host path when users differ.
3. Every file in `deploy/`, `docs/data.md`.

**A port**: only with a building block that needs one (`external-access`: `8081` for MCP), as `EXPOSE` in the
Dockerfile and a commented line in `compose.yaml` until the user opens it.

All files change in one commit, and every deployment file is tested again (SET-06, `guide-deploy.md` §5).

## 3. Volumes and user IDs

| Path | Must | Never |
| --- | --- | --- |
| `/config` | a named volume or a folder on a local disk; room for the data about three times over (backups are built there first) | a network share, Unraid's `/mnt/user/…` (FUSE), a cloud folder; the program refuses (`config_volume_network`, `config_volume_fuse`, `config_volume_unsafe`) |
| `/data` | mounted; on a share is fine; best on another disk than `/config` | missing: the program refuses (`data_volume_not_mounted`) instead of writing into the container |
| `/run/secrets/<name>` | read-only files | variables |

**Who owns what.** The image runs as `10001:0` and with any user ID the platform sets; nothing changes owners as root.

- **Named volumes** need nothing: the image creates their mount points owned by `10001:0`, group-writable with the
  setgid bit, and the program creates everything group-writable (umask `007`).
- **Folders of the host** (bind mounts) must belong to the container's user or its group. Set the container's user to
  the folders' owner (`user: "1000:1000"` in Compose, `--user 99:100` on Unraid), or give the folders to the user the
  container runs as. The program stops with `config_volume_not_writable` or `data_volume_not_writable` and names both.
- **Commands** run as the container's user: `docker compose exec app <program> …`, never with `--user` of another ID
  (`cache_folder_foreign`).

**`/data` and its markers.** The first start writes `.aquarium` into `/data` and each folder; `/config/data.id`
records which data volume belongs to the config volume. A share that failed to mount, foreign content or another
volume stops the start (`data_volume_marker_missing`, `data_volume_changed`); after a deliberate move,
`ACCEPT_NEW_DATA_VOLUME=true` once.

## 4. One container per `/config`

The program is one container running `serve`. A command runs inside it:

```bash
docker compose exec app <program> <command>       # while it runs
docker compose run --rm app <command>             # only while it is stopped
```

A second container on the same `/config` is refused while the first works with the databases
(`database_other_container`): each container keeps its own shared files of the databases in its `/dev/shm`. In tests
and scripts, wait for the container through `docker exec`, never by starting another one on its volumes.

## 5. Starting, stopping, looking

| Want | Command |
| --- | --- |
| start, rebuild when the source changed | `docker compose up -d --build` |
| state and health | `docker compose ps`, `docker inspect --format '{{.State.Health.Status}}' <container>` |
| the log | `docker compose logs -f app` (the one-time setup code is the event `web_setup_code`) |
| why it is unhealthy | `docker compose exec app <program> health` names the failed checks |
| stop, keep the data | `docker compose down` |
| a value Compose would use, without printing secrets | `docker compose config --quiet` (only valid or not); never paste the full `config` output into a log or a chat |

`docker compose down -v` deletes the program's data and needs the user's yes (`aquarium-security` §9).

## 6. When the container does not start

The program refuses a host that would damage its data, with an event that names the cause and the fix
(`docs/troubleshooting.md`). The first look is `docker compose logs app`.

| Event | Cause | Fix in the container's settings |
| --- | --- | --- |
| `config_volume_network`, `config_volume_fuse`, `config_volume_unsafe` | `/config` on a share, FUSE or a file system whose locks fail | a local disk or a named volume |
| `config_volume_not_writable`, `data_volume_not_writable` | the user ID does not own the folder | `user:` set to the owner, or the owner changed on the host |
| `data_volume_not_mounted`, `data_volume_marker_missing`, `data_volume_changed` | `/data` missing, foreign or another volume | mount the right one; `ACCEPT_NEW_DATA_VOLUME=true` only after a deliberate move |
| `shm_too_small`, `shm_unusable` | no `shm_size`, so Docker's 64 MiB | `shm_size: 1g` (`--shm-size 1g`) |
| `cache_not_tmpfs`, `cache_tmpfs_too_small` | the `tmpfs` at `/run/aquarium` is missing or below 64 MiB | `/run/aquarium:size=33%,mode=1777` |
| `kernel_too_old` | the host's kernel is older than 5.3 | a newer host system; `scripts/doctor` checks it before |
| `database_other_container` | a second container on the same `/config` | `docker exec` into the running one |
| exit code `6`, every page 503 | an update failed and was rolled back, or an older image found newer data | the previous image (`docs/installation.md`, Updates) |
| port already allocated | another service uses the host port | `HOST_PORT` in `.env` |

Never fix a refusal by removing the check, by running as root, by mounting `/config` elsewhere "for now", or by
loosening the hardening.
