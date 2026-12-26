# Tools to maintain Aquarium

These tools keep Aquarium's own repository in order: its rule set, the files generated from it, the pictures of its
README, its pull requests and releases. They belong to the template only; the setup step removes this folder from
every program built from it (SET-04). Each tool says how to call it at its top; when to call it is in
[MAINTAINING.md](../../MAINTAINING.md) and the files of [maintaining/](../../maintaining/).

Where they run: the tools marked "host" need what only the host has (Docker, `gh` signed in, the network) and take the
host's `python3`, 3.9 or newer (3.11 for `release_scope.py` and `tabler_reference.py`, 3.13 for
`release_proof.py`, `probe_project.py transfer` and `scripts/standards_release.py`, which use `scripts/prune.py`); the others run in the dev container, `scripts/dev python scripts/maintain/<tool>`.

## The rule set and what is generated from it

After a change to a skill, in this order: the index first, since it is one of the files the checksums cover.

| Tool | Writes or checks | `--check` |
| --- | --- | --- |
| `rule_index.py` | the rule index `.agents/skills/aquarium-main/references/index.md` from the rule files | yes |
| `rule_checksums.py` | the `SHA256SUMS` of every skill (PRI-06) | yes |
| `rule_form.py` | the form of every rule (PRI-10) and its ID against `rule_outline.toml` | always checks |
| `pointer_skills.py` | the pointer skills for Claude Code in `.claude/skills/`, after a change to a skill's head | yes |
| `path_hints.py` | the path hints of Claude Code, GitHub Copilot and Cursor from `path_hints.toml` (DOC-12) | yes |
| `scripts/chat_package.py` | the chat package in `chat/` (DOC-13); a script of every project | yes |

## The variants

| Tool | What it does | Runs |
| --- | --- | --- |
| `variant_parts.py` | `check` stops a change to what one variant has for itself until the others follow or `confirm` says that it is that variant's alone; a test runs it | dev container |
| `pruned_copies.py` | says which copies of the program without some of its parts a change needs tested, for `scripts/gates check` | dev container |

## Sessions, pull requests, releases and the history

| Tool | What it does | Runs |
| --- | --- | --- |
| `check_commit.py` | a commit message: its form (GIT-08), a body and no trace; the `commit-msg` hook runs it here | host |
| `check_pr.py` | a pull request: title, branch, the sections of its description, no trace | host |
| `check_push.py` | `ready TEST ...` runs the short check, the fast gates and the test files of what changed; otherwise the lock before a push, a new pull request and a run by hand ([MAINTAINING.md](../../MAINTAINING.md#locks)): the state was green here, `main` takes none, a tag is a release on a green `main`, no other run is going; the `pre-push` hook runs it | host |
| `guard_command.py` | the lock before a command of an agent: refuses what goes past the checks, asks before what the maintainer decides; the hooks before a tool call of Claude Code, Antigravity and Gemini CLI run it | host |
| `release_proof.py` | the proof a release branch needs before its push: the one test project (none when only the version and texts differ from the last candidate) and the attachments, checked, and the short check of the branch, which it runs; writes `.git/aquarium/release-green` | host |
| `check_release_notes.py` | the page of a release: the same parts and headings in the same order on every page, nothing that tells what Aquarium is, every change with its account and pull request, no trace | host |
| `release_scope.py` | the first step of a release: the pull requests merged since the last release tag by type, whether the code of Aquarium Core changed, every open issue with its labels; changes nothing | host |
| `scripts/standards_release.py` | `level` proposes major, minor or patch from the changes since the last release tag, names every reason and says whether a release candidate has to come first; `check --version` checks a release: no version skipped, none too low ([the table](../../maintaining/release.md#the-version)), the form of its page; `notes` writes the page; `publish <tag>` checks the draft whole and, with `--confirm`, is the only way it goes online; `ci-green` and `version` are steps of the release workflow | host |
| `after_merge.py` | after a merge (`--pr <n>` or `[BRANCH]`): checks it was a squash merge matching any remaining local branch tip, brings `main` up to date, deletes the local branch if still present, names the fixed issues of others that wait for their reply | host |
| `session_start.py` | the start hook of Claude Code, Gemini CLI and Antigravity: tells the agent whether it develops Aquarium or builds a program with it, and which rules apply, from `origin` and the account's rights on GitHub | host |
| `traces.py` | what does not belong in the repository: decision and session numbers, how the template came about, a line crediting an AI tool, German in English text; `--file` checks files, where German counts only as prose | host |

## The pictures, the Tabler reference, the test project and the patched extension

| Tool | What it does | Runs |
| --- | --- | --- |
| `readme_pictures.py` | the pictures of the README in `.github/readme/`, always the same way | host |
| `tabler_reference.py` | the offline reference `docs/reference/tabler/` of the Tabler version in the lock, from `tabler_reference.toml`, after every update of `@tabler/core` | host |
| `probe_project.py` | a throwaway project from the working tree, set up as a user would; the test project of a release | host |
| `test_multiwriter` | the test suite of sqlite-multiwriter with Aquarium's patch (ADR 0019): plain, with AddressSanitizer and with ThreadSanitizer; after every change of the patch, of the extension or of SQLite | host |

The lists a person edits are data beside their tool: `rule_outline.toml`, `path_hints.toml`, `tabler_reference.toml`.
`ruff.toml` holds the oldest Python each tool may meet.
