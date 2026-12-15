# Guide: running `scripts/setup`

How to carry the approved plan into the repository with the two commands of the setup step, read what they report,
and handle what stops them. The binding rules are SET-01 to SET-13 in [rules-setup-milestone.md](rules-setup-milestone.md).

## 1. Before the first command

- **The plan is approved.** `records/plan.md` carries the user's approval (PLN-14). No setup on a draft: what is pruned
  follows from the answers, and a block removed by mistake has to be restored (BLK-05).
- **Look before changing.** `git status` and `git log --oneline | head`: the history starts with the template commit
  (SET-02), and the tree holds only the planning records. Changes the agent did not make are named to the user and left
  alone; the setup never runs over them.
- **Where to work (GIT-02, GIT-03).** Local only, and local first until its upload: on `main`. Full GitHub: on the
  branch of milestone M1, `milestone/m1-<slug>`, created from `main`.
- **Read the answers once more.** The values the setup writes come from the plan, word for word: the program name, the
  owner as the user wrote it, the repository address from `permissions`. A value the plan does not hold is asked
  (`aquarium-questions`), never guessed: the Git author name is a suggestion for the owner, not an answer (SET-09).

## 2. The start check

```bash
scripts/setup check --plan records/plan.md
```

| It reports | Meaning | What to do |
| --- | --- | --- |
| `git remote points to template repository …` | the project was cloned, not created from the template | explain, and with the user's consent `git remote remove <name>` (SET-02) |
| `[standards].<field> is missing` | `config/build/targets.toml` was changed by hand | restore the block from the template commit (`git show <first commit>:config/build/targets.toml`) |
| `mandatory item <key> is open` | the plan lacks an answer PLN-05 needs | ask it, write it into the plan, ask for approval of the change |
| `<item> is yes, but the block table lacks <block>` | answer and block list disagree (BLK-02) | correct the plan with the user; never pick one side alone |
| `plan file not found` | wrong path or no plan | the planning is not done; back to `aquarium-planning` |
| `setup: start check passed` | everything is in place | go on |

Some conditions the script cannot see: whether data is changed (`data_protection`), whether another target is named,
whether notifications or a data amount are due. The agent checks those against PLN-05 itself before going on.

## 3. Where each value comes from

`scripts/setup apply --from-plan records/plan.md` finds every answer by the key in the first cell of its row, in any
working language. Three values never come from the plan and are always flags:

| Flag | Value | Why a flag |
| --- | --- | --- |
| `--description "<one sentence>"` | the one-line description of DOC-08, in English | it goes into `pyproject.toml`, the image labels, the README and `AGENTS.md` exactly as written |
| `--owner "<name>"` | the plan's `copyright_owner`, for `Copyright (c) <year> <name>` | a legal name, exactly as the user gave it in planning, never inferred (SET-09) |
| `--backup-working-data yes\|no` | the plan's answer to `backup` about the working data (BAK-08) | the answer is a sentence; the flag makes it a choice |

Every other value can come from the plan or from a flag; a flag wins:

| Plan key | Flag | Read as |
| --- | --- | --- |
| `program_name` | `--name` | lowercase letters, digits and `-`, starting with a letter, at most 64 characters |
| `start_kind` | `--start-kind new\|convert\|extend` | "new", "convert"/"Umbau", "extend"/"Erweiterung" |
| `working_language` | `--working-language <code>` | one language, by its code or its name (English, Deutsch, French) |
| `scope` | `--scope` | the six options of PLN-19 |
| `architecture` | `--architecture x86_64\|aarch64\|both` | "x86", "amd64", "ARM64", "both"/"beide" |
| `doc_languages` | `--doc-languages en,de` (codes, English first when chosen) | codes in backticks (`` `en`, `fr` ``), a list of codes, or the names in English, in the language itself or in German |
| `ui_languages` | `--ui-languages en,de` | as `doc_languages`; English always first (UI-15) |
| `license` | `--license` | an SPDX identifier, taken as it is when it has a version (`GPL-2.0-only`, `BSD-3-Clause`); the words MIT, Apache, GPL, AGPL, proprietary mapped to the shipped texts |
| `permissions` | `--local-only`, `--local-first`, `--repository <url>`, `--publish yes\|no` | the variant by its words, the GitHub address and publishing from the answer |
| `ci` | `--ci yes\|no` | yes or no, also in German; only with GitHub (local first or full GitHub); "no" removes `.github/workflows/ci.yml` (REL-06) |
| `testing` | `--depth short\|standard\|thorough`, `--coverage on\|off`, `--mutation changed\|off` | the words depth/Tiefe, coverage/Abdeckung and mutation with their answer, written into `config/build/gates.toml` (QUA-14); the further kinds of tests stay in the plan |
| `ai_tools` | `--ai-tools claude,gemini` | the pointer files to keep (SET-05); "none" keeps none |
| the asked items and `building_blocks` | `--two-factor yes\|no` …, `--keep-block <name>` | the block table of the plan (BLK-02) |
| `working_data` | `--working-data` | copied into `AGENTS.md` section 6 |

A plan answer the script cannot read (a license name it does not know, an architecture in other words) stops it with
the value it read; pass the flag with the value the plan means, never a different one. A flag for an asked block that
contradicts the plan's block table stops it too (BLK-02): the plan is corrected first.

`--license-file inbox/<file>` brings the full text of a license that is none of the five shipped ones (§6).

`--version` keeps a version instead of `0.0.0`: only a conversion that brings its own versions uses it (CNV-06).

## 4. The dry run, then the run

```bash
scripts/setup apply --from-plan records/plan.md --description "Keeps the household ledger." \
  --owner "Jane Doe" --backup-working-data no --dry-run
```

The dry run writes nothing. It shows the program name, the version and the license it read, and lists the blocks,
interface languages and pointer files it would prune, the files it would update, create and remove, and the archived
files that would go into Git. The agent compares that against the plan line by line: every pruned block is one the
plan does not keep, every kept pointer file belongs to a named AI tool, every removed GitHub file follows from
`permissions` and `ci` (REL-11), the archived files fit the variant (SET-07). Anything unexpected is a wrong answer or
a wrong flag; it is cleared before the run, not after.

Then the same command without `--dry-run`. On the host it runs in the dev container (`scripts/dev`), formats the
files the pruning changed with ruff and Biome, relocks `uv.lock` and `package-lock.json` after the pruned packages and
`uv.lock` once more for the project's name, version and architectures (the build installs it frozen), regenerates
`THIRD_PARTY_NOTICES.md` and the reference data, and for local only and local first keeps the base image and uv as
files on the host (`scripts/mirror_images --save`). It takes minutes, mostly for the locks.

## 5. Reading the report

```text
setup (applied): myprog 0.0.0 (MIT)
  pruned blocks: backup-encryption, dashboard, example, example-db, external-access, …
  pruned languages: de
  pruned pointers: aider, copilot, cursor, gemini, qwen
  updated: pyproject.toml, Dockerfile, config/build/targets.toml, LICENSE, README.md, AGENTS.md, .gitignore
  created: docs/functional-spec.md, docs/user-guide.md, …, records/standards-feedback.md
  removed: .github/workflows/ci.yml, .github/workflows/release.yml, .github/dependabot.yml, .github/zizmor.yml
  archived files in Git: toolchain/tools/…, toolchain/wheels/…
  Aquarium Core state: recorded (.git/aquarium/core-green and mutation-green, QUA-14)
  leftover: <path>
  next: <what the agent does now>
```

- **`example` and `example-db` are always pruned.** They are the reference blocks; their patterns stay in the skills.
- **`removed:`** names the GitHub files the project does not use (REL-11): the CI without `ci`, the release workflow
  without publishing, Dependabot's settings without GitHub, zizmor's settings without any workflow. With GitHub,
  `created:` names `.github/dependabot.yml`. The agent tells the user which files went and why.
- **`Aquarium Core state`** is the tree of the tested template release: from now on the gates run Aquarium Core's
  tests and mutation only where the project changes it (QUA-14).
- **`leftover:` lines and exit 1:** parts of a pruned block are still in the repository (a file, a marked line, an
  import). Each one is removed before anything else (SET-03); then `scripts/setup apply` again with the same values,
  until it ends with exit 0. A leftover is never ignored and never kept because it "does no harm".
- **`next:` lines** are the agent's list for the rest of the step, in order. They are worked off one by one
  ([guide-finishing.md](guide-finishing.md)); none is skipped without telling the user why.

## 6. When it stops (exit 2)

| Message | Cause | What to do |
| --- | --- | --- |
| `invalid program name` | capitals, spaces or another sign in the name | ask the user for a name in the allowed form; the display name may differ in the docs |
| `the copyright owner is unknown` | `--owner` missing | pass the plan's `copyright_owner`; a plan without it is completed first (PLN-05, SET-09) |
| `--description is required` | the flag is missing | write the sentence from the confirmed purpose, show it to the user |
| `--backup-working-data yes\|no is required` | the flag is missing | the plan's answer to `backup` |
| `… is no SPDX identifier` | the license answer is a sentence, not an identifier | `--license` with the identifier from the SPDX list the user's choice means |
| `no license text for …` | the license is none of the five shipped texts, and no text was given | the user puts the full text into `inbox/`; then `--license-file inbox/<file>` ([guide-finishing.md](guide-finishing.md) §4) |
| `inbox/<file> is missing` | the path of `--license-file` is wrong | the path relative to the project root |
| `the Git variant is unknown` | `permissions` names none of the three variants | ask; then the flag |
| `ci: whether the project uses the GitHub CI is unknown` | a project on GitHub without an answer to `ci` | the mandatory question (PLN-05); then the plan or `--ci yes\|no` |
| `testing: … unknown` | the plan's `testing` lacks the depth, the coverage limits or mutation testing | ask the missing option (PLN-05); then the plan or the flag |
| `local only has no repository` | `--local-only` with `--repository` | one of the two is wrong; the plan decides |
| `… is not a GitHub repository` | another Git host | the releases with the toolchain and the image mirrors need GitHub; with another host the project is local only (GIT-09) |
| `a pre-release is published, and local only publishes nothing` | scope and variant contradict each other | correct the plan with the user (PLN-19) |
| `the interface is always English first, other languages follow` | `ui_languages` without English first | UI-15 |
| `… is no language code Django knows` | a language the program cannot speak, or a typo | the code from `django.conf.locale.LANG_INFO` (UI-15, DOC-06) |
| `the plan has no step that translates the interface into …` | a UI language besides English and German without its step | add the step to M1, naming its texts file (UI-15, PLN-05) |
| `toolchain/… is missing; run scripts/update_toolchain fetch` | an archived file that goes into Git is not on this machine | `scripts/update_toolchain fetch`, then again |
| `… failed with exit code …` | `uv lock` or `npm install` failed, mostly the network | fix the cause, run again |

## 7. Running it again

With the same values, `scripts/setup apply` changes nothing more: a second run after a fix is safe. A pruned block does
not come back by changing a flag, because its files are gone. A block removed by mistake is restored with
`scripts/prune --restore <block>` from the template version in `[standards]` (BLK-05, `aquarium-architecture`), then
the setup runs again with the corrected plan.

## 8. `scripts/prune` directly

The setup calls it with the plan's selection; by hand it is needed only to see one part alone or to restore:

```bash
scripts/prune --dry-run two-factor                          # what one block would take with it
scripts/prune --template-only --pointer gemini --without-language de example
scripts/prune --restore dashboard                           # back from the recorded template version
```

Never delete a block's folder by hand, never edit `blocks.toml` to make a leftover disappear (SET-03, BLK-03).

## 9. A conversion

The same commands in way B; in way A first `scripts/convert prepare` from the fresh copy and `scripts/convert check`.
Only the added Aquarium files are pruned, and files on both sides are merged by hand (CNV-06, `aquarium-conversion`).
