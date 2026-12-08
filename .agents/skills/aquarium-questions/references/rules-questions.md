# Questions (PLN)

How the agent asks the user: the question technique for every round of questions. Which kind a question is (expert question, preference, fact) is PRI-09 in `aquarium-main`. Load this file before every question to the user, in every phase.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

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
- **Form of every question,** by its kind (PRI-09): topic; one sentence on the trade-off or risk; then
  - **expert question:** numbered options with the recommendation first and its short reason;
  - **preference:** numbered options as equals, each with a short explanation and its consequences, in a neutral order
    (for example by size or alphabetically), none marked;
  - **fact:** how to find the answer (where to look, which command), with options only where the answers are known
    (for example the deployment targets);
  - the user's own answer is always possible.
- **Answer path.** If the tool has a native question tool (multiple choice), use it; mark an option as recommended only
  in an expert question. Otherwise options carry a number and a letter, and the answer reads, for example, `1a 2b 3c`.
  Every question offers the user's own input as an option.
- **Split, never cut.** When the question tool shows fewer questions per dialog or fewer options per question than a
  round needs (some show four of each), the questions go into several dialogs in their order; a multiple-choice
  question with too many options becomes groups of related options, each with "none of these"; a single-choice
  question that does not fit is asked as numbered text. No option is left out or hidden.
- **Language.** Questions and help texts in the working language, understandable without expert knowledge. The skill
  contains no fixed text blocks.

**Why.** Every question costs the user attention. Few, well-prepared questions get better answers than many open ones:
a clear recommendation where a better answer exists, a fair comparison where only the user's taste can decide.

**Rejected alternatives.** Markdown checkboxes as click targets (not clickable in chat interfaces); a counter
"question X of Y" (Y changes with every branch); fixed text blocks in one language (the user may speak another);
shortening a list of options to what the dialog shows (a hidden ranking, PRI-09, and the user's system may be missing).

**Applies when.** Every round of questions, in any phase.
