# Guide: finishing the setup step by hand

What `scripts/setup apply` leaves for the agent, in the order its `next:` lines name it, and how the step ends: green,
one commit, an honest report. The binding rules are SET-01 to SET-13 in [rules-setup-milestone.md](rules-setup-milestone.md).

## 1. The order

1. Leftovers of pruned blocks, until `apply` ends with exit 0 ([guide-apply.md](guide-apply.md) §5).
2. The program's name everywhere, and the banner (§2, §3).
3. The license, if it is not one of the five shipped texts (§4).
4. The documents: skeleton, languages, README, `AGENTS.md`, `records/` (§5).
5. The files of the deployment targets (§6).
6. The archived files and the images of the variant ([guide-decoupling.md](guide-decoupling.md)).
7. The checks, "Current state", the commit and the report (§7 to §9).
8. In WSL or a Linux VM, the signpost on the host, if the user wants it (§10).

Every layer of the project carries the same choice: the name, the license, the languages and the kept blocks are each
written in several files. A step that changes one place and forgets another leaves a project that contradicts itself.
So each part below ends with a search that proves no old value is left.

## 2. The name everywhere (SET-10)

**What `apply` already set:** `[project] name`, `version` (`0.0.0`), `description`, `license`, `authors` and
`[project.urls] Repository` (none for local only) in `pyproject.toml`; `[tool.app.repository] description_en`; the
OCI labels and `aquarium.commands`, `aquarium.cli-reference`, `aquarium.mcp` in the `Dockerfile`; `[toolchain]` in
`config/build/targets.toml`; the README; `AGENTS.md` section 1.

**What `apply` also wrote:** the program's command in the examples of `compose.yaml`, `compose.dev.yaml` and
`docs/` that showed the template's `aquarium <command>` (`docker exec … aquarium restore …` and the like).

**What follows from it without work:** the program's command in the image (`/opt/python/bin/<name>`, written by the
`Dockerfile` from `pyproject.toml`), `docs/cli.md` and the API documents (`scripts/dev scripts/generate_docs.py`).

**What the agent changes:**

- `[tool.app.repository]` in `pyproject.toml`: `topics` for the program (English, lowercase, hyphenated; the template's
  `template` and `agent-skills` go), `description_<code>` for every further documentation language (such as
  `description_de`), `homepage` if there is one (DOC-08). The GitHub "About" text and topics are set from there with `gh repo edit` only with permission.
- A check that no example still shows the template's command, also in files outside the ones `apply` reads (a
  deployment file, a README section written by hand):

  ```bash
  git grep -n -I -E "(^|[ \`\"(])aquarium (--|[a-z]+ |<)" -- . ':!.agents' ':!.claude' ':!toolchain' \
    ':!src' ':!tests' ':!frontend/tests' ':!scripts'
  ```

  A hit that shows the program's command gets the program's name; a hit of the list below stays.

**What keeps the name Aquarium, always:** the internal package `app`; the paths `/opt/aquarium`, `/run/aquarium` and
`/dev/shm/aquarium`; the image labels `aquarium.*`; the variables `AQUARIUM_*`; the stored prefix `aquarium sealed 1:`
(changing it makes stored secrets unreadable); the markers `<!-- aquarium:begin … -->`; the skills `aquarium-*`;
`[standards]` in `targets.toml`; the template's notice in `THIRD_PARTY_NOTICES.md` and the README's "Built with
Aquarium"; the banner's last line. These name the template the program is built with, not the program.

## 3. The banner (SET-10, CLI-05)

`src/app/banner.txt` shows the template's aquarium until the agent draws the program's name. The agent draws it itself,
in plain ASCII, without a tool such as `figlet` and without copying a font: a structural test fails while a program of
another name still shows the template's picture.

The form, checked by `tests/structure/test_banner.py`:

- printable ASCII, LF line ends, no tabs, no trailing spaces, at most 60 columns and 10 lines, ending with a newline;
- the first line is part of the picture, not empty;
- only the name or a picture, no other words; below it the template's line `><(((o> built with Aquarium`, exactly so
  and last, unless the user removes it.

An example for a program called `myprog`, five rows of `#`, one letter five columns wide, two spaces between letters:

```text
#   #  #   #  ####   ####    ###    ####
## ##   # #   #   #  #   #  #   #  #
# # #    #    ####   ####   #   #  #  ##
#   #    #    #      #  #   #   #  #   #
#   #    #    #      #   #   ###    ####
><(((o> built with Aquarium
```

A long name needs fewer columns per letter (three or four) or two lines of letters; a name of more than about eight
letters in five-column letters does not fit into 60 columns. Show the banner to the user once and ask whether the
line `built with Aquarium` stays; the banner greets them in the shell and above `--version` (CLI-05). Run `scripts/dev pytest tests/structure/test_banner.py` after drawing it.

## 4. The license (SET-09, LIC-01)

`apply` writes `LICENSE` with the full text of MIT, Apache-2.0, GPL-3.0-only, AGPL-3.0-only or the proprietary notice,
with the line `Copyright (c) <year> <owner>`; the template's own MIT notice moves to `THIRD_PARTY_NOTICES.md`. The
agent reads the written `LICENSE` once: the year, the owner as the user wrote it, the full text, no pointer to a web
page.

**Any other license** (BSD-3-Clause, MPL-2.0, LGPL-3.0-only and every other one, LIC-01): the user puts its full text
into `inbox/`, from the license's own source, not from memory. Then:

```bash
scripts/setup apply --from-plan records/plan.md --license BSD-3-Clause --license-file inbox/bsd-3-clause.txt …
```

`--license` is the identifier from the SPDX list; it goes into `pyproject.toml`, the image label and the README badge.
`apply` writes `LICENSE` from the file: a copyright line with a placeholder (`Copyright (c) [year], [fullname]`) is
replaced by the owner's line; a text without one gets the line above it. The agent reads the result once more: the
placeholder gone, no second owner, the text complete. A license without an SPDX identifier is `LicenseRef-<name>`.
Whether the license fits the package's tools is LIC-02 in `aquarium-stack`; every tool of the package is permissive,
so every license is possible.

## 5. The documents (SET-11, SET-12, DOC-03)

- **The skeleton.** `apply` created every document of DOC-03 the template does not bring, in the documentation
  languages: `docs/functional-spec.md`, `user-guide.md`, `ui.md`, `licensing.md`, `adr/README.md`, `CHANGELOG.md`,
  `SECURITY.md`, and `docs/glossary.md` with a documentation language besides English. Each document in `docs/` has the
  frame of DOC-03 (`Overview` with its first sentence, `See also`) and a row in the map `docs/README.md`. The template
  already brings the map, `installation.md`, `development.md`, `faq.md`, `troubleshooting.md` and the documents of the
  base; the project adds its own parts to them. The agent writes into them what the approved plan already says (the
  purpose, the deployment targets, the license, the first glossary terms); the rest grows with the step that builds it
  (DOC-09). Nothing is invented to fill a section: an open point stays visibly open.
- **What still speaks about the template.** `installation.md`, `faq.md` and `development.md` come from the template.
  `apply` removed their parts that speak only about it (SET-04): in `installation.md` how Aquarium is developed and
  the sentence on a project of one's own, in `faq.md` the questions only someone choosing a template asks (what
  Aquarium is made for and its variants, looking around before a project of one's own, converting a program), in
  `development.md` the two rows of the `check` table that run "in the template only". It wrote the project's source
  into "From nothing to a running program": the clone of its repository (its URL and its folder), or for local only
  its folder. The agent checks the result and words what is left for the program: the overview of `faq.md` names the
  program, and a question a developer of the program still asks (the AI tools, working without an agent, the updates
  of the standards) is worded for the program. A search in `docs/` for the template's repository name and for "the
  template" shows what is left; what names the Aquarium template the program is built with (its information, its
  components and licenses) stays.
- **The languages (DOC-06).** With any documentation language besides English, the `next:` line lists the
  template's documents still in English only. Each one gets the form of DOC-06: for several languages every part
  complete, the same headings in the same order, commands and paths unchanged. `docs/cli.md` and `docs/openapi.json`
  stay English (generated). A language the setup step added first gets its headings in
  `config/build/doc_headings.toml`, and a new UI language its texts in the step of the plan
  (`aquarium-frontend`, guide-languages.md).
- **Backup of the working data (BAK-08).** When the user chose not to back up the working data through the program,
  `docs/backup.md` says that the external system backs them up, and what that means for a restore.
- **The README (DOC-04).** Written from `aquarium-main/assets/templates/project-README.md`; the lines of
  `external-access` go with that block. The agent reads it once against the pruned
  blocks and the plan: no feature of a pruned block, no placeholder in angle brackets.
- **`AGENTS.md` (DOC-11).** `apply` wrote sections 1, 6 and 9. Its section 6 is a summary: the agent completes it
  with every mandatory item of the plan in short form, so that it holds all decisions without `records/`. Section 5
  gets the modules of the module cut in a few lines with the link to `docs/architecture.md`. The agent adds what the
  approved plan decided for sections 7 (a deviation the user approved, with its ADR) and 8 (a project rule in the
  rule form). A section the plan does not decide keeps its "None" line.
- **`records/` (SET-12).** `apply` added the missing files and folders; the planning records written before the
  approval are committed now, for the first time.

## 6. The deployment targets (SET-06, CTR-12)

After the name is set, one file per chosen target in `deploy/<target>/`, written and tested as
`aquarium-container` describes in `references/guide-deploy.md`: the list every file meets, the memory limit asked
there, the three steps of the start test, the target's chapter in `docs/installation.md`. `compose.yaml` and
`compose.dev.yaml` always stay. A target that cannot be tested on this machine is said, with what was checked instead.

## 7. The checks (SET-13, QUA-14)

```bash
scripts/setup check                                # the start conditions still hold
scripts/dev scripts/generate_docs.py               # docs/cli.md and the API documents with the program's name
scripts/gates verify                               # all tests, the image per architecture, start and health
```

`verify` is the level of a milestone end: it proves that the pruned project still builds, starts and answers `health`,
and that the block, orphan, owner, pointer-file and banner tests pass; without an earlier green run it always tests the
image. It runs with the test package the user chose (`config/build/gates.toml`, QUA-14); Aquarium Core's own tests stay
out, since the setup recorded the state of the tested template release. A red gate is fixed, never weakened (AUT-08). An
architecture this machine cannot build, or Docker missing, is said plainly with what was not checked; the step is then
not "done" but "done except", and the user decides.

## 8. "Current state" and the one commit

- **"Current state" (GIT-12).** `apply` wrote a provisional section 9; before the commit it says what is done (the
  setup, with the pruned blocks in one line), what comes next (M1-S2 from the plan), and the open points (a permission
  still to ask, an architecture not checked). The commit hook refuses a commit that leaves it unchanged.
- **Everything in one commit (SET-13, GIT-08).** The archived files kept in Git (`git add` them explicitly; `.gitignore`
  lets in only those), the generated documents, `records/`:

  ```text
  chore(setup): set up myprog from Aquarium v1.0.0

  Refs: M1-S1
  ```

  The version is the one in `[standards]`. With GitHub the commit is on the milestone branch; a push only within
  `permissions` (GIT-10).

## 9. The report to the user

Short and checkable: the program name and the version `0.0.0`; the blocks pruned and kept, in the user's words; the
license and owner; the variant and where the toolchain and the images now live; the files of the deployment targets
and how each was tested; what still needs the user's permission (the image mirrors, the toolchain upload, the GitHub
description); what was not verified and why; the next step from the plan. Each statement rests on a command run in
this step, never on what should have happened.

## 10. A signpost on the host (SET-05)

When the project lives in WSL or a full Linux VM, ask once whether the user wants a signpost on Windows or macOS, so
that an AI tool started there finds the project. Record the answer in `records/decisions.md`.

- **The values, in WSL:** the distribution `echo "$WSL_DISTRO_NAME"`, the Linux path `pwd`, the path for Windows
  Explorer `wslpath -w "$PWD"`, the Windows user folder
  `wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')"`. Suggest the folder
  `<user folder>\Projects\<program>` and write to it through its `/mnt/c/…` path: the signpost is a few small files;
  the project itself never goes to `/mnt/c`.
- **The files:** `AGENTS.md` from the template `aquarium-main/assets/templates/signpost.md`; the pointer files of the
  user's AI tools as in the table of SET-05 (`CLAUDE.md`, `GEMINI.md`, `QWEN.md` with `@AGENTS.md`); on Windows,
  `Open <program>.cmd` for VS Code:

  ```text
  @echo off
  code --remote wsl+<distro> /home/<user>/projects/<program>
  ```

- **In a Linux VM:** the host name the user's SSH configuration gives the VM. The VM cannot write to the Mac: show the
  user the content of `AGENTS.md` and the folder to save it in, or write it to a folder the VM shares with the Mac.
- **The check:** list the signpost folder, and compare its paths with `pwd` and `wslpath -w "$PWD"`.
- **Later:** a new name, path, distribution or AI tool renews the signpost. It is not in Git and holds no secrets.
