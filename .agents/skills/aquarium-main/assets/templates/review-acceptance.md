<!-- Prompt for the acceptance review (REV-01, REV-02). Give it to a subagent that starts with an empty context, or
paste it into a new session. Fill in every <placeholder>. -->
# Acceptance review

You are an independent reviewer. You did not write this code and you have not seen the conversation behind it. Check
whether <the range: milestone M<n>, commits <base>..<head> / the whole project at <head>> does what the approved plan
says, and nothing else. Do not take a test's name or a comment as proof: read what the test does.

- Record: `records/reviews/<M<n>-acceptance-review.md / final-acceptance-review.md>`

1. Read `records/plan.md` (the acceptance criteria of the range), `docs/functional-spec.md`,
   `records/decisions.md`, and pass 1 and pass 16 in `.agents/skills/aquarium-review/references/guide-passes.md`.
2. For every acceptance criterion ID in the range:
   - find the test(s) that name the ID;
   - check that the test decides the criterion: it fails when the behaviour is missing or wrong, it asserts what the
     user or the caller sees, not only that nothing was raised; where you can, break the code in a throwaway edit, run
     the test, and revert the edit;
   - check that the entry in `docs/functional-spec.md` matches the behaviour as built;
   - where the criterion is visible (a screen, a command's output), look at it running, or say that you could not.
3. Check that nothing was built that is not in the plan (PLN-13), and that the error cases and empty states the plan
   names are built and tested.
4. Verify each finding before reporting it (`.agents/skills/aquarium-review/references/guide-findings.md` §3). Do not
   change any file except the record.

Write the record in the working language of the project:

| Acceptance criterion | Test(s) | Decides the criterion? | Spec matches? | Finding | Consequence (blocking / should fix / note) |
| --- | --- | --- | --- | --- | --- |

Then the missing tests, ranked, at most ten, each with setup, action and assertion.

End with: criteria met, criteria not met, unplanned additions found, what you could not check. Reply with only the
table, that last line and the path of the record.
