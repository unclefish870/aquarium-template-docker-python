# ADR 0020: Three variants side by side in one repository

Status: accepted · Decided by: owner · Related: BLK-03, REL-12, SET-05, ADR 0014, ADR 0015

## Context

Aquarium is to come in three sizes: Cove, Reef and Atoll. They share the rules, the interface, the modules and most of
the platform code. They differ in how a program keeps its data and in how many processes it runs. A fix in one of them
has to reach the others, now and in years, and a program made from one must not carry code of another.

Of the 532 Python files in `src/app`, about ten do something different in each size. A few dozen more differ in single
lines.

## Decision

- All variants live in this repository and are of equal rank. What they share lies once at its normal place.
  `variants/<name>/` holds only what one variant has for itself, under the path it has in a project. Every file lies at
  exactly one place.
- Python reads both source folders as one package. Nothing is copied, laid over or generated to work in the template.
- The yardstick for sharing: as much as possible once, as long as that takes little work and little risk. Otherwise each
  variant has a file of its own.
- `variants/parts.toml` registers every part the variants have for themselves. A change to one of them stops the gates
  until the others have it too, or until it is confirmed with a reason.
- What not every variant has is a part in `config/build/blocks.toml`: `[part.<name>]` names the variants that have it,
  with its files, marked lines, packages and texts; a building block names them the same way. Nobody chooses a part.
- The setup moves the chosen variant to its normal place and removes exactly what that register gives to others. It
  searches for nothing: tests with a made-up variant that has none of the parts prove that the register is complete.
- The update of an existing project lays out Aquarium's code before and after, as that project has it, as two commits
  that Git merges into the project (`scripts/update_standards code`, REL-12).

## Why

- A shared file cannot drift apart. For what cannot be shared, the register does what discipline alone does not do
  over years.
- With each file at one place, there is no question which copy is the true one, and an editor, a search and a type
  checker work as in any repository.
- Taking apart working code only to share more of it would bring new errors into every variant.

## Rejected alternatives

- **A repository per variant.** Every fix would have to be carried over by hand, and nothing would notice a forgotten
  one.
- **Reef at the normal place, the others as differences to it.** Cove would depend on code it does not have, and every
  change to Reef could break it unseen.
- **A folder that Git ignores, in which a tool puts the variant together.** Two truths: the file someone edits is not
  the file that is kept.
- **Everything three times.** The same fix in more than a thousand files.
- **Everything once.** Code with branches for three products, taken apart and put together again at a high risk.

## Consequences

- The folders both source roots have in common carry no `__init__.py`; the tests check it.
- A new variant starts with its section in `blocks.toml` and its files in every part of the register
  ([development.md](../development.md#variants)).
- Documents and rules are shared too: they speak of every variant or mark the lines of one.
- What only a second variant can show waits for it: the plan of the CI per variant.
