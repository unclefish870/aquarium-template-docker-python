# Troubleshooting

## Overview

For everyone who installs, runs or develops the program and meets a problem: what you see, why, and what helps,
ordered by where it shows, from the computer and the build through the start, the browser and the running program to
backups and connections. The last section names the limits the program does not overcome. Every refusal of the
program names what is wrong and what to do; the first column holds the event or the message as it stands in the log
or on the screen, so that a search on this page finds it. Every event with its fields is in
[operations.md](operations.md#log-events).

## Where to look first

| Question | Where the answer is |
| --- | --- |
| Is the computer ready? | `scripts/doctor` on the host ([installation.md](installation.md#checking-a-computer)) |
| Why did the container stop? | its last log lines: `docker compose logs app` |
| Does the program run? | `docker compose ps` says `healthy`; `docker compose exec app aquarium health` names a failed check ([operations.md](operations.md#health-check)) |
| How is it doing? | the status page, the app's first page, or `docker compose exec app aquarium status` ([operations.md](operations.md#status)) |
| What went wrong recently? | the page Events, or `docker compose exec app aquarium dir event --level warning --since 12h` ([operations.md](operations.md#diagnosis)) |
| What is behind an error ID such as `E-3F9A`? | `type error E-3F9A`, the container's log or `/config/logs/error.log` ([operations.md](operations.md#error-ids)) |

## The computer and the build

| What you see | Why | What to do |
| --- | --- | --- |
| `scripts/doctor` stops at WSL1 or at Windows without WSL | Docker needs a Linux kernel, and WSL1 has none | install WSL2, as the message describes ([installation.md](installation.md#from-nothing-to-a-running-program)) |
| `scripts/doctor` fails at Git, Docker, Compose or buildx | one is missing, Docker is Podman, or the engine does not answer (no rights, not started) | install the packages the fix names, or start the engine |
| `permission denied` on `/var/run/docker.sock` | your user is not in the group `docker`, or the engine does not run | `sudo usermod -aG docker "$USER"`, then sign out and in again; never run the scripts with `sudo` |
| `scripts/doctor` fails at the memory | the Docker engine has less than 1 GiB; below it the program does not run stably | give the engine more memory: the VM on a Mac, WSL on Windows |
| `scripts/doctor` warns at the architecture | the engine's architecture differs from the computer's, so the images run emulated | on a Mac, see [development.md](development.md#on-a-mac) |
| `scripts/doctor` warns that an image, container, volume or network of the project expired | an older pinned image, an older build or a test run's leftover is past its date (CTR-17) | run the command it prints below the warning, if nothing else needs the item ([installation.md](installation.md#leftovers-in-docker)) |
| `scripts/doctor` warns that WSL's virtual disk holds far less than its size | `ext4.vhdx` grew and does not shrink by itself | shut WSL down and shrink it with `wsl --manage <distribution> --compact` (WSL 3.0 and later; diskpart with an older WSL) ([installation.md](installation.md#disk-space-and-dockers-build-cache)) |
| `scripts/doctor` warns at the clock or the space | the engine's clock is off, or there is too little room for the project and the engine | follow the fix it prints below the warning; `docker builder prune` frees the room of the build cache |
| drive C: is full and WSL stops during the gates or a build; `scripts/gates` stops with "too little room for a heavy run"; `scripts/doctor` warns that the build cache has no limit | Docker's build cache has grown without a limit, and WSL's virtual disk on C: grew with it and does not shrink by itself | set the limit, prune the cache and shrink the virtual disk ([installation.md](installation.md#disk-space-and-dockers-build-cache)) |
| `scripts/gates verify` or `full` stops in `tests/e2e/serve`, `storage` or `database` with "all predefined address pools have been fully subnetted" | Docker gives every network an address range from a few pools; the networks of many checkouts of Compose projects used them all | stop the checkouts you no longer use (`docker compose down` in each) and remove unused networks (`docker network prune`); or give the test networks a range of their own that no network uses, for example `AQUARIUM_TEST_SUBNET=10.213.0.0/24 scripts/gates full`, and Docker refuses one that overlaps its networks |
| `scripts/update_toolchain fetch` cannot load a file | no `gh` and no sign-in for a private repository, or a newly updated `from = "release"` file is in no published release yet and not staged | `gh auth login` on the host; run `scripts/update_toolchain check-released` where the file is and stage it (`scripts/update_toolchain stage --confirm`) with the owner's confirmation ([build.md](build.md#python-the-tools-the-browser-and-the-debian-snapshot)) |
| the build stops and names missing or damaged files of `toolchain/` | a file of the local cache is missing, or its checksum differs | `scripts/update_toolchain fetch` loads them again |
| the build stops at the Debian snapshot | the snapshot cannot be reached; the build never falls back to Debian's moving archives | try again later ([build.md](build.md#how-the-build-uses-it)) |
| the build stops with a certificate error | the network inspects HTTPS with a certificate authority of its own | see [Limits](#limits) |
| building and starting are very slow on Windows or a Mac | the project lies on a Windows drive (`/mnt/c/…`) or a shared folder, or the VM has its defaults | keep the project in the Linux file system, give the VM more CPU and memory ([installation.md](installation.md#the-linux-environment-per-computer)) |

## The dev container

| What you see | Why | What to do |
| --- | --- | --- |
| `dev: Docker is missing (CTR-01)` | no Docker on this computer, or not in the `PATH` of WSL | set up Docker ([installation.md](installation.md#from-nothing-to-a-running-program)); `scripts/doctor` names the way |
| `dev: there is no dev image yet, and after a version change it cannot be built …` | a version in `config/build/targets.toml` changed before its files were loaded | as the message says: build once from the last commit, then `scripts/update_toolchain update` ([build.md](build.md#python-the-tools-the-browser-and-the-debian-snapshot)) |
| files of the project belong to root | something ran in a container without `scripts/dev`, or with `--user 0` | give them back to your user (`sudo chown -R "$(id -u):$(id -g)" <path>`), then work only through `scripts/dev` |
| a package you added is missing in the dev container | the shell started before the change | leave the shell and call `scripts/dev` again, which rebuilds the image |
| a folder `node_modules` in the root of the project | Vitest or npm started from the root, not from `frontend/` | delete that folder; run the tools of the interface through `scripts/vue.py` ([development.md](development.md#the-interface)) |
| the interface on port 5173 cannot be reached from another device | the dev server listens on `127.0.0.1` only, by design | open it on this computer |

## The start

| What you see | Why | What to do |
| --- | --- | --- |
| the container stops at once: `config_volume_network`, `config_volume_fuse`, `config_volume_unsafe` | `/config` is on a network share, a FUSE file system or one whose file locks fail; the databases would get damaged | put `/config` on a local disk or a named volume (Unraid: `/mnt/cache/appdata/…`) |
| the container or a command stops at once: `shm_too_small`, `shm_unusable` | `/dev/shm` is smaller than the database engine's shared files need, Docker's own 64 MiB for example, or it cannot be measured | give the container `shm_size: 1g` as `compose.yaml` does (`docker run --shm-size 1g`) |
| the container or a command stops at once: `kernel_too_old` | the host's kernel is older than 5.3, which the Watcher needs (pidfd) | update the host's operating system |
| the container stops at once: `instance_running` | another container already runs the program with the same `/config`; only one may (CTR-15) | stop the second container; for more power give the one container more cores and memory ([installation.md](installation.md#a-server-in-the-cloud)) |
| a command stops at once: `database_other_container` | processes of another container work with the same `/config`; each container keeps its own shared files of the databases, so two would spoil them | run the command in the container that runs: `docker exec <container> aquarium …`; never start a second container on the same volumes |
| the container or a command stops at once: `cache_not_tmpfs`, `cache_tmpfs_too_small` | `/run/aquarium` is not a tmpfs of at least 64 MiB, for example its line is missing from the container's settings | mount it as `compose.yaml` does: `tmpfs` `/run/aquarium:size=33%,mode=1777` | <!-- aquarium:part rack-cache -->
| `cache_folder_foreign` | a command runs as a user ID that is neither the owner of the rack cache nor in its group, for example `docker exec --user` with another ID; the program works with the cache or not at all | run it as the container's user: `docker exec <container> …` without `--user`, or with the user and group the message names | <!-- aquarium:part rack-cache -->
| `multiwriter_folder_foreign`, `multiwriter_folder_unsafe`, `multiwriter_folder_unusable` | `/dev/shm/aquarium`, where the processes share the files of the databases, belongs to another user and group, has other rights, or cannot be made | run commands as the container's user, `docker exec <container> …` without `--user`; restart the container, `/dev/shm` starts empty | <!-- aquarium:variant reef -->
| the container or a command stops at once: `multiwriter_missing`, `multiwriter_not_loaded`, `multiwriter_version`, `multiwriter_sqlite_version` | the image was not built with the Dockerfile of this version: the SQLite extension sqlite-multiwriter in `/opt/aquarium/lib/` is missing, does not load, or is not the version this program was tested with | build the image again with the Dockerfile of this version ([build.md](build.md#how-the-build-uses-it)) | <!-- aquarium:variant reef -->
| the container or a command stops at once: `scratch_extension_missing`, `scratch_extension_not_loaded` | the image was not built with the Dockerfile of this version: the SQLite extension scratchvfs in `/opt/aquarium/lib/` is missing or does not load | build the image again with the Dockerfile of this version ([build.md](build.md#how-the-build-uses-it)) |
| `cache_folder_unsafe`, `cache_unusable` | the rack cache's folder is no plain folder with the rights 0770, or a probe on it failed | restart the container: the tmpfs starts empty; the message names the cause | <!-- aquarium:part rack-cache -->
| `config_volume_not_writable`, `data_volume_not_writable` | the container's user cannot write the folder | give the folder to that user, or start with `--user` set to the folder's owner ([installation.md](installation.md#the-user-id)) |
| `data_volume_not_mounted` | `/data` is not mounted, for example the share is missing | mount it; the program never writes into the container instead |
| `data_volume_marker_missing` | `/data` holds files but is not this program's, or a folder lost its marker | mount the right volume; an empty volume is set up by itself |
| `data_volume_changed` | `/data` is another volume than the config volume belongs to | mount the right one, or after a deliberate move start once with `ACCEPT_NEW_DATA_VOLUME=true` |
| every page answers 503 with two versions | an update failed and was rolled back | put the previous image back; its data is unchanged ([installation.md](installation.md#updates)) |
| the previous version stops with exit code `6` at each start | a newer version has migrated the data | restore the backup the update made, with the previous image ([installation.md](installation.md#updates), Going back) |
| `external_db_not_migrated` | the start could not migrate the external database, which is `unavailable` or `too_new`; the program goes on, the commands that need it fail | check its address, password and version ([installation.md](installation.md#external-database)) | <!-- aquarium:block external-db -->
| `external_db_old_tables` | a restore of the external database on MariaDB or MySQL is complete, but tables named `aquarium_old_…` stayed behind; the program does not use them | nothing: the next restore removes them; to have their room back now, drop them yourself | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers -->

## The browser and signing in

| What you see | Why | What to do |
| --- | --- | --- |
| the setup page asks for a code | no user exists yet | the code is the event `web_setup_code` in the container's log: `docker compose logs app \| grep web_setup_code` |
| `request_rejected` with `reason=host` | the program was opened by a name it does not know | add the name to `web.allowed_hosts` ([operations.md](operations.md#web-interface)) |
| `proxy_not_trusted`, or the status page says the program saw plain HTTP | the reverse proxy's address is not in `web.trusted_proxies`, or it sends no `X-Forwarded-For` | add the address the event names, or the proxy's network ([installation.md](installation.md#reverse-proxy-and-https)) |
| below a path, pages without their look, or 404 for the app | the proxy cuts the path off (`web.base_path`) | let it pass the path as it came: Caddy `handle`, not `handle_path`; Traefik without `StripPrefix`; nginx `proxy_pass` without a path ([installation.md](installation.md#under-a-path-of-a-shared-host-name)) |
| `request_rejected` with `reason=csrf` behind a reverse proxy | the proxy's name is no trusted origin | add the proxy's name to `web.allowed_hosts`, with its port when the proxy answers on another than 443, for example `nas.local:8443` |
| a forgotten password | – | `docker exec -it <container> aquarium edit password <name>` |
| a lost device with the second factor | – | `docker exec <container> aquarium del two-factor <name> --yes`, then set it up again | <!-- aquarium:block two-factor -->
| `two_factor_unreadable`, the second factors are off | a restore without the key that signs the logins (`web.backup_key` off) on a new computer | the users set their second factor up again | <!-- aquarium:block two-factor -->
| `vault_entry_unreadable`, "Store it again" on the page "My access data" | a restore without the key that signs the logins (`web.backup_key` off) on a new computer | each user stores their access data again | <!-- aquarium:block user-secrets -->
| the app says "No connection to the program – reconnecting …" | the program cannot be reached, for example during a restart | nothing while it restarts; the app loads its data again by itself. If it stays, look at the container's state and log |

## While it runs

| What you see | Why | What to do |
| --- | --- | --- |
| `memory_stage` warnings | the container runs short of memory although every cache holds its least ([operations.md](operations.md#emergency-modes)) | give the container more memory |
| a request answers 503 with `Retry-After` (`urn:aquarium:recovering`), `steward_gave_up` | no web worker answered within a minute, or the kernel's OOM killer ended its workers three times | wait and send it again; the log names the cause. With OOM ends, give the container more memory |
| a request answers 500 with a request ID (`urn:aquarium:poison-request`), `steward_poison_request` | the request ended a web worker twice | report it with the request ID; the log holds the stacks of both ends |
| an upload answers 413 (`urn:aquarium:too-large`) | a request body above 8 MiB; the program's own uploads come in pieces | send large files through the upload of the interface or the API ([api.md](api.md#uploads-and-downloads)) |
| `watcher_frozen`, `watcher_request_stuck` | a process or a request hung; the Watcher logged its stacks and ended it, `serve` started it again | nothing, the request was sent again; if it repeats, report the stacks from the log |
| `watcher_probe_late` | the database did not answer within a second because the disk of `/config`, the processor or the memory was short, mostly during the first start; the Watcher ended nothing | nothing. If it stays, `detail` and `memory_pressure` in the event say what is short: put `/config` on a faster disk, or give the container more cores or more memory |
| `watcher_failed`, the container restarts | the database froze five times within ten minutes | look at the events before it; often the memory or the disk of `/config` |
| `cache_failed` | the rack cache failed while the program ran; the request or command failed | the event names the cause; restart the container, which empties the cache | <!-- aquarium:part rack-cache -->
| a job does not start: a tool is `missing` or `unfit` | an external program the job needs is not there or of another version | `status` names it; the start that found it logged `tool_unusable` |
| `config_volume_full` | too little room on `/config` for a backup or an upload | free space, or give the volume more; `status` shows what `/config` holds |
| `scratch_full` | a command's large intermediate data, or the local copy of a remote file for an external program, finds no place with room for its estimate: `/tmp` keeps three quarters of its 128 MiB free, `/config` and `/data` keep 1 GiB or 10% of their disk free ([data.md](data.md#what-config-holds)) | free space on `/config` or `/data`, or give the volume more; the message names the room needed and the most a place has |
| `tool_result_missing` | an external program ended without an error but wrote no file | the log names the program and what it was given; report it, nothing changed in the folder |
| `scratch_ran_full` | the intermediate data grew past the room of its place, while it was filled (in at most two places with room) or while the command read it; a sort needs up to as much room again | free space on the volume the message names; if another place has more room, the command's estimate is too low: report it |
| any other error with an ID such as `E-3F9A` | an unexpected failure | search the ID in the container's log or `/config/logs/error.log`, or `type error <ID>`, and report it with that record ([operations.md](operations.md#error-ids)) |

## Backup and restore

| What you see | Why | What to do |
| --- | --- | --- |
| `outbox_waiting`, a backup "waits for /data" | `/data` cannot be reached right now | nothing: the backup or export waits on `/config` and is delivered once `/data` is back |
| `backup_dropped` | `/data` stayed away, and more than `backup.keep` backups waited on `/config`; the oldest went | bring `/data` back ([backup.md](backup.md#where-backups-go)) |
| `backup_failed` | the backup could not be made; the event names the error | remove the cause, then `backup` again; `config_volume_full` means too little room on `/config` |
| `verify` or `restore` ends with exit code `5` | the archive is damaged, cut off, or changed without a new signature; or, with `backup.signature: strict`, another key signed it | take another archive (`dir backup` shows each one's last check); for another key, compare its fingerprint and confirm it with `--signed-by` ([backup.md](backup.md#signature)) |
| `backup_other_key` | the restored backup was signed by another key than this installation's: expected after setting up anew | if you did not set up anew, check where the backup came from ([backup.md](backup.md#signature)) |
| `restore` ends with exit code `6` | the archive comes from a newer version of the program | restore it with the image of that version or a newer one |
| `external_backup_type`, `external_backup_value` | the external database holds a type or a value no other database has; the message names the column | change the column with a migration, or correct the value, then `backup` again ([data.md](data.md#the-external-database)) | <!-- aquarium:block external-db -->
| `external_backup_format` | the backup's part with the external database was made by a version before this form of it | restore `/config` alone with `--internal-only`, or use the image of the version that made it | <!-- aquarium:block external-db -->
| `external_restore_row` | a row is larger than MariaDB or MySQL takes at once; the database is as it was before | raise `max_allowed_packet` on the server, then restore again | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers -->
| `external_db_interrupted` | a restore of the external database was stopped halfway on MariaDB or MySQL, so its tables are incomplete | restore the backup the message names, or the one you wanted ([backup.md](backup.md#external-data)) | <!-- aquarium:block external-db --> <!-- aquarium:part database-servers -->
| `restore` ends with exit code `7` | a job runs | wait until it ends, or stop it: `stop job <n>` |
| an encrypted archive (`.enc`) does not open | `backup_password` was changed after the archive was made | give the password the archive was made with; a lost password means a lost backup ([backup.md](backup.md#encryption)) | <!-- aquarium:block backup-encryption -->
<!-- aquarium:begin block external-access -->

## Access from outside

| What you see | Why | What to do |
| --- | --- | --- |
| `access_refused`, or `401` with `invalid_token` for a script or agent | its token is missing, wrong, expired or revoked | a new token: a client gets one at `/o/token/`, a personal access token needs a new access ([api.md](api.md#access-from-outside)) |
| `access_without_https` | a token traveled from another machine without HTTPS | put the program behind a reverse proxy with HTTPS ([installation.md](installation.md#mcp-and-accesses-from-outside)) |
| an MCP client cannot connect, finds no tool or cannot sign in | see the table of its own | [mcp.md](mcp.md#troubleshooting) |
<!-- aquarium:end block external-access -->

## Connections to other services

| What you see | Why | What to do |
| --- | --- | --- |
| a connection is "not reachable" on the status page | the service is down, or the address or the secret is wrong | `type connection <name>` checks it now and names the answer |
| `outgoing_host_refused`, `outgoing_redirect_refused` | the connection's address leads to the container itself, a cloud's metadata or a reserved address, or the service redirected elsewhere or away from HTTPS | correct the address on the "Connections" page; a service in the home network is allowed |
| `outgoing_unreachable` with `ConnectError`, the service has HTTPS | the service may have a self-signed certificate | give its certificate authority as the Docker secret `connection_<name>_ca` ([configuration.md](configuration.md#connections)) |
| `outgoing_too_slow` | a streamed transfer fell below the minimum average rate (default 64 KiB/s over 60 s) | check the network or the remote service; an adapter for a legitimately slow link can pass a lower `min_rate` |
| `outgoing_stream_in_request` | a transfer larger than 10 MiB ran inside a web or MCP worker | run large transfers in a queued job or from the command line |
| `outgoing_request_too_long` | inside a web or MCP request a call gets 3 s to connect and 8 s in all, its tries included, so that the request answers before the Watcher ends it; the service took longer | run the call in a queued job or from the command line |
| `outgoing_option_refused` | a library tried to pass `verify=False`, a client certificate (`cert`) or a proxy (`proxies`) through `RequestsAdapter` | remove that option in the adapter; certificate verification and `trust_env=False` are always enforced by the connection |
| `connection_secret_unreadable` | a restore without the key that signs the logins (`web.backup_key`) cannot read the secrets set in the app | enter a connection's secret again with `edit connection-secret`; delete a webhook and create it anew, and give its receiver the new secret |
| `webhook_failed` | the receiver did not answer `2xx` after the last try | check the receiver; `dir webhook` shows the deliveries with their answer |

## Limits

What the program does not overcome, said plainly:

- **A network that inspects HTTPS with a certificate authority of its own,** as many company networks do. The build
  loads Python, the tools and the packages from their sources and checks every certificate against the public
  certificate authorities its tools bring. A certificate authority of your own is not among them, and the template has
  no way yet to add one: the build of the image and of the dev container stops with a certificate error. Build the
  image on a network without that inspection and take it to the computer as a file (`docker save`, `docker load`).
- **No proxy for the program's own connections.** Calls to other services go directly; the program never reads a
  proxy from the environment (`HTTPS_PROXY`). A service with a certificate of its own works with the Docker secret
  `connection_<name>_ca` ([configuration.md](configuration.md#connections)).
- **`/config` on a local disk.** On a network share or a FUSE file system the databases would get damaged, so the
  program does not start there; `/data` may be a share ([installation.md](installation.md#volumes)).
- **One container per pair of volumes, on one machine.** A second container on the same volumes would spoil the
  databases, so the program refuses it, and it does not scale across several machines. It runs on a server in the
  cloud as well, as that one container ([installation.md](installation.md#a-server-in-the-cloud)).
- **A Linux container on x86-64 or ARM64,** with a kernel from 5.3 and at least 1 GiB of memory for the Docker engine.
  Windows needs WSL2, a Mac a Linux VM ([installation.md](installation.md#the-linux-environment-per-computer)).
- **The CPU only.** The program computes on the CPU; there is no work on a GPU.

## See also

- [operations.md](operations.md): logs, error IDs, exit codes and every event, the status page, diagnosis.
- [installation.md](installation.md): the check of a computer, volumes, updates and the way back, the reverse proxy.
- [development.md](development.md): the dev container, the gates and the tests.
- [backup.md](backup.md): backups, signatures and restores.
- [faq.md](faq.md): the questions readers ask, each with a short answer.
- [README.md](README.md): every document with one sentence.
