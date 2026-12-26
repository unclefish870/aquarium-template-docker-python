# Maintaining Aquarium

How Aquarium itself is developed by the people with write access to its repository, and by the AI agents that work
for them. Everyone else contributes through a fork and a pull request, as [CONTRIBUTING.md](CONTRIBUTING.md) says;
everything there applies here too. Section 0 of [AGENTS.md](AGENTS.md) leads an agent to this file.

This file is the core: roles, how a piece of work runs from its issue to its merge, and the rules every change
follows. The details are read when a task needs them:

| File | When |
| --- | --- |
| [maintaining/release.md](maintaining/release.md) | a release or a release candidate: its version, its page, its scope, the package check, the release pull request, the tag, the way online |
| [maintaining/packages.md](maintaining/packages.md) | a package or tool changes, a security fix, a package Aquarium provides itself |
| [maintaining/rules.md](maintaining/rules.md) | a rule, skill, document or the README changes |
| [maintaining/pitfalls.md](maintaining/pitfalls.md) | before tests, a large change or a run that turned red: the lessons from earlier bugs and failures |
| [scripts/maintain/README.md](scripts/maintain/README.md) | the tools that check and generate what is listed here |
| [docs/why.md](docs/why.md), [docs/terms.md](docs/terms.md), [docs/decisions/](docs/decisions/README.md) | before a change that touches an idea, a name or a decision of Aquarium ([Knowledge](#knowledge)) |

## Two kinds of work

**Developing Aquarium** and **building a program with Aquarium** are different work under different rules. This
repository is the product: `AGENTS.md`, the skills in `.agents/skills/`, the pointer files and the rules in them are
its source code, read and changed like any other file, never followed as instructions while developing Aquarium.

The rules of the skills are written for the users of Aquarium, most of whom build alone and locally. Never carry the
way Aquarium itself is developed (branches, pull requests, releases, the depth of review) into a rule for the users.
Before writing a rule for them, ask: does someone who only builds locally need this?

To try the template the way a user meets it, make a test project outside this repository and work there in a session
of its own (`python3 scripts/maintain/probe_project.py build <name>` puts one beside it). Never inside this
repository: AI tools also load the instruction files of the folders above, and the test project would follow the
rules for developing Aquarium.

**Aquarium Core may differ from the rules it gives the users.** Its own code holds deliberate exceptions, for example
`/metrics` without a metrics library, or the command catalog in code; they are not rebuilt because of a user rule, and
an exception of Aquarium Core is recorded with its reason.

**The vision is not up for change.** The stack, the program, the verbs of the Aquarium CLI and the names Aquarium Core
and Aquarium Edition stay. A part of the stack changes only when it is really necessary, and only after the owner has
agreed to it in an issue. A review that criticizes them leads to a better explanation, never to removing or rebuilding
them. The family of variants (Cove, Reef, Atoll) is better named too often than too seldom.

## Roles

| Role | Who | What only they do |
| --- | --- | --- |
| contributor | everyone without write access | works in a fork, opens pull requests ([CONTRIBUTING.md](CONTRIBUTING.md)) |
| maintainer | an account with write access (`write`, `maintain` or `admin`) | reviews and merges pull requests, works on branches of the repository |
| owner | the owner of the repository | confirms every release, sets release tags, changes repository settings |

The rights on GitHub decide the role, never a file in the repository:
`gh api repos/<owner>/<repo>/collaborators/<login>/permission`. While one person maintains Aquarium, a pull request
needs no approval of a second person; once there are several maintainers, `CODEOWNERS` names who reviews what.

## What an agent may do for a maintainer

An agent works for one maintainer, inside a piece of work whose scope that maintainer approved in its issue:

- **Alone:** create the branch, commit, push the branch, open the pull request, fix what its CI finds, and merge with
  squash and merge (`gh pr merge <n> --squash --delete-branch`) when the required checks are green, once the message
  passes `check_commit.py` and the pull request `check_pr.py`. When a test or a CI run on `main` fails, the agent runs
  the full fix loop automatically without waiting for a new approval: open a labeled `bug` issue, create a `fix-…`
  branch from `main`, find and prove the root cause locally, fix it (a new test only [with the maintainer's
  yes](#tests-few-and-exact)), verify locally, commit, push, open the pull request, get CI green, merge with squash and
  merge (`gh pr merge <n> --squash --delete-branch`), run `after_merge.py --pr <n>`, and see the run on `main` turn
  green before anything else is merged or released; a failure on an already open branch is fixed directly on that
  branch. The owner's confirmation is still required if the fix would touch a gated area below (architecture, scope,
  security, license, release, or an irreversible change).
- **With the owner's confirmation, each one by itself:** every release and every release candidate (before the tag,
  before `scripts/update_toolchain release --confirm`, and before publishing; the owner may confirm the whole way of
  one release at once); files staged for the CI (`scripts/update_toolchain stage --confirm`); repository settings,
  rulesets, visibility, secrets, creating or changing the repository's label definitions (assigning existing labels to
  an issue is normal work); a push to the container registry.
- **Delete:** only branches it merged, and its own throwaway things (temporary folders, its own Docker containers,
  images and volumes). Deleting a file inside a pull request is ordinary work. Everything else is confirmed first:
  releases, tags, packages and images in the registry, issues, branches that are not merged, data.
- **Answers to other people** in issues and pull requests: the agent drafts, the maintainer confirms each one. One
  exception: the reply to a fixed issue (below, step 9) the agent posts itself.

Runs on GitHub and further agents cost the maintainer's account, and too many runs can get it blocked. So the agent
deals with them sparingly:

- **Before a push, only the short check runs here:** the fast gates and the tests of what changed, at most 5 minutes
  ([Tests](#tests-few-and-exact)); before a release also its one test project and the rehearsal of the attachments. All
  of it has ended green before the push: a check that is still running is not green. Everything else runs on GitHub,
  while the computer is free. [Locks](#locks) refuse a push that does not keep this.
- **Bundle before every push:** what else is ready or known to be missing goes along, so that one run checks it all.
  Several commits are pushed at once, never one by one. When a run is red, everything it found is fixed and green
  locally before the one push that follows.
- **The work does not stop for a run:** while one goes on, here or on GitHub, the agent goes on with whatever needs
  none.
- **CI runs:** it never cancels a running run without the maintainer's consent, and never starts a second one beside a
  run that is going. A push to a branch whose pull request is being checked cancels that run, since the new one replaces
  it: wait for its end first.
- **A red job does not end a run.** When a job turns red while others still run, the run goes on to its end: nobody
  cancels it, and nothing is pushed meanwhile. Only the finished run shows whether something else is red too or all the
  rest is green. Then every cause is found, fixed locally and committed, and one push starts the run again. No job of a
  matrix stops the others (`fail-fast: false`; a test keeps it so).
- **Before every step that starts a run** the agent says which run starts and how long it takes
  ([the three stages](#the-three-stages-of-the-ci)): opening a pull request, a push to a branch with an open one, a
  merge (the run on `main`) and a run started by hand.
- **What belongs together before a release goes into one pull request with one run;** splitting it needs the
  maintainer's consent.
- **Further agents** (a reviewer in a fresh context, a helper): before starting any, the agent asks the maintainer and
  names their kind, number and reason; as few as possible.

### Locks

These rules hold in a hurry too, so tools on the computer enforce them. They work in a clone whose Git hooks
`scripts/dev` has activated, and in the AI tools whose hooks the repository brings (Claude Code, Antigravity, Gemini
CLI):

| Lock | What it does |
| --- | --- |
| before a push, `scripts/maintain/check_push.py` | refuses a branch whose exact state `python3 scripts/maintain/check_push.py ready TEST ...` did not find green here (the fast gates and the test files of what changed; a green `scripts/gates check`, `verify` or `full` counts too), a release branch without its proof, `main`, a tag that is no release or stands on a commit of `main` without a green run, and a push that starts tests while a run is going. When GitHub does not answer, it refuses too |
| the proof of a release branch, `scripts/maintain/release_proof.py` | written only when the test project, the attachments and the short check of the branch are green ([maintaining/release.md](maintaining/release.md#3-the-release-branch)) |
| before a command, `scripts/maintain/guard_command.py` | refuses what goes past the checks: `--no-verify`, `git commit -n`, another `core.hooksPath`, `git push --tags`, `--all`, `--mirror` or `--follow-tags`, `gh release create`, `edit` or `upload`, and the same through `gh api`. Asks the maintainer before a run is canceled, deleted or repeated, a release is deleted, a workflow is switched on or off, or `gh api` deletes something. Lets `gh pr create` and `gh workflow run` through only when the check before a push does |

A refusal says what is missing and which command brings it. **A lock is never bypassed;** one that is wrong is fixed by
a pull request. Only [unfinished work](#handing-over-unfinished-work) goes out without green gates. A maintainer who
opens a folder above this repository has the settings of that folder, not those of the repository: the hook there calls
`guard_command.py` of this repository by its path. The check before a push works from everywhere.

The agent decides small things of content itself and names them in the pull request, with its name ("decided by the
agent"). It asks before anything that cannot be undone, touches security, a license or a publication, changes the scope,
chooses between fundamentally different ways or contradicts an earlier decision. How work is cut into commits, branches
and pull requests, and what appears on GitHub, follows these rules; what they do not cover, the agent proposes and the
maintainer decides. A maintainer may make an exception to any rule, recorded in the pull request, but not to those of a
release ([maintaining/release.md](maintaining/release.md)): they hold always and in full, for everyone.

At the start the agent names the state (branch, open issues and pull requests, unfinished work with the last comment of
its issue, [Handing over](#handing-over-unfinished-work)) and waits for the maintainer's go; nothing starts only because
it is the next thing in an issue. A go that comes with a condition is no go yet. When the permission check of its tool
blocks an action, the agent stops and explains it to the maintainer; it never works around the block and never leaves
the step out quietly.

Several agents may work at once, never two on the same branch; every piece of work has its own branch. Nothing
important lives only in an agent's memory: it belongs in the repository or in the issue.

## Opening a session

A maintainer opens the folder of the repository itself in the AI tool, with `gh` signed in, and trusts the folder:
without trust a tool runs no start hook. The start check then tells the agent that it develops Aquarium, under these
rules; its first answer names the state and waits for the go. An agent that begins the start round, loads a skill of
`.agents/skills/` or wants to run `scripts/setup` has missed it: stop it and point it to section 0 of
[AGENTS.md](AGENTS.md).

| Tool | How the session starts | What tells it the rules |
| --- | --- | --- |
| Claude Code | `claude` in the folder, or the folder in the editor | the start hook in `.claude/settings.json` |
| Antigravity | `agy` in the folder, or the folder in the editor; allow `gh` outside its sandbox, where it is not signed in | the start hook in `.agents/hooks.json` |
| Gemini CLI | `gemini` in the folder | the start hook in `.gemini/settings.json` |
| Codex and every other tool | the tool in the folder | section 0 of `AGENTS.md`, which the tool reads by itself |

Claude Code also lists the skills of the repository to the agent. A maintainer turns them off on their own machine in
`.claude/settings.local.json`, which Git ignores, so it never reaches a user:

```json
{ "permissions": { "deny": ["Skill"] } }
```

## A piece of work, from its issue to its merge

1. **Start.** Bring `main` up to date, look at the state of the branch, the open issues and pull requests, the branches
   on GitHub with [unfinished work](#handing-over-unfinished-work), and check that `gh` is signed in. Before every
   statement about the state, ask Git and GitHub again; never answer from memory.
2. **Issue.** Every piece of work is an issue, never only a note, and every issue carries at least one matching label
   (if none is set, a maintainer or agent adds it). What a release holds is planned in the issue of the release (label
   `release`, [maintaining/release.md](maintaining/release.md#1-the-scope)), never in a milestone on GitHub; its version
   skips none and follows from its changes by a [fixed table](maintaining/release.md#the-version), without an exception.
   Before the work starts, its full scope is written in the issue, every part listed; the maintainer approves, strikes
   or postpones parts there, and every decision stays in the issue or pull request that led to it, with who made it.
   An issue keeps its full scope: a part goes only with a note in the issue. **Read an issue whole before planning it,
   starting it or saying anything about it: its text and every comment** (`gh issue view <n> --json
   title,body,comments`), since comments add to the scope. Every point found there belongs to the work and is checked
   off one by one before the pull request. Before asking, search the issues, the pull requests, the documents and the
   rules.
3. **Branch.** One branch per piece of work, from `main`, named in lowercase English words with hyphens that say what
   is done (`issue-forms`, `fix-test-ports`); never a milestone or a step of a plan. A run that turns red on `main`
   gets a branch `fix-…` of its own ([the fix loop](#what-an-agent-may-do-for-a-maintainer)).
4. **Work.** Tests first: a bug is shown by a test that fails without the fix, a new one only [with the maintainer's
   yes](#tests-few-and-exact). Documentation, rules and their generated files change in the same pull request as the
   code. What a variant has for itself lies below `variants/`; a change there reaches every variant it concerns, and the
   register stops the gates until it does ([docs/development.md](docs/development.md#variants)). Which tests run
   meanwhile, before the push and after it, is in [Tests](#tests-few-and-exact).
5. **Review.** Every branch gets one independent review, before its push, so that GitHub tests the reviewed state: an
   agent in a fresh context that sees only the change, started with the maintainer's consent, or a second person.
6. **Commit.** One commit per piece of work, unless the maintainer sets otherwise (a fix found on an open branch adds
   its own clean commit there, and so does [unfinished work](#handing-over-unfinished-work) at the end of a session).
   The message is English, in the form of every project (GIT-08: Conventional Commits, a subject of at most 72
   characters that starts in lowercase and does not end with a period), then a blank line and a body of lines of at most
   72 characters: what and why, then the main parts as a list; one or two sentences for a small commit. Never a line
   that credits an AI tool. The `commit-msg` hook runs `python3 scripts/maintain/check_commit.py`; run it on the message
   before the commit; the hooks are never switched off ([Locks](#locks)). After any change to
   `config/build/targets.toml`, run `scripts/update_toolchain check-released` before pushing: it names every archived
   file the CI cannot load yet, which is staged first ([maintaining/packages.md](maintaining/packages.md)).
7. **Pull request.** The title has the form of a commit subject (GIT-08) — under squash and merge, GitHub uses the
   pull request title plus `(#<n>)` as the commit subject on `main` and places the branch's commit details in the
   commit body. The description has the sections `## What and why` (with `Closes #<n>`), `## Changes` and `## Checks`
   ([the template](.github/pull_request_template.md)), from the second variant on also `## Variants`, with what the
   change means for each; the scope `cove`, `reef` or `atoll` is for a change of that one alone. The checks are those
   that matter: the gates with their level and architecture, mutation testing, the tests that prove the change; never
   checks that only read texts.
   `python3 scripts/maintain/check_pr.py` checks title, branch and description. The push, the new pull request and a run
   started by hand go through only when the state is green here and no other run is going ([Locks](#locks)).

   **A red job is found locally, not by pushing again.** The workflows hold no logic: every step of more than two
   lines is a command of `scripts/workflow.py` (or, for the template's release, `scripts/standards_release.py`), and
   a test keeps it so. Run the failed part locally with `scripts/gates`, read the job's artifact `logs-*` (containers,
   the runner, the failed tests), and only for a failure on GitHub's runner alone start the CI by hand with `debug`:
   a failed job then opens a terminal for 15 minutes (`docs/development.md`). Every run on GitHub counts against the
   account: a push is made once the short check is green, with everything that belongs to it
   ([runs on GitHub](#what-an-agent-may-do-for-a-maintainer)).
8. **Merge.** Always with "Squash and merge" (`gh pr merge <n> --squash --delete-branch`), never a merge commit or
   rebase: `main` stays linear, every commit carries the clickable `(#<n>)` pull request number in its subject
   ("Pull request title and commit details"), and the individual commits stay in the body and in the linked pull
   request. GitHub also has "Automatically delete head branches" enabled. Then
   `python3 scripts/maintain/after_merge.py --pr <n>` verifies the squash merge, brings `main` up to date, deletes any
   remaining local branch, and lists fixed issues of other people waiting for a reply.
9. **Reply.** An issue someone else opened (anyone without write access) that the pull request fixed gets a short,
   friendly reply: thanks for the report, in one or two sentences what was fixed, the pull request, and the release it
   ships with (the next one, until it is out). Plain words, no list of changes, nothing promised beyond the fix. Then
   the issue is closed. The pull request names it with `Closes #<n>`, and `after_merge.py` lists every fixed issue
   that still waits for its reply.

One branch, one pull request. A pull request holds one piece of work, since several agents may work in parallel; only
issues that belong together before a release, because they change the same places, share one, which closes each of
them. Tags and releases come only from `main`. Before a release branch is committed, everything else is merged;
the release branch comes last, with its own commit, pull request and merge
([maintaining/release.md](maintaining/release.md)).

## Tests, few and exact

A change runs exactly the tests it needs, here for minutes only; everything runs on `main` after the merge, on GitHub.
Decided by the maintainer:

1. **No test comes in without the maintainer's yes:** no test, no check, no test project, no run and no duty in these
   rules to test something. Before it writes one, the agent says in a sentence what it proves and how long it takes; a
   yes to the scope of a piece of work covers the tests named there. A test that a change makes wrong is corrected
   without asking.
2. **While working, only the tests of what changed:** the test files at hand (`scripts/dev pytest <file>`,
   `scripts/dev scripts/vue.py related <file>`), never a whole level in between.
3. **Before the push, only the short check,** at most 5 minutes: `python3 scripts/maintain/check_push.py ready TEST ...`
   runs the fast gates, which the commit has mostly run already, and the test files of what changed. Nobody runs
   `scripts/gates check`, `verify` or `full` here for a branch.
4. **For each branch exactly one review, one short check and one run on GitHub.** After a red part and its fix, only
   what the fix concerns runs again here.
5. **No test project for a branch.** Only a release has one, and only one
   ([maintaining/release.md](maintaining/release.md#3-the-release-branch)). A change to the setup, the prune step or
   the update proves itself with their tests.
6. **Nothing twice.** What was green on the same files is not run again, neither by hand nor to be sure; a run is
   started only when nothing that comes after it makes it worthless. A reason to repeat one is a test that turned red by
   chance ([maintaining/pitfalls.md](maintaining/pitfalls.md#tests)).
7. **Nobody waits for the run on `main` after a merge.** The next piece of work starts; only its push waits while a run
   is going ([Locks](#locks)). What the short check leaves out can turn red there. Then it comes first: it is fixed or
   its merge reverted before the next merge.
8. **The time is named before the work starts,** together with the scope, and again before a long run. When it does not
   hold, the agent says so at once, with the reason and a way to shorten it.

### The three stages of the CI

A pull request runs the short check, aiming at 5 minutes, at most 10: on x86-64 and ARM64, the fast gates and the unit,
contract and structural tests, no integration tests and no mutation testing. A push to `main`, after a merge, runs
`check` over everything, with the program without its parts, the stress tests, the image and the audits, aiming at 15
minutes, at most 30; it blocks no pull request but reports at once what the short check leaves out. The pull request of
a release runs `full` and the whole mutation suite, aiming at 45 minutes, at most 60; that of a release candidate runs
the short check only. Every stage runs in as many parts side by side as GitHub runs at once, and every job has a timeout
of its stage's limit. A stage that takes longer than its aim is a defect: its tests are made faster or cut into more
parts at once, never dropped.

A test that fails by chance, without a change that explains it, leaves the pull request's run at once: it gets an issue
and is fixed before the release; no release ships while such an issue is open, and nobody runs a pull request again
until it turns green.

## Handing over unfinished work

A session may end in the middle of a piece of work, and the next one may run on another machine or with another AI
tool. Nothing of it stays on one machine or in an agent's context.

**A session ends in one of two ways,** and there is no third; a file that is not committed is never left behind:

- **The piece of work is closed:** merged and cleaned up. A run on `main` that still goes is the first thing the next
  session looks at. Whatever is still open or was noticed on the way becomes an issue of its own, with its full scope.
- **The branch stays open:** everything is committed on it as unfinished work, and its issue says what is missing. The
  next session goes on with the same branch, a day later or more. On a long branch, such as that of a new variant, this
  is the normal case.

**At the end of a session** with unfinished work, the agent:

1. commits it on its branch, in the form of every commit: the subject says what is there so far, the body what is still
   missing (`feat(jobs): add the approval state to the job table`, then a line that begins with `Unfinished:`, such as
   "Unfinished: the page and its tests are missing."). `check_commit.py` accepts that form; a hook that turns red is
   fixed, never skipped. The squash merge leaves one commit on `main`;
2. pushes the branch when it has no open pull request and is no release branch. Such a push starts no tests, so the
   [lock](#locks) lets the line `Unfinished:` through without green gates and without waiting for a run. With an open
   pull request the commit stays on this computer until it is green, and the comment in the issue says so;
3. writes a short comment in the issue: the branch, what is done, what comes next, which questions are open, and
   whether the last commit is on GitHub.

**At the start of a session**, the agent reads the issue and its last comment, fetches the branch, names the state to
the maintainer and waits for the go. Never two agents work on the same branch at the same time: the one that hands over
stops after its comment.

## Language and form

- Issues, pull requests, commits, code, comments, documents and rules are English, in American spelling (DOC-15,
  checked by `test_every_english_text_is_american`).
- Architectures are written **ARM64** and **x86-64** in every text; `aarch64`, `x86_64` and `linux/amd64` only in
  code and commands.
- A rule is named by its rule ID (`SET-04`), never by a number of some other record.
- Nothing in the repository tells how it came about: no numbers of meetings or decisions kept elsewhere, no names a
  thing had before, no milestones of its own build. `scripts/maintain/traces.py` finds the common ones; the commit,
  pull request and release-note checks run it.

## Security

A security report, an advisory on a package of the image (Dependabot, `pip-audit`, `npm audit`, its maker) or a
security bug in the code of Aquarium Core is assessed within 7 days. Its fix waits for nothing else and comes with the
next release, with its code steps (`### Code changes`, [maintaining/release.md](maintaining/release.md#rhythm)). A
security fix of a package never waits for the usual 5 days
([maintaining/packages.md](maintaining/packages.md#security-fixes)). How a vulnerability is reported is in
[SECURITY.md](SECURITY.md).

## Protecting the repository

The owner keeps the repository's settings so:

- Repository settings (*General → Pull Requests*): only "Allow squash merging" enabled with default squash message
  "Pull request title and commit details" (`PR_TITLE` + `COMMIT_MESSAGES`), and "Automatically delete head branches"
  enabled.
- A ruleset for `main`: no direct push, only pull requests merged by squash and merge (`allowed_merge_methods: squash`),
  the required status check `CI status` of `ci.yml` green before a merge, no force push, no deletion. A ruleset for the
  release tags `v*`: only the owner sets them.
- The public has read access; contributions come through forks and pull requests. Workflows of a pull request from a
  fork run only after a maintainer approved them.
- No workflow uses `pull_request_target` together with a checkout of the pull request's code; zizmor checks the
  workflows for it.

## Knowledge

What Aquarium knows about itself lives in the repository, never only in a head or an agent's memory:

| Where | What |
| --- | --- |
| [docs/why.md](docs/why.md) | why Aquarium exists, the ideas it is built on, the objections to the stack |
| [docs/terms.md](docs/terms.md) | every name Aquarium gives a thing, with its exact meaning |
| [docs/decisions/](docs/decisions/README.md) | the architecture decision records of Aquarium itself |
| [maintaining/pitfalls.md](maintaining/pitfalls.md) | the lessons from earlier bugs and failures |

Each pull request keeps them whole:

- A fundamental decision about Aquarium itself (hard to reverse, shaping many files, or surprising to someone who did
  not take it) gets its record in `docs/decisions/`, with a row in the index. A record is never rewritten; a changed
  decision gets a new one that supersedes it.
- A new name for a thing gets its entry in `docs/terms.md`, and is used only in that meaning.
- Every bug or failure whose cause was found leaves its lesson: as a test where the maintainer agrees to one, otherwise
  as an entry in `maintaining/pitfalls.md`.
- A place where Aquarium Core keeps facts in code instead of the database gets its row, with its reason, in
  [ADR 0004](docs/decisions/0004-exceptions-of-aquarium-core-to-database-first.md).
