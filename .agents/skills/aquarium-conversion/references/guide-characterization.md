# Characterization tests, screens, and rebuilding a module

How the old program's behavior and look are pinned down before anything changes (CNV-05), and how a module is rebuilt
so that they stay what the user approved. The rules are in [rules-conversion.md](rules-conversion.md); test levels and
gates in `aquarium-testing`.

## 1. What a characterization test is

It records what the program does today, right or wrong, so that the rebuild can prove it does the same. It is not a
specification: whether a behavior stays is the user's decision in the deviation report. A recorded behavior the
user wants changed is changed on purpose, in its own plan item, never by accident.

## 2. Choosing the cases

Per function of the deviation report, the cases that show what it does:

- **Typical:** the inputs the users really give, from the old tests, the manual, sample data, the screens.
- **Edges:** empty, one, many; the largest allowed; zero and negative numbers; rounding; dates across a month, a year
  and a change of daylight saving time; time zones; non-ASCII names; duplicates; missing optional fields.
- **Refusals:** invalid input, missing rights, a missing file, a service that does not answer: the message and the
  exit code or status.
- **Effects:** what it writes: rows in its database, files, messages to other services, the order of all of these.

A case that shows a likely bug is recorded as it is and marked: `"suspected_bug": "rounds half down"`. The user
decides in the report whether it stays.

## 3. Recording

The old program runs in its throwaway container or in the playground (CNV-02, PRI-15), never on the host; for way A
from the repository as it is before the module's rebuild, for way B from `inbox/<program>/`. A small recorder feeds
each case to it through the way users reach it (its CLI, its HTTP routes, a function call for a library) and writes
one file per case:

```json
{
  "function": "invoice-total",
  "case": "rounding-half-cent",
  "given": {"invoice": "2026-0042", "items": [{"net": "10.005", "rate": "0.19"}]},
  "call": "GET /invoices/2026-0042",
  "output": {"total": "11.91"},
  "exit_code": 0,
  "effects": {"rows": {"invoice": 1, "item": 1}},
  "normalized": ["created_at", "id"],
  "suspected_bug": null
}
```

`given` is the state before the call, `call` how the old program was reached, `output` and `effects` what it did.

- **Where:** `tests/characterization/<module>/<function>--<case>.json`, data only; the folder belongs to `[project].files`
  in `config/build/blocks.toml` like the module's tests (BLK-03).
- **Normalize** what changes from run to run (time stamps, generated IDs, order without meaning, temporary paths)
  before writing, and name each normalized field in the file; the test normalizes the same way.
- **Data:** synthetic, or an anonymized copy; never the users' real data, never a secret (SEC-06).
- **The recorder** is a throwaway tool: it lives in `playground/` or the throwaway container and goes when the
  recording is done (PLN-20). The recordings are committed; the recorder is not.

A program in another language is recorded the same way: through its interface, not its code. Reverse engineering
records what can be observed safely; what cannot be observed is a question to the user, not a guess.

## 4. Checking the new program against them

The new program's test reads the recorded cases of its module and runs each through the new command, at the
integration level with the fixtures `cli(...)` and `web()` (`aquarium-testing`):

```python
CASES = sorted(Path("tests/characterization/invoices").glob("invoice-total--*.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_the_total_is_the_old_programs(path: Path, cli: Callable[..., Run]) -> None:
    case = json.loads(path.read_text(encoding="utf-8"))
    given = case["given"]
    assert cli("new", "invoice", given["invoice"]).code == ExitCode.SUCCESS
    for item in given["items"]:  # the state before, made with the new program's commands
        cli("new", "item", "--invoice", given["invoice"], "--net", item["net"], "--rate", item["rate"])
    run = cli("type", "invoice", given["invoice"], "--json")
    assert run.code == case["exit_code"], run.stderr
    assert json.loads(run.stdout)["total"] == case["output"]["total"]
```

- File: `tests/integration/test_<module>_characterization.py`, one per module; the mapping from the old way of calling
  to the new commands lives in the test, the recording stays as it was taken. Normalized fields are left out of the
  comparison or normalized the same way.
- Before the module exists the test is red: it is the first test of the module's milestone.
- A behavior the user decided to change: the case file and its test change in the same step, the commit and the test
  name the acceptance criterion ID. A case is never deleted to make a test pass.
- The characterization tests run in the gates like all tests, in `check` when a change can reach them; they stay after
  the conversion as the guard of the approved behavior.

## 5. The look

1. **Before:** the reference screenshots in `records/conversion/screens/`, named as the rebuilt views will be (see
   [guide-assessment.md](guide-assessment.md) §7).
2. **The tokens:** colors, fonts, spacing, radius, sidebar and header of the old interface go into
   `config/frontend/ui.json`, as for a finished design in the design phase (PLN-16, UI-11); the contrast check of
   `ui.json` must pass (UI-14), so a color too weak becomes the nearest one that passes.
3. **After each rebuilt view:** a screenshot of the same screen, same width, same state, light theme, with the same
   sample data, captured with Playwright against the development program (a throwaway browser test that writes into
   `records/conversion/rebuilt/`, not committed as a test).
4. **Side by side:**

   ```bash
   scripts/convert screens --old records/conversion/screens --new records/conversion/rebuilt \
     --out records/conversion/comparison
   ```

   It writes `<screen>-compare.png` for each pair and `comparison.md`, and lists screens missing on either side.
5. **Together with the user:** each pair is looked at, not measured pixel by pixel. A difference the rules force
   (Tabler's frame, Lucide instead of another icon set, a contrast) goes into section 6 of the deviation report with
   its rule; any other difference is fixed or approved by the user.

The permanent screenshot tests of the program (`tests/browser/test_screens.py`) are separate: they guard the new look
after the conversion, against references of the new program.

## 6. Rebuilding a module step by step

One module per milestone (or several small ones), in the order of the plan:

1. **Its characterization cases** recorded and committed; its characterization test written, red.
2. **Test first** per acceptance criterion, then the use case, the catalog command, the view, by the area skills;
   one commit per step, each step builds and passes the gates.
3. **No new function in a conversion step.** A change of behavior the user approved is its own step with its test;
   a new wish goes into the inbox and the plan (PLN-18), not into the rebuild.
4. **Green:** the characterization test, the new tests, the screens compared and approved.
5. **The old part goes** in the same milestone: in way A the module's old code, its old tests once covered (CNV-09),
   its old configuration; in way B nothing of it was copied. At the end of a milestone no function runs on two paths.
6. **Its data:** once the module owns its tables, the import of the old data is built and tested on copies
   ([guide-data-migration.md](guide-data-migration.md)).

Structure changes and behavior changes never share a step: a step that moves code proves with the same tests before
and after that nothing changed; a step that changes behavior changes its tests first.
