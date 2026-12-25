---
name: aquarium-questions
description: "How to ask the user in an Aquarium project: what to look up instead of asking, the kind of every question, the decision tree asked in short rounds, the review depth from light to deep, and what to do when the user cannot answer. Use when: asking the user anything in any phase, a round of targeted questions, the user wants a plan or a single choice put to the test (\"question this hard\", \"find the weak spots\", \"what am I missing\"), the user cannot answer a question alone or did not understand one. Not for: deciding expert questions alone (logged by aquarium-workflow) or writing the plan (aquarium-planning)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-questions

How the agent asks the user: what it looks up instead of asking, which kind a question is, in which order the
questions come and how each one is put. The same technique serves the start round, the targeted questions of
planning, every decision during the build and every time the user wants a plan put to the test.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The kinds of question are PRI-09 in `aquarium-main`; the mandatory items and their
answer types are PLN-05 in `aquarium-planning`.

## 1. Before you ask

1. **Look first.** Read what the user said and brought (`inbox/`), the records, `AGENTS.md`, the code and the
   configuration. Check `git status`: uncommitted changes you did not make are something to tell the user, not to
   touch. What these sources answer is not asked (PLN-07).
2. **Facts: whose are they?** A fact inside the project or the dev container is yours to find: search, read, run a
   read-only command; if your tool can hand a search to a sub-agent, use it and ask the rest of the round meanwhile. A
   fact on the user's side (their NAS, devices, accounts, data) is asked, with help to find it (PRI-09).
3. **Never twice.** `records/decisions.md` and the mandatory items table in `records/plan.md` hold what is decided; a
   decided question stays decided.
4. **Name the kind** with the test of PRI-09: expert question, preference or fact. Split a mixed question into its
   parts. What a rule decides is no question at all: where the program keeps its own data, for example, is always its
   internal databases, neither asked nor announced (DAT-15). Items of the answer type "explicit only" are never inferred from material, however obvious (PLN-05).
5. **Is it due?** A question is due when everything it depends on is settled (§2). Otherwise it waits.

## 2. The decision tree

Decisions hang on each other: the kind of start decides whether a conversion follows, `external_access` decides
`mcp_schedule_changes`, `network_access` decides how much the reverse proxy question weighs. Keep the open decisions
as a tree and ask it from the root outwards:

1. **Due questions** are the open decisions whose prerequisites are settled.
2. **A round** takes up to three due questions (PLN-07), those that settle the most other decisions first. A question
   whose answer may change the shape of the tree is asked alone. The start round is the one exception (PLN-02);
   targeted rounds start only after the transition question (PLN-04).
3. **After the answers:** record each decision at once in `records/decisions.md` (during planning also in the
   mandatory items table); an answer that implies further decisions adds them to the tree; check every earlier
   assumption the answer touched.
4. **Done** when every decision of the tree is recorded and none of them is a guess. Show the result as a summary
   (PLN-09) and build on it only after the user has agreed; during planning the completion gate decides (PLN-06).

How to draw the tree and keep it current: [guide-questions.md](references/guide-questions.md) §2.

## 3. The form of a round

During planning the round starts with `Open: N of M mandatory items`. Then each question: its topic, one sentence on
the trade-off or risk, and the options by kind (PLN-07):

```text
Open: 9 of 24 mandatory items

1. Where your invoices live: it decides the volume mounts and what the backup covers.
   a) A folder on the NAS share (recommended: the NAS already backs it up)
   b) A local volume of the container
   c) Your own answer

2. Interface languages: English is always there.
   a) English only: no texts to translate
   b) English and German: German is ready, every text twice, checked by a test
   c) English and another language you name: the texts are translated in a step of the plan
   d) Your own answer
```

- **Expert question:** the recommendation first, with its reason; worded so that the letter `a` accepts it. Where
  several expert questions have a clear recommendation, the user may accept them all at once ("everything as
  recommended"); you never decide them silently during planning.
- **Preference:** options as equals in a neutral order, each with its consequence; none marked (question 2 above).
- **Fact:** how to find the answer (where to look, which command); options only where the answers are known. Names,
  IDs, addresses and paths are taken exactly as the user gives them, never guessed or completed.
- **Answer path:** the tool's own question tool when it has one (a recommended mark only on expert questions);
  otherwise numbers and letters, answered like `1a 2b`. The user's own answer is always an option. When the dialog
  holds fewer questions or options than the round needs, split it, never cut it: more dialogs in order, groups of
  related options each with "none of these", numbered text for a single choice that does not fit (PLN-07).
- **Language:** the working language, understandable without expert knowledge; technical names in code format. A
  technical term (MCP, webhook, reverse proxy, signature of a backup) is never the question itself: one sentence first
  says what it does in the user's own program ("another program, such as n8n, fetches your monthly totals"), and the
  term follows in brackets.

## 4. While the user answers

- **Silence is no answer.** An unanswered question stays open; "ok" to something else accepts nothing.
  "Everything as recommended" accepts the expert questions only (PRI-09).
- **Pause, defer, change course:** the user may; the decision stays open in the plan, and the completion gate holds
  (PLN-06).
- **Conflict** with an earlier answer, a fixed rule or the code: name it at once and visibly, with both sides and
  where each stands; ask which holds. A wish against a fixed rule goes through the solution ladder (PRI-04).
- **Not understood:** put the question again, shorter, with one sentence of context first (guide §5).
- **Cannot answer:** a fact nobody can find becomes an expert question about what to do meanwhile (PRI-09); a fact
  another person holds goes into a questionnaire for that person (guide §6).
- **Torn between preferences:** offer a comparison with the user's own criteria and weights; the choice stays theirs
  (guide §7). An open project question with many options gets a brainstorm: all options with pros and cons first,
  the recommendation separately and only for an expert question (PLN-12).
- **Before acting on the answers:** when they change files, show the list of what will be added, changed and removed,
  and wait for the confirmation.

## 5. How critically to question: the review depth

The review depth (PLN-08) decides how hard the user's project wishes are questioned; fixed rules are never questioned
and mandatory items stay mandatory on every level.

The levels are PLN-08's: 1 Light asks only the missing mandatory items, 2 Standard (the default, without asking)
questions unneeded features, dependencies and complexity, 3 Deep looks for edge cases and the reason behind every wish.

Mention levels 1 and 3 once. When the user wants something put to the test, the whole plan or one choice, apply
level 3 to that part, in any phase, with the techniques of guide §4. What comes out are decisions, open points and
suggestions; a new wish goes through planning as an extension cycle (PLN-18) before anything is built.

## 6. Questions during the build

The autonomy mode decides which new questions reach the user (AUT-01). Guided asks facts, preferences, forks of
content or structure ("this way or that?", "from this source or that one?") and the important decisions (W1–W7,
AUT-02), and decides everything technical itself and logs it (AUT-03): which package, a fix, custom code. Expert asks
the technical questions as well, bundled and each with a clear recommendation from the skills. Autonomous asks nothing,
takes the safe or easiest-to-change option, marks it provisional and asks the collected questions in the closing
milestone (AUT-10). When the user chooses the mode, the agent explains each one with the user's own part, the duration
and how often it stops and asks (AUT-01). Planned stops for usage limits are a separate question, asked in every mode
(AUT-04): they stop the work, they ask nothing. The form of every question is §3.

## 7. Rules of this area

| Rule | In one sentence | File |
| --- | --- | --- |
| PLN-07 | Evaluate first; only the next level; at most three questions per round; progress above every round; form by kind; native question tool or `1a 2b`, split, never cut; working language | [rules-questions.md](references/rules-questions.md) |

Rules this skill applies from other skills: PRI-09 (kind of question) in `aquarium-main`; PLN-02 (start round),
PLN-04 (transition question), PLN-05 (mandatory items, answer types), PLN-06 (completion gate), PLN-08 (review depth),
PLN-09 (requirements summary), PLN-12 (brainstorming) in `aquarium-planning`; AUT-01, AUT-02, AUT-03, AUT-10 in
`aquarium-workflow`.

## 8. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a long list of questions at once | up to three due questions, those that settle most first |
| "I'd suggest …" on every question | a recommendation only on expert questions; preferences as equals |
| "Shall I use X?" for a matter of taste | the options side by side, none marked |
| asking what the code, the records or `inbox/` already say | look it up; ask only what is left |
| a plausible guess for a fact, a name or an ID | ask, with help to find it; meanwhile an expert question |
| a fixed questionnaire at the start | only what is missing, when it is due |
| questioning a fixed rule or offering another tool for a package purpose | fixed rules are not up for questions (PLN-08, PLN-12, STK-05) |
| "Table, JSON file or a list in the code?" for something the program keeps | no question: the internal databases (DAT-15); an exception is never offered |
| taking "sounds good" as approval of the whole plan | each open item counts only when it is answered |
| a decision kept in the conversation | written to `records/decisions.md` at once |

## 9. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-questions.md](references/rules-questions.md) | before every round of questions: the binding technique (PLN-07) |
| [references/guide-questions.md](references/guide-questions.md) | drawing the decision tree, wording hard questions, questioning in depth, putting a question again, questionnaires, helping with a preference |
