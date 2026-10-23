# Data · Daten

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

Where the program keeps its data, how its databases are built and changed, and how to get the data out.

### Inside and outside

The program keeps its own data on the volume `/data`: settings, databases, documents and, if switched on, log files.
The data it processes, for example photos or documents, stays where it is: in a folder you mount and list in
`external_paths`, or in an external database. Backups go to the separate volume `/backups`.
<!-- aquarium:begin block user-db -->

### Databases

| File | Content | Access |
| --- | --- | --- |
| `/data/user.sqlite` | everything the program creates for you | read and write |
| `/app/data/reference.sqlite` | data shipped with the program, for example mappings and master data | read only |

The user database attaches the reference database as `reference`, so that one query can join both. An update replaces
the reference database completely and never touches the user database except for pending migrations.

#### Tables

| Table | Database | Content |
| --- | --- | --- |
| `job` | user | a job: its task, arguments and status | <!-- aquarium:block jobs --> |
| `job_item` | user | an item of a job with its state and, if it failed, its error | <!-- aquarium:block jobs --> |
| `undo_change` | user | a file a job changed, the copy of its original and what the job left | <!-- aquarium:block data-protection --> |
| `media_type` | reference | sample reference data: file extensions and their media types | <!-- aquarium:block reference-db --> |
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block web-django -->

### Django's database

`/data/web.sqlite` belongs to the web interface: the accounts (`web_account`), their groups and permissions, the
sessions and the admin's log. Django's migrations keep it up to date at the start of `serve` and `manage`, after a
backup. The program's own tables stay in the user database; the admin reads the reference data through a router.
<!-- aquarium:end block web-django -->
<!-- aquarium:begin block jobs -->

```mermaid
erDiagram
    job ||--o{ job_item : "has"
    job {
        integer id
        text task
        text status
    }
    job_item {
        integer id
        text item
        text state
    }
```
<!-- aquarium:end block jobs -->
<!-- aquarium:begin block data-protection -->

```mermaid
erDiagram
    job ||--o{ undo_change : "records"
    undo_change {
        integer id
        text path
        text original
        text result
    }
```
<!-- aquarium:end block data-protection -->
<!-- aquarium:begin block user-db -->

### Migrations

The schema of a database changes in numbered steps, `data/migrations/user/0001_<name>.sql` and so on. The database
records its step in `PRAGMA user_version`. At every start the program applies the steps it has not applied yet, each
in one transaction, and, with the `backup` block, after a backup of the data. A database from a newer program version
is refused with exit code `6`: update the program, or restore an older backup with `restore`, which works on any
version. Numbers may have gaps, for example after a building block was removed; a block added back later gets new
numbers after the last one.

### Dumps

`dump` writes every table as a CSV file to a new folder below `/data/dumps`, for spreadsheets and other tools: UTF-8
with a byte order mark, commas, a header row. An empty field is NULL. All tables come from one consistent read. A dump
is an export; a backup is the complete state for restoring.
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block reference-db -->

### Reference data

The reference data lives in the repository as CSV files in `data/seed/`, one per table, and the schema as migrations
in `data/migrations/reference/`. The image build turns them into `reference.sqlite`; the file is never committed. In
the dev container the program builds it when it is missing or older than a seed, unless the database was changed
directly since its last build: then it keeps the database and warns (`reference_kept`). To change reference data,
change the CSV file, or change the database directly and write it back with `dump --reference`; then commit the CSV
files.
<!-- aquarium:end block reference-db -->
<!-- aquarium:begin block tinydb -->

### Documents

Data without a fixed structure, for example the raw output of a tool, lives in `/data/user.tinydb`, a TinyDB file.
Everything with a known structure belongs in the user database. Shipped documents are read from
`data/seed/reference.tinydb` and never changed. Writes take a lock, so that processes sharing the volume never lose
an update.
<!-- aquarium:end block tinydb -->

---

## Deutsch

Wo das Programm seine Daten hält, wie seine Datenbanken entstehen und sich ändern, und wie man die Daten herausholt.

### Drinnen und draußen

Das Programm hält seine eigenen Daten auf dem Volume `/data`: Einstellungen, Datenbanken, Dokumente und, wenn
eingeschaltet, Log-Dateien. Die Daten, die es verarbeitet, etwa Fotos oder Dokumente, bleiben, wo sie sind: in einem
Ordner, den Sie einbinden und in `external_paths` eintragen, oder in einer externen Datenbank. Sicherungen kommen auf
das eigene Volume `/backups`.
<!-- aquarium:begin block user-db -->

### Datenbanken

| Datei | Inhalt | Zugriff |
| --- | --- | --- |
| `/data/user.sqlite` | alles, was das Programm für Sie anlegt | lesen und schreiben |
| `/app/data/reference.sqlite` | Daten, die das Programm mitbringt, etwa Zuordnungen und Stammdaten | nur lesen |

Die Nutzerdatenbank bindet die Referenzdatenbank als `reference` an, sodass eine Abfrage beide verbinden kann. Ein
Update ersetzt die Referenzdatenbank vollständig und fasst die Nutzerdatenbank nur für offene Migrationen an.

#### Tabellen

| Tabelle | Datenbank | Inhalt |
| --- | --- | --- |
| `job` | Nutzer | ein Job: seine Aufgabe, Argumente und sein Status | <!-- aquarium:block jobs --> |
| `job_item` | Nutzer | ein Element eines Jobs mit seinem Zustand und, wenn es fehlschlug, seinem Fehler | <!-- aquarium:block jobs --> |
| `undo_change` | Nutzer | eine Datei, die ein Job geändert hat, die Kopie ihres Originals und was der Job hinterließ | <!-- aquarium:block data-protection --> |
| `media_type` | Referenz | Beispiel-Referenzdaten: Dateiendungen und ihre Medientypen | <!-- aquarium:block reference-db --> |
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block web-django -->

### Djangos Datenbank

`/data/web.sqlite` gehört zur Weboberfläche: die Konten (`web_account`), ihre Gruppen und Rechte, die Sitzungen und
das Protokoll des Admins. Djangos Migrationen halten sie beim Start von `serve` und `manage` aktuell, nach einer
Sicherung. Die eigenen Tabellen des Programms bleiben in der Nutzerdatenbank; der Admin liest die Referenzdaten über
einen Router.
<!-- aquarium:end block web-django -->
<!-- aquarium:begin block jobs -->

```mermaid
erDiagram
    job ||--o{ job_item : "has"
    job {
        integer id
        text task
        text status
    }
    job_item {
        integer id
        text item
        text state
    }
```
<!-- aquarium:end block jobs -->
<!-- aquarium:begin block data-protection -->

```mermaid
erDiagram
    job ||--o{ undo_change : "records"
    undo_change {
        integer id
        text path
        text original
        text result
    }
```
<!-- aquarium:end block data-protection -->
<!-- aquarium:begin block user-db -->

### Migrationen

Das Schema einer Datenbank ändert sich in nummerierten Schritten, `data/migrations/user/0001_<name>.sql` und so weiter.
Die Datenbank vermerkt ihren Schritt in `PRAGMA user_version`. Bei jedem Start wendet das Programm die Schritte an,
die noch fehlen, jeden in einer Transaktion, und mit dem Baustein `backup` nach einer Sicherung der Daten. Eine
Datenbank einer neueren Programmversion wird mit Exit-Code `6` abgewiesen: Aktualisieren Sie das Programm oder stellen
Sie mit `restore`, das mit jeder Version arbeitet, eine ältere Sicherung wieder her. Die Nummern dürfen Lücken haben,
etwa nachdem ein Baustein entfernt wurde; ein später wieder aufgenommener Baustein bekommt neue Nummern nach der
letzten.

### Dumps

`dump` schreibt jede Tabelle als CSV-Datei in einen neuen Ordner unter `/data/dumps`, für Tabellenkalkulationen und
andere Werkzeuge: UTF-8 mit Byte Order Mark, Kommas, eine Kopfzeile. Ein leeres Feld ist NULL. Alle Tabellen stammen
aus einem einzigen konsistenten Lesevorgang. Ein Dump ist ein Export; eine Sicherung ist der vollständige Zustand zum
Wiederherstellen.
<!-- aquarium:end block user-db -->
<!-- aquarium:begin block reference-db -->

### Referenzdaten

Die Referenzdaten liegen im Repository als CSV-Dateien in `data/seed/`, eine je Tabelle, das Schema als Migrationen
in `data/migrations/reference/`. Der Image-Build macht daraus `reference.sqlite`; die Datei wird nie committet. Im
Dev-Container baut das Programm sie, wenn sie fehlt oder älter ist als ein Seed, außer die Datenbank wurde seit ihrem
letzten Bau direkt geändert: Dann behält es die Datenbank und warnt (`reference_kept`). Um Referenzdaten zu ändern,
ändern Sie die CSV-Datei, oder Sie ändern die Datenbank direkt und schreiben sie mit `dump --reference` zurück; dann
committen Sie die CSV-Dateien.
<!-- aquarium:end block reference-db -->
<!-- aquarium:begin block tinydb -->

### Dokumente

Daten ohne feste Struktur, etwa die Rohausgabe eines Werkzeugs, liegen in `/data/user.tinydb`, einer TinyDB-Datei.
Alles mit bekannter Struktur gehört in die Nutzerdatenbank. Mitgelieferte Dokumente werden aus
`data/seed/reference.tinydb` gelesen und nie geändert. Schreibzugriffe nehmen eine Sperre, sodass Prozesse, die sich
das Volume teilen, nie eine Änderung verlieren.
<!-- aquarium:end block tinydb -->
