# Local toolchain cache

The build installs Python packages, npm packages, Debian packages, Python and the tools straight from their sources,
pinned by `uv.lock`, `frontend/package-lock.json` and `config/build/targets.toml`. This folder holds only the rest:
files without a dependable source, such as the Playwright browser of the dev stage, and the source packages of the
sources release (REL-01, REL-03, REL-04).

`scripts/update_toolchain fetch` fills it from the toolchain releases named in `config/build/targets.toml` and checks
every file; `scripts/dev` runs it before every build. Git ignores everything here except this file and
`.dockerignore`. The build reads the folder as the named build context `toolchain` and verifies every SHA-256 again;
`.dockerignore` keeps the source packages (`sources/`) and the base image status (`.base-image/`) out of it, because
the build never reads them.
