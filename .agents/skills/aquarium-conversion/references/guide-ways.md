# The two ways, the setup step, history and licenses

How a conversion runs in practice once the program fits: choosing the way (CNV-01), moving the work into an existing
repository, the setup step with its overlapping files (CNV-06), branches and history (CNV-07), and the licenses of
existing code (CNV-08). The rules are in [rules-conversion.md](rules-conversion.md).

## 1. Choosing the way

| The material | Recommend | Why |
| --- | --- | --- |
| a Python repository with Git, the complete source and its history | A | the history explains the code; remote, issues and contributors stay connected |
| the same, but the user wants a clean new repository | B | the user's preference; the old repository stays as it is |
| a repository in another language, also with history | B, always | its history is not the history of the Python program; the code is only the reference |
| loose files, a download, a ZIP, an export of an AI builder without its history | B | nothing to keep |
| an incomplete or partial program, parts of several | B | the template is the cleaner start |
| a program known only from its behavior (reverse engineering) | B, always | there is no source to keep |

The question to the user names the recommendation with its reason in one sentence and the other way as the
alternative. Their answer goes into `conversion_path` (PLN-05).

## 2. Way A step by step

The conversation starts in a fresh copy of the template; the existing repository lies elsewhere.

1. **Check the repository:** its path, `git status` clean (otherwise the user commits or stashes first), the default
   branch, the remotes and whether it is on GitHub. Remotes that do not belong to the user are named and asked about.
2. **Where the work goes:** on GitHub a new branch (for example `aquarium-conversion`; from M1 on the milestone
   branches of GIT-03), otherwise the default branch (GIT-02).
3. **Move the planning,** from the fresh copy, first as a dry run:

   ```bash
   scripts/convert prepare --template-owned-only --from . --target <repo> --ai-tools <tools> --dry-run
   scripts/convert prepare --template-owned-only --from . --target <repo> --ai-tools <tools>
   ```

   It copies the skills, `AGENTS.md`, the pointer files of the chosen AI tools and `records/` (never over an
   existing file, never through a link), writes `[standards]` into `config/build/targets.toml` and creates
   `records/conversion/inventory.md`, `deviation-report.md` and `screens/`. It lists the files it left untouched.
4. **A file the repository already had** (an `AGENTS.md`, a `CLAUDE.md`, a `records/`): `prepare` lists it as an
   overlap. Its content is merged now, by hand: the project's own instructions go into the project-owned sections of
   `AGENTS.md`, so that the next session loads Aquarium first.
5. **Commit** in the repository: `chore: add Aquarium planning files`.
6. **Hand over:** the user opens the AI tool in the repository; the next session starts there with the skills and the
   planning so far. The fresh copy stays: the setup step needs it.

The rest of the planning (inventory, report, plan) happens in the repository.

## 3. Way B step by step

1. The program goes into `inbox/<program>/`, listed in `records/inbox-index.md` as the reference of the conversion.
2. `records/conversion/` is created from the two templates (`aquarium-main/assets/templates/conversion-*.md`) with a
   `screens/` folder.
3. Planning, setup and the rebuild run in the template copy as for a new program, with the conversion's additions.
4. Code of the old program comes over only function by function, in the milestone that rebuilds it, and only where
   the deviation report says it complies; everything else is rewritten. A whole folder is never copied into `src/`.
5. The reference stays in `inbox/` until the closing milestone; deleting it then is the user's decision (W1).

## 4. The setup step of a conversion (CNV-06)

**Way A:**

```bash
# from the fresh copy of the template
scripts/convert prepare --from . --target <repo> --ai-tools <tools> --dry-run
scripts/convert prepare --from . --target <repo> --ai-tools <tools>
# then in the repository
scripts/convert check --way a --plan records/plan.md
```

The full `prepare` copies the whole template tree of the version `[standards]` names, without the template-only
files; another version is refused. If the fresh copy was deleted, clone the template at that version's tag again. Then
`scripts/setup apply` runs as usual, with `--version <X.Y.Z>` when the program keeps its existing version instead of
`0.0.0` (REL-08). `apply` writes `README.md` and `LICENSE` anew and removes the pointer files of AI tools that are
not named, whether they came with `prepare` or belonged to the program. Before the commit: `git diff --stat`, then
`git show HEAD:<file>` for every file of the program that `apply` changed or removed, and merge it by §5 and §7;
a pointer file of a tool the user still uses comes back as it was.

**Way B:** `scripts/setup check` and `scripts/convert check --way b --plan records/plan.md`, then the setup step of
SET-01.

`check` names what is missing: `[standards]`, the skills' checksums, a remote to the template, the history (way A),
the inventory's verdict and open placeholders in its sections 1 to 3, the report's `Status: approved on … by …`,
`conversion_path`, `migration` and a `start_kind` of conversion or extension.

## 5. Files on both sides

`prepare` never overwrites; every file the repository already has is listed and merged by hand in the setup step. The
program's content stays; it moves into the Aquarium structure. Each merge is listed in section 5 of the deviation
report.

| File | How to merge |
| --- | --- |
| `README.md` | the project README of Aquarium (DOC-04) with the program's own description, install notes rewritten for the image |
| `LICENSE` | by CNV-08 (§7): the program's license with every existing copyright line and the owner's line; the Aquarium notice stays in `THIRD_PARTY_NOTICES.md` |
| `config/build/targets.toml` | the first `prepare` wrote it with `[standards]` only, so the full `prepare` lists it; it is replaced by the template's file from the fresh copy, whose `[standards]` names the same version |
| `.gitignore` | Aquarium's entries plus the program's that still apply; entries for removed tools go |
| `pyproject.toml` | Aquarium's file; the program's name, version, description and the dependencies the report keeps move in, added with `uv add` (FMT-14) |
| `requirements*.txt`, `setup.py`, `setup.cfg`, `Pipfile` | their dependencies checked against the package (STK-01) and added with `uv add` where kept; the files go |
| `Dockerfile`, Compose files | Aquarium's; ports, volumes and settings of the old ones become settings, `/config` and `/data` (CTR-13); the old files go |
| CI workflows | Aquarium's workflows; a job without counterpart only by STK-06 (CNV-09) |
| `AGENTS.md`, `CLAUDE.md`, other agent files | Aquarium's files; the project's own instructions into the project-owned sections of `AGENTS.md` |
| `tests/` | the old tests stay runnable until the characterization and new tests cover them (CNV-09) |
| a package folder `app` | the program's package is renamed or moved into the modules of `src/app/` in its milestone; never mixed with Aquarium's `app` |

## 6. Branches and history (CNV-07)

- **Open branches:** in the inventory, each one with its last commit and what it holds; the user decides: merge
  before the conversion, keep, or delete (W1). Nothing is deleted on the agent's own decision.
- **The history stays:** no rebase of published commits, no rewrite, no force push (AUT-08). From the setup step on, one
  commit per step and a version per milestone; with GitHub milestone branches and merges (GIT-02, GIT-07).
- **A secret in the history:** the user hears at once which secret, where, and that it must be revoked or changed at
  its source; removing it from the files does not remove it from the history.
- **Publishing later:** a history that was already public stays as it is. A history never published that holds
  secrets, a file over 100 MiB, or anything the user does not want public is not published in full; the fresh start of
  FIN-10 is offered for the upload.
- **Default branch:** the rules' `main` means the repository's default branch; renaming it is offered as a preference,
  on GitHub only with permission (W4).

## 7. Licenses of existing code (CNV-08)

| The existing code | What the agent does |
| --- | --- |
| written only by the user | asks whether it goes under the license chosen for the program (LIC-01); the user's copyright line covers the original years |
| with contributions from others | lists the contributors (`git shortlog -sne`); their parts keep their license until they agree |
| contains permissive third-party code (MIT, BSD, Apache-2.0) | keeps its notices in the code and in `THIRD_PARTY_NOTICES.md` |
| the program is GPL or AGPL and stays so | `LICENSE` keeps that license with every existing copyright line and the owner's; an ordinary choice of LIC-01, no deviation and no ADR |
| embeds copyleft code (GPL, LGPL, MPL, AGPL) | replace it, call it as a separate program (LIC-03), or the user decides (W3) |
| has code without a license or with an unclear one | advises against publishing until it is resolved or replaced; the user decides (PRI-08) |

A copyright or license notice is never removed, also not in a file that is rewritten: a rewritten file that keeps
substantial old code keeps its notice.
