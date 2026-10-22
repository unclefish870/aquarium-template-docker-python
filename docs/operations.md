# Operations · Betrieb

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

How to see what the program does, what its exit codes mean and how to check its health.

### Logs

The program logs to stderr. `docker logs <container>` and the log views of Unraid, TrueNAS and Portainer show it.
With `set log.files true`, it also writes two files to `/data/logs`: `app.log` with every event from the level in
`log.level`, and `error.log` with warnings and errors including the full traceback. Both rotate by size
(`log.file_max_bytes`, `log.file_count`).

Every event is one line in logfmt, readable and filterable with `grep`:

```text
ts=2026-10-22T09:30:05.123+02:00 level=error event=command_failed error=file_unreadable path=/data/x error_id=E-3F9A
```

Levels: `debug` for details, `info` for runs, phases and changes, `warning` for skipped items, `error` for failed
operations, `critical` when the program aborts. Commands show warnings and above on stderr, `-v` adds `info`, `-vv`
adds `debug`, `-q` shows errors only. Services such as `serve` and `mcp` log at `log.level`. Secret values never
appear in the log.

### Error IDs

Every error and every unexpected failure gets a short ID such as `E-3F9A`. The message names it; search for it in
`docker logs` or in `/data/logs/error.log` to find the full record. A rejected input, such as a path outside the
allowed folders, is no program error: its message explains what to change, without an ID.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | success |
| `1` | unexpected error; for `health`: unhealthy |
| `2` | wrong invocation, or a confirmation was needed without a terminal and without `--yes` |
| `3` | configuration or settings error |
| `4` | error of an external tool or another system boundary, for example the file system |
| `5` | invalid input data |
| `6` | data from a newer program version |
| `7` | the operation cannot run now |
| `130` | aborted by the user |

### Log events

| Event | Level | When |
| --- | --- | --- |
| `run_started` | info | a command starts: version, architecture, Python, command, arguments, configuration sources |
| `run_finished` | info | a command ends: exit code, duration in `ms` |
| `command_rejected` | info | a command was rejected because of its input, for example an invalid value |
| `command_failed` | error | a command failed with a known error, with `error_id` |
| `unexpected_error` | critical | an unexpected error, with `error_id` and traceback |
| `settings_created` | info | the user settings file was created from its template |
| `settings_migrated` | info | an older user settings file was migrated; `backup` names the copy of the old one |
| `settings_changed` | info | `set` stored or reset a value |
| `settings_key_ignored` | warning | a stored setting was ignored because it is unknown, not changeable or invalid |
| `settings_damaged` | warning | the user settings file could not be read; it was kept as `kept_as` and recreated |
| `log_files_unavailable` | warning | the log files could not be opened; the program logs to stderr only (`reason`) |
| `secret_from_environment` | warning | a secret was read from a plain environment variable instead of a file |
| `external_message` | any | a message from a library, with `logger` and `msg` |

### Health check

`health` checks that `/data` is writable and the settings can be read. It prints `healthy`, or `unhealthy` with the
failed checks, and exits with `0` or `1`; if the program cannot even start, the failed check is `start`. Web
containers run it as their Docker `HEALTHCHECK`.

### Status

`status` shows version, platform, language, whether log files are on, and the free space of `/data` and `/backups`.
`status --json` gives the same for scripts.

---

## Deutsch

Wie Sie sehen, was das Programm tut, was seine Exit-Codes bedeuten und wie Sie seine Gesundheit prüfen.

### Logs

Das Programm loggt auf stderr. `docker logs <container>` und die Log-Ansichten von Unraid, TrueNAS und Portainer zeigen
es. Mit `set log.files true` schreibt es zusätzlich zwei Dateien nach `/data/logs`: `app.log` mit jedem Ereignis ab der
Stufe in `log.level` und `error.log` mit Warnungen und Fehlern samt vollständigem Traceback. Beide rotieren nach Größe
(`log.file_max_bytes`, `log.file_count`).

Jedes Ereignis ist eine Zeile im logfmt-Format, lesbar und mit `grep` filterbar:

```text
ts=2026-10-22T09:30:05.123+02:00 level=error event=command_failed error=file_unreadable path=/data/x error_id=E-3F9A
```

Stufen: `debug` für Einzelheiten, `info` für Läufe, Phasen und Änderungen, `warning` für übersprungene Elemente,
`error` für fehlgeschlagene Vorgänge, `critical`, wenn das Programm abbricht. Befehle zeigen auf stderr Warnungen und
darüber, `-v` ergänzt `info`, `-vv` ergänzt `debug`, `-q` zeigt nur Fehler. Dienste wie `serve` und `mcp` loggen auf
der Stufe `log.level`. Geheime Werte erscheinen nie im Log.

### Fehler-IDs

Jeder Fehler und jeder unerwartete Ausfall bekommt eine kurze ID wie `E-3F9A`. Die Meldung nennt sie; suchen Sie sie in
`docker logs` oder in `/data/logs/error.log`, um den vollständigen Eintrag zu finden. Eine abgewiesene Eingabe, etwa
ein Pfad außerhalb der erlaubten Ordner, ist kein Programmfehler: Ihre Meldung erklärt, was zu ändern ist, ohne ID.

### Exit-Codes

| Code | Bedeutung |
| --- | --- |
| `0` | Erfolg |
| `1` | unerwarteter Fehler; bei `health`: nicht gesund |
| `2` | falscher Aufruf, oder eine Bestätigung war nötig, ohne Terminal und ohne `--yes` |
| `3` | Fehler in Konfiguration oder Einstellungen |
| `4` | Fehler eines externen Werkzeugs oder einer anderen Systemgrenze, etwa des Dateisystems |
| `5` | ungültige Eingabedaten |
| `6` | Daten einer neueren Programmversion |
| `7` | der Vorgang kann gerade nicht laufen |
| `130` | vom Nutzer abgebrochen |

### Log-Ereignisse

| Ereignis | Stufe | Wann |
| --- | --- | --- |
| `run_started` | info | ein Befehl beginnt: Version, Architektur, Python, Befehl, Argumente, Konfigurationsquellen |
| `run_finished` | info | ein Befehl endet: Exit-Code, Dauer in `ms` |
| `command_rejected` | info | ein Befehl wurde wegen seiner Eingabe abgewiesen, etwa wegen eines ungültigen Werts |
| `command_failed` | error | ein Befehl ist mit einem bekannten Fehler gescheitert, mit `error_id` |
| `unexpected_error` | critical | ein unerwarteter Fehler, mit `error_id` und Traceback |
| `settings_created` | info | die Einstellungsdatei wurde aus ihrer Vorlage angelegt |
| `settings_migrated` | info | eine ältere Einstellungsdatei wurde migriert; `backup` nennt die Kopie der alten |
| `settings_changed` | info | `set` hat einen Wert gespeichert oder zurückgesetzt |
| `settings_key_ignored` | warning | eine gespeicherte Einstellung wurde übergangen, weil sie unbekannt, nicht änderbar oder ungültig ist |
| `settings_damaged` | warning | die Einstellungsdatei war nicht lesbar; sie wurde als `kept_as` aufbewahrt und neu angelegt |
| `log_files_unavailable` | warning | die Log-Dateien ließen sich nicht öffnen; das Programm loggt nur auf stderr (`reason`) |
| `secret_from_environment` | warning | ein Secret wurde aus einer einfachen Umgebungsvariablen statt aus einer Datei gelesen |
| `external_message` | jede | eine Meldung einer Bibliothek, mit `logger` und `msg` |

### Health-Check

`health` prüft, dass `/data` beschreibbar ist und die Einstellungen lesbar sind. Der Befehl gibt `healthy` aus oder
`unhealthy` mit den gescheiterten Prüfungen und endet mit `0` oder `1`; startet das Programm gar nicht, heißt die
gescheiterte Prüfung `start`. Web-Container nutzen ihn als Docker-`HEALTHCHECK`.

### Status

`status` zeigt Version, Plattform, Sprache, ob Log-Dateien an sind, und den freien Platz von `/data` und `/backups`.
`status --json` liefert dasselbe für Skripte.
