# Standards updates and what is new

How the project learns of a newer Aquarium version, how the user is asked, how the update is applied, and how the
agent tells the user what it brings. The binding rules are REL-12 and REL-13 ([rules-release.md](rules-release.md));
the project's deviations from the rules are PRI-06 (`aquarium-main`).

The Aquarium version of the project is `[standards].version` in `config/build/targets.toml`. It names the version of
the skills, the pointer files of the AI tools, the template-owned blocks of `AGENTS.md` and the chat package; the
program's own version is something else ([guide-versions.md](guide-versions.md)).

## 1. The check

At the start of every session and of every extension cycle, before any other work (REL-13):

```bash
scripts/update_standards check
```

| It says | What the agent does |
| --- | --- |
| `standards are current` | nothing; no word to the user |
| `check skipped (update_check = false …)` | nothing; the user switched it off |
| `check skipped (cannot reach …)` | one short line: "The update check was skipped (offline)." |
| `check skipped (… private or does not exist; … GH_TOKEN …)` | with `gh` signed in on the host, run the `gh release view …` the message names there (read-only) and compare its tag with `version` in `[standards]`; a newer one is proposed as in §2, without `GH_TOKEN` the update itself then loads from `--from` (a checkout of the tag or the release's unpacked source archive). Without `gh`: one line, a private template needs `GH_TOKEN` with read access; the user decides whether to set it |
| `vX was declined; waiting for a newer version` | nothing |
| `vA -> vB (major/minor/patch …)` with the release notes and "Load the update? yes/no" | propose it (§2) |

**One version after the other (REL-12).** `check` offers only the version that follows the project's own, even when
newer ones are out, and names those as "then one after the other". The agent takes that one whole: the update (§3), its
code changes (§5), green gates, the commits. Then it runs `check` again for the next. It never goes to a later version
at once, neither with `--version` nor with `--from`: only the way from the release directly before is tried and
guaranteed.

Pre-releases of Aquarium are offered only when the user asks for them (`check --include-prerelease`).
`check --json` gives the same result for a script.

## 2. Proposing the update

The agent recommends the update and asks; the user decides (REL-12). In the working language, short:

> A newer Aquarium version is out: **1.3.0** (you have 1.2.4), a minor version: new rules, options or building
> blocks; your code stays as it is.
> What it brings: … (two to five points from the release notes, in plain words, for this project)
> My recommendation: load it now, between two steps; it changes only the Aquarium files.
> Load the update? yes / no

- **The kind in the user's terms:** PATCH = clarifications and fixes; MINOR = new rules, options or building blocks;
  MAJOR = the code needs a migration, planned as a milestone of its own. A PATCH or MINOR that fixes the code of
  Aquarium Core brings steps for the project (§5), named in the proposal.
- **A security fix** under `### Code changes` comes first in the proposal, with what it closes for this program; the
  recommendation is to load it now and carry out its step next.
- **Only what concerns this project:** a new option for a pruned block, or for an AI tool the project does not use,
  is left out or named as such.
- **The moment:** never in the middle of a step. The update is a step of its own in the current milestone, or the
  first step of the next one, with a clean working tree, where the milestone's work goes (GIT-02).
- **Autonomous mode:** no update without the user; the agent keeps the current version, notes the question and asks
  it in the closing milestone (AUT-10).
- The user's answer goes into `records/decisions.md`.

## 3. Applying it

After the user's yes, where the milestone's work goes (`main`, or with GitHub the milestone branch), with a clean
working tree:

```bash
scripts/update_standards apply --version 1.3.0 --dry-run   # what would change
scripts/update_standards apply --version 1.3.0
```

The command loads the tag of that version from the template repository read-only, checks every skill's
`SHA256SUMS`, and replaces only template-owned files: the skills `.agents/skills/aquarium-*/` (a skill the template
dropped goes), the pointer files of the AI tools in use, the template-owned blocks of `AGENTS.md`, the chat package,
and `[standards]` in `targets.toml`. Pruned building blocks, languages and unused AI tools stay away; project code is
never touched.

Read its report:

| Line | Means | Do |
| --- | --- | --- |
| `updated / added / removed` | the files it changed | compare with the dry run |
| `pruned pointers kept absent` | tools the project does not use | nothing |
| `links left alone` | a template-owned file is a link in the project | replace the link by the file, then apply again |
| `new template-owned AGENTS.md block(s) to review` | a block the project did not have | read it; it applies from now |
| `action: major standards update …` | the code needs a migration | plan the migration milestone (§5) |
| `### Code changes` in an entry of the changelog | steps for the code of Aquarium Core in this project, for its variant only | carry them out (§5) |
| `--- Standards changelog ---` | the entry of the new version | the source of §4 |

Then:

1. `scripts/licenses generate` when the notices name the template's version, and `scripts/gates fast`.
2. Read `aquarium-main` again and every skill the current work uses: the files changed under the session, and the
   rules of the new version apply from the next action on.
3. One commit: `chore(standards): update to Aquarium 1.3.0`, with "Current state" (GIT-12).

**Without network** or with a copy of the template at hand: `scripts/update_standards apply --from <checkout>`; the
checkout may lie outside the project. **A wrong update** is undone like any commit, by reverting the step's commit.

## 4. Telling the user what is new

Once, right after the update, the agent tells the user what changed for them, from the changelog the command printed,
in the working language and in plain words:

- **New for you:** new options or building blocks the project could use, each with one line on what it would give;
  the update brings only their rules, never their code. Taking one over is a change of its own that the user decides
  and that is planned like any other.
- **New rules:** what the agent will now do differently ("From now on every milestone end checks the API against the
  last version.").
- **Your code:** the steps under `### Code changes` (§5), and whether the existing code meets every new or changed
  rule. Where it does not, the agent names the places and proposes a step; nothing is changed without the user. A
  MAJOR version's migration notes become their own milestone (§5).
- **Deviations:** every entry under "Deviations from the standard" in `AGENTS.md` (PRI-06) is checked against the new
  version: a deviation the new version makes unnecessary is proposed for removal; one whose rule changed is named. An
  exception to database first stays valid and is checked against DAT-15 at the next milestone.

Five to ten short lines in total; the full changelog stays one command away. The agent does not repeat it in later
sessions.

## 5. Code changes and the migration milestone

The update never touches code, so a fix to the code of Aquarium Core reaches the project as steps (REL-12): every
version that fixes or changes it, a PATCH or MINOR one too, lists them under `### Code changes` in its changelog
entry, each with the files, the change and how to check it.

- **Whom a step concerns** stands at its start in brackets: `[all]`, or the variant (`[Reef]`, `[Cove, Atoll]`). The
  update prints only the steps for the variant of this project.
- **Most steps are one merge.** This command writes Aquarium's code of the old and of the new version into an empty
  folder, both as this project has it: its variant, without its pruned blocks, languages and tools. Git then merges the
  difference:

  ```bash
  mkdir ../aquarium-code
  scripts/update_standards code --old 1.4.0 --target ../aquarium-code     # the version the code comes from
  git fetch ../aquarium-code && git cherry-pick --no-commit FETCH_HEAD
  ```

  `git status` names the files both sides changed (`both modified`): show the user both sides and keep the project's
  change. The lock files are never merged by hand, whether Git names them or not: they are taken from Aquarium and
  fitted to the project, in the old dev image, since the new one is built from them. Files that commands write are not
  among the changes; they are written last:

  ```bash
  git checkout FETCH_HEAD -- uv.lock frontend/package-lock.json
  scripts/dev --no-build uv lock
  scripts/dev --no-build sh -c 'cd frontend && npm install --package-lock-only --ignore-scripts --no-audit --no-fund'
  scripts/licenses generate
  scripts/dev python scripts/generate_docs.py
  ```

  A package only the project brings keeps its version. Where `git diff HEAD -- uv.lock frontend/package-lock.json` shows
  another one after the two locks, it is set back before the notices are written: `uv lock --upgrade-package
  <name>==<version>`; for npm `npm install --package-lock-only <name>@<version>`, which also writes the package into
  `frontend/package.json`. If it was not there before, that entry is taken out again and the lock command above runs once
  more, which keeps the version. At the end the folder is removed.
- Right after the update, the agent carries them out as a step of its own in the current milestone, or as the first
  step of the next one: test first where the step fixes a behavior, then the change, the gates and one commit
  `fix(core): apply the code changes of Aquarium 1.3.1`.
- **Security fixes** are marked in the entry and come before anything else, also before the current step's work.
- A file of Aquarium Core that the project changed itself: the agent shows both sides and asks; it never overwrites the
  project's change.
- A step that brings the test of the facts in the code (DAT-15) enters what it finds in the project's own modules as
  `pending` (`scripts/dev python scripts/facts_in_code.py pending`), so that nothing turns red at once; the agent then
  proposes a milestone that moves these facts into the database.
- Several versions behind: one whole update per version, oldest first (§1), never the steps of several at once.

A MAJOR Aquarium version needs code changes that break the project, for example a new major version of a tool of the
package. The changelog's `### Migration` section lists them.

1. The skills are updated first (§3); they describe the new version.
2. The agent turns every migration item into a step of a milestone of its own in `records/plan.md`, with acceptance
   criteria, and the user approves it like any plan.
3. The milestone runs like every other: test first, gates, report, its version (GIT-07). That version of the program
   is often a MAJOR one too, when users of the program are affected ([guide-compatibility.md](guide-compatibility.md)).

Until that milestone is done, new features wait; fixes may go on.

## 6. Declining

After the user's no:

```bash
scripts/update_standards decline 1.3.0
```

- `check` names the command with every version it declines. They are recorded in `[standards].declined`, and the next
  check stays quiet until a newer one is out. Then it offers the next version, also when that one was declined, since
  the way to the newer one leads through it.
- A user who changes their mind runs `apply --version` with the next version.
- The change to `targets.toml` goes with the next step's commit; the decision into `records/decisions.md`.
- Switching the check off is the user's choice: `update_check = false` in `[standards]`.

## 7. What is not part of it

- Packages, Python, Node.js and the toolchain entries of `targets.toml` are not changed by a standards update. Newer
  Aquarium entries for them are offered at package updates (REL-02, `aquarium-stack`).
- The skills are never edited in the project: their `SHA256SUMS` would break and the next update would fail. A rule
  the user wants loosened goes the way of PRI-06; an improvement for everyone goes to the feedback channel (REV-05).
