# Local toolchain cache

The build installs Python packages, npm packages, Debian packages, Python and the tools straight from their sources,
pinned by `uv.lock`, `frontend/package-lock.json` and `config/build/targets.toml`. This folder holds only the rest:
files without a dependable source, such as the Playwright browser of the dev stage, and the source packages that go
with every release (REL-01, REL-03, REL-04).

`scripts/update_toolchain fetch` fills it from the attachments of the release of the version, or from the release an
entry of `config/build/targets.toml` names, and checks every file; `scripts/dev` runs it before every build. Git ignores
everything here except this file and `.dockerignore`. The build reads the folder as the named build context `toolchain`
and verifies every SHA-256 again; `.dockerignore` keeps the source packages (`sources/`), the base image status
(`.base-image/`) and the images kept as files (`images/`) out of it, because the build never reads them there.

With `[toolchain] images = "local"` (local only and local first, SET-08), `images/` holds the base image, uv and the
other images of `targets.toml` as one `.tar` per image and architecture, written by `scripts/mirror_images --save`.
`scripts/update_toolchain fetch` loads them into Docker and unpacks them as OCI layouts, and the build takes the
base image and uv from these layouts by the same digests, without a registry. The `.tar` files stay outside Git like
the rest of this folder; another machine keeps its own with `scripts/mirror_images --save`, by the same digests.
