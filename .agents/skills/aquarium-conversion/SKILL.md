---
name: aquarium-conversion
description: "Converting or extending an existing program with Aquarium: the suitability check (CNV-11), the two ways (scripts/convert into the existing repository, or the program into the template), the inventory with its origin tool, AI-prototype pitfalls, secrets, licenses and screens; the deviation report mapping every function and rule area to Aquarium's means; characterisation tests and side-by-side screens before any change; the conversion's setup step and overlapping files; the existing history, licenses, tools and CI; migrating the users' data. Use when: the user brings an existing program, repository, AI prototype, downloaded program or program in another language, to convert, rebuild or extend; writing or checking records/conversion/; a converted module is rebuilt step by step; the old program's data moves into the new one. Not for: a new program from scratch (aquarium-planning); updating a project on an older Aquarium version (aquarium-release); the setup step of a new program (aquarium-setup)."
license: MIT
metadata:
  version: "1.0.0"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-conversion

How an existing program becomes an Aquarium program: check that it fits, choose the way, record what it is and does,
decide what stays and what is rebuilt, pin its behaviour down, then rebuild it step by step by every rule. Three things
matter most:

1. **Suitable first, then complete.** The first question is whether the program can be a Python program in a Linux
   container at all (CNV-11). If not, say so with the reasons and stop. If yes, the conversion follows every rule in
   full: no shortcut, no half conversion, no second mechanism beside what Aquarium ships.
2. **Nothing changes before it is recorded.** The inventory (CNV-02), the deviation report the user approves (CNV-03)
   and the characterisation tests (CNV-05) come before the first change of behaviour. The old program shows what it
   does, not what the user wants from it now: every function is confirmed, changed or dropped by the user.
3. **The users' data comes across safely.** Copied and verified first, migrated on a copy, checked against counts and
   the characterisation tests, the old deployment running until the user accepts the new one (CNV-10).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The planning phases and mandatory items are in `aquarium-planning`; the setup step in
`aquarium-setup`; building each module in the area skills.

## 1. When a task touches a conversion

| The situation | What to do | Section |
| --- | --- | --- |
| the user brings an existing program, to convert or to extend | the suitability check, then the two ways | §2, §3, [guide-assessment.md](references/guide-assessment.md) |
| the program fits; the way is chosen | read the program, write `records/conversion/inventory.md` | §4, [guide-assessment.md](references/guide-assessment.md) |
| way A: the work moves into the existing repository | `scripts/convert prepare --template-owned-only` from the fresh copy | §3, [guide-ways.md](references/guide-ways.md) |
| the inventory is complete | the deviation report with every function and rule area; the user approves it | §5, [guide-deviation.md](references/guide-deviation.md) |
| the plan of a conversion or an extension | the usual flow plus `conversion_path`, `migration` and the milestone cut | §6, [guide-deviation.md](references/guide-deviation.md) |
| before the first change of behaviour; the look of the old screens | characterisation tests, reference screenshots, `scripts/convert screens` | §7, [guide-characterisation.md](references/guide-characterisation.md) |
| M1-S1 of a conversion | the setup step with its differences, the overlapping files | §8, [guide-ways.md](references/guide-ways.md) |
| branches, a secret in the history, the license of existing code, the old linter or CI | CNV-07, CNV-08, CNV-09 | §9, [guide-ways.md](references/guide-ways.md), [guide-deviation.md](references/guide-deviation.md) |
| the old program holds the users' data | the migration path | §10, [guide-data-migration.md](references/guide-data-migration.md) |

## 2. The suitability check (CNV-11)

It is the first step, before the way and before any plan. The program fits when it can run as a Python program in a
Linux container: CPU only (CTR-09), as a non-root user on a read-only program file system (CTR-07, SEC-10), with a web
interface, CLI and HTTP API (UI-01), under licenses the class matrix allows (LIC-02). It does not fit when it is a
kernel driver, a desktop or mobile app bound to its hardware with no web model, a workload that needs a GPU, or closed
binaries that do not run in a Linux container. Then the agent names the concrete reasons and declines Aquarium as the
wrong template; nothing is converted.

The language of the old program is never a reason to decline: a program in another language is rebuilt in Python,
from its observable behaviour pinned down by characterisation tests. How far the rebuild goes follows from the stack
proximity in the inventory: modular Python is adapted into modules, other Python has its domain logic extracted and
rebuilt, another language is rebuilt in full; a Tabler interface moves faster onto the template's components, every
other interface is rebuilt with Vue, BootstrapVueNext and Tabler's Sass.

## 3. The two ways (CNV-01)

| Way | What happens | Recommend for |
| --- | --- | --- |
| A: Aquarium into the existing repository | the Aquarium files go into the repository with `scripts/convert prepare`; the program is rebuilt there; the history stays | a complete Python repository with Git and its history |
| B: the program into the template | a new project from the template (SET-02); the old program lies in `inbox/` as the read-only reference | everything else: another language, loose files, incomplete, without Git, downloaded, reverse engineered |

`conversion_path` is an expert question (PRI-09): the agent recommends by the material, the user decides. In both
ways the program follows every rule at the end; the way decides only where the history lives.

Way A in short: the conversation starts in a fresh copy of the template; once way A is chosen, the agent runs
`scripts/convert prepare --template-owned-only --from <fresh copy> --target <repo>` from the fresh copy (on GitHub on
a new branch, otherwise on the default branch, GIT-02), and every later session runs in the repository. The fresh copy
stays until the setup step, which runs the full `prepare` from it (CNV-06). Step by step, with the output of each
command: [guide-ways.md](references/guide-ways.md).

## 4. The inventory (CNV-02)

`records/conversion/inventory.md` from the template `conversion-inventory.md` (`aquarium-main/assets/templates/`; in
way A `prepare` creates it, in way B the agent copies it before planning). It holds:

1. **The verdict** `Verdict: Suitable for Aquarium` or `Verdict: Not suitable — <reasons>` with the five constraints
   (§2). This line stays in English in every working language: `scripts/convert check` reads it.
2. **Origin and proximity:** the origin tool only when the repository shows it (no percentages, no detector code), the
   languages and frameworks, the backend and frontend proximity, the rebuild spectrum.
3. **The seven pitfalls** of AI prototypes and old programs, each checked and every hit with its file and line:
   browser-exposed secrets, server keys in the client, mixed lock files, fixed ports and paths, unprotected endpoints,
   the browser talking to the database, CDN scripts and inline code.
4. Structure, entry points, commands, routes, jobs, and **a screenshot of every screen** in
   `records/conversion/screens/`.
5. Dependencies with versions and licenses; bundled or called programs.
6. Tests and whether they pass; configuration, data and where the users' data lives; secrets found (place and kind,
   never the value); how the program is run today; for way A the history, branches, remotes, tags, CI and settings.

The agent reads and runs the old program only in a container or in the playground (PLN-20), before plan approval with
the user's consent each time; installing follows the ladder of PRI-15. Sections 1 to 3 must be free of placeholders
before `scripts/convert check` passes. How to read a program of any size, the search commands for each pitfall,
secrets with gitleaks, and the screenshots: [guide-assessment.md](references/guide-assessment.md).

## 5. The deviation report (CNV-03)

`records/conversion/deviation-report.md` from `conversion-deviation-report.md`. Per rule area: **complies** (stays as
it is), **deviates** (rebuilt with the named Aquarium means, effort small, medium or large, rule IDs) or **not
applicable** (with the reason). Then:

- **Every existing function,** also undocumented behaviour, with its target module, use case, command or view, and
  the user's decision: keep or drop (a dropped one becomes a non-goal). A behaviour that looks like a bug is asked,
  never written down as a requirement.
- **Every pitfall** with its mandatory fix; none is carried over.
- **What Aquarium ships is used** (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit,
  logging, CLI, API, MCP, Vue and Tabler), adapted until it fits, never replaced or doubled (STK-01, STK-05). Only a
  function Aquarium does not cover becomes a new module (ARC-02 to ARC-05, ARC-13) or an extension (STK-06).
- **The look:** colours, fonts and spacing into `config/frontend/ui.json`, the screens rebuilt with the package; every
  visible change listed for the user's decision.
- A deviation the user wants to keep is a rule deviation under PRI-05 and PRI-06; a tool outside the package is never
  kept (STK-05).

The user approves the report: `Status: approved on YYYY-MM-DD by <name>` (the mandatory item `migration`, PLN-05),
in English in every working language, because `scripts/convert check` reads it.
Where each old thing goes in Aquarium, and how to write the report: [guide-deviation.md](references/guide-deviation.md).

## 6. Planning a conversion (CNV-04)

The flow of a new project (PLN-01) with the inventory in the discovery, `conversion_path` and `migration` among the
mandatory items, and every kept function in the requirements. The plan cuts the work into milestones: the setup step
(CNV-06), then the modules, each preserving behaviour (CNV-05), the closing milestone last (FIN-01).

- **Extending** an existing program converts it first; the extension follows in its own milestone. A program on the
  current Aquarium standard goes straight to the extension; one on an older Aquarium version updates first (REL-12).
- **Scope** (PLN-19): "single modules" converts module by module, each fully by the rules, while the old program keeps
  serving the rest; with a trial scope the data migration is planned but runs only with the first real version.

## 7. Characterisation tests (CNV-05)

Before the first change of behaviour, tests record what the old program does: typical and edge inputs with their
outputs, the files and database contents it writes, its messages and exit codes. They are recorded against the old
program (way A in place, way B against the reference in `inbox/`) and kept as fixtures in `tests/`, with synthetic or
anonymised data only. Every step keeps them green; a change of behaviour is a plan item with the user's approval, and
its test changes in the same step with the acceptance criterion ID.

The look: reference screenshots in the inventory, the rebuilt screens captured with Playwright, then
`scripts/convert screens --old records/conversion/screens --new <dir> --out records/conversion/comparison`; agent and
user compare them together. How to record, where the fixtures go, how the new program is checked against them, and the
order of a module's rebuild: [guide-characterisation.md](references/guide-characterisation.md).

## 8. The setup step of a conversion (CNV-06)

SET-01 with these differences:

- **Way A:** first the full `prepare` from the fresh copy (`--from <fresh copy> --target <repo>`, same version as
  `[standards]`), then `scripts/convert check --way a --plan records/plan.md` in the repository. Way B: `scripts/setup
  check` plus `scripts/convert check --way b --plan records/plan.md`.
- Pruning, template-only files, pointer files and deployment files touch only the added Aquarium files, never the
  program's own.
- **Files on both sides** (`README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, requirements, `Dockerfile`, CI,
  `AGENTS.md` and other agent files, `tests/`, a package named `app`) stay untouched by `prepare`, are listed, and are
  merged deliberately; each one is listed in the deviation report.
- The program name is a preference with the existing name as one option; renaming a default branch is offered, on
  GitHub only with permission (W4). The program's code moves into the Aquarium structure only in the following
  milestones.

## 9. History, licenses, tools

- **History (CNV-07):** way A keeps it and never rewrites it. A secret in the history: tell the user at once; it must
  be revoked at its source. A history never published that holds secrets, files over 100 MiB or anything the user does
  not want public is never published in full; the fresh start of FIN-10 is offered. Open branches: merge, keep or
  delete, with the user (W1). Way B leaves the old history where it is.
- **Licenses (CNV-08):** existing code keeps its license until its copyright holders change it; no copyright or
  license notice is ever removed; a copyleft program stays copyleft (an ADR); embedded copyleft code follows LIC-02;
  code without a license is not published (PRI-08).
- **Tools and CI (CNV-09):** a tool that overlaps a package tool is replaced by it; one without overlap that a
  requirement needs comes in by STK-06. Existing tests run until the characterisation and new tests cover their cases.

The details and the tables: [guide-ways.md](references/guide-ways.md), [guide-deviation.md](references/guide-deviation.md).

## 10. The users' data (CNV-10)

1. Copy the data and the old deployment's volumes first, and verify the copy.
2. Build and test the migration on a copy, never on the only one (DAT-12).
3. Move it into Aquarium's formats on `/config`, or leave it in place as working data (`/data` or an external database,
   DAT-01).
4. Verify against the characterisation tests and the counts or checksums of the old data.
5. The old deployment runs until the user accepts the new one; until then the way back is the old deployment with the
   copied data.

The path is written in `docs/installation.md` and approved with `migration`. The import command, the checks, and the
module-by-module case: [guide-data-migration.md](references/guide-data-migration.md).

## 11. Commands

| Command | Does |
| --- | --- |
| `scripts/convert prepare --template-owned-only --from <fresh copy> --target <repo>` | way A: skills, `AGENTS.md`, pointers, `records/`, `[standards]`, `records/conversion/` into the repository |
| `scripts/convert prepare --from <fresh copy> --target <repo> [--dry-run]` | way A setup step: the whole template tree without template-only files; lists the overlaps |
| `scripts/convert check --way a\|b [--plan records/plan.md]` | the start conditions: `[standards]`, checksums, no remote to the template, history (A), the inventory's verdict and placeholders, the report's approval, `conversion_path` and `migration` |
| `scripts/convert screens --old records/conversion/screens --new <dir> --out records/conversion/comparison` | old and new screens side by side, with `comparison.md` |
| `scripts/dev gitleaks dir --redact --no-banner inbox/<program>` | secrets in the files of the old program; `gitleaks git` for its history |
| `scripts/setup check` | way B: the start check of the template copy (SET-02) |

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| CNV-01 | Two ways; the agent recommends by the material, the user decides |
| CNV-02 | The inventory before anything changes, with the origin tool and the seven pitfalls |
| CNV-03 | The deviation report: what complies stays, what differs is rebuilt; every function mapped; the user approves |
| CNV-04 | A conversion is planned like a new project, plus `conversion_path` and `migration`; extending converts first |
| CNV-05 | Characterisation tests and reference screens before any change of behaviour |
| CNV-06 | The setup step of a conversion: `prepare`, `check`, only the added files pruned, overlaps merged by hand |
| CNV-07 | The history is kept and never rewritten; secrets in it are revoked at the source |
| CNV-08 | Existing code keeps its license until its copyright holders change it |
| CNV-09 | Overlapping tools and CI replaced by the package's; others only by STK-06 |
| CNV-10 | The users' data: copied, migrated on a copy, verified, the old deployment as the way back |
| CNV-11 | Suitability first; then a complete conversion without shortcuts |

All in [rules-conversion.md](references/rules-conversion.md). Close by: PLN-02, PLN-05, PLN-15, PLN-17, PLN-19,
PLN-20 (in `aquarium-planning`); SET-01 to SET-12 (in `aquarium-setup`); STK-01, STK-05, STK-06 (in `aquarium-stack`);
LIC-01 to LIC-03 (in `aquarium-stack`); GIT-02, AUT-08 (in `aquarium-workflow`); DAT-01, DAT-04, DAT-12 (in
`aquarium-data`); SEC-05, SEC-06 (in `aquarium-security`); FIN-10 (in `aquarium-closing`); REL-12 (in
`aquarium-release`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| "it is in Go, so Aquarium is the wrong template" | the language never declines; only the five constraints of CNV-11 do |
| "this part is too much work, keep the old code beside it" | the full rebuild; large work is cut by scope, never by lowering the rules |
| keeping Flask, FastAPI, Celery, Redis, React or Tailwind "because they work" | the package's tool for the purpose (STK-05); the old one is only the reference |
| reading the old code while rebuilding it | inventory and approved report first; the plan rests on them |
| the old program's behaviour as the specification | the user confirms, changes or drops each function; a likely bug is asked |
| "the old tests are enough" | characterisation tests of everything the program does, then the old tests retire step by step |
| comparing the look from memory at the end | reference screenshots first, `scripts/convert screens` after each rebuilt view |
| copying a value from `.env` into the inventory | place and kind of the secret only; the user revokes it |
| `git filter-repo` to clean a leaked secret out of the history | never rewritten (AUT-08); revoke the secret; a fresh start by FIN-10 when it is unpublished |
| "the new license for all the old code too" | only copyright holders relicense; notices stay |
| installing the old program's dependencies on the host to try it | a container or the playground, with the user's consent (PRI-15) |
| migrating the live data in place | a copy first, the migration on a copy, the old deployment kept |
| deleting the fresh copy right after the move to the repository | it is needed for the full `prepare` in the setup step |
| `cp -r` of the template into the repository | `scripts/convert prepare`: never overwrites, never through a link, the right version |

## 14. Never

- A conversion of a program that fails CNV-11, or a decline of one that passes.
- A change of behaviour before the inventory, the approved deviation report and the characterisation tests.
- A function dropped, a visible change made, or a rule deviation kept without the user's decision.
- A second mechanism beside one Aquarium ships, a tool outside the package kept, an old framework running beside the
  new code at the end.
- A secret value in `records/`, a test fixture or the chat; real user data in Git.
- A rewritten history, a removed copyright or license notice, a relicensing without the holders' consent.
- An existing file overwritten by the setup step; the program's code moved in the setup step.
- The users' data discarded, migrated without a verified copy, or the old deployment removed before the user accepts
  the new one.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-assessment.md](references/guide-assessment.md) | the suitability check; reading an existing program; writing the inventory; the pitfalls, secrets, licenses and screenshots |
| [references/guide-ways.md](references/guide-ways.md) | choosing and carrying out way A or B; the setup step and its overlapping files; branches, history and licenses |
| [references/guide-deviation.md](references/guide-deviation.md) | the deviation report; where each old part goes in Aquarium; old tools and CI; the plan and its milestones |
| [references/guide-characterisation.md](references/guide-characterisation.md) | recording the old behaviour; the fixtures and their tests; comparing the screens; rebuilding a module step by step |
| [references/guide-data-migration.md](references/guide-data-migration.md) | the old program holds the users' data: copying, the import, verifying, the way back |
| [references/rules-conversion.md](references/rules-conversion.md) | the binding rules of a conversion (CNV) |
| `aquarium-main/assets/templates/conversion-inventory.md`, `conversion-deviation-report.md` | the templates of the two records (`prepare` copies them in way A; in way B the agent does, `setup apply` adds a missing one) |
