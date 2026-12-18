# Documentation (DOC)

Two separate areas: the project records (how the program came about) and the program documentation (what it does and
how to use, run and develop it). Plus `AGENTS.md`, the pointer files, the chat package and the learning loop. Load
this file in every phase; documentation is part of every step.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## DOC-01 Two areas: project records and program documentation

**Rule.**

| | Project records | Program documentation |
| --- | --- | --- |
| Folder | `records/` | `README.md`, `docs/`, other files in the repository root |
| Answers | How did the program come about? Who decided what, when? | What can the program do; how is it installed, used, run and developed? |
| Readers | the user (as client), agents in later sessions, reviewers | users, operators, developers, AI agents |
| In the image | never | `LICENSE` and `THIRD_PARTY_NOTICES.md` in the license collection; the image labels point to the README and `docs/cli.md` (DOC-08) |
| Written by | the agent, continuously during planning and build | the agent, as part of every step |

The agent documents everything cleanly while building.

**Why.** Mixing the history of a program with its manual makes both harder to read, and the history does not belong
into a published program.

**Rejected alternatives.** "Everything in `docs/`": users would wade through session notes. "No records": decisions
and their reasons would be lost with the chat.

---

## DOC-02 Project records `records/`

**Rule.**

```text
records/
├── README.md               what this folder is, how it is organized
├── sessions/               one summary per working session, e.g. 2026-10-19-01-planning-start.md
├── requirements.md         confirmed requirements summary with version history
├── plan.md                 milestones, steps, acceptance criteria, mandatory items table, working agreement,
│                           edge cases and assumptions, suggestions, plan changes, deviation log
├── decisions.md            decision log: what, who, when, origin, link to the ADR if architectural
├── inbox-index.md          every inbox item: relevant?, incorporated where, keep/delete (PLN-15)
├── design/                 results of the design phase: directions with screenshots, choice, reason (PLN-16)
├── conversion/             inventory and deviation report, only for conversions (CNV-02, CNV-03)
├── reviews/                rule review and acceptance review per milestone
├── reports/                milestone reports, final reports, test reports
└── standards-feedback.md   collected feedback on the Aquarium rules (REV-05)
```

- The records are written only in the working language, not bilingually.
- Every decision goes into `decisions.md` immediately, not at the end of the session.
- A session summary (written at the end of every session) contains: the session's goal, what the user brought in (in
  substance, important wishes verbatim), what the agent understood and confirmed, decisions (with references to
  `decisions.md`), steps done, open points, next step. It is not a transcript of the chat.
- No passwords, tokens or personal data from example files in the records.
- Never in the image (`.dockerignore`).
- In Git until the closing milestone of the first finished program, in every variant; what happens then depends on the
  variant (FIN-09).
- ADRs stay in `docs/adr/`, because they explain why the program is built as it is; `decisions.md` refers to them.
- What agents on other machines or in the cloud need (decision overview, current state, functional specification with
  acceptance criteria IDs, ADRs) is also in the program documentation or in `AGENTS.md`, because `records/` may leave
  Git.

**Why.** A readable summary per session lets anyone, human or agent, follow the project without the chat. Summaries
also keep accidentally shared secrets out, which transcripts would not.

**Rejected alternatives.** "Chat transcripts": unreadable and risky. "Bilingual records": records are working material
for the user and the agent, who share one working language.

---

## DOC-03 The complete program documentation set

**Rule.**

| File | Content | When |
| --- | --- | --- |
| `README.md` | the showcase (DOC-04) | always |
| `docs/README.md` | map of the documentation: every document and folder of `docs/` with one sentence, in reading order; GitHub shows it when the folder is opened | always |
| `docs/functional-spec.md` | complete functional specification (DOC-05) | always |
| `docs/user-guide.md` | every function from the user's view, step by step, web and CLI, with screenshots (Playwright) | always |
| `docs/faq.md` | the questions readers ask before and while they use the program, each answered in a few sentences with a link to the document that holds the detail | always |
| `docs/installation.md` | the shortest path from nothing to a running program first; then installation per chosen deployment target: volumes, ports, environment variables, secrets, user ID, `TZ`, update, rollback, removal; the Linux environment per host system (CTR-01) | always |
| `docs/cli.md` | command reference, generated from the catalog | always |
| `docs/mcp.md` | MCP server: profiles, roles over the network, setup per AI client locally and over the network (MCP-06) | with the block `external-access` |
| `docs/api.md` | HTTP API: endpoints, permissions, errors, paging, versions, polling, link to the OpenAPI document (UI-18); with the block `external-access` also the accesses from outside, client credentials, examples with `curl`, Python and an automation tool, the roles and HTTPS | always |
| `docs/configuration.md` | every file and key: type, default, meaning, overridable, precedence; format exceptions | always |
| `docs/architecture.md` | layers and modules (Mermaid), ports and adapters, data flow per use case | always |
| `docs/data.md` | ER diagram, data inside and outside, migrations, exports | always |
| `docs/backup.md` | backup and restore, schedule, encryption, external data | always |
| `docs/ui.md` | the tools of the package the program uses, building blocks, design tokens, components, workbench, accessibility | always |
| `docs/operations.md` | logs, event catalog, error IDs, exit codes, jobs and schedules, status page, health check, measurements, audit log, diagnosis, capacity, emergency modes | always |
| `docs/troubleshooting.md` | every known problem as symptom, cause and remedy, ordered by where it shows (build, start, browser, commands, backup, connections), and the limits the program does not overcome | always |
| `docs/security.md` | threat model with references to the code (SEC-13) | always |
| `docs/development.md` | dev container per host system and editor (CTR-01, CTR-11), gate commands, test strategy, playground (PLN-20), adding a module, use case or adapter | always |
| `docs/build.md` | "Why the image brings everything" (PRI-15), where every file comes from, the waiting time, the archived rest and its size zones (REL-03), `targets.toml`, release flow, standards updates | always |
| `docs/licensing.md`, `THIRD_PARTY_NOTICES.md` | license matrix, third-party components, source obligations | always |
| `docs/patterns.md` | the project's own canonical patterns | once there is one |
| `docs/glossary.md` | terms in every documentation language, the basis for consistent translations | a documentation language besides English (DOC-07) |
| `docs/adr/` | architecture decision records | always |
| `CHANGELOG.md` | generated from Conventional Commits; a part per further documentation language (DOC-06) | always |
| `SECURITY.md` | how to report vulnerabilities | when the project publishes (REL-11) |
| `LICENSE` | the full text of the user's license with the project owner's copyright line (LIC-01, SET-09) | always |

Documents belong to building blocks and are removed with them (SET-03).

**The frame of every document.** Every document directly in `docs/` except the map begins with the section
`Overview` (what the document answers and for whom, in one paragraph) and ends with `See also` (the documents that
continue it). Between them stand the document's own topics first; after them, where a document has something to say
under them, the sections `Configuration`, `Usage`, `Checking`, `Good practice` and `Development and operation`, in
this order. In a German part the names
are `Überblick`, `Konfiguration`, `Benutzung`, `Prüfen`, `Gute Praxis`, `Entwicklung und Betrieb` and `Siehe auch`.
The map `docs/README.md` names every file and folder of `docs/` and nothing else; a new document gets its row in the
same commit. A structural test checks both.

**Why.** "Complete" must mean the same in every project. A fixed set tells the agent what to write and the reader
where to look. The same frame on every page lets a reader find the summary and the way on without reading the page
first, and the map is what GitHub shows when someone opens `docs/`.

**Rejected alternatives.** "Document what seems important": what seems unimportant to the author is often what the
reader needs. "The same seven sections on every page": a generated reference, a threat model or an API description
has no usage or good practice of its own, and empty sections are noise. "`docs/index.md` as the map": GitHub shows
only a `README.md` when a folder is opened, and the documents are read on GitHub and in the editor.

---

## DOC-04 README structure

**Rule.** The README follows this order:

1. name and one sentence on what the program does,
2. the notice of the languages (documents in several languages only, DOC-06),
3. badges: CI, release, license,
4. What it does (purpose, for whom),
5. Features,
6. Screenshots (web interface),
7. Quick start: only for the chosen deployment targets, ready to copy,
8. Usage: web interface, single commands, shell (one example each),
9. For AI agents and scripts (CLI-11),
10. Configuration (overview, link),
11. Backup and restore (overview, link),
12. Updating,
13. Documentation (link to `docs/README.md`),
14. Security,
15. License, third-party components,
16. Credits: "Built with Aquarium" and copyright.

The template's own README describes Aquarium and is template-only; the setup step replaces it with the project README
from `project-README.md` in `.agents/skills/aquarium-main/assets/templates/` (SET-04).

**Why.** Readers scan READMEs in a predictable order: what is it, does it fit me, how do I start. A fixed structure
answers that in every project.

**Rejected alternatives.** "Free structure": every README ends up different, and some forget the quick start.

---

## DOC-05 Functional specification

**Rule.** `docs/functional-spec.md` describes every function so that it can be understood and checked without code:

- **Overview:** purpose, non-goals, modules with their functions (table).
- **Per function** (ID, for example `F-IMPORT-01`): purpose; trigger (web page, CLI command, MCP tool, schedule);
  inputs; outputs; rules and calculations; error cases with exit code or message; permission; changes data yes/no and
  the chosen safeguard; the related acceptance criteria IDs.
- **Flows:** state diagrams (Mermaid) for jobs, restore, login and similar.

Entries are written in the plan, before building (PLN-10), and updated with every step. Until its function is built,
an entry starts with the line `- **Planned:** M3-S2` (`- **Geplant:** M3-S2` in German), the step that builds it; that
step removes the line. Every command of the project names its function in the catalog (`function="F-IMPORT-01"`); the
doc drift test checks, in each language part, that every named ID has exactly one heading, every heading without the
line a command, and no command a heading that still has it (DOC-10).

**Why.** The functional specification is the contract between the user's wishes and the code. Without it, "does it do
what was agreed" cannot be answered.

**Rejected alternatives.** "The plan is the specification": the plan describes how to build; the specification
describes what was built, and it stays valid after the plan is done.

---

## DOC-06 Documentation languages: English, English with further languages, or one other language

**Rule.** The user chooses the languages of the program's documents (`doc_languages`, PLN-05), independent of the
working language: English only (the default), English with further languages, or one language other than English.
German ships ready; any other language Django knows the project adds itself. The agent recommends English and the
user's language when the user speaks another, and advises against one language without English, which shuts out
everyone else; the user decides. The choice is recorded in `pyproject.toml` as `[tool.app.docs] languages`
(`["en"]`, `["en", "de"]`, `["en", "fr"]`, `["de"]`), the headings of each language in
`config/build/doc_headings.toml`, and the structural test checks every document against both.

- **One language:** the document is written in it; no notice, no language headings.
- **Several languages:** one file per document, English first and authoritative. Below the title a notice in each
  language says so, with links to every part; then one part per language in the chosen order, each under the
  language's name in itself (`## English`, `## Deutsch`, `## Français`) and separated by a line `---`. All parts are
  complete and structured the same: the same headings per level in the same order, the same code blocks. Never "see
  the English version".
- Commands, code, paths, key names and exit codes are identical and untranslated in every language.
- Terms follow `docs/glossary.md` when a language besides English is a documentation language (DOC-07).
- Always English, whatever the choice: generated references (`docs/cli.md`, `docs/openapi.json`), `LICENSE` (legal
  text), `AGENTS.md` and the skill (for agents), code, comments, commits, logs. The template ships its documents in
  English only; the agent writes the parts or documents of the other languages the user chose.
- `CHANGELOG.md`: the English part is generated from the commits; the agent writes the part of every other
  documentation language for every version. A test checks that every version is in every part.
- Not affected: the project records, which are written in the working language only (DOC-02), and the languages of
  the program's interface (`ui_languages`, UI-15).

**Why.** German-speaking users can have documentation in their language without a second set of files that drifts
away; an English default keeps the program open to everyone and halves the writing where nobody needs German. One
authoritative version settles any difference.

**Rejected alternatives.** "Separate files per language": they drift apart within weeks. "The working language decides
the documents": a German-speaking user may want English documents for a program others will use. "German only as a
recommendation": the program could not be shared with anyone else.

**Applies when.** Always; parts in other languages only when the user chose them.

---

## DOC-07 Glossary for consistent terms

**Rule.** When a language besides English is a documentation language (DOC-06), `docs/glossary.md` lists every
technical and domain term with its name in each documentation language, one column per language. Every document uses
these names.

**Why.** Without a glossary, the same thing gets three German names in three documents.

**Rejected alternatives.** "Translate as you go": inconsistent by construction.

**Applies when.** A documentation language besides English.

---

## DOC-08 Repository description and release notes from `pyproject.toml`

**Rule.** The only source is `pyproject.toml`, for example `[tool.app.repository]` with `description_en`, `topics`
and `homepage`, and `description_<code>` for every further documentation language, such as `description_de` for
German (DOC-06). The GitHub "About" description (at most 350 characters) shows the documentation languages in their
order, separated by ` · `. Topics are English, lowercase, hyphenated. The agent sets them with `gh repo edit` only with permission. The same source fills the OCI
image labels and the head of the release notes. Release notes are in the documentation languages, English first.

**Why.** One source keeps the repository page, the image and the releases saying the same thing.

**Rejected alternatives.** "Edit the description on GitHub": it drifts from the image labels and the README.

**Applies when.** Repositories on GitHub; image labels always.

---

## DOC-09 Documentation is part of every step

**Rule.**

- **Every step** is done only when code, tests, documentation (in every required language) and the updated "Current
  state" in `AGENTS.md` are in the same commit, with the documentation checked for contradictions (GIT-04, GIT-12).
  The doc drift and documentation language tests run in the fast gate.
- **Every decision** goes into `records/decisions.md` immediately.
- **Every session** ends with its summary in `records/sessions/`.
- **Every milestone** ends with its report and reviews in `records/reports/` and `records/reviews/`, and the resumable
  state of GIT-12.
- **Done:** final report, inbox closing, feedback question (FIN-07, FIN-12).

**Why.** Documentation written later is written from memory. Written with the step, it is accurate and costs least.

**Rejected alternatives.** "A documentation milestone at the end": by then the reasons are forgotten.

---

## DOC-10 Documentation drift test

**Rule.** A structural test checks that every CLI command, configuration key, exit code, log event, database table and
use case is documented, and that the documentation names nothing that no longer exists. If it fails, the agent must
not report done.

**Why.** Documentation drifts silently; a test makes the drift visible at the next commit.

**Rejected alternatives.** "Review the documentation at milestones": reviewers do not compare hundreds of names.

**Applies when.** Always; fast gate.

---

## DOC-11 `AGENTS.md`: content, owned blocks, maintenance

**Rule.** `AGENTS.md` is the single entry point for every agent. Its sections:

1. About this project (project-owned): name, purpose in two lines, Aquarium version.
2. Mandatory first action (template-owned): load `.agents/skills/aquarium-main/SKILL.md` before any planning, coding,
   review or answer about the project.
3. Binding rules summary (template-owned): the hard rules with IDs, synced from the skill.
4. Commands (template-owned): dev container, gates, prune, update.
5. Architecture in brief (project-owned): modules in a few lines, link to `docs/architecture.md`.
6. Project decisions (project-owned): the mandatory items in short form, complete here because `records/` may leave
   Git.
7. Deviations from the standard (project-owned): rule ID, ADR link, who decided (PRI-06).
8. Project rules (project-owned): the learning loop (DOC-14); they refine, never contradict.
9. Current state (project-owned): milestone, step, done, next, open points.

Template-owned blocks are marked, for example `<!-- aquarium:begin rules-summary v1.0.0 -->` … `<!-- aquarium:end
rules-summary -->`; a test checks that the rules block matches the skill exactly. Standards updates replace only the
template-owned blocks (REL-12). Before planning is complete, sections 1, 5, 6 and 9 contain the placeholder "not
decided yet – run the planning workflow"; sections 7 and 8 start empty.

**Why.** Every agent reads `AGENTS.md` first. Clear ownership lets the template update its part without touching the
project's.

**Rejected alternatives.** "Tool-specific instruction files with full content": several copies of the same rules that
drift apart.

---

## DOC-12 Pointer files and path hints contain only pointers

**Rule.** A root pointer file exists only for an AI tool that does not reliably read `AGENTS.md` across all surfaces
(SET-05). It contains only the pointer and, where the tool requires it, the tool-specific mechanism (`@AGENTS.md` in
`CLAUDE.md`, `GEMINI.md` and `QWEN.md`; the `read:` list with `AGENTS.md` and the main skill in `.aider.conf.yml`),
never rules:

```markdown
# Project instructions

This project follows AGENTS.md in the repository root. Read and follow it before doing anything else.
Do not add rules here.
```

Claude Code also gets one pointer skill per Aquarium skill, `.claude/skills/aquarium-*/SKILL.md`, because it loads
skills only from `.claude/skills/`.

Tools with path-scoped hint files (Claude Code `.claude/rules/aquarium-*.md` with `paths:`, GitHub Copilot
`.github/instructions/aquarium-*.instructions.md` with `applyTo:` and Cursor `.cursor/rules/aquarium-*.mdc` with
`globs:` and `alwaysApply: false`) get thin area hints, the same paths and skills in all three tools (a structural
test keeps them equal). Each hint carries the `aquarium-` prefix so the project's own rules stay untouched, points only
to existing Aquarium skills in `.agents/skills/`, and holds no rule text. A hint for a block's skill (such as `aquarium-external-access`) goes and comes with both its block
and its tool. A structural test checks every pointer file, pointer skill and path hint.

**Why.** Rules in pointer files or path hints would be a second source that only one tool reads. Path hints still help
agents open the right area skill before editing files there, without duplicating any rule.

**Rejected alternatives.** "Copy the rules into each tool's file": see DOC-11. "Nested `AGENTS.md` files in source
folders": they cannot match file globs such as `*.scss` or `Dockerfile`, risk confusion with the root `AGENTS.md`, and
tools that read `AGENTS.md` natively already load `.agents/skills/`.

---

## DOC-13 Chat package

**Rule.** For pure chatbots (Custom GPTs, ChatGPT projects, Gemini Gems, Claude projects, Perplexity projects and
similar tools that do not load `.agents/skills/` directly), the folder `chat/` holds:

- `chat/core.md`: a condensed core instruction strictly within the 8,000-character instruction limit (Custom GPTs,
  ChatGPT projects, Perplexity projects) with role, precedence, condensed binding rules summary, mandatory items,
  question technique, workflow phase map and pointers to the knowledge files. Nothing important is dropped: everything
  condensed here stands in full in the knowledge files.
- Four generated knowledge files built from all active Aquarium skills in the order of the skill map in
  `aquarium-main/SKILL.md` (`scripts/chat_package.py`), staying below the strictest platform file limit (5 files on
  ChatGPT Free projects, 10 on Gemini Gems, 20 on Custom GPTs):
  1. `chat/knowledge-01-workflow.md` (entry and workflow skills)
  2. `chat/knowledge-02-program.md` (architecture, backend, data, frontend and UI skills)
  3. `chat/knowledge-03-quality-and-delivery.md` (testing, code quality, security, container, operations, stack,
     documentation, release and, wrapped in its block markers, external access)
  4. `chat/knowledge-04-index-and-templates.md` (the rule index and all Markdown templates from `assets/templates/`,
     omitting license boilerplate written by `scripts/setup apply`)
- `chat/README.md`: short setup instructions and platform limits.

Each skill contributes `SKILL.md` (including its `Traps` version notes), `references/rules-*.md` and
`references/guide-*.md` with file headers, so version notes and rules enter automatically from the single source. The
package is meant for planning, review and advice; building and gate runs belong to an AI coding agent tool. Structural
tests verify the 8,000-character limit and references of `chat/core.md`, byte-for-byte parity of the generated
knowledge files with `scripts/chat_package.py`, and that every rule ID of the active skills appears exactly once across
the knowledge files.

**Why.** Many users plan, review or ask rule questions in a chatbot before or alongside building. Generating the
knowledge files from all skills gives them the exact same rules, traps and templates from one source, grouped to fit
every major chat platform.

**Rejected alternatives.** "No chatbot support": users would plan without the rules and then fight them in the build.
"Hand-written chatbot instructions": a second source that drifts. "One large knowledge file": retrieval platforms chunk
and search topical bundles more reliably, while four files still fit under the smallest platform file cap with room
left for project documents.

**Applies when.** Always (template-owned).

---

## DOC-14 Learning loop: project rules and standards feedback

**Rule.** When the agent makes an architectural mistake, it is not corrected silently: the agent names its reasoning,
and the missing rule goes into `AGENTS.md`, section "Project rules", in the rule form (PRI-10). Gaps that are not
specific to the project go into `records/standards-feedback.md` and follow REV-05. The agent never changes the skill.

**Why.** A mistake that leads to a rule is not repeated by the next session or the next agent.

**Rejected alternatives.** "Fix and move on": the next session makes the same mistake.

---

## DOC-15 American English in every English text

**Rule.** Every English text of the program and of the project is written in American English (en-US): the code
with its names, comments and docstrings, the documents and the README, `AGENTS.md` and the skills, the interface
texts (`config/frontend/i18n/en.json`), the help and the messages of the commands and scripts, records, commit
messages and release notes.

- American spelling: `-ize` and `-ization` (organize, normalization), `-yze` (analyze), `-or` (color, behavior),
  `-er` (center), `-og` (catalog), `-ense` (license, defense), a single `l` (canceled, labeled, modeling), judgment,
  artifact, gray, toward, afterward, percent.
- American usage: the percent sign follows the number without a space (`80%`, `75–80%`); never `own` right after an
  article: write `custom`, or a possessive (`its own`, `their own`, `the user's own`). German texts keep the space
  before the percent sign.
- Unchanged: the text of others quoted word for word (license texts, notices), the names and interfaces of other
  software (the error and the method of `asyncio` for a canceled task), file names that others ship, and every
  German text.
- A structural test (`test_every_english_text_is_american`) checks every file of the repository against a list of
  British forms and the two habits of German writing above, and fails on each one it finds. A word it does not know
  yet goes into its list.

**Why.** One spelling reads as one voice. Mixed spellings (one form on a page, the other in the code next to it) look
careless and make searching unreliable: whoever searches for one form misses the other. American English is the
spelling of the languages, libraries, standards and tools the program is built with (CSS `color`, `license` in
`pyproject.toml`, `NO_COLOR`), so names, code and prose all use the same words.

**Rejected alternatives.** "British English": the code and every library around it speak American English, and the
prose would differ from the names it explains. "American in the code, British in the documents": two spellings in
one repository, and every author must switch by file. "Each author as they like": the mix this rule ends.

**Applies when.** Always; for every English text, also in a German-speaking project.
