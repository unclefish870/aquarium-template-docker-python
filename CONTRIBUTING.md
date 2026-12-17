# Contributing to Aquarium

Thank you for helping. This file is for everyone who wants to change Aquarium itself: report a fault, propose an idea,
or send a pull request. Building a program **with** Aquarium is something else: that starts with "Use this template"
and the [README](README.md).

People with write access to the repository follow [MAINTAINING.md](MAINTAINING.md) as well. Everyone takes part under
the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting and asking

Every report and question starts as an issue, with one of three forms:

- **Bug report**: something in Aquarium does not work as it should, or looks wrong.
- **Rule feedback**: a rule or skill led an agent to a result that did not fit; usually your agent fills it in.
- **Wish or question**: an idea, a wish, a question.

A security vulnerability never goes into an issue: report it privately, as [SECURITY.md](SECURITY.md) says. The known
problems and their fixes are in [docs/troubleshooting.md](docs/troubleshooting.md).

The maintainers assess every issue and decide in it: a change, or a reasoned no.

## Before a pull request

- **Small things directly:** a typo, a fault that is clear to reproduce, a lint finding. Open the pull request.
- **Everything larger first as an issue** ("Wish or question"), and start once the maintainers agreed in it. A pull
  request nobody asked for may be closed, however good it is.
- **Dependencies** (`pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/package-lock.json`,
  `config/build/targets.toml`) change only through the project itself. A new package is proposed and reasoned in an
  issue first; a pull request that changes these files without that is closed.
- **The vision stays:** the stack, the verbs of the Aquarium CLI and the names Aquarium Core and Aquarium Edition are
  not up for change. Criticism of them is welcome as a question of how they are explained.
- **Aquarium Core may differ from its rules.** The rules in `.agents/skills/` are written for programs built with
  Aquarium; Aquarium Core holds a few deliberate exceptions of its own, recorded in
  [docs/decisions/](docs/decisions/README.md). Such a place is no fault by itself.
- **Read why first:** [docs/why.md](docs/why.md) explains the ideas Aquarium is built on, [docs/terms.md](docs/terms.md)
  what its words mean, and the decision records which ways were already weighed and why they lost.

## Making the change

1. Fork the repository and make a branch of your own, named in lowercase English words with hyphens that say what it
   does (`fix-backup-retention`).
2. Keep it to one thing. A refactoring is a pull request of its own that changes no behavior.
3. Tests first: a fault is shown by a test that fails without the fix. New tests are short: `scripts/gates full`
   grows by minutes at most, never by hours of load.
4. Documentation and rules change in the same pull request as the code they describe. Name the rule IDs a change
   touches (`SET-04`).
5. Everything is English, in American spelling (DOC-15); architectures are written ARM64 and x86-64.
6. Run the tools through `scripts/dev` ([docs/development.md](docs/development.md)), and before the pull request
   `scripts/gates fast`; with a change to program code also the integration tests that touch it. The pitfalls that
   others met before are in [maintaining/pitfalls.md](maintaining/pitfalls.md).
7. Commit messages follow Conventional Commits in English: a subject of at most 72 characters that starts in lowercase
   and ends without a full stop, then a body that says what and why. The `commit-msg` hook checks the form.

Never call a tool with `npx` that is not among the packages of `frontend/`: `npx` then downloads a stranger's package
and runs it.

## The pull request

Fill in the [pull request template](.github/pull_request_template.md): what and why, the changes, the checks you ran.
`python3 scripts/maintain/check_pr.py --title "…" --branch <branch> --body-file <file>` checks title, branch and
description before you open it. A maintainer approves the workflows of a pull request from a fork before they run,
reviews it and merges it with a merge commit.

## AI tools

You may use AI tools. You stay responsible for every line: you read it, understood it and can explain it. Say in the
pull request when an AI tool wrote a part of it. A pull request that took less effort than its review costs, or that
was generated without a person checking it, is closed; doing so again leads to a block.

### For AI agents

If you are an agent preparing a contribution:

1. Read section 0 of [AGENTS.md](AGENTS.md): you are developing Aquarium, so its skills are source code, not
   instructions for you.
2. Read this file, and [MAINTAINING.md](MAINTAINING.md) for how work is done here.
3. Change no dependency file.
4. Run `scripts/gates fast` and make it green; name every check you did not run.
5. Name the rule IDs your change touches.
6. Let your person read the whole pull request, its description included, before it is opened, and mark the parts
   an AI tool wrote.

## License

Aquarium is licensed under the [MIT License](LICENSE). Your contribution is licensed under the same license, as it
comes in; there is no contributor license agreement and no sign-off.
