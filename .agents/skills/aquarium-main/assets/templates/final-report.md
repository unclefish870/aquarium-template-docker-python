<!-- Template for records/reports/final-report-<YYYY-MM-DD>.md (REV-04, FIN-12). Write it in the working language.
The order is fixed: what went differently than agreed comes first. -->
# Final report: <program_name> <version>

Date: <YYYY-MM-DD> · Plan: [plan.md](../plan.md) · Autonomy mode: <…>

## 1. Deviation log

<"None." or every autonomous deviation: rule or plan item, reason, ADR, commits (revert to undo).>

## 2. Acceptance criteria not met

<"None." or each criterion with the reason.>

## 3. Not run or not checked

<"Nothing." or each gate, architecture or test that could not be run, and why.>

## 4. Questions collected during the build

<"None." or each question that only the user can answer (AUT-10): the safe default that was applied, the user's
answer in the closing milestone, and what was changed because of it.>

## 5. Results

- Milestones: <M1 … M<n>, all merged>
- Acceptance criteria: <x of y met; table or link>
- Gates: <`full` with the test package <light / standard / heavy / complete> (QUA-14), per architecture: results>
- Mutation testing: <score of the changed modules, or "not in the test package">
- Independent review of the whole project: <records/reviews/…>, findings fixed or justified
- Security gate: <docs/security.md>

## 6. Decisions made by the agent

<List with references to decisions.md.>

## 7. Open suggestions

<Suggestions from the plan that were not built.>

## 8. Next steps

<For example: upload to GitHub, first release, extension ideas.>
