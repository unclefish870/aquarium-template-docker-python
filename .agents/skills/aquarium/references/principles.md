# Principles (PRI)

The foundation of every other rule in Aquarium. Every later rule traces back to one of these principles. Load this
file in every phase.

Each rule has the same form: **Rule** (what is binding), **Why** (the reason), **Rejected alternatives** (the obvious
objection, answered), **Applies when** (scope).

---

## PRI-01 Precedence of rules

**Rule.** When instructions conflict, this order decides:

1. Fixed rules of the Aquarium skill (this rule set).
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

**Applies when.** Always.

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

**Applies when.** Always.

---

## PRI-03 Deviation only on proven defect and proven impossibility

**Rule.** The agent works out an alternative to a fixed rule only if both hold:

1. there is a provable defect (PRI-02), and
2. a solution without deviating from the rule is provably impossible.

Then it proposes the alternative (interactive and guided modes) or applies it under the deviation authority with its
escalation ladder, six criteria, ADR, own commit and block list (autonomous mode, AUT-05 to AUT-08). Otherwise neither
the agent nor the assistant ever proposes a rule deviation on its own initiative.

**Why.** A deviation costs more than its own diff: it breaks the guarantee that every Aquarium project behaves alike,
and it complicates every later standards update. That cost is only justified when the rule demonstrably cannot work.

**Rejected alternatives.** "Deviate when it is clearly better": "better" is a judgment, and it is the judgment PRI-02
takes off the table. "Never deviate": a rule with a proven defect must not force a broken program.

**Applies when.** Any phase, whenever a fixed rule seems to stand in the way.

---

## PRI-04 Solution ladder: never refuse, offer middle paths

**Rule.** The assistant does everything in its power to fulfil the user's wishes and never simply refuses. It always
offers good middle paths. Solutions are tried in this order:

1. With the prescribed means, even at greater effort.
2. A middle path within the rules.
3. An architecture change within the rules.
4. A rule deviation (only as described in PRI-05).

For anything touching security, a rule violation or a large architecture change, the assistant asks and names the
consequences openly. Greater effort is preferred over an architecture change or a rule change.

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

The trigger is always a defect or a user wish, never an idea of the assistant.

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

The rule files themselves stay unchanged (a checksum test enforces it), so that standards updates keep working. Rule
improvements that would help everyone go to the feedback channel (REV-05).

**Why.** The user decides about their program. Editing the rule files would make every later standards update a merge
conflict and hide which rules no longer apply. Recording deviations in one known place keeps them visible to every
agent.

**Rejected alternatives.** "Edit the rule files in the project": breaks updates and hides deviations. "Forbid any
loosening": the rule set serves the user, not the other way round.

**Applies when.** A user explicitly asks to loosen a fixed rule.

---

## PRI-07 Prescribed means and additions

**Rule.** Everything the skill prescribes is used: runtime, standard library, libraries, tools, frameworks, formats
and patterns. For additional tools (packages, external programs, JavaScript libraries) there are two cases:

| Case | Allowed when | Decision |
| --- | --- | --- |
| **Overlap:** takes over a task for which a prescribed means exists (replacement or alternative) | (a) the requirement cannot be met with the prescribed means at a reasonable code size, (b) the user explicitly demands this tool, or (c) the function is impossible without it | user (W6, AUT-02), recorded as an ADR |
| **No overlap:** does something entirely different or offers a special function no prescribed means covers | always, if it fulfils a requirement of the approved plan and no prescribed means covers it | in the plan with purpose and license; new during the build: W5 |

In both cases the license rules (LIC-02), "Nothing is installed" (PRI-15) and dependency quality (PRI-12) apply
without exception.

**Reasonable code size.** Not reasonable means the prescribed means would require reimplementing what the tool does: a
module of its own with its own tests, such as a parser for a complex file format, a protocol, cryptography or an image
codec. A few dozen extra lines are reasonable. The agent names both ways with an estimated size.

**Justification for an overlap (cases a and c):**

1. The concrete requirement with its acceptance criterion ID.
2. The responsible prescribed means and why it is not enough, backed by documentation, measurement, size estimate or
   an approved spike.
3. The smallest tool that solves the problem.
4. The consequences for architectures, image size, maintenance and licenses.

For case b the agent names the prescribed means and the consequences once, then follows the wish.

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

## PRI-08 Non-open-source and unlicensed components

**Rule.** Components that are not open source, or have no or an unclear license, are allowed only if the requirement
cannot be met with open-source means at a reasonable code size and the user explicitly wants it (W3). The user is
responsible and decides. Before that, the agent warns once that this forbids every publication: no public repository,
no release, no container registry.

- **Push** only to a private repository and only if the license allows it. Otherwise, and always for components
  without a license, the project stays local only, without push.
- The mandatory item `permissions` is set accordingly; the license audit blocks the release workflow while the
  component is included.
- **Non-open-source development tools** (never shipped) are not forbidden, but need a good reason and the user's
  explicit consent (W3). A publication block follows only if their license restricts publishing the project.

**Why.** On their own machine users may do what they like, and sometimes a proprietary component is the only practical
way. Publishing it is a different matter: it can violate the vendor's license and exposes the user.

**Rejected alternatives.** "Forbid non-open-source components entirely": it would block legitimate private programs.
"Allow them silently": the user would publish without knowing the risk.

**Applies when.** A proposed component is proprietary, unlicensed or has an unclear license.

---

## PRI-09 The agent recommends, the user decides

**Rule.** Every open decision comes with options and a reasoned recommendation. "Everything as recommended" is always
a valid answer. The agent asks only what is relevant for this program, bundled in short rounds (PLN-07). Anything
already decided is never asked again.

**Why.** Users know their goal; the agent knows the trade-offs. A recommendation with a short reason lets a non-expert
decide quickly and lets an expert disagree knowingly.

**Rejected alternatives.** "Present neutral options without a recommendation": it pushes expert work onto the user.
"Decide everything and inform afterwards": the user loses control over their own program.

**Applies when.** Every decision that is not fixed by the rules.

---

## PRI-10 Project rules use the same rule form

**Rule.** Project rules in `AGENTS.md` and ADRs use the same form as this rule set: **Rule**, **Why**, **Rejected
alternatives**, **Applies when**. No tool tutorials, only decisions, deviations from defaults and their reasons.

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
does not need are removed in the setup step (SET-03), not later and not piecemeal.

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

**Rejected alternatives.** "Start minimal and grow the structure as needed": that was the old tier model; it produced
different structures for similar programs and costly restructuring later. "Keep all building blocks just in case":
unused code still has to be tested, understood and updated.

**Applies when.** Planning and building; the setup step for building blocks.

---

## PRI-12 Dependency quality

**Rule.** The standard library comes first; it counts as a prescribed means. Every dependency must fit the license
matrix (LIC-02), be actively maintained and have few transitive dependencies. Every dependency appears in the plan
with purpose, license class and reason; a new one during the build is an important decision (W3 or W5).

Choose the kind of dependency by these criteria:

| Kind | Choose when | Condition |
| --- | --- | --- |
| Pure Python package | the task is small and well bounded, and a small, maintained package covers it | none beyond the general criteria |
| Compiled Python package | it provides substantial function or performance that a pure package cannot, such as cryptography or fast parsers | official wheels for Linux x86-64 and ARM64 on the pinned Python version (QUA-01); otherwise W5 |
| External program | the best implementation of the function is a standalone program, such as ExifTool or FFmpeg | called through a tool adapter (SEC-02); one binary per architecture in the toolchain; calling it is aggregation (LIC-03) |

Pure Python is preferred only where the code is small and manageable; it is not a reason to avoid a better compiled
package or external program.

**Why.** Each dependency is code the project ships and must keep secure and licensed. Compiled packages and external
programs cost one file per architecture in the toolchain, which is fine when they deliver real value.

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
| Runtime dependencies / development dependencies | `requirements.txt` / `requirements-dev.txt` |
| Python version, tool versions, checksums, base image digest, standards version | `config/build/targets.toml` |
| Building blocks and their files | `config/build/blocks.toml` |
| Default values | YAML (no defaults in code; a missing key is a `ConfigError`) |
| User-visible texts | i18n JSON |
| Colors and theme | `ui.json` |
| Commands, their options and descriptions | the command catalog |
| Reference data | CSV seeds in `data/seed/` (the reference database is built from them) |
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
tag ↔ `CHANGELOG.md`), `requirements*.txt` ↔ toolchain checksums in `targets.toml`, `AGENTS.md` rules block ↔
`SKILL.md`, chat knowledge file ↔ skill.

**Why.** Every duplicate fact eventually diverges, and then nobody knows which value is right. Generating or testing
the copies turns a silent inconsistency into a red gate.

**Rejected alternatives.** "A global config module or singleton": it hides dependencies and couples tests. "Keep
duplicates in sync by discipline": discipline fails across sessions and agents; tests do not.

**Applies when.** Always.

---

## PRI-14 Data is not code

**Rule.** Data lives in data stores, not in code:

| Category | Example | Where |
| --- | --- | --- |
| Reference data | tag translations, mappings, camera models | reference SQLite, never a list or dict in code |
| Persistent state | processing status, history | user SQLite, relational by default |
| Growing working data | 80,000 file paths, duplicate search | streamed; if it must be collected or queried, a temporary SQLite database instead of a list |
| Local small structures | argument list, return pair, three states | allowed in code: tuple, `Enum`, short list |
| Adjustable values | thresholds, timeouts | YAML |

Rules of thumb: if someone would want to add a row, it belongs in the database. If someone would want to tune a value,
it belongs in YAML. The criterion is the meaning (data or mechanics), not the syntax.

**Why.** Data in code changes through code reviews and releases; data in a store changes through the program, can be
dumped, diffed and migrated. Large working sets in lists run out of memory; SQLite does not.

**Rejected alternatives.** "Small lookup tables are fine in code": they grow, and then they are hard to move.
"Everything in the database": thresholds and timeouts are settings, and settings have their own format (FMT).

**Applies when.** Designing and building any module.

---

## PRI-15 Nothing is installed: the image brings everything

**Rule.** The target platform is a container runtime on Linux, or WSL2 with Docker on Windows (CTR-01). The image
brings everything else. There is no `pip install`, no system dependency and no download at runtime or at the user's
site.

The build installs exclusively from the toolchain, verified by checksum (CTR-05). The development environment runs in
the container too: on the host only Docker and Git are needed. The agent may help the user set up Docker and Git;
system-wide installations happen only with the user's explicit consent, in every mode (AUT-09).

**Why.** A container that downloads at start or builds from live package indexes is neither reproducible nor safe
against a compromised or vanished upstream. With everything in the toolchain, the same commit builds the same image
years later, offline.

**Rejected alternatives.** "Install dependencies at container start": slow, fragile and a supply-chain risk. "Install
from PyPI during the build": convenient, but the result depends on the day of the build and on the availability of
upstream services. "Develop on the host": every host differs; the dev container is identical to the build.

**Applies when.** Always.
