# Guide: how to work in an Aquarium project

The discipline of the main skill (§4) in depth. This guide is not a rule set: it explains how the rules are met
well. Where it touches a rule, the rule ID is named and the rule decides.

## 1. Evidence first

Most wrong turns start with an assumption that a file would have corrected. Before you plan, ask or change anything,
look:

| Question | Where the answer is |
| --- | --- |
| Where are we, what comes next? | `AGENTS.md` "Current state", the newest file in `records/sessions/` |
| What did the user decide? | `records/decisions.md`, `records/plan.md` (mandatory items table), `AGENTS.md` "Project decisions" |
| What does the program already do? | `myprog --help --json`, `docs/cli.md`, `docs/functional-spec.md` |
| How is this done here? | the template code of the same concept (ARC-08), its tests |
| Which tool serves this purpose? | the purpose table in `aquarium-stack` (STK-02) |
| What does a rule say? | `references/index.md` → the rule file of its skill |

Search before you read: the name of the concept, the catalog key, the setting, the error text. A question that the
records or the code answer is not put to the user; a question the user has answered is never asked again (PRI-09).

Keep two lists apart while you work: what you **saw** (a test output, a log line, a file) and what you **infer**. A
cause is named only when one mechanism explains every observation; until then it is a hypothesis
(`aquarium-debugging`).

## 2. The smallest complete solution

"Simple" means the simplest whole program, not the smallest diff. Go down this ladder and take the first rung that
fits without bending the architecture:

1. **It exists.** The behavior is already there: reuse it, or change nothing. A list with paging, an export, a job,
   a schedule, an upload or a call to another service has its canonical form in the template (`transfer`,
   `outgoing`, the queue, the catalog verbs).
2. **Its owner exists.** A module, type or helper is responsible for it: extend it there, in its layer (domain,
   application or adapter, ARC-02).
3. **The package does it.** The standard library, Django, Vue, Pinia Colada, the database or another package tool
   (STK-01) already offers it: use it as its rule of use says.
4. **A finished package does it.** For a general task (a format, a protocol, an algorithm, a widget) search widely
   and take a finished package, made to fit with a wrapper, glue and translation, also at considerable effort
   (STK-08). A detour that keeps a package beats a shortcut with custom code.
5. **A small new piece.** The program's own business rule, or custom code under a proven limit of STK-08: write it where
   its invariant belongs, as a use case with its catalog command (ARC-13).
6. **The structure hides the owner.** Refactor first, as a step of its own that changes no behavior (QUA-15), then
   build on it.

Signs that a change is cramped rather than simple: the same guard in a second place, logic in an entry point, a
special case in a shared helper for one caller, a workaround instead of the cause. A coherent change across the layers
that own the behavior is simpler than any of these.

Signs of speculation: a mode or option nobody asked for, a setting for a value that never changes, an extension point
for an imagined second case, a service of its own for one function. The ports the architecture prescribes
(`application/ports/`, ARC-02) are not speculation: they are how a module reaches the outside, even with a single
adapter.

## 3. Simple keeps every safeguard

No change is too small for these: validation where data crosses a trust boundary, permissions, error handling with a
text key, accessibility of what is visible, a migration for every schema change, protection against two processes at
once, the tests of the acceptance criteria and the documentation of the step (DOC-09). Leaving one out is not
simplicity; it is a defect that the review will find.

## 4. Exactly the scope

Build what the approved plan and the current step contain (PLN-13, PLN-14). The template baseline is intended;
anything on top needs a requirement (PRI-11). An idea of your own (a better name, a useful option, a refactoring
elsewhere) goes to the suggestions list in `records/plan.md`, with one sentence of reason, and the user decides in a
later planning round.

When the user asks for more in the middle of a step, the new wish is an extension: it goes through planning (PLN-18),
and the current step is finished first.

## 5. Proof, then stop

1. **Translate** the acceptance criteria of the step into the smallest set of checks that proves each one. Every
   criterion has its test, named by its ID (QUA-10).
2. **Focused first.** Run the tests of the changed code, then `scripts/gates check` for the step. Wider runs belong
   where the rules put them: `scripts/gates verify`, and the mutation gate when the test package has it, at the end of a
   milestone (QUA-11, GIT-05); `scripts/gates full` before a release and in the closing milestone.
3. **Reuse with care.** A result counts only for the code it ran on; after a change, the check runs again.
4. **Stop** when the criteria are proven and the gates are green. Polish, clean-up elsewhere and extra tests after that
   are new work and go to the suggestions list.
5. **Report each check** in one of four states: passed, failed, not run, blocked; for the last two with the reason
   (REV-03). "Green" without the list of what ran is not a report.

## 6. Reporting to the user

The user reads every word, often between other work. Write so that the first line already carries the answer.

- **Order:** the answer, then the reason, then the next step.
- **Payload exact:** commands, paths, rule IDs, catalog keys, numbers with units and error lines appear exactly as
  they are, in code format. Quote only the line of an error that decides it.
- **One idea per sentence**, active voice, the same term for the same thing throughout.
- **Full sentences, never fragments,** for a question, a choice of options, a warning, an irreversible action and any
  order of steps: a misread here costs more than every word saved.
- **Long runs:** one line before a run of several steps, one line when the phase changes, one line with the result.
- **Language:** the working language of the project (PLN-02); technical terms and errors stay as they are.

Weak: "I have now finished looking into the issue and it seems that there might be a problem with the paging."
Strong: "`list invoices` skips row 51: the cursor is built from the last row's ID before the sort. Fix and test next
(M2-S3-AC2)."

## 7. Writing what agents read

Agents of other tools and later sessions continue from what you write: project rules in `AGENTS.md` (DOC-14, PRI-10),
"Current state" (GIT-12), session summaries, milestone reports, review prompts and ADRs. They act on it literally, so
write it as instructions, not as a story.

- **Say what to do.** State the behavior you want ("write dates as ISO 8601 in exports"). A ban alone draws
  attention to the banned thing; use one only as a hard guardrail, and then name the right way in the same sentence.
- **Steps, then reference.** Put what the agent does in order first; facts it looks up go below; material that only
  some cases need goes into its own file, named by a line that says what it is and when to read it.
- **Checkable ends.** End every step with a condition the next agent can test: "every acceptance criterion of M2-S3
  has a passing test", not "tests mostly done". In "Current state", "Next" names the step and its first action.
- **One source.** A fact lives in one place; elsewhere, point to it (PRI-13). What a config file, `--help` or the
  directory layout shows needs no copy. Record what no file shows: the reason for a choice, the trap that cost time,
  the convention nobody wrote down.
- **The project's own words.** Use the names of the plan, the catalog and `docs/glossary.md` (when the project has
  one) every time; a word that means one thing in the project recalls it reliably. A new term is defined once where it
  first appears.
- **Prune.** When you update a record, remove what is no longer true. A line that every capable agent would do anyway
  costs attention and adds nothing; delete it.
- **Project rules** use the rule form (Rule, Why, Rejected alternatives, Applies when) and give true, concrete reasons
  for this project (PRI-10), so that the next agent does not reopen them.
