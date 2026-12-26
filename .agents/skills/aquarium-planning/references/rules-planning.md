# Planning (PLN)

How a project goes from the first message to an approved plan, and how it keeps growing afterward, including its
scope and the playground. Load this file for the start round, discovery, targeted questions, the plan, every
extension cycle and whenever the playground is used during the build.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## PLN-01 Phases from first message to plan approval

**Rule.** Planning always runs in this order. The autonomy mode (AUT-01) only governs the build phase after plan
approval.

1. **Start round** (PLN-02): working language, kind of start, deployment targets, architecture, AI tools.
2. **Discovery** (PLN-03): the user tells freely; the assistant listens and confirms summaries.
3. **Transition question** (PLN-04).
4. **Targeted questions** (PLN-05 to PLN-08) until the completion gate is met (PLN-06).
5. **Requirements summary** confirmed (PLN-09).
6. **Plan** (PLN-10), its **review** in a fresh context (PLN-21) and **plan approval** by the user.
7. **Build**: milestone M1 starts with the setup step (SET-01); the last milestone is the closing milestone (FIN-01).
8. **Done**, then the feedback question (REV-05). Afterward the program can keep growing in extension cycles
   (PLN-18).

Every session starts by reading `AGENTS.md` (section "Current state") and checking for a newer template version
(REL-13).

**Why.** A fixed sequence means the user always knows where they are, and every agent picks up a project at a known
point. Listening before asking avoids questions the user was about to answer anyway.

**Rejected alternatives.** "Start with a questionnaire": it asks what the user would have told anyway and tires them
before they have said what they want. "Plan as you build": without an approved plan there is no scope, so there is no
way to say when the program is done.

**Applies when.** Every new project and, in short form, every extension cycle.

---

## PLN-02 Start round: language, kind of start, deployment targets, architecture, AI tools

**Rule.** The start round has five fixed questions, asked in this order. Anything the first message already answers is
not asked. The three-questions-per-round limit (PLN-07) does not apply to the start round. With a native question
tool the working language comes alone, in both languages; the other four follow in the chosen language, split as
PLN-07 says when the tool shows fewer questions or options than they need.

1. **Working language** (`working_language`, preference): English, German or any other language the user names. This
   question is asked in English and German because the user's language is not yet known; the user may answer in any
   language. From then on the assistant talks to the user in the chosen language. The setup step stores it in
   `pyproject.toml` (`[tool.app.records] language`); the check for American English (DOC-15) reads `records/` and
   `playground/`, which are written in it, only when it is English.
   The languages of the documents (`doc_languages`) and of the program's interface (`ui_languages`) are separate
   questions (PLN-05).
2. **Kind of start** (`start_kind`, preference): build a new program, convert an existing program, or extend an
   existing program. Extending always starts with converting the program to the Aquarium standard and then adds the
   extension in its own milestone (PLN-17); a program that already follows the current standard goes straight to the
   extension. An existing program without a web interface gets one (UI-01); the assistant says so here.
3. **Deployment targets** (`deployment_targets`, fact, multiple choice): every system the program will run on, for
   example Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose, or another one. A server in the
   cloud (a VPS, a root server, a provider's virtual machine) is plain Docker/Compose: one container, a reverse proxy in
   front, `/config` on a disk of the server; several copies behind a load balancer are no target (CTR-15). The agent
   writes the file for each in the setup step (CTR-12, SET-06); for another system it reads that system's
   documentation.
4. **Architecture** (`architecture`, preference): the architectures the program is built for: x86-64 only, ARM64 only,
   or both. The three are equal options, each with its consequences: one architecture builds faster and keeps the
   toolchain and the lock file smaller, but the image runs only on devices of that kind; both run everywhere and cost
   build time and a second CI runner. The assistant adds one sentence on how the user finds out what their devices use,
   as help for the choice, not as a recommendation.
5. **AI tools** (`ai_tools`, fact, multiple choice): every AI tool the user works with. The answer decides which
   pointer files stay (SET-05). With the question the assistant says in one or two sentences, without glossing over
   it, that Aquarium also works with a local model (a language model on the user's own computer, in a tool that can
   use one): there is no API budget and no running token cost, but the work can take considerably longer, and on more
   complex tasks the agent may go around in circles, so that the user has to stop it, correct it or start it again,
   which happens with strong cloud models much more rarely or not at all. A local model changes no rule and no check.

The kinds follow PRI-09: no recommendation on the language, the kind of start, the targets, the architecture or the
tools.

**Why.** These five answers shape everything after them: the language of every conversation, the way the work starts,
the files for the deployment targets, the architectures of the lock file and the image, and the files each agent
loads. Asking them first prevents rework.

**Rejected alternatives.** "Infer the language from the first message": a German speaker may write the first line in
English, and every later question depends on understanding the answers. "Ask the architecture later": it determines the
lock file, the archived files and the CI matrix. "Recommend the architecture from the deployment targets": the targets
do not say which hardware the user owns; a guess presented as a recommendation builds the wrong image.

**Applies when.** The first session of a new project.

---

## PLN-03 Discovery: listen, confirm summaries, flag conflicts

**Rule.** After the start round, the assistant asks what the program is about. The user tells freely: text, files,
images, ideas, including ideas for the user interface. The assistant:

- takes in everything and stores files in `inbox/` (PLN-15),
- always confirms a summary of what it has understood, and corrects it until the user agrees,
- notes conflicts with fixed rules immediately and visibly, and resolves them later in the targeted questions using
  the solution ladder (PRI-04).

The assistant does not interrogate during discovery; it asks only to understand what was said.

**Why.** Users describe programs in their own order and words. Confirmed summaries catch misunderstandings early, when
they cost nothing. Flagging conflicts at once avoids a surprise at plan approval.

**Rejected alternatives.** "Ask follow-up questions on every detail": it breaks the user's flow and front-loads
questions that later answers would have settled. "Resolve conflicts immediately": the full picture often shows a
middle path (PRI-04) that is not visible yet.

**Applies when.** New projects and extension cycles.

---

## PLN-04 Transition question before targeted questions

**Rule.** When the assistant has enough to work with, it asks, in the working language and in substance: "I have a few
targeted questions. Shall I ask them, or would you like to tell me more first?" The targeted questions start only when
the user agrees.

**Why.** The user decides when they have said everything important. Switching to questions without asking cuts off
ideas the user had not yet mentioned.

**Rejected alternatives.** "Start the questions as soon as the assistant has enough": "enough" for the assistant is
not "everything" for the user.

**Applies when.** Between discovery and targeted questions, in new projects and extension cycles.

---

## PLN-05 Mandatory items and answer types

**Rule.** A program is built only when every applicable mandatory item is answered at the end of planning. It does not
matter when or where it was answered: in the first message, in a round of questions or in material the user provided.
Only what is missing is asked.

**Kinds and answer types.** Every item has a kind (PRI-09), and the kind decides when it counts as answered:

| Kind | Answer type | Counts as answered when |
| --- | --- | --- |
| Fact | explicit only | the user states it. The agent helps to find it out and never assumes it. A fact the user cannot find out becomes an expert question about what to do meanwhile. |
| Preference | explicit only | the user chooses one of the equal options or gives their own answer. Nothing is preselected or marked. |
| Expert question | recommendation acceptable | the user chooses an option, accepts the recommendation, or answers "everything as recommended". |
| Derived | – | a fixed rule derives it from items already answered. |

Anything read from the user's material is confirmed through the requirements summary (PLN-09). A mixed item is split,
and each part follows its own kind.

**Always**

| Key | Content | Kind |
| --- | --- | --- |
| `working_language` | English, German or another language (PLN-02) | preference |
| `start_kind` | new program, conversion, or extension (PLN-02); an extension is converted first (PLN-17) | preference |
| `deployment_targets` | Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose, other (PLN-02); the files in `deploy/` follow (CTR-12) | fact |
| `architecture` | x86-64, ARM64 or both (PLN-02) | preference: the three as equals |
| `ai_tools` | every AI tool in use; decides the pointer files (SET-05) | fact |
| `scope` | one of six options, five without publishing (PLN-19) | preference |
| `purpose` | goal and constraints, as the confirmed requirements summary | preference |
| `io_definition` | inputs (what the user has) and outputs (what the user wants) | fact (inputs), preference (outputs) |
| `non_goals` | what the program explicitly does not do; the agent lists candidates from the requirements, none marked | preference |
| `program_name` | name of image, repository and command; the internal package stays `app`. Its form: lowercase letters, digits and `-`, starting with a letter, at most 64 characters (`scripts/setup` refuses any other); a display name for the documents may differ | preference |
| `two_factor` | whether the program offers two-factor sign-in (SEC-09); the template can do both; the asked block `two-factor` follows the answer (BLK-02) | preference |
| `copyright_owner` | the name in the line `Copyright (c) <year> <name>` of `LICENSE` (SET-09): a person or an organization, exactly as it is to appear; the Git author name is a suggestion, never the answer | fact |
| `license` | the program's license (LIC-01); the agent recommends MIT and explains the consequences of the alternatives; Aquarium stays visible as a third-party component | expert question |
| `installable_app` | whether the program can be installed as an app of its own (UI-05); the agent says plainly what the browsers allow: over plain HTTP at most a shortcut in a window of its own; over HTTPS (or on `localhost`) the installed app with its service worker, which opens the app without a connection and says that the program cannot be reached; never push messages; the asked block `installable-app` follows the answer | preference |
| `feedback` | whether accounts can let the program play a tone, speak or show a notification of the system when one of their jobs ended (STK-02), each off until the account turns it on; the agent says plainly that Chrome on Android shows such a notification only through the service worker of `installable-app`, so over HTTPS; the asked block `feedback` follows the answer | preference; not asked when the confirmed requirements already call for it |
| `external_access` | whether other programs are to reach the program from outside, the external API and MCP (scripts, automations, other services, AI agents); the asked block `external-access` follows the answer: "yes" keeps the external API with personal access tokens and OAuth clients, each with a role and never `admin` (UI-18), the MCP server locally and over the network (MCP) and the API reference; "no" removes all three, and the API answers only the session of the Vue app; the agent names the consequence of each answer, for "yes" that it is a door that wants HTTPS (SEC-07) | preference, asked in every planning of a variant that has the block, also when the requirements seem to answer it; the agent gives no recommendation |
| `doc_languages` | languages of the program's documents (DOC-06): English only, English with further languages (German ready, any other the project adds), or one language other than English; the agent recommends English and the user's language to a user who speaks another, and advises against one language without English | expert question (the recommendation follows from the user's language) |
| `ui_languages` | languages of the program's interface (UI-15): English always, German ready as a further language, any other language Django knows added by the project; a language besides English and German gets the step that translates its texts in M1, naming `config/frontend/i18n/<code>.json` ([guide-languages.md](../../aquarium-frontend/references/guide-languages.md)) | preference |
| `building_blocks` | the blocks by need (`sortable`, `dashboard`, `panes`, `user-secrets`; BLK-02) the program's functions call for, each with the function that needs it; never asked block by block: the agent lists them from the confirmed requirements and the interface concept (BLK-04); the base is always there (STK-03), the asked blocks have their own items, and blocks that turn out unused go in the closing milestone | expert question (the agent's list, confirmed with the plan) |
| `working_data` | which working data the program processes and where it lives (DAT-01, DAT-02): files under `/data` (local volume or NAS share), folders another program owns as external paths, mounted or on a WebDAV or SFTP server (each with its purpose and whether the program may write there, DAT-01), or an external database (recommended PostgreSQL; MariaDB, MySQL or a SQLite file on a local disk when the user has or wants one, and a backup moves the data from one to another later; block `external-db`, DAT-13, always with all four, so never ask which of them to keep; a database another system owns only read); never where the program keeps its own data, which DAT-15 decides; the answers decide what the setup step prunes (`external-db`, `example-db`); the internal data stays on the local `/config` volume | fact (where the data lives today), expert question (where it is kept) |
| `data_retention` | how long working data stays (DAT-01, DAT-17): for every folder of the program under `/data` and every table of its own external database, whether the data may grow without end or is removed after a time or beyond a number; the user decides for their program. Removing is a scheduled job of the program (DAT-16), never the clean-up; the answer is the `kept` of the entry in the data map | expert question by the kind of data (what cannot be replaced stays, what can be made again may go); a rule that removes data explicit only: "everything as recommended" never accepts one |
| `backup` | schedule, encryption, location of `/data` (it holds the backups, BAK-05), how strictly a backup another key signed is treated (`backup.signature`: `soft` restores it with a warning, `strict` asks for its fingerprint, BAK-03), that an external database of the program's own is the second part of every backup and needs room on `/config` (BAK-02), and whether the program also backs up the other working data (BAK-08); backup itself is always part of the program (BAK-01) | expert question; the available locations are a fact; backing up the working data explicit only |
| `accessibility` | baseline (always) or WCAG 2.2 AA | expert question (baseline, unless the requirements name users who need more) |
| `network_access` | this machine only / home network / internet | preference |
| `password_setup` | how the first administrator account is set: in the browser with a one-time code from the container log, only with a command in the terminal, or by the first visitor; resetting by command is always possible | expert question (one-time code); "first visitor" explicit only, with its consequence named and an ADR |
| `backup_key` | whether backups hold the secret key that signs the logins: with it, whoever can read a backup could forge a login; without it, a restore keeps the current key, and after a restore on a new computer everyone signs in again | expert question (no); the user's choice sets the default in `app_config.yaml`, which the operator can change with `set` |
| `permissions` | Git variant: local only / local first, then GitHub / full GitHub (GIT-09); for "local first", the follow-up: full history or fresh start (FIN-10), noting that archived files above 100 MiB in the history allow only the fresh start; publishing yes/no, only with GitHub: releases, pre-releases and the image in `ghcr.io` (REL-07); without it the project has versions and no releases; GitHub account and repository | preference (account and repository: fact) |
| `dependencies` | packages and bundled tools with purpose and license class | expert question; weak copyleft, AGPL and non-open-source only explicit (W3) |
| `testing` | the test package for the project's own code (QUA-14): `light` (the minimum: a test for every acceptance criterion, the contract test of every port), `standard` (also coverage limits, the browser tests of the project's pages, a short load test), `heavy` (also mutation testing of the changed files, more property examples, a longer load test) or `complete` (everything, as the template tests itself); and which further kinds of tests the agent writes: property-based tests of the project's parsers and adapters (QUA-12), end-to-end tests of its functions in the container; for each package the agent names what it finds and what it costs in time on the user's machine and in the CI, and says that the user can change it at any time; the setup step writes the package into `config/build/gates.toml` | preference, always asked; the agent recommends nothing and preselects nothing; "everything as recommended" does not answer it; when the user gives no answer, `standard` stands, and the agent says so |
| `autonomy_level` | autonomous, guided or expert for the build phase, each explained with the user's own part, the duration and how often the agent stops and asks (AUT-01); autonomous includes the deviation authority (AUT-05) | preference |
| `workflow_agreements` | every point of the working agreement (AUT-04) | per point, as AUT-04 states; in autonomous mode four points are derived from the mode |
| `edge_cases` | already processed, missing permissions, empty input, concurrent runs, and program-specific edge cases | expert question; every assumption confirmed |

**When applicable**

| Key | Condition | Content | Kind |
| --- | --- | --- | --- |
| `variant` | `config/build/blocks.toml` names more than one `[variant.<name>]` | which program of the family this becomes; asked first, before the building blocks, since each variant keeps its data in its own way. The agent explains each in one or two sentences from its entry in `blocks.toml` and says that the choice cannot be changed later: another variant is a new program | expert question (by the requirements) |
| `data_protection` | data is changed, overwritten or deleted | list of operations, safeguard per operation | expert question (by kind of data) |
| `further_targets` | `working_data` names a database or a kind of storage the template does not support (DAT-01: local disks, mounted SMB or NFS shares, folders on WebDAV and SFTP servers; DAT-13: the external databases) | for each such target, whether the agent adds an adapter behind its gateway (ARC-14, "Adding a target"); the agent says what the adapter takes and, when the target cannot be mapped correctly behind the gateway, that it is not built and why | fact (the user's systems), expert question (the adapter) |
| `db_password_way` | the program keeps working data in an external database of its own (`working_data`, block `external-db`), in a variant with the part `database-servers` of `config/build/blocks.toml` | how the password reaches the program: as the file `db_password` or as the variable `DB_PASSWORD` (with plain Compose in `.env`); the agent names both sides (SEC-05) | preference, no recommendation; both are equal |
| `ci` | `permissions` is "local first" or "full GitHub" | whether the project uses the GitHub CI (REL-06): on every push and pull request the check gates, on `main` the verify gates and on every version tag the full gates, all on GitHub's runners for each chosen architecture; the agent names what it costs: a public repository runs free, a private one draws on the account's free minutes (on GitHub Free about 2,000 a month on x86-64, REL-10); "no" removes `.github/workflows/ci.yml` in the setup step, and the gates run only on the user's machine | preference, explicit only, no recommendation |
| `mcp_schedule_changes` | `external_access` is "yes" | whether AI agents may create, change and delete schedules through MCP (MCP-02, DAT-16); the setting is off unless the user chooses otherwise | preference |
| `reverse_proxy` | reachable beyond this machine | yes/no, which one, and where it runs: its address or Docker network goes into `web.trusted_proxies`, never the whole home network; a host name of its own or a path of a shared one, which goes into `web.base_path` (SEC-07) | expert question (yes); an existing proxy is a fact |
| `https` | reachable beyond this machine | yes/no | expert question (yes) |
| `notifications` | the program has long-running jobs, schedules or backups | whether and how to notify (e-mail, ntfy, Gotify, Telegram and others); the user provides the service | preference (whether), fact (the service) |
| `data_amount` | data grows with the input, or parallelism is considered | realistic amount of data for streaming and benchmark; an estimate is enough | fact |
| `conversion_path` | converting an existing program (PLN-17) | Aquarium into the existing repository, or the program into the template (CNV-01) | expert question (by the source material) |
| `migration` | converting an existing program (PLN-17) | approval of the deviation report (CNV-03), migration path of user data (CNV-10) | preference (the user's approval; explicit only) |

**Derived, no question**

| Key | Derived from |
| --- | --- |
| `toolchain_location` | `permissions` and the size zones (REL-03) of the archived files; in the large zone a preference of the user, in autonomous mode fixed to "directly from the source" |
| `version` | not asked: the setup step writes `0.0.0`, every milestone end sets the next version, the closing milestone the version of `scope` (PLN-19, REL-08) |

For `reverse_proxy` and `https`, the assistant explicitly recommends both for anything beyond "this machine only"; the
user decides. If the user declines, the assistant names the consequences openly (for example, passwords traveling in
clear text across the network) and records an ADR (SEC-07).

**Evidence.** `records/plan.md` contains the mandatory items table with key, answer, origin (first message, round of
questions, recommendation accepted, derived from rule), decider and reason. Open rows block plan approval. From the setup step on,
`AGENTS.md` (section "Project decisions") repeats the decisions in short form, because `records/` may leave Git later
(DOC-02).

**Why.** Missing answers become silent assumptions, and silent assumptions become the wrong program. The kinds tell the
agent where it must recommend, where it presents equal options and where only the user knows the answer.

**Rejected alternatives.** "A default for every item": some items, such as the UI language or what may be published,
must never be guessed. "One fixed form at the start": see PLN-01.

**Applies when.** Planning of every new project; extension cycles ask only the items the extension touches.

---

## PLN-06 Completion gate

**Rule.** Plan approval is possible only when no applicable mandatory item is open. Before that, there is no approved
plan and no project code, in every mode; the plan in progress holds the mandatory items table with its open rows. The
assistant never starts with an open mandatory item, however obvious the answer seems.

**Why.** The gate guarantees completeness at the one point where it matters, without making the conversation rigid.
Everything before the gate can happen in any order.

**Rejected alternatives.** "A start block that must be filled before anything happens": the gate at the end secures
the same without forcing an order on the conversation. "Start building and ask later": late answers cause rework.

**Applies when.** Before every plan approval, including plan addenda in extension cycles.

---

## PLN-08 Review depth

**Rule.** The review depth decides how critically the assistant questions the user's project wishes.

| Level | Behavior |
| --- | --- |
| 1 Light | only missing mandatory items; no objections to project wishes |
| 2 Standard (default) | questions unnecessary features, dependencies and complexity according to proportionality (PRI-11) |
| 3 Deep | actively searches for edge cases, asks for a reason for every project wish, asks in advance what could make a decision fail |

The review depth applies only to the user's wishes, never to the fixed rules; those are decided. On every level the
fixed rules are enforced, a provable defect is named, and all mandatory items stay mandatory. Level 2 is the default
fixed by this rule and applies without asking; it is not an open question in the sense of PRI-09. The assistant
mentions the other levels once; the user can switch at any time.

**Why.** Some users want speed, others want to be challenged. A default that fits most, with a stated way to switch,
serves both without a question.

**Rejected alternatives.** "Always challenge everything": it slows down users who know what they want. "Never
challenge": unnecessary features become permanent cost.

**Applies when.** Discovery and targeted questions.

---

## PLN-09 The requirements summary adds nothing

**Rule.** From the raw, possibly dictated request the assistant first writes a structured summary: goal, inputs and
outputs, constraints, non-goals, open points. It adds nothing; whatever it does not know becomes an open point. Work
continues only after the user confirms it. The confirmed summary is kept in `records/requirements.md` with a version
history.

**Why.** A summary that quietly adds features is a plan the user never asked for. A summary that lists open points
shows the user exactly what is still missing.

**Rejected alternatives.** "Fill gaps with sensible defaults": defaults are decisions, and decisions belong to the
user (PRI-09).

**Applies when.** After discovery, and again whenever the requirements change.

---

## PLN-10 Plan structure

**Rule.** The plan in `records/plan.md` contains:

- the confirmed requirements (link to `records/requirements.md`) and non-goals,
- the scope and the version of its closing milestone (PLN-19),
- the module cut (ARC-03), for the whole program even if the scope builds only part of it,
- for every function, the mechanism of the program it builds on (backup, jobs, schedules, notifications, the
  gateways; STK-01), or why none fits,
- milestones made of single steps; milestone M1 starts with the setup step M1-S1 (SET-01), and the last milestone is
  the closing milestone (FIN-01),
- steps cut as vertical slices: one use case complete with tests, so that each step is one atomic commit (GIT-04),
- acceptance criteria with IDs, for example `M2-S3-AC1`; at least one test names each ID, and a criterion without a
  test is not met,
- an entry in `docs/functional-spec.md` for every function, with its function ID (for example `F-IMPORT-01`) and its
  acceptance criteria IDs (DOC-05), written before it is built,
- the mandatory items table (PLN-05) and the working agreement (AUT-04),
- the building blocks the program keeps, each with its kind and what it is kept for (BLK-04), and the retention of
  the working data per folder and table (`data_retention`, DAT-17),
- the sections "Edge cases and assumptions", "Suggestions", "Plan changes" and "Deviation log".

The user approves the plan explicitly. A plan is mandatory in every mode.

**Why.** Milestones and steps make progress visible and every state resumable. Acceptance criteria with IDs connect
the plan, the tests and the functional specification, so "done" can be proven, not claimed.

**Rejected alternatives.** "A rough roadmap is enough": without acceptance criteria nobody can prove the program does
what was agreed. "Separate documents for each part of the plan": the plan is read as a whole; one file keeps it
consistent.

**Applies when.** Planning and every plan addendum.

---

## PLN-11 No silent assumptions

**Rule.** Every edge case (already processed, missing permissions, empty input, concurrent runs and the program's own
edge cases) is either decided or marked as an assumption for confirmation. Whatever is not in the plan is asked; in
autonomous mode it is decided by the rules and logged (AUT-03).

**Why.** Edge cases decide whether a program is robust. An assumption made silently is discovered by the user, usually
at the worst moment.

**Rejected alternatives.** "Handle edge cases when they come up": by then the data may be damaged.

**Applies when.** Planning and building.

---

## PLN-12 Brainstorming only for open project questions

**Rule.** Brainstorming is used only for open questions of the project, never for fixed rules. It lists all options
with advantages and disadvantages first; then, clearly separated, the recommendation if it is an expert question, or
no recommendation if it is a preference (PRI-09). If the options can only be judged by trying them, the playground
compares them (PLN-20). The choice and the rejected options are recorded as an ADR.

**Why.** Open project questions benefit from seeing the whole option space. Fixed rules are decided (PRI-02);
brainstorming them would reopen them.

**Rejected alternatives.** "Recommend directly without options": the user cannot judge a recommendation without seeing
what it was chosen over. "Recommend on matters of taste too": see PRI-09.

**Applies when.** Open project questions in planning and extension cycles.

---

## PLN-13 No scope drift; suggestions list

**Rule.** Only what is in the approved plan is built, in autonomous mode too; the deviation authority changes the way,
never the scope. The agent's own ideas go into the "Suggestions" list in `records/plan.md` and wait for the user's
decision. The non-goals state what the program explicitly does not do.

**Why.** Every unrequested feature has to be tested, documented and maintained. Keeping ideas in a list keeps them
without paying that cost before the user wants them.

**Rejected alternatives.** "Build small improvements along the way": small additions add up and blur what was agreed.

**Applies when.** Building, in every mode.

---

## PLN-14 Template code is the base; no project code before approval; experiments in the playground

**Rule.** The template already contains code: the core and the building blocks. It is the base of every project.
Project-specific code is written only after plan approval. Before that, the agent may read, run and explain the
template code. A throwaway experiment to settle a technical question, such as a parallelism measurement, runs only in
the playground (PLN-20); before plan approval only with the user's consent in each case. Its result goes into the plan
or the records, never into the product as production code.

**Why.** Code written before the plan is approved encodes decisions that have not been made. The template code is
different: it is the agreed baseline every project starts from.

**Rejected alternatives.** "Prototype the real program while planning": prototypes tend to become the product, with
all the shortcuts they were allowed to take. "Experiments anywhere in the repository": they mix with the product and
are hard to remove completely.

**Applies when.** Before plan approval.

---

## PLN-15 Inbox: collect, incorporate, clean up

**Rule.** Everything the user brings goes into the folder `inbox/` (ignored by Git, never in the image): files, images,
documents, and whole programs or repositories that are to be converted, rebuilt or built in. Whenever the assistant
needs material from the user, it says where to put it: "please put it into `inbox/` or give it to me here in the
chat"; if the user uploads something in the chat and the tool has file access, the assistant stores it in `inbox/`
itself. Each item is listed in `records/inbox-index.md`: relevant or not, where it was incorporated, keep or delete.

Everything relevant is incorporated into the project: into the plan, the documentation or test fixtures; images go
into `docs/assets/` only with the user's consent. Personal data never enters Git. An item that has been worked through
moves to `inbox/processed/`, so the folder shows what is still open. At the end both are deleted: deleting is the
default, and the assistant shows the list and asks once whether everything may go (FIN-07).

**Why.** User material is the most precise description of the program, but it often contains personal data. One known
place, ignored by Git, keeps it available and safe; the index and the processed folder make sure nothing is forgotten.

**Rejected alternatives.** "Commit the material for traceability": personal data would stay in the Git history
forever. "Keep it only in the chat": the next session or another agent would not see it. "Delete without asking": the
inbox may hold the user's only copy.

**Applies when.** Whenever the user provides files, images, documents, programs or repositories.

---

## PLN-16 Design phase

**Rule.** Before the first screen of the Vue app is implemented, a design phase comes. The look the template ships is
a sample design, only the starting value (UI-11); every program gets its own.

1. Capture the user's style: wishes, examples, material in `inbox/`; when converting, the screenshots of the old
   interface (CNV-02). Ask whether the user brings a model or a finished design.
2. Build the design as clickable prototypes in the playground (`playground/design/`, PLN-20), by one of three cases:
   - **no model:** two to three directions; the user chooses one. The design direction is a preference: the
     directions are shown side by side as equals, without a recommendation (PRI-09);
   - **a model** (another program, a screenshot, a brand): one direction close to the model;
   - **a finished design** of the user (drafts, a style guide): one prototype that rebuilds it as faithfully as
     possible; a conversion keeps the old look this way (CNV-03).
3. **Only with the package's means:** the tokens of `ui.json`, Tabler's approved parts, the template's components, the
   tools of the package and custom partials on tokens (UI-06, UI-11); never another library or a second way for
   something the package covers (STK-05). What the package does not cover, an effect for instance, is added by STK-06:
   built on tokens in a partial of the program's own, else the smallest maintained tool (UI-11).
4. **Where a rule stands in the way** of an exact rebuild (contrast of 4.5:1 and 3:1, the CSP, accessibility, Lucide
   as the only icon set), the agent takes the nearest allowed solution (a color changed in lightness only, the most
   similar Lucide icon), tells the user with the reason and records it.
5. **Fonts:** Geist and Geist Mono are only the template's default. The agent asks which fonts the program uses,
   recommending the default or the model's fonts; another font comes in by the rules of STK-02: self-hosted, under a
   free license (LIC-02), only the character sets the program's languages need, named in the tokens `font`,
   `font-heading` (headings, when they differ) and `font-mono`, shown in the workbench, never from a font service.
6. Record the result in `records/design/`: the directions or the model with screenshots, the choice and its reason,
   and every deviation of item 4.
7. Agree every color and font of the chosen direction with the user, the sidebar, the bar, the icons, the borders and
   the headings' color and font included, and write them as design tokens into `ui.json`, and only there (UI-11);
   never into a stylesheet or a component.
8. Check the workbench (UI-12) with the new tokens, including the contrast measurement (UI-14).
9. Then implement the interface; the prototypes are deleted with the playground topic.

The design phase is a planned step of the plan and also confirms which building blocks of the interface the program
needs (BLK-04). When the user wants the build to run autonomously, the design phase (points 1 to 7) runs before plan
approval, while the user is still there to choose; if it cannot, the agent takes the direction closest to the user's
material, marks every choice of color and font as provisional and asks about them in the closing milestone (AUT-10). The prototypes are playground code, never product code (PLN-14). Playwright lets the assistant see,
test and check the accessibility of the interface.

**Why.** Users judge an interface by seeing and clicking it, not by reading about it. Choosing between concrete
directions early is cheaper than reworking a finished interface. A user who already has a look in mind wants that
look, not a choice; building it with the package's means keeps the program maintainable, and naming every place where
a rule wins keeps the result honest.

**Rejected alternatives.** "Describe the design in words and build it": the user sees it for the first time when
changing it is expensive. "One prototype only, without a model": the user has nothing to compare it with. "Keep the
sample design": every program would look the same. "Copy a model with its own CSS, framework or icons": a second
styling system beside the package (STK-05). "Silently bend a rule to match the model": contrast or the CSP would be
lost without the user knowing.

**Applies when.** Every new program, and conversions whose interface is rebuilt.

---

## PLN-17 Converting or extending an existing program

**Rule.** When the user brings an existing program or repository (`start_kind`, PLN-02), the agent loads
`aquarium-conversion` and follows it (CNV-01 to CNV-11). First, it evaluates whether the program is suitable as a Python
Docker application (CNV-11); if not, it says so openly. If it is suitable, every fixed Aquarium rule applies without
shortcuts or half implementations: everything Aquarium already provides is used and adapted until it fits (STK-01,
STK-05), only genuinely new functions are added as Aquarium modules (ARC-02–ARC-05, STK-06), and the rebuild spans from
light adaptation to full reimplementation (including foreign-language rebuilds or reverse engineering) so that function
and look match the original as closely as possible without breaking any rule (CNV-03, CNV-05, CNV-11). The agent offers
two ways (Aquarium into the existing repository with `scripts/convert`, or the program into the template) with a
recommendation by the source material; the user decides. Inventory (including origin tool and AI-prototype pitfalls),
deviation report, characterization tests and a migration path for user data come before any change. **Extending** an
existing program always starts with this conversion; the extension follows in its own milestone. A program that already
follows the current Aquarium standard goes straight to the extension; one built on an older Aquarium version is first
brought up to date (REL-12). Planning follows the same phases and mandatory items as a new project, plus
`conversion_path` and `migration` (PLN-05).

**Why.** Rebuilding a working program without first pinning down its behavior and look loses features and details
nobody remembered to mention, and its users' data needs a safe way across. Extending a program that does not follow
the rules would build new code on two sets of rules.

**Rejected alternatives.** "Start over from the template and port features": undocumented behavior gets lost, and
user data has no migration path. "Keep the existing program as it is and add Aquarium around it": the project would
follow two sets of rules. "Extend first, convert later": the extension would be built twice.

**Applies when.** The user brings an existing program.

---

## PLN-18 Extension cycles: the program keeps growing, always by the rules

**Rule.** After the program is done, the user can keep developing it with the agent, as far as they like, always by
the rules. Every extension is an extension cycle with the same flow:

1. Check for a newer template version (REL-13).
2. Take in the wish and confirm a summary (PLN-03).
3. Ask only what is new (PLN-05).
4. A plan addendum with new milestones and acceptance criteria (PLN-10), reviewed in a fresh context (PLN-21).
5. Approval.
6. Build.
7. Closing milestone (FIN-01).
8. Done, then the feedback question (REV-05).

Building blocks removed in the setup step are restored from the same template version if needed (BLK-05). The setup
step does not run again. Scope options that built only part of the program (PLN-19) continue here: the rest of a
minimal version, further modules, the way from a trial version to a real one.

**Why.** Programs grow. Using the same flow for every extension keeps the quality of the first release and keeps the
plan, the tests and the documentation complete.

**Rejected alternatives.** "Small changes without a plan": small changes add up, and the plan, the functional
specification and the documentation drift away from the code.

**Applies when.** Any change requested after the program was reported as done.

---

## PLN-19 Scope: six options; the scope changes, the quality never

**Rule.** `scope` is a mandatory item of its own (PLN-05) and a preference (PRI-09): the assistant presents all
options as equals, each with a short explanation and its consequences, in this neutral order by size, and marks none.
The options exclude each other. "Pre-release" exists only for a project that publishes (`permissions`, REL-07); when
that is not answered yet, the agent asks it first.

Every milestone gets its version (REL-08): from `0.0.0` after the setup step through 0.x versions; the closing
milestone sets the version below.

| Option | What is built | Version of the closing milestone | Afterward |
| --- | --- | --- | --- |
| Trial: walking skeleton | one narrow path from input to output, to answer "does the idea work?"; test data only; no release and no published image; no migration path needed | the next 0.x | continue in extension cycles, or discard |
| Trial: playground | two or three variants of a function, a module or a look, to answer "which way is better?" (PLN-20); the result is the decision plus the chosen variant rebuilt properly in the program's code; test data only; no release and no published image | the next 0.x | continue in extension cycles, or discard |
| Minimal version | across the whole program, only what everyday use needs; real data | `1.0.0` | the rest in extension cycles |
| Single modules | selected business modules, complete and self-contained; real data | `1.0.0` | further modules in extension cycles |
| Pre-release (only when publishing) | every function, published as a pre-release, never as `latest` (REL-08); commands and settings may still change until `1.0.0`, data is always migrated | `1.0.0-alpha.1`, `1.0.0-beta.1` or `1.0.0-rc.1`, by the stage the user chooses | after its closing milestone the pre-release is published; then a fixed milestone "trial and feedback", a second closing milestone, and `1.0.0`; at every further milestone the user chooses again: the next pre-release, a later stage, or the release (REL-08) |
| Full version | every function | `1.0.0` | extension cycles as needed |

**Single modules.** The module cut is still planned for the whole program (ARC-03); the other modules are marked
"planned, not built yet" in the plan and in `docs/architecture.md`. No code imports a module that is not built. Modules
a selected module depends on are part of the selection. Which modules can be self-contained is an expert question;
which ones the user wants is a preference.

**The quality never changes.** Every option runs the setup step, the gates, test first, the documentation, the
resumable state after every step (GIT-12) and the closing milestone. A trial version is smaller, not sloppier.

**The stage of a pre-release** is a preference of its own, asked right after the scope: alpha (early, functions may
still change), beta (all functions there, being tried) or rc (release candidate, only fixes until the release); all
three as equals.

The scope is recorded in the plan (PLN-10) and in `AGENTS.md` "Project decisions". The setup step writes `0.0.0` into
`pyproject.toml`; the versions follow REL-08, and whether one is published is chosen with the user only in a project
that publishes.

**Why.** Users come with different aims: to find out whether an idea carries, to compare ways, to get a usable
program quickly, or to get the complete program. Only the user knows their time, goals and appetite for risk, so the
choice is theirs, presented without steering. A stated scope sets the version of the closing milestone, what may be published and what "done"
means before the build starts.

**Rejected alternatives.** "Minimal version first as the default": a default steers a decision that depends on the
user's situation. "Lower the quality for trial versions": a trial that continues would carry its shortcuts into the
program (PLN-14). "Decide the scope during the build": the module cut, the version and the closing milestone depend
on it.

**Applies when.** Planning of every new project; an extension cycle asks it again only if the user changes the scope.

---

## PLN-20 Playground: compare variants, decide, rebuild, delete

**Rule.** The playground compares two or three variants of a function, a module or a look before a decision. It is
available in every scope option and phase, is created only when needed, is deleted afterward, and may be used as
often as needed.

- **Trigger:** the user's wish, or the agent's offer when a W6 decision (AUT-02) is unclear. Whether the agent may use
  it on its own is a point of the working agreement (AUT-04); before plan approval it needs the user's consent in each
  case. The design phase (PLN-16) and technical experiments (PLN-14) use the playground.
- **Place:** `playground/<topic>/` in Git, with a `README.md` in the working language: question, criteria, variants,
  result. The playground is excluded from the image (`.dockerignore`), from every gate except gitleaks (QUA-14), from
  the building blocks and their test (BLK-03) and from `scripts/prune`. Playground code may import the program's code,
  never the other way round (structural test, QUA-13).
- **Git:** after plan approval the topic's commits go where the milestone's work goes (GIT-02); they use the type
  `chore(playground)` with `Refs:` naming the step or decision, and they stay out of the changelog (GIT-08). Before
  plan approval nothing is committed yet (SET-12): the topic stays uncommitted, and its result goes into the records
  that the setup step commits (SET-12).
- **Flow:**
  1. Question and criteria first.
  2. Variants as throwaway code, with test data only.
  3. Comparison: measure what is measurable (QUA-08); show interfaces side by side.
  4. Decision by PRI-09: measurable criteria make it an expert question with a recommendation; look and feel make it
     a preference with equal options.
  5. The result goes into `records/decisions.md` (designs: `records/design/`) or an ADR, so that it survives the
     deletion.
  6. The chosen variant is rebuilt properly in the program's code, test first (QUA-10). Playground code is never moved
     into the program.
  7. The topic folder is deleted in its own commit; the experiment stays in the Git history.
- **Gates in the playground:** only gitleaks, which finds secrets in clear text.
- **Simulation first:** fakes, test data, dummy keys, simulated services. Real keys only when unavoidable, only in
  `.secrets/` and handled like every secret of the agent (SEC-06), never in Git.
- **Installing:** as PRI-15 requires (consent and the ladder), and in addition a license check first; then a trial
  installation outside the lock files is allowed, into a folder of the topic that Git ignores (for example `.venv/`),
  removed with the topic. What goes into the program goes in fully: pinned in the lock file or `targets.toml` with its
  checksums (REL-02).
- The closing milestone checks that `playground/` is empty or missing (FIN-06).

**Why.** Some decisions can only be made by seeing or measuring the alternatives. One excluded place lets experiments
be quick without lowering the quality of the program; rebuilding the winner properly keeps the shortcuts out; deleting
the topic keeps the repository clean, while the history keeps the experiment.

**Rejected alternatives.** "Prototype in the program's code and clean up later": prototypes become the product
(PLN-14). "Experiments outside the repository": they get lost, and other agents and sessions cannot see them. "Keep
the playground": dead code is misread as part of the program. "Full gates in the playground": they would slow down
exactly the throwaway work the playground exists for; the rebuilt variant passes them.

**Applies when.** Whenever variants need comparing: design directions, technical experiments, unclear W6 decisions,
and the scope option "Trial: playground".

---

## PLN-21 Independent plan review before approval

**Rule.** Before the user is asked to approve a plan, the plan is reviewed in a fresh context, by the method of REV-02:
a subagent with its own context; otherwise a new session with the prompt `review-plan.md` from
`.agents/skills/aquarium-main/assets/templates/`; otherwise a structured self-review, marked "not independent". The
reviewer reads only the documents, never the conversation: `records/requirements.md`, `records/plan.md`, the entries
in `docs/functional-spec.md`, `records/decisions.md` and `AGENTS.md`. It checks:

1. **Coverage:** every requirement has a function; every function has its module, the mechanism it builds on, its
   step, its acceptance criteria and its entry in the functional specification; the plan contains nothing the
   requirements do not carry (PLN-09, PLN-13).
2. **Testability:** every acceptance criterion can be decided by a test; the functions the user sees have their error
   cases and their empty state; every edge case is decided or marked as an assumption (PLN-11).
3. **Consistency:** the documents agree with each other and with the fixed rules: scope and its version, module cut,
   building blocks, retention, tools beyond the package with their ADRs, the mandatory items table (PLN-05, PLN-10,
   PLN-19, BLK-04, STK-06).
4. **Completeness:** no applicable mandatory item is open (PLN-06).

Every finding names its place and is either blocking (a gap or contradiction that would build the wrong program) or a
note. The agent fixes every blocking finding; where it disagrees, it shows the finding and its reason to the user, who
decides. The result goes into `records/reviews/`. The approval is then asked on the plan as the review left it, with a
short list of what the review changed. A plan addendum of an extension cycle and every change to an approved plan are
reviewed the same way, limited to what changed and what it reaches (PLN-18). The review runs in every mode.

**Why.** The agent that wrote a plan fills its gaps from the conversation without noticing. A reviewer who knows only
the documents reads them as every later session and every other agent will. A gap in the plan is the most expensive
defect: it is built, tested and documented before anyone sees it.

**Rejected alternatives.** "The user's approval is the review": the user checks whether it is their program, not
whether every requirement reaches a testable criterion. "Review at the first milestone": by then the wrong thing is
half built. "A self-check is enough": it keeps the author's blind spots; it remains only as the last fallback of
REV-02, marked as such.

**Applies when.** Before every plan approval, including plan addenda and approved changes.

