# Git workflow (GIT)

How work is recorded in Git: milestone branches, one commit per step, merges, commit messages, the three working
variants and the resumable state after every step and milestone. Load this file when writing the plan, during the
build and in the closing milestone.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## GIT-01 Git is always mandatory

**Rule.** Every project uses Git, in every variant, including "local only".

**Why.** Milestones, step commits, reverts of deviations, the changelog and the resumable state all rest on Git.
Without it none of the guarantees in this rule set can be checked.

**Rejected alternatives.** "Git only when publishing": the history that makes work reviewable would be missing exactly
when it is needed.

**Applies when.** Always.

---

## GIT-02 The template commit is the base; never work on `main`

**Rule.** The repository starts with the template commit (SET-02); it is the base for branches. After that, nobody
works directly on `main`. `main` receives only milestone merges.

**Why.** A `main` that only moves by milestone merges is always in an approved state; every milestone can be reviewed
as one unit.

**Rejected alternatives.** "An empty first commit": the template commit already is the common base, and it records
which template version the project started from.

**Applies when.** Always.

---

## GIT-03 Milestone = branch

**Rule.** Every milestone gets its own branch from the current `main`, named `milestone/m<number>-<slug>`, for example
`milestone/m2-import`.

**Why.** One branch per milestone keeps unfinished work away from `main` and makes the milestone's changes visible as
one diff.

**Rejected alternatives.** "One branch per step": too many merges for no gain, because steps are already atomic
commits. "Trunk-based development on `main`": `main` would contain unapproved states.

**Applies when.** Build phase.

---

## GIT-04 Step = one atomic commit with green gates and updated docs

**Rule.** Every step is exactly one atomic commit; the plan cuts the steps so that this fits (PLN-10). A step is
committed only with green fast gates, enforced by the pre-commit hook, and only together with its tests, its
documentation in every required language (DOC-09) and the updated resumable state (GIT-12). Corrections are separate
commits (`fix: …`), and so is every refactoring (`refactor: …`), which never shares a commit with a change of behaviour
(QUA-15).

**Why.** One commit per step makes every step revertable and reviewable on its own, and the changelog reflects the
plan. Docs in the same commit keep them from falling behind the code.

**Rejected alternatives.** "Many small work-in-progress commits": the history no longer matches the plan, and
intermediate states do not pass the gates. "Docs in a later commit": they are then forgotten.

**Applies when.** Build phase.

---

## GIT-05 Functional check at the milestone

**Rule.** Before a milestone is merged, its functional check must be positive:

- all gates green (full gates, QUA-14),
- every acceptance criterion of the milestone proven by a test,
- the container builds, starts and answers `health` (smoke test),
- mutation testing of the changed files passed (`scripts/gates mutation`, QUA-11),
- reviews (REV-01) and own acceptance done as agreed in the working agreement (AUT-04),
- milestone report written and the resumable state reached (GIT-12).

**Why.** The merge into `main` is the moment the milestone is accepted. Everything that "done" means for a milestone
is checked at that one point.

**Rejected alternatives.** "Check only in the CI after merging": a red `main` blocks every next milestone.

**Applies when.** End of every milestone.

---

## GIT-06 Correction loop and when to stop

**Rule.** If the functional check is negative, the agent fixes and checks again. In interactive and guided mode it
stops after three unsuccessful rounds for the same finding, or as soon as the fix would change the plan, and reports
to the user. The milestone then stays incomplete and is not merged. Autonomous mode uses its escalation ladder instead
(AUT-06).

**Why.** Three rounds are enough to solve an ordinary problem; beyond that, the problem is not ordinary and the user
should know. A fix that changes the plan is a plan change, which the user approves.

**Rejected alternatives.** "Keep trying until it works": the agent loops and burns time without telling the user.

**Applies when.** Interactive and guided modes.

---

## GIT-07 Merge with `--no-ff`, then delete the branch

**Rule.** Only a positive functional check allows the merge: locally into `main` with `git merge --no-ff`, or on
GitHub through a pull request with the method "Create a merge commit" (GIT-09). Then the milestone branch is deleted,
locally and on GitHub.

**Why.** The merge commit groups the milestone in the history while keeping every step commit. Deleting the branch
loses nothing, because its commits are in `main`.

**Rejected alternatives.** Squash merge (destroys the step commits and the changelog built from them); fast-forward
merge (the milestone boundary disappears); keeping or archiving the branch (its history is already in `main`);
milestone tags (tags trigger releases and must match the version, REL-07).

**Applies when.** End of every milestone.

---

## GIT-08 Conventional Commits in English with a `Refs:` footer

**Rule.** Commit messages follow Conventional Commits, in English:

- subject `type(scope): summary` in the imperative, at most 72 characters,
- body with what and why,
- footer `Refs:` with the step and acceptance criteria IDs, for example `Refs: M2-S3, M2-S3-AC1`,
- playground commits use the type `chore(playground)` and are excluded from the changelog (PLN-20).

The merge commit reads `Merge milestone M2: <title>` and lists the acceptance criteria met.

**Why.** The changelog is generated from these messages (REL-08), and the `Refs:` footer connects every commit to the
plan.

**Rejected alternatives.** "Free-form messages": no changelog, no link to the plan. "Messages in the working
language": the history is read by agents and contributors of any language; English is the common ground.

**Applies when.** Every commit.

---

## GIT-09 Three working variants

**Rule.** The user chooses the variant in the mandatory item `permissions`:

| Variant | Flow |
| --- | --- |
| Local only | local Git, never GitHub; no push |
| Local first, then GitHub | everything local until the closing milestone; only the finished result goes up (FIN-10); from then on every further development also goes to the online repository, as in "full GitHub" |
| Full GitHub | local and online from the start: push the milestone branch, pull request, merge with "Create a merge commit" when the CI is green, then update the local `main` |

**Why.** Users differ in what they want to publish and when. All three variants use the same branch and commit
discipline, so switching from local to online changes nothing about how work is done.

**Rejected alternatives.** "GitHub for everyone": some programs are private and stay on one machine. "Local for
everyone": users who want CI and releases would lose them.

**Applies when.** Always.

---

## GIT-10 Push and publish only with permission

**Rule.** Push, release, registry upload and changes to repository settings happen only within what the mandatory item
`permissions` grants, and every first publication of something new needs the user's explicit go. Publishing is
irreversible (W4).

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
The last commit on the milestone branch already carries
the state that applies after the merge, because nothing is committed on `main` itself (GIT-02). In addition, every
milestone ends with its report in `records/reports/`, and every working session ends with its summary in
`records/sessions/`. Before the setup step nothing is committed yet: during planning the state lives in
`records/plan.md` and the session summary, which the setup step commits (SET-12).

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
