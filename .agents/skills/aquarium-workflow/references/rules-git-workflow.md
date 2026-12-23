# Git workflow (GIT)

How work is recorded in Git: one commit per step, a version at the end of every milestone, milestone branches and
merges only with GitHub, commit messages, the three working variants, the resumable state after every step and
milestone, and the fix of a red run outside an open branch. Load this file when writing the plan, during the
build and in the closing milestone.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## GIT-01 Git is always mandatory

**Rule.** Every project uses Git, in every variant, including "local only".

**Why.** Milestones, step commits, reverts of deviations, the changelog and the resumable state all rest on Git.
Without it none of the guarantees in this rule set can be checked.

**Rejected alternatives.** "Git only when publishing": the history that makes work reviewable would be missing exactly
when it is needed.

---

## GIT-02 The template commit is the base; where the work happens

**Rule.** The repository starts with the template commit (SET-02). Where the work happens depends on the variant
(GIT-09):

| Variant | Where the agent works |
| --- | --- |
| Local only, and local first until the upload | directly on `main`: one commit per step (GIT-04), a version at the end of every milestone (GIT-07) |
| Full GitHub, and local first after the upload | on a branch per milestone (GIT-03); `main` receives only milestone merges |

**Why.** On one machine without a second person, a branch adds merges and nothing else: the step commits keep every
step revertable, and the version tag at the milestone end marks every approved state. On GitHub, branches and pull
requests let the CI and the branch protection check a milestone before it reaches `main`.

**Rejected alternatives.** "An empty first commit": the template commit already is the common base, and it records
which template version the project started from. "Branches for every project": work done alone and locally gains
nothing from them. "Work on `main` also on GitHub": every push would reach `main` before the CI has checked it.

---

## GIT-03 With GitHub: milestone = branch

**Rule.** With GitHub (full GitHub, and local first after the upload), every milestone gets its own branch from the
current `main`, named `milestone/m<number>-<slug>`, for example `milestone/m2-import`. Without GitHub there are no
branches (GIT-02).

**Why.** One branch per milestone keeps unfinished work away from the `main` others see and checks, and makes the
milestone's changes visible as one pull request.

**Rejected alternatives.** "One branch per step": too many merges for no gain, because steps are already atomic
commits. "Trunk-based development on `main` with GitHub": `main` would contain states the CI has not checked.

**Applies when.** Build phase with GitHub.

---

## GIT-04 Step = one atomic commit with green gates and updated docs

**Rule.** Every step is exactly one atomic commit; the plan cuts the steps so that this fits (PLN-10). A step is
committed only after a green `scripts/gates check` and with green fast gates, enforced by the pre-commit hook (QUA-14),
and only together with its tests, its
documentation in every required language (DOC-09) and the updated resumable state (GIT-12). Corrections are separate
commits (`fix: …`), and so is every refactoring (`refactor: …`), which never shares a commit with a change of behavior
(QUA-15). A hook is never bypassed: no `--no-verify`, no other `core.hooksPath`, no `SKIP=`; a red hook is fixed at its
cause, and only the user may decide otherwise for one commit (QUA-14, AUT-08).

**Why.** One commit per step makes every step revertable and reviewable on its own, and the changelog reflects the
plan. Docs in the same commit keep them from falling behind the code.

**Rejected alternatives.** "Many small work-in-progress commits": the history no longer matches the plan, and
intermediate states do not pass the gates. "Docs in a later commit": they are then forgotten. "`--no-verify` when the
hook is slow or red": the commit then carries what the gates would have stopped.

**Applies when.** Build phase.

---

## GIT-05 Functional check at the milestone

**Rule.** Before a milestone is closed (its version, and with GitHub its merge, GIT-07), its functional check must be
positive:

- the gates of a milestone end green: `scripts/gates verify`, and mutation testing of the changed files
  (`scripts/gates mutation`, QUA-11) when the test package in `config/build/gates.toml` has it (QUA-14); in the closing
  milestone `scripts/gates full` (FIN-02); what could not run on this machine is named in the milestone report,
- every acceptance criterion of the milestone proven by a test,
- the container builds, starts and answers `health` (smoke test; `verify` runs it when the change since its last green
  run reaches the image),
- reviews (REV-01) and user acceptance done as agreed in the working agreement (AUT-04),
- milestone report written and the resumable state reached (GIT-12).

**Why.** The end of a milestone is the moment it is accepted. Everything that "done" means for a milestone is checked
at that one point.

**Rejected alternatives.** "Check only in the CI after merging": a red `main` blocks every next milestone.

**Applies when.** End of every milestone.

---

## GIT-06 Correction loop and when to stop

**Rule.** If the functional check is negative, the agent fixes and checks again. In guided and expert mode it
stops after three unsuccessful rounds for the same finding, or as soon as the fix would change the plan, and reports
to the user. The milestone then stays incomplete: no version, no merge. Autonomous mode uses its escalation ladder instead
(AUT-06).

**Why.** Three rounds are enough to solve an ordinary problem; beyond that, the problem is not ordinary and the user
should know. A fix that changes the plan is a plan change, which the user approves.

**Rejected alternatives.** "Keep trying until it works": the agent loops and burns time without telling the user.

**Applies when.** Guided and expert modes.

---

## GIT-07 Milestone end: the version, and with GitHub the merge

**Rule.** Only a positive functional check (GIT-05) closes a milestone:

1. **The version step** is the milestone's last commit: the next version by REL-08 in `pyproject.toml`, its entry in
   `CHANGELOG.md` and "Current state" (GIT-12), as `chore(version): set version X.Y.Z`. A milestone with only
   `chore(playground)` commits gets no version.
2. **Without GitHub:** the annotated tag on that commit on `main`: `git tag -a vX.Y.Z -m "M2: <milestone title>"`.
3. **With GitHub:** the branch through a pull request with the method "Create a merge commit" (GIT-09), then the
   annotated tag on the merge commit; the milestone branch is deleted, locally and on GitHub. The tag is pushed with
   the branch (GIT-10); pushing a tag publishes nothing (REL-07). Whoever merges, the agent then deletes the branch on
   GitHub, if the merge left it there, and locally (GIT-09).

**Why.** A version per milestone makes every approved state findable and comparable by its number, also for a user
who never publishes. The merge commit groups a milestone on GitHub while keeping every step commit; locally the tag
marks the boundary. Deleting the branch loses nothing, because its commits are in `main`.

**Rejected alternatives.** Squash merge (destroys the step commits and the changelog built from them); fast-forward
merge (the milestone boundary disappears); keeping or archiving the branch (its history is already in `main`);
"a version only on request": the history loses its fixed points exactly where nobody asked; "tags only for
releases": a project that never publishes would have no versions.

**Applies when.** End of every milestone.

---

## GIT-08 Commit messages: Conventional Commits, 50/72, English, with a `Refs:` footer

**Rule.** Every commit message follows Conventional Commits and the 50/72 rule, in English. It is short, standardized
and says enough to understand the change without narrating the diff or giving away internals.

```text
<type>(<scope>): <subject>

[body, only when needed]

Refs: M2-S3, M2-S3-AC1
[BREAKING CHANGE: …]
[Closes #42]
```

**Subject.**

- The imperative: it completes "If applied, this commit will …": `add`, `fix`, `remove`, `update`, `prevent`; never
  `added`, `fixes`, `updating`.
- Lowercase after the colon, no period at the end.
- At most 50 characters as the target, 72 as the hard limit.
- What changed, at the level of function: no file, function or variable names, no implementation details.

**Types**, exactly these:

| Type | For |
| --- | --- |
| `feat` | a new function for users or the API |
| `fix` | a bug fix |
| `refactor` | restructuring without a change of behavior (QUA-15) |
| `perf` | a performance improvement without a change of behavior |
| `docs` | documentation or comments only |
| `test` | tests added, changed or fixed |
| `build` | dependencies, the image, the build scripts |
| `ci` | the CI workflows and their scripts |
| `chore` | upkeep, configuration, tooling without a change to the program's code; `chore(playground)` for the playground, left out of the changelog (PLN-20) |
| `revert` | the revert of an earlier commit; the body names it |

**Scope**, optional: one short lowercase noun for the area, kept the same across the project: a module (`invoices`),
or `api`, `cli`, `db`, `ui`, `auth`, `jobs`, `deps`, `docs`. No scope when the change spans many areas.

**Body**, only when needed. A small, clear commit has none. Otherwise: one blank line after the subject, lines wrapped
at 72 characters, and only the why: the motivation, the cause, the trade-off, a side effect worth knowing. Never the
how; the diff shows it. One or two short sentences, or up to four short bullet points.

**Footer.** `Refs:` with the IDs of the step and its acceptance criteria on every commit of a step (`Refs: M2-S3,
M2-S3-AC1`). A breaking change gets `!` after type or scope (`feat(api)!: …`) and a footer `BREAKING CHANGE:` that
says what users must change; it makes the next release a major one, in 0.x a minor one (REL-08). Issues as `Closes #42` or `Refs #18`.

**Not too much, not too little.**

- Never vague: `fix: bug`, `chore: updates`, `refactor: cleanup`.
- Never the diff told again: names of variables, line edits, exact parameter values, unless the value is the change
  of the contract itself.
- Never secrets, tokens, local paths, host names, internal jargon without context or plans for later.
- One logical change per commit (GIT-04): a subject that needs "and" is two commits.

**Examples.**

```text
chore(deps): pin runtime packages and update the lock file

Refs: M3-S2
```

```text
fix(db): prevent lock timeouts under concurrent writes

Retry transient lock errors so that bursts of writes from several
workers no longer fail.

Refs: M4-S1, M4-S1-AC2
```

```text
feat(config)!: require an explicit schema version in settings

Reject settings without a version at start, so that a wrong migration
cannot pass unnoticed.

Refs: M5-S3, M5-S3-AC1
BREAKING CHANGE: exported settings need a top-level schema_version.
```

Wrong:

```text
fix: fixed issue                                     ← vague, past tense
fix(db): change timeout in writer.py from 5 to 15    ← tells the diff, names a file
feat(API): Added new endpoint for exporting data.    ← past tense, uppercase scope, period
```

The version step of a milestone reads `chore(version): set version X.Y.Z` (GIT-07). With GitHub, the merge commit of a
milestone reads `Merge milestone M2: <title>` and lists the acceptance criteria met.
The `commit-msg` hook checks the form (`scripts/commit_message.py`, the standard library only, with the host's
`python3` of 3.9 or newer, else in the dev container): the type, a scope in lowercase, a subject of at most 72
characters that starts in lowercase and does not end with a period, the blank line, body lines of at most 72 characters.
A merge commit and the message `git revert` writes (`Revert "…"`, its body then says why) pass as they are. What the
message says stays the agent's, and the review reads it (REV-02).

**Why.** The changelog is generated from these messages (REL-08), the type decides the next version, and the `Refs:`
footer connects every commit to the plan. A fixed form lets a person and an agent read the history in seconds: the
subject says what, the body why, the footer where it belongs.

**Rejected alternatives.** "Free-form messages": no changelog, no version from the history, no link to the plan.
"Messages in the working language": the history is read by agents and contributors of any language; English is the
common ground. "A body on every commit": small commits get filler that repeats the subject. "The how in the body": it
duplicates the diff and goes stale. "A package such as commitlint": a Node tool and its configuration for a check of a
few lines; the project's own script needs nothing.

**Applies when.** Every commit.

---

## GIT-09 Three working variants

**Rule.** The user chooses the variant in the mandatory item `permissions`:

| Variant | Flow |
| --- | --- |
| Local only | local Git on `main`, never GitHub; no push |
| Local first, then GitHub | as local only until the closing milestone; then the finished result goes up (FIN-10), and from then on every further development works as in "full GitHub" |
| Full GitHub | local and online from the start: push the milestone branch, pull request, merge with "Create a merge commit" when the CI is green, then update the local `main` and tag it |

**Every branch is deleted after its merge.** With GitHub, as soon as a branch is merged (a milestone branch, a fix
branch of GIT-13 or any other), the agent deletes it on GitHub and locally, also when the user merged it:
`git push origin --delete <branch>` when the merge left it on GitHub, then `git switch main`, `git pull --ff-only`
and `git branch -d <branch>`. Its commits are in `main`; a branch left behind only hides which work is still open.

Whether versions are also published (releases, pre-releases, the image in `ghcr.io`) is a separate choice in
`permissions`, only with GitHub (REL-07, REL-08). Every variant has the same step commits and the same versions.

**Why.** Users differ in what they want to publish and when. The step commits and the versions are the same in every
variant, so the history reads the same; only the way to `main` differs.

**Rejected alternatives.** "GitHub for everyone": some programs are private and stay on one machine. "Local for
everyone": users who want CI and releases would lose them. "Delete merged branches now and then": they pile up, and
nobody can tell any more which of them still carry open work.

---

## GIT-10 Push and publish only with permission

**Rule.** Push, release, registry upload and changes to repository settings happen only within what the mandatory item
`permissions` grants, and every first publication of something new needs the user's explicit go. Publishing is
irreversible (W4). The user may give a standing go for one kind of step in a scope they name (for example every
release of the private project, or bug reports to the template's issue); the agent writes it with its scope into
`AGENTS.md`, section "Project rules", keeps to that scope, and drops it when the user takes it back.

**Why.** Once something is public, it can be copied, cached and indexed; deleting it later does not undo that.

**Rejected alternatives.** "Push automatically after every merge": the user loses the moment to decide.

**Applies when.** Every push, release or publication.

---

## GIT-11 Branch protection on GitHub

**Rule.** As soon as the whole history is on GitHub (full GitHub, or after the upload of "local first"), `main` is
protected: changes only through pull requests with a merge commit (no squash), and only with a green CI. The agent
sets the protection with `gh` after the user's permission. Branch protection for private repositories needs a paid
GitHub plan; without it the agent follows the workflow by discipline and names the gap in the report (REV-03).

**Why.** Protection makes the workflow binding for every agent and every person, including on days when someone is in
a hurry.

**Rejected alternatives.** "Rely on the workflow rules alone": one direct push breaks the guarantee that `main` is
always approved.

**Applies when.** Repositories on GitHub.

---

## GIT-12 Every step and every milestone ends in a resumable state

**Rule.** Before the commit of every step and at the end of every milestone, in every mode including autonomous mode,
the agent:

- updates `AGENTS.md`, section "Current state": milestone, step, what is done, what comes next, open points,
- brings the documentation in line with the work and checks it for contradictions,
- leaves nothing half-finished without a note.

The resumable state is part of the step's commit (GIT-04). In a configured project, the pre-commit hook
(`scripts/current_state.py`) enforces that `AGENTS.md` "Current state" keeps its fields and that every commit updates
it, a correction (`fix: …`) as well; `git commit --amend` compares with the commit before the amended one. Not checked
are the first commit, a commit during a merge, rebase, cherry-pick or revert, and a commit that touches only
`playground/` or `records/` (the session summary, for one). The gates check only the section's form, because they make
no commit, and so does a structural test (DOC-11, QUA-13).
The version step is the milestone's last commit and carries the state that applies after it (GIT-07); with GitHub it
is the last commit on the milestone branch, because nothing is committed on `main` itself there (GIT-02). In addition, every
milestone ends with its report in `records/reports/`, and every working session ends with its summary in
`records/sessions/`. Before the setup step nothing is committed yet: during planning the state lives in
`records/plan.md` and the session summary, which the setup step commits (SET-12). The one exception is way A of a
conversion: the template-owned files and the planning so far are committed once in the existing repository, so that
the next session there finds them (CNV-01).

The measure: the user can stop after any step. A new session the next day, without any prior knowledge, finds the
right place to continue instead of starting from zero; after a crash, work resumes cleanly from the last step or
milestone.

**Why.** Sessions end, context windows fill up, tools crash, and users switch between AI tools. A project that can
only be continued by the session that started it is fragile. A state updated only per milestone loses every step done
since then.

**Rejected alternatives.** "Rely on the chat history": it belongs to one tool and one session. "Update the state only
at the end of each milestone": an interruption in the middle of a milestone loses the thread. "Update the state in a
separate commit": a crash between the two commits leaves a state that does not match the code.

**Applies when.** Every step, every milestone and every session.

---

## GIT-13 A red run outside an open branch is fixed at once

**Rule.** When `scripts/gates verify`, `full`, `mutation` or any other run of the tests turns red while no branch
of the work is open (after a milestone end, after an update, or a run the user asked for), the agent fixes it at once
and does not leave it for a later milestone:

| Variant | The way of the fix |
| --- | --- |
| Local only, and local first until the upload | directly on `main`, without a branch: fix the cause, run the red stage again, then the run that was red; when everything is green, one commit `fix: …` (GIT-04, GIT-08) |
| Full GitHub, and local first after the upload | at once a branch `fix/<slug>` from the current `main`, for example `fix/backup-timeout`; fix the cause there, run the red stage again, then the run that was red; when everything is green, one commit `fix: …`, push, pull request, merge with "Create a merge commit" when the CI is green, then the branch is deleted on GitHub and locally (GIT-09) |

A run that turns red on an open branch (a milestone branch, or a fix branch that is still open) is fixed on that
branch, by the correction loop (GIT-06) or the escalation ladder (AUT-06). The fix gets no version of its own: the next
version takes it in (REL-08). Commits, pushes and merges follow the working agreement and `permissions` like every
other change (AUT-04, GIT-10).

**Why.** A red run on `main` means that the state everybody builds on is broken. Fixed at once, the cause is still
fresh and the next milestone, update or release starts from a green `main`; left for later, the next work is built on
the error and hides it. On GitHub the fix goes the way every other change goes, so the CI checks it before it reaches
`main`.

**Rejected alternatives.** "Note it and fix it in the next milestone": the next milestone starts on a red base, and
its own failures can no longer be told apart from the old one. "Fix it on `main` also with GitHub": the fix would reach
`main` before the CI has checked it (GIT-02). "A fix branch also without GitHub": on one machine it adds a merge and
nothing else (GIT-02).

**Applies when.** Every red run of the tests while no branch of the work is open.
