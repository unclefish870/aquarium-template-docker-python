# Review (REV)

How work is checked independently, when "done" may be said, how reports are ordered, and how feedback on the Aquarium
rules reaches the template. Load this file at every milestone check and in the closing milestone.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## REV-01 Independent rule review and acceptance review in a fresh context

**Rule.** Work is reviewed in two independent reviews, at the frequency agreed in the working agreement (AUT-04;
recommended per milestone) and always over the whole project in the closing milestone (FIN-11):

- **Rule review:** are the skill rules, `AGENTS.md` and the canonical patterns (ARC-08) followed?
- **Acceptance review:** is every acceptance criterion ID implemented and tested?

Both run in a fresh context (REV-02). The results go into `records/reviews/`; every finding is fixed or justified in
the milestone report.

**Why.** The agent that wrote the code shares its own blind spots. A fresh context reads the code as the next
maintainer will.

**Rejected alternatives.** "The gates are the review": gates check what can be measured; patterns, fitness for purpose
and the meaning of documentation cannot be measured.

**Applies when.** Milestones as agreed; the closing milestone always.

---

## REV-02 Review method per AI tool

**Rule.** The review runs in the most independent way the tool offers:

1. a subagent with its own context, if the tool has subagents;
2. otherwise a new session with the provided review prompt (`review-rules.md`, `review-acceptance.md` in
   `.agents/skills/aquarium-main/assets/templates/`);
3. otherwise a structured self-review, explicitly marked as "not independent" in the report.

**Why.** Tools differ. The order gives every tool the best review it can do and makes the limits visible.

**Rejected alternatives.** "Always a self-review": the weakest form for every tool. "Require a second tool": many
users only have one.

**Applies when.** Every review.

---

## REV-03 "Done" only with green gates; name what was not run

**Rule.** The agent reports "done" only with green gates at the agreed level. Whatever it could not run (an
architecture it could not build, a test that needs a device it does not have) it names explicitly. There is no
"tested" without a test run.

**Why.** A done message is a claim the user acts on. A claim that hides what was not checked is worse than an honest
gap.

**Rejected alternatives.** "Report done when the code looks right": looking right is not evidence.

**Applies when.** Every done message: steps, milestones, the program.

---

## REV-04 Final report order

**Rule.** The final report (and, in short form, every milestone report) follows this order:

1. Deviation log (AUT-11); "none" if empty.
2. Acceptance criteria not met.
3. What was not run or checked (REV-03).
4. Questions collected in autonomous mode (AUT-10).
5. Results: milestones, acceptance criteria met, gate results.
6. Decisions the agent made itself (AUT-03).
7. Open suggestions (PLN-13).
8. Next steps.

The templates for it are `milestone-report.md` and `final-report.md` in
`.agents/skills/aquarium-main/assets/templates/`.

**Why.** The user reads the top of a report most carefully. Putting what went differently than agreed first makes sure
it is seen.

**Rejected alternatives.** "Lead with the achievements": a report that leads with success buries the parts that need
the user's decision.

**Applies when.** Milestone reports and final reports.

---

## REV-05 Standards feedback: collect, show, send only with consent

**Rule.** The agent never changes the Aquarium rule files (PRI-06). When something goes wrong architecturally, it does
not correct it silently: it names its reasoning and, if a project-specific rule was missing, adds it to `AGENTS.md`,
section "Project rules", in the rule form (PRI-10). Gaps in the Aquarium rules that are not specific to the project
are collected in `records/standards-feedback.md`.

During the work the agent only collects; it does not ask. After the done message (for the first finished program and
after every later completed extension) it shows what it has collected and asks whether it should be sent. The user can
add their own remarks. The text:

- contains no project code, data, names or paths,
- is shown to the user in full before sending,
- is sent as an issue to the template repository `unclefish870/aquarium-template-docker-python`, matching the fields
  of its issue form, with `gh issue create` or a prefilled link to the form, only with the user's consent.

A standing go of the user for such reports (GIT-10) replaces the question and the showing within its scope: the agent
sends each report when it is ready, cleaned as above, and notes its link in `records/standards-feedback.md`.

**Why.** Only the template owner changes the rules, but the rules improve through what projects learn. Collecting
quietly keeps the work flowing; asking at the end keeps the user in control of what leaves their machine.

**Rejected alternatives.** "Ask about feedback whenever a gap appears": it interrupts the work for something that can
wait. "Send feedback automatically": it could leak project details without the user's knowledge. "Let agents fix the
rules in the project": see PRI-06.

**Applies when.** Whenever a rule gap is noticed (collect); after every done message (ask).
