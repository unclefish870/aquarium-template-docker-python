# Modes, the working agreement and stops

How the agent explains the three modes, asks the working agreement, stops and reports, and how autonomous mode runs
without questions. The binding rules are AUT-01 to AUT-11 in [rules-autonomy.md](rules-autonomy.md); the form of
every question is in `aquarium-questions`.

## 1. Explaining the modes

The mode is a preference (PRI-09): three equal options, none marked. It is asked once the plan's content is clear,
together with the working agreement, in the user's working language and without jargon. A good explanation says, for
each mode, what the user will do, how long the build takes and how often it stops:

```text
How closely do you want to follow the build? All three build the same program with the same rules and the same
quality; only who decides and how often I stop differ. You can switch at any time with one sentence.

1a Autonomous – you approve the plan, I build it without stopping and ask the few questions only I cannot answer
   at the end. The shortest way; you see the result when it is done.
1b Guided – I decide the technical things myself and record them; I ask you when the content or the structure
   could go more than one way, at important decisions and when I am in real doubt. After every step a short note
   from me. Somewhat longer: the build waits at each question.
1c Expert – like guided, and you also decide the technical questions (packages, custom code, the cut of the modules),
   in rounds of up to three, each with my recommendation. Clearly the longest: I stop often and ask a lot.
```

When the user picks **autonomous**, the agent names what comes with it in the same answer: the deviation authority,
its ladder, its six criteria and its block list (AUT-05 to AUT-08), in two or three sentences, and that every
deviation will open the final report (AUT-11).

## 2. The working agreement

Asked in the same round or the next, by the kind of every point (AUT-04). Expert questions come with a
recommendation, and "everything as recommended" covers them; preferences come as equals.

| Point | Kind | What the agent says with it |
| --- | --- | --- |
| checks during the build | preference, from the plan | the minimum always holds: `fast` on every commit, `check` per step, `verify` at the milestone, `full` before a release and in the closing milestone; the test package and further tests are the user's answer to `testing` (PLN-05), not asked twice and not recommended (QUA-14) |
| report pauses | preference | after every step / every milestone / only at the end; not asked in autonomous mode |
| planned stops for usage limits | preference | §3; asked in every mode |
| user acceptance | preference | the user looks at milestones with a visible result before the version |
| independent review | expert question | per milestone (recommended) |
| new session per milestone | expert question | yes (recommended): a fresh context reads the records, not the memory |
| single-agent or multi-agent mode | mandatory question, preference | asked in every mode, autonomous included, never recommended: alone, or with helper agents on bounded parts (at most two at once, or the number the user names); with it the trade in plain words: faster through parallel work, but considerably more tokens, higher costs and the rate and usage limits reached much sooner; no helper before the answer (AUT-04, AUT-12) |
| step commits | preference | agent / agent prepares, user commits; autonomous: the agent |
| milestone merge (with GitHub) | preference | agent / after the user's review / user; autonomous: the agent |
| playground on the agent's initiative | preference | allowed / only after asking (PLN-20) |
| installations in the dev environment and the playground | preference | ask every time / allowed in advance for this project (AUT-09); never the host |

The answers go into `records/plan.md` (`workflow_agreements`, `autonomy_level`). A change later takes one sentence of
the user's; the agent writes it into the plan and `records/decisions.md` and follows it from the next step on.

## 3. Planned stops for usage limits

A planned stop is neither a question nor a report pause: the agent stops so that the user's AI tool does not reach
its usage limit in the middle of a step. It is asked in every mode, autonomous included:

```text
Your AI tool can only work a certain amount per period. If it reaches that limit in the middle of a step, the step
is left half done. The more often I stop, the smaller that risk, but the longer the build takes and the more often
you have to say "continue". Where should I stop and wait?
2a Straight through   2b After every milestone   2c After every step   2d After every part of a step
```

| Option | The agent stops | State at the stop |
| --- | --- | --- |
| straight through | only where the mode and the report pauses stop anyway | – |
| after every milestone | after the version step (GIT-07) | clean, tagged |
| after every step | after the step's commit | clean |
| after every part of a step | after the test is written, after the code is green, after the documentation | the step uncommitted; its files in `git status` |

**Close to the limit without an agreed stop:** when the tool shows that its limit is near (a warning, a shrinking
budget the tool reports), the agent stops at the next resumable point (GIT-12): it finishes the part it is in, or
leaves it cleanly uncommitted, and gives the stop report. Never a commit with a red gate to save the state.

## 4. The stop report

At every stop, planned or not, the same short report, then the agent waits for the user's word:

```text
Stop (planned: after every step).
Where we are: M2 Invoices, step M2-S3 of 5 done (commit 3f9c2a1).
Done: import, list and CSV export of invoices; gates check green.
Missing: in M2 the Excel export (S4) and the monthly mail (S5); in the plan M3 and M4.
Estimate: M2 needs about two more steps of this size; the mail depends on the SMTP settings the user still owes.
Say "continue" when you want me to go on.
```

It asks nothing to decide. A question that is due anyway is asked separately, by `aquarium-questions`.

## 5. Autonomous mode in practice

**The ladder (AUT-06).** For each failing criterion or gate the agent keeps a short log in `records/plan.md`, plan
changes and deviation log:

| Level | Examples of an attempt |
| --- | --- |
| 1 correct | the error in the chosen solution: a wrong query, a missing case, a race fixed with the transaction `aquarium-data` prescribes |
| 2 rebuild | within the rules: another algorithm, a job instead of a request, a module recut, a step split in two |
| 3 deviate | outside the rules, under all six criteria of AUT-07: a tool beyond the package, another pattern |
| end | the criterion counts as not met, the rest of the plan goes on, the report names it |

Each attempt: what was tried, which check, what it said. Three attempts per level; no level skipped, even when level 3
looks faster.

**A deviation (AUT-07)** gets its ADR in `docs/adr/` before its commit: the trigger with the error output, the six
earlier attempts, the means that did not suffice, the deviation, the rejected alternatives, the consequences for the
architectures, the image size, maintenance and licenses. Its commits are separate and name it in the body ("Deviation, see ADR 0012."); a
revert undoes them. `AGENTS.md` section 7 gets the row.

**The block list (AUT-08)** is never crossed. What only the user may decide (publishing, deleting, a license of W3, a
new fact or preference) is collected (AUT-10): the safe default now (keep, do not publish, do not delete), the option
easiest to change for a fact or a preference, marked "provisional" in `records/decisions.md`; the question in the
list of the closing milestone.

**New session per milestone** where the tool allows it: the next milestone starts from `AGENTS.md`, the plan and the
records, not from the conversation (GIT-12).

**At the end** the final report opens with the deviation log (AUT-11), then the questions collected; each deviation
can be reverted on its own.

## 6. Guided and expert in practice

- **Guided:** the agent decides everything technical by the skills and records it (AUT-03). It asks when the content
  or the structure could go two ways ("the supplier's CSV or its API as the source?", "an invoice locked after sending, or
  editable with a history?"), at W1–W7, and in real doubt. After every step the short step report, without stopping
  (AUT-01); it waits only at the agreed report pauses and at questions it cannot work around.
- **Expert:** in addition the technical questions, bundled at most three per round, each with the recommendation
  from the skills and its reason in one line. Coarser than a code review: which package, custom code or a patch, the cut
  of the modules, the shape of a port; never the name of a variable.
- **In both,** independent work goes on while a question waits; the step that needs the answer waits.
