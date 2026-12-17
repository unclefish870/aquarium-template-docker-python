# The changelog

How the entry of every version comes about and what the agent writes by hand. Every project has a `CHANGELOG.md`
and an entry for every version, whether or not it publishes. The binding rules are REL-08 (the changelog with
git-cliff) in [rules-release.md](rules-release.md), DOC-06 (languages) in `aquarium-documentation`, GIT-08 (commit
messages) in `aquarium-workflow`. In a project that publishes, the release page is written from the entry
([guide-publishing.md](guide-publishing.md) §4).

## 1. What goes where

| Part of the version's entry | Written by | Content |
| --- | --- | --- |
| the heading `## [X.Y.Z] - YYYY-MM-DD` | git-cliff | the version without `v`, the date of the version step |
| the groups (features, fixes, performance, …) | git-cliff, from the commit subjects | one line per commit, grouped by type; `chore(playground)` left out |
| breaking changes | git-cliff, from `!` and the `BREAKING CHANGE:` footers | what users must change |
| `### Highlights` | the agent, when the version brings something users should hear about | two to five short paragraphs in plain words |
| `### Migration` | the agent, for every version with a breaking change | every step users take, before and after |
| `### Deprecated` | the agent, when something still works but will go | what, its replacement, until which version |
| the part of another language | the agent, for each documentation language besides English | the same entry, complete |

The generated lines stay as git-cliff wrote them. What they cannot say goes into the sections the agent writes.
Good lines come from good commit subjects; they are written when the commit is made (GIT-08), not at the milestone end.

## 2. Generating the entry

The version's entry is written in the version step (`chore(version): set version X.Y.Z`,
[guide-versions.md](guide-versions.md) §5), for the tag that does not exist yet:

```bash
scripts/dev git-cliff --unreleased --tag vX.Y.Z                      # print the entry, to read it first
scripts/dev git-cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md   # English only: write it on top
scripts/dev git-cliff --tag vX.Y.Z --output CHANGELOG.md            # the first version: the whole file
```

- The range is always from the last tag, never by date: rebases and time zones make dates wrong.
- Read the printed entry before writing it: a group that is empty, a line from a commit that should not be there, a
  breaking change without its footer text. A wrong commit is not rewritten after the merge; the agent covers it in
  the sections it writes and tells the user.
- With several documentation languages the file has the layout of DOC-06 (one file, `## English` first, then each
  other language, such as `## Deutsch`); the agent inserts the printed entry at the top of the English part, one
  heading level down, and writes the entry of each other language at the top of its part.
- A tagged version's block is never changed. A mistake found later is corrected in the next version's entry.
- Nothing since the last version, or only `chore(playground)`: there is no entry and no version.

## 3. The migration section

Every version with a breaking change gets `### Migration` below the generated groups. Users read it at the moment
their update did not just work, so it starts with an overview and shows the fix, not only the change.

````markdown
### Migration

| If you … | You need to … |
| --- | --- |
| call `invoice export --format` | use `invoice export --type` ([details](#export-type)) |
| set `MYPROG_MAIL_HOST` | set the setting `mail.host` instead |
| run the container with port `8000` | map port `8080` |

#### Export type

The option `--format` of `invoice export` is now `--type`; the values stay the same.

```diff
- myprog invoice export --format csv
+ myprog invoice export --type csv
```
````

- One row per breaking change, and one subsection for every change that needs more than one line, with a before
  and after (`diff` or two code blocks). A sentence without an example is not enough.
- Show what replaces a removed thing, or say plainly "nothing; drop it".
- Deployment changes (a port, a volume, a secret) name the file and the field users change in their system, as
  `docs/installation.md` describes it.
- Data is migrated by the program (DAT-04): the section says so ("Your data is converted at the first start; a backup
  is made first") and never asks users to convert anything.
- The section and `docs/installation.md` agree; the migration section links to it where a target needs more.

## 4. Highlights

For a MINOR or MAJOR version with something users will notice, the agent writes a short `### Highlights` part above
the generated groups. It is what users read first, in the changelog and, in a project that publishes, on the release
page.

- Write to the user: "You can now export invoices as CSV." Not "We are excited to announce", not "powerful",
  "seamless" or exclamation marks.
- One short paragraph per highlight, the biggest first, at most five; the rest stands in the groups below.
- Name the concrete thing: the command, the page, the setting. Describe it as `docs/user-guide.md` does, with the
  same names; check every name against the current code before it is printed.
- Numbers only when they are measured ("the backup of 10,000 invoices takes 4 s instead of 30 s").
- No highlights for a PATCH version unless a fix matters to many users; the groups are enough.

## 5. The parts of other languages

When a language besides English is a documentation language (`[tool.app.docs] languages`), every version is complete
in every part (DOC-06), and a test checks that every version heading is in every part.

- The agent translates the generated lines and writes highlights, migration and deprecations in each language too,
  with the same structure and the same code blocks.
- Commands, options, setting keys, paths, exit codes and code are identical and not translated.
- Terms follow `docs/glossary.md` (DOC-07).
- Never "see the English part".

## 6. Check before the version step

- [ ] The entry covers exactly the commits since the last tag; the heading has the version without `v` and today's
      date.
- [ ] Every breaking change of [guide-compatibility.md](guide-compatibility.md) §3 is in the migration section, also
      one whose commit missed its footer.
- [ ] Every migration row has its fix; every example runs against the new version.
- [ ] Highlights (if any) name real things and match the user guide.
- [ ] With other languages: the entry of each is complete and has the same structure.
- [ ] Older version blocks unchanged (`git diff CHANGELOG.md` shows only additions at the top).
