---
name: aquarium-closing
description: "The closing milestone of an Aquarium program, the final check before done: the collected questions of autonomous mode first, clean-up with scripts/finish (unused blocks and packages, dead code, TODO/FIXME, playground, leftover suggestions, template leftovers, banner), the inbox, secrets in .secrets/, the consistency audit of code, documents, ADRs and AGENTS.md in both languages, gates at the agreed level on every architecture, every acceptance criterion proven, independent review of the whole project, final report and look back, records out of Git, version step, uploading a local project, done message, standards feedback. Use when: the last milestone of a plan or plan addendum starts; the user wants to finish, wrap up, hand over or publish the finished program, asks whether it is done, or wants to stop before the plan is built. Not for: an ordinary milestone end (aquarium-workflow, aquarium-review), a release of a finished program (aquarium-release), the security passes (aquarium-security)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-closing

The large final check before every "done". Three things matter most:

1. **Nothing is "almost done".** Every leftover, contradiction and gap found is fixed, not listed (FIN-01, FIN-04).
   What stays open does so only by the user's decision, and stands in the final report with that decision.
2. **Change first, prove last.** Answers, clean-up and corrections change the program; the gates, the criteria and
   the review come after them and see the final state. A change after the proof sends the milestone back to the gates.
3. **What leaves or goes is the user's word.** Deleting the inbox, each secret, the records leaving Git, the upload,
   the standards feedback: the agent prepares, shows and recommends; the user decides; `scripts/finish` refuses the
   unsafe states.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The review itself is in `aquarium-review`, the gates in `aquarium-testing`, Git and
the milestone end in `aquarium-workflow`, the version step in `aquarium-release`, secrets in `aquarium-security`.

## 1. When a task touches the closing

| The situation | What to do | Section |
| --- | --- | --- |
| the last milestone of the plan or of a plan addendum starts (PLN-18) | the checklist of §2, in its order | §2 |
| the user asks "is it done?" before the closing milestone ran | no: say which items of §2 are open | §2 |
| the user wants to stop before the plan is built | cut the plan with the user (a decision row, the milestones not built become open suggestions), then the closing milestone over what is built | §2 |
| the user wants to publish the finished program (local first) | the upload of FIN-10 inside the closing milestone, only with permission | [guide-handover.md](references/guide-handover.md) §5 |
| a converted program is finished (`aquarium-conversion`) | the same closing milestone, last after the modules (CNV) | §2 |
| an extension cycle ends | the same closing milestone again; records leave Git only in the first one | §2, §6 |
| the program is done and the user wants a release | `aquarium-release` | – |

## 2. The checklist

The closing milestone is one milestone with its steps in the plan (`M<n>-S1 closing checklist`, criterion "every item
of FIN-01 done"). Its range is the whole project. Start with `scripts/finish check --no-tests`: it shows most of what
is open in one run.

| No. | Step | How | Done when |
| --- | --- | --- | --- |
| 1 | Collected questions (AUT-10) | asked in rounds (`aquarium-questions`), answers built as steps with tests | every provisional choice confirmed or changed |
| 2 | Clean-up (FIN-06) | `scripts/finish blocks`, `clean`; deptry, knip, vulture; by hand what no tool sees | `finish` shows no FIN-06, BLK-04, SET-03/04/10, PLN-20 finding |
| 3 | Inbox (FIN-07), secrets (FIN-08) | `scripts/finish inbox`, one question, `--delete`; `scripts/finish secrets` on the host, each entry with the user | inbox gone; each secret kept, moved or deleted by decision |
| 4 | Consistency (FIN-04), languages (FIN-05), look back | read the pairs side by side; fix, never list | no contradiction left; the look back's checks built |
| 5 | Gates (FIN-02) | tell the user that `full` takes long; `scripts/gates full`, and `scripts/gates mutation` when the test package has it; each architecture | green on the head commit, or what did not run named |
| 6 | Criteria (FIN-03) | each criterion ID → the test that names it → its result | every criterion met, or named as not met |
| 7 | Review (FIN-11) | `aquarium-review` over the whole project, every pass; fixes; gates again | no blocking finding; gates green on the final commit |
| 8 | Report, `AGENTS.md` (FIN-12) | `final-report.md` in the order of REV-04; sections 6–9 of `AGENTS.md` | both describe the finished state |
| 9 | Records (FIN-09) | `scripts/finish records`, then `--apply` per variant | complete, free of credentials, in or out of Git as the variant says |
| 10 | Version step (REL-08) | the functional check (GIT-05), with the user's own acceptance where the working agreement asks for it, then `aquarium-release` §3, changelog with the parts of its other languages; with GitHub through the pull request | the tag on the last commit |
| 11 | Upload (FIN-10) | local first only, with permission: full history or fresh start | `main` and the tags on GitHub, branch protection set |
| 12 | Done, feedback (REV-03, REV-05) | the done message; then the collected standards feedback | the user has seen both |

How each step is done: [guide-checklist.md](references/guide-checklist.md) (steps 1–7) and
[guide-handover.md](references/guide-handover.md) (steps 8–12).

## 3. `scripts/finish`

| Command | What it does |
| --- | --- |
| `scripts/finish check [--no-tests] [--variant …]` | every read-only check except secrets; exit 1 while a finding is open; notes need a look |
| `scripts/finish blocks [--remove [<block>…]] [--dry-run]` | blocks against the plan; removes through `scripts/prune`, never a block the code uses |
| `scripts/finish clean [--apply] [--dry-run]` | template leftovers, stays/goes list, TODO and FIXME, suggestions, banner; `--apply` prunes the reference blocks and the template-only files |
| `scripts/finish inbox [--delete]` | the inbox against `records/inbox-index.md`; `--delete` only after the user's answer, refused while an item waits |
| `scripts/finish secrets` | on the host: each entry of `.secrets/`, its mode, its ignore entries, a value that leaked into a file (never printed) |
| `scripts/finish records [--apply] [--variant …]` | records complete and free of credentials; `--apply` takes them out of Git where the variant says so |

A finding names its rule ID. Two are expected until their step: "no final report in records/reports/" (step 8) and
"records/ is still in Git" (step 9). `finish check` does not replace reading: commented-out code in the interface,
dead documents, contradictions and unused `targets.toml` entries need the agent's eyes.

## 4. Who decides in the closing milestone

| Question | Who | How |
| --- | --- | --- |
| the collected questions (AUT-10) | the user | in rounds of at most three, each with the provisional choice and a recommendation |
| a block the code uses but the plan does not keep | the user | name the function in the plan, or remove the use first |
| each suggestion left in the plan | the user | build it now, keep it for an extension, or drop it; recorded in `records/decisions.md` |
| deleting the inbox | the user, once | the full list, one question, deleting is the default |
| each secret | the user | keep locally, or one of the safe homes of FIN-08 |
| checks beyond the agreed level | the user | the agent recommends with what it finds and its time (QUA-14) |
| a finding of the review not fixed | the user | written in the final report with the reason |
| the upload, its form, the repository's visibility | the user | only with explicit permission (GIT-10) |
| sending the standards feedback | the user | the full text shown first (REV-05) |
| everything else | the agent, by the rules | recorded as its decision |

## 5. Done

- **Done** only when every step of §2 is through, the gates are green at the agreed level on the final commit and the
  review's blocking findings are closed (REV-03). Whatever did not run is named: an architecture, a device, a pass.
- **The words:** what was built, what was proven, what was not run, and what the user decided to leave open. Never
  "production-ready", "bug-free", "secure" or "fully tested".
- **The feedback question** comes after the done message, never before it and never during the work (REV-05).

## 6. After the closing

The program keeps growing in extension cycles (PLN-18): each starts with the update check (REL-13) and ends with this
checklist again. In later cycles the records stay where the first closing put them; with GitHub they are local only,
so a new machine starts from `AGENTS.md` (DOC-11), which therefore carries every project decision.

## 7. Commands

| Command | Purpose |
| --- | --- |
| `scripts/finish check --no-tests` | the open items at a glance, at the start and before the done message |
| `scripts/finish blocks --remove --dry-run`, then without `--dry-run` | unused blocks out, with their files, packages and lock entries |
| `scripts/finish clean --apply` | the reference blocks and the template-only files out |
| `scripts/finish inbox --delete` | both inbox folders deleted, after the user's yes |
| `scripts/finish secrets` (host) | the entries of `.secrets/` for the talk with the user |
| `scripts/finish records --apply` | records out of Git for the GitHub variants |
| `scripts/gates full`, `scripts/gates mutation` | the proof of step 5 |
| `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` (or `release vX.Y.Z --confirm` when the project publishes) | the upload of local first, with permission |

## 8. Rules of this area

The binding text is in [rules-closing-milestone.md](references/rules-closing-milestone.md). Cite the IDs in plans,
commits and reports.

| ID | Rule in one sentence |
| --- | --- |
| FIN-01 | Every plan and plan addendum ends with the closing milestone and its checklist in a fixed order; changes before the proof |
| FIN-02 | The gates with the user's test package (`full`, and `mutation` of the changed files when the package has it) on every chosen architecture; what did not run named |
| FIN-03 | Every acceptance criterion with the test that names it and its result; one without a passing test is not met |
| FIN-04 | Code, documents, ADRs, specification, plan and `AGENTS.md` checked against each other; every inconsistency fixed |
| FIN-05 | Every document complete in both documentation languages, read side by side, terms from the glossary |
| FIN-06 | Dead files, unused packages and blocks, TODOs, the playground and plan suggestions removed; the stays/goes list |
| FIN-07 | The inbox worked through, indexed, deleted after one question |
| FIN-08 | Every secret listed and kept, moved to a safe home or deleted by the user's decision; gitleaks over the history |
| FIN-09 | The records complete and free of credentials; out of Git for the GitHub variants |
| FIN-10 | Local first uploads in the closing milestone with permission: full history or fresh start |
| FIN-11 | A rule review and an acceptance review over the whole project in a fresh context |
| FIN-12 | Final report, `AGENTS.md` and changelog before the done message; the feedback question after it |

Applied here as well: AUT-10, AUT-11, GIT-05, GIT-09 to GIT-11 (in `aquarium-workflow`); REV-01 to REV-05 (in
`aquarium-review`); QUA-10, QUA-14 (in `aquarium-testing`); PLN-15, PLN-18, PLN-20 (in `aquarium-planning`); BLK-04
(in `aquarium-architecture`); SET-03, SET-04, SET-08, SET-10 (in `aquarium-setup`); SEC-06, SEC-13 (in
`aquarium-security`); REL-03, REL-07, REL-08 (in `aquarium-release`); LIC-05 (in `aquarium-stack`); DOC-06, DOC-10,
DOC-11, DOC-14 (in `aquarium-documentation`); PRI-06 (in `aquarium-main`).

## 9. Traps

| Habit from elsewhere | Here |
| --- | --- |
| gates first, then tidy up | tidy up first; the gates prove what is shipped |
| the collected questions in the final report | asked at the start of the closing milestone; the answers are built |
| a list of inconsistencies in the report | each one fixed; only the user can leave one open |
| deleting a TODO comment to make `finish` quiet | the work it waits for done, or turned into a decided suggestion |
| `rm -r` on a block's folder | `scripts/finish blocks --remove`: files, workbench section, packages, lock entries together |
| "the docs look fine" | each pair of FIN-04 read side by side; the code says what is, the plan what was agreed |
| deleting `.secrets/` at the end | each entry with the user; emptied only once the replacement works |
| the gates from the last feature milestone | the gates on the head commit of the closing milestone, per architecture |
| "all 40 criteria pass" | a table criterion → test → result; the evidence, not the count |
| `git filter-repo` to hide the records | they leave Git by a commit; their history stays and holds nothing secret |
| `git push --tags` at the upload | the version tags by name; other local tags stay local |
| the feedback issue sent with the done message | shown in full after it, sent only with consent |

## 10. Never

- "Done" before every step of §2 is through, or a step skipped without the user's decision in the report.
- A check, a test or a gate weakened, or a finding argued away, to finish sooner (AUT-08).
- The inbox, a secret, a block the code uses or a suggestion removed without the user's word.
- A push, a repository, a tag on GitHub or a feedback issue without explicit permission (GIT-10, REV-05).
- A rewrite of Git history, a force push, or a tag moved after it was pushed.
- A secret, a password or personal data in the records, the final report or the standards feedback.
- A change to the Aquarium skills in the project (PRI-06).

## 11. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-closing-milestone.md](references/rules-closing-milestone.md) | the closing milestone: the binding rules FIN-01 to FIN-12 |
| [references/guide-checklist.md](references/guide-checklist.md) | steps 1–7: questions, clean-up, inbox and secrets, the consistency audit and the look back, gates, criteria, review |
| [references/guide-handover.md](references/guide-handover.md) | steps 8–12: final report, `AGENTS.md`, records, version, upload, done message, standards feedback |
| `aquarium-main` `assets/templates/` | `final-report.md`, `standards-feedback.md`, `standards-feedback-issue.md`, `inbox-index.md` |
| `aquarium-review` SKILL.md | the review of step 7 |
| `aquarium-security` guide-secrets.md | the safe homes for a secret (step 3) |
