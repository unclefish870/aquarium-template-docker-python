# Rules, skills and documents of Aquarium

How the rule set, the skills and the documents of Aquarium change. They are the product: a rule tells the users' agents
what to do, so every sentence is checked like code.

## A rule changes

A decision about a rule → the rule text in the skill of its area (every rule lives in exactly one skill), its
`SKILL.md`, `AGENTS.md` and the templates where they name it → the generated files (below) → the checks green → an
independent review → a standards release ([release.md](release.md)).

- A rule keeps the rule form (PRI-10): **Rule**, **Why**, **Rejected alternatives**, **Applies when**. A new rule
  takes the next number of its prefix and enters `scripts/maintain/rule_outline.toml`; an ID is never given to
  another rule.
- Before writing a rule for the users, ask: does someone who only builds locally need this? The way Aquarium itself is
  developed is never a rule for them ([MAINTAINING.md](../MAINTAINING.md#two-kinds-of-work)).
- Read a new rule text against the earlier rules and the structural tests that check words (old names of volumes and
  gateways, American English) before the tests run.

## After every change to a skill

In this order; the index first, since it is one of the files the checksums cover:

```bash
scripts/dev python scripts/maintain/rule_index.py
scripts/dev python scripts/maintain/rule_checksums.py
scripts/dev python scripts/maintain/rule_form.py
scripts/dev python scripts/maintain/pointer_skills.py      # after a change to a skill's head
scripts/dev python scripts/maintain/path_hints.py          # after a change to path_hints.toml
scripts/dev python scripts/chat_package.py
```

Each of them but `rule_form.py`, which only checks, has `--check`, which changes nothing
([scripts/maintain/README.md](../scripts/maintain/README.md)).

## What a skill or a document says

- **Everything is checked against the code**, or against `--help` of the installed tool: names of tokens and
  settings, places in `config/build/blocks.toml`, limits. An example from elsewhere almost never fits word for word.
  An instruction that only agents follow later is checked by no test: read places against the sizes of the containers
  (`/tmp` is 128 MiB in memory) and times against the limits of the processes (a web request 10 seconds, `outgoing`
  30 seconds), in skills already accepted too.
- **The template and its skills are the agents' only truth.** No rule obliges an agent to read a maker's online
  documentation; a skill holds what it needs, in its own words. No skill says where its knowledge comes from, and none
  speaks of "our" code.
- **A new sentence in a document is proven against the code** before it is handed in: commands, settings, outputs.
  Output for a document is recorded at a terminal (`docker run -t`), or standard output and standard error are read
  apart; both in one stream swap their order. An output is never smoothed or shortened without saying so.
- **Numbers** in the README and the documents are measured or come from a rule; where a rule sets one, a test keeps
  both equal.
- A path that only a tool creates (`node_modules`, build output) is never written as a path in backticks in a
  document: the pointer check looks for it, and a pruned copy does not have it.
- An example in a skill or document never carries a real block marker: it writes `<name>` in place of the block,
  otherwise the setup step cuts the line out of the skill and its checksum breaks.
- A sentence of a document that points to a section of a building block sits between the block's markers itself;
  otherwise the link breaks in a project without the block. Search the links into marked sections before the tests.
- A YAML head of a skill keeps its description in double quotes: ": " inside it would break the YAML.
- A search command with `\|` is never put in a Markdown table, where it reads as a column; it goes in a code block.

## Markers

- In Markdown a template marker is always the whole HTML comment, `aquarium:template` at the end of a line or
  `aquarium:begin template` … `aquarium:end template`, and appears only in `docs/` and in section 0 of `AGENTS.md`
  (SET-04). A marker without a name would also match every mention in the text of skills and rules. In
  `scripts/gates` the two markers of a region are `#` comments, each alone on its line.
- A marked region in Markdown is set like the existing ones: the marker right at its paragraph, the blank line inside
  the region, so that removing it leaves no two blank lines.
- The structural tests with expectations about marked files also run in the pruned copies, where the lines of the
  removed blocks are missing.

## The README and its pictures

- The pictures show the template as shipped with sample data, never a real program, and are made the same way every
  time (`python3 scripts/maintain/readme_pictures.py`). They are made again only when a change affects them; a mistake
  in a picture is fixed as the first item of the next branch.
- Check the README as GitHub shows it: in its column width of 830 pixels, light and dark, not only single pictures. A
  `<picture>` with `prefers-color-scheme` does not switch everywhere on GitHub; a new picture gets a ground of its own,
  opaque, and what a screenshot really shows is measured at its colors. Pictures are cut at clean edges, never through
  a line.
