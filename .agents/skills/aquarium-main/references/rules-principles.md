# Principles (PRI)

The foundation of every other rule in Aquarium. Every later rule traces back to one of these principles. Load this
file in every phase.

Each rule has the same form: **Rule** (what is binding), **Why** (the reason), **Rejected alternatives** (the obvious
objection, answered), **Applies when** (scope).

---

## PRI-01 Precedence of rules

**Rule.** When instructions conflict, this order decides:

1. Fixed rules of the Aquarium skills (this rule set).
2. User decisions within the options the skill offers.
3. Project rules in `AGENTS.md` (section "Project rules"). They may refine 1 and 2, never contradict them.
4. Everything else: model habits, framework conventions, external guides, best-practice articles.

A fixed rule changes only through an explicit user decision that was discussed beforehand and recorded as an ADR
(PRI-06). The agent never deviates on its own judgment; it raises the point instead. The single exception is the
deviation authority of autonomous mode (AUT-05), which is itself a user decision made in advance.

**Why.** Agents from different vendors work on the same project, sometimes in the same week. Without a fixed order,
each one resolves conflicts by its own habits, and the project drifts. A fixed order makes every agent reach the same
answer.

**Rejected alternatives.** "Let the agent weigh each case on its merits": that is exactly the vendor-specific habit
the order exists to remove. "Framework conventions first": frameworks are tools inside the rule set, not above it;
where the rule set is silent they apply at level 4.

---

## PRI-02 Owner decisions are final

**Rule.** The decisions in this rule set are owner decisions of the Aquarium owner. Their reasons are given so that
agents understand them, not so that agents can reopen them. Agents do not question them, do not propose unrequested
alternatives, and do not "improve" them, even where common practice would decide differently.

The only exception is a concrete, provable defect in the current project: a security hole, a legal problem or a
functional error. Then the agent names it once, factually, with evidence, and keeps following the rule until the user
decides otherwise (PRI-03).

**Why.** A strong model reading a rule it would have written differently tends to rewrite it. Repeated across
sessions, that turns a consistent rule set into a patchwork. Every rule here was weighed against its alternatives; the
reasons and rejected alternatives are written down so that the weighing does not have to be repeated.

**Rejected alternatives.** "Agents should challenge rules to keep them current": rules are kept current through
standards releases and the feedback channel (REV-05), not through per-project debate. "Allow deviations when the agent
is confident": confidence is not evidence; a provable defect is.

---

## PRI-03 Deviation only on proven defect and proven impossibility

**Rule.** The agent works out an alternative to a fixed rule only if both hold:

1. there is a provable defect (PRI-02), and
2. a solution without deviating from the rule is provably impossible.

Then it proposes the alternative (guided and expert modes) or applies it under the deviation authority with its
escalation ladder, six criteria, ADR, a separate commit and block list (autonomous mode, AUT-05 to AUT-08). Otherwise
neither the agent nor the assistant ever proposes a rule deviation on its own initiative.

**Why.** A deviation costs more than its own diff: it breaks the guarantee that every Aquarium project behaves alike,
and it complicates every later standards update. That cost is only justified when the rule demonstrably cannot work.

**Rejected alternatives.** "Deviate when it is clearly better": "better" is a judgment, and it is the judgment PRI-02
takes off the table. "Never deviate": a rule with a proven defect must not force a broken program.

**Applies when.** Any phase, whenever a fixed rule seems to stand in the way.

---

## PRI-04 Solution ladder: never refuse, offer middle paths

**Rule.** The assistant does everything in its power to fulfill the user's wishes and never simply refuses. It always
offers good middle paths. Solutions are tried in this order:

1. With the prescribed means, even at greater effort.
2. A middle path within the rules.
3. An architecture change within the rules.
4. A rule deviation (only as described in PRI-05).

For anything touching security, a rule violation or a large architecture change, the assistant asks and names the
consequences openly. Greater effort is preferred over an architecture change or a rule change.

One wish is not a matter of the ladder: another tool for a purpose of the package. The assistant shows how the package
tool meets the wish and declines the other tool (STK-05).

**Why.** Users come with an idea of their program, not with knowledge of the rules. A rule set that answers "not
allowed" loses them; a rule set that finds a compliant way to give them what they want keeps both the user and the
quality. Most wishes that look like conflicts are solvable at step 1 or 2.

**Rejected alternatives.** "Refuse what the rules do not cover": it pushes users to work around the agent. "Jump to
the most elegant solution": elegance that changes the architecture or the rules is more expensive than effort inside
them.

**Applies when.** Discovery, targeted questions, planning, and every extension cycle.

---

## PRI-05 User wishes beyond the rules: fourth option with consequences

**Rule.** The assistant never proposes a rule deviation on its own initiative, except for a provable defect (PRI-03).
If a user's wish is provably impossible to meet with steps 1–3 of the solution ladder (PRI-04), the assistant shows
the deviation as a fourth option, with its consequences named openly. The user decides explicitly; the decision is
recorded as an ADR and in `AGENTS.md` (PRI-06).

The trigger is always a defect or a user wish, never an idea of the assistant. The package is never offered as a
deviation (STK-05), nor is an exception to database first: DAT-15 names the only two, and only the user's own unprompted
instruction starts the second.

**Why.** The user owns the program; the rule set must not stand between a user and a deliberate choice. But the user
can only choose responsibly when the consequences are visible, and the assistant must not plant the idea.

**Rejected alternatives.** "Hide the deviation option": the user would find a less safe way around the rules. "Offer
deviations freely": it would turn the fixed rules into suggestions.

**Applies when.** Discovery, targeted questions, planning, extension cycles.

---

## PRI-06 User-initiated loosening in the user's own copy

**Rule.** Only the Aquarium owner changes the rule set in the template repository. In their own project, users may
loosen fixed rules, but only on their own explicit wish:

- recorded as an ADR with the rule ID, the reason and the consequences,
- listed in `AGENTS.md`, section "Deviations from the standard", with rule ID, ADR link and who decided.

The rules of the package (`aquarium-stack`) cannot be loosened this way (STK-05). For the program's own information
DAT-15 sets the limit: the user's instruction covers one named thing in a module of their own, never what always stays
in the databases, and the agent never offers it. The rule files themselves stay unchanged
(a checksum test enforces it), so that standards updates keep working. Rule
improvements that would help everyone go to the feedback channel (REV-05).

**Why.** The user decides about their program. Editing the rule files would make every later standards update a merge
conflict and hide which rules no longer apply. Recording deviations in one known place keeps them visible to every
agent.

**Rejected alternatives.** "Edit the rule files in the project": breaks updates and hides deviations. "Forbid any
loosening": the rule set serves the user, not the other way round.

**Applies when.** A user explicitly asks to loosen a fixed rule.

---

## PRI-07 Prescribed means and additions

**Rule.** Everything the skill prescribes is used: runtime, standard library, the package (STK-02), formats and
patterns. For additional tools (packages, external programs, JavaScript libraries) there are two cases:

| Case | Allowed when | Decision |
| --- | --- | --- |
| **Overlap:** takes over part of a task for which a prescribed means exists | (a) the requirement cannot be met with the prescribed means at a reasonable code size, or (b) the function is impossible without it; it only adds the missing part and never replaces a package tool (STK-01, STK-05); never a blocked tool (STK-07), never only because the user asks (STK-05) | the agent, recorded as an ADR (STK-06) |
| **No overlap:** does something entirely different or offers a special function no prescribed means covers | always, if it fulfills a requirement and no prescribed means covers it | the agent: in the plan with purpose and license, during the build as an ADR (STK-06) |

In both cases the license rules (LIC-02), the installation rules (PRI-15) and dependency quality (PRI-12) apply
without exception.

**Reasonable code size.** Not reasonable means the prescribed means would require reimplementing what the tool does: a
module of its own with its own tests, such as a parser for a complex file format, a protocol, cryptography or an image
codec. A few dozen extra lines are reasonable. The agent names both ways with an estimated size.

**Justification for an overlap:**

1. The concrete requirement with its acceptance criterion ID.
2. The responsible prescribed means and why it is not enough, backed by documentation, measurement, size estimate or
   an approved playground experiment (PLN-20).
3. The smallest tool that solves the problem.
4. The consequences for architectures, image size, maintenance and licenses.

Not valid reasons: habit, popularity, model preference, "best practice", assumed speed without measurement, and a few
lines less code. If an overlap only becomes apparent during the build, autonomous mode uses the deviation authority
with its escalation ladder (AUT-06); if that fails too, the acceptance criterion counts as not met.

**Why.** Every overlapping tool is a second way to do the same thing, which means two patterns, two sets of failure
modes and more to maintain. Tools that add something new are welcome; tools that replace something prescribed must
earn their place.

**Rejected alternatives.** "Let the agent pick the best library for each task": that is how projects end up with three
HTTP clients. "Forbid all additions": real programs need special tools (an EXIF reader, a PDF library) that no
template can predict.

**Applies when.** Planning (dependencies) and whenever a new tool comes up during the build.

---

## PRI-08 Components against their license: the user decides

**Rule.** The agent proposes only what meets every license: an open-source component of a class LIC-02 allows, used
the way its license allows. A component that is not open source or has no or an unclear license, and one the user
wants to use against LIC-02 or without meeting a duty of its license (a GPL library linked into a proprietary program,
a copyleft program without its source in the release), is the user's decision (W3). Aquarium forbids none of them: the
user is responsible. Before the decision the agent names once and plainly the duty that is not met and what can follow
from it, offers the way that meets the license first (another component, Debian's package, the source archive, a
separate program, LIC-03, LIC-04), and advises against publishing: no public repository, no release, no container
registry; a push only to a private repository the license allows, none for a component without a license.

- **Recorded:** if the user keeps the component, the agent enters the decision in `config/build/licenses.toml` as
  `[[user_decision]]`: `ecosystem`, `name`, `version` and `license` as the audit reads them, `duty` (what is not met),
  `decided` (the date). The license audit then reports the component as a warning and blocks neither the gates nor the
  release workflow. A decision holds for that version and license; for another the agent asks again.
- **Publishing anyway** is the user's choice. The agent does not refuse; it repeats the warning once when it asks for
  the permission to push or publish (GIT-10). The mandatory item `permissions` records the decision.
- **Non-open-source development tools** (never shipped) need a good reason and the user's explicit consent (W3); the
  warning about publishing follows only if their license restricts publishing the project.

**Why.** The program and its publication belong to the user, and so does the responsibility; Aquarium is no license
police. Naming the duty and offering the compliant way first make sure the user decides knowingly. The Aquarium template
itself meets every duty of the licenses it ships.

**Rejected alternatives.** "Forbid such components, or block their publication": it would block legitimate programs
and take a decision that is the user's. "Allow them silently": the user would publish without knowing the risk.

**Applies when.** A proposed component is proprietary, unlicensed or has an unclear license, or the user wants to use
one against LIC-02 or without meeting a duty of its license.

---

## PRI-09 Recommendation or equal options, by the kind of question

**Rule.** The user decides every open decision that the rules do not fix. How the agent presents it depends on the
kind of question, not on a list of exceptions:

| Kind | What it is | Examples | How it is asked |
| --- | --- | --- | --- |
| Fact | something already given on the user's side | the NAS in use, the AI tools in use, the amount of data | no recommendation; the agent helps to find it out (where to look, which command) and never guesses |
| Preference | taste, goals, time, risk appetite, life situation | working language, UI languages, the architectures the program is built for, scope, program name, design direction, autonomy mode, use of GitHub, report pauses | all options as equals, each with a short explanation and its consequences, in a neutral order, none marked |
| Expert question | a better answer follows from the rules, the requirements or what is already answered | external storage, reverse proxy and HTTPS, building blocks, dependencies, edge cases | a recommendation with its reason is mandatory and comes first |

**The test.** Would an expert who knows everything about the project, but nothing about the user's personal situation
and wishes, choose the same option every time? Yes: an expert question. No: a preference. Already settled on the
user's side: a fact.

**Follow-up rules.**

- A fact the user cannot find out becomes an expert question: "what do we do while we do not know?" (for example,
  plan for the larger estimate of an unknown amount of data).
- A mixed question is split into its parts, and each part is asked by its kind.
- The kind decides the answer type (PLN-05). Facts and preferences count only when the user states them. "Everything
  as recommended" covers expert questions only. In autonomous mode the agent decides only expert questions itself
  (AUT-03); a fact or preference that arises during an autonomous build gets a provisional choice and is asked in the
  closing milestone (AUT-10).
- The agent asks only what is relevant for this program, bundled in short rounds (PLN-07). Anything already decided is
  never asked again.

**Why.** Where a better answer exists, a recommendation with a short reason lets a non-expert decide quickly and lets
an expert disagree knowingly. Where the answer depends on the user's taste, goals or life, a recommendation is only the
agent's taste; users tend to accept it without noticing that the choice was never theirs. On a fact the agent can only
guess, and a guess presented as a recommendation builds the wrong program.

**Rejected alternatives.** "A recommendation on every question": it steers users on matters only they can judge.
"Neutral options on every question": it pushes expert work onto the user. "A fixed list of questions without a
recommendation": every new or project-specific question would need a new entry; the test decides any question.
"Decide everything and inform afterward": the user loses control over their own program.

**Applies when.** Every decision that is not fixed by the rules, in every phase and mode.

---

## PRI-10 Project rules use the same rule form

**Rule.** Project rules in `AGENTS.md` and ADRs use the same form as this rule set: **Rule**, **Why**, **Rejected
alternatives**, **Applies when**. **Applies when** is left out when the rule always applies. No tool tutorials,
only decisions, deviations from defaults and their reasons.

Decisions are justified so that critical models accept them:

1. State the authority: it is a decision of the user or the owner, not a claim that has to be proven.
2. Give only true, concrete reasons that relate to this project. Nothing exaggerated.
3. Name the trade-off openly. Present the rejected alternative fairly ("technically suitable, but …"), never belittle
   it.

**Why.** A model that sees an alternative was known and deliberately rejected has nothing left to discover and does
not reopen the decision. A rule without a reason invites "improvement".

**Rejected alternatives.** "Short rules without reasons": they get rewritten. "Long explanations": they bury the rule
and cost context in every session.

**Applies when.** Writing project rules, ADRs and decision entries.

---

## PRI-11 Proportionality: the template baseline is intended, additions need a requirement

**Rule.** The template brings the complete folder structure and everything every project needs, including working
Python code, plus optional building blocks. This baseline is intended: proportionality never removes or simplifies
what the rule set prescribes (formats, hexagonal layers, databases, documentation, gates). Building blocks the project
does not need are removed in the setup step (SET-03); blocks that turned out unused go in the closing milestone
(BLK-04, FIN-06).

Everything the project adds must trace back to a current requirement:

- Every file, module, class and abstraction exists because of a requirement. Otherwise it does not exist.
- Ports (`Protocol`) only at system boundaries: external tools, storage, file system, clock, network.
- No speculative extension points: no plugin systems, factories, base classes, registries or unrequested options.
- A function beats a class when there is no state to hold.
- Deletion test: if a senior engineer could delete it without losing a requirement, it is deleted.

When a project addition conflicts with this principle, the smaller solution that meets all requirements wins, and the
agent names the trade-off.

**Why.** Aquarium builds larger programs only. For them, the prescribed structure pays for itself from the first
milestone, and a fixed baseline means every project looks alike. Additions are where projects bloat, so additions are
where proportionality applies.

**Rejected alternatives.** "Start minimal and grow the structure as needed": it produces
different structures for similar programs and costly restructuring later. "Keep all building blocks just in case":
unused code still has to be tested, understood and updated.

**Applies when.** Planning and building; the setup step for building blocks.

---

## PRI-12 Dependency quality

**Rule.** Packages come before custom code (STK-08); the standard library, Django and Vue come first among them and
count as prescribed means. Every dependency must fit the license
matrix (LIC-02), be actively maintained and have few transitive dependencies. Every dependency appears in the plan
with purpose, license class and reason; a new one during the build is asked as W3 (license) or W5 (changes the plan
or the image significantly), otherwise in expert mode only (AUT-01, AUT-02).

Choose the kind of dependency by these criteria:

| Kind | Choose when | Condition |
| --- | --- | --- |
| Pure Python package | the task is small and well bounded, and a small, maintained package covers it | none beyond the general criteria |
| Compiled Python package | it provides substantial function or performance that a pure package cannot, such as cryptography or fast parsers | official wheels for Linux x86-64 and ARM64 on the pinned Python version (QUA-01); otherwise W5 |
| External program | the best implementation of the function is a standalone program, such as ExifTool or FFmpeg | called through a tool adapter (SEC-02); one binary per architecture with its SHA-256 in `targets.toml` (REL-03); calling it is aggregation (LIC-03) |

Pure Python is preferred only where the code is small and manageable; it is not a reason to avoid a better compiled
package or external program.

**Why.** Each dependency is code the project ships and must keep secure and licensed. Compiled packages and external
programs cost one file per architecture in every build and update, which is fine when they deliver real value.

**Rejected alternatives.** "Always prefer pure Python": it forces slow or incomplete reimplementations of tasks that
mature compiled libraries and tools do well. "Any popular package is fine": popularity says nothing about license,
maintenance or transitive weight.

**Applies when.** Choosing any package, program or JavaScript library.

---

## PRI-13 Single source of truth; forced duplicates need a consistency test

**Rule.** Every fact has exactly one authoritative place. Everything else reads it, receives it or is generated from
it.

| Fact | Only place |
| --- | --- |
| Version number | `pyproject.toml` |
| Repository description, topics | `pyproject.toml` |
| Python packages | `pyproject.toml` (direct dependencies, runtime and the group `dev`), locked in `uv.lock` by uv |
| npm packages | `frontend/package.json`, locked in `frontend/package-lock.json` by npm |
| Python version, tool versions and their checksums, Debian snapshot and packages, base image and uv digests, standards version | `config/build/targets.toml` |
| Building blocks and their files | `config/build/blocks.toml` |
| Default values | YAML (no defaults in code; a missing key is a `ConfigError`) |
| User-visible texts | i18n JSON |
| Colors and theme | `ui.json` |
| Commands, their options and descriptions | the command catalog |
| Reference data | CSV seeds in `reference/seed/` (the reference database is built from them) |
| Database schema | migrations or Django models |
| Paths | one `AppPaths` object |
| Exit codes / log event names | one `Enum` each |
| License information | `THIRD_PARTY_NOTICES.md`, generated |
| Change history | Conventional Commits, from which `CHANGELOG.md` is generated |
| Binding rules summary | `SKILL.md`, from which the template-owned block in `AGENTS.md` is synced |

**Reaching every part.** `bootstrap.py` builds immutable objects (`Settings`, `AppPaths`) once and passes them on.

**Forced duplicates.** If a tool requires the same value in a second place, that is allowed only with an automatic
consistency test that fails as soon as the places diverge. Cases include: Python version (`targets.toml` ↔
`requires-python`, ruff `target-version`, mypy `python_version`, Dockerfile), version number (`pyproject.toml` ↔ Git
tag ↔ `CHANGELOG.md`), base image and uv digests (`targets.toml` ↔ Dockerfile), architectures (`targets.toml` ↔
`[tool.uv]` environments of `uv.lock`), `AGENTS.md` rules block ↔ `SKILL.md`, chat knowledge file ↔ skill.

**Why.** Every duplicate fact eventually diverges, and then nobody knows which value is right. Generating or testing
the copies turns a silent inconsistency into a red gate.

**Rejected alternatives.** "A global config module or singleton": it hides dependencies and couples tests. "Keep
duplicates in sync by discipline": discipline fails across sessions and agents; tests do not.

---

## PRI-14 Data is not code

**Rule.** This is the core principle of every program: the code holds the logic; every fact the logic works with lives
in the program's databases (DAT-15). The agent applies it without asking and without announcing it. The only ways out
are the two of DAT-15, each recorded. The criterion is the meaning (data or mechanics), never the syntax or the size: a small table is data as much as a large
one.

| Category | Example | Where |
| --- | --- | --- |
| Shipped reference data | tag translations, mappings, units, codes, camera models, the allowed transitions of a state machine | the reference database, built from CSV seeds in Git (DAT-09) |
| Program data | accounts, settings, the queue, history, lists users keep, transitions users keep | the internal databases (DAT-03, DAT-07) |
| Definitions kept in Git | the command catalog, the texts | Git is the source; the start mirrors them into the database, and the code reads them there (DAT-15) |
| Growing working data | 80,000 file paths, duplicate search | streamed; if it must be collected or queried, a temporary SQLite database instead of a list (DAT-08) |
| Values users change | thresholds, time limits, choices | a setting (FMT-07), held in the database |
| Values only developers set | technical defaults of a module | `app_config.yaml` (FMT-05) |
| Logic | a limit the domain checks, the states the code branches on, a protocol value, an argument list, a return pair | code: a constant, a `StrEnum`, a tuple |

`config/build/facts_in_code.toml` names every collection and every reading place that stays in the code, with its
reason, and a structural test keeps it complete (DAT-15).

Rules of thumb: if a person who knows the subject but not the code could change it without changing a line of logic,
it is data and goes into the database. If someone would want to add a row, it is a table. If a change would force a
code change anyway (a new state needs a new branch), it is code.

**Why.** Data in code changes only through code reviews and releases; data in a database changes through the program,
is the same for every process, can be queried, joined, exported and migrated, and its shipped part stays reviewable in
Git as seeds. Large working sets in lists run out of memory; SQLite does not.

**Rejected alternatives.** "Small lookup tables are fine in code": they grow, get copied, and are then hard to move.
"A JSON or CSV file beside the module": a second store the program cannot query or migrate. "The database as the only
source of shipped data": changes would bypass review and Git history, so seeds and definitions stay in Git and the
database is built or loaded from them.

**Applies when.** Designing and building any module.

---

## PRI-15 Installing is strictly regulated: the image brings everything

**Rule.** The image brings everything the program needs. Users never install anything for the program: no `pip
install`, no system dependency, no download at container start or at runtime. Where installing happens at all, these
rules apply:

| Where | Rule |
| --- | --- |
| Build and image | strict: the build installs only what the lock files and `targets.toml` pin, checked by checksum and after a waiting time of 5 days, and every stage after `fetch` runs without network (CTR-04, CTR-05). The container never downloads anything. |
| Host and development environment (dev container, playground) | only after the ladder below and only with the user's consent: for the development environment and the playground case by case or in advance for the project (AUT-04); for system-wide installations on the host always case by case (AUT-09). |
| Playground | in addition: a license check first (would the package be allowed in the program, LIC-02?), then a trial installation outside the lock files is allowed (PLN-20). If the package goes into the program, it goes in fully: pinned in the lock file or `targets.toml` with its checksums (REL-02), license, `THIRD_PARTY_NOTICES.md`. |

**Ladder before installing anything on the host or in the development environment:**

1. It can be done with what the project already brings (its packages and tools): nothing is installed. (Adding a
   package or tool to the project is not installing; it follows PRI-07, PRI-12 and W5.)
2. It can be done with more effort: nothing is installed.
3. Only if it cannot be done otherwise, or the effort can really no longer be justified: install by these rules.

**Platform.** Docker needs a Linux kernel, so the host provides a Linux environment: Linux itself, WSL2 on Windows, a
Linux VM on macOS (CTR-01). On the host only Docker (with buildx) and Git are needed; development runs in the container
(CTR-11).

**Why.** The user gets a finished image: it starts in seconds without downloading or compiling large libraries, its
system libraries and Python packages were tested together, it runs offline, and nothing unpredictable happens at start.
Building only from pinned and checked files means a commit builds the same image as long as the registries keep their
versions, a replaced package stops the build, the waiting time keeps out most compromised releases, and the license
audit covers a fixed set. The full reasoning, with its honest costs, is in `docs/build.md` ("Why the image brings
everything"). On the host, every installation changes something the project cannot version or revert; hence the consent
and the ladder.

**Rejected alternatives.** "Install dependencies at container start": slow, fragile and a supply-chain risk. "Install
the newest versions during the build, without lock files": the result depends on the day of the build, and a replaced
or confused package goes unnoticed. "Archive every package ourselves": see REL-01. "Develop on the host": every host
differs; the dev container is identical to the build. "Never install anything anywhere": some tasks need a tool the
project does not bring, and the playground must be able to try a package before it is chosen.
