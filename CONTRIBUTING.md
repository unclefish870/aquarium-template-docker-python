# Contributing to Aquarium

Thank you for helping. This guide is for everyone who wants to change Aquarium itself: report a bug, propose an
idea, or send a pull request. Building a program **with** Aquarium is something else: that starts with "Use this
template" and the [README](README.md).

People with write access to the repository also follow [MAINTAINING.md](MAINTAINING.md). Everyone takes part under
the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting and asking

Every report and every question starts as an issue, with one of three forms:

- **Bug report**: something in Aquarium does not work as it should, or looks wrong.
- **Rule feedback**: a rule or a skill led an agent to a result that did not fit; usually your agent fills it in.
- **Wish or question**: an idea, a wish or a question.

Never report a security vulnerability in an issue: report it privately, as [SECURITY.md](SECURITY.md) explains.
Known problems and their fixes are listed in [docs/troubleshooting.md](docs/troubleshooting.md).

The maintainers assess every issue and decide in it: a change, or a decline with its reasons. Once a fix is merged,
you hear back in the issue: what was fixed and the release it ships with.

## Before a pull request

Ask first, so that nobody puts work into something that cannot be merged:

- **Small things directly:** a typo, a bug that is easy to reproduce, a lint finding. Open the pull request.
- **Everything larger as an issue first** ("Wish or question"), and start once the maintainers have agreed in it. A
  pull request nobody asked for may be closed, however good it is.
- **Dependencies** (`pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/package-lock.json`,
  `config/build/targets.toml`) change only through the project itself. Propose a new package in an issue first, with
  its reasons; a pull request that changes these files without that is closed.
- **The [tech stack](README.md#tech-stack) is not simply changed.** A part of it is replaced, added or removed only when
  it is really necessary, and only after the owner has agreed to it in an issue that gives the reasons. A pull request
  that changes the stack without that is closed.
- **The vision stays:** the verbs of the Aquarium CLI and the names Aquarium Core and Aquarium Edition are not up for
  change. Criticism of them, and of the stack, is welcome as a question of how they are explained.
- **Aquarium Core may differ from its own rules.** The rules in `.agents/skills/` are written for programs built with
  Aquarium; Aquarium Core keeps a few deliberate exceptions of its own, recorded in
  [docs/decisions/](docs/decisions/README.md). Such an exception is intended, not a bug.
- **Read why first:** [docs/why.md](docs/why.md) explains the ideas Aquarium is built on,
  [docs/terms.md](docs/terms.md) what its words mean, and the decision records which alternatives were already weighed
  and why they lost.

## Making the change

1. Fork the repository and create a branch, named in lowercase English words joined by hyphens that say what it does
   (`fix-backup-retention`).
2. Keep it to one thing. A refactoring is a pull request of its own that changes no behavior.
3. Tests first: a bug is shown by a test that fails without the fix. New tests are short: `scripts/gates full` grows
   by minutes at most, never by hours of load.
4. Documentation and rules change in the same pull request as the code they describe. Name the rule IDs a change
   touches (`SET-04`).
5. Everything is in English, with American spelling (DOC-15); architectures are written ARM64 and x86-64.
6. Run the tools through `scripts/dev` ([docs/development.md](docs/development.md)), and before the pull request
   `scripts/gates fast`; for a change to program code, also the integration tests it touches. The pitfalls others met
   before you are in [maintaining/pitfalls.md](maintaining/pitfalls.md).
7. Commit messages follow Conventional Commits in English: a subject of at most 72 characters that starts in
   lowercase and does not end with a period, then a blank line and a body that says what changed and why, in lines of
   at most 72 characters. No line credits an AI tool, neither as a co-author nor as "Generated with …"; the
   pull request says which parts an AI tool wrote. The `commit-msg` hook checks all of this. For example:

   ```text
   fix(setup): add a UI language after the pointers are pruned

   The setup placed a new language before the first pointer section
   of the manifest and failed once the pointers were pruned. It now
   falls back to the project section, then to the end of the file.
   ```

Never call a tool with `npx` that is not among the packages of `frontend/`: `npx` would download a stranger's package
and run it.

## The pull request

Fill in the [pull request template](.github/pull_request_template.md): what and why, the changes, the checks you ran.
The title has the form of a commit subject (`fix(setup): …`). Under "Checks" each check is a line of a list (`- …`):
the gates you ran and the tests that prove the change, never only a check that reads texts.
`python3 scripts/maintain/check_pr.py --title "…" --branch <branch> --body-file <file>` checks the title, the branch
and the description before you open it. A maintainer approves the workflows of a pull request from a fork before they
run, reviews it and merges it with squash and merge.

The CI runs in three stages, on x86-64 and ARM64, each in as many jobs side by side as GitHub allows
([MAINTAINING.md](MAINTAINING.md#a-piece-of-work-from-its-issue-to-its-merge)):

| Stage | When | What | Aim | At most |
| --- | --- | --- | --- | --- |
| pull request | every pull request | the short `check`: the fast gates and the unit, contract and structural tests | 5 minutes | 10 minutes |
| merge | every push to `main`, after a merge | `check` with the integration, browser and stress tests and the image | 15 minutes | 30 minutes |
| release | the pull request of a release | `full`, with the pruned program, and the whole mutation suite | 45 minutes | 60 minutes |

A stage that takes longer than its aim is a defect the maintainers fix, by faster tests or more parts at once, never by
dropping tests. A test that fails by chance leaves the run at once and gets an issue; no release ships while such an
issue is open. A red `main` comes first: it is fixed or its merge reverted before the next merge.

## AI tools

You may use AI tools. You stay responsible for every line: you have read it, understood it and can explain it. Say in
the pull request which parts an AI tool wrote. A pull request that took less effort to make than it costs to review,
or that was generated without a person checking it, is closed; repeating that leads to a block.

### For AI agents

If you are an agent preparing a contribution:

1. Read section 0 of [AGENTS.md](AGENTS.md): you are developing Aquarium, so its skills are source code, not
   instructions for you.
2. Read this guide; [MAINTAINING.md](MAINTAINING.md) is for people with write access, but its section
   [Language and form](MAINTAINING.md#language-and-form) holds for you too.
3. Change no dependency file and no part of the tech stack.
4. Run `scripts/gates fast` until it is green; name every check you did not run.
5. Name the rule IDs your change touches.
6. Have the person you work for read the whole pull request, its description included, before it is opened, and
   mark the parts an AI tool wrote.

## License

Aquarium is licensed under the [MIT License](LICENSE). By submitting a contribution, you agree that it is licensed
under the same license (inbound = outbound). There is no contributor license agreement and no sign-off.
