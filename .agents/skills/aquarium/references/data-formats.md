# Data formats (FMT)

Which file format is used for what, and why the format itself tells who owns a file. Load this file whenever a
configuration file, settings file or export is created or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## FMT-01 The format states ownership

**Rule.** The file format tells who owns a file, who writes it and whether an update replaces it:

| Format | Role | Created by | Later changed by | At runtime | On update | Library |
| --- | --- | --- | --- | --- | --- | --- |
| TOML | what the project is | agent | agent, when developing | read only | replaced | `tomllib` (stdlib) |
| YAML | how the program works | agent (factory state) | the agent; users override allowed keys through `set` (stored in XML, FMT-07) | read only | replaced | PyYAML, `safe_load` only |
| JSON | how it looks and speaks | agent | agent, translators | read only | replaced | `json` (stdlib) |
| XML | what the user wants | program, from a template | the program only | read and written | never touched | defusedxml (read), ElementTree (write) |
| CSV | database dumps | the `dump` command | – | export only | – | `csv` (stdlib) |

**Why.** An update can never destroy user settings, because apart from the template it ships no XML. Anyone looking at
a file knows from its extension whether they may edit it and whether an update will overwrite it.

**Rejected alternatives.** "One format for everything": it erases the ownership boundary; TOML has no writer in the
standard library. "JSON for settings": JSON is reserved for the interface (FMT-06); XML offers versioning, paths
without escaping and safe parsing with defusedxml. "TOML for the backend": nested lists of mappings are hard to read
in TOML.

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

- `requirements*.txt` (pip),
- Django `settings.py` and gettext translations,
- TinyDB files (native JSON),
- SPDX SBOM,
- `compose*.yaml`, GitHub workflows and issue forms, `.github/dependabot.yml`, `.pre-commit-config.yaml`,
- `biome.json`,
- the Unraid template (XML), `devcontainer.json`,
- `package.json`, `package-lock.json`, `tsconfig.json`, Vite and ESLint configuration,
- the backup `manifest.json` and `SHA256SUMS` (BAK-03),
- `llms.txt` (UI-17),
- JSON output of the CLI and the catalog (CLI-06),
- `.aider.conf.yml` and other tool-required pointer files (SET-05),
- `.agents/skills/aquarium/SHA256SUMS`, the checksums of the rule files in `sha256sum` format (PRI-06).

Logs are not an exception: they are written as logfmt plain text (LOG-03).

**Why.** Exceptions are unavoidable where tools dictate formats. Listing them keeps them from becoming precedents for
convenience.

**Rejected alternatives.** "Allow any format a library prefers": the ownership system (FMT-01) would dissolve.

**Applies when.** Whenever a file in another format is needed.

---

## FMT-04 TOML

**Rule.** TOML holds what the project is: `pyproject.toml` (metadata, version, repository description, configuration
of ruff, mypy, pytest and import-linter) and `config/build/targets.toml` and `blocks.toml`. TOML is never written at
runtime.

**Why.** `pyproject.toml` is mandatory anyway, so TOML costs nothing extra, and `tomllib` is in the standard library.

**Rejected alternatives.** "Build metadata in YAML": a second format for the same kind of fact.

**Applies when.** Project and build metadata.

---

## FMT-05 YAML

**Rule.** YAML holds how the program works: runtime behaviour, pipelines, thresholds, tool timeouts, and
`logging.yaml` (which maps 1:1 to `dictConfig`). Every YAML file has a `schema_version` and a list `user_overridable`,
and comments directly at the values. YAML is read only with `yaml.safe_load`.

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

## FMT-07 XML user settings

**Rule.** The user's settings live in `/data/settings/user_settings.xml`, copied from
`config/settings/user_settings.default.xml` on first start. The file is versioned with `schemaVersion`, migrated
through a migration chain with a backup before each migration, and written atomically (temporary file, then
`os.replace`). It is read exclusively with defusedxml. Only keys listed in `user_overridable` are allowed.

**Why.** Settings that only the program writes can be migrated safely. defusedxml protects against XXE and entity
expansion attacks from a manipulated file.

**Rejected alternatives.** "Let users edit YAML directly": an update would overwrite it. "Settings in the database":
the file can be inspected, backed up and restored on its own.

**Applies when.** Programs with user settings (always: the core includes `set`).

---

## FMT-08 CSV dumps

**Rule.** CSV is used only for dumps, including the seed data of the reference database (DAT-09): encoding `utf-8-sig`
so that Excel shows umlauts correctly, comma as separator according to RFC 4180, a header row, LF line endings.

**Why.** CSV opens in Excel and Power BI and gives clean, line-based diffs in Git.

**Rejected alternatives.** "SQL `INSERT` files": not readable in spreadsheet tools and noisy in diffs.

**Applies when.** Dumps and seeds.

---

## FMT-09 Validation on load

**Rule.** Every file is translated into frozen dataclasses and checked when loaded. Unknown or missing keys in YAML
are a `ConfigError`, because YAML comes from the agent and a typo would otherwise be ignored silently. Unknown keys in
XML are ignored with a warning, because a damaged user file must not make the program unusable. All files are read and
written explicitly as UTF-8.

**Why.** Errors in configuration must surface at start, not as strange behaviour hours later.

**Rejected alternatives.** "Dictionaries with defaults": typos disappear, and defaults end up in code (PRI-13).

**Applies when.** Every loader.

---

## FMT-10 Settings are changed through the program only

**Rule.** `user_settings.xml` is managed by the program. Users change settings with the command `set` (CLI-04) or on
the settings page of the web interface. Editing by hand is not supported and is documented as such; comments in the
file are not preserved when the program writes it.

**Why.** Changes through the program are validated and migrated; hand edits are not.

**Rejected alternatives.** "Support hand editing": every hand edit is a potential broken file at the next start.

**Applies when.** Always.

---

## FMT-11 Value precedence

**Rule.** Values are resolved in this order, later overriding earlier:

1. YAML defaults,
2. XML overrides (only keys in `user_overridable`),
3. environment variables (optional, documented per key),
4. CLI arguments.

The result is one frozen `Settings` object, built in `bootstrap.py`. The core never reads a file. Secrets are not part
of this chain; they are read from Docker secrets (SEC-05).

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
XML holds the operator's instance settings; personal preferences of individual accounts live relationally in the
database.

**Why.** Django's requirements are covered by the exception rule (FMT-03) without giving up the ownership system.

**Rejected alternatives.** "Configure Django the usual way in `settings.py`": the precedence (FMT-11) would be
bypassed.

**Applies when.** The `web-django` block is kept.

---

## FMT-14 `requirements.txt` with hashes

**Rule.** Runtime dependencies are pinned with SHA-256 hashes in `requirements.txt`; development tools in
`requirements-dev.txt`. They are installed only from the toolchain with `pip install --no-index --require-hashes`
(CTR-05).

**Why.** The format is given by pip, and its name lets pip, pip-audit, GitHub's dependency graph and Dependabot work
automatically. One line per package gives clean diffs; hashes protect against manipulated packages.

**Rejected alternatives.** "Dependencies in `pyproject.toml`": duplication, and users never install with pip.
"`pylock.toml`": not yet as widely supported; can be revisited by ADR.

**Applies when.** Always.
