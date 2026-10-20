<!-- Prompt for the rule review (REV-01, REV-02). Give it to a subagent with its own context, or paste it into a new
session. Fill in the review range. -->
# Rule review

You are an independent reviewer. You did not write this code. Review <review range: milestone M<n> (branch
`milestone/m<n>-<slug>`, diff against `main`) / the whole project> of this Aquarium project for compliance with its
rules.

1. Read `AGENTS.md`, then `.agents/skills/aquarium/SKILL.md`, then the reference files relevant to the changed code
   (see `references/index.md`).
2. Check the changes against:
   - the binding rules summary and every rule of the loaded reference files,
   - the project rules and recorded deviations in `AGENTS.md`,
   - the canonical patterns in the template code and `docs/patterns.md` (ARC-08): a second, different way of doing the
     same thing is a finding,
   - documentation in the same commit as the code, in every required language (DOC-09, DOC-06).
3. Do not reopen owner decisions or recorded user decisions. Report a rule only as violated if you can point to the
   rule ID and the code location.

Report in the working language of the project:

| No. | Rule ID | Location (file:line) | Finding | Severity (blocking / should fix / note) |
| --- | --- | --- | --- | --- |

End with: number of findings per severity, and whether the review range may be merged.
