# Guide: adding a language

How a program gets a language beyond the two that ship ready, for its interface (`ui_languages`, UI-15) or for its
documents (`doc_languages`, DOC-06). This guide is not a rule set: UI-15 and DOC-06 decide, the guide shows how. English
is always there; German ships ready as the second option; every other language the project adds itself, in the setup
step or later. The template's German is the model for every part named here.

## 1. Which languages

Any language that Django knows, by its code: `fr`, `es`, `pt-br`, `zh-hans` (the list is `django.conf.locale.LANG_INFO`
in the dev container). Django brings the translations of its own texts and the number formats of each, so the program
can speak it. Say before the user decides:

- **The texts are translated once, in a step of the plan.** The interface has more than two thousand texts; the agent
  translates them, and the user reads the result where they can.
- **A right-to-left language** (Arabic, Hebrew, Persian) needs more than texts: the template's interface is built left
  to right, so the direction (`dir="rtl"` and the right-to-left stylesheets of Tabler and Bootstrap) becomes a milestone
  of its own.
- **Another script** (Cyrillic, Greek, Chinese, Japanese, Korean) needs the font subsets for it (`aquarium-ui`,
  guide-design.md, the fonts).

## 2. An interface language in the setup step

`scripts/setup apply` with `--ui-languages en,fr` (or `ui_languages` in the plan) wires the language like German:

| Place | What the setup writes |
| --- | --- |
| `config/frontend/i18n/fr.json` | a copy of `en.json`, to translate |
| every file in `config/frontend/i18n/` | the language's name in itself under `vue.account.languages.fr` (`Français`) |
| `src/app/kernel/settings.py` | `"fr"` in the type `Language`, between the markers `aquarium:begin language <code>` and `aquarium:end language <code>` |
| `config/settings/settings.xml` | `<choice>fr</choice>` of `ui.language`, marked the same way |
| `config/build/blocks.toml` | `[language.fr]` with its file and its text, so that `scripts/prune --without-language fr` can take it out again |
| `pyproject.toml` | the file in `[tool.typos.files] extend-exclude`, marked `# aquarium:language <code>`: the spelling check knows English words only |

The plan has the step that translates it, in M1 right after the setup step, and names the file
(`config/frontend/i18n/fr.json`); `scripts/setup check --plan` refuses a plan without it (PLN-05). After the setup,
`scripts/generate_docs.py` writes the new choice into `docs/openapi.json` and `frontend/src/api/generated.ts`.

## 3. Translating the texts

- **Every key, the same placeholders.** The structural tests compare each file with English: the keys and the
  placeholders (`{name}`). A plural block takes the categories of the language (`one`, `few`, `many`, `other` in
  Polish), `other` always, as the tests check. The interface picks the category by the browser's plural rules; the CLI
  (`src/app/platform/i18n.py`) knows only `=N`, `one` (exactly 1) and `other`, so in a language with more categories
  the CLI shows `other` for every number but 1: write `other` so that it still reads acceptably for those numbers, or
  give the texts the CLI prints an exact form (`=2`) where it matters.
- **`export.decimal_mark`** is the language's decimal mark: `,` for a language that writes `3,5`. The CSV export then
  separates the cells with semicolons, as spreadsheets of that language expect (FMT-08).
- **The names of Aquarium's parts stay** (UI-15): Steward, Watcher, Halo, Aquarium Core; the language's grammar applies
  to them.
- **One form of address** throughout, the one the user chooses.
- **`program.description`** is the one-line description in the language.

## 4. Optional parts

Both fall back to English when the language has none; each is a package to add with the user's consent (STK-08):

- **Demo data of the workbench** (UI-12): Faker's locale in `frontend/src/workbench/demo.ts`, between markers like
  German's (`@faker-js/faker/locale/fr`).
- **Password strength** (SEC-09): a zxcvbn dictionary of the language in `frontend/src/components/password.ts`
  (`@zxcvbn-ts/language-fr`, where one exists), its package in `npm` of `[language.fr]`.

## 5. A documentation language

`--doc-languages en,fr` gives `config/build/doc_headings.toml` a table `[fr]`: the language's name as `part`, the
English headings to translate (the frame of DOC-03, the sections the tests look for, the word for a planned function).
The agent writes them in the language first, then each document's part (`aquarium-documentation`, guide-writing.md §5).
The glossary (DOC-07) gets a column for the language.

## 6. A language added later

The same places by hand, in a step of their own: the six rows of §2 (copy `en.json`, mark each place like German),
`config/build/doc_headings.toml` for a documentation language, then `scripts/generate_docs.py` and the structural
tests (`tests/structure/test_texts.py`: `test_every_language_is_wired_everywhere`). The step changes Aquarium Core's
files; its tests run with it (QUA-14).
