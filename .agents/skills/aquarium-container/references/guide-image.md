# The image: reading, changing, adding, checking

How the Dockerfile is built, how to change it without breaking its promises, and how to add a package, a system
library, a program or a model file. The binding rules are CTR-02 to CTR-07 and CTR-10 in
[rules-container.md](rules-container.md).

## 1. What the build promises

| Promise | Where it is kept | Broken by |
| --- | --- | --- |
| everything installed is pinned with its checksum | `uv.lock`, `frontend/package-lock.json`, `config/build/targets.toml`, the digests of `BASE_IMAGE` and `UV_IMAGE` | a package without a lock entry, an image tag without a digest, a download without SHA-256 |
| new versions wait 5 days | `exclude-newer` in `pyproject.toml`, `min-release-age` in `frontend/.npmrc` | a lasting exception in either file; the one-time switch of CTR-05 is the only way past |
| only `fetch` reaches the network | `RUN --network=none` in every later stage | a `RUN` without it, `ADD <url>`, `curl` or apt after `fetch` |
| the final image only copies | the stage `runtime`: `COPY --from=…`, `ENV`, `USER`, `LABEL`, `HEALTHCHECK` | a `RUN` there |
| the image holds no build tools | pip removed in `build`, uv and the compiler never copied | copying `/usr/local/bin/uv`, `/fetch/debs/native` or Node.js into `build` or `runtime` |
| the same sources build the same image | no `created` or `revision` label, bytecode with `unchecked-hash`, the SBOM time from the archive | a label with the build time, a `date` in a build step |
| the program never writes into `/app` | bytecode precompiled, read-only root | a library that writes a cache next to its code; give it a path in `/tmp` or `/run/aquarium` instead |

## 2. Changing the Dockerfile

**Where a change goes:**

| You need | Stage |
| --- | --- |
| a new file loaded from outside | `fetch`, through an entry in `targets.toml` (§4); never a new `curl` line |
| a Debian package in the image | no Dockerfile change: the group `runtime` of `[debian_packages]` (§3) |
| a program or model file in the image | `build`: a `RUN --network=none` with a bind mount of `/fetch` |
| a file of the repository in the image | `build`: `COPY <path> /app/<path>`, and the path into `.dockerignore` |
| something built from source with the compiler | `native`, on the pattern of sqlite-multiwriter or scratchvfs: only the result, its license and an SBOM go on |
| a tool for development | `dev`, from `/fetch/tools/` into `/opt/tools/bin/` |
| a setting of the final image | `runtime`: `ENV`, `LABEL`, `EXPOSE` only |

**How a `RUN` looks after `fetch`:**

```dockerfile
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
set -eu
# … one step, with a comment that says why
EOF
```

- `set -eu` in every heredoc; a check that fails stops the build with a message that names what is wrong
  (`echo "<stage>: <what> …" >&2; exit 1`), never a silent `|| true`.
- Read values of `targets.toml` with the `value` and `entry` helpers of the stage, never a second copy of a version.
- A comment above each step says why it is there, with the rule ID; the file's first lines explain the stages.
- Lines of a building block stand between `# aquarium:begin block <name>` and `# aquarium:end block <name>`, each on
  its own line; a `for` loop over files of a removed block skips them (`if [ -e "$f" ]`).

**Forced duplicates** the structural tests compare (`tests/structure/test_forced_duplicates.py`,
`tests/structure/test_repository.py`):

- `ARG BASE_IMAGE` with `[base_image]`, `ARG UV_IMAGE` with `[uv]` in `targets.toml`.
- The `LABEL`s `title`, `description`, `version`, `licenses`, `source` with `pyproject.toml`.
- Every source of the build context (`COPY`, `--mount=type=bind,source=…`) with the allow list in `.dockerignore`.
- The Debian snapshot as apt's only source, with `--error-on=any`.

**After the change:** `scripts/dev pytest tests/structure/test_repository.py tests/structure/test_forced_duplicates.py`,
then the image gates on the host (`scripts/gates check` picks them when `Dockerfile` or `.dockerignore` changed).

## 3. A package or a Debian package

**Python package.** Choose it first by `aquarium-stack` (one tool per purpose, license). Then:

```bash
scripts/dev uv add <name>==<version>          # runtime; --dev for development only
scripts/dev uv lock --upgrade-package <name>  # a newer version within the 5 days
```

- Add the name to its block's `requirements` (or `requirements_dev`) in `config/build/blocks.toml`; the base is
  `[core]`.
- Only wheels are installed (`no-build`): a package without a wheel for both architectures cannot be used as it is.
  The ways out, in order: another version with wheels, another package, a self-provided wheel (REL-03, only with the
  user's consent).
- A wheel with compiled code needs its SBOM or an entry in `config/build/licenses.toml` for `scripts/update_toolchain
  update` to write the inventory (LIC-05); the update stops and says so.

**npm package.** `scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'`; the block's `npm`
list in `blocks.toml`. Install scripts never run (`npm ci` in `fetch`): a package that needs one does not work here.

**Debian package.** For a library a wheel or a program needs at run time (for example `libpq5` for `psycopg`):

1. Add its name to the group `runtime` of `[debian_packages]` in `targets.toml`; for the dev stage only, to an
   existing group or a new one (`git`, `procps` are examples). Dependencies come along by themselves.
2. `scripts/update_toolchain update` writes `config/build/debian_runtime.toml` with the licenses and the source
   packages for the sources attachment of the release.
3. Build. The end-to-end test of the image (`tests/e2e/run`) checks that every package the image adds to the base
   image belongs to `runtime` or its dependencies.

The snapshot pins the versions. A newer snapshot (`[debian_packages] snapshot`) moves every package at once and is an
update of its own (`aquarium-stack`, packages and tools).

## 4. A program or model file from its vendor

Example: the program needs a command-line tool `mytool`, published on GitHub with a `SHA256SUMS` file, one archive per
architecture, not in Debian.

1. **Check it first** (`aquarium-stack`): the purpose, the license (prefer one under a permissive license or
   Debian's package of it; a copyleft program from its vendor needs its complete source in the release, step 3,
   LIC-03, LIC-04), that it runs on glibc without further libraries.
2. **Add it**, once per architecture, from its source when the vendor is dependable (REL-03):

   ```bash
   scripts/update_toolchain add --tool mytool --arch x86_64  --license MIT --version 1.2.0 --sha256 <hex> https://…/mytool-1.2.0-linux-amd64.tar.gz
   scripts/update_toolchain add --tool mytool --arch aarch64 --license MIT --version 1.2.0 --sha256 <hex> https://…/mytool-1.2.0-linux-arm64.tar.gz
   ```

   `add` takes the file from its source; `--from release` archives it, for a vendor that is not dependable. A
   program names its license (SPDX) and version, which the license inventory needs. Without
   `--sha256` the checksum is recorded at the first download; take the vendor's when it publishes one.
3. **Under a copyleft license (GPL, LGPL, MPL, AGPL), its source too:** the vendor's complete source archive of exactly
   the same version, once for every architecture:

   ```bash
   scripts/update_toolchain add --kind source --tool mytool --arch any --version 1.2.0 --sha256 <hex> https://…/mytool-1.2.0.tar.gz
   ```

   It goes into the sources attachment of every release and never into the image; `THIRD_PARTY_NOTICES.md` names it.
   A new version of the program needs the source of the new version, and adding it removes the old one. A
   weak-copyleft program also needs the user's approval in `[[approved_weak_copyleft]]` (`ecosystem = "tool"`), an
   AGPL program the user's explicit decision first (W3).
4. **Install it in `build`**, after the line that copies `native`:

   ```dockerfile
   # mytool for the module <name> (SEC-02), from the fetch stage; only its binary and license go on.
   RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
   set -eu
   mkdir -p /tmp/mytool
   tar -xzf /fetch/tools/mytool-*.tar.gz -C /tmp/mytool
   install -D -m 0755 /tmp/mytool/mytool /opt/aquarium/bin/mytool
   install -D -m 0644 /tmp/mytool/LICENSE /opt/aquarium/licenses/mytool/LICENSE
   rm -rf /tmp/mytool
   EOF
   ```

   The `build` stage already makes `/opt/aquarium` readable for every user ID and copies it into `runtime`. If the
   tests run it in the dev container too, install it there the same way.
5. **The wrapper** calls `Path("/opt/aquarium/bin/mytool")` through the tool runner (`aquarium-security` §2,
   `aquarium-backend`), and describes the tool for the tool directory.
6. **The license** goes into the inventory and `THIRD_PARTY_NOTICES.md` from the entry's `license` and `version`
   (`scripts/licenses generate`, `aquarium-stack`); the audit refuses one under a copyleft license without the source
   archive of its version (LIC-04). The ldd gate checks that it finds its libraries.

**Model files** follow the same way with `--kind model`; they arrive in `/fetch/models/` and go to
`/opt/aquarium/models/` in `build`. A file of 500 MiB or more takes `--from source`, one of 2 GiB or more must (REL-03).
Never a download at the program's start, never a model hub's client in the program.

## 5. Build cache and speed

- **What rebuilds what:** `fetch` runs again when `targets.toml`, `scripts/fetch_toolchain.py`, `pyproject.toml`,
  `uv.lock` or the frontend's lock files change (minutes, needs the network); `frontend` when `frontend/`, `ui.json`,
  the i18n files or the page templates change; `build` and `runtime` with every change under `src/`, `config/` or
  `reference/`. Put a new step where its inputs live, so that a change of code does not run `fetch` again.
- **No cache mounts are needed:** later stages are offline and read `/fetch`; `fetch` cleans its own caches.
- **Seeing what happened:** `docker compose --progress=plain build app` shows each step and which are `CACHED`.
- **Space:** the build cache grows with every build and has no limit until the engine's `daemon.json` sets one;
  `scripts/doctor` warns while it is missing, and `docs/installation.md` "Disk space and Docker's build cache" shows
  the entry. `docker system df` shows the size; `docker builder prune` and `docker image prune` cost a long rebuild
  and need the user's yes (`aquarium-security` §9).
- **Offline:** BuildKit asks the registry for an image pinned by digest even when Docker holds it. With the images
  kept as files (`[toolchain] images = "local"`), `scripts/mirror_images --load` unpacks them as layouts the build
  takes by the same names; `scripts/dev` and the image gates do it themselves.

## 6. When the build fails

| Message | Cause | Fix |
| --- | --- | --- |
| `fetch: the Debian snapshot … cannot be reached` | snapshot.debian.org down or slow; it has no fallback by design | wait and build again; never another source |
| `sha256sum: WARNING`, `fetch: … checksum` | a file changed at its source, or a download broke | load again; if the vendor replaced the file, the entry is wrong: find out why before changing the checksum |
| `fetch: no Python archive for <arch>` | `[toolchain] architectures` has an architecture without its entries | `scripts/update_toolchain update` |
| a missing or damaged file of `toolchain/` | the cache is incomplete, or another machine has not uploaded yet | `scripts/update_toolchain fetch`; for files in no release yet, `update` loads them |
| `native: multiwriter.so needs <library>`, `native: scratchvfs.so needs <library>` | the extension links more than the C library | the source or the build flags changed; stop and report |
| `native` stops at a warning in `src/native/scratchvfs.c` | a newer compiler or SQLite header finds something in Aquarium's own extension, which builds with `-Werror` | Aquarium Core: stop and report |
| `ConfigError` `scratch_extension_missing` or `scratch_extension_not_loaded` in `build` | scratchvfs did not reach `/opt/aquarium/lib/`, or it does not load into the bundled SQLite | the stage `native` or the copy into the image changed; stop and report |
| the multiwriter pair refused in `build` | `[sqlite_multiwriter]` and the bundled SQLite are not the tested pair | an update of Python or the extension without the other; see `aquarium-stack` |
| `COPY failed: … not found` | the path is missing from the allow list in `.dockerignore` | add it there; the structural test should have said so |
| `dev: there is no dev image yet, and after a version change it cannot be built` | a version bump before `update` | as the message says: build once from the last commit, then `scripts/update_toolchain update` |
| a `uv sync` error about a missing wheel | a package without a wheel for this architecture | §3, the ways out |
| `npm ci` refuses the lock file | `package.json` and `package-lock.json` disagree | `npm install --save-exact` in the dev container, commit both |

Read the first error of the step, not the last line of the log. A build that fails only on one architecture is built
there or in the CI; QEMU emulation is not a reliable judge.

## 7. Checking the image

```bash
image=$(docker compose config --images app)
docker image ls "$image"                                          # size
docker image inspect "$image" --format '{{.Config.User}} {{json .Config.Healthcheck.Test}}'
docker history "$image"                                           # large layers
docker run --rm --network none --entrypoint sh "$image" -c 'for t in pip uv gcc curl npm node; do command -v "$t"; done; true'
```

- The user is `10001:0`, the health check is `python3 -m app health`, and the last command prints nothing.
- A layer that grew by much more than its new content holds something that belongs elsewhere (a cache, a whole
  archive next to the unpacked tool).
- The ldd gate (`scripts/gates`) checks every bundled ELF file in `/opt` and `/app` against the image's libraries.
- The end-to-end tests (`tests/e2e/run`, `serve`, `database`) start the image as `compose.yaml` does; they are part of
  the image gates, with `tests/e2e/storage` for the file servers, and need no manual start.
