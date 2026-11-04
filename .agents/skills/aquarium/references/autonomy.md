# Autonomy (AUT)

How much the agent decides on its own during the build phase, and the strict limits of autonomous mode. Load this file
when writing the plan (mode and working agreement) and throughout the build phase.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## AUT-01 Three autonomy modes for the build phase

**Rule.** The user chooses one mode for the build phase (`autonomy_level`, PLN-05). Planning always runs the same way,
whatever the mode (PLN-01).

| Mode | Behaviour in the build phase |
| --- | --- |
| Interactive | Every newly arising open decision is asked. |
| Guided | Important decisions (W1–W7, AUT-02) and every fact or preference (PRI-09) are asked; the agent decides the remaining expert questions (AUT-03). |
| Autonomous | The approved plan is built completely, without questions, with the deviation authority under fixed criteria (AUT-05). |

The user can switch the mode at any time with one sentence.

**Why.** Users differ in how much they want to be involved. Fixing the mode in the plan makes the agent's behaviour
predictable for the whole build.

**Rejected alternatives.** "One mode for everyone": it either floods busy users with questions or takes control away
from users who want it. "Let the agent decide per situation how much to ask": unpredictable.

**Applies when.** The build phase of every project and extension cycle.

---

## AUT-02 Importance criteria W1–W7

**Rule.** A decision is important if at least one criterion applies:

| ID | Criterion | Examples |
| --- | --- | --- |
| W1 | irreversible | deleting data, toolchain releases or history |
| W2 | security of user data | authentication, encryption, what is exposed on the network |
| W3 | legal consequences (licenses) | weak copyleft, AGPL, non-open-source components |
| W4 | publishes something | push, release, registry, repository settings |
| W5 | changes the content or size of the plan significantly | a new dependency, a much larger image, a Python version that a dependency does not support yet |
| W6 | choice between fundamentally different solutions | a different storage concept, a different process model |
| W7 | contradictory requirements | two acceptance criteria that cannot both be met |

**Why.** A short, fixed list lets every agent recognise the same decisions as important, so that "guided" means the
same thing in every project.

**Rejected alternatives.** "Let the agent judge importance": every model judges differently. "Ask about everything
above a size threshold": size is one criterion among seven, not the only one.

**Applies when.** Guided mode (what to ask), autonomous mode (what the block list and the final report cover), and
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

**Applies when.** Guided and autonomous modes; in interactive mode only for trivial choices fixed by the rules.

---

## AUT-04 Working agreement and its defaults

**Rule.** The working agreement is part of the plan (`workflow_agreements`, PLN-05). Each point has its kind
(PRI-09): expert questions have a recommendation and are covered by "everything as recommended"; preferences are asked
with equal options and count only when the user chooses. The scope is not part of the agreement; it is a mandatory
item of its own (PLN-19).

| Question | Options | Kind | Recommendation |
| --- | --- | --- | --- |
| Checks during the build | all gates per step / fast gates per step, all gates at the milestone | expert question | fast gates per step (enforced by the pre-commit hook), all gates at the milestone (mandatory) |
| Report pauses | after every step / after every milestone / only at the end | preference | – |
| Own acceptance | at milestones with a visible result / no | preference | – |
| Independent review | per step / per milestone / only at the end | expert question | per milestone |
| New session per milestone | yes / no | expert question | yes |
| Step commits | agent autonomously / agent prepares, user commits | preference | – |
| Milestone merge | agent autonomously / after the user's review / user | preference | – |
| Playground on the agent's own initiative (PLN-20) | allowed / only after asking | preference | – |
| Installations in the development environment and the playground (PRI-15, AUT-09) | ask every time / allowed in advance for this project | preference | – |
| Push | decided through `permissions`, nowhere else | – | – |

**Autonomous mode:** report pauses, own acceptance, step commits and milestone merge are derived from the mode and
not asked: reports only at the end, no acceptance pauses, commits and milestone merges by the agent. The user may set
hold points instead during planning. The agent uses a new
session per milestone where its tool allows it (for example, subagents). In every mode, the "Current state" section of
`AGENTS.md` is updated with every step and every milestone, so that any new session can take over (GIT-12).

Changes to the agreement take one sentence.

**Why.** How often to pause, who commits and when to review are matters of the user's time and trust; how to check the
work has a better answer that the rules know. Fixing all of it up front avoids friction later.

**Rejected alternatives.** "Fixed rhythm for everyone": a beginner and an expert need different checkpoints. "Agree on
these points ad hoc": unclear expectations turn into frustration mid-build. "A recommendation on every point": pauses,
commits and merges depend on the user's time and trust, not on expertise (PRI-09).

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

**Rejected alternatives.** "Deviate as soon as it is faster": that turns autonomous mode into a licence to ignore the
rules. "Unlimited attempts": the agent would loop instead of finishing the rest of the plan.

**Applies when.** Autonomous mode. In interactive and guided modes the correction loop of GIT-06 applies.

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
checked afterwards.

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
