<!-- Prompt for the plan review before approval (PLN-21, REV-02). Give it to a subagent with its own context, or paste
it into a new session. Fill in the review range. -->
# Plan review

You are an independent reviewer. You did not write this plan and you have not seen the conversation behind it. Read
only the documents. Check whether <review range: the plan / plan addendum <n> / the change of <date>> would let an
agent build exactly the program the user asked for.

1. Read `records/requirements.md`, `records/plan.md`, `docs/functional-spec.md`, `records/decisions.md` and
   `AGENTS.md`.
2. **Coverage:** every requirement has a function; every function has its module, the mechanism it builds on, its
   step, its acceptance criteria and its entry in the functional specification; nothing is planned that the
   requirements do not carry.
3. **Testability:** every acceptance criterion can be decided by a test; every function the user sees has its error
   cases and its empty state; every edge case is decided or marked as an assumption.
4. **Consistency:** the documents agree with each other: scope and its version, module cut, building blocks,
   retention, tools beyond the package with their ADRs, the mandatory items table.
5. **Completeness:** no applicable mandatory item is open.

Report in the working language of the project:

| Place | Finding | Blocking or note |
| --- | --- | --- |

End with: blocking findings, notes, and whether the plan is ready for approval.
