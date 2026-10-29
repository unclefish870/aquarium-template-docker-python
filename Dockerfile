# Multi-stage build: fetch -> system -> deps -> frontend -> build -> dev -> runtime (CTR-04).
#
# Only `fetch` may reach the network; every later RUN has --network=none. Everything installed comes from the
# toolchain, verified by SHA-256 against config/build/targets.toml (CTR-05). The toolchain enters as the named build
# context `toolchain`, the local cache that scripts/update_toolchain fetch fills from the toolchain release:
#
#   docker buildx build --build-context toolchain=toolchain --target runtime .
#
# Without that context the stage below stays empty and `fetch` stops with a hint. toolchain/.dockerignore keeps the
# source packages out of the context: the build never reads them.

# debian:13-slim by digest (CTR-02). Forced duplicate of [base_image] in targets.toml, kept equal by a consistency
# test.
ARG BASE_IMAGE=debian:13-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad

FROM scratch AS toolchain

# --- fetch: collect and verify every toolchain file for the target architecture -----------------------------------
FROM ${BASE_IMAGE} AS fetch
ARG TARGETARCH
COPY config/build/targets.toml scripts/fetch_toolchain.py /build/
RUN --mount=type=bind,from=toolchain,target=/toolchain <<'EOF'
set -eu
case "$TARGETARCH" in
    amd64) arch=x86_64 ;;
    arm64) arch=aarch64 ;;
    *) echo "fetch: unsupported architecture $TARGETARCH" >&2; exit 1 ;;
esac
# Verify the Python archive with sha256sum before running anything from it; Python then checks the rest.
set -- $(awk -v want="\"$arch\"" '
    function flush() { if (kind == "\"python\"" && arch == want) print name, sha; kind = arch = name = sha = "" }
    /^\[/ { flush() }
    $1 == "name" { name = $3 } $1 == "kind" { kind = $3 } $1 == "arch" { arch = $3 } $1 == "sha256" { sha = $3 }
    END { flush() }' /build/targets.toml | tr -d '"')
[ $# -eq 2 ] || { echo "fetch: no Python archive for $arch in targets.toml" >&2; exit 1; }
if [ -z "$(ls -A /toolchain)" ]; then
    echo "fetch: the build context 'toolchain' is missing or empty. Build with scripts/dev, docker compose build or" >&2
    echo "  docker buildx build --build-context toolchain=toolchain ..., after scripts/update_toolchain fetch" >&2
    exit 1
fi
[ -f "/toolchain/python/$1" ] || { echo "fetch: $1 is missing; run scripts/update_toolchain fetch" >&2; exit 1; }
echo "$2  /toolchain/python/$1" | sha256sum --check --strict --quiet
tar -xzf "/toolchain/python/$1" -C /opt
/opt/python/bin/python3 -I /build/fetch_toolchain.py \
    --arch "$arch" --targets /build/targets.toml --toolchain /toolchain --out /fetch
rm -rf /opt/python
EOF

# --- system: the base image with the Debian packages the program needs at runtime (CTR-05) -------------------------
# The group `runtime` of [debian_packages] in targets.toml, for example the CA certificates; every later stage and the
# final image build on it, so that the final stage still only copies.
FROM ${BASE_IMAGE} AS system
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
set -eu
if ls /fetch/debs/runtime/*.deb >/dev/null 2>&1; then
    dpkg --install --skip-same-version /fetch/debs/runtime/*.deb >/dev/null
fi
rm -rf /var/cache/debconf/*-old /var/lib/dpkg/*-old /var/log/dpkg.log /var/log/apt
EOF

# --- deps: the runtime and the runtime packages ----------------------------------------------------------------------
FROM system AS deps
ENV PATH=/opt/python/bin:$PATH \
    PIP_NO_INDEX=1 \
    PIP_FIND_LINKS=/fetch/wheels \
    PIP_REQUIRE_HASHES=1 \
    PIP_ONLY_BINARY=:all: \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore
RUN --network=none \
    --mount=type=bind,from=fetch,source=/fetch,target=/fetch \
    --mount=type=bind,source=requirements.txt,target=/build/requirements.txt <<'EOF'
set -eu
tar -xzf /fetch/python/cpython-*.tar.gz -C /opt
python3 -I -m pip install --no-compile -r /build/requirements.txt
EOF

# --- frontend: the Vue build in a stage of its own (UI-10) ------------------------------------------------------------
# Node.js and the npm packages of the toolchain build the app, the stylesheet from the tokens of ui.json and icons.svg
# from the icons the page templates name; the app takes the `offline` texts of the i18n files along. Only the result
# goes on to `build`, so Node.js and node_modules never reach the image, and a change of the Python sources does not
# build it again.
FROM deps AS frontend
COPY frontend/ /app/frontend/
COPY config/frontend/ui.json /app/config/frontend/ui.json
COPY config/frontend/i18n/ /app/config/frontend/i18n/
COPY src/app/entrypoints/web/templates/ /app/src/app/entrypoints/web/templates/
RUN --network=none \
    --mount=type=bind,from=fetch,source=/fetch,target=/fetch \
    --mount=type=bind,source=scripts/vue.py,target=/build/vue.py <<'EOF'
set -eu
mkdir /tmp/node
tar -xzf /fetch/tools/node-v*.tar.gz -C /tmp/node --strip-components=1
PATH=/tmp/node/bin:$PATH python3 -I /build/vue.py build --frontend /app/frontend --packages /fetch/npm --out /out/vue
EOF

# --- build: program files, bytecode, no pip ---------------------------------------------------------------------------
# Later also model files from /fetch/models (REL-03).
FROM deps AS build
COPY src/ /app/src/
# The shipped configuration (read-only at runtime, FMT-01) and pyproject.toml for name and version (PRI-13).
COPY config/backend/ /app/config/backend/
COPY config/frontend/ /app/config/frontend/
COPY config/settings/ /app/config/settings/
COPY pyproject.toml /app/
# Migrations and seeds of the databases (DAT-04, DAT-09).
COPY data/ /app/data/
# The built Vue app (UI-10).
COPY --from=frontend /out/vue/ /app/src/app/entrypoints/web/static/build/vue/
RUN --network=none <<'EOF'
set -eu
# aquarium:begin block reference-db
# The reference database is built here, never committed; the CSV seeds stay out of the image (DAT-09).
PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 python3 -m app.platform.reference /app
rm -f /app/data/seed/*.csv
# aquarium:end block reference-db
python3 -I -m pip uninstall --yes --quiet pip
rm -rf /opt/python/lib/python3.*/ensurepip/_bundled
# Precompiled once; the program never writes bytecode at runtime (CTR-07).
python3 -I -m compileall -q -j 0 --invalidation-mode unchecked-hash /opt/python/lib /app/src
# Readable for every user ID, whatever the umask of the computer that checked out the source.
chmod -R u=rwX,go=rX /app
# Mount points of the volumes (CTR-13). A new named volume takes over owner and mode: the default user and group 0
# can write, the group Docker gives a user ID set without a group (SEC-10). The setgid bit keeps everything created
# inside in group 0, and the program creates it group-writable (umask 007), so any user ID in group 0 can use it.
install -d -m 2770 /volumes/data /volumes/backups /volumes/storage
EOF

# --- dev: development packages and tools for the dev container (CTR-11) ----------------------------------------------
# The source is mounted at /app. Tools of removed blocks are absent from the toolchain and skipped here.
FROM deps AS dev
ENV PATH=/opt/tools/bin:/opt/node/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    PYTHONPATH=/app/src
# Debian packages from the toolchain ([debian_packages] in targets.toml): git, and the browser's system libraries.
# User 1000 is `dev`, the editor's remote user. compose.dev.yaml runs the container with the host user's ID, which may
# differ, so the home directory (caches only) is writable for every ID.
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
set -eu
dpkg --install --skip-same-version /fetch/debs/*.deb >/dev/null
rm -rf /var/cache/debconf/*-old /var/lib/dpkg/*-old
useradd --uid 1000 --user-group --create-home --home-dir /home/dev --shell /bin/bash dev
chmod 1777 /home/dev
# The volumes of the program (CTR-13), so that `python3 -m app` runs in the dev container too.
install -d -m 1777 /data /backups /storage
EOF
RUN --network=none \
    --mount=type=bind,from=fetch,source=/fetch,target=/fetch \
    --mount=type=bind,source=requirements.txt,target=/build/requirements.txt \
    --mount=type=bind,source=requirements-dev.txt,target=/build/requirements-dev.txt <<'EOF'
set -eu
python3 -I -m pip install -r /build/requirements.txt -r /build/requirements-dev.txt
mkdir -p /opt/tools/bin
for f in /fetch/tools/gitleaks_*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin gitleaks; done
for f in /fetch/tools/syft_*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin syft; done
for f in /fetch/tools/biome-linux-*; do
    if [ -e "$f" ]; then install -m 0755 "$f" /opt/tools/bin/biome; fi
done
for f in /fetch/tools/node-v*.tar.gz; do
    if [ -e "$f" ]; then mkdir -p /opt/node && tar -xzf "$f" -C /opt/node --strip-components=1; fi
done
EOF
# The Playwright browser goes where Playwright looks for it, with the revision its package expects.
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
#!/opt/python/bin/python3 -I
import importlib.util, json, os, pathlib, zipfile
spec = importlib.util.find_spec("playwright")
zips = sorted(pathlib.Path("/fetch/browsers").glob("chrome-headless-shell-*.zip"))
if spec and zips:
    package = pathlib.Path(spec.origin).parent
    browsers = json.loads((package / "driver/package/browsers.json").read_text())["browsers"]
    revision = next(b["revision"] for b in browsers if b["name"] == "chromium-headless-shell")
    target = pathlib.Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]) / f"chromium_headless_shell-{revision}"
    with zipfile.ZipFile(zips[0]) as archive:
        for info in archive.infolist():
            path = pathlib.Path(archive.extract(info, target))
            if mode := info.external_attr >> 16:
                path.chmod(mode & 0o7777)
    (target / "INSTALLATION_COMPLETE").touch()
EOF
WORKDIR /app

# --- runtime: the final image, only COPY from earlier stages ---------------------------------------------------------
FROM system AS runtime
COPY --from=build /opt/python /opt/python
COPY --from=build /app /app
COPY --from=build --chown=10001:0 /volumes/ /
ENV PATH=/opt/python/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONSAFEPATH=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp
WORKDIR /app
# Any user ID works (SEC-10, CTR-13); this is only the default when the platform sets none. A bind mount needs write
# access for the chosen ID; a named volume is shared by every ID in group 0, the default user included.
USER 10001:0
# Without arguments the container serves the web interface (CTR-10); `docker run <image> <command>` runs a command
# instead.
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python3", "-m", "app", "health"]
ENTRYPOINT ["python3", "-m", "app"]
CMD ["serve"]
