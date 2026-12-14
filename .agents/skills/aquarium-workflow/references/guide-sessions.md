# Sessions: start, resume, progress, end, handoff

How a session finds its place, how it shows progress when asked, and how it ends so that any session in any AI tool
can continue. The binding rule is GIT-12 in [rules-git-workflow.md](rules-git-workflow.md); the session summary and
"Current state" are written as `aquarium-documentation`,
[guide-decisions.md](../../aquarium-documentation/references/guide-decisions.md) §4 and §5, describe; writing for the
next agent is `aquarium-main`, [guide-working.md](../../aquarium-main/references/guide-working.md) §7.

## 1. Starting a session

The agent knows nothing from earlier sessions; the files know everything. In this order:

1. `AGENTS.md`: section 9 "Current state", then sections 6 to 8 (decisions, deviations, project rules).
2. The newest summary in `records/sessions/` (`ls records/sessions | tail -1`).
3. `git status` and `git log --oneline --decorate -10`: the last commit should be the step "Current state" names.
4. The step in `records/plan.md` that "Next" names, with its acceptance criteria and the working agreement.
5. The check for a newer template version, once per session (REL-13, `aquarium-release` §7).

Then a short message to the user, in the working language: where the project stands, what comes next by the plan,
anything that does not fit (below). The build goes on as the mode and the agreed stops say; a user who says
"continue" has given the word.

**When the files disagree:**

| Found | What it means | What to do |
| --- | --- | --- |
| uncommitted changes that fit the step "Next" names | a planned stop after a part, or an interruption | read the diff; the stop report or the summary says which parts are done; go on from there |
| uncommitted changes that fit no step | someone else worked, or a session crashed mid-edit | name them to the user; never discard or commit them unasked |
| "Current state" names a step the log does not show | the step was not committed | the step is not done; check its files, finish it or start it over |
| the log shows commits after the step "Current state" names | a commit without the state, or one made outside the workflow | name it; bring "Current state" in line in the next commit |
| a half-finished merge, rebase or cherry-pick (`git status` says so) | a crash in the middle | name it; `git merge --abort` or `--continue` only with the user |
| a red gate on the last commit | the hook was bypassed, or the environment changed | run `scripts/gates check`; the fix comes before the next step |
| an open question in "Open points" that the user may have answered | the answer lives in the chat of another session | ask once; never answer it from a guess |

## 2. A new session per milestone

When the working agreement says so (recommended, AUT-04), every milestone starts in a fresh session. The previous one
ends at the milestone end with its summary; the new one starts with §1. Where the tool can start a sub-agent or a
background session, the agent may do so for the next milestone, seeding it only with pointers: "Read `AGENTS.md`,
section 9, and follow the skill `aquarium-workflow`." Everything else it reads from the files, so nothing is lost
when the context is new. Agents that work in parallel do so only on bounded parts, at most two helpers at once, each
with a written brief (AUT-12); they leave the heavy gates to the main agent at the milestone end (QUA-14, "Several
agents at once").

## 3. Progress, when the user asks

"How far are we?" gets a read-only overview from the files, never a guess and never a change:

| Source | Gives |
| --- | --- |
| `records/plan.md` | the milestones, steps and criteria |
| `git log --oneline --grep "Refs: M"` | which steps are committed |
| `git tag -l "v*"` | the versions so far |
| `AGENTS.md` "Current state" | the step now and the open points |
| `records/plan.md`, the suggestions list | ideas waiting outside the scope |
| `records/reports/` | the reports of closed milestones, what was not met |

```text
Progress: M2 of 4, step 3 of 5.
M1 Base         done   v0.1.0
M2 Invoices     3/5    S4 Excel export next
M3 Reminders    –
M4 Closing      –
Open: the second supplier's sample file (asked 2026-12-03). Suggestions waiting: 2.
```

Counts come from the plan and the log; a percentage only when the steps are of a similar size, and then rounded.

## 4. Ending a session

When the user ends the session ("enough for today", "I'll switch to another tool"), or before the agent's tool
limit cuts it off:

1. **The step in progress:** finish it if that takes minutes, or leave it uncommitted and say which parts are done.
   Never a commit with a red gate or without its documentation to "save" it.
2. **"Current state"** is right for the last commit (GIT-12). Uncommitted parts are named in the summary, not in a
   commit.
3. **The session summary** in `records/sessions/<YYYY-MM-DD>-<nn>-<slug>.md` from the template `session-summary.md`:
   the goal, the tool and model, what the user brought in, what the agent understood, the decisions with their
   `D<n>`, what was done with the commits, what is open, the next step. A summary, not a transcript: what a person
   who missed the session needs, nothing a file already says (point to the plan, the ADR, the commit instead).
4. **Commit the summary** on its own: `chore(records): add the session summary of <YYYY-MM-DD>`, where the
   milestone's work goes (on `main` locally, on the milestone branch with GitHub). The hook lets a commit that touches
   only `records/` pass without a new "Current state". With the step's parts still uncommitted, the summary waits
   uncommitted with them.
5. **Tell the user** in two or three lines: what was done, where the next session starts, what waits for them.

No secrets anywhere in it: no token, no password, no key from an example file, no personal data the user did not put
into the records themselves.

## 5. Handing over to another AI tool or person

Aquarium works the same in every tool that reads `AGENTS.md`; the handoff is the session end of §4. In addition:

- **Nothing lives only in the chat.** A decision, an answer of the user, a finding: it goes into `records/` or
  "Current state" before the session ends, or the next tool will not know it.
- **The next tool's first message** can be one line: "Continue the project: read `AGENTS.md` first." The summary and
  "Current state" do the rest.
- **For a person** taking over (a developer, the user later), the same files serve; a separate handoff document is
  written only when the user asks for one, then from the records, with every fact pointing to its file and nothing
  invented to fill a section. Credentials are named with where to find them, never with their values.
- **Planning, before the setup step,** has no commits yet: the summary and `records/plan.md` are the state, and the
  setup step commits them (SET-12).
