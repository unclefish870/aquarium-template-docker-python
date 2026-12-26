# Installation

## Overview

For everyone who installs the program: the shortest path from a computer without Docker to a running program first, then
the Linux environment of each kind of computer, the check of a computer, disk space and Docker's build cache, the
volumes and their owner, ports, the values in `.env`, the time zone, secrets, updates and the way back, a move to a new
computer, removal, other systems such as a NAS, a server in the cloud, and a reverse proxy with HTTPS. Running it day by day (logs, jobs,
status, capacity) is in [operations.md](operations.md); every setting is in [configuration.md](configuration.md).

## From nothing to a running program

The way for a reader who has never used Docker, on one computer. It ends with the program in the browser at
`http://localhost:8080`. On Linux the steps are the same from step 2 on.
Aquarium is developed this way, on Windows with WSL2 (Ubuntu, x86-64 and ARM64). <!-- aquarium:template -->

**1. A Linux environment.** The program runs in a Linux container, and Docker needs Linux for that.

- **Windows:** open PowerShell as administrator and run `wsl --install`; restart when it asks. Windows then opens
  Ubuntu, which asks for a user name and a password for Linux. From now on, every command runs in this Ubuntu
  window, never in PowerShell.
- **Linux:** nothing to do.
- **macOS:** a Linux VM with Docker, chosen from the [options for macOS](#the-linux-environment-per-computer), and
  Git (`xcode-select --install`); then continue with step 3.

**2. Docker and Git.** In Ubuntu (another Linux takes its own packages,
[see below](#the-linux-environment-per-computer)), install Docker Engine with its Compose and buildx plugins from
Docker's own repository, as [Docker's guide for Ubuntu](https://docs.docker.com/engine/install/ubuntu/) shows (the
packages `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`, `docker-compose-plugin`). Ubuntu brings
Git; otherwise `sudo apt install git`. Then allow your user to use Docker, and sign out and in again (on Windows: close
the Ubuntu window, run `wsl --shutdown` in PowerShell, open Ubuntu again):

```bash
sudo usermod -aG docker "$USER"
```

**3. The source.** Keep it in your Linux home folder, never on a Windows drive (`/mnt/c/…`), where the file system
is slow and loses the rights of the files:

```bash
cd ~
git clone https://github.com/unclefish870/aquarium-template-docker-python.git
cd aquarium-template-docker-python
```
<!-- aquarium:begin template -->

For a project of your own, create its repository as the README's quickstart shows; the steps below stay the same.
<!-- aquarium:end template -->

**4. Check the computer.** `scripts/doctor` names everything that is missing or too small, with the fix for this
system ([Checking a computer](#checking-a-computer)):

```bash
scripts/doctor
```

**5. Build and start.** The first build downloads and checks everything once; later builds come from Docker's cache:

```bash
scripts/update_toolchain fetch
docker compose up --build -d
```

**6. Sign in.** Open `http://localhost:8080` (on Windows in the Windows browser; WSL passes `localhost` on). The
setup page asks for a one-time code, which the program writes to its log:

```bash
docker compose logs app | grep web_setup_code
```

The line holds `code=…`. Type the code, then a name and a password for the first administrator. The program then
opens its first page, **Status**.

**7. Stop and start.** `docker compose stop` stops the program, `docker compose start` starts it again;
it also starts by itself with Docker (`restart: unless-stopped`). The data stays in the volumes
([Volumes](#volumes)). A command in the running program: `docker compose exec app aquarium <command>`, for example
`docker compose exec app aquarium status`.

## The Linux environment per computer

On the computer only Docker (with Compose and buildx) and Git are needed; everything else lives in the image.

| Computer | Linux environment | Good to know |
| --- | --- | --- |
| Linux (Debian, Ubuntu, Fedora, Arch and their relatives) | none more | Docker Engine from Docker's repository, or on Arch `sudo pacman -S docker docker-buildx docker-compose` and `sudo systemctl enable --now docker`; kernel 5.3 or later |
| Windows (x86-64 and ARM64) | WSL2 with a Linux distribution, Docker Engine inside it | the project in the Linux file system of WSL; WSL1 does not work. Instead of Docker Engine, Docker Desktop with its WSL integration (license below) |
| macOS (Apple Silicon and Intel) | a Linux VM that runs Docker | the options below; Apple Silicon is ARM64 and runs x86-64 images only emulated |

**macOS.** There are two kinds of Linux VM. None of them is the recommended one; they differ in license and in
handling.

| Kind | Options |
| --- | --- |
| a VM in the background: Docker commands run on macOS, the tool manages the VM | Colima (MIT, free for everyone, Docker Engine), Docker Desktop (proprietary; free only for personal use, education, non-commercial open source and small businesses), OrbStack (proprietary; free only for personal use and non-commercial education), Rancher Desktop (Apache-2.0, with the `dockerd` engine) |
| a full Linux VM, as WSL2 is on Windows | UTM (Apache-2.0), Parallels Desktop (proprietary, paid), VMware Fusion (proprietary, free); the editor connects with VS Code Remote-SSH |

**Licenses.** Docker Engine itself is open source. Docker Desktop is free only for personal use, education,
non-commercial open-source projects and businesses with fewer than 250 employees and less than 10 million US dollars
of annual revenue; everyone else needs a paid subscription. OrbStack is free only for personal use and non-commercial
education; work for a business, a non-profit or a government needs a license per user. `scripts/doctor` names the
license of either when it finds one.

**Colima.** It installs with Homebrew (`brew install colima docker docker-buildx docker-compose`; follow brew's note
on the plugins). Its VM has 2 CPUs, 2 GiB of memory and 100 GiB of disk by default, too little for building the
images. Start it with more, the Virtualization framework of macOS and `virtiofs` for the project's folders, and with
Rosetta for x86-64 images on Apple Silicon:

```bash
colima start --cpu 4 --memory 8 --vm-type vz --mount-type virtiofs --vz-rosetta
```

Two things differ on a Mac: x86-64 images run only emulated on Apple Silicon, and the file system ignores upper and
lower case by default. What that means for development is in [development.md](development.md#on-a-mac).

## Checking a computer

`scripts/doctor` checks a computer before the first start, on the host, not in a container. It covers Linux (Debian,
Ubuntu, Fedora, Arch and their relatives), Windows with WSL2 and macOS with a Linux VM. The kernel, the architecture,
the memory and the clock come from the Docker engine, since on macOS and with Docker Desktop the containers run in a VM
and the VM is what counts. Every line says `ok`, `note`, `warning` or `failed`, with the fix for this system below a
warning or a failure; it exits with `1` only when a check failed. `scripts/doctor --space` checks only the room, the
build cache, WSL's virtual disk and the project's leftovers in Docker; `scripts/gates` runs it before `verify`,
`full`, `mutation` and every image build and stops when it fails.

| Check | Fails or warns when |
| --- | --- |
| the system | WSL1, or Windows without WSL: it stops at once and names the way to WSL2 |
| Git, Docker, Compose, buildx | one is missing, Docker is Podman, or the engine does not answer (no rights, not started); the fix names the packages of the distribution |
| kernel | older than 5.3, which the Watcher needs (failed) |
| architecture | the engine is neither x86-64 nor ARM64 (failed); the engine differs from the computer, so the images run emulated (warning) |
| memory | the engine has less than 1 GiB: below it, the program does not run stably (failed) |
| clock | the engine's clock is more than 5 seconds off the computer's, or under WSL off Windows' (warning) |
| space | less than 10 GiB free for the project, 30 GiB for the Docker engine, 40 GiB when both share one file system (warning); less than 15 GiB for the engine (failed) |
| Windows drive | under WSL2, less than 30 GiB free on the Windows drive that holds WSL's virtual disks (warning), less than 15 GiB (failed): inside WSL, `df` shows the room the virtual disk may grow to, not what the drive has |
| build cache | Docker's build cache has no limit (warning), or holds more than 100 GiB (warning) |
| virtual disk | under WSL2, `ext4.vhdx` is more than 50 GiB larger than what it holds (warning: `wsl --manage <distribution> --compact` gives the room back, diskpart with an older WSL); on a Mac a note that the disk of the Docker VM does not shrink by itself |
| the project in Docker | an image, container, volume or network of the project is past its expiry date (warning, with the command that removes it); see [Leftovers in Docker](#leftovers-in-docker) |
| notes | the license of Docker Desktop or OrbStack, SELinux in Docker (note); rootless Docker, a project on a Windows drive under WSL (warning) |

## Disk space and Docker's build cache

Every build leaves its layers in Docker's build cache, so the next build is fast. Docker removes old ones only when
the cache has a limit, and a fresh Docker Engine has none: over weeks of building, the cache grows to hundreds of GiB
until the disk is full. On Windows, WSL then stops in the middle of a run, because WSL's virtual disk lives in a file
on drive C: and grows with it. Set the limit once on every computer that builds; `scripts/doctor` warns while it is
missing.

**Setting the limit.** The Docker engine reads it from its `daemon.json`:

```json
{ "builder": { "gc": { "enabled": true, "defaultMaxUsedSpace": "50GB", "defaultMinFreeSpace": "20GB", "defaultReservedSpace": "10GB" } } }
```

`defaultMaxUsedSpace` is the most the cache may hold, `defaultMinFreeSpace` makes Docker clean up as soon as the disk
has less free, and `defaultReservedSpace` is what it always keeps. Older guides name `defaultKeepStorage`: newer Docker
engines read it only as the room to keep, not as a limit.

| Docker | Where the limit goes |
| --- | --- |
| Docker Engine (Linux, WSL2) | `/etc/docker/daemon.json`; when the file exists, add the `"builder"` entry to it instead of replacing it. Then `sudo systemctl restart docker` |
| Docker Desktop | Settings, Docker Engine: add the `"builder"` entry, then Apply & restart |
| Colima | `colima start --edit`, the same entry under the key `docker:` |

`docker buildx inspect` shows the rules: the last one, for every record, names `Max Used Space: 50GiB`.

**Making room now.** `docker system df` shows what Docker uses. `docker builder prune -a` removes the build cache
(the next build takes longer), `docker image prune` the images no container uses. Projects that are gone may leave
volumes behind: `docker volume ls`, then `docker volume rm <name>` for each you are sure of.

**Giving the room back to Windows.** WSL's virtual disk (`ext4.vhdx`) grows with every file and does not shrink when
files go, so drive C: stays full after a prune. To shrink it:

1. Close VS Code (every window) and every terminal of WSL; VS Code would start WSL again at once.
2. Open PowerShell as administrator. `wsl --version` shows the version of WSL; below 3.0, `wsl --update` brings the
   current one.
3. `wsl --shutdown`, then `wsl -l -v` must show the distribution as `Stopped`.
4. Shrink the disk of the distribution, with its name as `wsl -l -v` shows it:

   ```powershell
   wsl --manage Ubuntu --compact
   ```

   WSL reports when it is done. `wsl -d Ubuntu -- df -h /` then shows the disk of the distribution as before.

**With an older WSL**, whose `wsl --help` lists no `--compact` below `--manage`, diskpart does the same. Find the disk:

```powershell
Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss | Get-ItemProperty | Select-Object DistributionName, BasePath
```

The file is `ext4.vhdx` in the `BasePath` of the distribution. After step 3 above, type `diskpart`, and in its window:

```text
select vdisk file="<BasePath>\ext4.vhdx"
attach vdisk readonly
compact vdisk
detach vdisk
exit
```

Docker Desktop keeps its data on a virtual disk below `%LOCALAPPDATA%\Docker\wsl`; quit Docker Desktop and shrink it
with diskpart the same way. WSL can also give room back by itself with a sparse virtual disk (`wsl --manage
<distribution> --set-sparse true`), but Microsoft turned that off in WSL 2 for possible data loss and offers it again
only as an experiment; keep to the steps above.

**Not only on Windows.** The limit and the room hold on every computer that builds. On Linux with the Docker Engine the
cache lies directly on the disk: what Docker removes comes back at once, but without a limit the cache fills the disk
all the same. On a Mac the Docker VM (Colima, Docker Desktop, OrbStack, Rancher Desktop) keeps its disk in a file that
grows like WSL's and does not give the room back by itself: after a prune, use the disk settings of the tool to shrink
it, or let the tool create the VM's disk anew when nothing in it needs to stay.

### Leftovers in Docker

Everything of the project in Docker has an expiry date, and `scripts/doctor` checks each one on every run (CTR-17):

| Class | What | Valid |
| --- | --- | --- |
| pinned | an image whose digest `config/build/targets.toml` pins | as long as it is pinned |
| own | the project's dev and program images and its Compose containers, volumes and networks | as long as they are the current ones |
| disposable | what a test run left behind (`aquarium-e2e-*`) | 7 days |
| expired at once | an older image of a pinned repository, an older build, a nameless build replaced by a newer one | – |

An expired item comes as a warning with the command that removes it; nothing is removed by doctor itself. Docker
objects of other programs on the same computer are only counted, never named or touched.

**Logs.** Docker also keeps what a container writes in a log file that grows as long as the container runs.
`compose.yaml` and every other Compose file of the program limit it to three files of 10 MB.

## Volumes

The container needs two volumes. `/config` holds the program's own data and must be local: on a network share the
program refuses to start (on Unraid the cache pool under `appdata`). `/data` holds the backups and the external data
([data.md](data.md)) and may be a NAS share; put it on another disk than `/config`, so that the backups survive that
disk.

`/data` is required: the program does not start without it. Its folders are fixed by the program
(`data.folders`, [data.md](data.md)); `backups/` is always there:

```text
/data
├── .aquarium      the identity of this data volume
├── backups/       the signed backups of /config
├── exports/       exported and uploaded settings documents
├── files/         external data the program works on
└── originals/     copies of files before a job changed them, for undo job
```

The first start sets up an empty `/data`: a marker file `.aquarium` in it, which holds its identity, and one in each
folder. `/config/data.id` records which data volume the config volume belongs to. At every start the program refuses,
with a message that names the folder, a data volume that is not mounted (`data_volume_not_mounted`: the share is
missing, and the program would otherwise write into the container), not writable for the container's user
(`data_volume_not_writable`), holds files but no marker, has a folder without its marker (`data_volume_marker_missing`),
or is another data volume than the config volume belongs to (`data_volume_changed`). After a deliberate move to a new
data volume, start once with `ACCEPT_NEW_DATA_VOLUME=true`; the program then takes it (`data_volume_accepted`). A new
installation on the same data volume finds the backups there ([backup.md](backup.md)).

With `compose.yaml`, both are named Docker volumes, `<project>_config` and `<project>_data`, where `<project>` is the
folder's name or `COMPOSE_PROJECT_NAME`. `CONFIG_PATH` and `DATA_PATH` in `.env` put them in folders of the host
instead, for example `DATA_PATH=/mnt/nas/aquarium`.

Under SELinux (Fedora, RHEL and their relatives), a container may use a folder of the host only with a label for
containers; named volumes need nothing. Give the folder of `CONFIG_PATH` or `DATA_PATH` that label once with
`chcon -Rt container_file_t <folder>`. `compose.yaml` does not add `:z` to these mounts on purpose: Docker would relabel
the folder at every start, which a network share does not allow, so the container would not start. The dev container's
project folder has `:z` (`compose.dev.yaml`), as it is always a local folder of your own.

A backup is made whole on `/config` first, in `/config/outbox/`, and only then copied to `/data/backups` and read back;
the newest one stays on `/config` as a local copy ([data.md](data.md)). So `/config` needs room for the data about three
times over: the snapshot, the new archive and the local copy, less after compression. A backup checks the free space
first and stops with `config_volume_full` before it copies anything. While `/data` cannot be reached, a backup waits in
the outbox (`outbox_waiting`) and the worker delivers it as soon as `/data` is back. At most `backup.keep` backups
wait there: a further one removes the oldest waiting one (`backup_dropped`), so plan room for that many archives if
`/data` may stay away for long.

## The user ID

The image runs as user `10001` in group `0`, and with any other user ID as well (`--user`); no entry point changes
owners as root. Named volumes need nothing: their folders belong to group `0`, and the program creates everything
group-writable. On folders of the host (bind mounts), the user the container runs as must own them, or its group
must: on Unraid, whose shares belong to `nobody:users`, set "Extra Parameters" to `--user 99:100`.

## Ports and addresses

The container listens on port `8080` for the web interface, the API and `/health`. `compose.yaml` publishes it on
`127.0.0.1` only, so that only this computer reaches it; `HOST_PORT` in `.env` chooses another port of the host.
For other devices, put a reverse proxy with HTTPS in front ([Reverse proxy and HTTPS](#reverse-proxy-and-https)).
In a home network without one, `HOST_BIND=0.0.0.0` publishes the port on every address of the host; the program then
answers over plain HTTP to its IP addresses and to the names in `web.allowed_hosts`.
<!-- aquarium:begin block external-access -->

MCP over the network listens on port `8081`, which `compose.yaml` does not publish
([MCP and accesses from outside](#mcp-and-accesses-from-outside)).
<!-- aquarium:end block external-access -->

## Values in .env

A file `.env` beside `compose.yaml` holds the values of this computer: where the volumes are, the address and port,
the time zone and the optional caps. Copy `.env.example`, which lists every variable with its default; without `.env`
the defaults apply. `.env` holds no password, token or key: those are secrets (below). Every variable is explained in
[configuration.md](configuration.md#values-for-compose-env). A changed value takes effect when
`docker compose up -d` creates the container anew.

## Time zone

`TZ` sets the time zone of the program, an IANA name such as `Europe/Berlin`; the default is `Etc/UTC`. Schedules run
at their times in this zone, the commands and the log show times in it, and the tools of a job get it too; the app
in the browser shows times in the zone of the device. Set it in `.env` (`TZ=Europe/Berlin`) or, on other systems, as
a variable of the container.

## Secrets with Docker Compose

Every secret the program reads ([configuration.md](configuration.md#secrets)) is a file at `/run/secrets/<name>`. With
Compose, write it into `.secrets/<name>` beside `compose.yaml` (Git and the image build ignore that folder) and name it
twice in `compose.yaml`, at the service and once at the end, for example `backup_password`:

```yaml
services:
  app:
    secrets:
      - backup_password

secrets:
  backup_password:
    file: ./.secrets/backup_password
```

Without Swarm, Docker mounts the file as it is: it must be readable for the container's user (`chmod 644`), and the
folder `.secrets/` closed to other users of the host (`chmod 700`). After changing a secret, restart the container
(`docker compose restart app`). A secret without its file counts as not set. On Unraid, add each file as a path
([Unraid](#unraid)).

<!-- aquarium:begin block external-db -->
## External database

The program's own external database ([data.md](data.md)) is switched on in `.env` (copy `.env.example`).

<!-- aquarium:begin part database-servers -->
- **With a server of `compose.database.yaml`:** `COMPOSE_FILE=compose.yaml:compose.database.yaml`, `DB_HOST=db` and
  one of the three below; `DB_NAME` and `DB_USER` name the database and its user, which the server creates at its
  first start. The server runs with the program, without a published port, in a network of its own, and keeps its data
  in a volume of its own.

  | Server | `COMPOSE_PROFILES` | `DB_DIALECT` | Volume |
  | --- | --- | --- | --- |
  | PostgreSQL (recommended) | `postgres` | not needed | `database` |
  | MariaDB | `mariadb` | `mariadb+pymysql` | `database-mariadb` |
  | MySQL | `mysql` | `mysql+pymysql` | `database-mysql` |

- **With a server you already run:** only `COMPOSE_FILE=compose.yaml:compose.database.yaml` and `DB_HOST`, `DB_NAME`,
  `DB_USER` of that server, `DB_DIALECT` unless it is PostgreSQL, and `DB_PORT` when it listens on another port than
  usual. MariaDB needs version 10.11 or newer, MySQL 8.4 or newer. Give the program a user of its own with every right
  on its own database, never a superuser.

<!-- aquarium:end part database-servers -->
- **With a SQLite file:** `DB_NAME` as the absolute path of the file, for example `/external-db/photos.sqlite`; it
  needs no password.
  Set `DB_DIALECT=sqlite` as well, and leave out the host, the user and `compose.database.yaml`. <!-- aquarium:part database-servers -->
  Give its folder a mount of its own in the service `app` of `compose.yaml`, such as `- ./external-db:/external-db`;
  the folder must belong to the user the container runs as, because SQLite keeps two more files beside the database. It
  must lie on a local disk: the program refuses a network share and a FUSE file system (`external_db_file_network`), so
  on Unraid name the disk or the pool (`/mnt/cache/…`), never `/mnt/user/…`.

The program migrates its tables at every start. With `DB_MIGRATE=command` it leaves that to an administrator's
`migrate external` and refuses to work on tables of an older version until then.
<!-- aquarium:begin part database-servers -->

On MariaDB and MySQL it always waits for `migrate external`, after the first start and after every update that changes a
table: they cannot take back a migration that fails halfway.

The password reaches the program in one of two ways; both are fine, choose one:

- **As a file**, the Docker secret `db_password`: with Compose write it into `.secrets/db_password`. Docker mounts it
  as it is, so the file must be readable for the containers (`chmod 644`) and the folder `.secrets/` closed to other
  users of the host (`chmod 700`). On Unraid and in Portainer, add the file as a path to `/run/secrets/db_password`,
  read only ([configuration.md](configuration.md#secrets)). `docker inspect`, the container's template and its processes
  never show it.
- **As the variable `DB_PASSWORD`**, in the field of the system where the container's variables are set (Unraid's
  template, the stack or app in Portainer, TrueNAS, Synology or CasaOS). One field and done, as with many programs;
  `docker inspect` and the stored template show it. With Compose, `DB_PASSWORD` goes into `.env` (the only secret
  `.env` may hold; `chmod 600 .env`, never commit it), and `compose.database.yaml` takes it as its comment shows:
  `DB_PASSWORD: ${DB_PASSWORD:?set DB_PASSWORD in .env}` for the program, `POSTGRES_PASSWORD` the same for the
  server (the comment names the variables of MariaDB and MySQL), the secret `db_password` removed.

The file wins when both are set; an empty variable counts as not set. Set the other variables (`DB_DIALECT`,
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`) in the same place on systems without `.env`.

Each process of the program (the web workers, the worker process, every job process) keeps up to
`external_db.pool_size` connections open and opens up to `external_db.max_overflow` more for a moment. All of them
together may reach processes × (`pool_size` + `max_overflow`); keep that below the server's `max_connections`
(by default 100 on PostgreSQL, 151 on MariaDB and MySQL), with room for other clients.

The connection to a server is encrypted when the server offers it, but the program does not check the server's
certificate. Keep the way to the server inside a network you trust.
<!-- aquarium:end part database-servers -->

While the database cannot be reached, the program runs on: `status`, the status page and `/metrics` name it, `health`
stays healthy, and only the commands that need it fail (`external_db_unavailable`, exit code `4`). A backup needs it
([backup.md](backup.md)): start the database before an update, so that the backup before the update can export it. Each
backup also needs room on `/config` for the export of the database's tables.
From one database to another: [data.md](data.md#moving-to-another-database). <!-- aquarium:part database-servers -->

<!-- aquarium:end block external-db -->
## Companion services

A program may use services of other vendors that run beside it in containers of their own, such as Gotenberg for
PDF files ([architecture.md](architecture.md#companion-services)). Each has its file `compose.<service>.yaml` and its
profile, switched on in `.env` like the database: `COMPOSE_FILE=compose.yaml:compose.<service>.yaml` and
`COMPOSE_PROFILES=<service>` (several joined with `:` and `,`). Such a service publishes no port and reaches nothing
outside; the program waits for it at its start, but starts without it, and `status` shows its connection as not
reachable then. Set the connection's address to the service's name, such as `http://gotenberg:3000/`. Its data is not
the program's: the program's backup leaves it out.

## Updates

**Updating.** Start the new image as a new container on the same volumes. With the `compose.yaml` of this repository,
which builds the image, fetch the new version of the source and run `docker compose up -d --build`; with a Compose file
that names a published image (`image: ghcr.io/<owner>/<program>:<tag>`), `docker compose pull` and
`docker compose up -d`. On Unraid, change the version in the field Repository and press "Apply" ([Unraid](#unraid)). Any
other tool that replaces the container works as well; give the old container time to end (`--stop-timeout 60`, as
`stop_grace_period` in `compose.yaml`), so that a running job saves its state. The program needs nothing else: it
notices the new version itself at its start.

**What happens.** The new version starts on the config volume of the previous one. It compares its version with the one
in `/config/program.version`, makes a backup with the reason `update` ([backup.md](backup.md#before-an-update)), and
then migrates (event `update_started`). Because the previous container ended cleanly, that backup holds exactly the
state before the update.
<!-- aquarium:begin block external-db -->

The external database is migrated last, by the start and under the same guard ([data.md](data.md)).
On MariaDB and MySQL, which cannot take a failed migration back, the start leaves it alone: run `migrate external` <!-- aquarium:part database-servers -->
after the update; until then the commands that need the database fail (`external_db_outdated`). <!-- aquarium:part database-servers -->
<!-- aquarium:end block external-db -->

**When an update fails.** If a migration fails, the databases are put back as they were (`update_rolled_back`, which
notifies), and `serve` keeps running in an emergency mode (`update_failed_mode`): every request gets 503 with a page
that names both versions and the backup, `health` reports unhealthy, and every command stops with exit code `6`. Put
the previous image back; its data is unchanged, nothing needs to be restored. Starting the new version again tries the
update again, without a second backup.

**Going back after a successful update.** The previous version refuses data that a newer one migrated: its container
stops with exit code `6` at each start and serves nothing. Stop it, and restore the backup the update made, named after
the previous version (`myprog-1.3.2-backup-….tar.gz`), with the previous image in a container of its own on the same
volumes; `restore` reads data of any version. With Compose: `docker compose run --rm app restore <name>`; otherwise
`docker run --rm -it -v <config>:/config -v <data>:/data <previous image> restore <name>`. Then start the previous
version as usual. Everything changed since the update is lost with it.

## A new computer

To move the program, or after the loss of `/config`: start the image on an empty `/config` and the same `/data`. As long
as there is no user, the setup page offers, after the one-time code from the container log, to restore one of the
backups in `/data/backups`, or one uploaded in the browser; then you sign in with the restored users
([backup.md](backup.md#restoring-into-a-new-installation)). An empty `/config` takes the data volume it finds; the
restore keeps that record. Settings from environment variables and Docker secrets are not in a backup: set them on the
new computer as before. Without the Docker secret `backup_signing_key` the new installation has a new key, and with
`backup.signature: strict` it asks you to confirm the fingerprint of the old one.

## Removing

`docker compose down` removes the container and keeps both volumes: started again, the program finds everything as
it was. To remove the program for good:

1. Copy what you want to keep from `/data`, at least the newest backup in `backups/`.
2. `docker compose down --volumes --rmi local` removes the container, the image it built and the named volumes
   `<project>_config` and `<project>_data`, **with every backup in them**. Folders of the host from `CONFIG_PATH` and
   `DATA_PATH` stay; delete them yourself.
3. `docker builder prune` frees the room of the build cache; the folder of the source, `.env` and `.secrets/` stay
   until you delete them.

On another system, remove the container in its interface; its folders of `/config` and `/data` stay on the disks.

## Running on another system

Every system that runs containers (a NAS, Portainer, CasaOS, plain Docker) needs the same settings, only in its own
fields.

| Setting | Value |
| --- | --- |
| Image | the program's image with a fixed version, for example `ghcr.io/<owner>/<program>:1.4.0`, never `latest` |
| Command | none: the image starts the web interface and runs the jobs and schedules itself; no scheduler of the host is needed |
| Port | container port `8080` to a free port of the host |
| `/config` | a folder on a local disk of the host, never a share ([Volumes](#volumes)) |
| `/data` | a folder or share for the backups and the external data the program works on, best on another disk than `/config` |
| User | the user ID and group ID that own both folders, if the system sets one (for example `99:100` on Unraid, `568:568` for the apps of TrueNAS SCALE) |
| `TZ` | your time zone, for example `Europe/Berlin` |
| Secrets | each one as a read-only file at `/run/secrets/<name>` ([configuration.md](configuration.md#secrets)) |
| Stop timeout | 60 seconds, so that a running job may end and save its state |
| tmpfs `/run/aquarium` | `size=33%` with the mode 1777, as `compose.yaml` mounts it: the folder in which the processes meet; the size is only a ceiling, a third of the host's memory, which the kernel measures at each start and which reserves nothing |
| Cache on `/run/aquarium` | the cache every process shares lies on this tmpfs, and the memory regulator gives it at most half; the tmpfs has at least 64 MiB, and the program does not start without it (`cache_not_tmpfs`) | <!-- aquarium:part rack-cache -->
| Shared memory (`shm_size`) | `1g`, as `compose.yaml` sets it: the database engine maps the files its processes share into `/dev/shm`; a ceiling that reserves nothing. Docker's own 64 MiB are too little: the program does not start below the files of three databases whole (`shm_too_small`) |
| Cap on the jobs | `JOBS_MAX_PARALLEL`, optional and empty ([operations.md](operations.md#capacity-and-memory)) |
| Cap on the web workers | `WEB_MAX_WORKERS`, optional and empty | <!-- aquarium:part worker-limit -->
| Health check | keep the one of the image; the system then shows whether the program is healthy |

The systems that take a Compose file take the settings as `compose.yaml` writes them, with `image:` and the fixed
version instead of `build:`:

| System | Where | Specifics |
| --- | --- | --- |
| TrueNAS SCALE | Apps → Discover Apps → Custom App → Install via YAML | host paths below a dataset, `/mnt/<pool>/…`; user `568:568` (`apps`), which must own the datasets |
| Synology | Container Manager → Project → Create | host paths below `/volume1/docker/<program>/` and a shared folder; user: the IDs of a DSM user (`id <user>`); Container Manager creates no folder, so create the folders of `/config` and `/data` first |
| Portainer | Stacks → Add stack | the variables in the stack's environment, as there is no `.env` |
| Unraid | below | |

**Memory limit.** A container may get a limit for its memory (`mem_limit` in Compose, `--memory` on Unraid under "Extra
Parameters"). With a limit, the memory regulator keeps the program within its own share and gives back what the caches
hold first ([operations.md](operations.md#capacity-and-memory)), and if the memory still runs out, only a process of
this container ends and the program restarts it; the other containers notice nothing. Without a limit, the program
measures against what it uses and what the host has available, so it yields to the other services early, but when the
machine runs out, the system may end any of its processes, another container included. A limit that is too low keeps the
program in its emergency mode or ends large jobs: if you set one, take the peak that `docker stats` shows under normal
use and add half of it.

## Unraid

The program runs as one container from the Docker tab ("Add Container"):

| Field | Value |
| --- | --- |
| Repository | the program's image with its version, for example `ghcr.io/<owner>/<program>:1.4.0`; for an update, change the version here and press "Apply" (a fixed version never shows "update ready") |
| Network type | `bridge` |
| Port | container port `8080` to a free port of the server |
| Path `/config` | a folder on the pool by its own path, `/mnt/cache/appdata/<program>`; never `/mnt/user/…`, whose FUSE file system the program refuses for `/config` (`config_volume_fuse`), and never a share of another server |
| Path `/data` | a share, for example `/mnt/user/<program>`, on another disk than `/config`, so that the backups survive that disk |
| Extra Parameters | `--user 99:100`, so that files on the shares belong to `nobody:users`; `--tmpfs /run/aquarium:size=33%,mode=1777`, the folder in which the processes meet, never left out (the size is a ceiling, a third of the host's memory); `--shm-size 1g`, the shared memory of the database engine (a ceiling as well); `--stop-timeout 60`, so that a running job may end and save its state before the container stops (Docker waits only 10 seconds otherwise) |
| Variable `TZ` | your time zone, for example `Europe/Berlin` |
| Variable `WEB_ALLOWED_HOSTS` | the server's name, for example `tower.local`, if you open the program by name |
| Variable `JOBS_MAX_PARALLEL` | an optional cap among the advanced settings, empty by default ([operations.md](operations.md#capacity-and-memory)) |
| Variable `WEB_MAX_WORKERS` | as `JOBS_MAX_PARALLEL`, for the web workers | <!-- aquarium:part worker-limit -->

Unraid knows no Docker secrets. Put each secret into a file on the server, readable only by `root` and the container's
user, and add it as a path to `/run/secrets/<name>`, read only ([configuration.md](configuration.md#secrets)). The
container's log (the icon's menu → Logs) shows the one-time code of the first setup.

## A server in the cloud

The program runs on a rented server as well as at home: a virtual server (VPS), a root server or a virtual machine of
a cloud provider, as long as it runs Linux with Docker on x86-64 or ARM64 ([Checking a computer](#checking-a-computer)).
It is the same one container as on a NAS, with the settings of [Running on another system](#running-on-another-system)
and a reverse proxy with HTTPS in front ([Reverse proxy and HTTPS](#reverse-proxy-and-https)). A process manager, a
load balancer or a cache server on the host is not needed: the container brings its own.

| Point | What it needs on a server |
| --- | --- |
| `/config` | a disk of the server or a block volume of the provider attached to it as a local file system; never a network file system such as NFS, SMB or a provider's shared file storage, which the program refuses (`config_volume_network`) |
| `/data` | a disk or a volume as well, best another one than `/config`, so that the backups survive it ([Volumes](#volumes)) |
| Port | `8080` reachable only for the reverse proxy, as `compose.yaml` publishes it on `127.0.0.1`; never open to the internet |
| Memory | at least 1 GiB for the Docker engine; with little memory the caches stay small, which is intended ([operations.md](operations.md#capacity-and-memory)) |
| More power | more cores and memory for the server: the program measures them every second and uses them, without a setting |

**Only ever one container.** One container works with the data of one installation. `serve` holds a lock on
`/config`: a second container started on the same volumes stops at once (`instance_running`), and a command run in a
second container stops as well (`database_other_container`). Copies with volumes of their own would be separate
installations with their own data, users and backups, not one program shared out. So the program does not run as
several copies behind a load balancer, not in an orchestrator with more than one replica, and not on a platform that
starts copies on demand or keeps no lasting volume. It grows on its one server: more cores and memory.
<!-- aquarium:begin block external-db -->

With an external database ([External database](#external-database)) it is still one container.
<!-- aquarium:end block external-db -->
<!-- aquarium:begin template -->

Aquarium Atoll, the large variant with several containers, is planned
([README](../README.md#what-is-next)).
<!-- aquarium:end template -->

## Reverse proxy and HTTPS

For access from other machines, put a reverse proxy with HTTPS in front of port 8080 of the container; `compose.yaml`
publishes it on `127.0.0.1` only. The program itself speaks plain HTTP: the certificate, HSTS and the redirect from
HTTP to HTTPS belong to the proxy. Tell the program two things, both in effect after a restart:

- the host name in `web.allowed_hosts`, with its port when the proxy answers on another than 443, for example
  `nas.local:8443`;
- the proxy's address in `web.trusted_proxies` (`set web.trusted_proxies 172.18.0.0/16` or `WEB_TRUSTED_PROXIES`).

Only a request from a trusted proxy may name the client's address (`X-Forwarded-For`) and say that the client used
HTTPS (`X-Forwarded-Proto`); the program reads nothing else of the proxy, neither `X-Forwarded-Host` nor `Forwarded`.
Then the sign-in throttle and the audit log see each client instead of the proxy, the cookies of the sign-in are
`Secure`, and every address the program names starts with `https://`. A browser in the home network may still open
the program directly over plain HTTP; its cookies are then not `Secure`.

| Where the proxy runs | `web.trusted_proxies` |
| --- | --- |
| a container in the same Docker network, for example in the same `compose.yaml` | the network's subnet: `docker network inspect <network>`, `Subnet`, for example `172.18.0.0/16`; give the network a fixed subnet (`ipam`) if it must not change |
| the NAS's own proxy, or one on the host, in front of the published port | the gateway of the container's network, where those requests come from: `docker network inspect bridge`, `Gateway`, for example `172.17.0.1` |
| another machine | its address |

Never list the whole home network: any device in it could then name another address and pass the sign-in throttle
with each guess. A request with `X-Forwarded-For` from an address that is not listed keeps its own address, and the
program logs `proxy_not_trusted` once with that address; if it is the proxy's, add it. When the browser reached the
program over HTTPS but the program saw plain HTTP, the status page tells administrators.

The proxy must pass `Host` unchanged and send `X-Forwarded-For` and `X-Forwarded-Proto`; the program takes the scheme
only together with the address. Caddy and Traefik send both by default, nginx only with the lines below.

**Uploads.** A web worker reads a request body as it arrives, and a slow upload holds one of its threads meanwhile. A
proxy that takes the whole body first and then passes it on at once spares the program: nginx does so by default,
Caddy and Traefik only when told (below). An upload comes in pieces of `transfer.chunk_mb` (8 MiB); the proxy's limit
for a request body must let a piece through, and nginx allows only 1 MiB unless `client_max_body_size` says more.

```text
# Caddy
nas.example.org {
    reverse_proxy app:8080 {
        request_buffers 16MB
    }
}
```

```text
# nginx
location / {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 16m;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app.rule=Host(`nas.example.org`)
traefik.http.routers.app.middlewares=app-buffer
traefik.http.middlewares.app-buffer.buffering.maxRequestBodyBytes=16000000
traefik.http.services.app.loadbalancer.server.port=8080
```

### Under a path of a shared host name

When the proxy serves several programs on one host name, the program can live below a path of its own, for example
`https://nas.example.org/aquarium/`. Set the path in `web.base_path` (`set web.base_path /aquarium` or
`WEB_BASE_PATH`, at the next start) and let the proxy pass the path on **as it came**: the program takes it off
itself. A proxy that cuts it off (Caddy's `handle_path`, Traefik's `StripPrefix`, nginx with a path after the
address in `proxy_pass`) leaves the program without its pages' addresses. Directly at the container the program
still answers without the path: Docker's health check asks `/health`, and the home network may open
`http://nas:8080/`. Below the path the cookies of the sign-in hold for that path only, so another program on the same
host name never gets them. One image serves every path; the path is never part of the build.

```text
# Caddy
nas.example.org {
    @aquarium path /aquarium /aquarium/*
    handle @aquarium {
        reverse_proxy app:8080 {
            request_buffers 16MB
        }
    }
}
```

```text
# nginx
location /aquarium/ {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 16m;
}
location = /aquarium {
    return 301 /aquarium/;
}
```

```text
# Traefik (labels of the service): no StripPrefix
traefik.http.routers.app.rule=Host(`nas.example.org`) && (Path(`/aquarium`) || PathPrefix(`/aquarium/`))
traefik.http.routers.app.middlewares=app-buffer
traefik.http.services.app.loadbalancer.server.port=8080
```

The first segment of the path may not be one of the program's own addresses (`/app`, `/api`, `/static`, `/login`, …);
the start says so.
<!-- aquarium:begin block external-access -->

### MCP and accesses from outside

Other programs and AI agents reach the program through two ports of the container: the web interface and the API on
**8080**, MCP over the network on **8081** (`/mcp`, [mcp.md](mcp.md)). `compose.yaml` does not publish 8081; the line
is there, commented out. The proxy sends `/mcp` to 8081 and everything else to 8080, under one host name; MCP trusts
the same proxies as the web.

A bearer token travels in every request: without HTTPS anyone on the network can read it. A call through an access
from another machine without HTTPS still works, but logs `access_without_https` (`via=direct`: not through a trusted
proxy; `via=proxy`: the proxy spoke plain HTTP to the client, or did not send `X-Forwarded-Proto`) and the status page
warns. The MCP server is stateless and answers in JSON, so the proxy needs no settings for streams.

```text
# Caddy: before the rest
handle /mcp* {
    reverse_proxy app:8081
}
```

```text
# nginx: beside location /
location = /mcp {
    proxy_pass http://app:8081;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app-mcp.rule=Host(`nas.example.org`) && Path(`/mcp`)
traefik.http.routers.app-mcp.service=app-mcp
traefik.http.services.app-mcp.loadbalancer.server.port=8081
```

A request with a host name outside `web.allowed_hosts`, or from a web page of another site (`Origin`), is refused, as
the web interface refuses it.

**Under a path.** With `web.base_path` MCP answers at `/aquarium/mcp`, and the proxy sends that address to 8081. An
MCP client looks for the way to sign in at the root of the host, with the path behind (RFC 8414, RFC 9728):
`/.well-known/oauth-authorization-server/aquarium` and `/.well-known/oauth-protected-resource/aquarium/mcp`. The proxy
sends both to 8080, before a rule of another program on the same host name takes `/.well-known/`; without them no MCP
client signs in. A script with a token of an access needs neither.

```text
# Caddy: before the rest of the host name
@aquarium-mcp path /aquarium/mcp
handle @aquarium-mcp {
    reverse_proxy app:8081
}
@aquarium-oauth path /.well-known/oauth-authorization-server/aquarium /.well-known/oauth-protected-resource/aquarium*
handle @aquarium-oauth {
    reverse_proxy app:8080
}
```

```text
# nginx: beside location /aquarium/
location = /aquarium/mcp {
    proxy_pass http://app:8081;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
location ~ ^/\.well-known/oauth-(authorization-server|protected-resource)/aquarium(/|$) {
    proxy_pass http://app:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

```text
# Traefik (labels of the service)
traefik.http.routers.app-mcp.rule=Host(`nas.example.org`) && Path(`/aquarium/mcp`)
traefik.http.routers.app-mcp.service=app-mcp
traefik.http.services.app-mcp.loadbalancer.server.port=8081
traefik.http.routers.app-oauth.rule=Host(`nas.example.org`) && (Path(`/.well-known/oauth-authorization-server/aquarium`) || PathPrefix(`/.well-known/oauth-protected-resource/aquarium`))
traefik.http.routers.app-oauth.service=app
```
<!-- aquarium:end block external-access -->

## Checking

`docker compose ps` shows the container as `healthy` once the program runs; until then it says `health: starting`,
and `unhealthy` points to a problem that `docker compose exec app aquarium health` spells out
([operations.md](operations.md#health-check)). The status page, the app's first page, shows the system, the volumes
and their free space. A container that stops at once names the reason in its last log lines
(`docker compose logs app`), each with what to do ([troubleshooting.md](troubleshooting.md)).

## Development and operation

This page installs the program from its image, as it runs on any computer. Working on the program itself needs no
installation: the dev container runs the program from the sources, with empty volumes that are gone with it, and the
interface on port 5173 ([development.md](development.md#development-and-operation)). A change reaches an installation
only through a new image ([Updates](#updates)).

## See also

- [configuration.md](configuration.md): every setting and every variable of `.env`, with its default.
- [operations.md](operations.md): running the program day by day: logs, jobs, status, capacity, emergency modes.
- [backup.md](backup.md): backups, also the one before an update and the restore on a new computer.
- [security.md](security.md): the threat model and its known limits.
- [build.md](build.md): how the image is built and what the first build downloads.
- [development.md](development.md): the dev container, the gates and the tests.
- [troubleshooting.md](troubleshooting.md): every known problem with what helps, and the limits.
