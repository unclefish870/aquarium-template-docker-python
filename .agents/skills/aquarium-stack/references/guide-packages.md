# Adding and removing packages

How a Python or npm package enters or leaves the program once it has been chosen ([guide-choosing.md](guide-choosing.md)).
The binding rules are REL-02 (in `aquarium-release`), CTR-05 (in `aquarium-container`), BLK-03 (in
`aquarium-architecture`) and LIC-02, LIC-05 ([rules-licensing.md](rules-licensing.md)). How a file, a Debian package or
a program from its vendor gets into the image is `aquarium-container` §4.

## 1. Before the command

1. **The license class** of the package and of what it pulls in (LIC-02, [guide-licenses.md](guide-licenses.md)).
   Weak copyleft at runtime, AGPL, anything not open source: the user decides first (W3).
2. **The version:** the newest release that is at least 5 days old. Read its release notes; a `0.x` or a pre-release
   is a weak foundation (PRI-12).
3. **Runtime or development:** runtime when the program imports it in `src/` (it reaches the image); development when
   only tests, scripts or checks use it (the dev group, never in the image).
4. **The owner:** `[core]` for the program's own packages; the block whose code uses it, so that it leaves with the
   block (`config/build/blocks.toml`).

## 2. Python

```bash
scripts/dev uv add <name>==<version>              # runtime: [project] dependencies
scripts/dev uv add --dev <name>==<version>        # development: [dependency-groups] dev
```

- **Exact pin.** `uv add <name>` without a version writes a range; always `==`.
- **Both architectures at once.** `pyproject.toml` requires Linux x86-64 and ARM64 (`required-environments`) and
  forbids builds (`no-build`): when a release has no wheel for one architecture or for the image's Python, `uv add`
  fails. Then: an older release that has them, another package, or W5 to the user (QUA-01: the previous Python until
  the package catches up). Never a wheel built by hand; a self-provided package only by §6.
- **The waiting time** is in `[tool.uv]` (`exclude-newer = "5 days"`): uv takes the newest version older than that. A
  version younger than 5 days is not found; that is the rule working, not a fault.
- **The owner lists are complete.** Add the package to `requirements` (runtime) or `requirements_dev` (development) of
  its owner, and every package the lock reaches from it that no other list names yet. `requirements_dev` names the
  whole dev stage, runtime packages included. `tests/structure/test_repository.py`
  (`test_the_python_packages_of_the_blocks_are_those_of_uv_lock`) compares the lists with the lock and prints the
  difference; `scripts/dev uv tree --package <name>` shows what the package pulls in.
- **No marker in `pyproject.toml` is needed** for a block's package: `scripts/prune` removes it by the block's lists
  (`uv remove` when no remaining block needs it at runtime, moved to the dev group when one needs it there).
- **deptry** checks in `gates fast` that every import is declared and every declared package imported
  (`DEP001`–`DEP004`). A package used without an import (a program started by name, a driver loaded from an address,
  data read by another package) goes into `[tool.deptry.per_rule_ignores]` with a comment that names the reason.
- **Typing:** a package without types gets its stubs in the dev group when they exist (`types-…`, `django-stubs`);
  otherwise one `[[tool.mypy.overrides]]` for exactly its modules with `ignore_missing_imports = true` and a comment
  that names the reason, and the wrapper gives the rest of the program typed values (QUA-02,
  `aquarium-code-quality`). Never a global `ignore_missing_imports`.

## 3. npm

```bash
scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'        # dependencies
scripts/dev bash -c 'cd frontend && npm install --save-exact --save-dev <name>@<version>'  # devDependencies
```

- **Exact version** in `package.json`; never `^` or `~`.
- **`frontend/.npmrc` decides the rest:** no install scripts (`ignore-scripts`), versions at least 5 days old
  (`min-release-age=5`), peers never installed on their own (`legacy-peer-deps`): a peer the package needs is named
  in `package.json` itself, exactly pinned.
- **`dependencies` or `devDependencies`:** what ends up in the browser's files (Vue libraries, CodeMirror languages)
  is a dependency; build, test and check tools are dev dependencies. The audit treats them differently (SEC-13).
- **The owner list** `npm` in `config/build/blocks.toml` names the direct packages only
  (`test_the_npm_packages_of_the_blocks_are_those_of_package_json`); a key of `package.json` that belongs to a block
  goes into its `package_keys`.
- **One wrapper:** the package is imported in exactly one component or composable; a large one through `import()`,
  so that it gets a chunk of its own.
- **Never `npx <package>`** to try something: `npx` downloads and runs a package that is not in the lock. Tools of the
  dev container are called directly (`/opt/tools/bin/biome`, `frontend/node_modules/.bin/…`).

## 4. After adding

In this order, each once:

1. `scripts/licenses generate`, then look at the new rows in `THIRD_PARTY_NOTICES.md`: the license is the one
   expected, the source is the package's.
2. The tests the package touches, the wrapper's tests, the workbench section's browser test for a visible part.
3. `scripts/gates fast`: deptry, the block lists, the blocked tools, the types, the style.
4. `scripts/licenses audit` and the audit of its ecosystem (`scripts/dev python3 scripts/python_audit.py` or
   `scripts/dev python3 scripts/vue.py audit`); both also run in `scripts/gates verify`.
5. The ADR and the row in the purpose table of `docs/architecture.md` ([guide-choosing.md](guide-choosing.md) §5), and
   the decision in `records/decisions.md`.

The next `scripts/dev` rebuilds the dev container with the package; the image takes it from `uv.lock` (runtime) or
through the built files (npm).

## 5. Removing

```bash
scripts/dev uv remove <name>                                   # Python
scripts/dev bash -c 'cd frontend && npm uninstall <name>'      # npm
```

Then: the package and what only it pulled in out of the owner lists of `blocks.toml`; its `per_rule_ignores` entry,
its `[[metadata_override]]` or `[[approved_weak_copyleft]]` entry in `config/build/licenses.toml`, its row in the
purpose table and, if its ADR is now void, the ADR marked superseded; `scripts/licenses generate`; `scripts/gates
fast`. A whole building block is removed with `scripts/prune <block>`, never package by package (BLK-04).

## 6. The self-provided exception

A package normally comes from PyPI or npm. It is archived in the attachments of the release instead only after a holistic
review (adoption, maintainers, currency, fit with current versions; age alone is never a reason) finds one of five
grounds, and only with the user's approval (REL-03):

1. no dependable registry or official download path;
2. an uncertain foundation (alpha or pre-stable, minimal adoption) the program still relies on;
3. unmaintained for at least three years, no maintained replacement chosen, and working only through the program's own glue code;
4. dubious installers run during installation;
5. the registry's wheel links a library in statically whose license the program cannot meet in that form (an LGPL
   library a user must be able to replace).

It is archived unchanged as a wheel (or built from the unchanged upstream source in a disposable container when no wheel
exists) with its license files; `[tool.uv.sources]` points only at the local file, with no fallback to the registry;
`targets.toml` has its `[[file]]` entry with SHA-256 and reason; `docs/build.md` lists it with its exit condition; a
structural test keeps the three in agreement. Fixes go into the glue code first. A package that STK-08 has changed
inside needs none of the five grounds; it is built from the unchanged source plus one patch file, with a local version
label and an ADR. Every update reviews whether it can return to its registry. The template's two examples are
`adaptive-concurrency` (ground 2) and `tinydb-smartcache` (ground 3).

**Built from the source archive (ground 5).** In a disposable container from the base image, without network once the
inputs are there: the unchanged source archive from PyPI and its build backend, both checked by SHA-256, Python from
the toolchain, and the `-dev` packages of the library from the same Debian snapshot. Build one wheel per architecture
of `[toolchain] architectures`, check with `ldd` that it links the shared library and with one call that it imports
and works, and keep the recipe as a script of the project. The library's runtime package goes into the group
`runtime` of `[debian_packages]`; `scripts/update_toolchain update` then adds its Debian source packages (REL-04).
Each entry's `source` names the source archive, its exit condition the registry's wheel that links the library as a
shared one.

## 7. When it fails

| Message | Cause | Way out |
| --- | --- | --- |
| `No solution found … was published after the exclude newer time` | the version is younger than 5 days | an older version, or wait; for a security fix the one-time switch ([guide-updates.md](guide-updates.md) §3) |
| `Resolving despite existing lockfile due to removal of exclude newer for package <x>` and then no solution | `uv.lock` holds a one-time switch for `<x>` whose 5 days have not passed | give the same `--exclude-newer-package <x>=false` again until the day has passed; then the next `uv lock` drops it |
| uv names a missing wheel for one of the required environments (`aarch64` or `x86_64`) | no wheel for that architecture or for the image's Python | §2 "Both architectures"; W5 |
| `DEP001`, `DEP002`, `DEP003`, `DEP004` | declared and imported packages differ | declare it, remove it, import it where it belongs, or an ignore with its reason |
| `assert rt_lock == listed_rt` / `dev_lock == listed_dev` | an owner list in `blocks.toml` misses a package of the lock, or names one too many | add the named packages to their owner, remove the stale ones |
| npm finds no matching version | the version is younger than 5 days, or does not exist | an older version; for a security fix the one-time switch |
| the package does not work with a peer in our version (its `peerDependencies`) | it needs another major version of a package tool | a version of the package that fits ours; never `--force` |
| the blocked-tools test names the package | it is on the list in `config/build/blocked.toml` | the package tool its row names |
| the license audit fails | class not allowed, decision missing, metadata missing | [guide-licenses.md](guide-licenses.md) §5 |
