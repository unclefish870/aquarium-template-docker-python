# Guide: refactoring in an Aquarium program

How the structure of code is changed without changing what it does. Not binding by itself; the rule is QUA-15 in
[rules-code.md](rules-code.md), with the table of smells and what helps against each. Restructuring modules and public
interfaces is in `aquarium-architecture` guide-review; characterization tests for a conversion in `aquarium-conversion`.

## 1. When, and how much

| Moment | What may be refactored |
| --- | --- |
| before a feature that the current shape makes hard | the code the feature will touch: first make the change easy, then make the easy change |
| after a fix that showed a weakness | the code around the fix, as the next commit |
| a review finding | what the finding names |
| the user asks to clean up a unit | the whole unit, types and names included |
| the agent passes a smell elsewhere | nothing; a line in the report or the suggestions list (PLN-13) |

A refactoring that cannot be cut into green steps, or that changes the module cut or a public interface, is a plan
change (PLN-10, ARC-03): present it with what it gains and costs, the user decides.

## 2. The safety net

1. **Run the tests of the code first** and note the result. A red test before the refactoring is not the
   refactoring's fault; say so and do not start on red.
2. **No tests that pin the behaviour?** Write characterization tests: call the code with typical inputs and the odd
   ones (empty, one, many, the boundary values, the error paths) and assert what it returns and changes **today**,
   including what looks wrong. A test that pins a plain bug says so in its name
   (`test_counts_hidden_files_although_skip_hidden_is_set`) and in the report, so a later fix is not mistaken for a
   regression. The inputs stand in the test itself, not in a sample file that may change.
3. **Keep them.** Characterization tests are part of the refactoring's diff, not extra scope; a test of
   `src/app/<path>/x.py` lies in `tests/unit/<path>/` (QUA-13).

The tests that passed before pass after, **unchanged**. A test that has to change shows a change of behaviour: either
the step was not a refactoring, or the test tested the inside rather than the behaviour. In the second case the test is
rewritten in a step of its own first, against the behaviour, while the old code is still in place.

## 3. Small steps

One transformation at a time, the touched tests after each:

| Transformation | In Python | Watch |
| --- | --- | --- |
| extract a function | a named function, private (`_name`) unless others need it | it takes what it reads and returns what it produces; no new side effect |
| inline a function | its body at the one place that calls it | only when the name added nothing |
| rename | the name everywhere, with `git grep` for strings, docs and tests | a public name is a change of the interface (§5) |
| introduce a parameter object | a frozen dataclass for values that travel together | the callers build it once |
| replace a flag with two functions | `render_pdf`, `render_html` | every caller picks one |
| replace a conditional with a mapping | `{Kind.CSV: _write_csv, Kind.JSON: _write_json}` | a missing kind fails loudly, never falls through |
| move a function to its data | into the domain module that owns the value | the import direction stays as import-linter allows |
| split a module | one file per responsibility in the same layer | `__all__`, `blocks.toml` owner, the mirror tests move along |
| replace a primitive with a value type | a frozen dataclass or `StrEnum` in the domain | parsing at the boundary, the type inside |
| remove dead code | delete it; vulture confirms | a use only in tests is no use |

Between steps the program works and the fast checks are green. If a step goes red, take it back instead of fixing
forward; a smaller step usually exists.

## 4. Smells, read with Aquarium eyes

The table in QUA-15 names the smell and what helps. Points that are easy to get wrong:

- **Duplicated logic** is abstracted on the third copy (QUA-07). Two similar functions often differ in what will vary;
  the third shows the shape. A duplicated **fact** goes at once (PRI-13).
- **Long function**: ruff's limits signal it. Split by meaning, never by line count; a deep module with a small
  interface and a long, clear inside is good design.
- **Data class**: in Aquarium a frozen dataclass without behaviour is the right tool for a value. The smell is a
  function elsewhere doing what belongs with the value.
- **Feature envy across modules**: the fix is never to import the other module's inside. Move the function into the
  module that owns the data and call it through its public interface (ARC-04), or give the caller a port.
- **Switch on a kind**: one `match` over an `Enum` in the domain is fine; the same `match` in several use cases is the
  smell.
- **Speculative generality**: a `Protocol` with one implementation and no fake, a parameter no caller sets, a base
  class with one subclass. Removing it is a refactoring.
- **A comment that explains what**: rename or extract, then delete the comment.

## 5. Public names

A rename or a signature change that reaches past the module:

- **Inside the module** (a private function, a local name): change it, mypy and the tests confirm.
- **The module's public interface** (`__all__`): list every importer (`git grep "from app.modules.<m> import"`) and
  change them in the same step; `bootstrap.py` and the catalog are the usual ones.
- **A catalog command, a setting, an API field, a text key, a table column**: not a refactoring. They are the
  program's interface or its stored data; changing them is a planned change with its migration, docs and texts
  (`aquarium-backend`, `aquarium-data`).
- **A new member of an enum or a new field**: add it so existing order and stored values stay as they are, usually at
  the end.

## 6. The commit

A refactoring is its own commit (GIT-04): `refactor: <what was done> (<the smell>)`, for example
`refactor: split the export into one function per format (long function)`. Never with a feature or a fix in the same
commit. When a fix shows a weakness: first `fix: …` with its regression test, then `refactor: …`.

## 7. Judging the result

Read the code after the last step as someone who never saw the old version:

- Is the main path easier to follow? Are the names clearer?
- Did the number of places one change needs go down?
- Did anything become a pass-through, a new layer, or a name that only renames?

If it is not clearer, take it back; a refactoring that is merely different is a cost. The report says what changed,
the smell it answered, the test results before and after, and what was deliberately left (with the reason).
