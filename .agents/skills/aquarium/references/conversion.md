# Conversion (CNV)

How an existing program or repository becomes an Aquarium project. The principle: what already meets the rules stays
as it is; what is built differently is rebuilt to the standard. Load this file together with `planning.md` as soon as
the user brings an existing program, and together with `setup-milestone.md` for the setup step of a conversion.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## CNV-01 Two ways to convert; the user decides

**Rule.** The agent offers both ways and recommends one by the source material (`conversion_path`, an expert
question, PRI-09); the user decides.

| Way | What happens | Recommended for |
| --- | --- | --- |
| A: Aquarium into the existing repository | the Aquarium files are added to the existing repository, and the program is rebuilt there; the history stays | a full repository with Git: the program's complete source and its history |
| B: the program into the template | a new project starts from the template (SET-02); the existing program serves as the reference and is rebuilt in it | everything else: only local, in parts, incomplete, not a full repository, without Git, a downloaded program |

The conversation usually starts in a fresh copy of the template, because that is where the skill is. For way A the
agent then moves the work into the existing repository: on a new branch it adds the template-owned files of the
template version in use (the skill, `AGENTS.md`, the pointer files) and the planning records, so that every later
session there follows the rules. The fresh copy is no longer needed; deleting it is the user's decision (W1).

In both ways the program follows every Aquarium rule at the end. The way changes only where the history lives. A
program written in another language than Python is always converted by way B; its code serves only as the reference.

**Why.** A repository with history is worth keeping: it explains why the code is as it is, and its remote, issues
and contributors stay connected. Material without such a history gains nothing from being kept in its old place and
starts cleaner in the template.

**Rejected alternatives.** "Always into the template": the history of a real repository would be lost. "Always into
the existing repository": loose files or a downloaded program have no history worth keeping, and their structure
would only get in the way. "Let the user choose without a recommendation": which way fits follows from the material,
so it is an expert question.

**Applies when.** The user brings an existing program or repository.

---

## CNV-02 Inventory before anything changes

**Rule.** Before planning the conversion, the agent records what exists, in `records/conversion/inventory.md`:

- structure, entry points, commands, user interfaces, with screenshots of every screen of an existing interface in
  `records/conversion/screens/` (the reference for the look, CNV-05),
- dependencies with versions and licenses, bundled or called external programs,
- tests and whether they pass,
- data formats, configuration, data storage (where, schema, size), and where user data lives today,
- secrets found in code, configuration or history (handled by SEC-06 and CNV-07, never copied into the records),
- how the program is deployed and run today,
- for way A: the Git history, branches, remotes, tags, CI workflows and repository settings.

The agent reads and runs the existing program only in a container or in the playground (PLN-20; before plan approval
with the user's consent in each case). Whatever it needs to install for that follows PRI-15: the ladder, then the
user's consent. For way B the existing program is placed in
`inbox/` (PLN-15) as the read-only reference.

**Why.** The inventory is the basis of the deviation report, the characterisation tests and the data migration.
Anything not found now is lost or broken later.

**Rejected alternatives.** "Read the code while converting": the conversion plan would rest on guesses. "Install the
old program's dependencies on the host": PRI-15 applies to old programs as well.

**Applies when.** Start of every conversion.

---

## CNV-03 Deviation report: what complies stays, what differs is rebuilt

**Rule.** From the inventory the agent writes a deviation report in `records/conversion/deviation-report.md`. For each
rule area (architecture, formats, persistence, CLI, interfaces, logging, security, container, documentation, tests,
licensing) it states:

- **complies:** stays as it is, without rewriting it,
- **deviates:** rebuilt to the standard, with an effort estimate (small, medium, large) and the rule IDs,
- **not applicable:** with the reason.

The report lists every existing function, including undocumented behaviour found in the inventory. Each function is
kept or dropped; dropping one is the user's decision and becomes a non-goal. The user approves the report
(`migration`, PLN-05). A deviation that the user wants to keep is a rule deviation under PRI-05 and PRI-06, never a
silent exception; a tool outside the package is never kept (STK-05) but replaced by the package tool for its purpose.
The look of an existing interface is kept: colours, fonts and spacing go into `ui.json`, and the screens are rebuilt
with the package (UI-05, UI-06) as close to the original as possible, like a finished design in the design phase
(PLN-16); where a rule stands in the way, the nearest allowed solution. A visible change is listed in the report and is
the user's decision. A program without a web interface gets one (UI-01).

**Why.** "Rebuild everything" wastes working code; "keep everything" keeps the problems. A report per rule makes the
line between them visible and lets the user see the effort before the plan.

**Rejected alternatives.** "Rewrite the program from scratch to the standard": working, compliant code would be
rewritten for nothing, with new bugs. "Accept the existing structure as a project deviation": the project would follow
two sets of rules.

**Applies when.** Every conversion, before the plan.

---

## CNV-04 Planning a conversion

**Rule.** A conversion is planned like a new project (PLN-01): start round, discovery, targeted questions, completion
gate, requirements summary, plan approval. In addition:

- discovery includes the inventory (CNV-02); the requirements summary contains every function the report keeps,
- the mandatory items include `conversion_path` and `migration` (PLN-05),
- the scope (PLN-19) applies as usual; "single modules" converts the program module by module, and the old program
  keeps serving the functions not converted yet; with a trial scope the data migration (CNV-10) is planned but runs
  only with the first real version,
- the plan cuts the conversion into milestones: setup step first (CNV-06), then the modules, each step preserving
  behaviour (CNV-05), the closing milestone last (FIN-01).

**Why.** A conversion is a new Aquarium project with a known starting point. The same flow gives the same guarantees:
nothing starts with an open question, and "done" is proven.

**Rejected alternatives.** "A shortened flow because the program already exists": the old program answers how it
works, not what the user wants from it now.

**Applies when.** Every conversion.

---

## CNV-05 Characterisation tests before any change

**Rule.** Before the first change to the program's behaviour, characterisation tests record what it does today:
representative and edge-case inputs with their outputs, the files and database contents it writes, its messages and
exit codes. They run against the old program (way A in place, way B against the reference in `inbox/`) and keep the
results as fixtures in `tests/`, with test data only: synthetic or anonymised copies, never real user data in Git. For
the look, Playwright takes screenshots of the rebuilt screens and places them beside the reference screenshots
(CNV-02); agent and user compare them, not pixel by pixel.

During the conversion every step keeps these tests green. A change of behaviour is a plan item with the user's
approval; the test is then changed in the same step and names the acceptance criterion ID.

**Why.** A working program does many things nobody remembers to mention. Recording its behaviour first turns
"preserve behaviour" from a promise into a gate.

**Rejected alternatives.** "Use the existing tests": they cover what their authors thought of, not everything the
program does. "Compare by hand at the end": differences found late are expensive, and some are found by users.

**Applies when.** Every conversion, before the first behaviour-relevant change.

---

## CNV-06 The setup step of a conversion

**Rule.** M1-S1 runs as in SET-01, with these differences:

- **Way A, first action:** copy the complete template tree of the version named in `[standards]` into the repository,
  without the template-only files, without overwriting anything; then the steps below.
- **Start check (SET-02):** way B as usual. Way A has no template commit: the check confirms that `[standards]` in
  `config/build/targets.toml` names the template version, that no remote points to the template repository, and that
  the existing remotes belong to the user.
- **Pruning, template-only files, pointer files, deployment templates (SET-03 to SET-06):** they apply to the added
  Aquarium files only, never to the program's existing files.
- **Files that exist on both sides** (`README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, requirements files,
  `Dockerfile`, CI workflows, `AGENTS.md`, `CLAUDE.md` and other agent files, `tests/`, a package folder named `app`):
  merged; the program's content is kept and moved into the Aquarium structure; each one is
  listed in the deviation report.
- **Copyright (SET-09):** see CNV-08.
- **Program name (SET-10):** a preference; the existing name is one of the options, not marked.
- **Default branch (way A):** the rules' `main` means the default branch. Renaming an existing default branch is
  offered as a preference; on GitHub it needs permission (W4).

The program's own code moves into the Aquarium structure only in the following milestones, step by step (CNV-04).

**Why.** The setup step turns the template into the project. In way A the project already exists, so the step adds
Aquarium instead of removing template parts, and must never touch the program's code before its behaviour is
recorded.

**Rejected alternatives.** "Move the whole program into the new structure in the setup step": one huge commit that no
test can check. "Skip the setup step for conversions": the decoupling, the records and the green start are needed all
the same.

**Applies when.** M1-S1 of a conversion.

---

## CNV-07 Git history and the existing repository

**Rule.** For way A the existing history is kept and never rewritten (AUT-08). From the setup step on, the Git rules
apply: milestone branches, one commit per step, merges with `--no-ff` (GIT). During the inventory the agent decides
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
| written only by the user | the user may put it under MIT; the user's copyright line covers the original years |
| with contributions from others | relicensing needs their consent; until then those parts keep their license |
| third-party code under a permissive license (MIT, BSD, Apache-2.0) | its copyright and license notices stay, in the code and in `THIRD_PARTY_NOTICES.md`; new code is MIT |
| the program itself is under a copyleft license (GPL, AGPL) and its copyright holders keep it | the program stays under that license: a deviation from LIC-01, recorded as an ADR (PRI-05, PRI-06); `LICENSE` holds that license, the Aquarium MIT notice goes to `THIRD_PARTY_NOTICES.md` |
| third-party copyleft code embedded in the program (GPL, LGPL, MPL, AGPL) | the license class matrix applies (LIC-02): replace it, call it as a separate program (LIC-03), or the user decides (W3) |
| third-party code without a license, or with an unclear one | PRI-08: no publication |

Under MIT, `LICENSE` keeps the template line (LIC-01) and adds the user's line; the lines of earlier copyright holders
stay. The agent never removes a copyright or license notice.

**Why.** A conversion changes the structure, not the ownership. Removing notices or relicensing someone else's work
would expose the user legally.

**Rejected alternatives.** "Put everything under MIT, as in every Aquarium project": only copyright holders can
relicense. "Leave licensing to the end": the license decides what may be published, which shapes `permissions`.

**Applies when.** Every conversion; checked in the inventory, decided in planning.

---

## CNV-09 Existing tools, CI and configuration

**Rule.** For every existing tool, workflow and configuration (linters, formatters, test frameworks, build scripts,
Dockerfiles, CI workflows, deployment files) the agent applies PRI-07:

- **overlap** with a prescribed means: replaced by the Aquarium equivalent (for example the existing linter by ruff,
  the existing CI by the Aquarium workflows),
- **no overlap** and needed by a requirement: kept, recorded in the plan with purpose and license.

Existing tests are kept and run in the dev container until the characterisation tests and the new tests cover their
cases; then they are converted or removed in the step that replaces them. Existing configuration values move into the
Aquarium formats (FMT) with a migration for the user's settings (CNV-10).

**Why.** Two linters or two CI systems mean two sets of rules on the same code. Tools that do something Aquarium does
not are welcome, as in any project.

**Rejected alternatives.** "Keep all existing tools alongside Aquarium's": conflicting results and double maintenance.
"Remove all existing tools at once": tests that still cover behaviour would be lost.

**Applies when.** Every conversion.

---

## CNV-10 Migration of user data

**Rule.** User data is never discarded. For data the old program created or uses, the plan contains a migration path:

1. Copy the existing data and the old deployment's volumes before anything else, and verify the copy.
2. Develop and test the migration on a copy, never on the only copy (DAT-12).
3. Migrate into the Aquarium formats and onto the `/data` volume, or keep it in place as working data outside the
   program (`/storage` or an external database, DAT-01).
4. Verify the result against the characterisation tests and counts or checksums of the old data.
5. The old deployment keeps running until the user accepts the new one; until then the way back is simply the old
   deployment with the copied data.

The migration path is documented in `docs/installation.md` (update from the old program) and is part of the approval
of `migration` (PLN-05).

**Why.** The users of a program care about their data more than about its structure. A migration that is tested on a
copy, verified and reversible is the only one they can trust.

**Rejected alternatives.** "Start the new program with empty data": the users lose what the old program held. "Migrate
in place on the live data": a single error destroys the only copy.

**Applies when.** Every conversion with existing user data.
