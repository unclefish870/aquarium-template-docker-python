---
name: aquarium-review
description: "Checking work in an Aquarium program before it counts as done: rule and acceptance review in a fresh context; the independent reviewer (empty-context subagent, new session, or self-review marked not independent); range and base commit; passes hunting one kind of failure each (criteria, rules, security, failure paths, concurrency, resources, data, memory, contracts, boundaries, tests, what the user sees); findings with place, trigger, evidence, verified by trying to disprove them; severity; fixing test first; records/reviews/; done message; standards feedback. Use when: a milestone ends or the working agreement calls for a review; the user asks to review a change, a module or the program, or whether something is ready; a reviewer's report comes back; findings are to be fixed. Not for: the self-check of one's own diff (aquarium-code-quality), the plan review (aquarium-planning), the closing checklist (aquarium-closing), the security passes (aquarium-security), a known bug's cause (aquarium-debugging)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-review

How work is checked before it counts as done. Three things matter most:

1. **Try to break it, do not bless it.** A review that asks "is this good?" finds nothing. Ask of every change: which
   input, which failure, which order, which second call makes it wrong; which simpler form would do the same. If no
   way to break a part can be found after a real attempt, that is a result too, said plainly.
2. **A finding is proven or it is not a finding.** A place that can be found again, the trigger, the bad result, and
   the evidence; then one more attempt to disprove it before it is reported. What cannot be decided from what is
   visible is reported as unverified, with the exact piece that is missing.
3. **Review first, repair second, and say what was not checked.** The review changes nothing; fixes follow as their
   own commits with a test first, and are looked at again. Every pass not run, every check that could not run, is
   named.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The security passes are in `aquarium-security`, the gates in `aquarium-testing`, the
milestone end and the correction loop in `aquarium-workflow`.

## 1. When a task touches review

| The situation | What to do | Section |
| --- | --- | --- |
| a milestone ends, or a step ends and the working agreement says "per step" | the rule review and the acceptance review over the range (REV-01) | §2, §3 |
| the closing milestone | both reviews over the whole project, every pass (FIN-11, `aquarium-closing`) | §3 |
| the user asks to review a change, a module, the program, or whether it is ready | the passes the range needs, in a fresh context when the tool allows it | §3, [guide-passes.md](references/guide-passes.md) |
| a reviewer's report comes back | read it as the builder: each finding checked, answered, recorded | [guide-findings.md](references/guide-findings.md) §6 |
| findings are to be fixed | after the report, one at a time, test first; then the fixes reviewed | §6 |
| the plan is ready for approval | the plan review of `aquarium-planning` (PLN-21), with the method of §3 | – |
| a step is done and about to be reported | the self-check of `aquarium-code-quality`; it is no review | – |
| a rule of Aquarium was missing or wrong for the program | standards feedback, collected, sent only with consent (REV-05) | §8 |

## 2. Two reviews, two questions

- **The rule review** (`review-rules.md`): does the range follow the rules of the skills, the project rules and
  recorded deviations in `AGENTS.md`, and the canonical patterns of the template? It carries the failure passes the
  range needs (guide-passes.md §2).
- **The acceptance review** (`review-acceptance.md`): is every acceptance criterion of the range built and decided by a
  test, does the functional specification match, is nothing built that the plan does not carry?

They run apart, because each can pass while the other fails: code that follows every rule can build the wrong thing,
and the right thing can be built against the rules. Their findings are reported side by side, not merged into one
ranking. How often they run is part of the working agreement (AUT-04: per step, per milestone, which is recommended,
or only at the end); the closing milestone always reviews the whole project.

## 3. The way

1. **Fix the range and its base.** The step commits are done, `git status` is clean; the range is the commits since
   the previous version tag, with GitHub the milestone branch against `main`, in the closing milestone the whole
   project. Note the base and the head commit.
2. **Machines first.** The gates of the milestone end (`scripts/gates verify`, in the closing milestone `full`, and
   `scripts/gates mutation` when the test package has it, QUA-14) are green on the head commit; a result from an earlier
   commit does not count. A red gate is a finding before any reading starts. The surviving mutants, if any, feed pass
   16.
3. **Choose the passes** from what the range contains (guide-passes.md §2). A pass that does not apply is named with
   its reason.
4. **Hand it to an independent reviewer** (REV-02, guide-findings.md §5): a subagent with an empty context and only
   the filled prompt, one per review; without subagents a new session; only as the last resort a self-review, called
   "not independent" in the record. Never a fork of the builder's context.
5. **The reviewer** builds the picture of the range first (guide-passes.md §1), runs the passes one question at a
   time, records what each inspected, also where it found nothing, verifies every candidate by trying to disprove it
   (guide-findings.md §3), scores it (§5) and writes the record to `records/reviews/`.
6. **The builder reads the report** (guide-findings.md §6): each finding found again and checked, accepted, rejected
   with the place that disproves it, or left unverified with what is missing; a skipped pass is a gap to close.
7. **Fix** (§6), then review the fixes.
8. **Report** in the milestone report (REV-04) and say "done" only as REV-03 allows (§7).

## 4. The passes

Seventeen passes, each one kind of failure, each with where to look in an Aquarium program:
[guide-passes.md](references/guide-passes.md).

| No. | Pass | No. | Pass |
| --- | --- | --- | --- |
| 1 | plan and criteria | 10 | hot paths |
| 2 | rules and patterns | 11 | memory and growth |
| 3 | security (seven passes of `aquarium-security`) | 12 | calls outside the program |
| 4 | failure paths | 13 | the catalog as a contract |
| 5 | duplicate delivery | 14 | module boundaries |
| 6 | consistency boundaries | 15 | data in the right place |
| 7 | concurrency | 16 | tests that would catch it |
| 8 | resources | 17 | what the user sees |
| 9 | data access | | |

Passes 1, 2 and 16 run in every milestone review; the closing milestone and a release run all of them.

## 5. Findings and what blocks

- **A rule finding** names the rule ID and `file:line`; **a criterion finding** the criterion ID and its test or the
  missing one; **a failure finding** the form of guide-findings.md §1 (place, trigger, evidence, controls checked,
  failure, impact, fix direction, the test that would prove the fix).
- **Status:** candidate while the pass runs; confirmed, unverified or rejected after the verification. Only confirmed
  findings count in the result; unverified ones are listed with the missing piece.
- **Consequence** (guide-findings.md §4): **blocking** (a criterion not met, critical or high harm, a pattern the next
  steps would copy, a gate or test weakened): no version and no merge until it is fixed or the user decides.
  **Should fix:** fixed in the milestone or justified in the milestone report. **Note:** into "Open suggestions".
- **Earlier findings** put off before are checked again in every review (guide-findings.md §8).

## 6. Fixing after a review

- The review changes nothing: no fix, no reformatting, no package, no data until the report is written. A fix mixed
  into a review hides what was found and is reviewed by nobody.
- Each finding: the test that catches it, red first, then the smallest fix at the cause, one `fix(<scope>): …` commit
  per finding with its ID in the body (QUA-10, GIT-08).
- The correction loop applies (GIT-06): three rounds for the same finding, or a fix that would change the plan, and
  the milestone stops; autonomous mode follows its ladder (AUT-06). A test is never weakened, a gate never lowered to
  close a finding (AUT-08).
- The fix commits get a second look with the passes their findings came from: for the finding, and for what the fix
  broke. A blocking finding is closed only by that look (`M<n>-fix-review.md`).

## 7. Done, the report, and the words

- **"Done"** only with green gates at the agreed level on the final commit, the reviews of the working agreement done
  and their blocking findings closed (REV-03). Whatever could not run (an architecture, a device, a pass that needs
  something not there) is named. There is no "tested" without a run and no "reviewed" without a record.
- **The milestone report** follows the order of REV-04 (deviations first, then unmet criteria, then what was not run)
  and links the review records; every finding that was not fixed stands there with its justification.
- **The words:** what was checked and what was found ("no blocking finding in passes 1, 2, 4–6 and 16 over M3;
  pass 12 does not apply; not run: the ARM64 image"). Never "secure", "bug-free", "production-ready" or "fully
  reviewed".

## 8. Standards feedback

When a rule of Aquarium was missing, unclear or wrong for the program (REV-05): a rule specific to the program goes
into `AGENTS.md`, "Project rules", in the rule form (PRI-10, DOC-14); a gap of Aquarium itself into
`records/standards-feedback.md`, without project code, data, names or paths. During the work it is only collected;
after the done message it is shown in full and sent as an issue to the template repository only with the user's
consent. The agent never changes the Aquarium rule files (PRI-06).

## 9. Rules of this area

The binding text is in [rules-review.md](references/rules-review.md). Cite the IDs in plans, commits and reviews.

| ID | Rule in one sentence |
| --- | --- |
| REV-01 | A rule review and an acceptance review in a fresh context, at the frequency of the working agreement and over the whole project in the closing milestone; results in `records/reviews/`, every finding fixed or justified |
| REV-02 | The most independent method the tool offers: a subagent, else a new session with the prompt, else a self-review marked "not independent" |
| REV-03 | "Done" only with green gates at the agreed level, and everything not run named |
| REV-04 | Reports in a fixed order: deviations, unmet criteria, not run, collected questions, results, the agent's own decisions, suggestions, next steps |
| REV-05 | Rule gaps collected quietly, shown after the done message, sent to Aquarium only with consent |

Applied here as well: AUT-04 (the frequency), AUT-06, AUT-08 (in `aquarium-workflow`); GIT-05, GIT-06, GIT-08 (in
`aquarium-workflow`); QUA-10, QUA-14 (in `aquarium-testing`); PLN-13, PLN-21 (in `aquarium-planning`); FIN-11 (in
`aquarium-closing`); ARC-08 (in `aquarium-architecture`); SEC-13 (in `aquarium-security`); PRI-06, PRI-10 (in
`aquarium-main`); DOC-14 (in `aquarium-documentation`).

## 10. Traps

| Habit from elsewhere | Here |
| --- | --- |
| "review this and tell me if it is good" | "find what breaks it": the stance decides what is found |
| one read-through of the whole diff | one pass, one question, over the whole range; then the next |
| "nothing found" for a pass | what was inspected, by name; a silent pass reads as clean when nobody looked |
| a finding without a place, or "consider edge cases" | `file:line`, the input or the order that breaks it, the bad result |
| every suspicion reported | each one tried against the code once more; disproved ones listed as rejected |
| high severity for a chain of guesses | a guess is at most medium and unverified; critical needs the visible path |
| the reviewer forked from the builder's chat | an empty context and only the prompt; the builder's reasons are what it must question |
| two agents agreeing as proof | a run, the code, or the documentation of what is outside |
| the review fixes as it goes | the report first; each fix its own commit with its test, then looked at again |
| the reviewer's findings accepted or dismissed wholesale | each one found again, checked, answered in the record |
| a gate green on an earlier commit | the gates on the head commit of the range |
| "secure", "ready", "fully reviewed" in the report | what was checked, what was found, what was not run |

## 11. Never

- A finding argued away, lowered or left out to make the report cleaner, or a test weakened, a gate lowered or a
  check switched off to close one (AUT-08).
- "Done", "tested" or "reviewed" without the run or the record behind it.
- An invented line number, an unseen setting or middleware taken for granted, a known vulnerability claimed from
  memory.
- A fix made during the review, or several findings fixed in one commit.
- A self-review presented as independent, or a same-model review as a third party's.
- A secret, a personal value or a record of internal or external data in a finding, a record or a standards feedback.

## 12. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-review.md](references/rules-review.md) | every milestone check and the closing milestone: the binding rules REV-01 to REV-05 |
| [references/guide-passes.md](references/guide-passes.md) | running a review: the context, which passes a range needs, what each pass looks for and where |
| [references/guide-findings.md](references/guide-findings.md) | writing, proving and scoring a finding; preparing an independent reviewer; reading its report; fixing; the review record |
| `aquarium-main` `assets/templates/` | `review-rules.md`, `review-acceptance.md` (the prompts), `milestone-report.md`, `final-report.md` |
| `aquarium-security` guide-review.md | the security passes, the finding form and its verification |
