# Guide: building blocks in practice

How the agent keeps, removes and brings back building blocks, gives every file its owner, and edits files that hold
parts of several blocks. Not binding by itself; the rules are BLK-01 to BLK-05 in [rules-blocks.md](rules-blocks.md).
Asking for the blocks is PLN-05 in `aquarium-planning`; the setup step that removes them is SET-03 in
`aquarium-setup`.

## 1. The blocks

"Building block" means a removable part of the template; "module" means only a business module (ARC-02). Everything
else is the base, always there (BLK-01).

| Block | Kind | Kept when |
| --- | --- | --- |
| `two-factor` | asked | the user wants sign-in with a second factor |
| `backup-encryption` | asked | the user wants encrypted backups |
| `external-db` | asked (`working_data`) | working data lives in an external database |
| `installable-app` | asked | the user wants the program as an installable app |
| `feedback` | asked | accounts should hear or be notified when their jobs end |
| `external-access` | asked, always | other programs reach the program from outside (API with tokens, MCP) |
| `sortable` | by need | a list the user reorders |
| `dashboard` | by need | a view whose tiles the user arranges |
| `panes` | by need | list and detail side by side, resizable |
| `user-secrets` | by need | a function signs in elsewhere with the access data of the user it runs for |
| `example`, `example-db` | reference | never: they show the patterns and go in the setup step |

Each block's files, packages, texts, contracts and the one sentence it is explained with are in
`config/build/blocks.toml`; `docs/architecture.md` "Base and building blocks" lists the ones the program kept.

## 2. Deciding

- **Asked blocks** follow the user's answer to their mandatory item, in every planning (PLN-05). The agent explains
  each with the block's sentence from `blocks.toml` and its consequence, never with the tool's name.
- **Blocks by need** are the agent's list under `building_blocks` in the plan, each with the function that needs it;
  the user confirms the list with the plan, the design phase confirms it for the interface (BLK-04, PLN-16).
- **Never a replacement.** A function a block covers is built with the block, not with another library; a block the
  plan did not keep and that becomes necessary is restored (§4), not rebuilt.

## 3. Removing

```bash
scripts/prune --dry-run two-factor sortable    # shows every file, line, package, text and contract it would remove
scripts/prune two-factor sortable
```

`scripts/prune` removes the blocks' files, their marked lines and regions in shared files, their texts in every
language, their Python and npm packages (then `uv.lock` and `package-lock.json` follow, unless `--no-lock`), their
toolchain entries and their contracts. It also removes every block that can no longer work without the removed ones
(`requires` in `blocks.toml`). It never touches `playground/` and never follows a link. The setup step runs it with the
plan's list (SET-03); the closing milestone runs it for blocks that turned out unused (FIN-06). Afterward the gates
run as the step's level asks (`aquarium-testing`).

## 4. Bringing one back

```bash
scripts/prune --restore dashboard              # from the template repository at the tag of the project's version
scripts/prune --restore dashboard --from ../aquarium-template   # from a local copy of the same version
```

The source must be the template version in `[standards]` of `config/build/targets.toml`, with the same `SHA256SUMS` in
every skill; a newer template is refused, because the block could need core changes the project does not have
(BLK-05). Blocks the restored one requires come back with it. Packages, texts and keys return to their places; a
marked part whose own file belongs to a block that is still removed stays away, and the script names it. Then the
block is adapted to the program in a planned step: its section of the workbench, its texts, its tests green.

To move to a newer template version first, update the standards (`aquarium-release`), then restore.

## 5. Owners

A structural test (`test_every_file_has_exactly_one_owner`) gives every file of the repository exactly one owner in
`blocks.toml`: the core, the project (`[project]`), one block, an optional interface language, the pointer file of one
AI tool, or template-only (BLK-03). Another test fails for a glob that matches no file.

- A file the program adds belongs to `[project]` almost always: a new module's folder
  (`"src/app/modules/<name>/**"`), its tests, its frontend folder, its docs, `records/` and `deploy/`. A program adds
  no block of its own.
- A file that only makes sense with a kept block (a test of the program's dashboard tiles) belongs to that block, so
  that a later removal takes it along.
- When a glob of `[core]` or `[project]` and a block's glob both match, narrow one of them; never list a file twice.

## 6. Markers in shared files

Shared files (`bootstrap.py`, `wiring.py`, `pyproject.toml`, `compose.yaml`, `Dockerfile`, the docs, Vue and TypeScript files)
carry the parts of each block between markers. `scripts/prune` cuts exactly what the markers enclose:

| Form | Where |
| --- | --- |
| `# aquarium:block <name>` at the end of the line | one line of Python, TOML, YAML, the Dockerfile |
| `# aquarium:begin block <name>` … `# aquarium:end block <name>` | several lines; also every statement that the formatter could break across lines |
| `// aquarium:block <name>`, `// aquarium:begin block <name>` … | TypeScript and Vue scripts |
| `<!-- aquarium:block <name> -->` at the end of the line, `<!-- aquarium:begin block <name> -->` … | Markdown |
| the HTML comments `aquarium:template` at the end of the line, `aquarium:begin template` … `aquarium:end template`, without a name; after a block's marker on the same line | Markdown in `docs/` and section 0 of `AGENTS.md` only: a part that speaks only about the template, which `--template-only` removes (SET-04) |
| `# aquarium:begin template` … `# aquarium:end template`, each alone on its line | `scripts/gates` only: lines that only the template needs; `--template-only` removes them too (SET-04) |
| the key prefixes in `texts` of `blocks.toml` | the i18n files (JSON has no comments) |
| `package_keys` in `blocks.toml` | top-level keys of `frontend/package.json` |
| `settings` in `[template_only]` of `blocks.toml` | keys of the agents' settings files that only the template has (SET-04) |

Working around them:

- **Add the program's own code outside every marker.** Code inside a block's region goes when the block goes.
- **Code that exists only with a kept block** (wiring the program's dashboard tiles) goes inside a region of that
  block, so the closing milestone can still remove it.
- **Never a single-line marker on a line the formatter may break;** use `begin`/`end`. A single-line marker on an
  import inside parentheses needs the marker on every line of it, as `bootstrap.py` shows.
- **After `ruff check --fix` or a formatter run, look at the markers:** the import sorter can move an import of a block
  into another block's region, or out of its own.
- **A string that contains marker text** (a test of the markers, a message) is split in the source
  (`"aquarium" + ":block …"`), or `scripts/prune` would cut it.
- **Never edit a marker by hand** to change what a block owns; the block's content belongs to the template version,
  and a restore brings it back as it was.
