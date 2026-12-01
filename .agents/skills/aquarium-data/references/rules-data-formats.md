# Data formats (FMT)

Which file format is used for what, and why the format itself tells who owns a file. Load this file whenever a
configuration file, the settings definition, a stored setting or an export is created or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## FMT-01 The format states ownership

**Rule.** The file format tells who owns a file, who writes it and whether an update replaces it:

| Format | Role | Created by | Later changed by | At runtime | On update | Library |
| --- | --- | --- | --- | --- | --- | --- |
| TOML | what the project is: the build | agent | agent, when developing | read only | replaced | `tomllib` (stdlib) |
| YAML | how the backend works | agent (factory state) | agent, when developing | read only | replaced | PyYAML, `safe_load` only |
| JSON | how the frontend looks and speaks | agent | agent, translators | read only | replaced | `json` (stdlib) |
| XML | what users may set: the settings definition and its schema (FMT-07) | agent | agent, when developing | read only | replaced | defusedxml (read), `xmlschema` (schema check) |
| JSON | exported settings and preferences (FMT-07) | `export setting`, `export preference` | – | written, and read by `import setting` and `import preference` | never touched | `json` (stdlib) |
| CSV | the lists for people, the seeds of the reference database | `export <object>`, `scripts/reference.py dump` | – | export only | – | `csv` (stdlib) |

The values users set are not in a file: they are program data in `core.sqlite` (FMT-07, DAT-01).

**Why.** An update can never destroy user settings: the files it replaces hold only defaults and definitions, and the
values live in the database, which an update migrates after a backup (DAT-04). Anyone looking at a file knows from its
extension whether they may edit it and whether an update will overwrite it.

**Rejected alternatives.** "One format for everything": it erases the ownership boundary; TOML has no writer in the
standard library. "JSON for the settings definition": JSON is reserved for the frontend (FMT-06); XML has a schema
language (XSD) for types, limits and choices, and safe parsing with defusedxml. "TOML for the backend": nested lists of
mappings are hard to read in TOML.

**Applies when.** Always.

---

## FMT-02 A format appears only if its data category exists

**Rule.** The formats are an assignment, not a quota. A format appears in a project only when its data category
exists; the five formats never justify creating a file.

**Why.** Files without content are noise that agents and users must read and maintain.

**Rejected alternatives.** "Create all files for completeness": empty files invite content that does not belong there.

**Applies when.** Always.

---

## FMT-03 Format exceptions only when technically required

**Rule.** Another format is allowed only if a tool, a system or a standard technically requires it. Convenience or
habit is no necessity. Every exception is listed with its reason in `docs/configuration.md`. The template's list:

- `frontend/.npmrc` (npm),
- Django `settings.py` and gettext translations,
- TinyDB files (native JSON),
- SPDX SBOM,
- `compose*.yaml`, GitHub workflows and issue forms, `.github/dependabot.yml`, `.pre-commit-config.yaml`,
- `biome.json`,
- the Unraid template (XML), `devcontainer.json`,
- `package.json`, `package-lock.json`, `tsconfig.json`, Vite and ESLint configuration,
- the backup `manifest.json` and `SHA256SUMS` (BAK-03),
- `llms.txt` (UI-17),
- `src/app/banner.txt`, the ASCII banner of `--version`, the shell and the page "About" (CLI-05),
- JSON output of the CLI and the catalog (CLI-06),
- `.aider.conf.yml` and other tool-required pointer files (SET-05),
- `.agents/skills/aquarium-*/SHA256SUMS`, the checksums of the skill files in `sha256sum` format (PRI-06).

Logs are not an exception: they are written as logfmt plain text (LOG-03).

**Why.** Exceptions are unavoidable where tools dictate formats. Listing them keeps them from becoming precedents for
convenience.

**Rejected alternatives.** "Allow any format a library prefers": the ownership system (FMT-01) would dissolve.

**Applies when.** Whenever a file in another format is needed.

---

## FMT-04 TOML

**Rule.** TOML holds what the project is: `pyproject.toml` (metadata, version, repository description, configuration of
ruff, mypy, pytest, import-linter and uv), `uv.lock` (written only by uv) and `config/build/targets.toml` and
`blocks.toml`. TOML is never written at runtime.

**Why.** `pyproject.toml` is mandatory anyway, so TOML costs nothing extra, and `tomllib` is in the standard library.

**Rejected alternatives.** "Build metadata in YAML": a second format for the same kind of fact.

**Applies when.** Project and build metadata.

---

## FMT-05 YAML

**Rule.** YAML holds how the program works: runtime behaviour, pipelines, thresholds, tool timeouts, and
`logging.yaml` (which maps 1:1 to `dictConfig`). Every YAML file has a `schema_version` and comments directly at the
values. A setting users change is not in YAML but in the settings definition (FMT-07); each key is in exactly one of
the two. YAML is read only with `yaml.safe_load`.

**Why.** Nested lists of mappings, which pipelines and logging need, are readable in YAML. Comments at the values
document them where they are changed.

**Rejected alternatives.** "TOML": see FMT-01. "Python files as configuration": configuration would become code.

**Applies when.** Runtime configuration.

---

## FMT-06 JSON

**Rule.** JSON holds how the program looks and speaks: `ui.json` (layout, columns, colors, design tokens) and
`i18n/*.json` (all user-visible texts).

**Why.** Every interface technology reads JSON natively. No comments means pure data without logic.

**Rejected alternatives.** "YAML for texts": the browser cannot read YAML; JSON serves backend and frontend alike.

**Applies when.** Interface and texts.

---

## FMT-07 User settings: XML definition, values in the database

**Rule.** The settings users change are defined in `config/settings/settings.xml` and its schema
`config/settings/settings.xsd` (namespace `urn:aquarium:settings:1`, the same in every Aquarium program). Each
`<setting>` stands in a `<group>`, in the order of the settings page, and names its key, type (`bool`, `int` with
`min`/`max`, `float` with `min`/`max`/`step`, `enum` with `<choice>`, `string` with `pattern`), default, the scopes a
value may be stored in (`system`, `role`, `user`; none for a key set only by its environment variable), who changes a
value (`admin`; `owner` when an account also changes its own value; `person` when only an administrator does, never an
AI agent through MCP, MCP-02), label and help text (i18n keys), widget, whether it needs a
restart, and its environment variable. Optional: `multiple` makes an `enum` hold several choices and a `string` a list
(comma-separated in text form, `pattern` for each entry); `unit` names the unit beside the field (an i18n key);
`enabled-when="<key>=<value>"` lets the setting apply only while another one has that value, and the load checks that
key, value and scopes exist. A `pattern` uses only what Python and JavaScript read the same (literals, simple escapes,
`.`, classes, groups, alternatives, anchors, quantifiers), so that the browser checks a value exactly as the server
does; the load refuses anything else. The widget `code` shows a `string` in the code editor, with its `language` (`json`, `yaml`, `toml`,
`markdown`); the program stores JSON, YAML and TOML only when its own parsers can read them (FMT-12), and the
parser's message marks the text. `<renamed from to/>` and `<removed key/>` carry keys across versions. `set`, the API, the
settings page and the table in `docs/configuration.md` all come from the definition. The browser reads it as JSON from
`GET /api/v1/settings/definition`, made from the loaded XML on every call and never stored: the XML stays the only
source.

The values are program data in `core.sqlite`: the table `setting` holds scope, subject (empty, a role or an
account), key and value, only where a value differs from the one below it, and the counter `settings` of the table
`version` rises with every change in the same transaction; every process reads the values again when it moved
(DAT-18). When the
definition is loaded, every key must be a field of its section with the same type, limits and choices, its default
must fit, and its label must exist in the texts.

**Settings per module.** A key is `<section>.<name>`. The kernel's sections are the fields of `Settings`
(`kernel/settings.py`), which stays as it is: a module or building block with settings brings its own section instead.

- The module defines a frozen dataclass in `application/settings.py` (`ExampleSettings`) and `bootstrap.py` registers
  it in `MODULE_SETTINGS` under the module's name; pruning the module removes both.
- Values users change stand in `<group name="<module>">` of `settings.xml`, values only developers set in the section
  `<module>:` of `config/backend/app_config.yaml`; a key stands in exactly one of the two files.
- A use case gets its values as `SettingsOf(live, ExampleSettings)` (`platform/live_settings.py`), a callable that
  returns them as they apply now, so that a change applies without a restart and a job handed to a worker process
  takes the values of its start along.
- An optional `check(self)` on the dataclass states rules across fields (a minimum below its maximum) and raises
  `SettingsError` with an i18n key; `set`, the API and the settings page refuse such a change, the start such defaults.
- The start refuses a module name that equals a kernel section, a key without a field and a field without a value.
- The settings page, `set`, the API, the OpenAPI document and `docs/configuration.md` show a module's settings without
  code of their own.
- A structural test holds the registration and the groups (`tests/structure/test_module_settings.py`).

Deliberately **no** setting: a secret (a Docker secret, SEC-05); a structured list or set of rules users keep on the
web (a table in `program.sqlite` with its own use cases, DAT-03); a path outside the volumes (`external_paths`, DAT-01). The gate and the image build check the definition against the schema, so
no image ships one the schema refuses; in the image it is read-only (`/app`, CTR-13). The start then checks it with its
own form check, which a test holds to the schema, because importing the schema library would slow every command. An
environment variable applies only where the definition names it, and its value is checked like a stored one: an
invalid one stops the start (FMT-09).

`export setting` writes the values in effect, per scope and subject, as a JSON document to `/data/exports` (DAT-01):
`format` `aquarium-settings`, `version`, then `system` (key → value), `roles` and `users` (subject → key → value), each
value a JSON value of its setting's type. `import setting` checks every value against the definition and every
module's `check` against the values in effect afterwards, and stores the rest in one transaction (`--dry-run` names
every value that would change, before and after, and every value left out). Both take a file name in that folder,
never a path; an upload through `transfer` goes there first. Every account exports and imports its own preferences
(`change="owner"`) with `export preference` and `import preference`: the same form with one account in `users`, and in
`documents` what the account keeps beside its settings, such as its dashboards' layouts (DAT-07), only to download and
never kept (DAT-17); an import leaves out a kind of document this program does not keep, and names it. The format is documented in `docs/configuration.md`. Secrets are never part of
settings (SEC-05). The definition is read only with defusedxml.

**Why.** The definition is a contract between the program, its interfaces and other installations. XML Schema is a
W3C standard in which types, limits, choices, patterns, required attributes and the version (the namespace) are part
of the format, not of program code: any XML tool checks a document without the program, and every Aquarium program
reads the same contract, whatever it is built with. So one definition gives every interface the same keys, types,
limits and texts. Stored in the database, values are migrated, backed up and changed in transactions like all other
program data, and can differ per role and account. Exported documents are JSON, the usual exchange format of web
programs: its types are unambiguous (unlike YAML), it nests by scope and subject (unlike TOML), and a person edits it
by hand; the same form moves settings between installations and between Aquarium programs. defusedxml without DTDs
protects the definition's reading against XXE and entity expansion, and ruff bans every other parser (FMT-12).

**Rejected alternatives.** "Module settings as fields of the kernel's `Settings`": every module would change the
kernel, and pruning a module would have to edit it. "A free mapping of untyped values per module": the dataclass gives
each module typed values that the start checks against the definition. "JSON with JSON Schema for the definition": it would work, but JSON is the frontend's format (FMT-06) and
the format tells what a file is (FMT-01); the frontend gets its JSON form generated from the XML, so there is one
source. "Exported documents as XML of the definition's schema": hard to edit by hand and unusual for web programs.
"A JSON Schema of the exported document for editors": it depends on each program's definition and has no address a
downloaded file could name; the import checks every value and names what it leaves out. "TOML or YAML": both have a role already (FMT-04, FMT-05) and no schema language of their own; they borrow JSON
Schema. "Pydantic models as the definition": Python code, which no build step, other tool or program in another
language reads. "A settings file in `/config` that the program writes": a
second store beside the database, with its own locking and migration, and no values per account. "Let users edit
YAML directly": an update would overwrite it. "The whole configuration in one XML file, with environment variables
mapped onto element paths by a naming rule": developer settings and user settings would mix, an update could not
replace the one without the other, and a typo in a variable name would fail silently; here every variable is named in
the definition, and secrets never come from it (SEC-05). "Check the schema at every start": the schema library alone
adds half a second to every command and web worker, and the shipped definition cannot change after the build.

**Applies when.** Programs with user settings (always: the core includes `set`).

---

## FMT-08 CSV for exports and seeds

**Rule.** CSV is used only for the exports of the lists (DAT-06) and the seeds of the reference database (DAT-09):
encoding `utf-8-sig` so that Excel shows umlauts correctly, a header row, LF line endings, quoting according to
RFC 4180. A seed always separates with commas; an export follows the language of the one who asks, commas and a decimal
point in English, semicolons and a decimal comma in German, as the spreadsheet of that language expects (DAT-06).

**Why.** CSV opens in Excel and Power BI and gives clean, line-based diffs in Git. A German spreadsheet reads commas as
decimal marks and puts a whole English file into one column.

**Rejected alternatives.** "SQL `INSERT` files": not readable in spreadsheet tools and noisy in diffs. "Commas
everywhere": German Excel opens the file as one column.

**Applies when.** Exports and seeds.

---

## FMT-09 Validation on load

**Rule.** Every file is translated into frozen dataclasses and checked when loaded. Unknown or missing keys in YAML
are a `ConfigError`, because YAML comes from the agent and a typo would otherwise be ignored silently; so is a settings
definition that fails its checks (FMT-07). A stored setting value the definition does not know or no longer allows is
ignored with a warning at the start and the default applies; it stays stored, so that an older version still finds it.
A renamed key is moved to its new name, a removed key deleted. A stored value must never make the program unusable.
All files are read and written explicitly as UTF-8.

**Why.** Errors in configuration must surface at start, not as strange behaviour hours later.

**Rejected alternatives.** "Dictionaries with defaults": typos disappear, and defaults end up in code (PRI-13).

**Applies when.** Every loader.

---

## FMT-10 Settings are changed through the program only

**Rule.** Setting values are changed only through the program, checked against the definition (FMT-07):
administrators with `set` (CLI-04; `--role <role>` or `--user <name>` for the value of one role or account), every
account its own preferences with `set … --user <own name>` where the definition allows it (`change="owner"`; `--reset`
goes back to the role's or the program's value), on the settings page, the page "My account" or through the API, and
a whole document with `import setting`. A change through the API names the version it
read; a change after another one is refused (UI-18). An environment variable overrides the stored value (FMT-11), and
`set` shows where the value in effect comes from.

**Why.** Changes through the program are validated, recorded in the audit log (LOG-14) and seen by every process at
once.

**Rejected alternatives.** "A file users edit by hand": every hand edit is a potential broken value at the next start,
and no process would know that it changed.

**Applies when.** Always.

---

## FMT-11 Value precedence

**Rule.** Values are resolved in this order, later overriding earlier:

1. defaults: from YAML, or from the settings definition for the settings users change (FMT-07),
2. stored values of scope `system`,
3. for one account: the stored value of its role (`role`), then its own (`user`),
4. environment variables (named per key in the definition),
5. CLI arguments (for the running call only).

The result for the process is one frozen `Settings` object, built in `bootstrap.py`; the values for one account (theme,
language) are computed the same way with its role and its own values. Every value knows its source (`default`,
`system`, `role`, `user`, `environment`, `argument`), which `set` shows. The core never reads a file. Secrets are not
part of this chain; they are read from Docker secrets (SEC-05).

**Why.** One documented order answers "where does this value come from?" for every key.

**Rejected alternatives.** "Each module reads what it needs": values would be read in many places, with different
precedence.

**Applies when.** Always.

---

## FMT-12 Banned APIs enforced by ruff

**Rule.** ruff `banned-api` (TID251) bans globally: `yaml.load`, `yaml.unsafe_load`, `xml.etree.ElementTree.parse`,
`xml.etree.ElementTree.fromstring`, `xml.dom.minidom`, `pickle`, `os.system`, `os.popen`. Each parser is allowed only
in its loader module (per-file ignores with a reason).

**Why.** Unsafe parsing is a one-line mistake. A banned API turns it into a red gate.

**Rejected alternatives.** "Code review": one missed line is enough.

**Applies when.** Always.

---

## FMT-13 Formats with Django

**Rule.** `settings.py` is Python because Django requires it, but it contains no values of its own: it translates the
`Settings` object. The program's own texts stay JSON; Django's built-in translations (admin, validation) stay gettext.
The operator's settings and the personal preferences of accounts (theme, language) are the same kind of setting in
different scopes (FMT-07); Django's models hold no settings.

**Why.** Django's requirements are covered by the exception rule (FMT-03) without giving up the ownership system.

**Rejected alternatives.** "Configure Django the usual way in `settings.py`": the precedence (FMT-11) would be
bypassed.

**Applies when.** Always.

---

## FMT-14 Python packages in `pyproject.toml`, locked in `uv.lock`

**Rule.** The direct dependencies are pinned exactly (`==`) in `pyproject.toml`: the runtime packages in `[project]
dependencies`, the development tools in the dependency group `dev`. `uv.lock` holds every package with its version and
the SHA-256 of every file, for the architectures in `targets.toml` (`[tool.uv] environments`; a consistency test keeps
them equal, PRI-13). Only uv writes it (REL-02); the build installs from it unchanged (`--frozen`, CTR-05), and
pip-audit checks what `uv export` lists.

**Why.** One file for the direct dependencies and one generated lock file with hashes give clean diffs, reviewable
updates and protection against manipulated packages. uv resolves for both architectures at once, enforces the waiting
time (`exclude-newer`), never builds a package from source (`no-build`), and Dependabot updates `uv.lock` directly.

**Rejected alternatives.** "`requirements.txt` with hashes, installed with pip": two files kept up to date by a script
of our own, no waiting time and no resolution for both architectures at once. "`pylock.toml`": not yet as widely
supported; can be revisited by ADR.

**Applies when.** Always.
