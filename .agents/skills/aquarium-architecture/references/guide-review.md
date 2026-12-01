# Guide: reviewing and improving the structure

How the agent finds where the structure of a program makes change hard, presents what it could do about it, and
carries out what the user chooses. Not binding by itself; the rules are ARC-03, ARC-04, ARC-08 and ARC-13 in
[rules-architecture.md](rules-architecture.md), the reviews are REV-01 in `aquarium-review`, the ADR and the learning
loop DOC-03 and DOC-14 in `aquarium-documentation`.

## 1. When

- **At the end of a milestone,** as part of the rule review (REV-01): are the patterns of the template followed, and
  did the milestone leave a place that is harder to change than it should be?
- **When a change was hard:** a small feature touched five files in three modules, a test needed half the program, a
  bug had to be fixed in two places.
- **When the user asks** to look at the structure, or before a larger extension cycle.

Never in the middle of a step: a structural change is its own step in the plan. While building, note the friction
and name it in the step's report; the review picks it up.

## 2. Where to look

Start with the user's direction when there is one. Otherwise follow the changes, because improving code that never
changes pays nothing:

```bash
git log --since="3 months ago" --format= --name-only -- src/app | sort | uniq -c | sort -rn | head -20
```

The files at the top are the hot spots. Read the plan's module cut, `docs/architecture.md`, the ADRs in `docs/adr/`
and `records/decisions.md` first: a candidate an ADR rejected for a reason that still holds is not raised again; one
whose reason no longer holds is raised with the ADR named.

## 3. Signals

| Signal | How to see it | Usual remedy |
| --- | --- | --- |
| logic in an entry point, a model, a template, a Vue page | an `if` about the business outside `domain/` and `use_cases/`; `test_entry_points.py` catches imports, not every `if` | move it into the use case or the domain (ARC-13) |
| a shallow use case or port | `__call__` forwards to one store method; a port repeats a library's methods | merge into a deeper use case; shape the port by the caller (guide-design.md §3) |
| understanding one concept needs many small pieces | following one command means opening eight files of two lines each | merge the pieces behind one interface |
| a module reaching into another | an `ignore_imports` line nobody planned; a module reading another's table through Django | a port of its own, filled by `bootstrap.py` (guide-modules.md §5) |
| two modules that always change together | `git log` shows them in the same commits | they are one business area: merge, or move the shared part |
| a second pattern for a concept | a second way to page, to call a tool, to load a file, to retry | the template's pattern (ARC-08); the variant goes |
| a port without a fake or contract test | `tests/fakes/` and `tests/contract/` lack it | write them, or drop the port if nothing is behind it |
| tests that break on every refactoring | tests call private helpers, check internal state, mock a class inside the module | test at the use case through its ports' fakes |
| state at module level | a dict, a list or a counter changed at run time | the database or the cache of its kind (ARC-01) |
| a module named after a technique | `utils`, `common`, `helpers`, `services` | spread its pieces to the business areas they belong to |
| business in the kernel or the platform | a program's own type or rule in `app.kernel` or `app.platform` | into the owning module |

Test each suspect by deleting it in your head: if its callers would each have to do its work, it earns its place; if
they would only call one level deeper, it is a candidate.

## 4. What sits behind a candidate

How a deepened piece is tested depends on what it reaches, and that decides whether a port is needed at all:

| Behind it | Example | Port? | Tested with |
| --- | --- | --- | --- |
| nothing but values | a calculation, a state machine | no | unit tests of the domain, directly |
| the program's own storage | a table of `program.sqlite`, a document group | yes, the store | the fake in unit tests; the real store against SQLite in the contract and integration tests |
| another module | the undo log of `protection` | yes, the consumer's own | a fake of the consumer's port |
| the world outside | a tool, a share, a service, the clock | yes | the fake; the adapter in contract and integration tests |

Merge where nothing is behind it; a port belongs only where something real varies between the program and its tests.

## 5. Presenting candidates

Present them in the reply, most valuable first; each one with:

- **Files:** the modules and files involved.
- **Problem:** one sentence, what makes change hard today.
- **Change:** one sentence, what would be different.
- **Gain:** where future changes would land (one place instead of several), what callers would no longer need to
  know, how the tests would get simpler.
- **Cost and risk:** the step it needs, the tables or public names it touches, whether the module cut changes.
- **Strength:** strong, worth exploring, or speculative.

Then a recommendation: which one first, and why. Propose no interfaces yet; ask the user which candidate to explore
(`aquarium-questions`).

When the user picks one, walk its decisions one at a time: the shape of the new interface (design it twice,
guide-design.md §3), what moves, what the tests will check, what stays as it is. A change of the module cut or of a
public interface is a plan change (ARC-03); it becomes a step with its acceptance criteria, built as
guide-modules.md §6 describes, with the tests that pin today's behaviour first.

## 6. Decisions worth an ADR

An ADR in `docs/adr/` (DOC-03, template `adr.md` in `aquarium-main`) records a decision when all three hold:

1. **Hard to reverse:** changing it later would cost a real step.
2. **Surprising without its reason:** the next agent reading the code would wonder why, and might "fix" it.
3. **A real choice:** there were alternatives, and one was taken for reasons that belong to this program.

Typical ones in an Aquarium program: a declared dependency between two modules; a module cut that differs from the
obvious one; a candidate the user rejected for a reason that will still hold (so the next review does not raise it
again); a tool beyond the package (STK-06, always); a deviation under the deviation authority (PRI-03, AUT-07).
Not worth one: following a rule, an easy choice that is easy to undo, a preference of the moment. Settled words go
into `docs/glossary.md` when the program has one (DOC-07), the moment they are settled.

## 7. Mistakes become rules

When the agent itself made an architectural mistake (a second pattern, logic in a view, a module reaching into
another), it says so, with the reasoning that led to it, and the missing rule goes into `AGENTS.md`, "Project rules",
in the rule form (DOC-14, PRI-10). A gap that is not specific to the program goes into
`records/standards-feedback.md` (REV-05). The next session then does not repeat it.
