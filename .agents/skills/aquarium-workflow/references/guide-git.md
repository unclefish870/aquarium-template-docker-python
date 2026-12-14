# Git in practice

Writing the messages, working on `main` or on a milestone branch, correcting mistakes, and the milestone end in Git.
The binding rules are GIT-01 to GIT-13 in [rules-git-workflow.md](rules-git-workflow.md); the version number, the
changelog and the tag are in `aquarium-release`; the commands that lose work are in `aquarium-security` §9.

## 1. Writing a message (GIT-08)

**Find the type from the change, not from the work.** The question is what the commit does to the program:

| The commit | Type |
| --- | --- |
| users or the API can do something new | `feat` |
| something that was wrong now works | `fix` |
| the same behavior, another structure | `refactor` |
| the same behavior, measurably faster or smaller | `perf` |
| only `docs/`, the README, comments | `docs` |
| only tests | `test` |
| packages, the lock files, the Dockerfile, `targets.toml`, build scripts | `build` |
| the CI workflows | `ci` |
| configuration, tools, the setup, `records/` alone | `chore` |
| the version step | `chore(version)` |
| an experiment in `playground/` | `chore(playground)` |
| the undoing of an earlier commit | `revert` |

A step that adds a function with its tests and documents is one `feat`; the tests and documents do not make it
`test` or `docs`. A step that needed a new package first: the package can come in its own `build(deps):` commit
before the step, when it stands alone.

**The scope** is the module or area, the same word every time: look at `git log --format=%s | grep -o '^[a-z]*([a-z-]*)'
| sort | uniq -c` before inventing a new one.

**The subject** completes "If applied, this commit will …": `export a month as CSV`, not `CSV export added` or
`changes to export`. What changed for the user or the code's contract, never the file or the function.

**The body** only when the why is not obvious: the cause of a bug, a trade-off, a side effect someone will trip over.
Plain words, no filler, no list of what the diff shows:

```text
fix(import): keep the last row of a supplier file without a line break

The supplier ends its files without a newline; the reader dropped the
row it could not terminate.

Refs: M2-S1, M2-S1-AC3
```

Moving or renaming a tracked file: `git mv old new` stages both sides at once; after a plain `mv`, `git add -A`
before the commit, or the old path stays in the index.

Before the commit, read the message once against these questions: would the subject make sense in the changelog
next to the others? Does any word say "and"? (Then it is two commits.) Is anything in it a secret, a host name, a
local path? Is it the why, or the diff told again?

## 2. The three variants

The user chose the variant in the mandatory item `permissions` (GIT-09). The step commits are the same in each; only
where they go differs.

**Local only, and local first until the upload: everything on `main`.**

```bash
git switch main                       # once; there is no other branch
# … the step …
git add <files of the step>
git commit                            # the hook runs the fast gates and the "Current state" check
# … at the milestone end, after the version step (aquarium-release §3):
git tag -a v0.2.0 -m "M2: Invoices"
```

No branch, no push, no remote. A crash loses nothing that was committed.

**Full GitHub, and local first after the upload: a branch per milestone (GIT-03).**

```bash
git switch main && git pull --ff-only
git switch -c milestone/m2-invoices
# … every step: commit on the branch; push it when `permissions` allows pushing:
git push -u origin milestone/m2-invoices
```

Nothing is ever committed on `main` itself; the session summary and an extra fix go on the branch of the current
milestone. Between two milestones, the next branch is opened first.

## 3. The milestone end in Git

After the positive functional check (GIT-05) and the version step (`aquarium-release` §3), which is the last commit:

**Without GitHub:** the annotated tag on that commit, as above. `git log --oneline --decorate -3` shows it.

**With GitHub (GIT-07):**

```bash
git push origin milestone/m2-invoices
gh pr create --base main --head milestone/m2-invoices \
  --title "M2: Invoices" --body-file <file with the criteria met and the report's link>
gh pr checks --watch                   # the CI must be green
gh pr merge --merge --subject "Merge milestone M2: Invoices" --body-file <same file> --delete-branch
git switch main && git pull --ff-only
git tag -a v0.2.0 -m "M2: Invoices"   # on the merge commit, now the tip of main
git push origin v0.2.0
git branch -d milestone/m2-invoices    # if it is still there; -d refuses unmerged work
```

When the user merges on GitHub instead, the agent deletes the branch afterward all the same:
`git push origin --delete milestone/m2-invoices` if it is still on GitHub, then `git switch main`, `git pull
--ff-only` and `git branch -d milestone/m2-invoices`. Every merged branch goes, a fix branch as well (GIT-09).

Always "Create a merge commit" (`--merge`), never squash or rebase: the step commits stay, and the merge commit
groups them. The merge is done by whom the working agreement says (agent, after the user's review, or the user).
A push, a pull request and the tag's push are within what `permissions` grants; the first publication of something
new waits for the user's explicit go (GIT-10). Pushing a tag publishes nothing; a release is a separate decision in
`aquarium-release` §6.

**Branch protection (GIT-11)**, once, after the user's permission, as soon as the history is on GitHub:

```bash
gh repo edit --enable-merge-commit --enable-squash-merge=false --enable-rebase-merge=false --delete-branch-on-merge
gh api -X PUT repos/<owner>/<repo>/branches/main/protection --input protection.json
```

with `protection.json` requiring a pull request and the CI's status checks on `main`. For a private repository
without a paid plan GitHub refuses the second command; the workflow then holds by discipline, and the milestone
report names the gap.

## 4. Correcting mistakes

| The mistake | Not pushed yet | Already pushed |
| --- | --- | --- |
| the message of the last commit is wrong | `git commit --amend` (the hook compares "Current state" with the commit before) | it stays; the next commit is right |
| a file is missing in the last commit | `git add <file>`, `git commit --amend --no-edit` | a new commit `fix: …` |
| a step's commit is wrong in substance | a new `fix: …` commit with its test (GIT-04) | the same |
| a whole commit must go | `git revert <hash>`, the body says why | the same; never `reset` of pushed history |
| a deviation turns out wrong (autonomous mode) | `git revert` of its own commits; the ADR gets `Status: rejected` | the same |
| a secret was committed | stop; tell the user; the secret is replaced at its service, because history keeps it (`aquarium-security` §4) | the same; a rewrite of the history is the user's decision, never the agent's |
| commits on the wrong branch, not pushed | `git switch -c <right branch>` keeps them; the user is told before anything is moved | the user decides |

`git reset --hard`, `git checkout .`, `git restore .`, `git clean -fd` and `git branch -D` lose work: never on
changes the agent did not make, and on its own only after saying what goes (`aquarium-security` §9). Interactive Git
(`rebase -i`, `add -p`) is not used: agents cannot answer its prompts, and it hides what was changed.

## 5. Reading the history

| Question | Command |
| --- | --- |
| what happened in this milestone | `git log --oneline v0.1.0..HEAD` (or since the template commit) |
| which commits belong to a step | `git log --oneline --grep "Refs: M2-S3"` |
| which commit proves a criterion | `git log --oneline --grep "M2-S3-AC1"` and `git grep -n "M2-S3-AC1" tests frontend/tests` |
| what the last version was | `git describe --tags --abbrev=0` |
| what changed since the last green check | `scripts/gates check` knows it; by hand `git diff --stat` |
