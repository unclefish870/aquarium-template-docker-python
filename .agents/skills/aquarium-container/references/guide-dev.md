# The platform and the development container

What the user's machine needs, how the dev container works, and what to do when it does not. The binding rules are
CTR-01 and CTR-11 in [rules-container.md](rules-container.md), AUT-09 in `aquarium-workflow`.

## 1. The platform on each host

Aquarium builds Linux containers, so the host provides a Linux environment with Docker (with buildx) and Git, and
nothing else (CTR-01):

| Host | Linux environment | What the agent checks |
| --- | --- | --- |
| Linux | the system itself | Docker Engine with the Compose and buildx plugins, the user in the group `docker` or rootless Docker |
| Windows | WSL2 with a distribution, Docker inside it or Docker Desktop's WSL engine | the project lives in the Linux file system (`~/…`), not on `/mnt/c`; WSL1 does not work |
| macOS | a Linux VM | the options below, as equals |

**Before the first build** `scripts/doctor` checks the host and names the fix for each failure: Docker, Compose and
buildx, the kernel (5.3 or newer), the architecture, the memory (1 GiB at least), the clock, the free space, and notes
on licenses, rootless Docker, SELinux and a project on a Windows drive.

**macOS.** Which VM is a preference (PRI-09): the agent presents the options with a line each, its license and its
consequences, and recommends none. If a Docker solution is already set up, it asks nothing and only names that
solution's license.

| Kind | Options |
| --- | --- |
| VM in the background; Docker commands on macOS | Colima (MIT, Docker Engine), Docker Desktop (proprietary; free only for personal use, education, non-commercial open source and small businesses), OrbStack (proprietary; free only for personal use and non-commercial education), Rancher Desktop (Apache-2.0, with `dockerd`) |
| a full Linux VM, as WSL2 is on Windows | UTM (Apache-2.0), Parallels Desktop (paid), VMware Fusion (free); the editor connects with Remote-SSH |

The pitfalls to name: Apple Silicon is ARM64 and runs x86-64 images only emulated; the macOS file system ignores upper
and lower case by default (a structural test forbids paths that differ only in case); the VM needs CPU, memory and
disk for builds; bind mounts should use `virtiofs` (Colima: `--vm-type vz --mount-type virtiofs`, `--vz-rosetta` for
x86-64 images, and more CPU and memory than its defaults). `docs/installation.md` takes the license notes from the
table above (CTR-01).

**Installing on the host** (Docker, Git, a VM, a package manager) always needs the user's explicit yes for that
installation, in every mode, and is recorded in `records/decisions.md` (AUT-09). The agent explains what it would
install and why, and offers the commands for the user to run.

## 2. The dev container

`compose.dev.yaml` runs the stage `dev` with the source mounted at `/app`:

| What | Where |
| --- | --- |
| Python with the dev group | `/opt/python`, `PYTHONPATH=/app/src` |
| uv, gitleaks, syft, Biome (oasdiff with `external-access`) | `/opt/tools/bin` |
| Node.js and npm | `/opt/node`; the packages in `frontend/node_modules` |
| the Playwright browser | `/opt/playwright` |
| sqlite-multiwriter | `/opt/aquarium`, as in the image |
| git, ps, the browser's libraries | Debian packages of the dev groups |
| the user | the host user's ID (`AQUARIUM_UID`, `AQUARIUM_GID`); home `/home/dev`, writable for every ID |
| `/config`, `/data` | empty folders, so that `python3 -m app` runs here too |
| `/dev/shm` | 1 GiB, as the program needs |
| `.secrets/` | covered by an empty `tmpfs`: development packages never see the agent's secrets |
| Docker | none: no socket, no client |

**`scripts/dev`** is the one way in from the host:

| Call | Does |
| --- | --- |
| `scripts/dev` | a shell |
| `scripts/dev <command>` | one command, then the container is gone (`--rm`); files written to `/app` stay, `/tmp` does not |
| `scripts/dev scripts/vue.py dev` | the interface with hot reload, on `http://127.0.0.1:5173/` only |
| `scripts/dev --paths <command> --from <dir>` | folders outside the project, mounted at their own path (conversion, standards update) |
| `scripts/dev --prepare` | only fetch the toolchain, activate the hooks and build the image (for editors) |
| `scripts/dev --no-build <command>` | the existing image, after a version change that cannot build yet |

Before every call it runs `scripts/update_toolchain fetch`, sets `core.hooksPath` to `scripts/hooks`, creates
`.secrets/` with mode 700, and rebuilds the stage `dev` when its inputs changed (the first build takes minutes). Inside
the dev container it runs the command directly.

**What runs where:**

| On the host | In the dev container |
| --- | --- |
| `git`, the Git hooks (they call `scripts/dev pre-commit`) | `pytest`, `ruff`, `mypy`, `uv`, `npm`, Vitest, Biome, Playwright, `pre-commit` |
| `scripts/gates` (it starts the code gates in the dev container and the image gates itself) | `scripts/vue.py`, `scripts/licenses`, the Python parts of every script |
| `scripts/update_toolchain`, `scripts/mirror_images`, `scripts/doctor` | `python3 -m app <command>` against the empty `/config` |
| `docker compose up` for the program | |
| `scripts/finish secrets` (it must see `.secrets/`) | |

Call the tools by name in the dev container (`biome`, `vitest` from `frontend/node_modules/.bin`); never `npx <name>`
for a tool that is not in `frontend/node_modules`, which would download a stranger's package. Start Vitest through
`scripts/vue.py`, not from the project root.

**The remaining risk** (CTR-11): the source is writable in the dev container, so a compromised development package
could change scripts or hooks that later run on the host. The pins, the waiting time and a review of every change to
`scripts/` and `scripts/hooks/` are the protection; the agent says so when asked.

## 3. Editors

- **VS Code and other editors with dev container support** open `.devcontainer/devcontainer.json`: it runs
  `scripts/dev --prepare` first (`initializeCommand`), then uses the built image (`.devcontainer/compose.yaml`), as
  user `dev` with the host user's ID, the folder `/app`, and port 5173 forwarded. The editor never builds the image
  itself.
- **JetBrains** dev containers use the same files.
- **Without editor support:** edit on the host, run everything through `scripts/dev`.

## 4. Git worktrees

In a worktree, Git keeps its data in the main repository's folder outside the source; `scripts/dev` mounts that folder
at its own path, so Git, the hooks and the gates work there as well. Each worktree builds and uses the same dev image.

## 5. When it fails

| Symptom | Cause | Fix |
| --- | --- | --- |
| `dev: Docker is missing (CTR-01)` | no Docker on this host, or not in the PATH of WSL | §1; `scripts/doctor` names the way |
| `permission denied` on `/var/run/docker.sock` | the user is not in the group `docker`, or the engine does not run | the user's decision (§1); never `sudo scripts/dev` |
| files in the project belong to root | something ran without `scripts/dev` or with `--user 0` | the user changes the owner back; always `scripts/dev` |
| `dev: there is no dev image yet, and after a version change it cannot be built …` | a version in `targets.toml` changed before the update | as the message says: build once from the last commit, then `scripts/update_toolchain update` |
| the toolchain cannot be fetched | no `gh`, a private repository without sign-in, or files another machine has not uploaded | `gh auth login` on the host; with `--no-build` the update loads what is missing |
| a package added but missing in the container | the shell was started before the change | leave it and call `scripts/dev` again, which rebuilds |
| `node_modules` in the project root | Vitest or npm started from the root | remove that folder (it is the agent's own); use `scripts/vue.py` |
| the dev server is not reachable from another device | it listens on `127.0.0.1` only, by design | the user opens it on this machine |
| very slow on macOS or Windows | the project on a shared drive, or the VM's defaults | the project in the Linux file system; more CPU and memory for the VM (§1) |
