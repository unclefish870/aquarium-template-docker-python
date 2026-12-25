# Decisions, records and `AGENTS.md`

How the reasons behind a program are kept: ADRs, the decision log, the session summaries, `AGENTS.md` with its
Current state and project rules. The binding rules are DOC-02, DOC-11, DOC-12, DOC-14 in
[rules-documentation.md](rules-documentation.md), PRI-06 and PRI-10 in `aquarium-main`, AUT-03 and GIT-12 in
`aquarium-workflow`.

## 1. ADR or decision row

Every decision goes into `records/decisions.md` at once. An ADR in `docs/adr/` comes on top, when:

- **a rule says so:** a deviation from a rule (PRI-06), both ways out of database first (DAT-15, the pattern in §2), a tool beyond the package (STK-06), a deviation under the
  deviation authority (AUT-07), a playground result (PLN-20), no reverse proxy or HTTPS beyond this machine (SEC-07),
  threads or processes and asyncio (DAT-11), the safeguard of a tool that changes data (DAT-12), a file from a source
  that is not dependable (REL-03), a copyleft license kept in a conversion (CNV-08);
- **or all three hold:**
  1. **Hard to reverse:** changing it later costs real work (the layout of the data, a module cut, an external
     service the data depends on).
  2. **Surprising without its context:** a later reader would wonder "why on earth is it done this way?" and might
     "fix" it.
  3. **A real choice:** there were alternatives that would have worked, and this one was picked for reasons.

| Decision | Where |
| --- | --- |
| amounts are stored in cents as integers, never as floats | ADR: hard to change once data exists, and a reader may "simplify" it |
| the invoices module owns the senders; others refer to them by ID only | ADR: a boundary that is easy to break by accident |
| the program never converts currencies, by the user's wish | ADR: a deliberate no that someone will propose again |
| the import page shows 50 rows per page | `decisions.md` only: easy to change |
| a job uses the job system | neither: the rule decides it (STK-01), nothing was chosen |
| the user's color for the brand | `decisions.md` only (and `ui.json`) |

## 2. Writing an ADR

From `aquarium-main/assets/templates/adr.md`, as `docs/adr/<NNNN>-<slug>.md`: the next free number (look at the
highest in `docs/adr/`, four digits, never reused), a slug of a few English words (`0007-amounts-in-cents.md`). ADRs
are program documentation, so they are written in the documentation languages (DOC-06).

```markdown
# ADR 0007: Amounts in cents

Status: accepted · Date: 2026-12-03 · Decided by: user
Related: F-INVOICE-03, M2-S1-AC3, D14

## Context

Invoices carry amounts with two decimals in several currencies; the program sums them per month and exports them.

## Rule

Every amount is stored and computed as an integer number of the currency's smallest unit, with its currency code.

## Why

The user wants the monthly sums to match the supplier's statement to the cent. Binary floats cannot hold 0.10 exactly,
and the error grows with every sum.

## Rejected alternatives

- `Decimal` stored as text: exact and readable, but every query that sums or sorts would parse text, and the
  database could not check the values.
- Floats rounded on display: suitable for estimates, but sums differ from the statement after a few hundred rows.

## Applies when

Every amount of money, in every module, in the database, the API and the exports.

## Consequences

Exports and the interface convert to decimals for display; the API documents amounts as integers with their currency.
```

- **The authority first:** "Decided by: user" is not a claim that needs proof; the reasons explain, they do not
  argue (PRI-10).
- **True, concrete reasons of this project,** nothing exaggerated. "Industry best practice" is no reason.
- **The rejected alternatives fairly:** "technically suitable, but …". The alternatives are what stops the next agent
  from proposing them again; an ADR without them invites reopening.
- **Short:** a decision that needs three pages is two decisions, or the context belongs in `docs/architecture.md`.
- **The extra sections only where they apply:** "Addition beyond the package" for STK-06, "Deviation record" for
  AUT-07; remove the other template comments.

**An exception to database first** (DAT-15) names the rule under "Related" and holds, by its way:

| Section | A technical exception | The user's own instruction |
| --- | --- | --- |
| Status line | `Decided by: agent`, "confirmed by the independent review of <date>" | `Decided by: user` |
| Context | what the information is, and which of the reasons of DAT-15 applies | the user's words, quoted, and that nobody had asked for them |
| Rule | the one thing that lies outside the databases, its place, and how small it is kept | the same; "nothing after it" |
| Why | it cannot work: what is not open yet, or whose format it is. Out of proportion: the four proofs, with the requirement, both measurements and how to repeat them | what the user wants from it, and what the agent said is lost |
| Rejected alternatives | every internal store tried: a table, a document, the reference database, Halo | the solution in the database |
| Consequences | what would end the exception; checked at every update and milestone end | the same |

Beside it go a row under "Deviations from the standard" in `AGENTS.md` and the entry of kind `exception` or `user` in
`config/build/facts_in_code.toml` with the path of the ADR.

**When it changes:** an accepted ADR's decision is never edited. A new ADR states the new rule and says which one it
supersedes; the old one keeps its text and gets `Status: superseded by ADR 0012`. Typos and broken links may be fixed
in place. A rejected proposal may stay as `Status: rejected` when the rejection is worth remembering.

## 3. `records/decisions.md`

One row per decision, at the moment it is made, not at the end of the session (AUT-03):

| Column | Holds |
| --- | --- |
| No. | `D<n>`, running, never reused |
| Date | the day |
| Decision | what was decided, in one sentence a stranger understands |
| Decided by | `user`, `agent` (with "decided by the agent" in the text), or `derived from <rule ID>` |
| Origin | the session, the question round, the plan, a review |
| Reason | the short reason |
| ADR | the file in `docs/adr/`, or `–` |

What the user decided is never written as the agent's decision and the other way round. A decision that changes an
earlier one names it ("replaces D9"), and the old row stays.

## 4. `AGENTS.md`

The entry point for every agent (DOC-11). The agent writes only the project-owned sections:

| Section | The agent writes | Keep it |
| --- | --- | --- |
| 1. About this project | name, purpose in two lines | the "Built with" line as it is |
| 5. Architecture in brief | the modules in a few lines | the link to `docs/architecture.md` |
| 6. Project decisions | the mandatory items in short form, complete | it must work without `records/`, which may leave Git |
| 7. Deviations from the standard | one table row per deviation: rule ID, what, ADR, who decided | only with an ADR |
| 8. Project rules | rules from the learning loop (§6) | rule form, never against an Aquarium rule |
| 9. Current state | the fields below | updated in every step's commit |

The template-owned blocks (sections 2, 3, 4, between `<!-- aquarium:begin … -->` and `<!-- aquarium:end … -->`)
change only with a standards update (REL-12); a test compares the rules block with the skill.

**Current state** is the note a new session reads when it knows nothing (GIT-12). Each field concrete:

```markdown
## 9. Current state

<!-- project-owned -->
- Milestone: M2 Invoices (last version 0.2.0)
- Step: M2-S3 export a month, done; M2-S4 next
- Done: import and list of invoices with tests (M2-S1, M2-S2), export to CSV (M2-S3)
- Next: M2-S4 export to Excel – acceptance criteria M2-S4-AC1 to AC3 in `records/plan.md`
- Open points: the user sends a sample invoice of the second supplier (asked on 2026-12-03)
```

`scripts/current_state.py` checks that the five fields are there and filled, and the pre-commit hook that every step
changes them. "–" is allowed only for `Open points`.

## 5. The session summary

At the end of every session, `records/sessions/<YYYY-MM-DD>-<nn>-<slug>.md` from the template `session-summary.md`,
in the working language. It answers what a person who missed the session needs:

- the goal, and the AI tool and model that worked;
- what the user brought in, in substance, important wishes in their own words;
- what the agent understood and confirmed;
- the decisions with their `D<n>`;
- what was done, with the commits;
- what is open and what comes next.

A summary, not a transcript: no chat log, no secret, no password from an example file. During planning, before the
setup step, the summary and `records/plan.md` are the state; the setup step commits them (SET-12).

## 6. Project rules and standards feedback

When the agent made an architectural mistake (a second way for the same need, business logic in a view, a module
reaching into another's tables), it says so, names its reasoning, fixes it, and asks: was a project rule missing?

- **Specific to this project** → a rule in `AGENTS.md` section 8, in the rule form:

  ```markdown
  ### Amounts from the supplier import

  **Rule.** Amounts from the supplier import are read with `money.parse_supplier_amount`, never with `Decimal(text)`.
  **Why.** The supplier writes "1.234,56" with a German thousands separator; `Decimal` reads it wrong without an error.
  **Rejected alternatives.** Parsing in each adapter: the second adapter got it wrong in M3.
  **Applies when.** Every amount that comes from a supplier file.
  ```

- **A gap in the Aquarium rules** (it would have happened in any project) → `records/standards-feedback.md`, without
  project code, data, names or paths. It is shown to the user after the done message and sent only with their
  consent (REV-05).
- **The skills are never changed** in the project; they come back unchanged with the next standards update.

## 7. Writing for agents

`AGENTS.md`, project rules and every document an agent reads first are read by a model that follows them literally.

- **Say what to do,** not only what to avoid: "Read amounts with `parse_bank_amount`" beats "Do not use `Decimal`".
  A ban alone puts the banned thing in front of the reader; keep a ban only beside its positive rule.
- **One place per fact.** A rule stands once; elsewhere a pointer names it ("see `AGENTS.md` section 8"). Two copies
  drift apart, and the agent follows whichever it read last.
- **Leave to the files what the files say.** The commands are in `scripts/`, the versions in the lock files, the
  layout in the tree. Write down what no file says: the reason, the convention, the trap.
- **A pointer says when to follow it.** "Before changing an amount, read ADR 0007" is followed; "see ADR 0007" is
  skipped.
- **Every sentence must change behavior.** A line the agent would follow anyway ("write clean code") costs reading
  time in every session and says nothing; delete it.
- **Pointer files stay pointers** (DOC-12): a rule found in `CLAUDE.md`, `GEMINI.md`, `QWEN.md`,
  `.github/copilot-instructions.md` or `.aider.conf.yml` moves to `AGENTS.md`.
