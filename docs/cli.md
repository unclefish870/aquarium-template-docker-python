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
| `dir` | list objects of a type |
| `type` | show one object completely |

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
| `dir` | Objekte eines Typs auflisten |
| `type` | ein Objekt vollständig anzeigen |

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
