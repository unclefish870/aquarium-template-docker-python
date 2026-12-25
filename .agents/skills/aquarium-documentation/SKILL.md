---
name: aquarium-documentation
description: "Documentation of an Aquarium program and its history: records/ and the program documents (README.md, docs/ with its map and page frame), what each step updates, generated references, the functional specification with function IDs, user guide, FAQ, installation, operations, troubleshooting, ADRs and when one is needed, records/decisions.md, session summaries, languages and glossary, Mermaid diagrams, screenshots, repository description, AGENTS.md (owned blocks, Current state), pointer files, the learning loop. Use when: a step changes behavior, a command, setting, exit code, log event, table or screen; a decision is hard to reverse or deviates from a rule; a document, README, ADR, glossary entry, diagram or session summary is written or updated; a drift or language test fails; the user chose German documents. Not for: docstrings and comments in code (aquarium-code-quality), CHANGELOG.md and release notes (aquarium-release), the questions and plan feeding the records (aquarium-questions, aquarium-planning)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-documentation

What the program does and why it is built so, written down while it is built. Three things matter most:

1. **Two places, never mixed.** `records/` tells how the program came about (plan, decisions, sessions, reviews), in
   the working language. `README.md` and `docs/` tell what the program does and how it is installed, used, run and
   developed, in the documentation languages (DOC-01, DOC-02, DOC-06).
2. **Documentation is part of the step.** Code, tests, documents and the updated "Current state" of `AGENTS.md` go
   into the same commit; a step without its documents is not done (DOC-09, GIT-04, GIT-12).
3. **Evidence, not memory.** Every command, key, default, path, number and exit code in a document comes from the
   code or from running it. What a generator can write, the generator writes; the drift tests check the rest
   (DOC-10).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there.

## 1. When a change touches the documentation

| The situation | What to do | Section |
| --- | --- | --- |
| a step is about to be committed | the step's documents from the table in §3, "Current state", a read for contradictions | §3 |
| a command, its arguments, the API or a setting changed | `scripts/dev scripts/generate_docs.py`, then the prose around it | §4 |
| a new function, or one that changes its behavior | its entry in `docs/functional-spec.md` with the function ID of the plan | §5, [guide-documents.md](references/guide-documents.md) §3 |
| a decision that is hard to reverse, a deviation, a tool beyond the package | an ADR in `docs/adr/` and the row in `records/decisions.md` | §7, [guide-decisions.md](references/guide-decisions.md) |
| any other decision of the user or the agent | a row in `records/decisions.md` at once | §8 |
| a document is written or rewritten | evidence first, one kind of document, plain words, every command checked | [guide-writing.md](references/guide-writing.md) |
| the user chose a documentation language besides English | the form of DOC-06, the glossary | §6, [guide-writing.md](references/guide-writing.md) §5 |
| an English text is written: code, a document, an interface text, a message, a comment | American English: color, license, catalog, organize, analyze, canceled | DOC-15 |
| a diagram or a screenshot in a document | Mermaid in the Markdown; screenshots from the browser tests | [guide-documents.md](references/guide-documents.md) §7, §8 |
| a session ends | the session summary in `records/sessions/` | §8, [guide-decisions.md](references/guide-decisions.md) §5 |
| the agent made an architectural mistake | a project rule in `AGENTS.md` or an entry in `records/standards-feedback.md` | §8, DOC-14 |
| a drift or language test is red | the document follows the code, never the other way | §4 |

## 2. The documents

`records/` (never in the image, in Git until the closing milestone, FIN-09): `plan.md`, `requirements.md`,
`decisions.md`, `inbox-index.md`, `sessions/`, `design/`, `reviews/`, `reports/`, `standards-feedback.md`,
`conversion/` for a conversion. Its `README.md` says how the folder is organized (DOC-02).

The program documentation (DOC-03), with who writes it:

| Written by the generator, never by hand | Written by the agent |
| --- | --- |
| `docs/cli.md`, `docs/openapi.json`, `frontend/src/api/generated.ts` | `README.md` (DOC-04), `docs/README.md` (the map) |
| the settings table in `docs/configuration.md` (`<!-- generated: settings -->`) | `docs/functional-spec.md` (DOC-05), `docs/user-guide.md`, `docs/faq.md` |
| the tables of `/config` and the volumes in `docs/data.md` (`<!-- generated: data … -->`) | `docs/installation.md`, `docs/development.md`, `docs/operations.md`, `docs/troubleshooting.md` |
| `THIRD_PARTY_NOTICES.md` (`scripts/licenses generate`, `aquarium-stack`) | `docs/architecture.md`, `docs/data.md`, `docs/backup.md`, `docs/ui.md` |
| `CHANGELOG.md`, English part (`aquarium-release`) | `docs/configuration.md` around its table, `docs/api.md`, `docs/security.md` |
| | `docs/build.md`, `docs/licensing.md`, `docs/patterns.md` (once there is one) |
| | `docs/glossary.md` (a documentation language besides English), `docs/adr/`, `SECURITY.md` (when the project publishes), `docs/mcp.md` (with `external-access`) |

Every document in `docs/` has the same frame, `Overview` first and `See also` last, and a row in the map (DOC-03,
[guide-documents.md](references/guide-documents.md) §1, §1a). The setup step creates every document the template
does not bring as a skeleton in that frame and adds its row to the map (SET-11); the agent fills it as the program
grows. A document of a building block leaves with the block (SET-03). The image carries `LICENSE`,
`THIRD_PARTY_NOTICES.md` and the license collection; its labels point to the README and `docs/cli.md` (DOC-08).
What each document holds, heading by heading: [guide-documents.md](references/guide-documents.md).

## 3. With every step

Before the commit of a step (DOC-09, GIT-12), in every mode:

| The step changed | Update |
| --- | --- |
| a function, its inputs, outputs, rules, errors, permission | `docs/functional-spec.md`, `docs/user-guide.md` (web and CLI) |
| a command, an argument, an API endpoint, a setting | generate (§4); the prose in `docs/api.md`, `docs/configuration.md`, the user guide |
| an exit code, a log event, an error ID | the tables in `docs/operations.md` (checked by the drift test) |
| a table, a document, a file under `/config` or `/data`, retention | `docs/data.md` (ER diagram, tables with retention, DAT-17), generate (§4) |
| a module, a port, an adapter, a data flow | `docs/architecture.md` (Mermaid, the purpose table for an addition) |
| a screen, a component, a token | `docs/ui.md`, the user guide's screenshots |
| a volume, a port, an environment variable, a deployment target | `docs/installation.md`, the README quick start |
| backup, restore, the schedule | `docs/backup.md` |
| a threat, a permission, a secret, a known limit | `docs/security.md` with its pointers to code and tests (SEC-13) |
| the dev container, a gate, a test layer | `docs/development.md` |
| a package, a tool, a file of the image | `docs/build.md`, `docs/licensing.md`, `scripts/licenses generate` |
| a decision | `records/decisions.md` now; an ADR when §7 says so |
| always | `AGENTS.md` "Current state"; read the changed documents against each other and against the code |

Then the documentation languages: every chosen language, the same headings, the same code blocks (DOC-06). The
pre-commit hook rejects a commit whose "Current state" did not change (`scripts/current_state.py`; commits that touch
only `records/` or `playground/` are free).

## 4. Generated documents

`scripts/dev scripts/generate_docs.py` writes `docs/cli.md` and `docs/openapi.json` from the catalog, the browser's
API client from the OpenAPI document, the settings table from `config/settings/settings.xml` and the tables of
`docs/data.md` from `config/build/data_map.toml`. `--check` exits 1 when a file is out of date; the structural tests
in `gates fast` compare every file with a fresh rendering.

- **Change the source, then generate.** A command text comes from i18n, a setting's description from its definition,
  a place from the data map. An edit inside a generated file or region is overwritten and fails the test.
- **Write only outside the regions.** Around `<!-- generated: … -->` … `<!-- end generated -->` stands the prose; the
  region itself belongs to the generator.
- **The drift tests** (`tests/structure/test_documentation.py`): exit codes and log events in `docs/operations.md`,
  every setting and its environment variable in `docs/configuration.md`, every database table with its retention in
  `docs/data.md`, every path and test a document names exists. A red test is fixed in the document, unless the code
  is what is wrong.
- **The function IDs:** a command of the project names its function (`function="F-IMPORT-01"` in the catalog);
  `test_every_function_id_of_the_code_and_of_the_specification_matches` checks, in each language part of
  `docs/functional-spec.md`, that each named ID has one `F-…` heading (`##` in one language, `###` under `## English`
  and `## Deutsch`) and each heading a command, unless its entry starts with `- **Planned:** M3-S2`. That a new
  command names its function at all, and that the plan's table "Functions" agrees, the agent checks at every step
  (DOC-05).

## 5. Writing a document

1. **Know the reader and the kind.** A tutorial walks a newcomer to a first result, a how-to gets a task done, a
   reference lists every item the same way, an explanation gives reasons. One kind per document or per section; the
   set of DOC-03 already says which kind each document is ([guide-writing.md](references/guide-writing.md) §2).
2. **Read the code first.** The catalog, the settings definition, `ExitCode`, `Event`, the models, `blocks.toml`, the
   compose files. Never a command, key, default, path, version or number from memory.
3. **Write plainly.** Short sentences, common words, one idea per sentence, the action first. The project's own terms
   from the plan, the catalog and the glossary; the Aquarium names (Steward, Watcher, Scribe, Halo …) stay English in
   every language.
4. **Show it.** A copyable command with its expected result; a Mermaid diagram where a structure or a flow is easier
   seen than read; screenshots for the interface.
5. **Check it.** Run every command in the dev container, open every link and path, compare every name with the code,
   then read the document against the others. A document that is not true yet says so ("planned in M3"; an entry
   of the functional specification with `- **Planned:** M3-S2`, DOC-05).

The functional specification, the user guide, the README and the rest, section by section:
[guide-documents.md](references/guide-documents.md). Style, the kinds and updating:
[guide-writing.md](references/guide-writing.md).

## 6. Languages

- **Working language** (`working_language`): the conversation and `records/`. Never bilingual (DOC-02).
- **Documentation languages** (`doc_languages`, `[tool.app.docs] languages` in `pyproject.toml`): `["en"]` by
  default, English with further languages (`["en", "de"]`, `["en", "fr"]`), or one other language (`["de"]`). German
  ships ready; another language gets its headings in `config/build/doc_headings.toml`. The agent recommends English
  and the user's language to a user who speaks another and advises against one language without English; the user
  decides (DOC-06).
- **Several languages in one file:** title, the notice line `> [English](#english) · [Deutsch](#deutsch)`, one part
  per language under its name in itself (`## English`, `## Deutsch`, `## Français`), separated by `---`; English
  first and authoritative; all parts complete with the same headings, the same code blocks and the same number of
  table rows. The test checks every file in `docs/`.
- **Always English:** `docs/cli.md`, `docs/openapi.json`, `LICENSE`, `AGENTS.md`, the skills, code, comments,
  commits, logs.
- **Terms in every language** follow `docs/glossary.md` (DOC-07). Commands, code, paths, keys and exit codes are
  never translated, and neither are the names of the Aquarium parts: "der Watcher", "des Capacity Regulators".

## 7. ADRs

An ADR in `docs/adr/<NNNN>-<slug>.md` from the template `aquarium-main/assets/templates/adr.md`, in the rule form of
PRI-10 (Rule, Why, Rejected alternatives, Applies when) with context and consequences. `records/decisions.md` links
it.

- **Always an ADR:** a deviation from a rule (PRI-06, with the row in `AGENTS.md` section 7); a tool beyond the
  package (STK-06, with its section "Addition beyond the package"); a deviation under the deviation authority
  (AUT-07, with its "Deviation record"); the result of a playground comparison (PLN-20); and where a rule sends a
  decision there: no reverse proxy or HTTPS beyond this machine (SEC-07), threads or processes chosen by the
  benchmark, asyncio (DAT-11), the safeguard of a tool that changes data (DAT-12), a file from a source that is not
  dependable (REL-03), a program that keeps its copyleft license in a conversion (CNV-08).
- **Also an ADR** when all three hold: hard to reverse, surprising to a later reader without its context, the
  result of a real choice between alternatives. An easy, obvious or forced choice is a row in `decisions.md` only.
- **Never edit an accepted ADR's decision.** A new ADR supersedes it; the old one gets "superseded by ADR NNNN".

Examples, numbering, writing the reasons so that a critical model accepts them:
[guide-decisions.md](references/guide-decisions.md) §1–§3.

## 8. Records, `AGENTS.md` and the learning loop

- **`records/decisions.md`:** every decision at once, with who decided (user, agent, derived from a rule ID), origin
  and reason (DOC-02, AUT-03).
- **Session summary** `records/sessions/<YYYY-MM-DD>-<nn>-<slug>.md` at the end of every session: goal, what the user
  brought in, what was understood, decisions, done, open, next. A summary, never a transcript, never a secret.
- **`AGENTS.md`** (DOC-11): the agent writes only the project-owned sections (1, 5, 6, 7, 8, 9). The template-owned
  blocks between `<!-- aquarium:begin … -->` and `<!-- aquarium:end … -->` change only through a standards update
  (REL-12). Section 6 holds the mandatory items in short form, complete, because `records/` may leave Git.
- **Current state** (section 9): `Milestone`, `Step`, `Done`, `Next`, `Open points`, concrete, so that a new session
  without the chat knows where to go on (GIT-12).
- **Learning loop** (DOC-14): an architectural mistake of the agent is named, and the missing rule goes into section
  8 "Project rules" in the rule form; a gap of the Aquarium rules goes into `records/standards-feedback.md` (REV-05).
  The agent never changes a skill.
- **Pointer files and path hints** (DOC-12): `CLAUDE.md`, `GEMINI.md`, `QWEN.md`, `.github/copilot-instructions.md`,
  `.aider.conf.yml`, the pointer skills and the `aquarium-*` path hints (`.claude/rules/`, `.github/instructions/`,
  `.cursor/rules/`) hold only pointers; a rule written there is moved to `AGENTS.md`.

How to write each one, and how to write for agents: [guide-decisions.md](references/guide-decisions.md).

## 9. Commands

| Command | Does |
| --- | --- |
| `scripts/dev scripts/generate_docs.py` (`--check`) | writes (checks) the generated references and tables |
| `scripts/dev pytest tests/structure/test_documentation.py` | the drift, form and pointer tests of the documents |
| `scripts/dev python3 scripts/current_state.py --structure-only` | checks the form of "Current state" in `AGENTS.md` |
| `scripts/dev pytest tests/browser/test_screens.py --update-screenshots` | new reference images, the source of the screenshots |
| `scripts/licenses generate` | `THIRD_PARTY_NOTICES.md` and the list of "About" |
| `scripts/gates fast` | the drift and language tests with the other fast checks |

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| DOC-01 | Two areas: the project records in `records/` and the program documentation |
| DOC-02 | The records: their folders, the working language, decisions at once, session summaries, never secrets |
| DOC-03 | The complete document set, the same in every project, with the conditions of each document |
| DOC-04 | The README's fixed section order |
| DOC-05 | The functional specification: every function with its ID, trigger, inputs, outputs, errors, permission |
| DOC-06 | Documentation languages English, English with further languages, or one other language, in one file per document |
| DOC-07 | The glossary of the terms in every documentation language besides English |
| DOC-08 | Repository description, topics, image labels and release-note head from `pyproject.toml` |
| DOC-09 | Documentation is part of every step, decision, session and milestone |
| DOC-10 | The drift test: everything that exists is documented, nothing documented is gone |
| DOC-11 | `AGENTS.md`: its nine sections, the owned blocks, the Current state |
| DOC-12 | Pointer files, pointer skills and path hints hold only pointers |
| DOC-13 | The chat package for chatbots, template-owned |
| DOC-14 | The learning loop: a mistake becomes a project rule or standards feedback |
| DOC-15 | Every English text in American English, checked by a structural test |

All in [rules-documentation.md](references/rules-documentation.md). Close by: PRI-06, PRI-10 (in `aquarium-main`);
PLN-10, PLN-15, PLN-16, PLN-20 (in `aquarium-planning`); GIT-04, GIT-12, AUT-03, AUT-07 (in `aquarium-workflow`);
QUA-04 docstrings (in `aquarium-code-quality`); DAT-11, DAT-12, DAT-17 (in `aquarium-data`); CNV-08 (in
`aquarium-conversion`); REL-03, REL-08, REL-12 (in `aquarium-release`); REV-05 (in `aquarium-review`); FIN-04, FIN-09
(in `aquarium-closing`); SET-03, SET-04, SET-11 (in `aquarium-setup`); SEC-07, SEC-13 (in `aquarium-security`);
STK-06 (in `aquarium-stack`); CLI-11 (in `aquarium-backend`); MCP-06 (in `aquarium-external-access`).

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a documentation pass at the end of the milestone | the documents in the commit of their step (DOC-09) |
| editing `docs/cli.md`, `docs/openapi.json` or a generated table | change the source, run `scripts/generate_docs.py` |
| `docs/API.md`, `docs/COMPONENTS.md`, `ARCHITECTURE.md` in the root, `docs/dev/` | the fixed names of DOC-03; developer topics in `docs/development.md` |
| one README with a team part and a client part | the README of DOC-04 for everyone; the detail in `docs/` |
| a separate `README.de.md`, `docs/de/` | one file per document with both parts (DOC-06) |
| "see the English version" in the part of another language | every part complete |
| plans, session notes or decision logs in `docs/` | they belong in `records/` (DOC-01) |
| a `CHANGELOG.md` written from the decisions | generated from the Conventional Commits at the release (REL-08, `aquarium-release`) |
| ADRs for every choice, or none at all | §7: the cases of the rules and the three-part test |
| a one-paragraph ADR without the rejected alternatives | the rule form of PRI-10; the alternatives are what stop the next agent "fixing" it |
| editing an accepted ADR | a new ADR that supersedes it |
| a `GLOSSARY.md` or `CONTEXT.md` in the root | `docs/glossary.md`, only with a documentation language besides English (DOC-07) |
| "Wächter", "Schreiber" in a German text | the English names of the Aquarium parts in every language |
| SVG, PNG or Excalidraw files for a diagram | Mermaid in the Markdown, versioned with the text |
| a screenshot taken by hand, or of the developer's own colors | the reviewed reference images of the browser tests, default look |
| a command in a document that was never run | run it in the dev container, or mark the line as an example |
| rules in `CLAUDE.md` or `.github/copilot-instructions.md` | `AGENTS.md`; pointer files hold only the pointer (DOC-12) |
| a chat transcript as the session record | a summary from the template, without secrets |

## 12. Never

- A step committed without its documents, its "Current state" or a decision in `decisions.md`.
- A command, key, default, path, version, exit code or number in a document that the code does not have.
- An edit inside a generated file or region; a drift test made green by changing the test.
- Secrets, tokens, passwords or personal data from example files in a document or a record.
- A part in another language that is shorter than the English one, or a translated command, key or Aquarium name.
- Records in `docs/`, or the program's manual in `records/`.
- A change to a template-owned block of `AGENTS.md`, to a skill or to the chat package.
- `gh repo edit` for the description and topics without the user's permission (DOC-08).

## 13. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-documents.md](references/guide-documents.md) | writing or updating a document of DOC-03: what each holds, the functional specification, the user guide, the README, diagrams, screenshots |
| [references/guide-writing.md](references/guide-writing.md) | any document: evidence, the four kinds, plain style, examples, updating, two languages and the glossary, the final check |
| [references/guide-decisions.md](references/guide-decisions.md) | an ADR, a decision entry, the session summary, `AGENTS.md` and its Current state, a project rule, writing for agents |
| [references/rules-documentation.md](references/rules-documentation.md) | the binding rules of documentation (DOC) |
