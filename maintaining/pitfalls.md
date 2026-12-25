# Pitfalls

Lessons from bugs and failures in developing Aquarium, each with what to do instead. Read the section of a task before
it starts; add the lesson of every bug or failure whose cause was found, unless a test now holds it
([MAINTAINING.md](../MAINTAINING.md#knowledge)).

## Tests

- **Template values.** A test never takes for granted what a project may not have: the language `de`, a building block
  (`installable-app`, `example`), the name "aquarium" (cookies, screenshots). Such places sit between block markers,
  or take the value from the project (`CSRF_COOKIE`, `PROGRAM_NAME`). Only a real probe project with its full gates
  shows these bugs, and the pruned copies of the template's tests do not
  ([release.md](release.md#3-the-release-branch)): build one before runs on GitHub too.
- **Pruned copies.** `tests/structure/` and `tests/unit/` also run in the pruned copies of `tests/template/`. A test
  against the skills never checks a fixed total, only against the skills that are there; the tests of an optional
  block and their imports sit between its markers. A new test file with block markers runs once in copies with the
  block and its dependents removed, never in a combination without the blocks that depend on it.
- **Twice in one process.** `mutmut` runs every test twice in the same process: an object usable only once
  (`sa.Column` in `parametrize`) is made per run in a function, never at module level.
- **Integration tests.** `scripts/gates fast` holds no integration tests: when a change touches program code (jobs,
  tasks, web, backup), run the integration tests that name the changed parts (`grep` in `tests/integration/`) at once.
- **Time.** A test never derives "newer" from `time.time()` or file times without setting the order itself
  (`forward_clock` in `test_cache_backend.py`); clocks of virtual machines jump back. Ballast in an end-to-end memory
  test adjusts to what it measures instead of being sized once.
- **Ballast and other processes.** Ballast that holds the memory of a whole container at a mark also follows every
  other process that comes and goes. Docker's health check (`python3 -m app health` every 30 s, some 70 MB) made it
  give room back; once the check ended, memory stayed below the mark until the ballast took the room again, and one
  reading of the watcher in that moment started the minute of the emergency mode anew (stage 1 late or not within
  120 s, on ARM64). Such a container runs with `--no-healthcheck`, and `health` is a check of its own. Prove such a
  red with samples of the container's cgroup taken from the host (`memory.stat`, 20 a second): they cost the
  container nothing, unlike `docker exec`.
- **The first open of a database.** Several processes that open a database that is not in WAL mode, a new one or a
  backup's copy, at the same moment get "database is locked" at once, whatever their timeout, while the first one
  switches it. The program opens every database in `multiwriter.opening()`, which lets the first process do so alone. A
  test that connects past it, with `sqlite3.connect`, sets `PRAGMA journal_mode = WAL` before it starts its processes.
- **Git in tests.** `tests/conftest.py` removes Git's repository variables (`git rev-parse --local-env-vars`): a hook
  or the gates pass `GIT_INDEX_FILE` to the tests, and a test's `git add` would otherwise write into their index. Never
  pass `os.environ` to `git` in a test unless that holds; the hook's variables (`PRE_COMMIT_HOME`) count too. Only a
  real commit shows such bugs.
- **Processes.** Import Django models in a test only after the program is set up (`web()`, `Bootstrap`), otherwise
  the test fails once it runs first in its worker. Never let small fake process IDs meet real ones: in a container
  the IDs count from 1 and meet those numbers sooner or later.
- **Tests that stay green.** A new test with child processes or time counts as stable only when it is green under
  load (8 in parallel, 80 runs). An outer time limit is larger than the inner one, or "timeout" hides the real cause.
  A new test is checked against the old code, which it must fail.
- **Choosing tests.** `pytest -k` with a common word picks up other tests; before concluding "a test is missing",
  read the test names of the file (`grep -n "def test"`). When another test turns red after a new one, first check
  whether the new one left something open (a SQLite connection without `closing`). Unit tests of scripts are named
  `test_<name>_script.py` where a structural test of the same name exists: `mypy` refuses two modules of one name.
- **Rare reds.** Reproduce a red that came once with a loop of 20 to 30 runs, keeping each run's whole log, and again
  at least 30 times after the fix: a bug may have two causes. Count what really ran: skipped tests are listed in the
  summary, and a test that needs a service (PostgreSQL: `AQUARIUM_TEST_POSTGRES`) skips without a word unless the
  loop starts it. The working tree stays unchanged during the runs. Force a race with a test (a monkeypatch that
  finishes in between) and check it against the old code.
- **Serial tests run alone.** A test marked `serial` measures the machine or a shared place (the free space of
  `/dev/shm` in `test_scratch.py`); started with `-n` beside other tests, it measures them and turns red either way.
  `tests/conftest.py` skips it in a worker of pytest-xdist; run it with `pytest -m serial`, as the gates do.
- **The cause first.** Never explain a rare red from reading the code and fix that: prove the cause with measuring
  points first (a throwaway image whose points write to a file under `/tmp` in the container; the source back at once,
  the image built clean afterward).
- **Freezing a worker behind a FIFO lock.** After `SIGSTOP` on a worker under write load, responses that already
  committed are still in flight over HTTP and writers already ahead of the stopped worker in sqlite-multiwriter's FIFO
  turn queue still finish first before all writes stall. Checking `written == before` once after a fixed sleep rejects
  real stalls, and freezing the same worker with a fixed pause shorter than one turn around the writer queue
  phase-locks on slower ARM64 runners. Rotate across live workers, vary the pause between tries, and watch for a
  continuous quiet window (`_writes_stopped`) after the in-flight writes drain.
- **Small changes.** After a small change only the tests it touches run, once. Before changing a text, search its old
  wording in `tests/` and `frontend/tests/`. The page's content security policy forbids Playwright's
  `wait_for_function`; use `page.evaluate`. Stop a run in the background before changing the working tree.
- **Browser tests.** `get_by_label` with a common word (`Name`) also matches the descriptions of charts: use
  `exact=True`. A color after a CSS transition is checked with `expect(...).to_have_css`, never read once. When an
  end-to-end script checks "nothing skipped", new parametrized contract cases with capability skips (SQLite) are
  deselected there. Screenshots of a view without a test of its own: a throwaway test in `tests/browser/`, removed
  afterward. Reference pictures after `--update-screenshots` are measured against `HEAD`, and pure noise is reset.

## Gates and runs

- **After an aborted gate** run the whole level again: an early red hook hides the later ones. A `full` that stopped
  at its first failure is not started from scratch: check the red part, then run each stage that never ran.
- **A run in the background** reported as failed may still be running: check with `ps` before starting the same run
  by hand (same container names). A script with `exec > >(tee …)` lives on.
- **One thing at a time in a clone.** While a commit or the gates run, nothing else starts in the same clone, no check
  either: `scripts/vue.py audit` installs `node_modules` again, and a test that reads them at that moment turns red.
- **A slow part of the mutation suite** is mostly a few mutants, not many: one that hangs, or that only slow tests
  notice, in code nearly every test runs through (`app/kernel/`). More parts do not shorten it. mutmut starts with the
  fastest test, so a test without threads, waits or processes that kills it does (`test_background_rounds.py`).
- **Filters on output** never look only for "failed", which matches test names; look for `^FAILED` and `FAIL `, and
  never show only the last line of a collected run.
- **An empty list.** `pytest $FILES` with an empty `$FILES` runs the whole suite one by one: check the list first
  (`[ -n "$FILES" ]`).
- **Durations** are taken from a real run, never estimated, and named before a long run.

## Commits and hooks

- **Before the commit message**, run the real hooks: `scripts/dev pre-commit run --hook-stage pre-commit --files
  <every changed file>`. The formatter of the frontend is Biome, not ESLint or Prettier; after a change to the API,
  `scripts/api_stability.py` compares it with the last stable version (oasdiff). Read the whole summary of the hooks,
  not only its end.
- **The real commit hook** on the working tree, without touching the index:
  `P=$PWD/.git/aquarium/probe-index; cp .git/index $P; GIT_INDEX_FILE=$P git add --all; GIT_INDEX_FILE=$P bash
  scripts/hooks/pre-commit; rm $P`. A broken index: put it aside, `git read-tree HEAD`, compare with the working tree.
- `pre-commit run --files` also takes files that are not tracked yet; no `git add -N` is needed for a run.
- **`typos`** with an explicit file path ignores the exceptions of its configuration: never pass files written in
  German one by one.
- **`standards_release.py check`** checks against `HEAD`: before the commit, only in a throwaway clone with a trial
  commit (the working tree as `git diff --binary` plus the new files).
- **Versions and tags.** Whoever changes versions or tags checks what reads the tags (`scripts/api_stability.py`
  compares with the last stable tag).

## The frontend

- Call the tools by name in the dev container (`biome`, the tools in `frontend/node_modules/.bin`); `npx <name>` only
  for packages of `frontend/`. `npx` with a name that is not there downloads a stranger's package and runs it.
- Start Vitest through `scripts/vue.py` (`scripts/dev scripts/vue.py related <file>`), never from the repository
  root, which creates a second `node_modules/` there.
- `scripts/vue.py dev` reads the texts and `ui.json` only when the server starts: after a change to them restart
  `serve` in the dev container (the account stays).
- Custom CSS classes never begin with a prefix of a Tabler component (`status-`, `empty-`, `steps-`, `timeline-`,
  `datagrid-`, `card-status-`; `WRAPPED` in `classes.test.ts`); custom styles use only the tokens of `ui.json`
  (`var(--space)`).
- When a result type gets a new field the frontend reads, update every stand-in answer in `frontend/tests`: answers
  are not checked against a schema, and a missing field breaks only at run time.

## The program's code

- A `ValueError` (or another programming error) in `src/` carries an f-string with the value
  (`ValueError(f"empty purpose: {purpose!r}")`): `tests/structure/test_texts.py` takes every `*Error("literal")` as a
  key of a translated error.
- A command of the catalog that is the first to use a verb of `FOR_ADDED_FUNCTIONS` (CLI-04) needs `verb.<name>` in
  the translation files and in `texts` of `config/build/blocks.toml`; otherwise `scripts/generate_docs.py` stops.
- A `dir` result has only one tuple field (`catalog/table.py`), or `export` breaks: further lists go into a nested
  object. Every new table needs a limit in `tests/structure/test_internal_stores.py` and a row in `docs/data.md`.
- An environment variable of a setting always wins, empty too: in Compose and deployment files offer it only with
  the setting's default.
- Example paths are written as `/data/<folder>` and `/config`; the old layout of the volumes is refused by a
  structural test, in the skills too.
- `vulture` always runs over everything: a part without a caller shows only there.
- `SQLITE_TMPDIR` and `TMPDIR` are read by SQLite once, at `import sqlite3`; set later, they do nothing. In the
  program image SQLite is built into Python; for a C prototype use a throwaway container with a compiler.
- A limit never rests on `RecursionError`: Python measures it against the real stack, and the runners of GitHub have
  an unlimited one (`ulimit -s`), where 100,000 nested brackets decode that fail at 8 MiB. Count the depth yourself,
  as `decode_json` does; `ulimit -s unlimited` in the dev container shows what the CI sees.
- Code never counts on the user ID having a name: the image runs as 10001 and the CI's dev container as 1001, neither
  in `/etc/passwd` and without `USER`, so `getpass.getuser()` raises `OSError` (asyncssh asked for it on every SFTP
  connection). Locally the dev container runs as 1000, which has a name, and hides it; `docker run --user 10001:0`
  with the dev image shows what the image sees.
- A file the tests read but Git does not hold, such as `reference/reference.sqlite`, is built by the tests' own setup
  (`tests/support/databases.py`), never as a side effect of another test: the order is random (QUA-09), and the CI
  starts from a fresh checkout. Locally the file from an earlier run hides the gap; delete it to see what the CI sees.

## Build and toolchain

- **New toolchain files before a release.** Never download `from = "release"` files directly from their upstream
  `source` URL in CI or on another machine: every archived file is fetched once during development and then comes
  exclusively from our own repository. Run `scripts/update_toolchain check-released` after `update` or `add`; if any
  `from = "release"` file is in no published release yet, stage it with the owner's confirmation
  (`scripts/update_toolchain stage --confirm`), and `scripts/update_toolchain fetch` picks it up automatically
  everywhere (CI, release pull requests, and other machines).
- **A published release cannot be repaired.** GitHub locks it for good: no further attachment, no moved tag, and the
  name of the tag is lost even when the release is deleted. Never publish something incomplete to add the rest later,
  and never test on a real tag name: a try stays a draft or goes to a throwaway repository.
- **An honest build time** comes only from `docker compose build --no-cache --pull` in a fresh clone; then count the
  `CACHED` lines in the log. The build cache is limited; a full disk shows as strange errors first.
- **BuildKit** loads the base image into its own cache, not into `docker images`: a script that needs it locally pulls
  with `--pull missing`.
- **Host scripts** are written for bash 3.2 and the BSD tools (no `mapfile`, no empty arrays under `set -u`) and
  checked in the image `bash:3.2`. Lines are at most 100 characters in Python, 120 in shell.
- **Images that create certificates at start** (MariaDB) fail when the clock jumps back: prove a single crash there
  with `docker logs` of a trial start before cleaning up, which removes the logs.

## Hooks of the AI tools

Gemini CLI measures hook timeouts in milliseconds (`30000`), Claude Code and Antigravity in seconds (`30`).
`scripts/agent_format.py` calls `docker compose run` only with an existing dev image, without fetching or building,
and skips files outside its own repository. Antigravity runs a hook in `.agents/` or in the repository root: the
commands try `../scripts/…` first, then `./scripts/…`.

## Large changes across many files

- **Save the working tree first** (a `tar` in a temporary folder). Build ranges as character offsets only with masks
  of equal length (code blocks!), and check every replacement against the word at its place. YAML heads
  (`license: MIT`), docstring arguments and keys are code; a word in capitals can be the start of a longer one
  (`LOG` in `LOGIN`); outside interfaces (`asyncio.CancelledError`, `aria-labelledby`) stay. Afterward compare the
  whole change line by line with the saved tree.
- **After replacing `old` with `new`**, also search `<new>[a-z]` and the plural forms.
- **Longer names make longer lines.** Wrap only what is clearly prose: in Python by `tokenize`, only comment lines and
  docstrings; in Markdown never table rows. Then check: the syntax tree without docstrings equals `HEAD` with the
  replacements, the tables keep their number of columns, the word diff shows only the names. ruff's import sorting
  moves block regions: look at the markers afterward.
- **After moving a file**, `git grep --untracked` finds the references left behind, also inside the moved files; every
  file has exactly one owner in `config/build/blocks.toml`, and `ROOT = Path(__file__).parents[n]` moves along.
- **Never `ruff format .`:** ruff also formats the Python blocks in Markdown, and so the skills. Format Python files
  only (`scripts/dev ruff format <file>` or `scripts/gates fast`). An exception always carries its reason:
  `# noqa: CODE - reason`, `# type: ignore[code]  # reason`, `Any` with `# Any (QUA-02): …`.
