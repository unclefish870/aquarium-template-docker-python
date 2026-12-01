# Building the loop: the Python side

How to get from a report or a red gate to one command that goes red on exactly this bug, and how to keep it fast and
certain. The interface side is [guide-interface.md](guide-interface.md); reading a running program's status, events
and log is `aquarium-operations` guide-diagnosis.

## 1. From a report to a loop

| The user brings | First | Then the loop |
| --- | --- | --- |
| an error ID (`E-3F9A`) | `type error E-3F9A` in the running container (`docker compose exec app <program> type error E-3F9A`, role `operate`): the event, the fields, the masked traceback | the command or request and its input from the record, as a `cli` or `web` test |
| a 500 or 503 with a request ID | `dir event --level warning --since 1h` around that time; the container log for that ID and the stacks (`docker compose logs --since 1h app \| grep 'request_id=<id>'`) | the same request through the `web` fixture |
| a command that ends with an error | the command again with `-vv` (debug details on stderr) in the dev container: `scripts/dev python3 -m app -vv <verb> …` | the same command line through the `cli` fixture |
| wrong data on a page | which API call fills it (the browser's network tab, or the view's query in `frontend/src/`); the call alone through `web` | if the answer is right, the bug is in the interface ([guide-interface.md](guide-interface.md)) |
| "it worked last week" | the version they run (`status`), `git log` since that tag | bisect (§4) |

The traceback names the line where it failed, not the line that is wrong: read up the frames to the first one in the
program's own code, then ask which value there was not what the code assumed and where it came from.

Data from the user's installation (a file, a record, an export) comes into a test only anonymised: names, addresses,
amounts and texts replaced unless the bug depends on them, and never a secret. Small data is written into the test as
literals; a larger file goes next to the module's tests as a fixture, with a comment that says what it shows.

## 2. pytest as the loop

| Option | Use |
| --- | --- |
| `<file>::<test>` or `-k "<words>"` | only the test that shows the bug |
| `-x` | stop at the first failure |
| `-l` (`--showlocals`), `--tb=long` | the local values of every frame in the traceback: often the probe that is needed |
| `--lf`, `--ff` | the last failures only, or first |
| `-n 0` | one process: the output in order, no worker in between |
| `-p no:randomly` | the order of the file, not shuffled |
| `--randomly-seed=<seed>` | the shuffled order of a red run again; every run prints its seed in its first lines |
| `--timeout=20` | a hang becomes a failure fast; the timeout prints the stack of every thread, which names where it waits (the default is 300 s) |
| `-s` | output of the code under test to the terminal instead of being captured |
| `--durations=10` | the slowest tests, when the loop itself is too slow |

What the configuration in `pyproject.toml` turns into failures, and what they mean:

- **`SocketBlockedError`, `SocketConnectBlockedError`**: the code under test reached the network; only `127.0.0.1` and `::1` are allowed. Either
  a call out that should go through `outgoing` and a fake, or a test that forgot its fake.
- **`ResourceWarning`, `PytestUnraisableExceptionWarning`**: a file or a connection was left open. The test that fails
  is the one in which the garbage collector found it, often not the one that opened it: run the file with
  `-p no:randomly -n 0`, then halve it until the opener is found.
- **A failing `xfail`** (`xfail_strict`): the bug it marked is fixed, or another one hides it. Remove the mark; never
  keep a test as `xfail` to get green.

The `events` fixture captures the log records of a test: `logged(events, Event.X)` gives one record's fields, a better
probe than reading the log by eye.

## 3. Tightening the loop

- **Narrow the scope:** the use case against its fake (`aquarium-testing` guide-writing-tests §3) is milliseconds; the
  `cli` fixture is a wired program; a `serve`, a browser or the image are seconds to minutes. Go down to the lowest
  level that still shows the symptom.
- **Pass time in:** code that reads the clock takes a `now: Callable[[], datetime]`, as the platform's limits and the
  audit do; the test passes a fixed time. A test that sleeps to let time pass is slow and flaky at once.
- **Pass randomness in:** a seed, an ID generator, an order. The bug then appears on every run, not on some.
- **Keep the filesystem to the test:** `tmp_path`; inside a Hypothesis test `tmp_path_factory.mktemp(...)`, since
  `tmp_path` is shared by all its examples.
- **Assert the symptom:** the wrong value against the right one, the message the user saw, the exit code; not "no
  exception".

## 4. Bisect

When it worked at a known commit or tag and fails now:

1. The working tree must be clean: bisect checks out other commits. Changes of the agent's own are committed or set
   aside first; changes the agent did not make are the user's, and the user decides.
2. Write the check as a script **outside the tracked files**, so that checkouts do not change it:
   `.git/debug/bisect.sh`, which runs the test or the command and exits `0` when good, `1` when bad, `125` when this
   commit cannot be judged (it does not build, the test cannot run there).
3. `git bisect start <bad> <good>`, then `git bisect run .git/debug/bisect.sh`. Each step builds the dev image anew
   when the `Dockerfile` or a lock file differs; `scripts/dev --no-build` skips that when the step's own environment
   does not matter, and the script answers `125` when it fails for that reason.
4. Read the commit it names: `git show <commit>`. The bug is in what changed there, or in what the change made
   reachable.
5. Always `git bisect reset` at the end, even when it was interrupted; then `git status` must be as before.

The same works for time: the measurement as the check, a threshold between the good and the bad numbers.

## 5. Flaky, timing and order

1. **Get it red again.** The seed of the red run (`--randomly-seed`); the test alone, in its file, with `-n 0` and
   with `-n 4`. Then raise the rate inside one container instead of starting one per run:

   ```bash
   scripts/dev bash -c 'for i in $(seq 50); do pytest -q -x -p no:randomly <file>::<test> || exit 1; done'
   ```

   A bug that fails in half the runs can be worked with; one in a hundred cannot yet: add load (`-n 8` on its file),
   shorten a timeout in the test, or repeat the critical part inside the test.
2. **Red only with others:** another test left something behind in the same worker. `tests/conftest.py` cleans up
   with autouse fixtures what a started program leaves (database claims, cache shards, documents, audit threads, root
   log handlers, the flag `serve` sets); a new kind of resource needs its own. A test that runs `git` must drop the
   inherited `GIT_*` variables first. Find the polluter by running the failing test after halves of the file.
3. **Red alone now and then:** a wait for a time instead of a state, an order of events taken for granted, a clock
   read twice, two processes or threads on one file. Wait for the state (a condition with a deadline, Playwright's
   `expect`); pass the time in; make the order explicit.
4. **Fixed** when the loop of step 1 stays green across several seeds and the parallel run. Report the cause; "it
   passed three times" is not one.

A flaky test is never retried, marked, skipped or given a longer wait to get green (AUT-08).

## 6. Hypothesis

- The red run prints the **falsifying example** (`Falsifying example: test_x(text='\x00a')`), already shrunk. That
  is the minimal case.
- The local example database (`.hypothesis/`, not committed) replays it first on the next run, so the loop stays red
  until it is fixed; `--hypothesis-seed=<n>` repeats a whole run.
- Keep it for good: an `@example(...)` on the property test, or a plain test with the value, named for the behaviour.
  Fix, then let the property run again with the `full` profile once (`HYPOTHESIS_PROFILE=full`).

## 7. A probe that answers

| The question | The probe |
| --- | --- |
| which value arrives here | an assertion on it in the test, or `-l` on the failure |
| does this branch run at all | a tagged log line in it, or a `pytest.raises` that names it |
| which of two layers changes the value | one tagged line at each boundary, the same tag |
| what the database holds after the step | read it through the module's own query in the test, not with a second connection |
| which process or thread holds a lock | `--timeout` and its stacks; in a running program the Watcher's stacks (`aquarium-operations`) |
| how long a part takes | a measured run (`aquarium-operations` guide-performance §2), never a log of times |

Every probe is removed before the commit (SKILL §4).
