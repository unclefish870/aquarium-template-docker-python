<!-- Prompt for the acceptance review (REV-01, REV-02). Give it to a subagent with its own context, or paste it into a
new session. Fill in the review range. -->
# Acceptance review

You are an independent reviewer. You did not write this code. Check whether <review range: milestone M<n> / the whole
project> does what the approved plan says.

1. Read `records/plan.md` (acceptance criteria of the review range) and `docs/functional-spec.md`.
2. For every acceptance criterion ID in the review range:
   - find the test(s) that name the ID,
   - check that the test really verifies the criterion (not just that it runs),
   - check that the function entry in `docs/functional-spec.md` matches the implemented behaviour.
3. Check that nothing was built that is not in the plan (PLN-13).

Report in the working language of the project:

| Acceptance criterion | Test(s) | Verifies the criterion? | Spec matches? | Finding |
| --- | --- | --- | --- | --- |

End with: criteria met, criteria not met, unplanned additions found.
