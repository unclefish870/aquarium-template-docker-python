# Packages and tools of Aquarium

How the packages, tools and images of Aquarium change. The commands are in
[docs/build.md](../docs/build.md#keeping-packages-and-tools-current); this file says when and under which conditions.

## When packages change

Dependencies change only in the package check before a release ([release.md](release.md#2-the-package-check)) or as a
security fix. Asking the registries what is newer (`uv tree --outdated`, `npm outdated`) is a search for updates and
belongs there too. Never hold a package back quietly: every finding and every non-obvious package decision (including
any held-back, core, or self-provided package) is discussed with the maintainer immediately, and anything deferred past
the release receives its own labeled issue at once.

- A package is added pinned exactly: `scripts/dev uv add <name>==<version>`, in `frontend/`
  `npm install --save-exact <name>@<version>`. It goes into the list of its block in `config/build/blocks.toml` and
  gets its license checked (PRI-07, LIC-02).
- A new version waits 5 days after its publication. A deliberate exception uses the one-time switch on the command
  (`--exclude-newer-package <name>=false`, `--min-release-age=0`), never an entry in `pyproject.toml` or
  `frontend/.npmrc`: nothing temporary has to be removed later.
- `npm update <name>` takes the newest version, not the one that was released: check the version afterward.
- After an update of `@tabler/core`: `python3 scripts/maintain/tabler_reference.py`. After every package update, the
  traps and guides of the skills that name the package follow, with a note "earlier so, now so" in the skill of its
  area (`aquarium-frontend`, `aquarium-ui`, `aquarium-backend`, `aquarium-stack`).
- The toolchain follows with `scripts/update_toolchain update`, followed immediately by
  `scripts/update_toolchain check-released`. If `check-released` exits 1 (a `from = "release"` file changed or was
  added, such as a new Playwright browser, a new `sqlite-multiwriter`, or a self-provided wheel), never fall back to
  an upstream source in CI: show `scripts/update_toolchain stage`, get the owner's confirmation, and run
  `scripts/update_toolchain stage --confirm` before pushing the pull request
  ([release.md](release.md#2-the-package-check), [pitfalls.md](pitfalls.md#build-and-toolchain)). Such a change also
  needs a release candidate before the next release ([release.md](release.md#the-two-kinds-of-releases)).

## Routine and larger updates

The package check does the routine updates in its own branch; every larger one gets a labeled issue of its own at once,
and the owner decides which are done before the release.

- **Routine:** a patch or minor version, or a major version that needs no change of Aquarium's code beyond a few small
  fixes, with every test green. The note "earlier so, now so" in a skill counts as routine.
- **Larger**, whatever its version number, as soon as one of these holds:
  - changes of the code in several places;
  - a migration or a new API of the package;
  - a side-by-side layout: the old and the new version installed next to each other;
  - a new minor version of Python, a new major version of Node.js or a new Debian release of the base image;
  - a package Aquarium provides itself, or the foundation the program stores its data on (SQLite, sqlite-multiwriter);
  - a change of rules or skills beyond a note;
  - another package still blocks it.

An update that looked routine and turns out larger leaves the branch and gets its issue.

## Security fixes

When `npm audit`, `pip-audit` or Dependabot reports a vulnerability in a package of a lock file, the smallest version
that fixes it comes at once: without the 5 days, at every severity, only that package and no other update with it
(the one-time switch above). Checksums, the audit, the license check and the tests apply as always. The fix comes with
the next release ([release.md](release.md#rhythm)).

## Packages Aquarium provides itself

Every package comes through its installer: PyPI, npm, the Debian snapshot, a maker's release with its checksum.
Aquarium provides one itself only after a holistic review (adoption, maintainers, currency, whether it still does what
it should and fits the current versions) that meets one of the grounds in
[docs/build.md](../docs/build.md#self-provided-packages). Age alone is never a reason. Always:

- the license allows passing it on;
- the original file is unchanged (the same SHA-256), or, where no finished wheel exists or the package is changed
  (below), built from the original source in a throwaway container without credentials, everything it loads checked,
  the recipe and the sources kept;
- the finished form (a wheel or a binary per architecture) with its license text beside it, an entry in
  `config/build/targets.toml` (the build takes it only from the release, never from the registry), and a row with
  reason and date in [docs/build.md](../docs/build.md#self-provided-packages).

Every such package is approved by the owner.

### Changing a package

A correction goes into Aquarium's own code around the package first. The package itself is changed when one of these
holds:

- the correction around it does not solve the problem, or not reliably;
- it would take far more effort or code than the change in the package;
- the problem can only be solved inside the package.

Condition in every case: the license of the package allows changing it and passing the changed version on. Then:

- the change is as small as possible and in one place, a patch file in `config/build/patches/`, applied to the
  unchanged source with its checksum, with a test that fails without it; `scripts/maintain/test_multiwriter` runs the
  tests of `sqlite-multiwriter` itself, also with the sanitizers, before a change of its patch is merged;
- the changed package has its own version label (`1.4.2+patched.1`) and a note of the change beside its license, and
  Aquarium provides it through the toolchain of its own release, never from the registry (above);
- a decision record in [docs/decisions/](../docs/decisions/README.md) names the reason of the three, the change, and
  when Aquarium returns to the unchanged package;
- the change is offered to the package's authors: the agent drafts the report, the maintainer sends it. Aquarium does
  not wait for them.

## A license that is hard to find

When the license of a package is not plain, look everywhere: metadata and classifiers, the heads of the source
files, the README, older tags and commits, the packaging of Debian, conda-forge or Fedora, the author's page. Record
what was found and where. **No license at all** means every right stays with the author: the package is out, from
PyPI too. Then ask the author for a license or a written permission (through the owner), otherwise take a replacement,
otherwise write it anew from what it does, never copying the other code. Allowed: a license name without its text
(the standard text with author and year beside it), public domain, the Unlicense, CC0.

## Files from unofficial sources

A file found outside the official sources is untrusted: record where it came from, compare it with the original
source or its checksums where possible, read its source, and build it only in a throwaway container.
