# Configuration · Konfiguration

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

Which files configure the program, which settings you can change and where a value comes from.

### Files

The format of a file tells who owns it and whether an update replaces it.

| File | Content | Changed by | On update |
| --- | --- | --- | --- |
| `config/backend/app_config.yaml` | every setting with its default; the keys users may change | the developer | replaced |
| `config/backend/logging.yaml` | log format and handlers | the developer | replaced |
| `config/frontend/i18n/<language>.json` | every text users see | the developer, translators | replaced |
| `config/frontend/ui.json` | the look of the web interface: colors (light and dark), spacing, fonts as design tokens, served as `/theme.css`; the dev container shows all of them on `/styleguide` | the developer | replaced | <!-- aquarium:block web --> |
| `config/settings/user_settings.default.xml` | template of the user settings | the developer | replaced |
| `/data/settings/user_settings.xml` | your settings | the program, through `set` | never touched |
| `pyproject.toml`, `config/build/*.toml` | name, version, build | the developer | replaced |
| `data/migrations/user/*.sql` | the schema of the user database, step by step | the developer | replaced; pending steps run at the next start, after a backup | <!-- aquarium:block user-db --> |
| `data/migrations/reference/*.sql`, `data/seed/*.csv` | the reference data, built into `reference.sqlite` | the developer | replaced | <!-- aquarium:block reference-db --> |
| `/data/user.sqlite` | your data: everything the program stores for you | the program | migrated, never replaced | <!-- aquarium:block user-db --> |
| `/data/user.tinydb` | documents without a fixed structure, for example tool output | the program | never touched | <!-- aquarium:block tinydb --> |
| `/data/web/secret_key` | the generated key of the session cookies and CSRF tokens | the program, at the first start of `serve` | never touched; in backups only with `web.backup_key`, otherwise a restore keeps the current key | <!-- aquarium:block web --> |
| `/data/web/password` | the salted hash of the web password | the program, through `edit password` and the web interface | never touched; part of every backup | <!-- aquarium:block web-flask --> |
| `/data/web.sqlite` | Django's database: accounts, sessions, the admin's log | the program, through the web interface, the admin and `manage` | migrated at the next start of `serve` or `manage`, after a backup; never replaced; part of every backup | <!-- aquarium:block web-django --> |

The program manages `user_settings.xml`; change settings with `set`, not by hand. Comments in the file are not kept.
A file that cannot be read is kept as `user_settings.xml.damaged-<time>` and replaced by the template; an older file is
migrated after a copy is kept.

### Where a value comes from

Later sources win:

1. the default in `app_config.yaml`,
2. your value stored with `set`,
3. an environment variable, where one is listed below,
4. a command line option, for example `--lang`.

`set` shows the source of every value. Changes take effect with the next call; a running service reads them at its
next start.

### Settings

| Key | Type | Default | Changeable with `set` | Environment variable | Meaning |
| --- | --- | --- | --- | --- | --- |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | yes | `LOG_LEVEL` | log level of services and log files |
| `log.files` | `true`, `false` | `false` | yes | – | also write `/data/logs/app.log` and `error.log` |
| `log.file_max_bytes` | whole number, at least 1 | `10000000` | no | – | size at which a log file is rotated |
| `log.file_count` | whole number | `5` | no | – | rotated files kept per log file |
| `ui.language` | `en`, `de` | `en` | yes | – | language of messages; `--lang` overrides it for one call |
| `external_paths` | folders by name | none | no | – | folders of processed data outside the program |
| `backup.keep.last` | whole number | `3` | no | – | the newest backups the clean-up always keeps | <!-- aquarium:block backup --> |
| `backup.keep.daily` | whole number | `7` | no | – | also the newest backup of each of this many recent days | <!-- aquarium:block backup --> |
| `backup.keep.weekly` | whole number | `4` | no | – | also the newest backup of each of this many recent weeks | <!-- aquarium:block backup --> |
| `backup.keep.monthly` | whole number | `6` | no | – | also the newest backup of each of this many recent months | <!-- aquarium:block backup --> |
| `backup.exclude` | list of names | `logs`, `dumps`, `cache`, `tmp` | no | – | top-level folders of `/data` that are not backed up | <!-- aquarium:block backup --> |
| `backup.schedule.enabled` | `true`, `false` | `false` | no | – | back up every day with the scheduler of `serve` | <!-- aquarium:block backup --> |
| `backup.schedule.time` | time as `HH:MM` | `03:00` | no | – | local time (`TZ`) of the daily backup | <!-- aquarium:block backup --> |
| `backup.encrypt` | `true`, `false` | `false` | no | – | encrypt backups with the Docker secret `backup_password` | <!-- aquarium:block backup-encryption --> |
| `jobs.batch_size` | whole number, at least 1 | `20` | no | – | items per transaction; a job saves its progress after each batch | <!-- aquarium:block jobs --> |
| `jobs.workers` | whole number | `0` | no | `JOBS_WORKERS` | parallel workers; `0` means the CPU cores available to the container | <!-- aquarium:block parallel --> |
| `jobs.executor` | `thread`, `process` | `thread` | no | `JOBS_EXECUTOR` | threads for files and external programs, processes for CPU-bound work | <!-- aquarium:block parallel --> |
| `protection.originals` | absolute path | `/backups/originals` | no | – | copies of files before a job changes them, for `undo job` | <!-- aquarium:block data-protection --> |
| `tools.timeout_seconds` | whole number, at least 1 | `600` | no | – | seconds after which an external program is stopped | <!-- aquarium:block tool-adapter --> |
| `notifications.events` | list of log events | `unexpected_error`, `job_finished`, `backup_failed` | no | – | the events that send a notification | <!-- aquarium:block notifications --> |
| `notifications.timeout_seconds` | whole number, at least 1 | `30` | no | – | seconds per service, and how long the program waits for them at its end | <!-- aquarium:block notifications --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | no | – | how the first password (Flask) or the first administrator account (Django) is set: in the browser with the one-time code from the container log, only with a command in the container (docs/operations.md), or by the first visitor | <!-- aquarium:block web --> |
| `web.allowed_hosts` | host names, comma-separated | empty | yes | `WEB_ALLOWED_HOSTS` | host names the web interface answers to besides `localhost` and IP addresses, for example `nas.local` | <!-- aquarium:block web --> |
| `web.backup_key` | `true`, `false` | `false` | yes | – | backups hold `/data/web/secret_key`, which signs the logins: whoever can read such a backup could forge a login; without it a restore keeps the current key, and on a new computer everyone signs in again | <!-- aquarium:block web --> |
| `web.recent_events` | whole number, at least 1 | `200` | no | – | how many errors, and how many other warnings and job events, the status page keeps in memory; a flood of warnings never pushes an error out | <!-- aquarium:block web --> |
| `web.max_request_bytes` | whole number, at least 1 | `1000000` | no | – | the largest request body the web server accepts | <!-- aquarium:block web --> |

### External folders

A program that processes your files, for example photos on a NAS share, reads them from a folder you mount into the
container. Each such folder is listed in `external_paths` with its container path, whether the program may only read
it, and its purpose:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Commands accept paths only below `/data`, `/backups` and these folders.

### Secrets

Passwords, tokens and URLs with credentials never stand in a file of the program. The program reads each one from the
Docker secret `/run/secrets/<name>`, or from the file named in `<NAME>_FILE`; a plain environment variable `<NAME>` is
only a fallback, because `docker inspect` shows it.

| Secret | Used for |
| --- | --- |
| `backup_password` | the password of encrypted backups (`backup.encrypt`); a lost password means a lost backup | <!-- aquarium:block backup-encryption --> |
| `notification_urls` | the Apprise URLs of the notification services, one per line | <!-- aquarium:block notifications --> |
| `web_secret_key` | signs the session cookies and CSRF tokens of the web interface, at least 32 characters; without it the program generates one at the first start in `/data/web/secret_key` | <!-- aquarium:block web --> |

### Format exceptions

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `requirements*.txt` (pip),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium/SHA256SUMS` (checksums of the rule files, `sha256sum` format) and the JSON output of the
command line (`--json`). Logs are plain text in logfmt.
<!-- aquarium:begin block tinydb -->

TinyDB files keep TinyDB's own JSON format.
<!-- aquarium:end block tinydb -->
<!-- aquarium:begin block backup -->

A backup holds `manifest.json` and `SHA256SUMS`, so that it can be checked without the program (see `docs/backup.md`).
<!-- aquarium:end block backup -->

---

## Deutsch

Welche Dateien das Programm konfigurieren, welche Einstellungen Sie ändern können und woher ein Wert kommt.

### Dateien

Das Format einer Datei zeigt, wem sie gehört und ob ein Update sie ersetzt.

| Datei | Inhalt | Geändert von | Beim Update |
| --- | --- | --- | --- |
| `config/backend/app_config.yaml` | jede Einstellung mit ihrem Standardwert; die Schlüssel, die Nutzer ändern dürfen | der Entwickler | ersetzt |
| `config/backend/logging.yaml` | Log-Format und Handler | der Entwickler | ersetzt |
| `config/frontend/i18n/<language>.json` | jeder Text, den Nutzer sehen | der Entwickler, Übersetzer | ersetzt |
| `config/frontend/ui.json` | das Aussehen der Weboberfläche: Farben (hell und dunkel), Abstände, Schriften als Design-Tokens, ausgeliefert als `/theme.css`; der Dev-Container zeigt alle auf `/styleguide` | der Entwickler | ersetzt | <!-- aquarium:block web --> |
| `config/settings/user_settings.default.xml` | Vorlage der Nutzereinstellungen | der Entwickler | ersetzt |
| `/data/settings/user_settings.xml` | Ihre Einstellungen | das Programm, über `set` | nie angefasst |
| `pyproject.toml`, `config/build/*.toml` | Name, Version, Build | der Entwickler | ersetzt |
| `data/migrations/user/*.sql` | das Schema der Nutzerdatenbank, Schritt für Schritt | der Entwickler | ersetzt; offene Schritte laufen beim nächsten Start, nach einer Sicherung | <!-- aquarium:block user-db --> |
| `data/migrations/reference/*.sql`, `data/seed/*.csv` | die Referenzdaten, gebaut zu `reference.sqlite` | der Entwickler | ersetzt | <!-- aquarium:block reference-db --> |
| `/data/user.sqlite` | Ihre Daten: alles, was das Programm für Sie speichert | das Programm | migriert, nie ersetzt | <!-- aquarium:block user-db --> |
| `/data/user.tinydb` | Dokumente ohne feste Struktur, etwa Ausgaben von Werkzeugen | das Programm | nie angefasst | <!-- aquarium:block tinydb --> |
| `/data/web/secret_key` | der erzeugte Schlüssel der Sitzungs-Cookies und CSRF-Tokens | das Programm, beim ersten Start von `serve` | nie angefasst; in Sicherungen nur mit `web.backup_key`, sonst behält eine Wiederherstellung den aktuellen Schlüssel | <!-- aquarium:block web --> |
| `/data/web/password` | der gesalzene Hash des Web-Passworts | das Programm, über `edit password` und die Weboberfläche | nie angefasst; Teil jeder Sicherung | <!-- aquarium:block web-flask --> |
| `/data/web.sqlite` | Djangos Datenbank: Konten, Sitzungen, das Protokoll des Admins | das Programm, über die Weboberfläche, den Admin und `manage` | migriert beim nächsten Start von `serve` oder `manage`, nach einer Sicherung; nie ersetzt; Teil jeder Sicherung | <!-- aquarium:block web-django --> |

Das Programm verwaltet `user_settings.xml`; ändern Sie Einstellungen mit `set`, nicht von Hand. Kommentare in der Datei
bleiben nicht erhalten. Eine unlesbare Datei wird als `user_settings.xml.damaged-<time>` aufbewahrt und durch die
Vorlage ersetzt; eine ältere Datei wird migriert, nachdem eine Kopie gesichert ist.

### Woher ein Wert kommt

Spätere Quellen gewinnen:

1. der Standardwert in `app_config.yaml`,
2. Ihr mit `set` gespeicherter Wert,
3. eine Umgebungsvariable, wo unten eine genannt ist,
4. eine Option der Befehlszeile, zum Beispiel `--lang`.

`set` zeigt die Quelle jedes Werts. Änderungen wirken ab dem nächsten Aufruf; ein laufender Dienst liest sie beim
nächsten Start.

### Einstellungen

| Schlüssel | Typ | Standard | Mit `set` änderbar | Umgebungsvariable | Bedeutung |
| --- | --- | --- | --- | --- | --- |
| `log.level` | `debug`, `info`, `warning`, `error`, `critical` | `info` | ja | `LOG_LEVEL` | Log-Stufe von Diensten und Log-Dateien |
| `log.files` | `true`, `false` | `false` | ja | – | zusätzlich `/data/logs/app.log` und `error.log` schreiben |
| `log.file_max_bytes` | ganze Zahl, mindestens 1 | `10000000` | nein | – | Größe, ab der eine Log-Datei rotiert wird |
| `log.file_count` | ganze Zahl | `5` | nein | – | aufbewahrte rotierte Dateien je Log-Datei |
| `ui.language` | `en`, `de` | `en` | ja | – | Sprache der Meldungen; `--lang` überschreibt sie für einen Aufruf |
| `external_paths` | Ordner nach Name | keine | nein | – | Ordner mit verarbeiteten Daten außerhalb des Programms |
| `backup.keep.last` | ganze Zahl | `3` | nein | – | die neuesten Sicherungen, die das Aufräumen immer behält | <!-- aquarium:block backup --> |
| `backup.keep.daily` | ganze Zahl | `7` | nein | – | zusätzlich die neueste Sicherung jedes dieser letzten Tage | <!-- aquarium:block backup --> |
| `backup.keep.weekly` | ganze Zahl | `4` | nein | – | zusätzlich die neueste Sicherung jeder dieser letzten Wochen | <!-- aquarium:block backup --> |
| `backup.keep.monthly` | ganze Zahl | `6` | nein | – | zusätzlich die neueste Sicherung jedes dieser letzten Monate | <!-- aquarium:block backup --> |
| `backup.exclude` | Liste von Namen | `logs`, `dumps`, `cache`, `tmp` | nein | – | Ordner der obersten Ebene von `/data`, die nicht gesichert werden | <!-- aquarium:block backup --> |
| `backup.schedule.enabled` | `true`, `false` | `false` | nein | – | täglich mit dem Zeitplaner von `serve` sichern | <!-- aquarium:block backup --> |
| `backup.schedule.time` | Uhrzeit als `HH:MM` | `03:00` | nein | – | Ortszeit (`TZ`) der täglichen Sicherung | <!-- aquarium:block backup --> |
| `backup.encrypt` | `true`, `false` | `false` | nein | – | Sicherungen mit dem Docker-Secret `backup_password` verschlüsseln | <!-- aquarium:block backup-encryption --> |
| `jobs.batch_size` | ganze Zahl, mindestens 1 | `20` | nein | – | Elemente je Transaktion; ein Job speichert seinen Fortschritt nach jedem Stapel | <!-- aquarium:block jobs --> |
| `jobs.workers` | ganze Zahl | `0` | nein | `JOBS_WORKERS` | parallele Worker; `0` heißt so viele, wie der Container CPU-Kerne hat | <!-- aquarium:block parallel --> |
| `jobs.executor` | `thread`, `process` | `thread` | nein | `JOBS_EXECUTOR` | Threads für Dateien und externe Programme, Prozesse für rechenlastige Arbeit | <!-- aquarium:block parallel --> |
| `protection.originals` | absoluter Pfad | `/backups/originals` | nein | – | Kopien von Dateien, bevor ein Job sie ändert, für `undo job` | <!-- aquarium:block data-protection --> |
| `tools.timeout_seconds` | ganze Zahl, mindestens 1 | `600` | nein | – | Sekunden, nach denen ein externes Programm beendet wird | <!-- aquarium:block tool-adapter --> |
| `notifications.events` | Liste von Log-Ereignissen | `unexpected_error`, `job_finished`, `backup_failed` | nein | – | die Ereignisse, die eine Benachrichtigung senden | <!-- aquarium:block notifications --> |
| `notifications.timeout_seconds` | ganze Zahl, mindestens 1 | `30` | nein | – | Sekunden je Dienst, und wie lange das Programm am Ende auf sie wartet | <!-- aquarium:block notifications --> |
| `web.password_setup` | `code`, `terminal`, `first_visit` | `code` | nein | – | wie das erste Passwort (Flask) oder das erste Administratorkonto (Django) eingerichtet wird: im Browser mit dem Einmal-Code aus dem Container-Log, nur mit einem Befehl im Container (docs/operations.md) oder vom ersten Besucher | <!-- aquarium:block web --> |
| `web.allowed_hosts` | Hostnamen, durch Kommas getrennt | leer | ja | `WEB_ALLOWED_HOSTS` | Hostnamen, auf die die Weboberfläche außer `localhost` und IP-Adressen antwortet, zum Beispiel `nas.local` | <!-- aquarium:block web --> |
| `web.backup_key` | `true`, `false` | `false` | ja | – | Sicherungen enthalten `/data/web/secret_key`, der die Anmeldungen signiert: Wer eine solche Sicherung lesen kann, könnte eine Anmeldung fälschen; ohne ihn behält eine Wiederherstellung den aktuellen Schlüssel, und auf einem neuen Rechner melden sich alle neu an | <!-- aquarium:block web --> |
| `web.recent_events` | ganze Zahl, mindestens 1 | `200` | nein | – | wie viele Fehler und wie viele andere Warnungen und Job-Ereignisse die Statusseite im Speicher hält; eine Flut von Warnungen verdrängt nie einen Fehler | <!-- aquarium:block web --> |
| `web.max_request_bytes` | ganze Zahl, mindestens 1 | `1000000` | nein | – | der größte Anfragekörper, den der Webserver annimmt | <!-- aquarium:block web --> |

### Externe Ordner

Ein Programm, das Ihre Dateien verarbeitet, etwa Fotos auf einer NAS-Freigabe, liest sie aus einem Ordner, den Sie in
den Container einhängen. Jeder solche Ordner steht in `external_paths` mit seinem Pfad im Container, ob das Programm
ihn nur lesen darf, und seinem Zweck:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Befehle nehmen Pfade nur unter `/data`, `/backups` und diesen Ordnern an.

### Secrets

Passwörter, Tokens und URLs mit Zugangsdaten stehen nie in einer Datei des Programms. Das Programm liest jedes aus dem
Docker-Secret `/run/secrets/<name>` oder aus der Datei, die `<NAME>_FILE` nennt; eine einfache Umgebungsvariable
`<NAME>` ist nur ein Notbehelf, weil `docker inspect` sie zeigt.

| Secret | Wofür |
| --- | --- |
| `backup_password` | das Passwort verschlüsselter Sicherungen (`backup.encrypt`); ein verlorenes Passwort heißt eine verlorene Sicherung | <!-- aquarium:block backup-encryption --> |
| `notification_urls` | die Apprise-URLs der Benachrichtigungsdienste, eine je Zeile | <!-- aquarium:block notifications --> |
| `web_secret_key` | signiert die Sitzungs-Cookies und CSRF-Tokens der Weboberfläche, mindestens 32 Zeichen; fehlt es, erzeugt das Programm beim ersten Start einen in `/data/web/secret_key` | <!-- aquarium:block web --> |

### Formatausnahmen

Andere Formate als TOML, YAML, JSON, XML und CSV kommen nur vor, wo ein Werkzeug sie verlangt: `requirements*.txt`
(pip), `compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, die SPDX-SBOM,
`.agents/skills/aquarium/SHA256SUMS` (Prüfsummen der Regeldateien, Format von `sha256sum`) und die JSON-Ausgabe der
Befehlszeile (`--json`). Logs sind Klartext im logfmt-Format.
<!-- aquarium:begin block tinydb -->

TinyDB-Dateien behalten das eigene JSON-Format von TinyDB.
<!-- aquarium:end block tinydb -->
<!-- aquarium:begin block backup -->

Eine Sicherung enthält `manifest.json` und `SHA256SUMS`, damit sie ohne das Programm geprüft werden kann (siehe
`docs/backup.md`).
<!-- aquarium:end block backup -->
