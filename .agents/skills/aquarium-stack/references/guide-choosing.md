# Choosing and extending

How the agent meets a need the program does not cover yet: first with what is there, then with a tool chosen by the
selection rules, built in once and recorded. The binding rules are STK-01 to STK-07 in
[rules-stack.md](rules-stack.md) and PRI-07, PRI-12 in `aquarium-main`; this file is the way to follow them.

## 1. Name the need before the tool

Write the need as what the program must do, never as a tool: "read the EXIF date of a photo", "show a calendar month
with the schedules", "talk to a weather station by its protocol", "a short celebration when an import ends". A need named by a tool
("add moment.js") hides the question whether the program already has it (here: `Intl` and the native date input).

For each need, note the acceptance criterion it serves. A tool without a criterion it fulfills is not added (PRI-07).

## 2. The existing mechanism first

Before any tool, look for the mechanism that covers the need or can be extended (STK-01):

| Need | The mechanism |
| --- | --- |
| something recurring, at a time | a schedule of a job (DAT-16) |
| work that takes long or runs per item | a job with items (DAT-10, `aquarium-backend`) |
| tell the user or an outside service | `notify` (UI-16) |
| call another service, a webhook, a feed | `outgoing` (UI-20) |
| read or write files on `/data` or an external path | the file gateway, `FileArea` (ARC-14) |
| a copy of the backups somewhere else | the built-in backup, its archive copied through the file gateway |
| a file the browser sends or receives | `transfer` with `UploadZone`, `DownloadButton`, `ExportButton` (DAT-01) |
| keep something fast to read | Halo (DAT-18) |
| a setting, an event, a status line, a metric, an audit entry | extend the existing ones, never a parallel store |
| a figure over time | ECharts with vue-echarts |
| a list the user orders, a dashboard, panes | the blocks `sortable`, `dashboard`, `panes` (restore when pruned) |
| a password or token each user has at another service | the block `user-secrets` (restore when pruned); one all users share is a connection (UI-20) |
| an external program | the tool runner `platform/tools.py` with one wrapper (SEC-02); its files, also remote ones, through `ToolFiles` |

Grep before deciding: `git grep -n "<word of the need>" src/app frontend/src docs`. A mechanism found late means a
second way already written.

## 3. The purpose table, the pruned blocks and the blocked tools

- **Read STK-02** for the purpose. If a row covers it, its tool is used by its rule of use, and its "not for" column is
  binding: Fuse.js only for small lists already loaded, never for data search; a plain `<table>` only for display;
  motion-v only for motion on the spring.
- **A pruned block** (`config/build/blocks.toml` no longer has it, the plan's `building_blocks` did not keep it):
  `scripts/prune --restore <block>`, then the plan, the workbench section and the tests come back with it (BLK-05).
- **A blocked tool** (`config/build/blocked.toml`) is never chosen. The test `tests/structure/test_blocked_tools.py`
  checks imports in `src/`, `scripts/`, `tests/`, the npm packages, the interface's import paths and attributes; its
  message names the reason and the tool to use instead.

## 4. Searching and weighing (STK-06)

Search widely before writing code of one's own: the registries (PyPI, npm), the projects' repositories, the
documentation of the package tools (a part of Tabler, an option of BootstrapVueNext, a VueUse function, an ECharts
series type), and the standard library. Take at least two candidates into the weighing; one candidate is no choice.

| Point | How to check it |
| --- | --- |
| Native first | the browser's API (`Intl`, `<input type="date">`, `navigator.clipboard`, Web Audio), the standard library (`zipfile`, `csv`, `email`, `sqlite3`), or the base already does it |
| License | the package's metadata, then its license file (LIC-02, [guide-licenses.md](guide-licenses.md)); weak copyleft, AGPL and anything not open source only after the user's decision (W3) |
| Maintenance | releases in the last year, issues answered, more than one maintainer or a known organization; "no commit for two years" is a warning, not a verdict on its own |
| Platforms | a Python package: wheels for Linux x86-64 and ARM64 on the image's Python (look at the files of the release on PyPI); a compiled npm package: binaries for both architectures; an external program: a binary per architecture or a Debian package |
| CSP | no inline script or style, no `eval` or `new Function`, no `<style>` element written at run time; the workbench's browser test fails on every CSP violation in the console |
| Offline | it loads nothing from a CDN or another host: fonts, icons, maps, language files come from the image |
| Size | the whole dependency tree (`npm ls --all <name>`, `uv tree --package <name>`); in the interface a chunk of its own, loaded on use (`import()`) |
| Accessibility | keyboard use, names for controls, contrast within the tokens (UI-14) |
| Overlap | none with the package, also not through its dependencies: a candidate that brings its own HTTP client, chart, toast, date or motion library is dropped, or bound in so that it uses ours |
| Data | where it keeps anything follows DAT-01 and the data map; nothing in `localStorage` or IndexedDB that is program data |

**Packages before custom code** (STK-08). The best candidate is taken and made to fit: a wrapper, glue code, a
translation of names and values, configuration, also when that costs more code and time than writing the function would.
A finished package with a weakness is taken, and the weakness closed with code around it first: the program's own `Disk`
for diskcache, a lock around cachetools. Where that does not work, costs far more than a change inside, or is
impossible, the package itself is changed (STK-08): if its license allows it, with one patch file in
`config/build/patches/` built into a self-provided package (REL-03), an ADR, and a pull request upstream if the project
is maintained; never a copy of the package's code in the program. A detour that keeps a package beats a shortcut with
custom code, and a tie goes to the package.

**Custom code** only under a proven limit, each with its evidence in the ADR:

| Limit | Holds when | Not enough |
| --- | --- | --- |
| none exists | the wide search (registries, code hosts, distributions, authors' pages) finds nothing for the task | one search on PyPI or npm |
| unsuitable | every candidate misses the core of the task, and nothing around it can add the missing part | "its interface is awkward", "it does more than we need" |
| out of proportion | (1) the glue is larger or more complex than custom code with tests **and** already does the core, the package an empty shell; (2) it needs private internals that updates break, and no isolated patch is possible; (3) a tiny part would pull in a foreign heavyweight (another framework or runtime, a native build chain, hundreds of MB), or the dependencies break a rule | "the glue is longer than the function" while the package still does the core; "many dependencies"; "custom code would be just as good" |
| harm elsewhere | a security finding, a second tool for a purpose (STK-05), a blocked tool, the CSP, a data world, no wheel for an architecture, memory or start time beyond the limits | "one more dependency", "it is large" without a measured limit |
| excluded by license or rule | the class is not allowed or not chosen (LIC-02, PRI-08), or a rule excludes it | – |

The agent decides and records the limit in the ADR; only in expert mode it asks first, with both ways, their size, the
evidence and its recommendation (AUT-01).

**Overlap with a prescribed means** (PRI-07) needs the four-part justification: the requirement with its criterion
ID, why the prescribed means is not enough (backed by documentation, a measurement, a size estimate or a playground
experiment), the smallest tool that solves it, and the consequences. Not reasons: habit, popularity, model preference,
"best practice", assumed speed, a few lines less.

A trial before the choice belongs in the playground (PLN-20): license check first, then a trial installation outside
the lock files; what is chosen enters the program fully by [guide-packages.md](guide-packages.md).

## 5. Integration, the ADR and the row

**One wrapper knows the tool.**

| Kind | The wrapper |
| --- | --- |
| a Vue widget or browser library | one component or composable in `frontend/src/components/` or the module's folder; colors, sizes and motion from the tokens, texts from the i18n files, a workbench section and its test; loaded with `import()` when it is large |
| a Python library | one adapter behind a port of the module (ARC-06); the domain never imports it; errors mapped to the program's errors (ARC-09) |
| a library with its own HTTP client | its session or transport bound to `outgoing`: `RequestsAdapter` for a `requests.Session`, `HttpxTransport`/`AsyncHttpxTransport` for classic `httpx`, `httpx2_transport` for `httpx2`; only when none fits, one adapter that enforces the boundaries of UI-20 itself, and the ADR names what it cannot enforce |
| an external program | one wrapper of the tool runner, the binary with its SHA-256 in `targets.toml` (`aquarium-container` §4), called by absolute path |
| a part of Tabler | its line in `frontend/src/styles/_tabler.scss`, a component, a workbench section and a test (UI-06); no other library for a pattern Tabler has |

**The ADR** (`docs/adr/<NNNN>-<slug>.md` from the template `adr.md` in `aquarium-main/assets/templates/`), with:

1. The purpose and the acceptance criterion.
2. Why no package tool covers it, with the estimated effort when it is a question of effort.
3. The candidates and how each was weighed by the points of §4.
4. The license class (LIC-02).
5. The consequences: architectures, image size, maintenance, data.

**The row** in "Purpose table" of `docs/architecture.md`: purpose, tool, rule of use and "not for", the ADR. The next
agent reads the row and uses the tool the same way, or not at all where the row says "not for".

**The question to the user.** The tool is the agent's choice. In autonomous and guided mode it is logged and
reported, not asked; a license question is W3 and a package that changes the plan or the image significantly is W5 in
every mode. In expert mode the user gets one short decision: purpose, tool, license class, weight, the alternative of
custom code with its size and the limit of STK-08 it would need, and the recommendation (AUT-01). In planning it stands
in `dependencies`.

## 6. When the user names a tool

The user may ask for Tailwind, Celery, axios, Chart.js, a toast library, React components, Redis. For a purpose of the
package the answer is the same every time (STK-05), and it is not a refusal of the wish:

1. Name what the wish is for ("styling with utility classes", "background jobs", "charts").
2. Show the package tool that covers it, and how the wish is met with it: Tabler's Sass with the tokens and the
   utilities for spacing and grid; the job system with schedules; the generated client with Pinia Colada; ECharts.
3. Say openly that Aquarium gives one tool per purpose and cannot swap it, and that another template may suit the user
   better if the named tool is a must.
4. Never install it "just for this part", never behind a flag, never in a playground that is meant to stay.

A tool for a purpose the package does not cover is a normal addition by §4, also when the user named it: weigh it
against one or two other candidates and say why it was chosen or not.

## 7. Examples

| Need | Path |
| --- | --- |
| read EXIF data of photos | no package tool; candidates: a pure Python reader under a permissive license, or Debian's Exiv2 (GPL-2.0) as a separate program through the tool runner (LIC-03, LIC-04); `py3exiv2`, which links libexiv2 into the process, never |
| a calendar view of schedules | no package tool for a month grid; weigh calendar components first; custom code on Tabler's parts and the tokens only under a limit of STK-08 ("unsuitable" when no candidate can be made to fit the tokens and the CSP); ECharts' calendar for a heatmap of runs |
| a protocol library with its own `requests.Session` | the library behind an adapter; its session gets `RequestsAdapter`, so `outgoing` checks the host, times and secrets |
| a confetti moment when an import ends | no package tool; a small canvas library loaded with `import()` in one component, off with `prefers-reduced-motion` |
| PDF reports | no package tool; weigh a pure Python generator against an external program; the license decides as much as the output |
| a map | no package tool; tiles must come from the image or a service the user configures, never a CDN by default; the ADR names the data that leaves the program |
| a second toast for "important" messages | `notify()` with its levels; a toast library is blocked |
| periodic sync with a cloud folder | a schedule of a job that uses the file gateway; never a timer thread or a cron of its own |
