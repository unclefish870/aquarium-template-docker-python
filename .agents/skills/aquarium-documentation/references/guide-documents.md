# The documents, one by one

How to fill each document of the set (DOC-03). The binding rules are in
[rules-documentation.md](rules-documentation.md); how to write in general is in [guide-writing.md](guide-writing.md).
This file says what goes where, so that every project's documents answer the same questions in the same places.

## 1. The map: `docs/README.md`

One table: every file and folder of `docs/` with one sentence on what it answers, in the order a newcomer reads them:
the user's documents (user guide, FAQ, installation, configuration, backup, operations, troubleshooting, security),
then the developer's (functional specification, architecture, data, interface, development, build, patterns,
licensing, glossary, `adr/`), then the references (`cli.md`, `api.md`, `openapi.json`, `mcp.md`, `reference/`). GitHub
shows this file when someone opens the folder, so it is the way in for everyone who does not start at the README.

```markdown
| Document | What it answers |
| --- | --- |
| [user-guide.md](user-guide.md) | how to do each task in the web interface and on the command line |
| [mcp.md](mcp.md) | how an AI agent connects, locally and over the network | <!-- aquarium:block <name> -->
```

- A new document gets its row in the same commit; the row of a building block's document carries the block's marker
  at its end (`mcp.md` carries `external-access`), so that the prune takes it along (SET-03). The setup step adds the rows of the documents it creates.
- The map names what exists and nothing else; `tests/structure/test_documentation.py` compares it with the folder.
- The map has no frame (§1a); it is the overview.

## 1a. The frame of every document

Every document directly in `docs/` except the map has the same frame (DOC-03), so that a reader knows where the
summary is and where the way on is:

| Section | Holds | German part |
| --- | --- | --- |
| `Overview` (always first) | what the document answers, for whom, and what it leaves to other documents; one paragraph | `Überblick` |
| the document's own topics | in the order a reader needs them | – |
| `Configuration` | the settings, files and variables this topic reads | `Konfiguration` |
| `Usage` | the everyday tasks, with the real commands | `Benutzung` |
| `Checking` | how a reader sees that it works: a command, a page, a log event | `Prüfen` |
| `Good practice` | what experience recommends, and what to avoid | `Gute Praxis` |
| `Development and operation` | what differs between the dev container and a running installation | `Entwicklung und Betrieb` |
| `See also` (always last) | the documents that continue the topic, each with half a sentence | `Siehe auch` |

- `Overview` and `See also` are always there. The five sections in between appear only where the document has
  something to say under them, and then in this order, after the document's own topics. An empty section is never
  written to fill the frame.
- With several languages in one file (DOC-06), the frame stands in each part, one level down (`### Overview` under
  `## English`), in the headings of the language (`config/build/doc_headings.toml`).
- The generated `docs/cli.md` gets its frame from the generator; nobody edits it by hand.

## 2. Who reads what

| Reader | Comes for | Documents |
| --- | --- | --- |
| someone deciding whether to use it | what it does, whether it fits, how to start | `README.md` |
| the user | how to do a task | `docs/user-guide.md`, `docs/faq.md`, `docs/configuration.md`, `docs/backup.md` |
| the operator | install, update, roll back, watch, repair | `docs/installation.md`, `docs/operations.md`, `docs/troubleshooting.md`, `docs/security.md` |
| a developer or an agent | how it is built and how to change it | `docs/functional-spec.md`, `docs/architecture.md`, `docs/data.md`, `docs/ui.md`, `docs/development.md`, `docs/build.md`, `docs/patterns.md`, `docs/adr/` |
| a script or another program | exact names and shapes | `docs/cli.md`, `docs/api.md`, `docs/openapi.json`, `docs/mcp.md`, `/llms.txt` |

Write each document for its reader. The user guide does not explain ports and adapters; the architecture does not
explain where the button is.

## 3. The functional specification

`docs/functional-spec.md` is the contract between the user's wishes and the code (DOC-05). Its entries are written in
the plan, before the code (PLN-10), with the same function IDs as the plan's table "Functions", and kept true with
every step.

```markdown
## Overview

<Purpose in two sentences. Non-goals: what the program deliberately does not do.>

| Module | Functions |
| --- | --- |
| `invoices` | F-INVOICE-01 Import invoices, F-INVOICE-02 List invoices, F-INVOICE-03 Export a month |

## F-INVOICE-01 Import invoices

- **Purpose:** reads the PDF invoices of a folder and stores amount, date and sender.
- **Trigger:** page "Invoices" → "Import"; `import invoice <folder>`; schedule `invoices-nightly` (optional).
- **Inputs:** a folder under `/data/invoices` (`data.folders`); files `*.pdf`, at most 20 MiB each.
- **Outputs:** one row per invoice; a job with one item per file; the summary "12 imported, 1 skipped".
- **Rules:** an invoice already stored (same sender, number and date) is skipped, not doubled. Amounts are read in
  the invoice's currency and never converted.
- **Errors:** folder missing → exit code 5 (input), "Folder not found: …"; a file that is no PDF → the item fails,
  the job goes on.
- **Permission:** role `operate`.
- **Changes data:** yes; safeguard: start warning with the number of files (DAT-12).
- **Acceptance criteria:** M2-S1-AC1, M2-S1-AC2, M2-S2-AC1.
```

- **One entry per function, not per screen or per command.** A function reached from the web, the CLI and a schedule
  is one entry with three triggers.
- **Concrete:** the real command, the real limits, the real message. "Handles errors gracefully" says nothing.
- **Flows** that have states (a job, a restore, a login, an approval) get a state diagram (§7).
- **Done means done:** a function that is planned but not built yet starts its entry with the line
  `- **Planned:** M3-S2` (`- **Geplant:** M3-S2` in German), the step that builds it, so that the document is never
  wrong; that step removes the line. The doc drift test lets such an entry stand without a command (DOC-05).

## 4. The user guide

`docs/user-guide.md` tells every function from the user's side, step by step, for the web interface and the CLI
(the parity rule makes both exist). Order it by what the user wants to do, not by module:

```markdown
## Importing invoices

1. Open **Invoices** in the sidebar and choose **Import**.
2. Pick the folder. The program shows how many files it found and asks before it starts.
3. The import runs as a job; its progress is on the page **Jobs**. You can leave the page.

![The import dialog](../tests/browser/screenshots/x86_64/invoices-import-light.png)

On the command line:

    docker compose exec app <program_name> import invoice /data/invoices --json

The result lists every file with `imported`, `skipped` or `failed`. Exit code 0 means every file was read.
```

- Name buttons and pages exactly as the interface does, in bold, in the document's language.
- Say what the user sees after each step, so that they know they are on the right path.
- One CLI example per task, real arguments, the output or its shape; the full syntax is in `docs/cli.md`.
- Errors the user can fix themselves go beside the step; everything else to `docs/troubleshooting.md`.

## 5. The README

Fixed order of DOC-04; the setup step writes it from `aquarium-main/assets/templates/project-README.md`. Keep the
order and fill every placeholder:

- **The sentence under the name** says what the program does for whom, in the user's words, without technology.
- **Features:** what a user can do, one line each, verbs first; no internal parts.
- **Screenshots:** the main pages, light look, default theme, from the browser tests (§8).
- **Quick start:** only the deployment targets the user chose, each copyable as it stands; the requirement (Docker in
  a Linux environment) in one sentence before it. Run it once on a clean folder before you write it down. Without
  GitHub (`permissions` local only) there is no CI, no release and no raw file to load: the two badges CI and Release
  go, and the quick start brings the image as a file (`docker load -i <program>-X.Y.Z-<arch>.tar`, CTR-14) and
  the Compose file of `deploy/compose/` copied beside it.
- **Usage, For AI agents and scripts:** the template's lines are true for every Aquarium program; remove only the
  lines of pruned blocks (the setup step does this for `external-access`).
- **Configuration, Backup, Updating:** two or three sentences each and the link; the detail lives in `docs/`.
- **Security:** only in a project that publishes, with `SECURITY.md` (REL-11); otherwise the section goes.
- **Credits** keep the line "Built with Aquarium" and the copyright (LIC-01).

The README says nothing the documents behind it do not also say; when a detail changes, the document changes and
the README only if its summary is no longer true.

## 6. The other documents

| Document | Holds | Check |
| --- | --- | --- |
| `docs/faq.md` | the questions readers really ask (from the plan, the reviews, the sessions), grouped by topic; each answer two to four sentences and a link to the detail, never the detail itself | every link opens; no answer contradicts the document it links to |
| `docs/installation.md` | first the shortest path from nothing to a running program, for a reader who never used Docker; then per chosen target (`deploy/<target>/`): requirements, volumes and their owner, ports, environment variables, secrets, the user ID, `TZ`, first start, update, rollback, removal; the Linux environment per host (CTR-01) | every step run once on that target, or marked "not tried on this target" |
| `docs/configuration.md` | the prose around the generated table: where settings live, how to change them (`set`, the settings page), precedence, format exceptions | the generated region (§4 of the skill) |
| `docs/architecture.md` | the modules and layers (Mermaid), ports and adapters, the data flow of each use case, the purpose table with the project's additions | the import contracts of `pyproject.toml`; the module list of `wiring.py` |
| `docs/data.md` | ER diagram, what lives in `/config` and `/data`, migrations, exports, external data; every table with its retention | the drift test of tables; the generated regions |
| `docs/backup.md` | what a backup holds, where it goes, the schedule, encryption, restore into the same and a new installation, external data | a restore done once in the dev container |
| `docs/ui.md` | the package tools the interface uses, building blocks, tokens, the program's components, the workbench, accessibility | the components in `frontend/src/components/` |
| `docs/operations.md` | logs, error IDs, exit codes, log events, jobs and schedules, status page, health check, measurements, audit log, diagnosis, capacity, emergency modes | the drift tests of exit codes and events |
| `docs/troubleshooting.md` | one row per known problem: what the reader sees, why, what helps; ordered by where it shows (build, start, browser, commands, backup, connections); the limits the program does not overcome, said plainly | each remedy tried once, or marked "not tried" |
| `docs/security.md` | the threat model, each row with the code and the test that prove it (SEC-13), known limits | the pointer test: every named file and test exists |
| `docs/development.md` | the dev container per host and editor, gate commands, the test strategy, the playground, adding a module, use case or adapter | each command run once |
| `docs/build.md` | why the image brings everything (PRI-15), where every file comes from, the waiting time, the archive and its size zones, `targets.toml`, the release flow | `config/build/targets.toml` |
| `docs/api.md` | endpoints, permissions, errors, paging, versions, polling, the OpenAPI link; with `external-access` also access from outside, client credentials, examples with `curl`, Python and an automation tool | the generated `docs/openapi.json` |
| `docs/patterns.md` | the project's own canonical patterns, once there is one: name, when, the file that shows it | the file exists |
| `SECURITY.md` | how to report a vulnerability, what happens then | – |

Documents the template ships (`architecture.md`, `operations.md`, `security.md` …) already describe the base; the
project adds its own parts in the same document, under the same headings, and removes what a pruned block took away.

## 7. Diagrams

Mermaid inside the Markdown: GitHub draws it, it is versioned with the text, and it can be reviewed in a diff. No
image files for diagrams, no other diagram tool.

| Question | Diagram | Where |
| --- | --- | --- |
| which parts exist and who calls whom | `flowchart TB` with a `subgraph` per layer | `docs/architecture.md` |
| what happens in which order between parts | `sequenceDiagram` | `docs/architecture.md`, `docs/api.md` |
| which states a job, a restore or a login passes | `stateDiagram-v2` | `docs/functional-spec.md` |
| which tables relate how | `erDiagram` | `docs/data.md` |

1. **Decide the layout first:** top-down for layers, left-to-right for a pipeline, a sequence for a conversation.
2. **Five to nine boxes.** More becomes two diagrams, or one overview and one detail.
3. **Short labels in the code's names:** module names, command names, table names. A box that needs a sentence is a
   paragraph.
4. **Every arrow means one thing:** "calls", "writes", "reads"; label it when the diagram mixes them.
5. **Escape** `<`, `>` and quotes in labels (`&lt;command&gt;`), or the diagram breaks on GitHub.
6. **Look at it rendered** (the GitHub preview, or the Markdown preview of the editor) before the commit.
7. **The text still says it.** A diagram is a second way in, never the only one; a reader with a screen reader gets
   the same from the sentences around it.

## 8. Screenshots

Screenshots come from the browser tests, not from a hand-made capture: the reference images of the visual comparison
(`tests/browser/test_screens.py`, `tests/browser/screenshots/<architecture>/`) are taken with the sample data, the
default look, a fixed size, in light and dark.

- A screen a document shows joins the visual comparison; after a meant change of the look, the reference images are
  written anew (`--update-screenshots`), looked at, and committed with the step. The document then shows the new
  image without a second capture.
- Documents link the x86-64 image of the light look; the dark one only where the difference matters.
- Every image has an alt text that says what it shows ("The import dialog with three files found"), not "screenshot".
- No real data, names or addresses in a screenshot; the sample data is invented (Faker with a fixed seed).

## 9. Before a document is done

- [ ] It answers the question its row in `docs/README.md` promises, for its reader.
- [ ] It has the frame of §1a: `Overview` first, `See also` last.
- [ ] Every command was run, every path and link opened, every name compared with the code.
- [ ] The generated regions are untouched and current (`scripts/generate_docs.py --check`).
- [ ] It agrees with the other documents: the same term, the same default, the same limit everywhere.
- [ ] Every documentation language is complete (DOC-06).
- [ ] No secret, token, password or personal datum.
