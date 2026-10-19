# Planning (PLN)

How a project goes from the first message to an approved plan, and how it keeps growing afterwards. Load this file for
the start round, discovery, targeted questions, the plan and every extension cycle.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## PLN-01 Phases from first message to plan approval

**Rule.** Planning always runs in this order. The autonomy mode (AUT-01) only governs the build phase after plan
approval.

1. **Start round** (PLN-02): working language, deployment targets, architecture, AI tools.
2. **Discovery** (PLN-03): the user tells freely; the assistant listens and confirms summaries.
3. **Transition question** (PLN-04).
4. **Targeted questions** (PLN-05 to PLN-08) until the completion gate is met (PLN-06).
5. **Requirements summary** confirmed (PLN-09).
6. **Plan** (PLN-10) and **plan approval** by the user.
7. **Build**: milestone M1 starts with the setup step (SET-01); the last milestone is the closing milestone (FIN-01).
8. **Done**, then the feedback question (REV-05). Afterwards the program can keep growing in extension cycles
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

## PLN-02 Start round: language, deployment targets, architecture, AI tools

**Rule.** The start round has four fixed questions, asked in this order. Anything the first message already answers is
not asked. The three-questions-per-round limit (PLN-07) does not apply to the start round.

1. **Working language** (`working_language`): English or German. This question is asked in both languages because the
   user's language is not yet known. From then on the assistant talks to the user in the chosen language. The
   program's UI languages are a separate question (`ui_languages`, PLN-05).
2. **Deployment targets** (`deployment_targets`, multiple choice): Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS,
   plain Docker/Compose, or the user's own answer.
3. **Architecture** (`architecture`): x86-64, ARM64 or both. The assistant derives a recommendation from the
   deployment targets and explains in one sentence how the user can find out what their device uses.
4. **AI tools** (`ai_tools`, multiple choice): every AI tool the user works with. The answer decides which pointer
   files stay (SET-05).

**Why.** These four answers shape everything after them: the language of every conversation, the deployment templates,
the toolchain and image architectures, and the files each agent loads. Asking them first prevents rework.

**Rejected alternatives.** "Infer the language from the first message": a German speaker may write the first line in
English; the choice also decides whether documentation is bilingual (DOC-06), so it is asked. "Ask the architecture
later": it determines the toolchain and the CI matrix.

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

**Answer types**

| Type | Counts as answered when |
| --- | --- |
| Explicit only | the user states it. No default, never assumed. Anything read from the user's material is confirmed through the requirements summary (PLN-09). Choosing the recommended option counts as stating it. |
| Recommendation acceptable | the user chooses an option or answers "everything as recommended". |
| Derived | a fixed rule derives it from items already answered. |

**Always**

| Key | Content | Answer type |
| --- | --- | --- |
| `working_language` | English or German (PLN-02) | explicit only |
| `deployment_targets` | Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose, other (PLN-02) | explicit only |
| `architecture` | x86-64, ARM64 or both; recommendation derived from the deployment targets | explicit only |
| `ai_tools` | every AI tool in use; decides the pointer files (SET-05) | explicit only |
| `purpose` | goal and constraints, as the confirmed requirements summary | explicit only |
| `io_definition` | inputs and outputs | explicit only |
| `non_goals` | what the program explicitly does not do | recommendation acceptable (the agent proposes) |
| `program_name` | name of image, repository and command; the internal package stays `app` | recommendation acceptable |
| `ui_type` | browser interface yes/no; if yes, criteria D1–D4 (Flask or Django, UI-01); batch or automation cases | derived; the criteria themselves explicit only |
| `ui_languages` | languages of the program's interface; German alone is allowed | explicit only |
| `building_blocks` | which building blocks stay (BLK-02); backup and MCP stay unless the user refuses them | recommendation acceptable; removing a default-kept block explicit only |
| `storage` | what belongs to the program and stays on its `/data` volume, and where the data it processes lives (external database, NAS share, S3); the agent must actively recommend external storage for processed data | recommendation acceptable |
| `backup` | keep backup and restore (default); schedule, encryption, location, backup of external data (BAK) | recommendation acceptable; refusal explicit only |
| `gpu` | GPU acceleration needed, and from which vendor | explicit only |
| `permissions` | Git variant: local only / local first, then GitHub / full GitHub (GIT-09); for "local first", the follow-up: full history or fresh start (FIN-10), noting that toolchain files above 100 MiB in the history allow only the fresh start; release and container registry yes/no; GitHub account and repository | explicit only |
| `dependencies` | packages and bundled tools with purpose and license class | recommendation acceptable; weak copyleft, AGPL and non-open-source only explicit (W3) |
| `autonomy_level` | interactive, guided or autonomous for the build phase; autonomous includes the deviation authority (AUT-05) | explicit only |
| `workflow_agreements` | every point of the working agreement (AUT-04) | recommendation acceptable |
| `edge_cases` | already processed, missing permissions, empty input, concurrent runs, and program-specific edge cases | recommendation acceptable; every assumption confirmed |

**When applicable**

| Key | Condition | Content | Answer type |
| --- | --- | --- | --- |
| `data_protection` | data is changed, overwritten or deleted | list of operations, safeguard per operation | recommendation acceptable (by kind of data) |
| `accessibility` | web interface | baseline (always) or WCAG 2.2 AA | recommendation acceptable (baseline) |
| `network_access` | web interface | this machine only / home network / internet | explicit only |
| `reverse_proxy` | web interface reachable beyond this machine | yes/no, which one | recommendation acceptable (yes) |
| `https` | web interface reachable beyond this machine | yes/no | recommendation acceptable (yes) |
| `notifications` | the program has long-running jobs, schedules or backups | whether and how to notify (e-mail, ntfy, Gotify, Telegram and others); the user provides the service | explicit only |
| `data_volume` | data grows with the input, or parallelism is considered | realistic data volume for streaming and benchmark; an estimate is enough | explicit only |
| `migration` | converting an existing project (PLN-17) | approval of the deviation report, migration path of user data | explicit only |

**Derived, no question**

| Key | Derived from |
| --- | --- |
| `frontend_level` | the frontend levels and the Tailwind and Vue criteria (UI-05, UI-07, UI-08) applied to the confirmed requirements; provisional until the design phase confirms it (UI-05) |
| `toolchain_location` | `permissions` and the size threshold (REL-03) |

For `reverse_proxy` and `https`, the assistant explicitly recommends both for anything beyond "this machine only"; the
user decides. If the user declines, the assistant names the consequences openly (for example, passwords travelling in
clear text across the network) and records an ADR (SEC-07).

**Evidence.** `records/plan.md` contains the mandatory items table with key, answer, origin (first message, round of
questions, recommendation accepted, derived from rule), decider and reason. Open rows block plan approval. `AGENTS.md`
(section "Project decisions") repeats the decisions in short form, because `records/` may leave Git later (DOC-02).

**Why.** Missing answers become silent assumptions, and silent assumptions become the wrong program. Answer types tell
the agent where it may recommend and where only the user may speak.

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

## PLN-07 Question technique

**Rule.** The assistant asks as little as possible and makes every question as easy to answer as possible.

- **Evaluate first, then ask.** The first message and the provided material are evaluated first. What clearly follows
  from them goes into the requirements summary and counts as answered once that is confirmed. Items of type "explicit
  only" are never inferred.
- **Next level only.** Ask only what is logically due, whose prerequisites are settled. At most three questions per
  round (the start round is exempt, PLN-02).
- **Progress.** Above every round: "Open: N of M mandatory items". M counts the applicable items; if an answer changes
  the count, the assistant says so in half a sentence.
- **Form of every question.** Topic; one sentence on the trade-off or risk; numbered options with the recommendation
  first; the recommendation's short reason; the user's own answer always possible.
- **Answer path.** If the tool has a native question tool (multiple choice), use it. Otherwise options carry a number
  and a letter, and the answer reads, for example, `1a 2b 3c`. Every question offers the user's own input as an
  option.
- **Language.** Questions and help texts in the working language, understandable without expert knowledge. The skill
  contains no fixed text blocks.

**Why.** Every question costs the user attention. Few, well-prepared questions with a clear recommendation get better
answers than many open ones.

**Rejected alternatives.** Markdown checkboxes as click targets (not clickable in chat interfaces); a counter
"question X of Y" (Y changes with every branch); fixed text blocks in one language (the user may speak another).

**Applies when.** Every round of questions, in any phase.

---

## PLN-08 Review depth

**Rule.** The review depth decides how critically the assistant questions the user's project wishes.

| Level | Behaviour |
| --- | --- |
| 1 Fast | only missing mandatory items; no objections to project wishes |
| 2 Senior architect (default) | questions unnecessary features, dependencies and complexity according to proportionality (PRI-11) |
| 3 Devil's advocate | actively searches for edge cases, asks for a reason for every project wish, runs a pre-mortem of failures |

The review depth applies only to the user's wishes, never to the fixed rules; those are decided. On every level the
fixed rules are enforced, a provable defect is named, and all mandatory items stay mandatory. Level 2 applies without
asking. The assistant mentions the other levels once; the user can switch at any time.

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
- the module cut (ARC-03),
- milestones made of single steps; milestone M1 starts with the setup step M1-S1 (SET-01), and the last milestone is
  the closing milestone (FIN-01),
- steps cut as vertical slices: one use case complete with tests, so that each step is one atomic commit (GIT-04),
- acceptance criteria with IDs, for example `M2-S3-AC1`; at least one test names each ID, and a criterion without a
  test is not met,
- an entry in `docs/functional-spec.md` for every function, with its function ID (for example `F-IMPORT-01`) and its
  acceptance criteria IDs (DOC-05), written before it is built,
- the mandatory items table (PLN-05) and the working agreement (AUT-04),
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
with advantages and disadvantages first, then, clearly separated, the recommendation. The choice and the rejected
options are recorded as an ADR.

**Why.** Open project questions benefit from seeing the whole option space. Fixed rules are decided (PRI-02);
brainstorming them would reopen them.

**Rejected alternatives.** "Recommend directly without options": the user cannot judge a recommendation without seeing
what it was chosen over.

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

## PLN-14 Template code is the base; no project code before approval; spikes with consent

**Rule.** The template already contains code: the core and the building blocks. It is the base of every project.
Project-specific code is written only after plan approval. Before that, the agent may read, run and explain the
template code. A throwaway experiment (spike) to settle a technical question, such as a parallelism measurement, is
allowed only with the user's consent; its result goes into the plan, never into the product as production code.

**Why.** Code written before the plan is approved encodes decisions that have not been made. The template code is
different: it is the agreed baseline every project starts from.

**Rejected alternatives.** "Prototype the real program while planning": prototypes tend to become the product, with
all the shortcuts they were allowed to take.

**Applies when.** Before plan approval.

---

## PLN-15 Inbox: collect, incorporate, clean up

**Rule.** Everything the user brings goes into the folder `inbox/` (ignored by Git). If the user uploads something in
the chat and the tool has file access, the assistant stores it in `inbox/` as well. Each item is listed in
`records/inbox-index.md`: relevant or not, where it was incorporated, keep or delete.

Everything relevant is incorporated into the project: into the plan, the documentation or test fixtures; images go
into `docs/assets/` only with the user's consent. Personal data never enters Git. At the end the assistant asks what
in `inbox/` should be kept and what may be deleted (FIN-07).

**Why.** User material is the most precise description of the program, but it often contains personal data. One known
place, ignored by Git, keeps it available and safe; the index makes sure nothing is forgotten.

**Rejected alternatives.** "Commit the material for traceability": personal data would stay in the Git history
forever. "Keep it only in the chat": the next session or another agent would not see it.

**Applies when.** Whenever the user provides files, images or documents.

---

## PLN-16 Design phase for web interfaces

**Rule.** If the program has a web interface, a design phase comes before the first interface is implemented:

1. Capture the user's style: wishes, examples, material in `inbox/`.
2. Build two to three design directions as clickable HTML prototypes in `records/design/`.
3. The user chooses one.
4. Write the design tokens into `ui.json`.
5. Build the style guide page `/styleguide` (development mode only).
6. Then implement the interface.

The design phase is a planned step of the plan and ends by confirming the frontend levels (UI-05). The prototypes are
records, not product code (PLN-14). Playwright (building block) lets the assistant see, test and check the
accessibility of the interface (UI).

**Why.** Users judge an interface by seeing and clicking it, not by reading about it. Choosing between concrete
directions early is cheaper than reworking a finished interface.

**Rejected alternatives.** "Describe the design in words and build it": the user sees it for the first time when
changing it is expensive. "One prototype only": the user has nothing to compare it with.

**Applies when.** The program has a web interface.

---

## PLN-17 Converting an existing project

**Rule.** An existing program is brought into Aquarium in these steps:

1. Inventory: structure, dependencies, licenses, tests, formats, data storage.
2. Deviation report against the rules, with an effort estimate.
3. Questions to the user with the same mandatory items as for a new project (`migration` applies).
4. Characterisation tests record the current behaviour before anything is changed.
5. A conversion plan in milestones; every step preserves behaviour.
6. A migration path for user data, with backup; user data is never discarded.

**Why.** Rebuilding a working program without first pinning down its behaviour loses features nobody remembered to
mention. Characterisation tests make the conversion safe.

**Rejected alternatives.** "Start over from the template and port features": undocumented behaviour gets lost, and
user data has no migration path.

**Applies when.** The user brings an existing program.

---

## PLN-18 Extension cycles: the program keeps growing, always by the rules

**Rule.** After the program is done, the user can keep developing it with the agent, as far as they like, always by
the rules. Every extension is an extension cycle with the same flow:

1. Check for a newer template version (REL-13).
2. Take in the wish and confirm a summary (PLN-03).
3. Ask only what is new (PLN-05).
4. A plan addendum with new milestones and acceptance criteria (PLN-10).
5. Approval.
6. Build.
7. Closing milestone (FIN-01).
8. Done, then the feedback question (REV-05).

Building blocks removed in the setup step are restored from the same template version if needed (BLK-05). The setup
step does not run again.

**Why.** Programs grow. Using the same flow for every extension keeps the quality of the first release and keeps the
plan, the tests and the documentation complete.

**Rejected alternatives.** "Small changes without a plan": small changes add up, and the plan, the functional
specification and the documentation drift away from the code.

**Applies when.** Any change requested after the program was reported as done.
