# Autonomy (AUT)

How much the agent decides on its own during the build phase, and the strict limits of autonomous mode. Load this file
when writing the plan (mode and working agreement) and throughout the build phase.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## AUT-01 Three autonomy modes for the build phase

**Rule.** The user chooses one mode for the build phase (`autonomy_level`, PLN-05). Planning always runs the same way,
whatever the mode (PLN-01).

| Mode | The agent decides itself (by the skills, recorded) | The agent asks |
| --- | --- | --- |
| Autonomous | everything within the approved plan, with the deviation authority under fixed criteria (AUT-05) | nothing during the build; what cannot wait for an answer gets a provisional choice and is asked in the closing milestone (AUT-10) |
| Guided (half autonomous) | everything technical: which package, a fix, a change inside a package, custom code, the structure of the code, by the rules and with an ADR (STK-08) | facts and preferences (PRI-09); questions of content and structure where several ways lead to the goal ("this way or that?", "from this source or that one?", which flow, what comes when); the important decisions W1–W7 as AUT-02 defines them; and whenever it is in real doubt. It reports more often: a short report after every step, without stopping. |
| Expert | only what the rules fix unambiguously | in addition to guided: the technical questions, such as a package or custom code, a change inside a package, the choice of a library, the cut of the modules and the shape of an interface; coarser than a code review, bundled in rounds of at most three (PLN-07), each with a clear recommendation based on the skills |

**Explaining the choice.** `autonomy_level` is a preference (PRI-09): the agent presents the three modes as equals and
marks none. For each it says, in the user's working language and without jargon, what the mode means for the user:

| Mode | The user's own part | Duration | Stops and questions |
| --- | --- | --- | --- |
| Autonomous | approve the plan, then answer the collected questions at the end | the shortest | the agent does not stop during the build; the user sees the result at the end |
| Guided | answer questions of content and direction, read the short reports | somewhat longer: the build waits at each question | stops only at real forks of content or structure, at important decisions and in doubt |
| Expert | follow the build closely and decide technical questions too | clearly the longest: many more stops | stops often and asks a lot, also about packages, code and structure |

The agent adds that the mode can be changed at any time with one sentence, and that the rules and the quality are the
same in every mode: only who decides and how often the agent stops differ.

**Why.** Users differ in how much they want to be involved and how much time they can give. Most want their program
and to be asked about what only they can judge, not about every package; some want to follow every technical choice.
Fixing the mode in the plan, and explaining its cost in time and attention before the choice, makes the agent's
behavior predictable for the whole build.

**Rejected alternatives.** "One mode for everyone": it either floods busy users with questions or takes control away
from users who want it. "Let the agent decide per situation how much to ask": unpredictable. "Ask every new open
decision": the user is asked about every package and every fix and stops reading; the expert mode asks technical
questions bundled and with a recommendation instead. "Offer the modes without saying what they cost": the user
chooses without knowing how often the build will stop and how long it takes.

**Applies when.** The choice of the mode in planning, and the build phase of every project and extension cycle.

---

## AUT-02 Importance criteria W1–W7

**Rule.** A decision is important if at least one criterion applies:

| ID | Criterion | Examples |
| --- | --- | --- |
| W1 | irreversible | deleting data, releases or their attachments, or history |
| W2 | security of user data | authentication, encryption, what is exposed on the network |
| W3 | legal consequences (licenses) | weak copyleft, AGPL, non-open-source components |
| W4 | publishes something | push, release, registry, repository settings |
| W5 | changes the content or size of the plan significantly | a function the plan does not have, a much larger image, a Python version that a dependency does not support yet; a new package only when it changes the plan or the image this much |
| W6 | choice between fundamentally different solutions of content or structure | a different source of data, a different storage concept, a different process model, a different order of the flow; never the choice of a package, a fix or custom code, which is technical (STK-08) |
| W7 | contradictory requirements | two acceptance criteria that cannot both be met |

Technical choices (a package, a fix, a change inside a package, custom code, the structure of the code) are no important
decision by themselves; the agent decides them by the rules and records them, and asks them only in expert mode
(AUT-01). A license question stays W3 in every mode.

**Why.** A short, fixed list lets every agent recognize the same decisions as important, so that "guided" means the
same thing in every project.

**Rejected alternatives.** "Let the agent judge importance": every model judges differently. "Ask about everything
above a size threshold": size is one criterion among seven, not the only one.

**Applies when.** Guided and expert modes (what to ask), autonomous mode (what the block list and the final report cover), and
every rule that refers to W1–W7.

---

## AUT-03 Decisions the agent makes itself are logged

**Rule.** The agent decides on its own only expert questions (PRI-09); facts and preferences stay with the user (in
autonomous mode see AUT-10). When it decides, it takes the recommendation from the rule set; between options of
different safety it takes the safer one. It records the decision immediately in `records/decisions.md` as "decided by
the agent", with the reason. If a decision would require a deviation from the rule set, the deviation authority
applies in autonomous mode (AUT-05); in the other modes the user decides.

**Why.** Decisions without a record cannot be reviewed or reversed. Taking the recommendation and the safer option
makes the agent's choices predictable.

**Rejected alternatives.** "Log only important decisions": the important ones are asked anyway; the log exists for the
ones that were not.

**Applies when.** Guided and autonomous modes; in expert mode for what the rules fix unambiguously.

---

## AUT-04 Working agreement and its defaults

**Rule.** The working agreement is part of the plan (`workflow_agreements`, PLN-05). Each point has its kind
(PRI-09): expert questions have a recommendation and are covered by "everything as recommended"; preferences are asked
with equal options and count only when the user chooses. The scope is not part of the agreement; it is a mandatory
item of its own (PLN-19).

**Single-agent or multi-agent mode** is asked explicitly before the build, in every mode, and never derived: the agent
asks whether it works alone or with helper agents (AUT-12) and explains the choice in plain words with the question:
several agents work on independent parts at the same time, so the build gets faster; in return they use considerably
more tokens, cost considerably more (API budget), and reach the rate limits and the usage limits of a subscription
much sooner, so that the work may stop until a limit resets. Until the user has answered, the agent starts no helper;
after the answer it works in the chosen mode. The user may change it at any time with one sentence.

| Question | Options | Kind | Recommendation |
| --- | --- | --- | --- |
| Checks during the build (QUA-14) | the minimum and the user's answer to `testing` (PLN-05) | preference, from the plan | – : the minimum always holds (`fast` on every commit, enforced by the pre-commit hook, `check` after every step, `verify` at the milestone end, `full` before a release and in the closing milestone); the test package comes from `testing`, not asked twice |
| Report pauses | after every step / after every milestone / only at the end | preference | – |
| Planned stops for usage limits | straight through / after every milestone / after every step / after every part of a step | preference | – |
| User acceptance | at milestones with a visible result / no | preference | – |
| Independent review | per step / per milestone / only at the end | expert question | per milestone |
| New session per milestone | yes / no | expert question | yes |
| Single-agent or multi-agent mode (AUT-12) | single agent / multi-agent with at most two helpers at the same time / multi-agent with another number the user names | mandatory question, preference | – : asked in every mode, autonomous included, with the gain and the costs; never covered by "everything as recommended" |
| Step commits | agent autonomously / agent prepares, user commits | preference | – |
| Milestone merge | agent autonomously / after the user's review / user | preference | – |
| Playground on the agent's own initiative (PLN-20) | allowed / only after asking | preference | – |
| Installations in the development environment and the playground (PRI-15, AUT-09) | ask every time / allowed in advance for this project | preference | – |
| Push | decided through `permissions`, nowhere else | – | – |

**Autonomous mode:** report pauses, user acceptance, step commits and milestone merge are derived from the mode and
not asked: reports only at the end, no acceptance pauses, commits and milestone merges by the agent. The user may set
hold points instead during planning. The agent uses a new
session per milestone where its tool allows it (for example, subagents). In every mode, the "Current state" section of
`AGENTS.md` is updated with every step and every milestone, so that any new session can take over (GIT-12).

**Planned stops for usage limits.** A planned stop is neither a question nor a report pause: the agent stops so that
the user's AI tool does not run into its usage or token limit in the middle of the work. It is asked in every mode,
autonomous included, and never derived from the mode. When the agent asks, it explains in plain words: an AI tool has
limits on how much it may work per period; the more often it stops, the smaller the risk that a limit cuts off a step
half done, but the longer the build takes and the more often the user has to say "continue"; without stops the build
is fastest but may break off at a limit. The options:

| Option | The agent stops |
| --- | --- |
| straight through | never on its own; only at the stops the mode and the report pauses bring |
| after every milestone | when a milestone is closed: its version is set (GIT-07) |
| after every step | when a step is committed |
| after every part of a step | after each part of a step (test written, code green, documentation done); the step stays uncommitted until it is complete |

At every planned stop, and at every other stop, the agent gives a short stop report and waits for the user's word to
continue: where we stand (milestone and step); what is done; what is still missing in the step, the milestone and the
plan; and its estimate of the remaining work and of anything that could get in the way. A planned stop asks the user
nothing to decide. If the agent notices that its tool's limit is close, it stops at the next point where the state is
resumable (GIT-12), even without an agreed stop, and gives the same report. The user may change the option at any time
with one sentence.

**Guided mode:** the short report after every step (AUT-01) comes in addition and does not stop the build; the report
pauses decide where the agent waits for the user.

Changes to the agreement take one sentence.

**Why.** How often to pause, who commits and when to review are matters of the user's time and trust; how to check the
work has a better answer that the rules know. Fixing all of it up front avoids friction later.

**Rejected alternatives.** "Fixed rhythm for everyone": a beginner and an expert need different checkpoints. "Agree on
these points ad hoc": unclear expectations turn into frustration mid-build. "A recommendation on every point": pauses,
commits and merges depend on the user's time and trust, not on expertise (PRI-09). "Helper agents as an expert
question with a recommendation": speed against tokens, budget and limits is the user's trade, not a question of
expertise, and a user who only took the recommendation would meet the costs without having chosen them.

**Applies when.** Planning; the agreement then applies throughout the build.

---

## AUT-05 The deviation authority is part of autonomous mode

**Rule.** Choosing autonomous mode grants the agent a deviation authority. It is a fixed part of the mode, because
only then can the build run without questions. The agent names it explicitly when the user chooses the mode. Every
autonomous deviation is therefore a user decision given in advance, under fixed criteria (AUT-06 to AUT-08), not an
arbitrary act of the agent.

**Why.** A build without questions will meet problems the plan did not foresee. Without a defined authority the agent
would either stop (and the mode would be pointless) or deviate without rules.

**Rejected alternatives.** "Autonomous mode without deviation authority": the build stops at the first obstacle that
the rules cannot solve. "Unlimited authority": the user would lose control over what is built.

**Applies when.** Autonomous mode.

---

## AUT-06 Escalation ladder

**Rule.** When an acceptance criterion or a gate fails, the agent climbs this ladder:

| Level | What the agent may do | Attempts |
| --- | --- | --- |
| 1 Correct | fix errors in the chosen solution | 3 |
| 2 Rebuild | another solution within the rules and with the prescribed means: recut a module, another algorithm, reorder, split or add steps in the plan | 3 |
| 3 Deviate | deviate from the rules, the prescribed tools or the plan, under the fixed criteria (AUT-07) | 3 |
| End | the acceptance criterion counts as not met; the agent finishes the rest and reports it | – |

The agent deviates only when every possibility with the prescribed means is exhausted and has demonstrably failed.
There is no shortcut to level 3. Plan changes at every level are logged in `records/plan.md`.

**Why.** Most failures are ordinary bugs (level 1) or a poor cut (level 2). Forcing the agent through them first means
deviations happen only where the rules really cannot work.

**Rejected alternatives.** "Deviate as soon as it is faster": that turns autonomous mode into a license to ignore the
rules. "Unlimited attempts": the agent would loop instead of finishing the rest of the plan.

**Applies when.** Autonomous mode. In guided and expert modes the correction loop of GIT-06 applies.

---

## AUT-07 Six criteria for every deviation

**Rule.** A deviation is allowed only if all six criteria are met:

1. **Concrete trigger:** a failing acceptance criterion or gate, proven by error output, measurement or documentation.
2. **Levels 1 and 2 exhausted,** each with three documented attempts.
3. **Smallest effective deviation,** in its own commits and therefore reversible with a revert.
4. **Goal unchanged:** purpose, acceptance criteria and non-goals stay the same in substance. The authority changes
   the way, never the scope.
5. **Not on the block list** (AUT-08).
6. **Fully justified:** an ADR with the trigger, the attempts so far, the prescribed means that was not enough, the
   chosen deviation, rejected alternatives and the consequences for architectures, image size, maintenance and
   licenses. The commit refers to the ADR.

**Why.** Each criterion closes a specific gap: no deviation without need, without trying, without a way back, without
staying on target, on forbidden ground, or without a record.

**Rejected alternatives.** "A general instruction to deviate responsibly": responsibility needs criteria that can be
checked afterward.

**Applies when.** Every deviation under the deviation authority.

---

## AUT-08 Block list: never, even with the authority

**Rule.** Even with the deviation authority the agent never:

- publishes beyond the mandatory item `permissions`; never force-pushes and never rewrites history;
- weakens security rules, for example `shell=True`, the debug mode, removing authentication, dropping defusedxml, or
  putting secrets into code, the image, Git or the project records (SEC-05, SEC-06);
- adds non-open-source components, AGPL or weak copyleft (W3 stays the user's decision);
- breaks the installation rules (PRI-15): the image stays self-contained and is built only from what the lock files and
  `targets.toml` pin (CTR-05); nothing is installed on the host or in the development environment without the user's
  consent;
- changes or deletes real user data during the build; testing uses fixtures or copies, and the chosen data protection
  is never weakened;
- games the checks: deleting or weakening tests, lowering thresholds, or adding ignore rules just to turn gates green;
- keeps internal information outside the databases, beyond the technical exception of DAT-15 with its conditions: the
  authority makes no third exception, and what is always in the databases stays there;
- edits the Aquarium rule files (PRI-06).

**Why.** These are the decisions whose damage cannot be undone by a revert, or that would make every other guarantee
worthless. They stay with the user in every mode.

**Rejected alternatives.** "Allow them when the escalation ladder is exhausted": the end of the ladder is "criterion
not met", which is honest; crossing the block list is not.

**Applies when.** Every mode: the agent never does these on its own; in autonomous mode not even under the deviation
authority.

---

## AUT-09 Tools: into the project by the rules, onto the machine only with consent

**Rule.** The agent may add tools to the project, with license check and checksum: as a package in a lock file or with
an entry in `config/build/targets.toml` (REL-02, REL-03), and development tools into the `dev` stage of the project's
image (CTR-04). This follows PRI-07 and PRI-12 like every dependency.

Installing anything in the running development environment, in the playground or on the user's machine follows PRI-15:
the ladder first (what the project brings, then more effort), then only with the user's consent. For the development
environment and the playground the consent is given case by case or in advance for the project (working agreement,
AUT-04). System-wide installations on the host, with administrator rights or through a package manager such as `apt` or
Homebrew, always need the user's explicit consent in the individual case, in every mode; advance consent does not cover
them. In autonomous mode the agent then does not install, continues where it can, and collects the question (AUT-10).
Every installation is recorded in `records/decisions.md`.

**Why.** Everything inside the project is versioned and reversible. The user's machine is not the project's to change,
and a silent change to it cannot be reverted from the repository.

**Rejected alternatives.** "Install what is needed to keep going": a silent change to the host can break other
software. "Ask before every single installation, without exception": a user who has agreed in advance to installations
in the project's development environment would be interrupted for nothing. "Let advance consent cover the host too":
the agent could then change the user's machine unasked during an autonomous build.

**Applies when.** Every mode.

---

## AUT-10 Unavoidable questions are collected for the closing milestone

**Rule.** If autonomous mode meets a question that only the user can answer (for example W1 or W4 beyond the granted
permissions, which toolchain versions to delete, REL-05, or a new fact or preference, PRI-09), the agent does not
stop. It continues with the safe default (keep, do not publish, do not delete); for a fact or a preference it takes
the option that is easiest to change later and marks it as provisional. It collects the question and asks all
collected questions in the closing milestone.

**Why.** Stopping for one question defeats the mode; deciding it alone would cross the block list. Collecting
questions keeps both the flow and the user's authority.

**Rejected alternatives.** "Stop and wait": the build halts for hours over a question that could wait. "Decide it
anyway": the block list exists for exactly these decisions.

**Applies when.** Autonomous mode.

---

## AUT-11 The deviation log opens the final report

**Rule.** The final report (REV-04) starts with the deviation log from `records/plan.md`: every autonomous deviation
with its reason, ADR and the commits involved. The user can then reverse each one individually.

**Why.** The user granted the authority in advance; the deviation log is how they check what was done with it. Putting
it first makes sure it is read.

**Rejected alternatives.** "Mention deviations where they occurred in the report": they would be easy to miss.

**Applies when.** The final report of every autonomous build; in the other modes the log is usually empty, and the
report says so.

---

## AUT-12 Several agents only where they pay off

**Rule.** Whether the agent works alone (single-agent mode) or with helper agents (multi-agent mode: sub-agents,
parallel sessions, worktrees, where its tool offers them) is the user's choice in planning (AUT-04): asked explicitly
with the gain (faster through parallel work) and the costs (considerably more tokens, higher costs, rate limits and
usage limits reached much sooner), never decided by the agent. Before the answer, and in single-agent mode, there are no
helpers. In multi-agent mode these limits hold:

1. **Only bounded parts.** A helper gets a part with its own files and a finished interface: a module of its own, a
   page against an existing API, the tests of a finished port. Shared files stay with the main agent: the migrations,
   the wiring in `src/app/wiring.py`, the texts and translations, the command catalog, `records/` and `AGENTS.md`.
   Business logic with calculation rules (money, periods, rounding, imports and their mapping) is built by one agent at
   a time, never split between agents.
2. **At most two helpers at the same time**, unless the user named another number with the mode (AUT-04). Each one
   costs tokens, memory and processor time, and every handover costs the main agent's attention.
3. **A short written brief.** Each helper gets the step and its criterion IDs, the files it may change, the interface
   it builds against, and that it runs only `scripts/gates fast` (QUA-14). It reads its module and the skill for its
   part, not the whole project.
4. **Two attempts at a red test, then back.** After two changes that do not turn the same red test green, the helper
   stops and reports to the main agent what it suspects; the main agent decides by the ladder (AUT-06).
5. **The main agent keeps the overview and does not review alone.** It notes in "Current state" of `AGENTS.md` which
   helper works on which part and branch, merges the branches, runs `check` and `verify` and decides; the review comes
   from the independent reviewer (REV-02), never from the main agent that handed out the work.
6. **Calculation rules are fixed by worked examples first.** Before any agent builds a calculation, a table of worked
   examples (input, expected result, the rule behind it) is confirmed by the user and written as tests (QUA-10); no
   agent changes those tests or their expected values to make its code pass (AUT-08).

**Why.** Helpers pay off where parts are independent: they shorten the build without anyone losing the thread. Beyond
that, the costs grow faster than the gain: every helper runs its own tests and tools on the same machine, the tokens
add up, and the main agent spends its context on coordinating instead of checking. Calculation rules split between
agents drift apart in small differences that no single agent sees, and a main agent that reviews its own handout
misses what it overlooked while handing out.

**Rejected alternatives.** "No helpers at all": independent parts would wait for each other for no reason. "As many
helpers as the tool allows": the machine is overloaded, the token use explodes and the main agent loses the overview.
"Every helper runs `check` or `verify` for itself": several heavy runs at once slow each other down; `scripts/gates`
lets only one of them run at a time (QUA-14). "The main agent reviews the helpers' work": it is not independent of the
plan it made.

**Applies when.** The question in planning; the build phase, as soon as the agent works with more than itself; in every
mode.
