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
| `run_finished` | info | a command ends: exit code, duration in `ms`, items `done`, `skipped` and `failed` |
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
| `migration_applied` | info | a database migration was applied: `database`, `version` | <!-- aquarium:block user-db --> |
| `dump_written` | info | `dump` wrote CSV files: `folder`, `tables`, `rows` | <!-- aquarium:block user-db --> |
| `reference_built` | info | the reference database was built from its seeds: `rows` | <!-- aquarium:block reference-db --> |
| `reference_kept` | warning | the dev container kept a reference database changed since its last build, although a seed is newer; `dump --reference` saves the changes | <!-- aquarium:block reference-db --> |
| `job_started` | info | a job started, or was resumed or retried: `job`, `task` | <!-- aquarium:block jobs --> |
| `job_finished` | info | a job ended: `state`, `done`, `skipped`, `failed`, `pending`, `ms` | <!-- aquarium:block jobs --> |
| `job_item_failed` | warning | an item of a job failed and the job went on: `item`, `error`; unexpected errors at level error with `error_id` | <!-- aquarium:block jobs --> |
| `job_stop_requested` | info | `stop job` asked a job to stop | <!-- aquarium:block jobs --> |
| `job_undone` | info | `undo job` brought back the files of a job: `restored`, `removed` | <!-- aquarium:block data-protection --> |
| `tool_failed` | warning | an external program failed: `tool`, `returncode`, shortened `stderr`, `item` | <!-- aquarium:block tool-adapter --> |
| `backup_created` | info | a backup was created: `backup`, `reason`, `files`, `size`, `removed` | <!-- aquarium:block backup --> |
| `backup_failed` | error | a backup failed: `backup`, `reason`, `error` | <!-- aquarium:block backup --> |
| `backup_restored` | info | a backup was restored: `backup`, `files`, `safety_backup` | <!-- aquarium:block backup --> |
| `notification_failed` | warning | a notification could not be sent: `title` | <!-- aquarium:block notifications --> |
| `password_changed` | info | a password of the web interface was set: with Flask the one password (`replaced` tells whether one existed), with Django any account's, wherever it was set (`user`) | <!-- aquarium:block web --> |
| `web_started` | info | `serve` answers on `port`; `scheduler` tells whether the daily backup runs | <!-- aquarium:block web --> |
| `web_stopped` | info | `serve` ended after `docker stop` or Ctrl+C | <!-- aquarium:block web --> |
| `web_request` | info | a request of the web interface: `method`, `path` without query string, `status`, `ms`; `/health` is not logged | <!-- aquarium:block web --> |
| `web_setup_code` | warning | no password is set yet (Flask), or no account exists yet (Django): `code` is the one-time code for the first setup in the browser, valid until it is done or the program restarts; an error instead when `log.level` hides warnings, so that it always shows | <!-- aquarium:block web --> |
| `login_succeeded` | info | a browser signed in: `client`, with Django `user` | <!-- aquarium:block web --> |
| `login_failed` | warning | a wrong password, user name or one-time code: `client`, `form` (`login`, `setup`, `password`); every failure doubles the wait before the next attempt | <!-- aquarium:block web --> |
| `request_rejected` | warning | a request was refused: `reason` (`host`: a host name not in `web.allowed_hosts`; `csrf`: a missing or wrong CSRF token), `path` | <!-- aquarium:block web --> |
| `account_created` | info | an account was created, on the setup page, in the admin or with `manage`: `user`, `staff` | <!-- aquarium:block web-django --> |
| `web_migration_applied` | info | a migration of Django's database `/data/web.sqlite` was applied: `migration` | <!-- aquarium:block web-django --> |
| `external_message` | any | a message from a library, with `logger` and `msg` |

<!-- aquarium:begin block jobs -->
### Jobs

Batch work runs as a job, started with `run <task>`. A job saves its progress after every
`jobs.batch_size` items. Ctrl+C, `docker stop` or `stop job <id>` let it finish the items it is working on and save
its state; `resume job <id>` continues later, `retry job <id>` repeats the failed items. A job whose process ended
without that, for example after a crash, shows as `interrupted`; `run` of the same task names it. `dir job` lists the
jobs, `type job <id>` shows one with its failed items. A job with failed items ends with the exit code of its worst
failure (`1` before `4` before `5`), a stopped one with `130`. `compose.yaml` gives a stopping container 60 seconds.

<!-- aquarium:end block jobs -->
### Health check

`health` checks that `/data` is writable and the settings can be read. It prints `healthy`, or `unhealthy` with the
failed checks, and exits with `0` or `1`; if the program cannot even start, the failed check is `start`. Web
containers run it as their Docker `HEALTHCHECK`.

### Status

`status` shows version, platform, language, whether log files are on, and the free space of `/data` and `/backups`.
It warns when `/backups` is on the same disk as `/data`. `status --json` gives the same for scripts.

<!-- aquarium:begin block web -->
### Web interface

`serve` starts the web interface on port 8080 of the container. The image runs it when the container gets no command;
`compose.yaml` publishes the port on `127.0.0.1` only. `docker stop` ends it cleanly: it stops taking requests, jobs it
continued save their state, the daily backup ends. It logs at `log.level`.

Every page needs a login; `/health` (for proxies) and `/llms.txt` (for AI agents) do not. Wrong passwords make the next
attempt wait longer each time, up to a minute; nobody is locked out. The first login is set up as `web.password_setup`
says: with `code`, the page asks for the one-time code that the event `web_setup_code` writes to the container log at
every start while the setup is open; with `terminal`, only a command in the container does it (below); with
`first_visit`, the first visitor does it.

The interface answers to `localhost` and to IP addresses. Other host names, for example `nas.local`, go into
`web.allowed_hosts` (`set web.allowed_hosts nas.local` or `WEB_ALLOWED_HOSTS`, in effect after a restart); a request
with an unknown name is refused (`request_rejected`). The status page shows the system, running and interrupted jobs,
the last backup and the recent warnings and errors with their error IDs. During a restore every page shows a maintenance
page.

<!-- aquarium:end block web -->
<!-- aquarium:begin block web-flask -->
The interface has one password. With `terminal`, `docker exec -it <container> myprog edit password` sets the first
one; `edit password` also replaces a forgotten password, and every browser signed in with the old one is signed out.

<!-- aquarium:end block web-flask -->
<!-- aquarium:begin block web-django -->
The interface has accounts. The first one is an administrator; administrators change the settings, make and restore
backups, continue and stop jobs, see the recent events and manage the accounts in the admin under `/admin/`. Everyone
else sees the status page without the events, which name client addresses and accounts, and changes their own password
on the settings page. With `terminal`, `docker exec -it <container> myprog manage
createsuperuser` creates the first account; `myprog manage changepassword <name>` replaces a forgotten password.
Everything after `manage` goes to Django unchanged; Django's own server (`runserver`, `testserver`) is refused, and so
are `--dry-run`, `--json` and `--yes` before `manage`. `createsuperuser` lets you skip Django's password rules (its
question "Bypass", or `DJANGO_SUPERUSER_PASSWORD` with `--noinput`); choose a long password anyway. Accounts and
sessions are kept in `/data/web.sqlite`, whose migrations run at the start of `serve` and `manage`, after a backup.

<!-- aquarium:end block web-django -->
<!-- aquarium:begin block vue -->
On the status page, a filter above the recent events narrows them by text and level as you type; the counts and the
table follow at once.

<!-- aquarium:end block vue -->
<!-- aquarium:begin block vue-app -->
The page **App** (`/app/`) shows the events by level and the newest one, and the events with the same filter. It
switches between its views without loading a new page; a link to a view, or a reload, opens that view.

<!-- aquarium:end block vue-app -->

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
| `run_finished` | info | ein Befehl endet: Exit-Code, Dauer in `ms`, Elemente `done`, `skipped` und `failed` |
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
| `migration_applied` | info | eine Datenbankmigration wurde angewendet: `database`, `version` | <!-- aquarium:block user-db --> |
| `dump_written` | info | `dump` hat CSV-Dateien geschrieben: `folder`, `tables`, `rows` | <!-- aquarium:block user-db --> |
| `reference_built` | info | die Referenzdatenbank wurde aus ihren Seeds gebaut: `rows` | <!-- aquarium:block reference-db --> |
| `reference_kept` | warning | der Dev-Container hat eine seit ihrem letzten Bau geänderte Referenzdatenbank behalten, obwohl ein Seed neuer ist; `dump --reference` sichert die Änderungen | <!-- aquarium:block reference-db --> |
| `job_started` | info | ein Job wurde gestartet, fortgesetzt oder wiederholt: `job`, `task` | <!-- aquarium:block jobs --> |
| `job_finished` | info | ein Job endete: `state`, `done`, `skipped`, `failed`, `pending`, `ms` | <!-- aquarium:block jobs --> |
| `job_item_failed` | warning | ein Element eines Jobs ist fehlgeschlagen, der Job lief weiter: `item`, `error`; unerwartete Fehler auf Stufe error mit `error_id` | <!-- aquarium:block jobs --> |
| `job_stop_requested` | info | `stop job` hat einen Job gebeten anzuhalten | <!-- aquarium:block jobs --> |
| `job_undone` | info | `undo job` hat die Dateien eines Jobs zurückgeholt: `restored`, `removed` | <!-- aquarium:block data-protection --> |
| `tool_failed` | warning | ein externes Programm ist fehlgeschlagen: `tool`, `returncode`, gekürzter `stderr`, `item` | <!-- aquarium:block tool-adapter --> |
| `backup_created` | info | eine Sicherung wurde angelegt: `backup`, `reason`, `files`, `size`, `removed` | <!-- aquarium:block backup --> |
| `backup_failed` | error | eine Sicherung ist fehlgeschlagen: `backup`, `reason`, `error` | <!-- aquarium:block backup --> |
| `backup_restored` | info | eine Sicherung wurde wiederhergestellt: `backup`, `files`, `safety_backup` | <!-- aquarium:block backup --> |
| `notification_failed` | warning | eine Benachrichtigung konnte nicht gesendet werden: `title` | <!-- aquarium:block notifications --> |
| `password_changed` | info | ein Passwort der Weboberfläche wurde gesetzt: bei Flask das eine Passwort (`replaced` sagt, ob es schon eines gab), bei Django das eines beliebigen Kontos, wo immer es gesetzt wurde (`user`) | <!-- aquarium:block web --> |
| `web_started` | info | `serve` antwortet auf `port`; `scheduler` sagt, ob die tägliche Sicherung läuft | <!-- aquarium:block web --> |
| `web_stopped` | info | `serve` endete nach `docker stop` oder Strg+C | <!-- aquarium:block web --> |
| `web_request` | info | eine Anfrage an die Weboberfläche: `method`, `path` ohne Query-String, `status`, `ms`; `/health` wird nicht protokolliert | <!-- aquarium:block web --> |
| `web_setup_code` | warning | es ist noch kein Passwort gesetzt (Flask) oder es gibt noch kein Konto (Django): `code` ist der Einmal-Code für die erste Einrichtung im Browser; gültig, bis sie erledigt ist oder das Programm neu startet; ein Fehler, wenn `log.level` Warnungen ausblendet, damit er immer erscheint | <!-- aquarium:block web --> |
| `login_succeeded` | info | ein Browser hat sich angemeldet: `client`, bei Django `user` | <!-- aquarium:block web --> |
| `login_failed` | warning | ein falsches Passwort, ein falscher Benutzername oder Einmal-Code: `client`, `form` (`login`, `setup`, `password`); jeder Fehlversuch verdoppelt die Wartezeit bis zum nächsten | <!-- aquarium:block web --> |
| `request_rejected` | warning | eine Anfrage wurde abgelehnt: `reason` (`host`: ein Hostname, der nicht in `web.allowed_hosts` steht; `csrf`: ein fehlendes oder falsches CSRF-Token), `path` | <!-- aquarium:block web --> |
| `account_created` | info | ein Konto wurde angelegt, auf der Einrichtungsseite, im Admin oder mit `manage`: `user`, `staff` | <!-- aquarium:block web-django --> |
| `web_migration_applied` | info | eine Migration von Djangos Datenbank `/data/web.sqlite` wurde angewendet: `migration` | <!-- aquarium:block web-django --> |
| `external_message` | jede | eine Meldung einer Bibliothek, mit `logger` und `msg` |

<!-- aquarium:begin block jobs -->
### Jobs

Stapelarbeit läuft als Job, gestartet mit `run <aufgabe>`. Ein Job speichert seinen Fortschritt nach je
`jobs.batch_size` Elementen. Strg+C, `docker stop` oder `stop job <id>` lassen ihn die Elemente beenden, an denen er
arbeitet, und seinen Zustand speichern; `resume job <id>` setzt später fort, `retry job <id>` wiederholt die
fehlgeschlagenen Elemente. Ein Job, dessen Prozess ohne das endete, etwa nach einem Absturz, gilt als `interrupted`;
`run` derselben Aufgabe nennt ihn. `dir job` listet die Jobs auf, `type job <id>` zeigt einen mit seinen
fehlgeschlagenen Elementen. Ein Job mit fehlgeschlagenen Elementen endet mit dem Exit-Code seines schwersten Fehlers
(`1` vor `4` vor `5`), ein angehaltener mit `130`. `compose.yaml` gibt einem anhaltenden Container 60 Sekunden.

<!-- aquarium:end block jobs -->
### Health-Check

`health` prüft, dass `/data` beschreibbar ist und die Einstellungen lesbar sind. Der Befehl gibt `healthy` aus oder
`unhealthy` mit den gescheiterten Prüfungen und endet mit `0` oder `1`; startet das Programm gar nicht, heißt die
gescheiterte Prüfung `start`. Web-Container nutzen ihn als Docker-`HEALTHCHECK`.

### Status

`status` zeigt Version, Plattform, Sprache, ob Log-Dateien an sind, und den freien Platz von `/data` und `/backups`.
Er warnt, wenn `/backups` auf derselben Platte liegt wie `/data`. `status --json` liefert dasselbe für Skripte.

<!-- aquarium:begin block web -->
### Weboberfläche

`serve` startet die Weboberfläche auf Port 8080 des Containers. Das Image führt es aus, wenn der Container keinen
Befehl bekommt; `compose.yaml` veröffentlicht den Port nur auf `127.0.0.1`. `docker stop` beendet es sauber: Es nimmt
keine Anfragen mehr an, fortgesetzte Jobs sichern ihren Stand, die tägliche Sicherung endet. Es protokolliert in der
Stufe `log.level`.

Jede Seite braucht eine Anmeldung; `/health` (für Proxys) und `/llms.txt` (für KI-Agenten) nicht. Nach falschen
Passwörtern wartet der nächste Versuch jedes Mal länger, bis zu einer Minute; ausgesperrt wird niemand. Die erste
Anmeldung wird eingerichtet, wie `web.password_setup` es festlegt: Bei `code` fragt die Seite nach dem Einmal-Code, den
das Ereignis `web_setup_code` bei jedem Start ins Container-Log schreibt, solange die Einrichtung offen ist; bei
`terminal` geht es nur mit einem Befehl im Container (unten); bei `first_visit` richtet sie der erste Besucher ein.

Die Oberfläche antwortet auf `localhost` und auf IP-Adressen. Andere Hostnamen, zum Beispiel `nas.local`, gehören in
`web.allowed_hosts` (`set web.allowed_hosts nas.local` oder `WEB_ALLOWED_HOSTS`, wirksam nach einem Neustart); eine
Anfrage mit unbekanntem Namen wird abgelehnt (`request_rejected`). Die Statusseite zeigt das System, laufende und
unterbrochene Jobs, die letzte Sicherung und die letzten Warnungen und Fehler mit ihren Fehler-IDs. Während einer
Wiederherstellung zeigt jede Seite eine Wartungsseite.

<!-- aquarium:end block web -->
<!-- aquarium:begin block web-flask -->
Die Oberfläche hat ein Passwort. Bei `terminal` setzt `docker exec -it <container> myprog edit password` das erste;
`edit password` ersetzt auch ein vergessenes Passwort, und jeder Browser, der mit dem alten angemeldet ist, wird
abgemeldet.

<!-- aquarium:end block web-flask -->
<!-- aquarium:begin block web-django -->
Die Oberfläche hat Konten. Das erste ist ein Administrator; Administratoren ändern die Einstellungen, legen Sicherungen
an und stellen sie wieder her, setzen Jobs fort und halten sie an und sehen die letzten Ereignisse und verwalten die
Konten im Admin unter `/admin/`. Alle anderen sehen die Statusseite ohne die Ereignisse, die Client-Adressen und Konten
nennen, und ändern ihr eigenes Passwort auf der Einstellungsseite. Bei `terminal` legt `docker exec -it <container>
myprog manage createsuperuser` das erste Konto an; `myprog manage changepassword <name>` ersetzt ein vergessenes
Passwort. Alles nach `manage` geht unverändert an Django; Djangos eigener Server (`runserver`, `testserver`) wird
abgelehnt, ebenso `--dry-run`, `--json` und `--yes` vor `manage`. `createsuperuser` lässt Djangos Passwortregeln
überspringen (seine Frage „Bypass“ oder `DJANGO_SUPERUSER_PASSWORD` mit `--noinput`); wählen Sie trotzdem ein langes
Passwort. Konten und Sitzungen liegen in `/data/web.sqlite`, deren Migrationen beim Start von `serve` und `manage`
laufen, nach einer Sicherung.

<!-- aquarium:end block web-django -->
<!-- aquarium:begin block vue -->
Auf der Statusseite engt ein Filter über den letzten Ereignissen diese beim Tippen nach Text und Stufe ein; Zähler
und Tabelle folgen sofort.

<!-- aquarium:end block vue -->
<!-- aquarium:begin block vue-app -->
Die Seite **App** (`/app/`) zeigt die Ereignisse nach Stufe und das neueste, und die Ereignisse mit demselben Filter.
Sie wechselt zwischen ihren Ansichten, ohne eine neue Seite zu laden; ein Link auf eine Ansicht oder ein Neuladen
öffnet diese Ansicht.

<!-- aquarium:end block vue-app -->
