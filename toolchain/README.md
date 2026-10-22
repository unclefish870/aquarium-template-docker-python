# Local toolchain cache

`scripts/update_toolchain fetch` fills this folder from the toolchain releases named in `config/build/targets.toml`
and checks every file; `scripts/dev` runs it before every build. Git ignores everything here except this file and
`.dockerignore` (REL-01, REL-03). The build reads the folder as the named build context `toolchain` and verifies every
SHA-256 again; `.dockerignore` keeps the source packages (`sources/`) and the base image status (`.base-image/`) out
of it, because the build never reads them.
