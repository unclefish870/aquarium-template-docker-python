# Multi-stage build: fetch -> system -> native -> deps -> frontend -> build -> runtime, and dev for the dev container
# (CTR-04).
#
# Only `fetch` may reach the network; every later RUN has --network=none. Everything installed is pinned and checked
# (CTR-05): Python packages by uv.lock, npm packages by frontend/package-lock.json, Debian packages by the signed
# index of a fixed Debian snapshot, Python and the tools by the SHA-256 in config/build/targets.toml. The few files
# without a dependable source (the browser of the dev stage) enter as the named build context `toolchain`, the local
# cache that scripts/update_toolchain fetch fills from the toolchain release:
#
#   docker buildx build --build-context toolchain=toolchain --target runtime .
#
# The final image needs nothing from that context. toolchain/.dockerignore keeps the source packages out of it.

# debian:13-slim by digest (CTR-02). Forced duplicate of [base_image] in targets.toml, kept equal by a consistency
# test.
ARG BASE_IMAGE=debian:13-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
# uv by digest (CTR-02). Forced duplicate of [uv] in targets.toml, kept equal by a consistency test.
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8

FROM ${UV_IMAGE} AS uv
FROM scratch AS toolchain

# --- fetch: load and verify everything the build installs, for the target architecture ------------------------------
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
value() {  # $1 = section, $2 = key: a string value of targets.toml
    awk -v section="[$1]" -v key="$2" '/^\[/ { inside = ($0 == section) }
        inside && $1 == key { gsub(/"/, "", $3); print $3; exit }' /build/targets.toml
}
snapshot=$(value debian_packages snapshot)
codename=$(value base_image codename)
# The Debian snapshot is apt's only source: no fallback to the moving archives. It is reached over http because the
# base image has no CA certificates yet; apt checks every package against the index signed with Debian's key.
cp /var/lib/dpkg/status /build/base-status
rm -f /etc/apt/sources.list /etc/apt/sources.list.d/*
cat >/etc/apt/sources.list.d/snapshot.sources <<SOURCES
Types: deb
URIs: http://snapshot.debian.org/archive/debian/$snapshot
Suites: $codename $codename-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp

Types: deb
URIs: http://snapshot.debian.org/archive/debian-security/$snapshot
Suites: $codename-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp
SOURCES
# A snapshot's Release files are old by design; the signature still holds.
printf 'Acquire::Check-Valid-Until "false";\nAcquire::Retries "5";\n' >/etc/apt/apt.conf.d/90snapshot
attempt=1
until apt-get update -qq --error-on=any; do
    if [ "$attempt" -ge 5 ]; then
        echo "fetch: the Debian snapshot $snapshot cannot be reached; the build has no other source" >&2
        exit 1
    fi
    sleep $((attempt * 10))
    attempt=$((attempt + 1))
done
# For this stage only: the CA certificates for the downloads below, curl for Python, and libatomic1 for Node.js.
apt-get install -qq --yes --no-install-recommends ca-certificates curl libatomic1 >/dev/null
# Python, checked with sha256sum before anything from it runs; Python then checks the rest.
set -- $(awk -v want="\"$arch\"" '
    function flush() { if (kind == "\"python\"" && arch == want) print name, sha, source
        kind = arch = name = sha = source = "" }
    /^\[/ { flush() }
    $1 == "name" { name = $3 } $1 == "kind" { kind = $3 } $1 == "arch" { arch = $3 } $1 == "sha256" { sha = $3 }
    $1 == "source" { source = $3 }
    END { flush() }' /build/targets.toml | tr -d '"')
[ $# -eq 3 ] || { echo "fetch: no Python archive for $arch in targets.toml" >&2; exit 1; }
curl --fail --silent --show-error --location --proto '=https' --retry 5 --output /build/python.tar.gz "$3"
echo "$2  /build/python.tar.gz" | sha256sum --check --strict --quiet
tar -xzf /build/python.tar.gz -C /opt
/opt/python/bin/python3 -I /build/fetch_toolchain.py --arch "$arch" --targets /build/targets.toml \
    --toolchain /toolchain --out /fetch --base-status /build/base-status
EOF
# Python packages from uv.lock, installed straight into the runtime: once without and once with the dev group, each
# into a fresh copy, so that the dev stage never mixes two versions of a package. No bytecode yet (`build` makes it).
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock /build/project/
RUN <<'EOF'
set -eu
export PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_NO_INSTALL_PROJECT=1 UV_PYTHON=/opt/python/bin/python3 \
    UV_PROJECT_ENVIRONMENT=/opt/python UV_CACHE_DIR=/tmp/uv UV_LINK_MODE=copy
cd /build/project
if [ -d /fetch/wheels ]; then
    mkdir -p /build/project/toolchain
    cp -a /fetch/wheels /build/project/toolchain/wheels
fi
rm -rf /opt/python && tar -xzf /build/python.tar.gz -C /opt
uv sync --quiet --no-dev
cp -a /opt/python /fetch/python-runtime
/opt/python/bin/python3 -I /build/fetch_toolchain.py --targets /build/targets.toml --leave-out /fetch/python-runtime
rm -rf /opt/python && tar -xzf /build/python.tar.gz -C /opt
uv sync --quiet
mv /opt/python /fetch/python-dev
rm -rf /tmp/uv
EOF
# npm packages from package-lock.json, with the Node.js loaded above. The marker tells scripts/vue.py that
# node_modules matches the lock file.
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc /build/frontend/
RUN <<'EOF'
set -eu
mkdir /tmp/node
tar -xzf /fetch/tools/node-v*.tar.gz -C /tmp/node --strip-components=1
cd /build/frontend
PATH=/tmp/node/bin:$PATH npm ci --cache /tmp/npm --loglevel error
printf '%s' "$(sha256sum package-lock.json | cut -d' ' -f1)" >node_modules/.aquarium-lock
mv node_modules /fetch/node_modules
rm -rf /tmp/node /tmp/npm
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

# --- native: the SQLite extensions, compiled ------------------------------------------------------------------------
# The C compiler (the group `native` of [debian_packages]) builds, for the target architecture and without network,
# the SQLite extensions: Aquarium's own scratchvfs from src/native/ (DAT-08) and those the program's variant brings,
# from their source archives with Aquarium's patches (STK-08). Only the results go on: the extensions, the license and
# NOTICE of a foreign one with a note of the change, and an SPDX SBOM of each, what was built from what.
# The compiler never reaches the image or the dev stage. An extension may need nothing but the C library; anything
# else stops the build.
FROM system AS native
RUN --network=none \
    --mount=type=bind,from=fetch,source=/fetch,target=/fetch \
    --mount=type=bind,source=config/build/targets.toml,target=/build/targets.toml \
    --mount=type=bind,source=config/build/patches,target=/build/patches \
    --mount=type=bind,source=src/native,target=/build/native <<'EOF'
set -eu
value() {  # $1 = section, $2 = key: a string value of targets.toml
    awk -v section="[$1]" -v key="$2" '/^\[/ { inside = ($0 == section) }
        inside && $1 == key { gsub(/"/, "", $3); print $3; exit }' /build/targets.toml
}
entry() {  # $1 = file name, $2 = key: a string value of its [[file]] entry
    awk -v want="\"$1\"" -v key="$2" '/^\[/ { inside = 0 } $1 == "name" { inside = ($3 == want) }
        inside && $1 == key { gsub(/"/, "", $3); print $3; exit }' /build/targets.toml
}
only_libc() {  # $1 = an extension: stops the build when it needs any library but the C library
    for library in $(readelf --dynamic "$1" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'); do
        case "$library" in
            libc.so.6 | libm.so.6 | libpthread.so.0 | ld-linux-*.so.*) ;;
            *) echo "native: $(basename "$1") needs $library; only the C library is allowed" >&2; exit 1 ;;
        esac
    done
}
dpkg --install --skip-same-version /fetch/debs/native/*.deb >/dev/null
arch=$(uname -m)
install -d /out/sbom
# What the variant builds sets `headers` and `created` for scratchvfs below.
# aquarium:begin variant reef
version=$(value sqlite_multiwriter version)
license=$(value sqlite_multiwriter license)
upstream=${version%%+*}  # without the label of the patch: the version of the archive
archive="sqlite-multiwriter-$upstream.tar.gz"
mkdir /tmp/src
tar -xzf "/fetch/tools/$archive" -C /tmp/src --strip-components=1
cd /tmp/src
# The time of the SBOM below: the newest file of the archive (the commit), so that the same sources give the same SBOM.
created=$(date -u -d "@$(find . -type f -printf '%T@\n' | sort -n | tail -n 1 | cut -d. -f1)" +%Y-%m-%dT%H:%M:%SZ)
built=$(make --no-print-directory version)
[ "$built" = "$upstream" ] || { echo "native: the archive holds sqlite-multiwriter $built, not $upstream" >&2; exit 1; }
changed="the archive, unchanged"
if [ "$version" != "$upstream" ]; then
    # Aquarium's patch sets the version label too. One whose lines do not match the archive's stops the build.
    patch="sqlite-multiwriter-$upstream.patch"
    patch --strip=1 --fuzz=0 --forward --batch --input="/build/patches/$patch" >&2
    built=$(make --no-print-directory version)
    [ "$built" = "$version" ] || { echo "native: patched, it is sqlite-multiwriter $built, not $version" >&2; exit 1; }
    # The note of the change beside the license: what the patch says before its first file.
    install -d /out/licenses/sqlite-multiwriter
    sed '/^--- /,$d' "/build/patches/$patch" >/out/licenses/sqlite-multiwriter/CHANGES
    changed="the archive with config/build/patches/$patch, SHA-256 $(sha256sum "/build/patches/$patch" | cut -d' ' -f1)"
fi
headers=/tmp/src/third_party/sqlite
make extension PLATFORM=linux >/tmp/build.log 2>&1 || { tail -n 40 /tmp/build.log >&2; exit 1; }
only_libc dist/multiwriter.so
install -D -m 0644 dist/multiwriter.so /out/lib/multiwriter.so
# aquarium:end variant reef
# scratchvfs: every warning stops the build, hardened, only its entry point visible. The SQLite header in `$headers` is
# older than or equal to the SQLite of Python, and the extension calls only functions both have.
gcc -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -Werror -fPIC -shared -pthread -fvisibility=hidden -s \
    -fstack-protector-strong -D_FORTIFY_SOURCE=3 -Wl,-z,relro,-z,now,-z,noexecstack \
    -I"$headers" -o /tmp/scratchvfs.so /build/native/scratchvfs.c
only_libc /tmp/scratchvfs.so
install -D -m 0644 /tmp/scratchvfs.so /out/lib/scratchvfs.so
# aquarium:begin variant reef
install -D -m 0644 LICENSE /out/licenses/sqlite-multiwriter/LICENSE
install -D -m 0644 NOTICE /out/licenses/sqlite-multiwriter/NOTICE
# The SBOM: the package from its archive, and the file built from it.
source_sha=$(entry "$archive" sha256)
source_url=$(entry "$archive" source)
file_sha=$(sha256sum /out/lib/multiwriter.so | cut -d' ' -f1)
copyright=$(sed -n '/^Copyright /p' NOTICE | head -n 1)
cat >/out/sbom/sqlite-multiwriter.spdx.json <<SBOM
{
  "spdxVersion": "SPDX-2.3",
  "dataLicense": "CC0-1.0",
  "SPDXID": "SPDXRef-DOCUMENT",
  "name": "sqlite-multiwriter-$version-$arch",
  "documentNamespace": "https://spdx.org/spdxdocs/sqlite-multiwriter-$version-$arch-$file_sha",
  "creationInfo": {"created": "$created", "creators": ["Tool: Dockerfile stage native"]},
  "packages": [{
    "name": "sqlite-multiwriter",
    "SPDXID": "SPDXRef-Package-sqlite-multiwriter",
    "versionInfo": "$version",
    "supplier": "Organization: SQLite Cloud, Inc.",
    "downloadLocation": "$source_url",
    "sourceInfo": "Built from $changed",
    "filesAnalyzed": false,
    "checksums": [{"algorithm": "SHA256", "checksumValue": "$source_sha"}],
    "licenseConcluded": "$license",
    "licenseDeclared": "$license",
    "copyrightText": "$copyright",
    "externalRefs": [{"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl",
      "referenceLocator": "pkg:github/sqliteai/sqlite-multiwriter@$upstream"}]
  }],
  "files": [{
    "fileName": "/opt/aquarium/lib/multiwriter.so",
    "SPDXID": "SPDXRef-File-multiwriter",
    "checksums": [{"algorithm": "SHA256", "checksumValue": "$file_sha"}],
    "licenseConcluded": "$license",
    "copyrightText": "$copyright"
  }],
  "relationships": [
    {"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES",
      "relatedSpdxElement": "SPDXRef-Package-sqlite-multiwriter"},
    {"spdxElementId": "SPDXRef-File-multiwriter", "relationshipType": "GENERATED_FROM",
      "relatedSpdxElement": "SPDXRef-Package-sqlite-multiwriter"}
  ]
}
SBOM
# aquarium:end variant reef
# The SBOM of scratchvfs: Aquarium's source file under the license of [standards], and the file built from it; its
# time `$created` comes from the sources, so that the same sources give the same SBOM.
aquarium=$(value standards version)
aquarium_license=$(value standards license)
repository=$(value standards repository)
copyright=$(awk '/^\[/ { inside = ($0 == "[standards]") } inside && $1 == "copyright" {
    sub(/^[^"]*"/, ""); sub(/"[^"]*$/, ""); print; exit }' /build/targets.toml)
source_sha=$(sha256sum /build/native/scratchvfs.c | cut -d' ' -f1)
file_sha=$(sha256sum /out/lib/scratchvfs.so | cut -d' ' -f1)
cat >/out/sbom/aquarium-scratchvfs.spdx.json <<SBOM
{
  "spdxVersion": "SPDX-2.3",
  "dataLicense": "CC0-1.0",
  "SPDXID": "SPDXRef-DOCUMENT",
  "name": "aquarium-scratchvfs-$aquarium-$arch",
  "documentNamespace": "https://spdx.org/spdxdocs/aquarium-scratchvfs-$aquarium-$arch-$file_sha",
  "creationInfo": {"created": "$created", "creators": ["Tool: Dockerfile stage native"]},
  "packages": [{
    "name": "aquarium-scratchvfs",
    "SPDXID": "SPDXRef-Package-aquarium-scratchvfs",
    "versionInfo": "$aquarium",
    "supplier": "NOASSERTION",
    "downloadLocation": "$repository",
    "filesAnalyzed": false,
    "checksums": [{"algorithm": "SHA256", "checksumValue": "$source_sha"}],
    "licenseConcluded": "$aquarium_license",
    "licenseDeclared": "$aquarium_license",
    "copyrightText": "$copyright"
  }],
  "files": [{
    "fileName": "/opt/aquarium/lib/scratchvfs.so",
    "SPDXID": "SPDXRef-File-scratchvfs",
    "checksums": [{"algorithm": "SHA256", "checksumValue": "$file_sha"}],
    "licenseConcluded": "$aquarium_license",
    "copyrightText": "$copyright"
  }],
  "relationships": [
    {"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES",
      "relatedSpdxElement": "SPDXRef-Package-aquarium-scratchvfs"},
    {"spdxElementId": "SPDXRef-File-scratchvfs", "relationshipType": "GENERATED_FROM",
      "relatedSpdxElement": "SPDXRef-Package-aquarium-scratchvfs"}
  ]
}
SBOM
EOF

# --- deps: the runtime and the runtime packages ----------------------------------------------------------------------
FROM system AS deps
ENV PATH=/opt/python/bin:$PATH
COPY --from=fetch /fetch/python-runtime/ /opt/python/

# --- frontend: the Vue build in a stage of its own (UI-10) ------------------------------------------------------------
# Node.js and the npm packages of the fetch stage build the app, the stylesheet from the tokens of ui.json and
# icons.svg from the icons the page templates name; the app takes the `offline` texts of the i18n files along. Only
# the result goes on to `build`, so Node.js and node_modules never reach the image, and a change of the Python
# sources does not build it again.
FROM deps AS frontend
COPY frontend/ /app/frontend/
COPY config/frontend/ui.json /app/config/frontend/ui.json
COPY config/frontend/i18n/ /app/config/frontend/i18n/
COPY src/app/entrypoints/web/templates/ /app/src/app/entrypoints/web/templates/
RUN --network=none \
    --mount=type=bind,from=fetch,source=/fetch,target=/fetch \
    --mount=type=bind,source=scripts/vue.py,target=/build/vue.py <<'EOF'
set -eu
dpkg --install --skip-same-version /fetch/debs/libatomic1_*.deb >/dev/null
mkdir /tmp/node
tar -xzf /fetch/tools/node-v*.tar.gz -C /tmp/node --strip-components=1
cp -a /fetch/node_modules /app/frontend/node_modules
PATH=/tmp/node/bin:$PATH python3 -I /build/vue.py build --frontend /app/frontend --out /out/vue
EOF

# --- build: program files, bytecode, no pip ---------------------------------------------------------------------------
# Later also model files from /fetch/models (REL-03).
FROM deps AS build
# The Python sources; the C sources of src/native/ only ever reach the stage `native`.
COPY src/app/ /app/src/app/
# aquarium:begin variant layout
# The variant's own files, each at its place among the shared ones.
COPY variants/reef/src/app/ /app/src/app/
# aquarium:end variant layout
# The shipped configuration (read-only at runtime, FMT-01) and pyproject.toml for name and version (PRI-13).
COPY config/backend/ /app/config/backend/
COPY config/frontend/ /app/config/frontend/
COPY config/settings/ /app/config/settings/
COPY pyproject.toml /app/
# The Aquarium version and template in [standards], for --version and the page "About" (REL-12, LIC-01).
COPY config/build/targets.toml /app/config/build/
# The seeds of the reference database (DAT-09).
COPY reference/ /app/reference/
# The built Vue app (UI-10).
COPY --from=frontend /out/vue/ /app/src/app/entrypoints/web/static/build/vue/
# The SQLite extensions with their licenses and SBOMs.
COPY --from=native /out/ /opt/aquarium/
RUN --network=none \
    --mount=type=bind,source=scripts/licenses.py,target=/build/licenses.py \
    --mount=type=bind,source=LICENSE,target=/build/top/LICENSE \
    --mount=type=bind,source=THIRD_PARTY_NOTICES.md,target=/build/top/THIRD_PARTY_NOTICES.md <<'EOF'
set -eu
# Image license collection (LIC-01, LIC-05): project LICENSE, THIRD_PARTY_NOTICES.md, Aquarium notice,
# Apache NOTICE files, weak-copyleft license texts and OFL-1.1 font licenses.
python3 -I /build/licenses.py collect --root /app --top-files /build/top --out /opt/aquarium/licenses
# No image ships an extension that its own start would refuse: the database engine's version and SQLite are the tested
# pair, and scratchvfs loads.
PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 python3 -c 'from pathlib import Path
from app.platform import database_engine, scratch
database_engine.check(Path("/app/config/build/targets.toml"))
scratch.check()'
# The reference database is built here, never committed; the CSV seeds stay out of the image (DAT-09).
PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 python3 -m app.platform.reference /app
rm -f /app/reference/seed/*.csv
# No image ships a settings definition its schema refuses; the start then reads it without the schema (FMT-07).
PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 python3 -c 'from pathlib import Path
from app.platform.settings_definition import load_definition, load_schema
folder = Path("/app/config/settings")
load_definition(folder / "settings.xml", load_schema(folder / "settings.xsd"))'
# Brotli and gzip copies of the static files beside them, which WhiteNoise serves (UI-10); the Vue build has its own
# from scripts/vue.py already.
python3 -I -m whitenoise.compress -q /app/src/app/entrypoints/web/static/vendor
# pip removes itself; its warning about running as root would only be noise in the build log.
python3 -I -m pip uninstall --yes --quiet --root-user-action=ignore pip
rm -rf /opt/python/lib/python3.*/ensurepip/_bundled
# Precompiled once; the program never writes bytecode at runtime (CTR-07). -f compiles again what the Python archive
# brings, so that every file is checked by no time stamp.
python3 -I -m compileall -q -j 0 -f --invalidation-mode unchecked-hash /opt/python/lib /app/src
# The program's command by its name from pyproject.toml (CTR-10, SET-10): `docker exec <container> <name> …`.
name=$(python3 -I -c 'import tomllib; print(tomllib.load(open("/app/pyproject.toml", "rb"))["project"]["name"])')
printf '#!/bin/sh\nexec python3 -m app "$@"\n' > "/opt/python/bin/$name"
chmod 755 "/opt/python/bin/$name"
# Readable for every user ID, whatever the umask of the computer that checked out the source.
chmod -R u=rwX,go=rX /app /opt/aquarium
# Mount points of the volumes (CTR-13). A new named volume takes over owner and mode: the default user and group 0
# can write, the group Docker gives a user ID set without a group (SEC-10). The setgid bit keeps everything created
# inside in group 0, and the program creates it group-writable (umask 007), so any user ID in group 0 can use it.
install -d -m 2770 /volumes/config /volumes/data
EOF

# --- dev: development packages and tools for the dev container (CTR-11) ----------------------------------------------
# The source is mounted at /app. Built on `system` with the runtime that has the dev group, never on top of `deps`.
# uv keeps uv.lock here (uv lock, uv add, uv remove); the packages change only with a rebuild of this stage, so uv
# never installs into the image at run time (UV_NO_SYNC).
FROM system AS dev
ENV PATH=/opt/tools/bin:/opt/node/bin:/opt/python/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    PYTHONPATH=/app/src \
    UV_PYTHON=/opt/python/bin/python3 \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_SYNC=1
# aquarium:begin variant layout
# The template's program lies in two folders: what the variants share, and the variant's own files.
ENV PYTHONPATH=/app/src:/app/variants/reef/src
# aquarium:end variant layout
COPY --from=fetch /fetch/python-dev/ /opt/python/
COPY --from=uv /uv /opt/tools/bin/uv
# The SQLite extensions as in the image, so that the program runs here as it does there.
COPY --from=native /out/ /opt/aquarium/
# The bytecode of Python and the packages: the container runs with the host user's ID, which cannot write it below
# /opt/python, so without it every process would compile Django and the others anew. Checked by time stamp, as a
# package may still change here.
RUN --network=none python3 -I -m compileall -q -j 0 /opt/python/lib
# Debian packages of the other groups of [debian_packages]: git, ps, and the browser's system libraries. User 1000 is
# `dev`, the editor's remote user. compose.dev.yaml runs the container with the host user's ID, which may differ, so
# the home directory (caches only) is writable for every ID.
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
set -eu
dpkg --install --skip-same-version /fetch/debs/*.deb >/dev/null
rm -rf /var/cache/debconf/*-old /var/lib/dpkg/*-old
useradd --uid 1000 --user-group --create-home --home-dir /home/dev --shell /bin/bash dev
chmod 1777 /home/dev
# The volumes of the program (CTR-13), so that `python3 -m app` runs in the dev container too.
install -d -m 1777 /config /data
EOF
# The tools; Biome is the binary of its npm package for this architecture. Tools of removed blocks are absent and
# skipped here.
RUN --network=none --mount=type=bind,from=fetch,source=/fetch,target=/fetch <<'EOF'
set -eu
mkdir -p /opt/tools/bin
for f in /fetch/tools/actionlint_*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin actionlint; done
for f in /fetch/tools/gitleaks_*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin gitleaks; done
for f in /fetch/tools/syft_*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin syft; done
for f in /fetch/tools/zizmor-*.tar.gz; do tar -xzf "$f" -C /opt/tools/bin zizmor; done
# aquarium:begin block external-access
for f in /fetch/tools/oasdiff_*.tar.gz; do
    if [ -e "$f" ]; then tar -xzf "$f" -C /opt/tools/bin oasdiff; fi
done
# aquarium:end block external-access
for f in /fetch/node_modules/@biomejs/cli-linux-*/biome; do
    if [ -e "$f" ]; then install -m 0755 "$f" /opt/tools/bin/biome; fi
done
for f in /fetch/tools/node-v*.tar.gz; do
    if [ -e "$f" ]; then mkdir -p /opt/node && tar -xzf "$f" -C /opt/node --strip-components=1; fi
done
EOF
# The Playwright browser from the toolchain, checked against targets.toml, goes where Playwright looks for it, with
# the revision its package expects.
ARG TARGETARCH
RUN --network=none \
    --mount=type=bind,from=toolchain,target=/toolchain \
    --mount=type=bind,source=config/build/targets.toml,target=/build/targets.toml \
    --mount=type=bind,source=scripts/fetch_toolchain.py,target=/build/fetch_toolchain.py <<'EOF'
set -eu
arch=$([ "$TARGETARCH" = arm64 ] && echo aarch64 || echo x86_64)
python3 -I /build/fetch_toolchain.py --arch "$arch" --kinds browser --targets /build/targets.toml \
    --toolchain /toolchain --out /tmp/fetch
python3 -I - <<'PYTHON'
import importlib.util, json, os, pathlib, shutil, zipfile
spec = importlib.util.find_spec("playwright")
zips = sorted(pathlib.Path("/tmp/fetch/browsers").glob("chrome-headless-shell-*.zip"))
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
shutil.rmtree("/tmp/fetch", ignore_errors=True)
PYTHON
EOF
WORKDIR /app

# --- runtime: the final image, only COPY from earlier stages ---------------------------------------------------------
FROM system AS runtime
COPY --from=build /opt/python /opt/python
COPY --from=build /opt/aquarium /opt/aquarium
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
# What the image is and where an agent finds its commands (CLI-11), from pyproject.toml (DOC-08); a structural test keeps
# them equal. No `created` or `revision`, so that the same sources build the same image.
LABEL org.opencontainers.image.title="aquarium" \
      org.opencontainers.image.description="Aquarium: rule set and template for building larger Python programs as Docker containers with any AI tool." \
      org.opencontainers.image.version="1.5.0rc1" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/unclefish870/aquarium-template-docker-python" \
      org.opencontainers.image.url="https://github.com/unclefish870/aquarium-template-docker-python" \
      org.opencontainers.image.documentation="https://github.com/unclefish870/aquarium-template-docker-python#for-ai-agents-and-scripts" \
      aquarium.commands="aquarium --help --json" \
      aquarium.cli-reference="https://github.com/unclefish870/aquarium-template-docker-python/blob/main/docs/cli.md" \
      aquarium.llms="/llms.txt"
# aquarium:begin block external-access
LABEL aquarium.api="/api/openapi.json" \
      aquarium.mcp="aquarium mcp --profile read"
# aquarium:end block external-access
# Without arguments the container serves the web interface (CTR-10); `docker run <image> <command>` runs a command
# instead.
EXPOSE 8080
# aquarium:begin block external-access
# MCP over the network (MCP-05): a second Granian process, only with this block.
EXPOSE 8081
# aquarium:end block external-access
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python3", "-m", "app", "health"]
ENTRYPOINT ["python3", "-m", "app"]
CMD ["serve"]
