# Guide: asking well

How the question technique of `aquarium-questions` is done well. This guide is not a rule set: PLN-07 and PRI-09
decide; the guide shows how.

## 1. Finding the answer yourself

The cheapest question is the one you never ask. Before a round, go through the sources in this order and strike every
question they answer:

1. the user's first message and everything they said since;
2. the material in `inbox/` and its list in `records/inbox-index.md`;
3. `records/decisions.md`, `records/requirements.md`, the mandatory items table in `records/plan.md`;
4. the code, the tests, `docs/`, `myprog --help --json`, the configuration files; for a conversion the inventory
   (`records/conversion/inventory.md`).

Where the main skill's guide lists where each kind of answer lives, use that list (`aquarium-main`,
`references/guide-working.md` §1).

A search that takes a while does not block the round: ask the questions that do not depend on it, and keep those that
do for the next round. When the user states how something works and the code says otherwise, show both and ask which
holds; the code is evidence, not the answer.

## 2. Building the decision tree

Write the open decisions down as a tree before the first targeted round; the mandatory items of PLN-05 are its trunk,
the requirements add the branches. An example for a program that imports bank statements:

```text
purpose (confirmed)
 +-- io_definition: which banks, which file formats          fact
 |    +-- working_data: where the statements live            fact, then expert question
 |    |    +-- data_retention: how long they stay            expert question
 |    |    +-- backup: schedule, place, encryption           expert question
 |    +-- edge_cases: a file imported twice, a broken file   expert question
 +-- network_access: this machine / home network / internet  preference
 |    +-- reverse proxy and HTTPS                            expert question (weighs more beyond this machine)
 +-- external_access: API and MCP                            preference, always asked, never recommended
      +-- mcp_schedule_changes                               only with "yes"
      +-- external_connections                               derived "yes" with "yes"
```

The due questions of the first round here are `io_definition`, `network_access` and `external_access`: all three hang
only on the confirmed purpose. `working_data` waits for the formats, because the answer may need a database.

Re-draw the tree when an answer moves a branch: "the statements come from an online bank API" turns `io_definition`
into a question for `external_connections` and drops the file formats. Say in half a sentence when the number of open
mandatory items changes (PLN-07).

## 3. Wording a question

- **One idea per question.** "Where do the files live and how long do they stay?" is two questions; ask the first.
- **The trade-off sentence** names what the answer decides, in the user's terms: "it decides whether the program needs
  a database server" rather than "it affects the persistence layer".
- **Options exclude each other** and cover the realistic cases; the user's own answer covers the rest.
- **Consequences are concrete:** what the user gets, what it costs (time, money, risk, effort later), what becomes
  hard to change.
- **Expert question:** recommendation first, reason in half a sentence, worded so that `a` accepts it.
- **Preference:** a neutral order (by size, by effort, alphabetically); the same length and care for every option.
- **Fact:** say exactly how to find it: "on the NAS, open a terminal and run `uname -m`: `x86_64` means x86-64,
  `aarch64` means ARM64".

Weak: "Which database do you want?" (an expert question asked as a preference, with options the package already
decides). Strong: "Your statements are files; a database adds a server to run. a) Keep them as files under `/data`
(recommended: nothing extra to operate) b) An external PostgreSQL database c) Your own answer."

## 4. The devil's advocate

Review depth 3 (PLN-08), for the whole planning or, when the user asks to have something challenged, for one plan,
design, decision or idea. Go through its tree branch by branch and stay on each branch until its answer is precise.
Question the user's wishes, never the fixed rules. The techniques:

- **Scenarios at the edges.** Make the user decide concrete cases: the same file imported twice, an empty file, two
  people changing the same entry at once, the NAS share missing at start, a backup restored on a new machine. Every
  answer is an edge case for the plan (`edge_cases`, PLN-11).
- **One meaning per word.** When the user says "account", ask whether they mean the bank account or the user account of
  the program; when one word names two things, settle on one name each and use it from then on. With German as a
  documentation language, the settled terms go into `docs/glossary.md` (DOC-07).
- **Claims against evidence.** When the user describes how something works today, check it in the code, the material
  or the records, and show any difference.
- **Failure in advance.** For a decision that is hard to reverse, ask: "a year from now this choice went wrong: what
  happened?" Each plausible answer is a risk with its safeguard or an open point.
- **A reason for every wish.** Ask what each wished feature is for and what happens without it. When the reason stays
  thin, the user decides whether the wish stays, waits for a later version or becomes a non-goal.
- **What would change the answer.** Ask which fact would make the user choose differently; if that fact is still
  unknown, it becomes a question of its own.

End the challenge with a short list: what was decided (now in `records/decisions.md`), what is still open, what goes
to the suggestions list. Ask the user to confirm that the list matches their understanding before any of it is acted
on.

## 5. When a question did not land

Signs: the user asks back, answers a different question, or picks an option that contradicts what they said before.
Pitch the question again:

1. one sentence of context: where we are and which decision this question settles;
2. the question again, in shorter sentences, with the project's own words and one example from the user's own
   program;
3. the same options; add none and drop none, so the question stays the same question.

## 6. When the user cannot answer

First ask who knows: an administrator of the network, the person who set up the NAS, a colleague who uses the old
program. Then offer a questionnaire for that person and write it to `inbox/questionnaire-<topic>.md` in the language of
its recipient:

- **Purpose** in one sentence: which decision waits for the answers.
- **From, to, and how the answers are used.**
- **Context** in one paragraph, enough for someone who was not in the conversation.
- **How to answer:** partial answers and "I don't know" help; mark what is uncertain.
- **The questions** grouped by theme, the most important first, one idea each, room for the answer under each; a
  one-line "why this matters" only where a question could be misread.
- **Anything else** as the last question.

The filled questionnaire comes back into `inbox/` and is processed like any other material (PLN-15). Meanwhile the
item stays open, or, when the plan must go on, becomes an expert question about what to do until the answer arrives
(PRI-09), recorded as provisional.

## 7. Helping with a preference

A preference stays the user's choice; the agent helps them see their own priorities and never picks for them.

- **Their criteria, their weights.** Ask what matters to them (effort, cost, time, comfort, risk) and how much (1 to
  5). Score each option against each criterion together with them, show the arithmetic, and keep their numbers.
- **The close call.** When totals are close, ask which uncertain weight would flip the result if it moved a little;
  that weight is the real question.
- **What is given up.** For two good options: what does choosing one cost in the other?
- **How hard it is to change later.** Some preferences are cheap to revise (interface languages, the autonomy mode),
  others are not (the program name once it is published, the Git variant); say which.

The highest total is the user's own weighing, presented as such, never as the agent's recommendation.

## 8. Recording

Every answer goes into `records/decisions.md` the moment it is given: the decision, who decided (the user, the agent
on an expert question it may decide, or derived from a rule), the origin (session and round), the reason in one line
and the ADR when one is needed (`aquarium-documentation`). During planning the mandatory items table in
`records/plan.md` is updated in the same breath. Records are written in the working language.
