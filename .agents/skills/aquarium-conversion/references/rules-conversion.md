# Conversion (CNV)

How an existing program or repository becomes an Aquarium project. Every conversion starts with a suitability check for
Python and Docker (CNV-11) and follows every fixed Aquarium rule without shortcuts or half implementations: what
already meets the rules stays as it is; everything that differs is adapted or completely rebuilt with Aquarium's means.
Load this file together with `aquarium-planning` as soon as the user brings an existing program, and together with
`aquarium-setup` for the setup step of a conversion.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CNV-01 Two ways to convert; the user decides

**Rule.** Once the program passes the suitability check (CNV-11), the agent offers both conversion ways and recommends
one by the source material (`conversion_path`, an expert question, PRI-09); the user decides.

| Way | What happens | Recommended for |
| --- | --- | --- |
| A: Aquarium into the existing repository | the Aquarium files are added to the existing repository with `scripts/convert prepare`, and the program is rebuilt there; the history stays | a full Python repository with Git: the program's complete source and its history |
| B: the program into the template | a new project starts from the template (SET-02); the existing program serves as the reference in `inbox/` and is rebuilt in it | everything else: another language, only local, in parts, incomplete, not a full repository, without Git, a downloaded program |

The conversation usually starts in a fresh copy of the template, because that is where the skill is. For way A the
agent then moves the work into the existing repository: in a repository on GitHub on a new branch, otherwise on its
default branch (GIT-02), it runs `scripts/convert prepare --template-owned-only --from <template> --target <repo>` from
the fresh copy to add the template-owned files of the template version in use (the skills, `AGENTS.md`, the pointer
files) and the planning records of the fresh copy (`records/`, without overwriting a file the repository has), record
`[standards]` in `config/build/targets.toml` and initialize `records/conversion/`, so that every later session there
follows the rules and knows the planning so far. The repository may lie outside the fresh copy; the folders are taken
as written from where the command runs. The planning so far is committed there once (`chore: add Aquarium planning
files`), the one commit before the setup step (GIT-12). The fresh copy stays until the setup step, because the
repository has no `scripts/` before it and the full `prepare` runs from the fresh copy (CNV-06); until then the update
check of the session start also runs there (`scripts/update_standards check` in the fresh copy, REL-13); after that, deleting it is the user's
decision (W1).

In both ways the program follows every Aquarium rule in full at the end (CNV-11). The way changes only where the
history lives. A program written in another language than Python — or rebuilt by reverse engineering — is always
converted by way B; its code and artifacts serve only as the reference.

**Why.** A repository with history is worth keeping: it explains why the code is as it is, and its remote, issues
and contributors stay connected. Material without such a history, or written in another language, gains nothing from
being kept in its old place and starts cleaner in the template.

**Rejected alternatives.** "Always into the template": the history of a real repository would be lost. "Always into
the existing repository": loose files, a downloaded program or a foreign-language repository have no Python history
worth keeping, and their structure would only get in the way. "Let the user choose without a recommendation": which way
fits follows from the material, so it is an expert question.

**Applies when.** The user brings an existing program or repository that passed CNV-11.

---

## CNV-02 Inventory before anything changes

**Rule.** Before planning the conversion, the agent records what exists in `records/conversion/inventory.md` (template:
`.agents/skills/aquarium-main/assets/templates/conversion-inventory.md`):

- **suitability verdict and stack proximity (CNV-11):** why the program fits a Python Docker container, how close its
  backend is (modular Python, non-modular Python, or another language/system requiring full reimplementation or reverse
  engineering) and how close its frontend is (Tabler, another web framework, or no web interface),
- **origin tool and AI-prototype pitfalls:** if the program was created with an AI app-builder or code generator
  (Lovable, Bolt, v0, Replit, Figma Make, or similar), record the origin tool by reading the repository — never invent
  percentages and never write detector code. In every conversion, check this fixed pitfall checklist and record every
  hit:
  1. secrets or private keys in browser-exposed environment variables (`VITE_*`, `NEXT_PUBLIC_*`, `REACT_APP_*`,
     `NUXT_PUBLIC_*`),
  2. service keys, admin tokens or database credentials in frontend code or client configuration (for example Supabase
     service keys, Firebase admin keys, direct third-party API keys),
  3. duplicate lockfiles or mixed package managers (`package-lock.json` beside `yarn.lock`/`pnpm-lock.yaml`/`bun.lockb`,
     or `requirements.txt` beside `poetry.lock`/`Pipfile.lock`),
  4. hardcoded ports, hostnames, absolute filesystem paths, or writes into the program code directory (CTR-07,
     CTR-13, SEC-03),
  5. unauthenticated endpoints, missing CSRF or origin checks, wildcard hosts (`ALLOWED_HOSTS = ["*"]`), disabled TLS
     verification (`verify=False`), or client-side-only access checks (SEC-01, SEC-08, SEC-09, UI-18),
  6. direct browser-to-database or browser-to-third-party calls, or business state kept in `localStorage`/IndexedDB
     instead of the backend API and gateways (STK-04, ARC-14, DAT-01),
  7. external CDN scripts, remote fonts, or inline `<script>`/`<style>` blocks that violate the offline-image and
     strict CSP rules (PRI-15, SEC-08, STK-04),
- structure, entry points, commands, user interfaces, with screenshots of every screen of an existing interface in
  `records/conversion/screens/` (the reference for the look, CNV-05),
- dependencies with versions and licenses, bundled or called external programs,
- tests and whether they pass,
- data formats, configuration, data persistence (where, schema, size), and where user data lives today,
- secrets found in code, configuration or history (handled by SEC-06 and CNV-07, never copied into the records),
- how the program is deployed and run today,
- for way A: the Git history, branches, remotes, tags, CI workflows and repository settings.

The agent reads and runs the existing program only in a container or in the playground (PLN-20; before plan approval
with the user's consent in each case). Whatever it needs to install for that follows PRI-15: the ladder, then the
user's consent. For way B the existing program is placed in `inbox/` (PLN-15) as the read-only reference.

**Why.** The inventory is the basis of the deviation report, the characterization tests and the data migration.
AI-generated prototypes routinely hide leaked frontend keys, mixed lockfiles, hardcoded addresses and missing server
authentication; catching them in the inventory ensures none of them survive into the Aquarium build.

**Rejected alternatives.** "Read the code while converting": the conversion plan would rest on guesses. "Install the
old program's dependencies on the host": PRI-15 applies to old programs as well. "Write an automatic origin detector or
confidence scores": reading the repository directly is simpler, honest and needs no heuristic code.

**Applies when.** Start of every conversion.

---

## CNV-03 Deviation report: what complies stays, what differs is rebuilt

**Rule.** From the inventory the agent writes a deviation report in `records/conversion/deviation-report.md` (template:
`.agents/skills/aquarium-main/assets/templates/conversion-deviation-report.md`). For each rule area (architecture,
the package and stack, formats, persistence, CLI, interfaces and look, access from outside with the API and MCP,
logging, security, container, documentation, tests, licensing) it states:

- **complies:** stays as it is, without rewriting it,
- **deviates:** rebuilt completely to the Aquarium standard (CNV-11), naming the Aquarium means used, an effort
  estimate (small, medium, large) and the rule IDs,
- **not applicable:** with the reason.

Every pitfall found in CNV-02 is listed with its mandatory remediation; none is ever carried over. Everything Aquarium
already provides (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit, logging, CLI/API/
MCP, Vue and Tabler) is used and adapted until it fits — never replaced or duplicated by a second path (STK-01, STK-05,
CNV-11). Only genuinely new domain functions that Aquarium does not cover are built as new Aquarium modules
(ARC-02–ARC-05, ARC-13) and extensions (STK-06).

The report lists every existing function, including undocumented behavior found in the inventory, and maps each one to
its target Aquarium module, use case and command. Each function is kept or dropped; dropping one is the user's decision
and becomes a non-goal. The user approves the report (`migration`, PLN-05). A deviation that the user explicitly wants
to keep is a rule deviation under PRI-05 and PRI-06, never a silent exception; a tool outside the package is never kept
(STK-05) but replaced by the package tool for its purpose.

The look of an existing interface is kept as closely as possible within the rules: colors, fonts and spacing go into
`config/frontend/ui.json`, and the screens are rebuilt with the package (Vue 3, BootstrapVueNext, Tabler Sass, Lucide;
UI-05, UI-06, UI-11), like a finished design in the design phase (PLN-16); where a rule stands in the way, the nearest
allowed solution is taken. Every visible change is listed in the report and is the user's decision. A program without a
web interface gets one (UI-01).

**Why.** "Rebuild everything blindly" wastes compliant code; "keep non-compliant parts to save time" leaves two stacks
and breaks Aquarium's guarantees. A per-rule report makes the exact rebuild scope transparent before the plan and locks
in every functional and visual decision.

**Rejected alternatives.** "Rewrite even compliant code from scratch": compliant domain code can be adapted directly.
"Accept the existing framework or shortcuts as a project deviation": violates CNV-11 and STK-05 and leaves permanent
architectural drift.

**Applies when.** Every conversion, before the plan.

---

## CNV-04 Planning a conversion

**Rule.** A conversion is planned like a new project (PLN-01): start round, suitability check (CNV-11), discovery,
targeted questions, completion gate, requirements summary, plan approval. In addition:

- discovery includes the inventory (CNV-02); the requirements summary contains every function the report keeps,
- the mandatory items include `conversion_path` and `migration` (PLN-05),
- **extending an existing program** always plans the conversion first and places the new extension in its own milestone
  afterward (PLN-17); a program already on the current Aquarium standard goes straight to the extension, while one on
  an older Aquarium version updates its standards first (REL-12),
- the scope (PLN-19) applies as usual; "single modules" converts the program module by module while keeping full rule
  compliance on every converted module, and the old program keeps serving the functions not converted yet; with a trial
  scope the data migration (CNV-10) is planned but runs only with the first real version,
- the plan cuts the conversion into milestones: setup step first (CNV-06), then the modules, each step preserving
  behavior (CNV-05), the closing milestone last (FIN-01).

**Why.** A conversion is a new Aquarium project with a known starting point. The same flow gives the same guarantees:
nothing starts with an open question, every module meets the rules, and "done" is proven.

**Rejected alternatives.** "A shortened flow because the program already exists": the old program answers how it
works, not what the user wants from it now. "Extend first, convert later": builds the extension twice on two stacks.

**Applies when.** Every conversion or extension of an existing program.

---

## CNV-05 Characterization tests before any change

**Rule.** Before the first change to the program's behavior, characterization tests record what it does today:
representative and edge-case inputs with their outputs, the files and database contents it writes, its messages and
exit codes. They run against the old program (way A in place, way B against the reference in `inbox/`, including for
foreign-language or reverse-engineered programs) and keep the results as fixtures in `tests/`, with test data only:
synthetic or anonymized copies, never real user data in Git.

For the look of an existing interface:

1. Capture reference screenshots of every existing screen in `records/conversion/screens/` during the inventory
   (CNV-02).
2. Transfer colors, fonts and spacing into `config/frontend/ui.json` (UI-11, PLN-16) and rebuild the views with the
   package's components.
3. Capture Playwright screenshots of the rebuilt screens and run
   `scripts/convert screens --old records/conversion/screens --new <rebuilt_dir> --out records/conversion/comparison`
   to place old and new side by side; agent and user compare them together, not pixel by pixel. Every difference forced
   by a rule is recorded in `records/conversion/deviation-report.md` (CNV-03).

During the conversion every step keeps the characterization tests green. A change of behavior is a plan item with the
user's approval; the test is then changed in the same step and names the acceptance criterion ID.

**Why.** A working program does many things nobody remembers to mention. Recording its behavior and look first turns
"preserve behavior and look" from a promise into a concrete, reviewable gate.

**Rejected alternatives.** "Use only the existing tests": they cover what their authors thought of, not everything the
program does. "Compare the UI from memory at the end": visual drift discovered late is expensive to fix.

**Applies when.** Every conversion, before the first behavior-relevant change.

---

## CNV-06 The setup step of a conversion

**Rule.** M1-S1 runs as in SET-01, with these differences:

- **Way A, first action:** from the fresh copy of the template, run `scripts/convert prepare --from <template>
  --target <repo>` to copy the complete template tree of the version named in `[standards]` into the repository,
  without the template-only files, without overwriting any existing file and never through a link; a source of
  another version than the one `[standards]` already names is refused. Then, in the repository, run
  `scripts/convert check --way a --plan records/plan.md` and proceed with the steps below.
- **Start check (SET-02):** way B as usual (`scripts/setup check` plus `scripts/convert check --way b --plan
  records/plan.md`). Way A has no template commit: `scripts/convert check --way a` confirms that `[standards]` in
  `config/build/targets.toml` names a template version, that the skill passes `SHA256SUMS`, that no remote points to
  the template repository, that the repository has a history, that the verdict of `records/conversion/inventory.md` is
  "Suitable for Aquarium" and its sections 1 to 3 hold no placeholder, and with `--plan` that the deviation report says
  `Status: approved on <date> by <name>` and `conversion_path` and `migration` are answered. That the existing
  remotes belong to the user, the agent asks.
- **Pruning, template-only files, pointer files, deployment files (SET-03 to SET-06):** they apply to the added
  Aquarium files only, never to the program's existing files. `scripts/setup apply` cannot tell the two apart: it
  writes `README.md` and `LICENSE` anew and removes the pointer files of AI tools that are not named, by their names.
  In way A the agent therefore compares with `git diff` before the commit, takes every file of the program it touched
  back from `git show HEAD:<file>`, and merges it by the next point (`LICENSE` by CNV-08).
- **Files that exist on both sides** (`README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, requirements files,
  `Dockerfile`, CI workflows, `AGENTS.md`, `CLAUDE.md` and other agent files, `tests/`, a package folder named `app`):
  `scripts/convert prepare` leaves them untouched and lists them; the agent merges them deliberately, keeping the
  program's content while moving it into the Aquarium structure, and lists each one in the deviation report.
- **Copyright (SET-09):** see CNV-08.
- **Program name (SET-10):** a preference; the existing name is one of the options, not marked.
- **Default branch (way A):** the rules' `main` means the default branch. Renaming an existing default branch is
  offered as a preference; on GitHub it needs permission (W4).

The program's own code moves into the Aquarium structure only in the following milestones, step by step (CNV-04).

**Why.** The setup step turns the template into the project. In way A the project already exists, so the step adds
Aquarium cleanly without overwriting existing work and must never touch the program's code before its behavior is
recorded.

**Rejected alternatives.** "Move the whole program into the new structure in the setup step": one huge commit that no
test can check. "Copy template files by hand": easy to miss `[standards]`, leak template-only files, or overwrite an
existing file. "Skip the setup step for conversions": the decoupling, the records and the green start are needed all
the same.

**Applies when.** M1-S1 of a conversion.

---

## CNV-07 Git history and the existing repository

**Rule.** For way A the existing history is kept and never rewritten (AUT-08). From the setup step on, the Git rules
apply by the project's variant: one commit per step and a version per milestone, with GitHub milestone branches and
merge commits (GIT-02, GIT-07). During the inventory the agent decides
with the user what happens to existing open branches: merge them before the conversion, keep them, or delete them
(W1).

If the history contains secrets, the agent tells the user at once: the secret must be revoked or changed at its
source, because it stays in the history. Where the repository is hosted today is a fact for `permissions`. If it was
already published, nothing is rewritten and the history stays as it is. If it was never published and contains
secrets, files above GitHub's limit of 100 MiB, or anything the user does not want published, a later publication of
the full history is ruled out; the agent offers the fresh start of FIN-10 for it.

For way B the old history, if any, stays where it is; the new project starts with the template commit.

**Why.** Rewriting history destroys what way A exists to keep and breaks every clone. Revoking a leaked secret is the
only fix that works, because the history keeps it.

**Rejected alternatives.** "Clean the history with a rewrite tool": force-pushing and rewriting history are on the
block list. "Start a fresh history in way A": that is way B.

**Applies when.** Every conversion.

---

## CNV-08 Licenses and copyright of existing code

**Rule.** Existing code keeps its license until its copyright holders change it:

| Existing code | What happens |
| --- | --- |
| written only by the user | the user may put it under the license chosen for the program (LIC-01); the user's copyright line covers the original years |
| with contributions from others | relicensing needs their consent; until then those parts keep their license |
| third-party code under a permissive license (MIT, BSD, Apache-2.0) | its copyright and license notices stay, in the code and in `THIRD_PARTY_NOTICES.md`; new code takes the program's license |
| the program itself is under a copyleft license (GPL, AGPL) and its copyright holders keep it | the program stays under that license, an ordinary choice of LIC-01, no deviation; `LICENSE` holds it with every existing copyright line and the owner's (SET-09) |
| third-party copyleft code embedded in the program (GPL, LGPL, MPL, AGPL) | the license class matrix applies (LIC-02): replace it, call it as a separate program (LIC-03), or the user decides (W3) |
| third-party code without a license, or with an unclear one | PRI-08: the agent advises against publishing; the user decides |

`LICENSE` holds the program's license with every existing copyright line and the owner's line (SET-09); the Aquarium
notice stays in `THIRD_PARTY_NOTICES.md` (LIC-01). The agent never removes a copyright or license notice.

**Why.** A conversion changes the structure, not the ownership. Removing notices or relicensing someone else's work
would expose the user legally.

**Rejected alternatives.** "Put everything under the license chosen for the new program": only copyright holders can
relicense. "Leave licensing to the end": the license decides what may be published, which shapes `permissions`.

**Applies when.** Every conversion; checked in the inventory, decided in planning.

---

## CNV-09 Existing tools, CI and configuration

**Rule.** For every existing tool, workflow and configuration (linters, formatters, test frameworks, build scripts,
Dockerfiles, CI workflows, deployment files) the agent applies PRI-07 and STK-01:

- **overlap** with a prescribed means: replaced completely by the Aquarium equivalent (for example the existing linter
  by ruff, the existing bundler or CSS framework by Vite and Tabler Sass, the existing CI by the Aquarium workflows),
- **no overlap** and needed by a requirement: kept or added cleanly under STK-06, recorded in the plan with purpose,
  license and ADR.

Existing tests are kept and run in the dev container until the characterization tests and the new tests cover their
cases; then they are converted or removed in the step that replaces them. Existing configuration values move into the
Aquarium formats (FMT) with a migration for the user's settings (CNV-10).

**Why.** Two linters or two CI systems mean two sets of rules on the same code. Tools that do something Aquarium does
not are welcome under STK-06, as in any project.

**Rejected alternatives.** "Keep all existing tools alongside Aquarium's": conflicting results and double maintenance.
"Remove all existing tools at once": tests that still cover behavior would be lost.

**Applies when.** Every conversion.

---

## CNV-10 Migration of user data

**Rule.** User data is never discarded. For data the old program created or uses, the plan contains a migration path:

1. Copy the existing data and the old deployment's volumes before anything else, and verify the copy.
2. Develop and test the migration on a copy, never on the only copy (DAT-12).
3. Migrate into the Aquarium formats and onto the `/config` volume, or keep it in place as working data outside the
   program (`/data` or an external database, DAT-01).
4. Verify the result against the characterization tests and counts or checksums of the old data.
5. The old deployment keeps running until the user accepts the new one; until then the way back is simply the old
   deployment with the copied data.

The migration path is documented in `docs/installation.md` (update from the old program) and is part of the approval
of `migration` (PLN-05).

**Why.** The users of a program care about their data more than about its structure. A migration that is tested on a
copy, verified and reversible is the only one they can trust.

**Rejected alternatives.** "Start the new program with empty data": the users lose what the old program held. "Migrate
in place on the live data": a single error destroys the only copy.

**Applies when.** Every conversion with existing user data.

---

## CNV-11 Suitability check first; full conversion without shortcuts

**Rule.** Before choosing way A or B (CNV-01) or writing a plan, the agent first assesses whether the existing program
is suitable as a Python Docker application under Aquarium's constraints:

- **Suitability gate:** Can the program realistically run as a Python application inside a Linux Docker container with
  CPU-only compute (CTR-09, no GPU), non-root execution and a read-only program filesystem (CTR-07, SEC-10), a web
  interface plus CLI and HTTP API (UI-01), and permissible licenses (LIC-02)?
  - If **no** (for example a kernel driver, a hardware-bound native desktop or mobile app with no viable container/web
    model, a GPU-mandatory workload, or closed proprietary binaries that cannot run in Linux Docker), the agent states
    the concrete reasons honestly and declines Aquarium as the wrong template.
  - If **yes** — whenever it is technically possible as a Python Docker app — the agent commits to a **complete,
    rule-compliant conversion** with no shortcuts:
    1. **Fixed rules are non-negotiable.** Aquarium's rules are never bypassed, weakened or postponed during a
       conversion to save time or effort. Half implementations, parallel legacy code paths and "too much work"
       shortcuts are forbidden (PRI-01, PRI-02, AUT-08). The agent always accepts the full rebuild scope the rules
       require.
    2. **Use everything Aquarium provides.** Never keep or introduce a second mechanism for anything Aquarium already
       ships (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit, logging, CLI/API/MCP,
       Vue and Tabler). Adapt existing features until they fit Aquarium's mechanisms (STK-01, STK-05). Only genuinely
       new functions that cannot be built with Aquarium's existing parts may be added, strictly as Aquarium modules
       (ARC-02–ARC-05, ARC-13) and extensions under STK-06.
    3. **Assess stack proximity and rebuild as far as needed.** In the inventory (CNV-02) and deviation report
       (CNV-03), the agent evaluates how close the existing codebase is to Aquarium and executes the full compliant
       path — ranging from light adaptation to a complete reimplementation:
       - **Backend:** modular Python → adapt directly into Aquarium business modules (`domain`, `application`,
         `adapters`); unstructured or differently architected Python → extract the domain logic and rebuild it cleanly
         inside Aquarium modules; another programming language or foreign system → rebuild completely in Python to
         Aquarium standards, including reverse engineering of observable behavior where the agent can do so safely,
         pinned down by characterization tests (CNV-05).
       - **Frontend:** already built with Tabler → faster transfer onto the template's Vue components and `ui.json`
         tokens; any other web or non-web UI → rebuild completely with Vue 3, BootstrapVueNext, Tabler Sass, `ui.json`
         tokens and Lucide (UI-05–UI-14), getting as close to the reference as possible without breaking any rule.

**Why.** Not every piece of software belongs in a Python Docker container, so checking suitability first protects the
user from a doomed port. Once a program qualifies, strict, full compliance is the only way a converted project keeps
Aquarium's security, maintainability, tests and standards updates — shortcuts during conversion turn into permanent
second architectures.

**Rejected alternatives.** "Allow partial conversions or keep old frameworks when a full rewrite is large": violates
STK-01 and STK-05 and leaves two conflicting stacks; large rewrites are sliced cleanly via scope options such as
`single-modules` (PLN-19), never by lowering rules. "Attempt to convert unsuitable workloads anyway": wastes time on
hardware- or GPU-bound programs that Aquarium explicitly excludes (CTR-09). "Forbid converting non-Python programs":
a working specification or legacy app in another language can be rebuilt cleanly in Python when its behavior is
captured by characterization tests.

**Applies when.** First step of every conversion or extension of an existing non-Aquarium program (PLN-17).
