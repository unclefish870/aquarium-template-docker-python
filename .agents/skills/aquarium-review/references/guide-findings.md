# Guide: findings, independent reviewers and the review record

How a finding is written, proven and scored, how an independent review is prepared and read, and what goes into
`records/reviews/`. Not binding by itself; the rules are REV-01 to REV-04 in [rules-review.md](rules-review.md). The
passes that produce the findings are in [guide-passes.md](guide-passes.md).

## 1. Three kinds of findings

| Kind | Comes from | Names |
| --- | --- | --- |
| a rule finding | pass 2 | the rule ID (or the project rule in `AGENTS.md`), the place `file:line`, what the code does instead |
| a criterion finding | pass 1 | the acceptance criterion ID, its test or the missing one, what the test does not decide or the code does not do |
| a failure finding | passes 3 to 17 | the form below |

A failure finding has the form of `aquarium-security` guide-review.md §5, with the pass in its ID (`P5-F2`: pass 5,
second finding; the security passes keep their own `S<n>-F<n>`):

```yaml
id: P5-F2
title: A second `run reminder` sends every reminder again
status: confirmed               # candidate, confirmed, unverified, rejected
severity: high                  # critical, high, medium, low, info (§4)
confidence: high
location: src/app/modules/invoices/application/use_cases/remind_invoices.py:38
entry: run reminder, from the schedule `daily-reminder`, and `retry job`
evidence: process() sends the mail before it marks the invoice; the mark is written in a second transaction
controls_checked: no key on the send; `reminded` is checked, but only set after the mail went out
failure: the job process ends between the send and the mark; `cont job` sends the reminder again
impact: customers get the same reminder twice after every interrupted run
fix_direction: the mail's key from invoice and day (aquarium-backend guide-jobs.md §3), or the mark first in the item
verification: test_an_interrupted_reminder_run_sends_each_reminder_once
needs_context: null
```

A suspicion is not a finding until the trigger and the bad result can be written down. "This looks fragile" is
nothing; "with an empty `items` the total divides by zero at line 42" is a finding.

## 2. What counts as evidence

- **A place that can be found again:** `file:line`, or the function when lines moved, with lower confidence. A finding
  whose citation does not match the code is rejected.
- **Seen and inferred kept apart:** what the code, a run or a log showed; what follows from it. A chain of reasoning
  without a run is at most medium and keeps its confidence honest.
- **Run what can be run:** the test, a short script in the dev container, the command against the dev volumes, the
  query plan. A finding with the command and its output beside it needs no trust.
- **A test is proven to catch something by breaking the code:** a surviving mutant, or the line changed by hand in a
  throwaway edit, the test run, the edit reverted. A test that stays green proves nothing.
- **Behaviour of something outside** (a library, the user's NAS, a service, Django's defaults): from its code, its
  documentation in `docs/reference/`, or a run. Two agents agreeing is no evidence: they share their blind spots.
- **Nothing invented:** no unseen middleware, constraint, setting or deployment fact. If it decides the finding and is
  not visible, the finding is `unverified` and names exactly what would decide it.

## 3. Verifying before reporting

Every candidate of every pass goes through the verification of `aquarium-security` guide-review.md §6: find the code
again, try to disprove it (a check upstream, a constraint, a transaction, the catalog's check, a test that proves the
opposite), mark what depends on unseen pieces as unverified, merge duplicates, score conservatively. Verifying adds no
findings; a new suspicion that comes up there starts its own pass. Do not lower a real finding to get a cleaner
report.

## 4. Severity and what it means for the milestone

| Severity | Failure findings (`aquarium-security` guide-review.md §7) | Rule and criterion findings | Consequence |
| --- | --- | --- | --- |
| critical, high | a reachable path to real harm | a criterion not met; a rule broken so that data, security or later steps suffer (a second pattern the next step will copy, a gate weakened, a test deleted) | **blocking**: no version, no merge until it is fixed, or the user decides |
| medium | needs conditions, or harms a limited part | a rule broken without that harm | **should fix**: fixed in the milestone, or justified in the milestone report |
| low, info | little harm, defence in depth | a style or a wording a tool does not catch | **note**: into "Open suggestions" of the report |

The rule review's table names the consequence (blocking, should fix, note); a failure finding names both.

## 5. Preparing an independent review

1. **A fixed base:** the step commits are done, `git status` is clean, and the report header names the base and the
   head commit. A review of a moving working tree cannot be repeated.
2. **The range:** the commits since the previous version tag (with GitHub: the branch `milestone/m<n>-<slug>` against
   `main`), or the whole project in the closing milestone (FIN-11).
3. **The passes:** chosen with guide-passes.md §2 and written into the prompt by number.
4. **The prompt:** `review-rules.md` and `review-acceptance.md` from the templates of `aquarium-main`, with the
   placeholders filled. The two reviews run apart, so that a range that follows every rule but builds the wrong thing,
   or the reverse, does not hide behind the other.
5. **The reviewer** (REV-02): a subagent that starts with an empty context and only the prompt, one per review. Not a
   fork or a continuation of the agent that built the range: it would inherit the reasons it is meant to question.
   Without subagents, a new session of the tool with the prompt; only then a self-review, which the report calls
   "not independent".
6. **Its output:** the reviewer writes its report to the file the prompt names and returns only the summary table and
   the path; a long report passed back through a chat gets cut.

The reviewer is usually the same model as the builder. Its value comes from the stance and the evidence the prompt
demands, not from a second opinion; the report says "reviewed in a fresh context", never "verified by a third party".

## 6. Reading a review as the builder

The builder does not take a finding on trust, and does not argue one away. For each one:

1. Find the place again; after the reviewer's run lines may have moved.
2. Check it as in §3. Accepted, rejected with the place that disproves it, or unverified with the missing piece.
3. A rejected blocking finding goes to the user with both sides in guided and expert mode; in autonomous mode the
   safer reading wins and the decision goes into `records/decisions.md` (AUT-03).
4. Also look at what the reviewer did not do: a pass it skipped without a reason, a "nothing found" with no place
   inspected. That is a gap of the review, to be closed before the result counts.

The answers stand in the review record beside the findings, so the next reader sees what was decided and why.

## 7. Fixing

- **The report first.** The review changes nothing; fixes come after it, so that what was found stays visible.
- **One finding, one fix:** the test that catches it, red first (pass 16 says which), then the smallest fix at the
  cause, its own `fix(<scope>): …` commit with the finding's ID in the body (QUA-10, GIT-08). Several findings in one
  commit make each fix impossible to judge.
- **The correction loop** (GIT-06) applies: three rounds for the same finding, or a fix that would change the plan,
  and the milestone stops and goes to the user; autonomous mode follows its ladder (AUT-06).
- **The fixes are reviewed too.** A fix is new code nobody has read yet. The passes the finding came from run again
  over the fix commits, looking for what the fix broke as well as for the finding itself; a blocking finding is closed
  only by that second look.
- **Line numbers in the report** are stale after the fixes; the record says at which commit they were read.

## 8. Findings of earlier reviews

Before a review reports, it reads the earlier records in `records/reviews/` and the "Open suggestions" of the earlier
reports. Every finding that was left for later is checked again: fixed (with the commit), still there, or no longer
relevant. One that is still there after it was put off once goes to the user, with the cost of leaving it.

## 9. The review record

One file per review in `records/reviews/`, for example `M3-rule-review.md`, `M3-acceptance-review.md`,
`M3-fix-review.md`; the closing milestone `final-rule-review.md` and `final-acceptance-review.md`. In it:

1. **Header:** range, base and head commit, date, method (subagent, new session, or "not independent"), passes run.
2. **Findings** by consequence, blocking first, each in its form (§1) and with the builder's answer (§6).
3. **Unverified** ones with the missing piece.
4. **Rejected** ones in one line each, with the place that disproves them.
5. **Coverage:** each pass, what it inspected, what was clean, and the passes not run with their reason.
6. **Missing tests:** the ranked list of pass 16.
7. **Result:** the number of findings per consequence, and whether the range may get its version and be merged.

The milestone report (REV-04) links the records and lists every finding that was not fixed with its justification.

## 10. Words for the result

Say what was checked and what was found: "No blocking finding in passes 1, 2, 4–6, 13 and 16 over M3 (a1b2c3d to
e4f5a6b); pass 12 does not apply; two should-fix findings fixed (`fix(invoices): …`), one note open; not run: the
ARM64 image." Never "secure", "bug-free", "production-ready" or "fully reviewed": no review can show that, and the
user acts on the words.
