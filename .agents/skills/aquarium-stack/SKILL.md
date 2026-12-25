---
name: aquarium-stack
description: "The Aquarium package and what enters or leaves it: one tool per purpose (STK-02), building on what exists, no second tool even on request, packages before custom code (STK-08), going beyond with wrapper and ADR, blocked tools, adding, removing, updating Python and npm packages, the 5-day wait and its one-time switch, block lists in blocks.toml, the program's license, classes, audit, THIRD_PARTY_NOTICES.md, licenses.toml, updating Python, TypeScript, Node.js, toolchain. Use when: a library, package, framework or external program is needed, considered, added, removed or updated; a general task is about to be solved with custom code; the user asks for a specific tool; a Dependabot pull request, a pip-audit, npm audit, license audit or deptry finding; choosing or checking a license; the newest Python. Not for: how an area uses its tools (area skills), files or programs in the image (aquarium-container), releases and standards updates (aquarium-release), security findings in custom code (aquarium-security)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-stack

Which tool serves which purpose, and how anything enters, changes or leaves the program. Three things matter most:

1. **One tool per purpose, and one way per need.** The purpose table (STK-02) names the tool for every purpose the
   package covers, with its rule of use and what it is not for. A need is built with what the program already has,
   never beside it; a second tool for a purpose of the package is never added, not even when the user asks (STK-01,
   STK-05).
2. **Packages before custom code, beyond the package by fixed rules.** A solved problem is solved with a package, made
   to fit with a wrapper, glue and translation even at considerable effort; custom code only where a limit of STK-08 is
   proven. Base first, search widely, weigh several candidates, nothing twice, exactly one wrapper, an ADR and a row
   in the project's purpose table (STK-06). The template recommends no tools; it gives the rules to choose them.
3. **Every package is pinned, waited for, licensed and owned.** Added with uv or npm in the dev container, exactly
   pinned, at least 5 days old, listed under its owner in `config/build/blocks.toml`, its license class checked and
   its notice generated (REL-02, CTR-05, LIC-02, LIC-05). Nothing is edited by hand in a lock file.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. How a package or program is put into the image is in `aquarium-container`; how each
area uses its tools is in the area skills (`aquarium-backend`, `aquarium-frontend`, `aquarium-ui`, `aquarium-data` …).

## 1. When a change touches the package

| The situation | What to do | Section |
| --- | --- | --- |
| a need comes up (a format, a protocol, a widget, an effect, a check) | the decision path: existing mechanism → purpose table → pruned block → selection rules | §3, [guide-choosing.md](references/guide-choosing.md) |
| the user asks for a named tool (Tailwind, Celery, axios, Chart.js …) | the package tool that covers the wish, shown with the wish met; honest about the template (STK-05) | §3, [guide-choosing.md](references/guide-choosing.md) §6 |
| a Python or npm package goes in or out | `uv add` / `npm install --save-exact` in the dev container, the block lists, the license, deptry | §4, [guide-packages.md](references/guide-packages.md) |
| an external program or a model file | the selection rules here; the file through `scripts/update_toolchain add` (`aquarium-container`) | §3, `aquarium-container` §4 |
| a license is unclear, copyleft, missing or the audit fails | the class matrix and the entries of `config/build/licenses.toml` | §5, [guide-licenses.md](references/guide-licenses.md) |
| the program's own license (`license` in planning) | MIT recommended, the user decides, the Aquarium notice stays | §5, [guide-licenses.md](references/guide-licenses.md) §1 |
| a Dependabot pull request, a pip-audit or npm audit finding, the user asks for updates | one package or one related group at a time, read its notes, check, report | §6, [guide-updates.md](references/guide-updates.md) |
| Python, Node.js, a tool, the browser or the Debian snapshot gets a new version | `config/build/targets.toml` and `scripts/update_toolchain update` | §6, [guide-updates.md](references/guide-updates.md) §6 |

## 2. The package at a glance

The full table is STK-02 in [rules-stack.md](references/rules-stack.md); load it before any tool is chosen. Each row
has the purpose, the tool, the rule of use, what it is not for, and the kind:

- **Base**: always there, never asked for, never pruned (Django, Granian, SQLite with sqlite-multiwriter, the catalog,
  the job system, Halo, `ConfigFiles`, the file gateway, `stamina`, Apprise, Vue, Pinia Colada, Tabler's Sass with
  BootstrapVueNext, TanStack Table, ECharts, `@lucide/vue`, the test and check tools …).
- **Building block**: shipped and tested, removed when the program does not use it (`external-access`,
  `external-db`, `two-factor`, `backup-encryption`, `installable-app`, `feedback`, `sortable`, `dashboard`, `panes`,
  `user-secrets`). A pruned block comes back with `scripts/prune --restore` (BLK-05), never as another tool.
- **The program's own components** (`frontend/src/components/`): each wraps one of Tabler's parts; views use the
  component, never the part's classes.

The exact versions live in `config/build/targets.toml` and the lock files. The project's own additions stand in the
table "Purpose table" of `docs/architecture.md`, each with its ADR.

## 3. Before anything new: the decision path

1. **An existing mechanism?** A recurring task is a schedule of a job, a message goes through `notify`, a call to a
   service through `outgoing`, a copy of the backups through the built-in backup and the file gateway. Extend it;
   never a second way beside it (STK-01).
2. **A purpose of the package?** Then its tool by its rule of use, also when the user named another one (STK-05).
3. **A pruned building block?** Restore it (BLK-05).
4. **A blocked tool?** Never (STK-07, `config/build/blocked.toml`); also not through a dependency the program
   imports.
5. **Otherwise extend (STK-06, STK-08):** search widely for finished tools (registries, code hosts, the
   distributions); weigh at least two candidates by the selection rules (native first, license, maintenance, both
   architectures and the image's Python, CSP, offline, size, accessibility, overlap, data). The best one is taken and
   made to fit with a wrapper, glue and translation, even at considerable effort; a weakness is closed around it
   first; where that does not work, costs far more or is impossible, the package itself is changed, if its license
   allows it (isolated patch, provided through the program's own release, recorded, offered upstream). A
   detour that keeps a package beats a shortcut with custom code, and a tie goes to the package. Custom code only where
   a limit is proven: none exists; unsuitable (misses the core even with a change inside); out of proportion (the glue
   does the core and leaves an empty shell, fragile private internals, or an extreme dependency weight); harm elsewhere
   (security, architecture, a second tool, a blocked one); or excluded by license or rule. The ADR holds the evidence;
   the agent decides and records it, and asks only in expert mode (AUT-01). Existing custom code is examined again only
   when it must change anyway, causes problems, or a major upgrade is due.
6. **Integrate once:** one component or composable in the interface, one adapter behind a port in the backend, one
   wrapper of the tool runner for an external program; tokens, i18n texts, a workbench section for a visible part,
   tests.
7. **Record it:** an ADR in `docs/adr/` (purpose, why the package does not cover it, candidates and how they were
   weighed, license class, consequences for architectures, image size and maintenance) and a row in the purpose table
   of `docs/architecture.md`.

The agent chooses the tool; that is an expert question with a rule. In autonomous and guided mode the agent decides
packages, fixes, changes inside a package and custom code itself and records them (ADR, `records/decisions.md`, the
report); only in expert mode it asks, with purpose, tool, license class, weight and its recommendation (AUT-01). A
license question is W3 in every mode; a package that changes the plan or the image significantly is W5. In planning, every dependency is in the
plan's `dependencies` with purpose and license class (PRI-12). Details, how to check each point and the ADR:
[guide-choosing.md](references/guide-choosing.md).

## 4. Adding and removing a package

All in the dev container, started from the host (`scripts/dev …`):

```bash
scripts/dev uv add <name>==<version>             # runtime; --dev for a development tool
scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'
scripts/dev uv remove <name>                     # npm: npm uninstall <name>
```

- **Exact pins:** `==` in `pyproject.toml`, an exact version in `package.json`. uv resolves for x86-64 and ARM64 at
  once and builds nothing (`required-environments`, `no-build`): a missing wheel for one architecture or for the
  image's Python stops `uv add`. That is the signal for W5, not for building it yourself.
- **The waiting time:** only versions published at least 5 days ago (`exclude-newer = "5 days"`,
  `min-release-age=5`). A security fix never waits: it skips the wait for its one package with a one-time switch
  (CTR-05, §6).
- **The owner:** the package goes into the list of its owner in `config/build/blocks.toml`, `[core]` for the
  program's own: `requirements` for the runtime, `requirements_dev` for the dev stage, `npm` for the frontend. The
  Python lists are complete: every package the lock reaches from the pins, the transitive ones too
  (`tests/structure/test_repository.py`). A package only a block needs goes into that block's list, so that it leaves
  with the block.
- **deptry** (in `gates fast`): a package is declared where it is imported; one used without an import (a program
  started by name, a plugin loaded by name) goes into `per_rule_ignores` with its reason.
- **The license:** class checked before the package goes in; `scripts/licenses generate` writes
  `THIRD_PARTY_NOTICES.md` and the list of the page "About"; `scripts/licenses audit` must pass (§5).
- **The image:** a runtime package reaches it from `uv.lock`; an npm package only through the built files. The
  dev container gets a new package with the next `scripts/dev`, which rebuilds it.

Step by step, removing, the self-provided exception and what to run afterward:
[guide-packages.md](references/guide-packages.md).

## 5. Licenses

| Class | Examples | In the program (import, link, bundle) | As a separate program |
| --- | --- | --- | --- |
| Permissive | MIT, BSD, Apache-2.0, ISC, PSF | yes | yes |
| Font | OFL-1.1 | font files shipped unchanged with their text | yes |
| Weak copyleft | LGPL, MPL-2.0, EPL-2.0 | only unchanged and replaceable, after the user's decision (W3), an `[[approved_weak_copyleft]]` entry | yes |
| Strong copyleft | GPL | never | yes, with its source (LIC-03, LIC-04) |
| Network copyleft | AGPL | never | only after the user's explicit decision |
| Proprietary, unclear, none | – | only on the user's explicit wish; publishing advised against (PRI-08) | only on the user's explicit wish |

- **The program's license is the user's** (`license`): the agent recommends MIT and explains the others; the notice of
  the Aquarium template stays in `THIRD_PARTY_NOTICES.md` and the license collection (LIC-01).
- **Everything shipped is in the inventory:** Python and npm packages, the tools and files of `targets.toml`, the Debian
  runtime packages, what the runtime wheels and CPython compile in. `scripts/licenses generate` writes it,
  `scripts/licenses audit` (verify and full gates) checks it against `config/build/licenses.toml` and stops a release on
  a class that is not allowed or a decision that is missing (LIC-05); a component the user decided to keep against its
  license (`[[user_decision]]`) is a warning (PRI-08).
- **Metadata that lies or is missing** gets a `[[metadata_override]]` with the evidence where the license was found;
  a compiled wheel without an SBOM gets a `[[native_wheel]]` entry for exactly its version.

How to find a license, the entries and what the audit's messages mean: [guide-licenses.md](references/guide-licenses.md).

## 6. Updating

- **When:** a Dependabot pull request, an advisory of pip-audit or `npm audit`, the user's wish, a newer Python before a
  release (QUA-01), a standards update that asks for it. Never "everything to the newest" on the agent's own initiative.
- **How:** one package, or one group that belongs together (`@codemirror/*`, Vitest with its coverage), at a time:
  read its changelog and migration notes, update with the package manager (`uv lock --upgrade-package <name>`,
  `npm install --save-exact <name>@<version>`), fix what breaks without loosening a check, run the tests the package
  touches and `scripts/gates fast`, report old and new version and what changed.
- **A major version of a tool of the package** changes the rules of use the skills describe; it goes with the user's
  decision and a milestone of its own.
- **A security advisory:** a fixed version the lock can take is updated at once, of any severity, past the waiting
  time if needed; without one, the exception path of SEC-13 (`aquarium-security`).
- **Python, Node.js, the tools, the browser, the Debian snapshot:** the version in `config/build/targets.toml`, then
  `scripts/update_toolchain update`, which loads and checks the files and rewrites their entries and the license
  inventories (REL-02); new archived files are uploaded only with the user's permission (GIT-10).

The procedure with the checks before and after, TypeScript and Python updates, Dependabot and the report:
[guide-updates.md](references/guide-updates.md).

## 7. Commands

| Command | Does |
| --- | --- |
| `scripts/dev uv add <name>==<version>` (`--dev`), `scripts/dev uv remove <name>` | adds or removes a Python package, pinned, `uv.lock` follows |
| `scripts/dev uv lock --upgrade-package <name>` | moves one package to the newest version older than 5 days |
| `scripts/dev bash -c 'cd frontend && npm install --save-exact <name>@<version>'`, `npm uninstall <name>` | adds, updates or removes an npm package, `package-lock.json` follows |
| `… --exclude-newer-package <name>=false` (uv), `--min-release-age=0` (npm) | skips the waiting time once for one package, with the reason recorded |
| `scripts/dev uv tree --outdated --depth 1`, `scripts/dev bash -c 'cd frontend && npm outdated'` | lists newer versions (asks the registries) |
| `scripts/dev uv tree --invert --package <name>`, `scripts/dev bash -c 'cd frontend && npm ls <name>'` | who pulls a package in |
| `scripts/licenses generate`, `scripts/licenses audit` | writes the notices and the list of "About"; checks every license |
| `scripts/dev python3 scripts/python_audit.py`, `scripts/dev python3 scripts/vue.py audit` | pip-audit and the npm audit, as in `verify` and `full` |
| `scripts/update_toolchain update`, `scripts/update_toolchain release vX.Y.Z` | after a new version in `targets.toml`; the toolchain goes with the next release, attached only with permission |
| `scripts/prune --restore <block>` | brings a pruned building block back |
| `scripts/gates fast`, `scripts/gates verify` | deptry, the blocked tools and the block lists in `fast`; the audits in `verify` (and `full`) |

## 8. Rules of this area

| Rule | In one sentence |
| --- | --- |
| STK-01 | One tool per purpose and one way per need; new needs are built on the program's own mechanisms |
| STK-02 | The purpose table: purpose, tool, rule of use, not for, base or building block |
| STK-03 | Every tool is shipped, tested and shown in the workbench; blocks are pruned when unused and restored when needed |
| STK-04 | Native first, the DOM belongs to Vue, fixed places for state, reduced motion, TypeScript, the strict CSP |
| STK-05 | No alternative to a package tool, not even on request; the rule cannot be loosened |
| STK-06 | Extending beyond the package: base first, search, nothing twice, one wrapper, an ADR; the selection rules |
| STK-07 | The blocked tools in `config/build/blocked.toml`, checked by a structural test |
| STK-08 | Packages before custom code: made to fit even at effort, a tie goes to the package; custom code only under a proven limit (none exists, unsuitable, out of proportion by three criteria, harm elsewhere, excluded); a package is changed inside, if its license allows it, where a fix around it does not work, costs far more or is impossible; existing custom code left alone unless an occasion comes |
| LIC-01 | The program's license is the user's choice; the Aquarium notice stays visible |
| LIC-02 | The class matrix decides what may be imported, linked or called |
| LIC-03 | Calling a program is aggregation; its license does not reach the program's code |
| LIC-04 | Shipping a GPL program brings its text, notices and the exact source |
| LIC-05 | Generated notices, the inventory of everything shipped, the license audit, SBOMs |

All in [rules-stack.md](references/rules-stack.md) and [rules-licensing.md](references/rules-licensing.md). Close by:
PRI-07, PRI-08, PRI-12, PRI-15 (in `aquarium-main`); AUT-02 (W3, W5, in `aquarium-workflow`); BLK-02 to BLK-05 (in
`aquarium-architecture`); CTR-04, CTR-05 (in `aquarium-container`); REL-01 to REL-04, REL-12 (in `aquarium-release`);
QUA-01 (in `aquarium-code-quality`); SEC-02, SEC-13 (in `aquarium-security`); UI-20 (in `aquarium-backend`).

## 9. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `pip install x`, `poetry add x`, `uv pip install x` | `scripts/dev uv add x==<version>`; pip never |
| `uv add x` without a version, `npm install x` | an exact pin: `x==<version>`, `npm install --save-exact x@<version>` |
| editing `uv.lock` or `package-lock.json`, `sed` on the `[options]` of `uv.lock` | only the package managers write the lock files |
| a cooldown of 7 days, `--exclude-newer "7 days"` on the command line | 5 days, set once in `pyproject.toml` and `frontend/.npmrc`; nothing to add |
| an `exclude-newer-package` line in `pyproject.toml` for a security fix | the one-time switch on the command line; until the 5 days have passed, every later `uv lock` or `uv add` needs the same switch, because `uv.lock` remembers it |
| `npx npm-check-updates -u`, `uv lock --upgrade`, `npm update` | one package or one group at a time, with its notes read and its checks run |
| `npx <tool>` for a tool of the dev container | the tool directly (`/opt/tools/bin/biome`, `frontend/node_modules/.bin/vitest`); `npx` may fetch a stranger's package |
| "the user wants Tailwind, so Tailwind" | STK-05: Tabler's Sass with the tokens covers it; say so, and that another template may suit them better |
| a second chart, toast, date, HTTP or motion library because it is familiar | the package tool; a candidate that brings one along is dropped |
| a protocol library's own `requests` or `httpx` imported in an adapter | `RequestsAdapter`, `HttpxTransport` or `httpx2_transport` of `outgoing` (STK-06 item 3) |
| a GPL library imported "because it is only used internally" | never in the program; the program as a separate tool through the tool runner (LIC-03) |
| `license-checker`, `pip-licenses`, a hand-written notices file | `scripts/licenses generate` and `audit` |
| building a wheel from source because ARM64 or the image's Python has none | uv builds nothing; another package, the previous Python (W5), or a self-provided package with the user's approval (REL-03) |
| npm `overrides` to force a fixed version under a tool | an update of the tool, or the exception path of SEC-13 for a development-only package |
| `ignoreDeprecations`, `// @ts-ignore`, `any` or a weaker `tsconfig` to get through an update | fix the code; a check is never loosened for an update |
| TypeScript 7 installed plainly | vue-tsc and typescript-eslint load the TypeScript API, which 7.0 does not ship: TypeScript 7 only with the 6.0 API beside it ([guide-updates.md](references/guide-updates.md) §5) |
| bumping `@vueuse/core` or `@vueuse/integrations` to 15.x | stay on 14.x while `bootstrap-vue-next` pins VueUse 14; mixing 14 and 15 puts two copies of VueUse into the bundle |
| a blocked package "only as a dependency, so fine to import" | a dependency may bring it; the program never imports it (STK-07) |
| "it is only a few lines, I will write it myself" (a date parser, a retry loop, a CSV dialect, a slug function) | the package that does it, made to fit; custom code only under a proven limit (STK-08) |
| dropping a package because its interface is awkward or needs translating | a wrapper that translates; the detour beats the shortcut (STK-08) |

## 10. Never

- A second tool for a purpose of the package, also not on the user's request, also not through a dependency the
  program imports.
- A blocked tool; a tool chosen without weighing candidates; an addition without its wrapper, its ADR and its row in
  the purpose table.
- Custom code for a general task without a proven limit of STK-08 and its ADR; "fewer lines", "fewer dependencies" or
  "custom code would be just as good" as the reason.
- A change inside a package without the reasons and conditions of STK-08: edits in an installed package, a copy of its
  code in the program, a patch without its ADR.
- Replacing an Aquarium part (base, building block, Aquarium Core) with another package (STK-05).
- `pip`, a hand-edited lock file, a range instead of an exact pin, a package younger than 5 days without a recorded
  reason.
- A package without an owner in `config/build/blocks.toml`, without its license class, or with a class the matrix
  does not allow without the user's decision.
- A GPL or AGPL component imported or linked without the user's decision; an unclear or missing license treated as
  permissive.
- A component kept against its license without naming the duty, without offering the compliant way first, or without
  its `[[user_decision]]` entry (PRI-08); a refusal to go on when the user has decided.
- All packages updated at once; an update that loosens a check; a major version of a package tool without the user.
- An upload of toolchain files, a push or a release without the user's permission.

## 11. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-choosing.md](references/guide-choosing.md) | a need the program does not cover yet; the user asks for a named tool; weighing candidates; writing the wrapper, the ADR and the purpose table row |
| [references/guide-packages.md](references/guide-packages.md) | adding or removing a Python or npm package; the block lists; deptry; the self-provided exception |
| [references/guide-licenses.md](references/guide-licenses.md) | the program's license; finding and judging a component's license; `licenses.toml`; a failing license audit; a GPL tool |
| [references/guide-updates.md](references/guide-updates.md) | updating a package, TypeScript, Python, Node.js or the toolchain; a Dependabot pull request; an audit advisory |
| [references/rules-stack.md](references/rules-stack.md) | the binding rules of the package, the full purpose table and the blocked tools (STK) |
| [references/rules-licensing.md](references/rules-licensing.md) | the binding rules of licenses, the class matrix and the evidence (LIC) |
