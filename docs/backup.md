# Backup · Sicherung

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

How the program backs up its data, how to check and restore a backup, and how to keep backups safe.

### What a backup contains

Everything the program owns on `/data`, except logs, caches and temporary files (`backup.exclude`): the databases as a
consistent snapshot, also while the program writes, the settings, and any other file the program keeps there. A file
that disappears while the backup runs is left out. Not included: Docker secrets, the shipped reference database, and
data in external folders or databases.

### Commands

| Command | What it does |
| --- | --- |
| `backup` | creates an archive in `/backups` and removes older ones according to `backup.keep` |
| `dir backup` | lists the archives, newest first |
| `verify <name>` | checks every file of an archive against its checksums; exit code `5` if anything does not match |
| `restore <name>` | shows what the archive brings back, asks, backs up the current state, then replaces the data |

`restore` checks the whole archive before it changes anything, never removes the archive it restores, and refuses
archives of a newer program version (exit code `6`); an older archive is migrated after the restore. These commands
work on data of any version, so that an older program can roll back after a failed update. If the program is stopped
while it switches the data over, its next start puts the data back as it was.
<!-- aquarium:begin block user-db -->

The program also backs up before every database migration.
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block jobs -->

A restore is refused while a job runs (exit code `7`), and no job starts while a restore runs.
<!-- aquarium:end block jobs -->

### The archive

An archive is named `<program>-<version>-backup-<UTC time>.tar.gz`. It contains `manifest.json` with program,
version, time, reason and the schema version of every database, `SHA256SUMS`, and the files below `data/`. You can
check it without the program:

```text
mkdir check && tar -xzf myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz -C check && cd check && sha256sum -c SHA256SUMS
```

### Where backups go

Backups go to the volume `/backups`. Put it on another disk, a NAS share or S3: a backup on the same disk as the data
is lost with that disk. `status` and `dir backup` warn when both volumes are on the same disk.

### Schedule and clean-up

A web container backs up every day at `backup.schedule.time` once `backup.schedule.enabled` is `true`. A CLI container
runs only per call, so the host starts the backup, for example with cron:

```text
0 3 * * * docker compose -f /path/to/compose.yaml run --rm app backup
```

After each backup the clean-up keeps the newest `backup.keep.last` archives and, for each of the most recent `daily`
days, `weekly` weeks and `monthly` months that have a backup, the newest one of it. Times in file names are UTC; `dir
backup` shows them in local time (`TZ`).

Besides the archives, `/backups` holds the copies of files a job changed (`protection.originals`, for `undo job`) and,
while a backup runs, its staging folder. Neither is removed by the clean-up; delete old copies of originals by hand
once you no longer need to undo those jobs.
<!-- aquarium:begin block backup-encryption -->

### Encryption

With `backup.encrypt: true` the program encrypts every archive with AES-256-GCM; the file name ends in `.enc`. The
password comes from the Docker secret `backup_password`. `verify` and `restore` need the password the archive was made
with: after changing the secret, older archives need the old password. **A lost password means a lost backup**: keep
it outside the program, for example in a password manager. An encrypted archive can be checked only with the
program.
<!-- aquarium:end block backup-encryption -->

### External data

The backup covers only the program's own data. Data in external folders or databases needs a backup of its own,
through the external system or through the program; the plan records which one.

---

## Deutsch

Wie das Programm seine Daten sichert, wie man eine Sicherung prüft und wiederherstellt und wie Sicherungen sicher
bleiben.

### Was eine Sicherung enthält

Alles, was dem Programm auf `/data` gehört, außer Logs, Caches und temporären Dateien (`backup.exclude`): die
Datenbanken als konsistente Momentaufnahme, auch während das Programm schreibt, die Einstellungen und jede andere
Datei, die das Programm dort hält. Eine Datei, die während der Sicherung verschwindet, fehlt darin. Nicht enthalten:
Docker-Secrets, die mitgelieferte Referenzdatenbank und Daten in externen Ordnern oder Datenbanken.

### Befehle

| Befehl | Was er tut |
| --- | --- |
| `backup` | legt ein Archiv in `/backups` an und entfernt ältere nach `backup.keep` |
| `dir backup` | listet die Archive auf, die neuesten zuerst |
| `verify <name>` | prüft jede Datei eines Archivs gegen ihre Prüfsummen; Exit-Code `5`, wenn etwas nicht passt |
| `restore <name>` | zeigt, was das Archiv zurückholt, fragt nach, sichert den jetzigen Stand und ersetzt dann die Daten |

`restore` prüft das ganze Archiv, bevor es etwas ändert, entfernt nie das Archiv, das es wiederherstellt, und weist
Archive einer neueren Programmversion ab (Exit-Code `6`); ein älteres Archiv wird nach der Wiederherstellung migriert.
Diese Befehle arbeiten mit Daten jeder Version, damit ein älteres Programm nach einem missglückten Update zurückrollen
kann. Wird das Programm angehalten, während es die Daten umschaltet, bringt sein nächster Start die Daten zurück.
<!-- aquarium:begin block user-db -->

Das Programm sichert auch vor jeder Datenbankmigration.
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block jobs -->

Eine Wiederherstellung wird abgewiesen, solange ein Job läuft (Exit-Code `7`), und kein Job startet, solange eine
Wiederherstellung läuft.
<!-- aquarium:end block jobs -->

### Das Archiv

Ein Archiv heißt `<programm>-<version>-backup-<UTC-Zeit>.tar.gz`. Es enthält `manifest.json` mit Programm, Version,
Zeit, Anlass und der Schemaversion jeder Datenbank, `SHA256SUMS` und die Dateien unter `data/`. Sie können es ohne das
Programm prüfen:

```text
mkdir check && tar -xzf myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz -C check && cd check && sha256sum -c SHA256SUMS
```

### Wohin Sicherungen gehen

Sicherungen kommen auf das Volume `/backups`. Legen Sie es auf eine andere Platte, eine NAS-Freigabe oder S3: Eine
Sicherung auf derselben Platte wie die Daten geht mit dieser Platte verloren. `status` und `dir backup` warnen, wenn
beide Volumes auf derselben Platte liegen.

### Zeitplan und Aufräumen

Ein Web-Container sichert jeden Tag um `backup.schedule.time`, sobald `backup.schedule.enabled` auf `true` steht. Ein
CLI-Container läuft nur je Aufruf, deshalb startet der Rechner die Sicherung, zum Beispiel mit cron:

```text
0 3 * * * docker compose -f /path/to/compose.yaml run --rm app backup
```

Nach jeder Sicherung behält das Aufräumen die neuesten `backup.keep.last` Archive und für jeden der letzten `daily`
Tage, `weekly` Wochen und `monthly` Monate, die eine Sicherung haben, deren neueste. Zeiten in Dateinamen sind UTC;
`dir backup` zeigt sie in Ortszeit (`TZ`).

Neben den Archiven liegen in `/backups` die Kopien von Dateien, die ein Job geändert hat (`protection.originals`, für
`undo job`), und, während eine Sicherung läuft, ihr Arbeitsordner. Das Aufräumen entfernt beides nicht; löschen Sie
alte Kopien von Originalen von Hand, sobald Sie diese Jobs nicht mehr rückgängig machen müssen.
<!-- aquarium:begin block backup-encryption -->

### Verschlüsselung

Mit `backup.encrypt: true` verschlüsselt das Programm jedes Archiv mit AES-256-GCM; der Dateiname endet auf `.enc`.
Das Passwort kommt aus dem Docker-Secret `backup_password`. `verify` und `restore` brauchen das Passwort, mit dem das
Archiv angelegt wurde: Nach einer Änderung des Secrets brauchen ältere Archive das alte Passwort. **Ein verlorenes
Passwort heißt eine verlorene Sicherung**: Bewahren Sie es außerhalb des Programms auf, etwa in einem Passwortmanager.
Ein verschlüsseltes Archiv lässt sich nur mit dem Programm prüfen.
<!-- aquarium:end block backup-encryption -->

### Externe Daten

Die Sicherung umfasst nur die eigenen Daten des Programms. Daten in externen Ordnern oder Datenbanken brauchen eine
eigene Sicherung, über das externe System oder über das Programm; der Plan hält fest, welche.
