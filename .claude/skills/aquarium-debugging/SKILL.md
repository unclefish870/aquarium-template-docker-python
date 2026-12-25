---
name: aquarium-debugging
description: "Finding and fixing an Aquarium defect: the symptom apart from guesses, a fast command red on exactly this bug (pytest at the right seam, CLI on a fixture, Vitest or browser test, replayed record, git bisect), smallest failing scenario, three to five disprovable hypotheses, one tagged probe per prediction, the regression test before the fix, the fix as its own commit naming the cause, cleanup; flaky and timing bugs; Vue symptoms, Playwright traces, performance regressions, bugs in the template's own parts. Use when: a test or gate is red for no obvious reason, a test is flaky, the program or the interface misbehaves, throws, shows an error ID or a 500, the user reports something broken, a step is blocked by an unrelated failure, the user asks why something happens. Not for: status, health, logs, a 413 or memory_stage of a running program (aquarium-operations; for a 500 or 503 load both), writing tests and gates (aquarium-testing), planned new behavior (aquarium-workflow), a milestone review (aquarium-review)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-debugging (pointer)

The skill `aquarium-debugging` lives in `.agents/skills/aquarium-debugging/`. Read `.agents/skills/aquarium-debugging/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
