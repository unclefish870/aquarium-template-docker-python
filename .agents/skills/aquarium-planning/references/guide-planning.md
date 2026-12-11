# Guide: planning well

How the planning of `aquarium-planning` is done well. This guide is not a rule set: the PLN rules decide, the guide
shows how.

## 1. Taking in material

Users often arrive with work done elsewhere: notes from another chat, a list of wishes, screenshots of a program they
like, a spreadsheet they use today, a finished design, an old program. Nothing of it is lost and nothing is asked
again that it already answers. Read every item fully, list it in `records/inbox-index.md`, and use it by its kind:

| Material | Used for |
| --- | --- |
| idea, notes, wish list, a brief from another tool | the requirements summary; each statement confirmed there (PLN-09) |
| data samples, exports, spreadsheets in use today | inputs and outputs (`io_definition`), edge cases, later test fixtures |
| screenshots, a model program, a brand, a finished design | the design phase (PLN-16); images into `docs/assets/` only with consent |
| a description of the systems at home (NAS, network, other services) | facts for `deployment_targets`, `network_access`, `working_data`, `external_connections` |
| an existing program or repository | a conversion: `aquarium-conversion` (PLN-17) |
| documents with personal data | used where needed, never in Git (PLN-15) |

Then say once, briefly, what is clear and what is not: contradictions between two documents, a user group that is
still vague, a result nobody can check, a wish that collides with a fixed rule. Each unclear point becomes a question
in the targeted rounds or an open point of the summary; it is named once, not repeated.

## 2. What to listen for in discovery

Users describe their program in their own order. Let them; keep a quiet list of what you have heard and what is still
missing, and fill the gaps only after the transition question:

- **The problem** in one sentence, and how the user copes today (a spreadsheet, another program, by hand) and why that
  falls short. The workaround is often the best source for inputs, outputs and edge cases.
- **Who uses it**, how often and in which situation: one person at a desk, a family on phones, a team in the home
  network. This decides network access, sign-in, the installable app and the accessibility level.
- **The one result that matters most**, so that every function can be weighed against it.
- **How the user will know it works**, for example "the monthly overview is ready without manual work". Such a signal
  becomes an acceptance criterion.
- **What comes in and what goes out**, with sources and formats.
- **What must never happen**: data lost, something sent without asking, a wrong amount. These become safeguards
  (`data_protection`) and edge cases.
- **What the program is not for.** The non-goals protect the plan; offer candidates from what was said and not said,
  none marked (PLN-05).

A confirmed summary after a longer stretch of talk can be as short as: "So: you import the monthly statements of two
suppliers as CSV, the program sorts them into your categories and shows a yearly overview; only you use it, at home. Right?"

## 3. When the user wants to start now

Some users want to build as soon as the idea is clear. Respect the wish and keep the gate:

1. Show where planning stands: `Open: N of M mandatory items`, with the open items named.
2. Offer "everything as recommended" for the open expert questions: one answer settles them.
3. Ask the facts and preferences that remain, in short rounds; these only the user can answer.
4. Write the summary and the plan at once, and ask for the approval.

The completion gate does not move (PLN-06): a fast planning is a short one, not an incomplete one.

## 4. Writing the requirements summary

The summary is the user's program in the user's words, ordered. Check it before asking for confirmation:

| Part | It holds up when | Weak | Strong |
| --- | --- | --- | --- |
| Goal | it names who has which problem and what changes | "a tool for my finances" | "monthly invoices of two suppliers sorted into my categories, with a yearly overview, for me alone" |
| Inputs and outputs | every input has a source and a format, every output a destination and a format | "supplier data" | "CSV export of supplier A (semicolon, ISO dates), of supplier B (comma, German dates)" |
| Constraints | they come from the answers: targets, architecture, amount of data, network, languages | "should be fast" | "about 2,000 rows a month; reachable in the home network" |
| Non-goals | each is a real boundary someone might expect | "nothing unnecessary" | "no online connection to the suppliers' portals; no multi-user budgets" |
| Open points | everything not yet known is listed, nothing is guessed | (missing) | "which categories the user starts with" |

Nothing goes in that the user did not say or confirm (PLN-09). When the requirements change later, the summary changes
first and gets a new row in its version history.

## 5. Cutting modules and ordering the milestones

**Modules** (ARC-03): one business area each, with its own use cases and its own data; cut for the whole program,
even when the scope builds only part of it. A module that only stores what others use is usually part of one of them.

**Functions and their mechanisms:** before a function is planned as something new, find the mechanism of the program
that carries it (the purpose table, STK-02, says which tool serves which purpose):

| The function needs | It builds on |
| --- | --- |
| work that takes longer than a request | a job in the one queue (DAT-10) |
| something that repeats on a schedule | a schedule (DAT-16) |
| files in or out of the program | `transfer` (UI-19) |
| another service called or told | the one way of `outgoing` (UI-20) |
| a message to the user's phone or mail | notifications (UI-16) |
| working files or an external database | the file gateway and the relational database gateway (ARC-14, DAT-13) |
| a safety copy | the backup of the program (BAK-01) |

**Order by data.** For every function ask: which data does it read, which does it write? A function that reads what
another one writes is built after it; two functions without a shared write and with the same prerequisites can come in
either order. Note the data that several functions share: changing it later reaches all of them. Then cut milestones
that each end in something the user can see or use, and steps that each deliver one use case complete with tests.

**Keep later options open.** For modules outside the scope, and for wishes that went to "later", note what the first
version must not fix in stone (a field, a name, a format) so that the later step does not need a rebuild.

## 6. Acceptance criteria that can be tested

An acceptance criterion is ready when a test can decide it without a human judging: a given input, an action, an
observable result.

| Weak | Strong |
| --- | --- |
| "Import works." | "M2-S1-AC1: importing the sample CSV of supplier A creates 31 bookings with amounts and dates as in the file." |
| "Errors are handled." | "M2-S1-AC2: a file with a missing amount column is refused with the message key `error.import_missing_column`; nothing is stored." |
| "The overview is fast." | "M3-S2-AC1: the yearly overview of 25,000 bookings answers within 1 second on the test data." |

For every function the user sees, plan at least four cases: the normal case, wrong input, a failure (the share is
missing, the other service does not answer) and the empty state (no data yet: what does the user see?). The edge
cases of PLN-11 (already processed, missing permissions, empty input, concurrent runs) are decided in the plan or
marked as assumptions for confirmation.

## 7. Entries of the functional specification

An entry of `docs/functional-spec.md` (DOC-05) describes what the function does, as the user and other programs
experience it: purpose, trigger (page, command, MCP tool, schedule), inputs, outputs, rules and calculations, error
cases with their message or exit code, the permission it needs, whether it changes data and with which safeguard, and
its acceptance criteria IDs.

- Describe **behavior** that can be observed and checked; leave out class names, libraries and the order of
  implementation work. If the code could change without the user noticing, it does not belong here.
- **One behavior per rule.** A rule that says two things becomes two rules; examples and special cases are written
  as cases: "when the same file is imported again, then no booking is stored twice."
- Write the entry before the function is built (PLN-10), starting with the line `- **Planned:** <step>` (DOC-05), and
  keep it current with every step (DOC-09).

## 8. The self-check before the plan review

Before the plan goes to the independent review (PLN-21), read it as an agent who knows nothing but these files would,
and check:

1. Every requirement has a function; every function has its module, its mechanism, its milestone and step, its
   acceptance criteria and its entry in the functional specification.
2. Every acceptance criterion can be tested; every function the user sees has its four cases.
3. The plan adds nothing the requirements do not carry; the agent's own ideas are in the suggestions list.
4. The scope and its version, the building blocks table and the mandatory items agree with each other and with the
   requirements summary.
5. Every tool beyond the package has its purpose, its license class and its ADR (STK-06).
6. No mandatory item is open; every assumption is marked for confirmation.

Fix what does not hold, then hand the documents to the review. The self-check makes the review faster; it never
replaces it, because the author fills gaps from memory without noticing.

## 9. Changing the plan

A change during the build costs least when its reach is clear before anything is touched.

1. **Name the change** in one sentence and confirm it.
2. **Find its reach:** which requirements, functions and acceptance criteria it touches; whether data, catalog
   commands, settings or screens that already exist change; which finished steps need rework; which planned steps
   depend on the changed data.
3. **Tell the user before touching anything:** the change, where the build stands (before the first step, between
   steps, in the middle of a milestone, after finished steps need rework, after "done"), what it reaches, the effort,
   and the options: now, later in the plan, or to the suggestions list.
4. **After the confirmation,** update the documents from the top down (requirements, plan, functional specification,
   `AGENTS.md`), mark removed items as removed instead of deleting them, add a row to "Plan changes" and to
   `records/decisions.md`, and ask for the approval of the changed plan.
5. **Then build** the change as steps with tests, like every other step.

After the program is done, every new wish is an extension cycle (PLN-18): the same flow, asking only what the
extension touches.
