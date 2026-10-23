# Command reference · Befehlsreferenz

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

Generated from the command catalog (`scripts/generate_docs.py`); do not edit.

### Command form

```text
aquarium [options] <verb> [<object>] [<arguments>] [--options]
```

### Global options

| Option | Meaning |
| --- | --- |
| `-h, --help` | show help for the program or the command |
| `--version` | show the program version |
| `-v, -vv` | more output: -v informational log events, -vv debug details (on stderr) |
| `-q` | show errors only |
| `--json` | machine-readable output in a fixed JSON schema |
| `-y, --yes` | confirm without asking |
| `-n, --dry-run` | show exactly what would happen, change nothing |
| `--lang <code>` | language of messages, for example en or de |
| `--no-color` | no colors (the environment variable NO_COLOR does the same) |

### Verbs

Every verb has one fixed meaning (CLI-04); new verbs are added here.

| Verb | Meaning |
| --- | --- |
| `set` | show and change settings |
| `health` | state for the health check |
| `status` | overview of the program's state |
| `shell` | start the interactive shell |
| `backup` | create a backup |
| `dir` | list objects of a type |
| `verify` | verify a backup |
| `restore` | restore a backup |
| `dump` | write a database as CSV |
| `type` | show one object completely |
| `stop` | cancel a running job |
| `resume` | continue a job |
| `retry` | retry the failed items of a job |
| `undo` | reverse the changes of a job |
| `run` | start a defined task as a job |
| `serve` | start the web server |
| `edit` | change fields of an object |
| `manage` | Django administration |

### Commands

#### `set`

Show and change settings.

Without arguments, shows every setting you can change. With a key, shows that setting; with a key and a value, stores the value; with --reset, the default applies again. Values are stored in /data/settings/user_settings.xml. Environment variables and --lang override stored values.

```text
aquarium set [<key>] [<value>] [--reset]
```

| Argument | Meaning |
| --- | --- |
| `<key>` | the setting, for example log.level |
| `<value>` | the new value |
| `--reset` | remove the stored value, so that the default applies |

Examples:

```text
aquarium set
aquarium set log.level
aquarium set log.level debug
aquarium set log.level --reset
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium set --help --json` shows the schema.

#### `health`

Check whether the program is healthy.

Checks that the data volume is writable and the settings can be read. Prints one short line and exits with 0 when healthy, 1 when not. The container health check uses this command.

```text
aquarium health
```

Examples:

```text
aquarium health
```

Exit codes: `0`, `1`, `2`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium health --help --json` shows the schema.

#### `status`

Show the state of the program.

Shows version, platform, language, log files and the free space of the volumes /data and /backups.

```text
aquarium status
```

Examples:

```text
aquarium status
aquarium status --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium status --help --json` shows the schema.

#### `shell`

Start the interactive shell.

Runs the same commands as single calls, without the program name. cls clears the screen, exit ends the shell.

```text
aquarium shell
```

Examples:

```text
aquarium shell
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

#### `backup`

Back up the program's data.

Creates one archive in /backups with everything the program owns on /data except logs, caches and temporary files: the databases as a consistent snapshot, the settings and generated keys. The archive holds manifest.json and SHA256SUMS, so that it can be checked with sha256sum -c even without the program. Afterwards, older backups are removed according to backup.keep.

```text
aquarium backup
```

Examples:

```text
aquarium backup
aquarium backup --dry-run
aquarium backup --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium backup --help --json` shows the schema.

#### `dir backup`

List the backups.

Lists the backups in /backups, newest first, with time and size. Warns when /backups is on the same disk as /data.

```text
aquarium dir backup [--reverse] [--limit <integer>]
```

| Argument | Meaning |
| --- | --- |
| `--reverse` | oldest first |
| `--limit` | show only this many backups |

Examples:

```text
aquarium dir backup
aquarium dir backup --limit 3 --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium dir backup --help --json` shows the schema.

#### `verify`

Check a backup.

Reads a backup and checks every file against SHA256SUMS and manifest.json. Exits with 5 if anything does not match.

```text
aquarium verify <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the backup's file name in /backups |

Examples:

```text
aquarium verify myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `admin`.

Output with `--json`: schema version 1; `aquarium verify --help --json` shows the schema.

#### `restore`

Restore a backup.

Shows what a backup contains and what it replaces, and asks. Then backs up the current state and replaces the data on /data. Refuses while jobs are running, and refuses backups from a newer program version; an older backup is migrated afterwards.

```text
aquarium restore <name>
```

| Argument | Meaning |
| --- | --- |
| `<name>` | the backup's file name in /backups |

Examples:

```text
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --yes
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`. Permission level: `admin`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium restore --help --json` shows the schema.

#### `dump`

Write the databases as CSV.

Writes every table of the databases as a CSV file to a new folder below /data/dumps, for spreadsheets and other tools. A dump is an export, not a backup.

```text
aquarium dump [--reference]
```

| Argument | Meaning |
| --- | --- |
| `--reference` | write the reference data back to data/seed instead (in the dev container only) |

Examples:

```text
aquarium dump
aquarium dump --dry-run
aquarium dump --reference
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `7`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium dump --help --json` shows the schema.

#### `dir job`

List the jobs.

Lists the jobs, newest first, with their state and how many items are done, skipped, failed and pending. An interrupted job is one whose process ended without finishing it, for example after a crash; resume job continues it.

```text
aquarium dir job [--status running|interrupted|stopped|failed|finished] [--reverse] [--limit <integer>]
```

| Argument | Meaning |
| --- | --- |
| `--status` | only jobs in this state |
| `--reverse` | oldest first |
| `--limit` | show only this many jobs |

Examples:

```text
aquarium dir job
aquarium dir job --status failed
aquarium dir job --limit 5 --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir job --help --json` shows the schema.

#### `type job`

Show one job.

Shows a job's task, state, times, item counts, the arguments it was started with and its failed items with their messages.

```text
aquarium type job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium type job 3
aquarium type job 3 --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium type job --help --json` shows the schema.

#### `stop job`

Stop a running job.

Asks a running job to stop. The job finishes the items it is working on and saves its state; resume job continues it later. An interrupted job is marked as stopped.

```text
aquarium stop job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium stop job 3
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium stop job --help --json` shows the schema.

#### `resume job`

Continue a job.

Continues a stopped or interrupted job with its pending items. Items that are done stay done.

```text
aquarium resume job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium resume job 3
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium resume job --help --json` shows the schema.

#### `retry job`

Repeat the failed items of a job.

Sets the failed items of a job back to pending and processes them again, together with any pending items.

```text
aquarium retry job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium retry job 3
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Permission level: `operate`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium retry job --help --json` shows the schema.

#### `undo job`

Undo the changes of a job.

Brings back every file the job changed, from the copies kept before each change, and removes the files it created. Asks for confirmation; --dry-run shows the files first.

```text
aquarium undo job <job>
```

| Argument | Meaning |
| --- | --- |
| `<job>` | the job number |

Examples:

```text
aquarium undo job 3 --dry-run
aquarium undo job 3
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `7`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium undo job --help --json` shows the schema.

#### `dir file`

List the files in a folder.

Lists the files and folders directly inside a folder below /data, /backups or a configured external folder. Example command of the template.

```text
aquarium dir file <path> [--sort name|date|size] [--reverse] [--limit <integer>]
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the folder |
| `--sort` | sort by name, date or size; date and size show the newest and largest first |
| `--reverse` | reverse the order |
| `--limit` | show only this many entries |

Examples:

```text
aquarium dir file /data
aquarium dir file /data --sort size --limit 10
aquarium dir file /data --json
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium dir file --help --json` shows the schema.

#### `type file`

Show one file.

Shows path, kind, size and time of the last change of a file or folder below /data, /backups or a configured external folder. Example command of the template.

```text
aquarium type file <path>
```

| Argument | Meaning |
| --- | --- |
| `<path>` | the file or folder |

Examples:

```text
aquarium type file /data/settings/user_settings.xml
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `read`.

Output with `--json`: schema version 1; `aquarium type file --help --json` shows the schema.

#### `run checksum`

Write a checksum file for every file in a folder.

Writes <file>.sha256 next to every file below the folder, in the format of sha256sum, so that sha256sum -c can check the files later. Runs as a job: Ctrl+C or docker stop saves the progress, and resume job continues. An up-to-date checksum file is skipped; an outdated one is kept before it is replaced, so that undo job brings it back.

```text
aquarium run checksum <folder>
```

| Argument | Meaning |
| --- | --- |
| `<folder>` | the folder, below /data or a configured folder |

Examples:

```text
aquarium run checksum /data/photos --dry-run
aquarium run checksum /data/photos --yes
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Permission level: `operate`.

Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium run checksum --help --json` shows the schema.

#### `serve`

Start the web interface.

Serves the web interface on port 8080 until the container stops (docker stop) or Ctrl+C. Pages need a login; /health and /llms.txt do not. Logs at log.level.

```text
aquarium serve
```

Examples:

```text
aquarium serve
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

#### `edit password`

Set the password of the web interface.

Asks for the new password twice without showing it; without a terminal it reads one line from standard input. Stores only a salted hash in /data/web. Browser sessions signed in with the old password end.

```text
aquarium edit password
```

| Argument | Meaning |
| --- | --- |
| `(password)` | the new password, at least 8 characters; asked, never typed on the command line |

Examples:

```text
aquarium edit password
aquarium edit password --dry-run
```

Exit codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Permission level: `admin`.

Changes data; `--dry-run` only shows the effect.

Output with `--json`: schema version 1; `aquarium edit password --help --json` shows the schema.

#### `manage`

Run a Django administration command.

Runs a command of Django's manage.py, for example createsuperuser or changepassword <name>. Everything after manage goes to Django unchanged; the program's own options come before it. The database of the web interface is brought up to date first.

```text
aquarium manage [<arguments> ...]
```

| Argument | Meaning |
| --- | --- |
| `<arguments> ...` | the Django command and its arguments |

Examples:

```text
aquarium manage createsuperuser
aquarium manage changepassword anna
aquarium manage check
```

Exit codes: `0`, `1`, `2`, `3`, `6`. Permission level: `admin`.

Starts a session; not available as an MCP tool.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | success |
| `1` | unexpected error; for health: unhealthy |
| `2` | wrong invocation, or a confirmation was needed without a terminal and without --yes |
| `3` | configuration or settings error |
| `4` | error of an external tool or another system boundary, for example the file system |
| `5` | invalid input data |
| `6` | data from a newer program version |
| `7` | the operation cannot run now |
| `130` | aborted by the user |

### Errors with `--json`

A failed command also writes its error to stdout; `error_id` is `null` for a rejected input. `--help --json` gives the schema as `error_output_schema`.

```json
{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A"}}
```

---

## Deutsch

Erzeugt aus dem Befehlskatalog (`scripts/generate_docs.py`); nicht ändern.

### Form der Befehle

```text
aquarium [options] <verb> [<object>] [<arguments>] [--options]
```

### Globale Optionen

| Option | Bedeutung |
| --- | --- |
| `-h, --help` | Hilfe zum Programm oder zum Befehl anzeigen |
| `--version` | Programmversion anzeigen |
| `-v, -vv` | mehr Ausgabe: -v informative Log-Ereignisse, -vv Debug-Details (auf stderr) |
| `-q` | nur Fehler anzeigen |
| `--json` | maschinenlesbare Ausgabe in einem festen JSON-Schema |
| `-y, --yes` | ohne Rückfrage bestätigen |
| `-n, --dry-run` | genau zeigen, was passieren würde, nichts ändern |
| `--lang <code>` | Sprache der Meldungen, zum Beispiel en oder de |
| `--no-color` | keine Farben (die Umgebungsvariable NO_COLOR wirkt genauso) |

### Verben

Jedes Verb hat eine feste Bedeutung (CLI-04); neue Verben kommen hierher.

| Verb | Bedeutung |
| --- | --- |
| `set` | Einstellungen anzeigen und ändern |
| `health` | Zustand für den Health-Check |
| `status` | Übersicht über den Zustand des Programms |
| `shell` | die interaktive Shell starten |
| `backup` | ein Backup erstellen |
| `dir` | Objekte eines Typs auflisten |
| `verify` | ein Backup prüfen |
| `restore` | ein Backup wiederherstellen |
| `dump` | eine Datenbank als CSV ausgeben |
| `type` | ein Objekt vollständig anzeigen |
| `stop` | einen laufenden Job abbrechen |
| `resume` | einen Job fortsetzen |
| `retry` | die fehlgeschlagenen Elemente eines Jobs wiederholen |
| `undo` | die Änderungen eines Jobs rückgängig machen |
| `run` | eine definierte Aufgabe als Job starten |
| `serve` | den Web-Server starten |
| `edit` | Felder eines Objekts ändern |
| `manage` | Django-Verwaltung |

### Befehle

#### `set`

Einstellungen anzeigen und ändern.

Ohne Argumente zeigt der Befehl alle Einstellungen, die Sie ändern können. Mit einem Schlüssel zeigt er diese Einstellung; mit Schlüssel und Wert speichert er den Wert; mit --reset gilt wieder der Standardwert. Gespeichert wird in /data/settings/user_settings.xml. Umgebungsvariablen und --lang gehen gespeicherten Werten vor.

```text
aquarium set [<key>] [<value>] [--reset]
```

| Argument | Bedeutung |
| --- | --- |
| `<key>` | die Einstellung, zum Beispiel log.level |
| `<value>` | der neue Wert |
| `--reset` | den gespeicherten Wert entfernen, damit der Standardwert gilt |

Beispiele:

```text
aquarium set
aquarium set log.level
aquarium set log.level debug
aquarium set log.level --reset
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`. Berechtigungsstufe: `admin`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium set --help --json` zeigt das Schema.

#### `health`

Prüfen, ob das Programm gesund ist.

Prüft, dass das Daten-Volume beschreibbar ist und die Einstellungen lesbar sind. Gibt eine kurze Zeile aus und endet mit 0, wenn alles gesund ist, sonst mit 1. Der Health-Check des Containers nutzt diesen Befehl.

```text
aquarium health
```

Beispiele:

```text
aquarium health
```

Exit-Codes: `0`, `1`, `2`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium health --help --json` zeigt das Schema.

#### `status`

Den Zustand des Programms anzeigen.

Zeigt Version, Plattform, Sprache, Log-Dateien und den freien Platz der Volumes /data und /backups.

```text
aquarium status
```

Beispiele:

```text
aquarium status
aquarium status --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium status --help --json` zeigt das Schema.

#### `shell`

Die interaktive Shell starten.

Führt dieselben Befehle aus wie Einzelaufrufe, ohne den Programmnamen. cls leert den Bildschirm, exit beendet die Shell.

```text
aquarium shell
```

Beispiele:

```text
aquarium shell
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`. Berechtigungsstufe: `admin`.

Startet eine Sitzung; nicht als MCP-Werkzeug verfügbar.

#### `backup`

Die Daten des Programms sichern.

Legt in /backups ein Archiv mit allem an, was dem Programm auf /data gehört, außer Logs, Caches und temporären Dateien: die Datenbanken als konsistente Momentaufnahme, die Einstellungen und erzeugte Schlüssel. Das Archiv enthält manifest.json und SHA256SUMS, sodass es auch ohne das Programm mit sha256sum -c geprüft werden kann. Danach werden ältere Sicherungen nach backup.keep entfernt.

```text
aquarium backup
```

Beispiele:

```text
aquarium backup
aquarium backup --dry-run
aquarium backup --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`. Berechtigungsstufe: `admin`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium backup --help --json` zeigt das Schema.

#### `dir backup`

Die Sicherungen auflisten.

Listet die Sicherungen in /backups auf, die neuesten zuerst, mit Zeit und Größe. Warnt, wenn /backups auf derselben Platte liegt wie /data.

```text
aquarium dir backup [--reverse] [--limit <integer>]
```

| Argument | Bedeutung |
| --- | --- |
| `--reverse` | die ältesten zuerst |
| `--limit` | nur so viele Sicherungen anzeigen |

Beispiele:

```text
aquarium dir backup
aquarium dir backup --limit 3 --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`. Berechtigungsstufe: `admin`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium dir backup --help --json` zeigt das Schema.

#### `verify`

Eine Sicherung prüfen.

Liest eine Sicherung und prüft jede Datei gegen SHA256SUMS und manifest.json. Endet mit 5, wenn etwas nicht passt.

```text
aquarium verify <name>
```

| Argument | Bedeutung |
| --- | --- |
| `<name>` | der Dateiname der Sicherung in /backups |

Beispiele:

```text
aquarium verify myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `admin`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium verify --help --json` zeigt das Schema.

#### `restore`

Eine Sicherung wiederherstellen.

Zeigt, was eine Sicherung enthält und was sie ersetzt, und fragt nach. Sichert dann den jetzigen Stand und ersetzt die Daten auf /data. Verweigert, solange Jobs laufen, und verweigert Sicherungen einer neueren Programmversion; eine ältere Sicherung wird danach migriert.

```text
aquarium restore <name>
```

| Argument | Bedeutung |
| --- | --- |
| `<name>` | der Dateiname der Sicherung in /backups |

Beispiele:

```text
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
aquarium restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --yes
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`. Berechtigungsstufe: `admin`.

Fragt nach; `--yes` bestätigt, `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium restore --help --json` zeigt das Schema.

#### `dump`

Die Datenbanken als CSV schreiben.

Schreibt jede Tabelle der Datenbanken als CSV-Datei in einen neuen Ordner unter /data/dumps, für Tabellenkalkulationen und andere Werkzeuge. Ein Dump ist ein Export, keine Sicherung.

```text
aquarium dump [--reference]
```

| Argument | Bedeutung |
| --- | --- |
| `--reference` | stattdessen die Referenzdaten zurück nach data/seed schreiben (nur im Dev-Container) |

Beispiele:

```text
aquarium dump
aquarium dump --dry-run
aquarium dump --reference
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `7`. Berechtigungsstufe: `admin`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium dump --help --json` zeigt das Schema.

#### `dir job`

Die Jobs auflisten.

Listet die Jobs auf, die neuesten zuerst, mit ihrem Zustand und wie viele Elemente erledigt, übersprungen, fehlgeschlagen und offen sind. Ein unterbrochener Job ist einer, dessen Prozess endete, ohne ihn abzuschließen, etwa nach einem Absturz; resume job setzt ihn fort.

```text
aquarium dir job [--status running|interrupted|stopped|failed|finished] [--reverse] [--limit <integer>]
```

| Argument | Bedeutung |
| --- | --- |
| `--status` | nur Jobs in diesem Zustand |
| `--reverse` | die ältesten zuerst |
| `--limit` | nur so viele Jobs anzeigen |

Beispiele:

```text
aquarium dir job
aquarium dir job --status failed
aquarium dir job --limit 5 --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium dir job --help --json` zeigt das Schema.

#### `type job`

Einen Job anzeigen.

Zeigt Aufgabe, Zustand, Zeiten und Elementzahlen eines Jobs, die Argumente, mit denen er gestartet wurde, und seine fehlgeschlagenen Elemente mit ihren Meldungen.

```text
aquarium type job <job>
```

| Argument | Bedeutung |
| --- | --- |
| `<job>` | die Jobnummer |

Beispiele:

```text
aquarium type job 3
aquarium type job 3 --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium type job --help --json` zeigt das Schema.

#### `stop job`

Einen laufenden Job anhalten.

Bittet einen laufenden Job anzuhalten. Der Job beendet die Elemente, an denen er arbeitet, und speichert seinen Zustand; resume job setzt ihn später fort. Ein unterbrochener Job wird als angehalten markiert.

```text
aquarium stop job <job>
```

| Argument | Bedeutung |
| --- | --- |
| `<job>` | die Jobnummer |

Beispiele:

```text
aquarium stop job 3
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `operate`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium stop job --help --json` zeigt das Schema.

#### `resume job`

Einen Job fortsetzen.

Setzt einen angehaltenen oder unterbrochenen Job mit seinen offenen Elementen fort. Erledigte Elemente bleiben erledigt.

```text
aquarium resume job <job>
```

| Argument | Bedeutung |
| --- | --- |
| `<job>` | die Jobnummer |

Beispiele:

```text
aquarium resume job 3
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Berechtigungsstufe: `operate`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium resume job --help --json` zeigt das Schema.

#### `retry job`

Die fehlgeschlagenen Elemente eines Jobs wiederholen.

Setzt die fehlgeschlagenen Elemente eines Jobs wieder auf offen und verarbeitet sie erneut, zusammen mit allen offenen Elementen.

```text
aquarium retry job <job>
```

| Argument | Bedeutung |
| --- | --- |
| `<job>` | die Jobnummer |

Beispiele:

```text
aquarium retry job 3
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Berechtigungsstufe: `operate`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium retry job --help --json` zeigt das Schema.

#### `undo job`

Die Änderungen eines Jobs rückgängig machen.

Stellt jede Datei, die der Job geändert hat, aus den vor jeder Änderung aufbewahrten Kopien wieder her und entfernt die Dateien, die er angelegt hat. Fragt vorher nach; --dry-run zeigt zuerst die Dateien.

```text
aquarium undo job <job>
```

| Argument | Bedeutung |
| --- | --- |
| `<job>` | die Jobnummer |

Beispiele:

```text
aquarium undo job 3 --dry-run
aquarium undo job 3
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `7`. Berechtigungsstufe: `operate`.

Fragt nach; `--yes` bestätigt, `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium undo job --help --json` zeigt das Schema.

#### `dir file`

Die Dateien eines Ordners auflisten.

Listet die Dateien und Ordner direkt in einem Ordner unter /data, /backups oder einem konfigurierten externen Ordner. Beispielbefehl der Vorlage.

```text
aquarium dir file <path> [--sort name|date|size] [--reverse] [--limit <integer>]
```

| Argument | Bedeutung |
| --- | --- |
| `<path>` | der Ordner |
| `--sort` | nach Name, Datum oder Größe sortieren; Datum und Größe zeigen das Neueste und Größte zuerst |
| `--reverse` | die Reihenfolge umkehren |
| `--limit` | nur so viele Einträge zeigen |

Beispiele:

```text
aquarium dir file /data
aquarium dir file /data --sort size --limit 10
aquarium dir file /data --json
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium dir file --help --json` zeigt das Schema.

#### `type file`

Eine Datei anzeigen.

Zeigt Pfad, Art, Größe und Zeit der letzten Änderung einer Datei oder eines Ordners unter /data, /backups oder einem konfigurierten externen Ordner. Beispielbefehl der Vorlage.

```text
aquarium type file <path>
```

| Argument | Bedeutung |
| --- | --- |
| `<path>` | die Datei oder der Ordner |

Beispiele:

```text
aquarium type file /data/settings/user_settings.xml
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `read`.

Ausgabe mit `--json`: Schema-Version 1; `aquarium type file --help --json` zeigt das Schema.

#### `run checksum`

Für jede Datei in einem Ordner eine Prüfsummendatei schreiben.

Schreibt <datei>.sha256 neben jede Datei unter dem Ordner, im Format von sha256sum, sodass sha256sum -c die Dateien später prüfen kann. Läuft als Job: Strg+C oder docker stop speichert den Fortschritt, resume job setzt fort. Eine aktuelle Prüfsummendatei wird übersprungen; eine veraltete wird vor dem Ersetzen aufbewahrt, sodass undo job sie zurückholt.

```text
aquarium run checksum <folder>
```

| Argument | Bedeutung |
| --- | --- |
| `<folder>` | der Ordner, unter /data oder einem eingerichteten Ordner |

Beispiele:

```text
aquarium run checksum /data/photos --dry-run
aquarium run checksum /data/photos --yes
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`, `7`, `130`. Berechtigungsstufe: `operate`.

Fragt nach; `--yes` bestätigt, `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium run checksum --help --json` zeigt das Schema.

#### `serve`

Die Weboberfläche starten.

Stellt die Weboberfläche auf Port 8080 bereit, bis der Container stoppt (docker stop) oder Strg+C. Die Seiten brauchen eine Anmeldung, /health und /llms.txt nicht. Protokolliert in der Stufe log.level.

```text
aquarium serve
```

Beispiele:

```text
aquarium serve
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`. Berechtigungsstufe: `admin`.

Startet eine Sitzung; nicht als MCP-Werkzeug verfügbar.

#### `edit password`

Das Passwort der Weboberfläche festlegen.

Fragt das neue Passwort zweimal ab, ohne es anzuzeigen; ohne Terminal liest es eine Zeile von der Standardeingabe. Speichert nur einen gesalzenen Hash in /data/web. Browser-Sitzungen mit dem alten Passwort enden.

```text
aquarium edit password
```

| Argument | Bedeutung |
| --- | --- |
| `(password)` | das neue Passwort, mindestens 8 Zeichen; wird abgefragt, nie auf der Befehlszeile eingegeben |

Beispiele:

```text
aquarium edit password
aquarium edit password --dry-run
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`, `4`, `5`. Berechtigungsstufe: `admin`.

Ändert Daten; `--dry-run` zeigt nur die Wirkung.

Ausgabe mit `--json`: Schema-Version 1; `aquarium edit password --help --json` zeigt das Schema.

#### `manage`

Einen Django-Verwaltungsbefehl ausführen.

Führt einen Befehl von Djangos manage.py aus, zum Beispiel createsuperuser oder changepassword <name>. Alles nach manage geht unverändert an Django; die eigenen Optionen des Programms stehen davor. Die Datenbank der Weboberfläche wird zuerst auf den neuesten Stand gebracht.

```text
aquarium manage [<arguments> ...]
```

| Argument | Bedeutung |
| --- | --- |
| `<arguments> ...` | der Django-Befehl und seine Argumente |

Beispiele:

```text
aquarium manage createsuperuser
aquarium manage changepassword anna
aquarium manage check
```

Exit-Codes: `0`, `1`, `2`, `3`, `6`. Berechtigungsstufe: `admin`.

Startet eine Sitzung; nicht als MCP-Werkzeug verfügbar.

### Exit-Codes

| Code | Bedeutung |
| --- | --- |
| `0` | Erfolg |
| `1` | unerwarteter Fehler; bei health: nicht gesund |
| `2` | falscher Aufruf, oder eine Bestätigung war nötig, ohne Terminal und ohne --yes |
| `3` | Fehler in Konfiguration oder Einstellungen |
| `4` | Fehler eines externen Werkzeugs oder einer anderen Systemgrenze, etwa des Dateisystems |
| `5` | ungültige Eingabedaten |
| `6` | Daten einer neueren Programmversion |
| `7` | der Vorgang kann gerade nicht laufen |
| `130` | vom Nutzer abgebrochen |

### Fehler mit `--json`

Ein gescheiterter Befehl schreibt seinen Fehler auch auf stdout; `error_id` ist `null` bei einer abgewiesenen Eingabe. `--help --json` liefert das Schema als `error_output_schema`.

```json
{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A"}}
```
