# Handing over, steps 8 to 12

How the proven program is handed over: the final report, `AGENTS.md`, the records, the version, the upload of local
first, the done message and the standards feedback. Guidance, not binding; the rules are in
[rules-closing-milestone.md](rules-closing-milestone.md). Steps 1 to 7 are in [guide-checklist.md](guide-checklist.md).

## 1. Step 8: the final report (FIN-12, REV-04)

`records/reports/final-report-<YYYY-MM-DD>.md` from the template `final-report.md` of `aquarium-main`, in the working
language. The order is fixed, and the uncomfortable parts come first, so they are read:

| Section | Write | An example line |
| --- | --- | --- |
| 1. Deviation log | every autonomous deviation: rule or plan item, reason, ADR, commits to revert; or "None." | "M3: export as CSV instead of Excel (plan M3-S4), the supplier's portal has no Excel import; ADR-0007; revert a1b2c3d, d4e5f6a" |
| 2. Criteria not met | each with the reason and the user's decision | "M4-S2-AC3 a backup to the NAS share: not met, the share was not reachable from the dev container; the user decided to test it on the NAS (2026-12-14)" |
| 3. Not run or not checked | each gate, architecture, device or pass, and why | "ARM64: image, end-to-end and load test not run, no ARM64 machine" |
| 4. Questions collected | each question, the default applied, the answer, what changed | "Which exports are deleted? Default: none. Answer: older than 12 months. Built in M5-S1." |
| 5. Results | milestones, the criteria table (step 6), gates per architecture and level, mutation score, review records, `docs/security.md` | "Gates: `full` and `mutation` on x86-64, green, 13 min and 6 min; mutation 84%" |
| 6. The agent's decisions | the list with links to `records/decisions.md` | – |
| 7. Open suggestions | what the plan suggested and the user kept for later | – |
| 8. Next steps | what the user can do now | "Install on the NAS with `docs/installation.md`; first extension ideas: …" |

The words: what was built, proven and not run, with numbers and record links. A review finding the user left open
stands in sections 2 or 3 with the reason. Never "production-ready", "bug-free", "secure" or "fully tested".

## 2. Step 8: `AGENTS.md` at the end

`AGENTS.md` is what the next agent reads, on this machine or another, maybe years later, and with GitHub it is the
only description of the project's decisions once the records have left Git. The project-owned sections
(`aquarium-documentation` guide-decisions §4):

- **6. Project decisions:** every mandatory item in short form, complete without `records/`.
- **7. Deviations:** one row per deviation, each with its ADR.
- **8. Project rules:** after the look back of step 4, short and in the rule form.
- **9. Current state:** the finished state, for example:

```markdown
## 9. Current state

<!-- project-owned -->
- Milestone: M6 closing milestone, done (version 1.0.0)
- Step: M6-S1 closing checklist, done
- Done: the program as planned, final report in records/reports/final-report-2026-12-15.md (local)
- Next: – (an extension starts with the update check and a plan addendum, PLN-18)
- Open points: ARM64 not built (no ARM64 machine); the user tests the NAS backup on the NAS
```

## 3. Step 9: the records (FIN-09)

```bash
scripts/finish records                   # complete? credentials? where they belong for the variant
scripts/finish records --apply           # GitHub variants: out of the Git index, /records/ into .gitignore
```

- **First the notes.** `finish records` reports credentials as findings and e-mail addresses or a possible credential
  as notes. Every note is looked at; a real credential or personal data is removed from the file before anything
  else (and a credential is revoked: it is in the history, `aquarium-security` guide-secrets §8).
- **Local only:** the records stay in Git; nothing to apply.
- **The GitHub variants:** `--apply` takes them out of the index and ignores them; the folder stays on disk. The
  commit changes `.gitignore`, so it updates "Current state" as well:
  `chore(records): take the records out of Git` with `Refs: M<n>`.
- **Tell the user** that `records/` is now only on this machine: it is not in Git and not in the image, so it belongs
  into their own backup of the project folder.

## 4. Step 10: the version step

The closing milestone ends like every milestone (`aquarium-workflow` §6): the functional check of the finished program
(GIT-05), with the user's own acceptance where the working agreement asks for it, then the version step of `aquarium-release` §3 as its last commit: the number from the commits, the
changelog entry with the part of each documentation language besides English, `chore(version): set version X.Y.Z`, the
tag. With full GitHub the closing milestone is merged through its pull request first and the tag goes on the merge
commit. The first finished program is often `1.0.0`; the number follows the commits and the plan, not the occasion.
Publishing a release is a decision of its own (`aquarium-release` §6).

## 5. Step 11: the upload of local first (FIN-10)

Only with the user's explicit permission (GIT-10), and only for "local first, then GitHub". Account and repository
are in the plan (`permissions`).

**1. The repository: full history or fresh start.** The plan holds the user's choice; check whether the full history is possible:

```bash
git rev-list --objects --all \
  | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \
  | awk '$1 == "blob" && $2 > 104857600'           # every file over 100 MiB ever committed
```

Any line rules out the full history (GitHub refuses the push); the fresh start is then offered. Before the full
history goes up, tell the user what it carries: every earlier state of `records/` and `playground/`, every experiment
and its commit message. gitleaks has checked it for secrets (step 5); what the user does not want public is a reason
for the fresh start, never for a rewrite.

**Full history:**

```bash
gh repo create <owner>/<repo> --private --source . --remote origin   # private unless the user chose public
git push -u origin main
git push origin v0.1.0 v0.2.0 v1.0.0       # the version tags by name, never --tags
```

**Fresh start:**

```bash
git branch -m main archive/local-history   # the complete history stays here, locally, never pushed
git checkout --orphan main                 # same files, no history
git commit -m "chore: start the public history at X.Y.Z" -m "The complete history is kept locally in archive/local-history."
git tag -d vX.Y.Z                          # this tag was never pushed, so it may move
git tag -a vX.Y.Z -m "M<n>: <milestone title>"
gh repo create <owner>/<repo> --private --source . --remote origin
git push -u origin main
git push origin vX.Y.Z
```

The older tags stay local with the archive branch. `git checkout --orphan` keeps the working tree and the index;
`git switch --orphan` would empty them.

**2. The archived files and the images,** once the repository exists, because the release with the toolchain and the images
live in it. Files outside the small zone and the images move to the project's own homes (SET-07, SET-08, REL-03):

```bash
scripts/update_toolchain upload            # shows the release and its files
scripts/update_toolchain upload --confirm  # creates the project's toolchain release, enters it in targets.toml
scripts/mirror_images --confirm            # base image and uv into the project's registry, images = "registry"
```

Then `scripts/gates check`, a commit of the changed `targets.toml` and `git push`. An interrupted upload continues on
the next call.

**3. Afterward.** Branch protection (GIT-11, `aquarium-workflow` guide-git §3), the CI if the project has one, and
from now on every further development works as in "full GitHub" (GIT-09): a branch per milestone, a pull request.
Making the repository public, a release, a package in `ghcr.io`: each a separate yes.

## 6. Step 12: the done message

After every step is through, short and in the working language:

```text
The program is done: version 1.0.0, all 6 milestones.
Proven: the gates `full` and `mutation` on x86-64, green; 41 of 42 acceptance criteria met by their tests;
the review of the whole project without a blocking finding.
Not run: ARM64 (no ARM64 machine).
Your decisions: M4-S2-AC3 (NAS backup) is tested by you on the NAS.
Final report: records/reports/final-report-2026-12-15.md. To install: docs/installation.md.
```

Then, and only then, the feedback question (§7). The program can keep growing: every wish later starts an extension
cycle (PLN-18), with the update check first and this checklist again at its end.

## 7. Standards feedback (REV-05)

What was collected in `records/standards-feedback.md` is shown now, in full, with one question: may it be sent to the
template repository as an issue? The user may add remarks, change the text, choose single items, or decline.

**Without project details.** Before the user sees the text, replace what belongs to the project:

| In the project | In the feedback |
| --- | --- |
| a path (`/home/anna/haushalt/src/app/modules/invoices/import.py`) | `<path>` or "a module's adapter" |
| a credential, a token, a key | `<redacted>` |
| the program's or a company's name | `<program>`, `<company>` |
| a person's name, an e-mail address | `<user>` |
| a private address, URL or host | `<url>` |
| project code, data, a sample file | a neutral description of its shape |

Keep what helps to understand the gap: the Aquarium version, the rule IDs, the AI tool and model, what happened and
why the rule did not fit.

**Sending.** One issue per item, the body from `standards-feedback-issue.md` of `aquarium-main`, written in English:

```bash
gh issue create --repo unclefish870/aquarium-template-docker-python --title "<title>" --body-file <file>
```

Without `gh` or without a login, a link to the issue form "Rule feedback" with the fields filled in, for the user to
open and send; each field is a URL-encoded parameter named after its ID:

```text
https://github.com/unclefish870/aquarium-template-docker-python/issues/new?template=rule-feedback.yml&title=<title>&version=<x.y.z>&tool=<tool and model>&rules=<rule IDs>&happened=<…>&problem=<…>&suggestion=<…>&remarks=<…>
```

After sending, each row of `records/standards-feedback.md` gets its status (`sent as issue #…`,
`dropped`). Nothing is sent without the user's yes; a declined item stays "shown".
