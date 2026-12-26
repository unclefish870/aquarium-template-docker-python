# Updating packages, Python and the toolchain

How the agent brings a package, TypeScript, Python, Node.js or a tool to a newer version without breaking the program
and without loosening a check. The binding rules are REL-02 and REL-03 (in `aquarium-release`), CTR-05 (in
`aquarium-container`), QUA-01 (in `aquarium-code-quality`), SEC-13 (in `aquarium-security`) and LIC-05
([rules-licensing.md](rules-licensing.md)). Standards updates of the skills themselves are REL-12 (`aquarium-release`).

## 1. When, and how much

| Trigger | What the agent does |
| --- | --- |
| a Dependabot pull request | checks it like an update it makes itself (§4) and reports; the pull request builds as it is |
| pip-audit or `npm audit` reports an advisory | §7, at once |
| the user asks for updates | lists what is newer (`uv tree --outdated --depth 1`, `npm outdated`), proposes an order, updates package by package |
| before a release | the newest Python patch (QUA-01); the advisories; the self-provided packages reviewed (§6) |
| a standards update asks for a version | the version its migration notes name, as a milestone of its own (REL-12) |

Never "everything to the newest" in one command (`uv lock --upgrade`, `npm update`, `npm-check-updates -u`): a
broken build then has dozens of suspects, and a compromised release hides among the rest. One package, or one group
that is released together and only works together (`@codemirror/*`, Vitest with `@vitest/coverage-v8`, the
`@tanstack/*` table packages, `django-stubs` with Django), per step.

**A major version** (`2.x` → `3.0`) is read like a migration: its notes name what was removed and renamed. For a tool
of the package (Django, Vue, Tabler with Bootstrap, BootstrapVueNext, Pinia Colada, TypeScript, Granian …) the rules
of use and the traps of the skills describe the version the template ships; a new major changes them, so it goes with
the user's decision and as a milestone of its own, never inside another step.

**The tested combinations** of the template decide where a package tool stays behind: VueUse only in the major that
BootstrapVueNext accepts, TypeScript only as far as vue-tsc and typescript-eslint follow (§5), Bootstrap only in the
version Tabler ships. A package whose peer range excludes the newer version stays where it is; never `--force`, never
`legacy-peer-deps` used to skip a real conflict.

## 2. Before the update

1. **The baseline:** `scripts/gates fast` green, and the tests the package touches run once. A red baseline is noted,
   not fixed inside the update; the update is compared against it.
2. **The notes:** the changelog or release notes of every version between the current and the target, the migration
   guide for a major. Note removed functions, changed defaults, new deprecation warnings, a raised minimum (Python,
   Node.js, a peer).
3. **The age:** the target is at least 5 days old, or it is a security fix (§3).
4. **The license:** a new version may change it; the license audit says so (`the approval … is for 'X'`), but read it
   in the notes first ([guide-licenses.md](guide-licenses.md)).

## 3. The commands and the waiting time

```bash
scripts/dev uv lock --upgrade-package <name>                                   # newest version older than 5 days
scripts/dev uv add <name>==<version>                                           # a direct pin to an exact version
scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'
```

A direct Python dependency is pinned with `==` in `pyproject.toml`: move the pin with `uv add <name>==<version>`;
`--upgrade-package` moves what the pins allow, which is how a transitive package is updated.

**Skipping the waiting time for one package** is for every security fix, which never waits (CTR-05), and for another
deliberate decision of the user, that one with its reason in `records/decisions.md`. It is a one-time switch, never a
line in `pyproject.toml` or `frontend/.npmrc`:

```bash
scripts/dev uv add --exclude-newer-package <name>=false <name>==<version>
scripts/dev uv lock --upgrade-package <name> --exclude-newer-package <name>=false
scripts/dev bash -c 'cd frontend && npm install --save-exact --min-release-age=0 <name>@<version>'
scripts/dev bash -c 'cd frontend && npm update <name> --package-lock-only --min-release-age=0'  # only in the lock file
```

`uv.lock` remembers the switch (`[options.exclude-newer-package]`). Until the 5 days of that version have passed,
every later `uv lock`, `uv add` or `uv remove` stops with "Resolving despite existing lockfile due to removal of
exclude newer for package …" unless it gets the same switch again; after that day the next `uv lock` drops the entry
by itself. The build is not affected (`uv sync --frozen` installs the lock as it is). npm keeps nothing: the lock file
holds the version, `min-release-age` applies only to the next install.

## 4. After the update

1. **The tests the package touches,** found by its users: `git grep -l "<import name>" src tests frontend/src
   frontend/tests`; for an interface package the views that use it and their browser tests.
2. **`scripts/gates fast`** (types, style, deptry, block lists, blocked tools, unit, contract and structure tests).
3. **`scripts/gates check`** when the package is used widely (Django, Vue, a test tool): it chooses by the diff. Name
   its duration before starting.
4. **The audits** of the ecosystem and the licenses once: `scripts/dev python3 scripts/python_audit.py` or
   `scripts/dev python3 scripts/vue.py audit`, `scripts/licenses audit`; `scripts/licenses generate` when the notices
   changed.
5. **Further checks are the user's choice:** `scripts/gates verify` runs at every milestone end anyway, and mutation
   testing of the changed files when the test package has it (QUA-14); when the update is large, the agent asks whether
   the user wants a further check now, says what it finds and how long it takes, and the user decides
   (`aquarium-testing`).

**Fixing what breaks:**

- Fix the code to the new version's way; never `# type: ignore`, `// @ts-ignore`, `@ts-expect-error`, `any`,
  `noqa`, a weaker `tsconfig` or mypy setting, a skipped or loosened test, `ignoreDeprecations`, or a pin back that
  nobody records.
- A new deprecation warning is fixed in the same step when the fix is clear; otherwise it is a finding in the report.
- A stricter checker that finds a real bug in the program's code (an always-true condition, an unreachable branch,
  a wrong type): fix it when the intent is clear, otherwise report it to the user with the place and the reason; never
  silence it to get the update through.
- When it cannot be fixed in reasonable effort, the update is reverted (`git checkout -- uv.lock pyproject.toml` or
  `frontend/package.json frontend/package-lock.json`, then `scripts/dev` rebuilds) and reported with the reason.

**The report** to the user, also when the update stopped: package, old and new version, what the notes said that
matters here, what changed in the code, which checks ran with their result against the baseline, what is still red
and why, and the bugs the update found.

## 5. TypeScript

The template ships TypeScript 6.0 with `module: "ESNext"`, `moduleResolution: "bundler"`, `strict` and `types`
set, and without `baseUrl`, so the defaults of 6.0 change nothing.

**TypeScript 7** is a native compiler (written in Go), checks like 6.0, but ships **no programmatic API** in 7.0 (7.1
brings a new, different one). Several tools of the package load that API: `vue-tsc`, `typescript-eslint`,
`type-coverage`, `knip`, `dependency-cruiser` and `vite-plugin-checker`. So:

- **Not plainly.** A plain `typescript@7` breaks every one of them.
- **Side by side:** the 6.0 API under the name `typescript` and the 7.0 compiler beside it:

  ```bash
  scripts/dev bash -c 'cd frontend && npm install --save-exact --save-dev \
    typescript@npm:@typescript/typescript6@<6.x> @typescript/native@npm:typescript@<7.x>'
  ```

  `tsc` then runs 7.0, `tsc6` runs 6.0, and every `import ts from "typescript"` gets the 6.0 API. Only when every
  API tool accepts this layout, and their peer ranges allow it, is the step taken; until then TypeScript stays on 6.
- **Clean under both:** the `tsconfig` files must pass 6.0 and 7.0, because the tools still use 6.0's checks:
  every deprecation of 6.0 is an error in 7.0, and `ignoreDeprecations` no longer exists.
- **Node.js:** the 7.0 launcher needs a recent Node.js; the image's version is `node` in `[tools]` of
  `config/build/targets.toml`.
- **The DOM types** change with every TypeScript version; a new error there is fixed in the code without changing
  run-time behavior.

Errors that newer TypeScript versions report and what they usually mean: a conditional type that no longer resolves
to one branch, an intersection of a type variable with a primitive that became `never`, a type predicate inferred from
a `filter` callback that narrows an array, a regular expression with a missing group, an always-truthy condition
(missing parentheses, a function not called), a variable never assigned before a nested function reads it, an import
of a package subpath its `exports` map does not publish (use the published path, never a copied type).

## 6. Python, Node.js, the tools, the browser and the Debian snapshot

These versions are in `config/build/targets.toml`, not in a lock file.

**Python (QUA-01).** The newest stable version, pinned, with the newest patch before every release.
`scripts/update_toolchain update` reports when a newer version has become possible. A change of the version touches
forced duplicates, kept equal by a consistency test: `[python] version` and `build` in `targets.toml`, `requires-python`
in `pyproject.toml`, `python_version` of mypy and `target-version` of ruff. Then `scripts/update_toolchain update`
writes the archive entries, and `uv lock` must find wheels for both architectures for every package; a package without
them keeps the previous Python (W5, the user decides).

<!-- aquarium:begin variant reef -->
**The SQLite inside Python.** The program's databases run through sqlite-multiwriter, tested with exactly the SQLite
of the bundled Python: `[sqlite_multiwriter] sqlite` in `targets.toml`. Every start compares it with
`sqlite3.sqlite_version` and refuses to start on a difference (`platform/database_engine.py`). A new Python build that
brings another SQLite therefore stops the program; there is no fallback to plain SQLite. Stay on the build whose
SQLite matches, or take the pair from a standards update that tested it. Changing `sqlite` or the extension's
`version` in a project is a change of the data's core: only with the user's yes and a green `scripts/gates full`. A
version with a label such as `+patched.1` is built with the patch of its name in `config/build/patches/`: for a newer
one, check first whether it still needs the patch (the exit condition in `docs/build.md`, STK-08).
<!-- aquarium:end variant reef -->

**Node.js, actionlint, gitleaks, syft, zizmor, oasdiff, the browser.** The version in `[tools]` (the browser follows the Playwright pin in
`uv.lock`), then `scripts/update_toolchain update`. A Node.js major also raises what the npm packages may require;
read their `engines` before.

**The Debian snapshot.** A newer `snapshot` in `[debian_packages]` brings the security fixes of Debian's packages;
`scripts/update_toolchain update` resolves the groups again and rewrites the license inventory
`config/build/debian_runtime.toml`.

**The base image and uv** are mirrored by digest (`scripts/mirror_images`, SET-08, `aquarium-container`).

After any of these: `scripts/gates verify` on the host (the change reaches the image, so it builds it), and at the next
release `scripts/update_toolchain release vX.Y.Z` for new archived files only with the user's permission (GIT-10). A
compiled wheel that `update` stops at needs its `[[native_wheel]]` entry for the new version
([guide-licenses.md](guide-licenses.md) §4).

## 7. Security advisories

| Situation | Way |
| --- | --- |
| a fixed version exists that the pins allow | update that one package now, of any severity, without other updates; past the waiting time with the one-time switch when the fix is younger than 5 days; the advisory's ID in the commit message |
| the fixed version is in a transitive package | `uv lock --upgrade-package <transitive>`; for npm `npm update <transitive> --package-lock-only` when the depending packages already accept the fix, otherwise update the direct package that pulls it in to a version that accepts it |
| only a new major of the direct package has the fix | the user decides (§1, major versions); until then the exception path if it qualifies |
| no fixed version, or none the depending packages accept | the exception path of SEC-13 (`config/build/audit_exceptions.toml`, a row in `docs/security.md`, a review date; for Python a `guard` test that proves the affected path is never taken) |

Never npm `overrides` to force a version under a tool, and never `--audit-level` lowered: both hide the finding
instead of answering it.

## 8. The self-provided packages and the skills

- **Self-provided packages** (`[tool.uv.sources]`, the table in `docs/build.md`): every update round checks the exit
  condition of each; when it is met, the package returns to its registry with the user's yes, and the archive entry,
  the source and the table row go.
- **The traps in the skills** name what an agent may know from older versions. When an update makes one of them wrong,
  the skill is not edited in the project (it is template-owned and replaced by every standards update): the finding
  goes into `records/standards-feedback.md`, sent to Aquarium only with the user's consent (`aquarium-main`).
