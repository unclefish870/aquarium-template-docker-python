# Closing milestone (FIN)

The closing milestone is the large final check before every "done": everything is cleaned up, checked and made
consistent. Load this file together with `review.md`, `documentation.md`, `git-workflow.md` and `security.md`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## FIN-01 Every "done" is preceded by the closing milestone

**Rule.** The last milestone of every plan and of every plan addendum (PLN-18) is a small closing milestone with a
fixed checklist. The agent reports the program as done only after it has passed. Nothing is "almost done": every
inconsistency, contradiction and leftover found is fixed.

The checklist runs in this order:

1. Full gates on every architecture (FIN-02).
2. Every acceptance criterion proven (FIN-03).
3. Consistency audit (FIN-04) and completeness in every documentation language (FIN-05).
4. Clean-up (FIN-06).
5. Inbox (FIN-07) and secrets (FIN-08).
6. Independent review of the whole project (FIN-11).
7. Final report, changelog, `AGENTS.md` (FIN-12).
8. Records out of Git and upload, depending on the variant (FIN-09, FIN-10).
9. Done message, then the feedback question (FIN-12, REV-05).

**Why.** Milestones check their own work; nobody checks how the pieces fit together unless a step is planned for it. A
fixed checklist makes the final state of every Aquarium project equally complete.

**Rejected alternatives.** "The last feature milestone is the closing check": its scope is its own features, not the
whole project. "Check informally before saying done": informal checks skip the tedious parts, which are the ones that
matter.

**Applies when.** End of every plan and every extension cycle.

---

## FIN-02 Full gates on every architecture

**Rule.** All gates run in full (QUA-14): `scripts/gates full` and mutation testing across all modules
(`scripts/gates mutation --all`), the security gate (SEC-13), the license audit (LIC-05), and for every chosen
architecture the image build, a start and the `health` command, plus the end-to-end tests in the container. Whatever
could not be run is named explicitly (REV-03).

**Why.** Milestones run mutation testing only for changed files and may build one architecture locally. The release
state must be proven for everything that will be shipped.

**Rejected alternatives.** "The CI ran green at the last milestone": the last milestone did not run everything.

**Applies when.** Closing milestone.

---

## FIN-03 Every acceptance criterion proven

**Rule.** For every acceptance criterion ID in the plan, the agent lists the test that names it and its result. Every
function in `docs/functional-spec.md` has its acceptance criteria. A criterion without a passing test is not met and
is named in the final report.

**Why.** "Done" means "does what was agreed". The ID chain from plan to test is the evidence.

**Rejected alternatives.** "Spot-check the important criteria": the unimportant-looking ones are where gaps hide.

**Applies when.** Closing milestone.

---

## FIN-04 Consistency audit: code, documents, ADRs, `AGENTS.md`

**Rule.** The agent checks against each other: code and documentation, the documents among themselves, ADRs and code,
the functional specification and the code, the plan and the result, `AGENTS.md` and the actual state. Every
inconsistency, contradiction and outdated statement is fixed, not listed.

**Why.** Documents written over many milestones drift apart even when each step was correct. The automatic drift tests
(DOC-10) catch names and keys; contradictions in content need a reader.

**Rejected alternatives.** "Rely on the drift tests": they check presence, not meaning.

**Applies when.** Closing milestone.

---

## FIN-05 Completeness in every documentation language

**Rule.** If English and German are documentation languages, every human-readable document is complete in both, with
the same structure (DOC-06). The agent reads both parts side by side, beyond the automatic test, and checks
terms against `docs/glossary.md`. `CHANGELOG.md` has every version in both parts.

**Why.** The automatic test checks the structure; only reading shows a German part that says less than the English
one.

**Rejected alternatives.** "The test is enough": a translation can match the headings and still be incomplete.

**Applies when.** Closing milestone, English and German as documentation languages.

---

## FIN-06 Clean-up: dead files, unused dependencies and blocks, TODOs

**Rule.** The agent removes:

- dead files and code nobody uses,
- unused dependencies in `pyproject.toml` and `frontend/package.json` (removed with uv and npm, so that the lock files
  follow) and unused entries in `targets.toml`,
- building blocks that turned out to be unused (with `scripts/prune`, BLK-04), with their workbench sections and
  packages,
- `TODO`, `FIXME` and commented-out code,
- the playground: `playground/` is empty or missing, and every topic's result is in the records or an ADR (PLN-20),
- suggestions in `records/plan.md`: each one is decided, implemented or rejected, and moves to the decisions; none
  stays in the plan.

The banner `src/app/banner.txt` shows the program's name, no longer the template's picture (SET-10).

`scripts/finish check` finds what is left of this list in one run (unused and missing blocks, blocks the code uses but
the plan does not keep, the purpose table, the structural tests, leftovers of the template, TODO and FIXME comments,
suggestions left in the plan, the playground, the inbox, the records); `scripts/finish blocks --remove` and
`scripts/finish clean --apply` remove through `scripts/prune`, never a block the code still uses.

What stays and what goes is fixed:

| Stays | Goes |
| --- | --- |
| the base of the package with code, tests and gates, and the building blocks the program uses | unused building blocks, the example module, template-only files |
| `AGENTS.md`, the pointer files and the skill `aquarium` (needed for every later extension and for `update_standards`) | `inbox/` and `inbox/processed/` (FIN-07), `playground/` |
| `docs/`, `LICENSE`, `THIRD_PARTY_NOTICES.md` with Aquarium as a third-party component (LIC-05) | `records/` from Git, by the Git variant (FIN-09) |
| the entries in `targets.toml` and the lock files | |

**Why.** Every leftover is something the next agent or the next maintainer has to understand first.

**Rejected alternatives.** "Clean up in the next extension": leftovers are cheapest to remove while the context is
fresh.

**Applies when.** Closing milestone.

---

## FIN-07 Inbox: incorporated, deleted after one question

**Rule.** Every item in `inbox/` and `inbox/processed/` is either incorporated or marked as not relevant in
`records/inbox-index.md` (PLN-15). Then the agent shows the list and asks once whether everything may be deleted;
deleting is the default. Items the user wants to keep are moved out of the project by the user, then both folders are
deleted. `scripts/finish inbox` lists both folders against `records/inbox-index.md`; after the user's answer,
`scripts/finish inbox --delete` deletes them, and refuses while an item is waiting or not in the index.

**Why.** The inbox often contains personal material and has no place in a finished program. One question protects the
user's only copy without turning the clean-up into a negotiation.

**Rejected alternatives.** "Delete the inbox without asking": it may hold the user's only copy. "Ask item by item":
long lists make the question meaningless.

**Applies when.** Closing milestone.
---

## FIN-08 Secrets: list, keep locally or migrate safely

**Rule.** The agent lists every entry in `.secrets/` (SEC-06) and clarifies with the user whether it is still needed.
Nothing that is needed is simply deleted.

- **Local only:** needed entries stay (tolerated); unneeded ones are deleted only with consent.
- **With GitHub:** for each needed entry the agent offers safe alternatives, and the user chooses:
  a) a secret file outside the repository, mounted as a Docker secret (recommended),
  b) a password manager,
  c) a masked variable in the NAS interface,
  d) encrypted in the repository with SOPS and age.

  The agent transfers an entry only after consent, and empties `.secrets/` only once the replacement is confirmed
  working. CI secrets go into GitHub Actions secrets (`gh secret set`, only with permission).

Finally gitleaks scans the whole Git history. `scripts/finish secrets` lists the entries with their mode and ignore
entries and reports any secret value that leaked into a file, never the value itself (the frame of a key file, such as
the armour of a PEM key, is no secret); it runs on the host with its `python3` (3.9 or newer, only the standard
library), because the dev container does not see `.secrets/` (SEC-06).

**Why.** Secrets left in a working folder outlive the project's attention; secrets deleted too early break the
program. The procedure moves each one to a safe, working home.

**Rejected alternatives.** "Delete `.secrets/` at the end": the running program may still need them. "Leave them where
they are": with GitHub, a later mistake could publish them.

**Applies when.** Closing milestone.

---

## FIN-09 Records: complete; remove from Git per variant

**Rule.** The records (DOC-02) are complete: session summaries, decisions, reviews, reports. Then, depending on
`permissions`:

| Variant | `records/` |
| --- | --- |
| Local only | stays in Git |
| Local first, then GitHub | removed from Git before the upload (`git rm -r --cached records/`, entry in `.gitignore`) |
| Full GitHub | removed from Git and therefore deleted on GitHub |

In both GitHub variants the folder stays locally, outside Git. That `records/` stays visible in the Git history is
explicitly accepted; therefore the records never contain passwords, tokens or personal data, which the agent checks
before removing them. `scripts/finish records` checks completeness and credentials; `scripts/finish records --apply`
removes the folder from Git and adds it to `.gitignore` where the variant asks for it.

**Why.** The records explain how the program came about; they are valuable for the user and for agents, but they are
not part of the published program.

**Rejected alternatives.** "Rewrite history to remove the records": force-pushing and rewriting history are on the
block list (AUT-08), and the records contain nothing that needs hiding.

**Applies when.** Closing milestone of the first finished program; in later cycles only for "local only" (the folder
is already out of Git otherwise).

---

## FIN-10 Upload to GitHub per variant

**Rule.** For "local first, then GitHub" the upload happens in the closing milestone, only with permission:

1. Archived files outside the small zone move to the project's own toolchain release or, in the large zones, to their
   source (SET-07, REL-03); the base image and uv are mirrored into the project's registry: `scripts/mirror_images
   --confirm` points the mirrors at it, copies the images by digest and sets `[toolchain] images = "registry"`
   (SET-08).
2. Upload as chosen in planning (`permissions`, follow-up question):
   - **Full history:** push `main` with its complete history. Possible only if no file in the history ever exceeded
     GitHub's limit of 100 MiB; otherwise only the fresh start is offered.
   - **Fresh start:** the complete history is kept locally in the branch `archive/local-history`; the final state is
     pushed as the first commit of the online repository.
3. From then on every further development also goes to the online repository (GIT-09), with branch protection
   (GIT-11).

For "full GitHub" the closing milestone is merged through its pull request like every other milestone.

**Why.** "Local first" users want to publish a finished result. The two upload forms let them choose between a
complete history and a clean start, without losing either locally.

**Rejected alternatives.** "Always push the full history": some users do not want their experiments public. "Always
start fresh": others want the history; both choices are legitimate.

**Applies when.** Closing milestone, variant "local first, then GitHub".

---

## FIN-11 Independent review of the whole project

**Rule.** A rule review and an acceptance review (REV-01) run over the whole project, not just the last milestone, in
a fresh context (REV-02). Every finding is fixed or justified in the final report.

**Why.** Milestone reviews see their milestone. Patterns that drifted across milestones are only visible from the
whole.

**Rejected alternatives.** "The milestone reviews add up to a project review": they never looked at the connections
between milestones.

**Applies when.** Closing milestone.

---

## FIN-12 Final report, changelog, `AGENTS.md`, feedback question

**Rule.** Before the done message:

- the final report in `records/reports/`, in the order of REV-04 (deviation log first),
- `CHANGELOG.md` complete, in every documentation language (DOC-06),
- `AGENTS.md` updated: project decisions, deviations, project rules, current state,
- the collected questions from autonomous mode asked (AUT-10).

After the done message the agent asks the feedback question (REV-05).

**Why.** The final report is what the user reads to accept the program; `AGENTS.md` is what the next agent reads to
continue it. Both must describe the finished state.

**Rejected alternatives.** "Report done and write the report afterwards": the report is part of the result.

**Applies when.** Closing milestone.
