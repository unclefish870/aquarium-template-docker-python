<h1 align="center">
  <img src=".github/readme/aquarium-banner.png" alt="Aquarium. We build the tank. You bring the fish." width="100%">
</h1>

<p align="center"><a href="README.md">English</a> · <b>Deutsch</b></p>

<p align="center">
  Ein GitHub-Template für mittelgroße, selbst gehostete Python-Apps, die rund um die Uhr in einem Docker-Container
laufen.<br>
  Dein KI-Agent baut das Programm. Aquarium bringt einen getesteten Kern und die Regeln, um darauf zu bauen.
</p>

<p align="center">
  <a href="https://github.com/unclefish870/aquarium-template-docker-python/actions/workflows/ci.yml"><img src="https://github.com/unclefish870/aquarium-template-docker-python/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/unclefish870/aquarium-template-docker-python/releases"><img src="https://img.shields.io/github/v/release/unclefish870/aquarium-template-docker-python" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.15-3776ab" alt="Python 3.15">
  <img src="https://img.shields.io/badge/django-6.1-0c4b33" alt="Django 6.1">
  <img src="https://img.shields.io/badge/vue-3-42b883" alt="Vue 3">
  <img src="https://img.shields.io/badge/linux-x86--64%20%7C%20ARM64-555555" alt="Linux on x86-64 and ARM64">
</p>

<p align="center">
  <a href="#schnellstart">Schnellstart</a> ·
  <a href="#was-du-bekommst">Was du bekommst</a> ·
  <a href="#aquarium-core">Aquarium Core</a> ·
  <a href="#die-aquarium-cli">Die CLI</a> ·
  <a href="#gebaut-für-ki-agenten">Für KI-Agenten</a> ·
  <a href="#tech-stack">Tech-Stack</a> ·
  <a href="#faq">FAQ</a>
</p>

Aquarium ist ein Ausgangspunkt für Programme, die bleiben sollen: eine vollständige Web-App mit Kommandozeile und API,
die in einem Container auf deinem Heimserver oder NAS läuft. Es liefert den Teil darunter: Prozesse, die überwacht
werden, Daten, die gesichert werden, Caches und Logs, die in ihren Grenzen bleiben, und einen Build, den du
wiederholen kannst.

Es ist für mittelgroße Programme gemacht, die in einem Container laufen, auf Wunsch mit einem Datenbank-Container
daneben. Ein Archiv für Rechnungen und Belege, ein Werkzeug für eine Foto- oder Mediensammlung, ein Inventar für dein
Zuhause oder dein Netzwerk, ein Sammler, der Messwerte nach Zeitplan holt und als Diagramme zeigt: Das sind nur
Beispiele, und es ist Raum für viele weitere Ideen.

Für eine kleine App, etwa ein einfaches Notizbuch oder einen Kalender, kann dieser Stack mehr sein, als sie braucht.
Dafür ist eine kleine Version namens Cove geplant. Und wo dieser Stack zu klein sein könnte, weil die Arbeit eine GPU,
einen Cache-Server oder Datenbankserver in eigenen Containern oder andere Spezialisten braucht, ist eine größere
namens Atoll geplant.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/aquarium-status-dark.png">
    <img src=".github/readme/aquarium-status-light.png" alt="Die Statusseite: Kerne, Web-Worker, Speicher, der Notbetrieb, drei laufende Jobs mit ihrem Fortschritt und die Volumes" width="100%">
  </picture>
</p>
<p align="center"><sub>Die Statusseite des Templates ab Werk, gefüllt mit Beispieldaten.</sub></p>

## Warum Aquarium?

Eine App einmal zum Laufen zu bringen ist der leichte Teil. Sie über Jahre auf einem Heimserver am Laufen zu halten
ist der Teil, der Ingenieursarbeit braucht.

KI-Agenten schreiben guten Code, aber sie können keine Gedanken lesen. Was niemand verlangt, wird nicht gebaut. Bei
einem Feature merkst du das sofort, der Agent behebt es, und alles ist gut. Im Kern eines Containers, der rund um die
Uhr läuft, merkst du es Wochen später: Temporäre Dateien häufen sich, der Speicher wächst, Dateien verwaisen, ein
fester Worker erledigt alles, oder das System drosselt den Container.

Aquarium kümmert sich einmal um diesen Teil. Es liefert einen getesteten Kern für genau diese Art von Programm,
zusammen mit einem Regelwerk, das deinem Agenten sagt, wie er darauf baut. Deine Zeit und deine Tokens fließen in dein
Programm, nicht in seinen Unterbau.

> Du könntest dieses Fundament mit deinem Agenten selbst bauen. Der Punkt ist: Du musst es nicht.

Was ein Container braucht, der über Jahre läuft, und wo Aquarium es hat:

| Ein Container im Dauerbetrieb braucht | Aquarium bringt | Mehr dazu |
| --- | --- | --- |
| einen Stack, der von Sitzung zu Sitzung gleich bleibt | ein Werkzeug je Zweck mit einer Einsatzregel, eine Liste gesperrter Werkzeuge, die nennt, was stattdessen zu nehmen ist, und feste Regeln für das, was der Stack nicht abdeckt | [Tech-Stack](#tech-stack) |
| Prozesse, die einen Absturz oder einen Hänger überstehen | Aquarium Core überwacht jeden Prozess, beendet einen, der hängt, und schickt seine Anfrage erneut | [Aquarium Core](#aquarium-core) |
| Daten, die nicht endlos wachsen | jeder interne Speicher hat eine Grenze und eine Bereinigung, und ein Test lehnt eine Tabelle ohne Grenze ab | [docs/data.md](docs/data.md) |
| eine Anpassung an die Maschine, auf der er läuft | Aquarium Core passt Web-Worker, Jobs und Caches an die Kerne und den Speicher an, jede Sekunde | [docs/operations.md](docs/operations.md#capacity-and-memory) |
| mehr als einen Zugang | eine Web-App, eine CLI, eine HTTP-API und auf Wunsch MCP für KI-Agenten, alles aus einem Befehlskatalog | [Die Aquarium CLI](#die-aquarium-cli) |
| Updates, die sich zurücknehmen lassen | eine Sicherung vor jedem Update; eine fehlgeschlagene Migration stellt die Daten wieder her | [docs/operations.md](docs/operations.md#updates) |
| einen Build, den du wiederholen kannst | jede Datei mit ihrer Prüfsumme festgelegt, neue Versionen warten 5 Tage, der Container lädt nie etwas herunter | [docs/build.md](docs/build.md) |
| einen Weg zu wissen, dass es noch funktioniert | Gates bei jedem Commit, jedem Schritt und jedem Meilenstein, bis hin zu Mutationstests | [Gezeigt, nicht behauptet](#gezeigt-nicht-behauptet) |

## Was du bekommst

Aquarium bringt den Rahmen, den jedes solche Programm braucht. Dein Programm ist das, was du darin baust.

**Immer dabei**

- **Eine Web-App** mit einer Statusseite, die die letzten 24 Stunden zeigt, mit Jobs, Zeitplänen, Sicherungen,
  Benutzern und Rollen, Einstellungen, Ereignissen, einem Audit-Log und Metriken. Hell und dunkel, Englisch und
  Deutsch, und eine Befehlspalette auf Strg+K.
- **Die Aquarium CLI und ihre Shell.** Jede Funktion des Programms ist ein Befehl, mit `--json` und `--dry-run`.
- **Eine HTTP-API** mit einem OpenAPI-Dokument, erzeugt aus denselben Befehlen.
- **Jobs und Zeitpläne.** Eine Warteschlange, jeder Job in einem eigenen Prozess, Stapelarbeit, die anhalten und
  weitermachen kann.
- **Sichern und Wiederherstellen.** Signierte Archive, eine Prüfung für jedes Archiv, eine Wiederherstellung, für die
  das Programm nicht angehalten werden muss, und eine Sicherung vor jedem Update.
- **Uploads und Downloads.** Uploads kommen in Stücken und setzen nach einer Unterbrechung fort, Downloads werden
  gestreamt, und jede Liste lässt sich als CSV exportieren.
- **Benutzer und Anmeldung.** Drei feste Rollen und eigene Rollen, dazu ein Anmeldeschutz, der Angreifer ausbremst,
  statt Menschen auszusperren.
- **Benachrichtigungen** an ntfy, Gotify, E-Mail, Telegram, Matrix und weitere Dienste.
- **Logs mit Fehler-IDs, eine Ereignistabelle und `/metrics`** in dem Format, das Prometheus liest.

**Bausteine**

Sie werden ausgeliefert und getestet wie der Rest, und sie werden beim Planen festgelegt: Nach einigen fragt dein
Agent, andere ergeben sich aus dem, was dein Programm braucht. Ein Befehl entfernt einen Baustein, den das Programm
nicht nutzt, mit seinem Code, seinen Tests, Paketen und Texten.

| Baustein | Was er bringt |
| --- | --- |
| `two-factor` | Anmeldung mit einem zweiten Faktor aus einer Authenticator-App, mit Wiederherstellungscodes |
| `backup-encryption` | Sicherungen, die mit einem Passwort verschlüsselt sind |
| `external-access` | andere Programme erreichen deines von außen: Zugriffstoken, OAuth-Clients, MCP für KI-Agenten, eine API-Referenz |
| `external-connections` | dein Programm ruft andere Dienste auf und meldet ihnen über Webhooks, wenn etwas geschehen ist |
| `external-db` | Arbeitsdaten in einer externen Datenbank, zum Beispiel PostgreSQL in einem eigenen Container |
| `installable-app` | die Web-App lässt sich aus dem Browser installieren, mit eigenem Icon und Fenster |
| `feedback` | ein Ton, eine gesprochene Meldung oder eine Systembenachrichtigung, wenn einer deiner Jobs fertig ist |
| `dashboard` | eine Ansicht, deren Kacheln jeder Benutzer anordnet und in der Größe ändert |
| `sortable` | eine Liste, deren Reihenfolge der Benutzer bestimmt, durch Ziehen oder mit der Tastatur |
| `panes` | zwei Bereiche nebeneinander, deren Größe der Benutzer ändert |

**Ab Werk unterstützt**

| | Heute | Kommt |
| --- | --- | --- |
| Externe Datenbanken, über das Gateway für relationale Datenbanken | PostgreSQL | weitere Datenbanken sind geplant |
| Speicher für Arbeitsdateien, über das Datei-Gateway | lokale Ordner und eingebundene Freigaben, etwa eine NAS-Freigabe | weitere Arten von Speicher sind geplant |

Diese Liste ist keine Grenze. Eine Datenbank oder eine Art von Speicher, die nicht darauf steht, lässt sich als Adapter
hinter ihrem Gateway ergänzen, nach festen Regeln und mit denselben Contract-Tests.

<table>
  <tr>
    <td width="50%"><img src=".github/readme/aquarium-charts.png" alt="Diagramme der letzten 24 Stunden: Speicher, Jobs und Anfragen"><br><sub>Die letzten 24 Stunden: Speicher, Jobs und Anfragen</sub></td>
    <td width="50%"><img src=".github/readme/aquarium-jobs.png" alt="Die Liste der Jobs im dunklen Schema, mit den Jobs des letzten Tages auf ihren Plätzen"><br><sub>Jobs, mit dem letzten Tag auf seinen Plätzen</sub></td>
  </tr>
  <tr>
    <td><img src=".github/readme/aquarium-palette.png" alt="Die Befehlspalette im dunklen Schema, die nach back sucht und Ansichten und Befehle anbietet"><br><sub>Die Befehlspalette auf Strg+K</sub></td>
    <td align="center"><img src=".github/readme/aquarium-phone.png" alt="Die Statusseite auf einem Handy" width="42%"><br><sub>Dieselbe App auf einem Handy</sub></td>
  </tr>
</table>

<sub>Alle Bilder zeigen das Template ab Werk, in seinem Standard-Aussehen, gefüllt mit Beispieldaten.</sub>

## Was feststeht und was dir gehört

Aquarium ist ein Fundament, kein fertiges Programm. Die Seiten, die es mitbringt, etwa Status, Jobs und Sicherungen,
sind der Rahmen um dein Programm. Was das Programm tut und wie es aussieht, liegt bei dir.

- **Deine Funktionen.** Jeder Bereich deines Programms wird ein Modul mit eigener Logik, eigenen Daten und eigenen
  Ansichten. Jede Funktion, die du ergänzt, ist zugleich ein Befehl, ein API-Endpunkt und, wenn du willst, ein Werkzeug
  für Agenten.
- **Dein Aussehen.** Das Aussehen, das das Template mitbringt, ist nur ein Muster. Bevor die erste Ansicht gebaut
  wird, gibt es eine Designphase: Dein Agent zeigt dir zwei oder drei Richtungen, oder er folgt einem Vorbild oder
  einem fertigen Entwurf, den du mitbringst. Farben für hell und dunkel, Schriften, Abstände, Ecken, Schatten,
  Bewegung und das Icon kommen alle aus einer Datei mit Design-Tokens. Die Bauteile darunter bleiben dieselben, die von
  Tabler auf Bootstrap, und sie lassen sich an vielen Stellen gestalten. Eine Werkbank im Entwicklungs-Build zeigt
  jedes Design-Token und jedes Bauteil mit einem lebenden Beispiel und seiner Einsatzregel.
- **Wo die Arbeitsdaten liegen.** In Dateien auf einem Volume oder einer NAS-Freigabe, in einer externen Datenbank
  oder in beidem.
- **Mehr als der Stack.** Was der Stack nicht abdeckt, lässt sich ergänzen: eine Bibliothek, ein Werkzeug, eine
  Funktion, die niemand vorhergesehen hat. Die Regeln sagen wie, nicht ob. Erweiterungen sind willkommen.
- **Deine Entscheidung bei den Regeln.** In deinem eigenen Projekt kannst du eine Regel lockern oder weniger testen,
  auf eigenes Risiko. Der Agent hält fest, was du entschieden hast.

Fest sind das Fundament darunter und eines im Stack: Für einen Zweck, den er abdeckt, gibt es ein Werkzeug, und der
Agent stellt kein zweites daneben. Das hält ein Programm über Jahre und von einer Agenten-Sitzung zur nächsten
wartbar.

## Ist Aquarium etwas für dich?

| Passt gut | Wahrscheinlich nicht das richtige Template |
| --- | --- |
| eine vollständige selbst gehostete App mit eigener Logik und einer Weboberfläche | ein kleines Kommandozeilenwerkzeug oder ein einzelnes Skript |
| ein Programm, das über Jahre auf einem Heimserver oder NAS laufen soll | ein kleines Programm, für das all das zu schwer ist |
| Bauen mit einem KI-Agenten | mehrere Container, ein Cluster oder Arbeit auf einer GPU |
| ein bestehendes Programm in etwas umwandeln, das sich pflegen lässt | ein Programm ohne Weboberfläche: Jedes Aquarium-Programm hat eine |
| du willst das Fundament entschieden haben, damit deine Aufmerksamkeit ins Programm geht | du willst jeden Teil des Stacks selbst wählen |

Ein Teil der rechten Spalte ist unterwegs. Aquarium ist als Familie in drei Größen geplant, und dieses Template ist
die mittlere. Eine leichtere Variante namens Cove ist für kleine Programme geplant und eine größere namens Atoll mit
mehreren Containern und Raum für Dinge wie eine GPU. Sobald es sie gibt, trägt dieses Template den Namen Reef.

Wenn du deinen Stack lieber selbst wählst, bist du mit einem anderen Template besser bedient, und das ist völlig in
Ordnung.

## Schnellstart

Du brauchst eine Linux-Umgebung mit Docker und Git: Linux selbst, WSL2 unter Windows oder eine Linux-VM unter macOS.
Alles andere steckt im Image.

### Dein eigenes Projekt starten

**1. Lege dein Repository an.** Wähle einen von drei Wegen. Ein einfaches `git clone` dieses Repositorys gehört nicht
dazu: Dein Projekt bekommt seine eigene Geschichte und kein Remote, das hierher zeigt.

- Auf GitHub drückst du oben auf dieser Seite **Use this template**.
- Mit der GitHub CLI:

  ```bash
  gh repo create my-program --private --clone \
    --template unclefish870/aquarium-template-docker-python
  ```

- Ohne GitHub lädst du den Quelltext eines Releases herunter, entpackst ihn und beginnst ein eigenes Repository:

  ```bash
  git init -b main
  git add .
  git commit -m "chore: start from Aquarium v1.0.0"
  ```

**2. Prüfe deinen Rechner.**

```bash
scripts/doctor
```

Es sieht sich Git, Docker mit Compose und buildx, den Kernel, die Architektur, den Speicher, die Uhr und den freien
Platz an und nennt für alles, was nicht passt, die Abhilfe.

**3. Sag deinem Agenten, was du bauen willst.** Öffne den Ordner in deinem KI-Werkzeug und beschreibe dein Programm.
Der Agent liest [`AGENTS.md`](AGENTS.md), lädt die Aquarium-Skills und beginnt mit fünf kurzen Fragen: deine Sprache,
ein neues Programm oder eine Umwandlung, wo es laufen wird, die Architektur und deine KI-Werkzeuge. Dann hört er zu,
fragt, was noch offen ist, schreibt einen Plan und wartet auf deine Freigabe. Erst dann baut er: zuerst den
Einrichtungsschritt, der aus dem Template dein Projekt macht, dann einen Meilenstein nach dem anderen.

### Erst einmal nur ansehen?

Das Template ist selbst ein vollständiges Programm. Zum Ansehen genügt ein einfacher Klon:

```bash
git clone https://github.com/unclefish870/aquarium-template-docker-python.git
cd aquarium-template-docker-python
scripts/update_toolchain fetch
docker compose up --build
```

Der erste Build lädt und prüft alles einmal und dauert etwa 15 Minuten. Spätere Builds kommen aus Dockers Cache. Öffne
dann `http://localhost:8080`. Die Einrichtungsseite fragt nach einem Einmal-Code, den du im Log als `web_setup_code`
findest (`docker compose logs app`).

<details>
<summary><b>Hinweise je Rechner</b></summary>

| Rechner | Was du brauchst | Gut zu wissen |
| --- | --- | --- |
| Linux | Docker Engine mit den Plugins Compose und buildx, dazu Git | ein Kernel ab 5.3; dein Benutzer braucht das Recht, Docker zu nutzen |
| Windows | WSL2 mit einer Linux-Distribution, Docker darin oder Docker Desktop, dazu Git in WSL | halte das Projekt im Linux-Dateisystem von WSL, nicht auf einem Windows-Laufwerk; WSL1 funktioniert nicht |
| macOS | eine Linux-VM, in der Docker läuft, zum Beispiel Colima, Docker Desktop, OrbStack oder Rancher Desktop | prüfe die Lizenz des Produkts, das du wählst; Apple Silicon ist ARM64 |

Die Docker-Engine braucht mindestens 1 GiB Speicher. Darunter läuft das Programm nicht stabil. `scripts/doctor` warnt
auch, wenn der freie Platz knapp ist: Es erwartet etwa 10 GiB für das Projekt und 30 GiB für Docker. Das sind
Sicherheitspuffer und Arbeitsraum für das Bauen, für die zwischengespeicherten Build-Dateien, das Entwicklungs-Image
und Dockers Build-Cache. Sie bedeuten nicht, dass dein fertiges Programm so groß wird.

Ich entwickle unter Linux, unter Windows mit WSL2 und unter macOS. Wenn auf deinem System etwas nicht funktioniert,
sag mir bitte Bescheid.

</details>

## Aquarium Core

Aquarium Core ist die Basis, auf der jedes Aquarium-Programm läuft. Es kommt mit dem Template als ein Paket unter einem
Namen, gebaut und getestet für eine Art von Programm: einen Container, der rund um die Uhr läuft. Es erledigt die
Arbeit, die ein anderer Stack an einen Prozessverwalter, einen Proxy vor den Workern und einen Cache-Server abgibt.

Was es für dein Programm tut:

- Es startet jeden Prozess, überwacht ihn und bringt ihn zurück, wenn er endet oder hängt.
- Es sorgt dafür, dass eine Änderung genau einmal ausgeführt wird, auch wenn ein Prozess mitten in der Anfrage stirbt.
- Es passt Web-Worker, Jobs und Caches an die Kerne und den Speicher an, die der Container in diesem Moment hat.
- Es lässt jeden Prozess gleichzeitig in die interne Datenbank schreiben.
- Es hält jede interne Tabelle, jeden Ordner, jeden Cache und jedes Log innerhalb einer festgelegten Grenze.

Du betreibst es nicht, du konfigurierst es nicht und du stellst nichts daran ein. Es arbeitet darunter, und dein
Agent baut über feste Schnittstellen darauf.

**Aquarium Halo** ist sein Cache. Halo 1 liegt im Speicher jedes Prozesses. Halo 2 teilt sich der ganze Container, es
liegt in Dateien auf einem tmpfs, dort, wo ein anderer Stack einen Cache-Server betreiben würde. Ein Cache hält hier
immer nur Kopien: Jeder Datensatz geht sofort in die Datenbank, und Versionszähler in der Datenbank halten jede Kopie
aktuell. Jeder Cache hat ein Budget, sodass der Speicherverbrauch innerhalb der Grenze des Containers bleibt.

Willst du hineinsehen? [What is Aquarium Core?](AQUARIUM_CORE.md) (auf Englisch) öffnet es: die Teile, wie sie im
Container sitzen, wie jedes geprüft wird und was der Lasttest misst. Die Seite geht absichtlich ins Einzelne. Lass
dich davon nicht abschrecken: Ein fertiges Paket ist innen nicht weniger verwickelt, man öffnet es nur selten.

## Die Aquarium CLI

Jedes Aquarium-Programm hat eine vollständige Kommandozeile. Was die Web-App kann, kann auch ein Befehl. Das macht das
Programm leicht zu skripten und für einen Agenten leicht zu bedienen.

<p align="center">
  <img src=".github/readme/aquarium-cli.png" alt="Die Aquarium CLI in einem Terminal: das Banner mit der Version, eine Sicherung, die Listen der Jobs und Zeitpläne und ein vertippter Befehl mit seinen Hinweisen" width="86%">
</p>

Ein Befehl, der etwas ändert, zeigt zuerst, was er tun würde, und jeder Befehl spricht JSON:

```text
$ docker compose exec app aquarium del schedule backup --dry-run
Dry run: nothing was changed.
The schedule backup would be deleted.
  daily at 03:00  backup  held

$ docker compose exec app aquarium type job 7 --json
Error: There is no job 7.
{
  "schema_version": 1,
  "error": {
    "message": "There is no job 7.",
    "exit_code": 5,
    "error_id": null,
    "argument": null
  }
}
```

- **Ein fester Vorrat an Verben, jedes mit einer Bedeutung.** `dir` listet auf, `type` zeigt ein Objekt, `new`,
  `edit`, `del` und `ren` tun, was sie sagen, `cont` setzt einen Job fort, `hold` hält einen Zeitplan zurück. Es sind
  27, und es gibt keine Aliasse. Für Funktionen, die dein Programm ergänzt, halten die Regeln weitere Verben bereit,
  jedes mit seiner festen Bedeutung. Das ist der Wortschatz der Aquarium CLI: Ein Agent liest die Befehlsreferenz
  einmal und kennt ihn, und für Menschen antwortet jeder Befehl auf `--help`.
- **Für Skripte gemacht.** Daten gehen auf die Standardausgabe, Meldungen auf die Fehlerausgabe, `--json` hat ein
  versioniertes Schema, Listen kommen seitenweise, und die Exit-Codes sind dokumentiert.
- **Sorgsam mit deinen Daten.** Ein Befehl, der löscht oder überschreibt, fragt zuerst oder braucht `--yes`, und
  `--dry-run` zeigt genau, was geschehen würde. Ein `--force` gibt es nicht.
- **Eine interaktive Shell** mit Vorschlägen, Hervorhebung und einem Menü auf Tab.
- **Hilfreich, wenn etwas nicht stimmt.** Eine Ablehnung nennt die Ursache und was zu tun ist, und ein unerwarteter
  Fehler trägt eine ID wie `E-3F9A`, die zu seinem Eintrag führt.

Am besten gefällt mir, woher die Befehle kommen. Eine Funktion des Programms ist ein Eintrag im Befehlskatalog und
ein Anwendungsfall. Das ist ein ganzer Eintrag, der hinter `type error`:

```python
TYPE_ERROR = Command(
    verb="type",
    object="error",
    arguments=(Argument("error-id", Kind.TEXT, positional=True, required=True),),
    examples=("type error E-3F9A", "type error e-3f9a --json"),
    result=ErrorDetails,
    exit_codes=(*_COMMON, ExitCode.INPUT),  # an error ID the table does not keep
    level=Level.OPERATE,
)
```

Aus diesen Zeilen entstehen der Befehl `aquarium type error E-3F9A`, der Endpunkt `/api/v1/type/error`, das
MCP-Werkzeug `type_error`, der Hilfetext und die Stufe, die ein Konto braucht, um ihn auszuführen. Jeder Eintrag
funktioniert so:

```mermaid
flowchart LR
    entry["ein Katalogeintrag und ein Anwendungsfall"]
    entry --> cli["Befehl der Aquarium CLI und der Shell"]
    entry --> api["Endpunkt der HTTP-API, mit OpenAPI"]
    entry --> mcp["MCP-Werkzeug für KI-Agenten"]
    entry --> client["typisierter Client der Web-App"]
    entry --> reference["Hilfetexte und die Befehlsreferenz"]
    entry --> rest["Zeitpläne, Rollen und das Audit-Log"]
```

Ein Befehl, sein Endpunkt und sein MCP-Werkzeug können also nie auseinanderlaufen, weil sie dasselbe sind. Die
Schritte für eine neue Funktion stehen in [docs/architecture.md](docs/architecture.md#a-new-function), jeder Befehl
steht in [docs/cli.md](docs/cli.md).

## Gebaut für KI-Agenten

Das ganze Template ist so geschrieben, dass ein Agent von seiner ersten Nachricht an weiß, wie hier gearbeitet wird.

**Wie dein Agent arbeitet.** Er beginnt mit fünf Fragen, hört zu, was du willst, und fragt nur, was noch offen ist,
höchstens drei Fragen auf einmal. Er schreibt die Anforderungen und einen Plan mit Meilensteinen und
Abnahmekriterien auf, lässt den Plan in einem frischen Kontext prüfen und wartet auf deine Freigabe. Dann baut er
Schritt für Schritt: zuerst ein Test, ein Commit je Schritt, grüne Gates, bevor es weitergeht. Du wählst, wie viel er
unterwegs fragt: `autonomous`, `guided` oder `expert`.

**Das Regelwerk.** 23 Skills enthalten 298 Regeln. Jede Regel hat eine ID, eine Begründung, die verworfenen
Alternativen mit ihrem Grund und die Angabe, wann sie gilt. Ein Agent, der es anders machen möchte, kann nachlesen,
warum nicht. Er trägt nicht alle auf einmal mit sich: Er lädt die Skills, die zur Phase und zum Thema gehören. Der
Einstieg ist [`AGENTS.md`](AGENTS.md), die Skills liegen in [`.agents/skills`](.agents/skills).

**Leitplanken, an denen ein falscher Weg scheitert.** Regeln allein sind nur eine Hoffnung. Diese Prüfungen sorgen
dafür, dass sie halten:

| Leitplanke | Was sie abfängt |
| --- | --- |
| Import-Verträge in [`pyproject.toml`](pyproject.toml) | Code, der über eine Schicht hinweg oder in ein anderes Modul greift |
| Strukturtests in [`tests/structure`](tests/structure) | einen zweiten Weg zu den Daten, eine Tabelle ohne Grenze, ein Dokument, das vom Code abgewichen ist, eine Datei ohne Eigentümer |
| die Liste gesperrter Werkzeuge in [`config/build/blocked.toml`](config/build/blocked.toml) | ein zweites Werkzeug für einen Zweck, den der Stack schon abdeckt; die Meldung nennt, was stattdessen zu nehmen ist |
| Gates in vier Stufen | `fast` vor jedem Commit, `check` nach jedem Schritt, `full` an jedem Meilenstein, `mutation`, um die Tests zu testen |
| API-Tests aus dem OpenAPI-Dokument | einen Endpunkt, der anders antwortet, als er dokumentiert ist |

**Deine Werkzeuge.** Claude Code, Gemini CLI, Qwen Code, GitHub Copilot und Aider bekommen eine kleine Zeigerdatei.
Codex, Cursor, Windsurf, Cline und jedes andere Werkzeug, das `AGENTS.md` liest, brauchen nichts weiter. Manche
Werkzeuge fragen, ob du einem Projektordner vertraust, bevor sie seine Anweisungen anwenden. Wenn deines das tut,
bestätige die Frage.

**Ohne Agent.** Aquarium ist für die Arbeit mit einem Agenten gemacht, und dort ist es am stärksten. Die Skripte
funktionieren auch von Hand: `scripts/setup` macht aus dem Template dein Projekt, und `scripts/prune` entfernt
Bausteine. Die Regeln sind allerdings lang, und sie wurden geschrieben, damit Agenten sie lesen.

**Agenten als Nutzer deines Programms.** Ein Programm auf Aquarium erklärt sich Skripten und Agenten selbst: eine
Befehlsreferenz, `--help --json`, eine kurze `/llms.txt`, das OpenAPI-Dokument und, mit dem Baustein
`external-access`, ein MCP-Server, dessen Werkzeuge die Befehle des Katalogs sind. Lokal verbindet sich ein Agent ohne
Port und ohne Token, und er beginnt nur mit Lesezugriff. Die Einzelheiten stehen in [docs/mcp.md](docs/mcp.md).

Ein ehrlicher Hinweis zu den Kosten. Die Regeln sind streng und die Gates gründlich, deshalb dauert das Bauen hier
länger und braucht mehr Tokens als ohne sie. Das ist Absicht: Gebaut wird ein Programm, das über Jahre rund um die Uhr
läuft, nicht eines, das du startest, nutzt und wieder schließt. Die Gates haben feste Zeitbudgets: 3 Minuten vor jedem
Commit, 1 bis 5 Minuten nach einem Schritt und 15 Minuten am Ende eines Meilensteins.

Wie viel getestet wird, stellst du ein. Mehr Tests bedeuten mehr Sicherheit, mehr Zeit und mehr Tokens. Weniger Tests
bedeuten einen schnelleren Build und mehr Risiko. Der ausgelieferte Umfang ist das, was ich für ein Programm im
24/7-Betrieb empfehle. Du kannst mehr verlangen oder auf eigenes Risiko mit weniger arbeiten. Der Agent hält fest, was
du entschieden hast, und senkt nie von sich aus eine Grenze.

## Die Aquarium Principles

Acht Grundsätze erklären die meisten Entscheidungen, die du hier findest. Jeder wird von Regeln getragen und von Tests
geprüft, die [docs/architecture.md](docs/architecture.md#the-aquarium-principles) auflistet.

| Grundsatz | Was daraus folgt |
| --- | --- |
| **The Glass Wall** | interne Daten innen, externe Daten nur durch die Gateways; die Linie folgt dem Zweck der Daten, nicht ihrem Eigentümer. Deshalb gibt es zwei ORMs, jedes für seine Seite gemacht |
| **One way** | ein Werkzeug je Zweck, nie ein zweiter Client, Cache oder Schreiber neben dem ersten |
| **Build on what is there** | ein neuer Bedarf erweitert den Mechanismus, den das Programm schon hat |
| **Proven before new** | wo ein fertiges Paket das Problem löst, wird es genommen; eigenen Code gibt es nur, wo keines passt, und er trägt einen Namen |
| **Nothing grows unchecked** | jeder interne Speicher hat eine Grenze, und Aquarium Core passt das Programm an die Maschine an |
| **Everything in the image** | nichts wird installiert oder nachgeladen, während der Container läuft |
| **Data is not code** | Fakten liegen in den Datenbanken, und Daten, die das Programm liest, laufen nie als Code |
| **Shown, not claimed** | jedes Versprechen ruht auf einem Test, einem Gate oder einer Messung |

## Tech-Stack

Ein bewährter Kern mit einem modernen Gesicht. Wenn ich ein Werkzeug wähle, ist Beliebtheit allein nie der Grund. Es
zählt, was es für ein Programm leistet, das über Jahre laufen muss: Stabilität, Verlässlichkeit, wie viel von der
Maschine es braucht, und Tempo. Das führt zu einer Mischung aus bekannten Teilen, einigen weniger verbreiteten und
einigen von Aquarium selbst. Wo ein Paket eine Grenze oder ein Problem hatte, habe ich es mit eigenem Code um das
Paket herum gelöst und getestet, statt das Paket zu ändern. Ein Paket mit dem Zeichen Aquarium Edition ist genau das:
das Paket, wie seine Autoren es veröffentlichen, mit Aquariums Code darum herum, zusammen getestet.

Der Stack ist der Punkt, an dem ein Programm beginnt, nicht der, an dem es endet. Für einen Zweck, den er nicht
abdeckt, ergänzt dein Agent ein Werkzeug oder baut, was fehlt, nach festen Regeln: zuerst ein fertiges Paket, eigener
Code, wo keines passt, und eine kurze Notiz zur Wahl.

**Im Container**

| Zweck | Werkzeug | Warum dieses |
| --- | --- | --- |
| Die Basis | [Aquarium Core](AQUARIUM_CORE.md) | ein Paket für das, was ein Container braucht, um rund um die Uhr zu laufen: Es überwacht die Prozesse, führt jede Änderung genau einmal aus, passt das Programm an die Maschine an und hält seine Daten in ihren Grenzen |
| Web-Framework | [Django](https://www.djangoproject.com) | Konten, Sitzungen und Sicherheits-Middleware, die ausgereift und gut bekannt sind; die Geschäftslogik liegt außerhalb davon, in Anwendungsfällen |
| HTTP-Server | [Granian](https://github.com/emmett-framework/granian) | ein kleiner Server je Web-Worker, sodass ein einzelner Worker ergänzt, geleert oder erneuert werden kann, ohne die anderen zu berühren |
| Interne Daten | [SQLite](https://www.sqlite.org) mit mehreren Schreibern, über [sqlite-multiwriter](https://github.com/sqliteai/sqlite-multiwriter) (Aquarium Edition) | kein zweiter Container, der laufen muss, und jeder Prozess schreibt gleichzeitig |
| Dokumente | [TinyDB](https://github.com/msiemens/tinydb) (Aquarium Edition) | Informationen ohne feste Struktur, die ständig gelesen und selten geändert werden: Jeder Prozess hält sie im Speicher, und ein Schreiber von Aquarium Core schreibt sie. Alles Relationale und alles, was oft geschrieben wird, bleibt in SQLite. Jedes hat seinen Zweck, und jeder Zweck hat einen Weg |
| Caches | Aquarium Halo, auf [cachetools](https://github.com/tkem/cachetools/) und [diskcache](https://github.com/grantjenks/python-diskcache) | Dateien auf einem tmpfs erledigen die Arbeit eines Cache-Servers |
| Hintergrundarbeit | eine Job-Warteschlange in SQLite | jeder Job ist ein eigener Prozess und übersteht einen Neustart des Containers |
| Kommandozeile | die Aquarium CLI, auf argparse, [Rich](https://github.com/Textualize/rich) und [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) | erzeugt aus dem Befehlskatalog |

**Nach außen**

| Zweck | Werkzeug | Warum dieses |
| --- | --- | --- |
| Arbeitsdateien | das Datei-Gateway, auf [fsspec](https://github.com/fsspec/filesystem_spec) und [boltons](https://github.com/mahmoud/boltons) | ein Weg nach `/data` und zu eingebundenen Ordnern, mit atomarem Schreiben |
| Eine externe Datenbank | das Gateway für relationale Datenbanken, auf [SQLAlchemy](https://www.sqlalchemy.org), [Alembic](https://github.com/sqlalchemy/alembic/) und [psycopg](https://github.com/psycopg/psycopg) | heute PostgreSQL, weitere sind geplant; eine Datenbank, die nicht auf der Liste steht, kommt als Adapter hinter das Gateway |
| Aufrufe anderer Dienste | [httpx2](https://github.com/pydantic/httpx2) | ein Weg nach draußen, mit Zeitgrenzen und Prüfungen der Adresse |
| Benachrichtigungen | [Apprise](https://github.com/caronc/apprise) | eine Bibliothek für viele Dienste |
| KI-Agenten | das offizielle [MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | die Werkzeuge werden erzeugt, keines ist von Hand geschrieben |
| Anmeldung von außen | [django-oauth-toolkit](https://github.com/django-oauth/django-oauth-toolkit) | Zugriffstoken und OAuth-Clients auf einer gepflegten Grundlage |

**Die Oberfläche**

| Zweck | Werkzeug | Warum dieses |
| --- | --- | --- |
| Die App | [Vue](https://vuejs.org) 3 mit TypeScript, Vue Router, [Pinia](https://pinia.vuejs.org) und Pinia Colada | eine App über der eigenen API des Programms, jede Ansicht auf dieselbe Art gebaut |
| Das Aussehen | [Tabler](https://tabler.io) auf [Bootstrap](https://getbootstrap.com), über Sass und Design-Tokens | ein klares, ruhiges Aussehen, gemacht für Programmoberflächen; das ganze Aussehen ändert sich in einer Datei |
| Bauteile | BootstrapVueNext, TanStack Table und Virtual | Fokusführung, Positionierung und ARIA einmal gemacht und von vielen getestet |
| Diagramme | [Apache ECharts](https://echarts.apache.org) | jedes Diagramm der App |
| Build | [Vite](https://vite.dev) | Dateien mit Hash im Namen, einmal ins Image gebaut |

**Build und Qualität**

| Zweck | Werkzeug | Warum diese |
| --- | --- | --- |
| Basis-Image und Pakete | Debian slim, per Digest festgelegt, [uv](https://docs.astral.sh/uv/) und npm mit Lock-Dateien und Prüfsummen | derselbe Build heute und in einem Jahr |
| Tests | pytest, Hypothesis, Schemathesis, Vitest, Playwright mit axe-core | jede Art von Test hat ihr Werkzeug: Units, erzeugte Fälle, die API aus ihrem eigenen Dokument, die Oberfläche in einem echten Browser mit Prüfungen der Barrierefreiheit |
| Prüfungen | ruff, mypy im strengen Modus, import-linter, Biome, ESLint, vue-tsc | jedes prüft, was die anderen nicht können: Biome formatiert das TypeScript und prüft JavaScript, CSS und JSON, ESLint prüft die Vue-Komponenten und ihre Barrierefreiheit, vue-tsc prüft die Typen |
| Mutationstests | mutmut und Stryker | eines für Python und eines für TypeScript; sie testen die Tests |

Die volle Liste mit der Einsatzregel für jedes Werkzeug ist die Zweck-Tabelle in
[`rules-stack.md`](.agents/skills/aquarium-stack/references/rules-stack.md). Jede Komponente, die ausgeliefert wird,
steht mit ihrer Lizenz in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Alles im Image

Das Image enthält alles, was das Programm braucht, und der Build installiert nur, was das Repository festlegt:
Python- und npm-Pakete über ihre Lock-Dateien, Debian-Pakete von einem festen Zeitpunkt, Python und die Werkzeuge mit
ihren Prüfsummen. Eine neue Version muss mindestens 5 Tage alt sein, bevor ein Build sie nehmen darf, weil die meisten
kompromittierten Veröffentlichungen in dieser Zeit entdeckt werden. Ein Sicherheitsupdate kann die Wartezeit gezielt
überspringen, für dieses eine Paket. Nur eine Stufe des Builds, `fetch`, hat Netzzugang. Jede spätere Stufe baut ohne
ihn, und der laufende Container lädt nie etwas herunter.

Die Gründe, die Kosten und die abgewogenen Alternativen stehen in [docs/build.md](docs/build.md).

## Sicherheit auf einen Blick

- Der Container läuft als Benutzer ohne root-Rechte, mit einem nur lesbaren Dateisystem und ohne jede Capability.
- Geheimnisse kommen als Docker-Secrets und landen nie im Image, in Git oder in einem Log.
- Jede Sicherung ist signiert, sodass ein verändertes Archiv auffällt. Verschlüsselung ist ein Baustein.
- Passwörter werden mit scrypt gehasht, und ein zweiter Faktor ist ein Baustein.
- Der Port wird nur auf `127.0.0.1` veröffentlicht. Für HTTPS setzt du deinen eigenen Reverse-Proxy davor.
- [docs/security.md](docs/security.md) ist das Bedrohungsmodell: für jede Art von Eingabe die Gefahr, die
  Gegenmaßnahme, die Stelle im Code und der Test, der sie belegt. Der letzte Abschnitt nennt die bekannten Grenzen.

## Gezeigt, nicht behauptet

Ein README kann alles behaupten. Das hier steht hinter den Sätzen oben:

| Was | Wie es geprüft wird |
| --- | --- |
| Schichten und Grenzen | 8 Import-Verträge und die Strukturtests, bei jedem Commit |
| Die Tests selbst | Mutationstests: Mindestens 80 % der Änderungen, die sie am Code vornehmen, muss ein Test bemerken |
| Last und Speicher | ein Lasttest und der Notbetrieb bei Speichernot laufen im vollen Gate gegen das Image |
| Die API | jede Operation des OpenAPI-Dokuments wird mit erzeugten gültigen und ungültigen Eingaben aufgerufen |
| Die Oberfläche | Browsertests mit Prüfungen der Barrierefreiheit, Kontrast in beiden Farbschemata gemessen, ein Bildvergleich |
| Lieferkette | Audits der Python- und npm-Pakete, ein Lizenz-Audit, eine Suche nach Geheimnissen über die ganze Geschichte |
| Abdeckung | mindestens 90 % des Kernels und der Domänen- und Anwendungsschicht |
| Verhalten | mehr als 3.000 Testfunktionen in Python und mehr als 500 Testfälle in TypeScript, von Unit-Tests bis zu End-to-End-Läufen gegen das Image, wie es ausgeliefert wird |

Die Gates laufen auf x86-64 und auf ARM64. Was jede Stufe ausführt, beschreibt
[docs/build.md](docs/build.md#the-gates).

**Wo du eine Aussage nachprüfst.**

| Aussage | Wo du nachsiehst |
| --- | --- |
| jeder Schutz hat einen Test | [docs/security.md](docs/security.md) |
| eine Anfrage übersteht das Ende ihres Workers und ändert nichts doppelt | [`steward.py`](src/app/entrypoints/web/steward.py), [`once.py`](src/app/platform/once.py) und ihre Tests |
| nichts Internes wächst ohne Grenze | [`data_map.toml`](config/build/data_map.toml), [`test_internal_stores.py`](tests/structure/test_internal_stores.py) |
| die Schichten halten | die Import-Verträge in [`pyproject.toml`](pyproject.toml), [`tests/structure`](tests/structure) |
| die Zahlen des Lasttests | [`load_test.py`](scripts/load_test.py), [docs/operations.md](docs/operations.md#load-test) |
| der Build ist festgelegt | [`targets.toml`](config/build/targets.toml), [`Dockerfile`](Dockerfile), [docs/build.md](docs/build.md) |

**Entscheidungen, die ungewöhnlich wirken können.** Jede ist in der Regel begründet, die sie trägt, zusammen mit den
verworfenen Alternativen:

| Entscheidung | Wo sie begründet ist |
| --- | --- |
| SQLite mit mehreren Schreibern statt eines Datenbankservers | DAT-11 in [`rules-persistence.md`](.agents/skills/aquarium-data/references/rules-persistence.md), [docs/data.md](docs/data.md) |
| ein eigener Supervisor statt eines Prozessverwalters | CTR-15 in [`rules-processes.md`](.agents/skills/aquarium-operations/references/rules-processes.md) |
| Caches ohne Cache-Server | DAT-18 in [`rules-persistence.md`](.agents/skills/aquarium-data/references/rules-persistence.md) |
| Polling statt stehender Verbindungen | UI-02 in [`rules-server.md`](.agents/skills/aquarium-backend/references/rules-server.md) |
| ein Werkzeug je Zweck, ohne Ausnahme auf Wunsch | STK-01 und STK-05 in [`rules-stack.md`](.agents/skills/aquarium-stack/references/rules-stack.md) |

Bekannte Grenzen stehen unter [Berechtigte Zweifel, ehrliche Antworten](#berechtigte-zweifel-ehrliche-antworten), in
[docs/security.md](docs/security.md#known-limits) und in [docs/build.md](docs/build.md#what-it-costs).

Mit Aquarium sind schon Programme gebaut worden, und über die Gates hinaus habe ich es über lange Zeit im echten
24/7-Betrieb getestet.

Trotzdem kann ich nicht alles testen, und ich kann nicht wissen, was du bauen wirst. Wenn etwas nicht so läuft, wie es
soll, gibt Aquarium deinem Agenten, was er braucht, um die Ursache zu finden und sauber zu beheben, und ich würde
gern davon hören. Siehe [Wenn etwas schiefgeht](#wenn-etwas-schiefgeht).

Es gibt Kosten, und du sollst sie kennen. Der erste Build braucht das Internet und etwas Plattenplatz, neue
Paketversionen kommen 5 Tage später an, und die strengen Regeln kosten in jedem Build Zeit und Tokens. Wie viel davon
du trägst, entscheidest du, wie unter [Gebaut für KI-Agenten](#gebaut-für-ki-agenten) beschrieben.

## Wenn etwas schiefgeht

**Womit dein Agent arbeiten kann.** Ein Programm auf Aquarium führt Buch über sich selbst, sodass ein Agent nicht
raten muss:

- Jeder unerwartete Fehler bekommt eine ID wie `E-3F9A`, und `type error E-3F9A` zeigt seinen ganzen Eintrag mit dem
  Traceback.
- `dir event` listet die Warnungen und Fehler, `dir job` und `type job` zeigen, was ein Job getan hat und wo er
  gescheitert ist, und `dir audit` zeigt, wer was geändert hat.
- `status` und `/metrics` zeigen, was das Programm gerade tut und wie die letzten 24 Stunden gelaufen sind.
- Die Regeln enthalten eine Methode für die Fehlersuche: zuerst ein Befehl, der den Fehler nachstellt, dann die
  belegte Ursache, dann ein Test, dann die Behebung.

Dein Agent liest all das aus dem laufenden Programm, über die Kommandozeile oder, mit dem Baustein
`external-access`, über MCP.

**Bitte sag mir Bescheid.** Wenn du einen Fehler findest oder dir einfach etwas auffällt, das falsch aussieht,
[eröffne bitte ein Issue](https://github.com/unclefish870/aquarium-template-docker-python/issues). Auch eine
Beobachtung ist willkommen, es muss kein fertiger Fehlerbericht sein. Es hilft sehr, wenn du dazuschreibst:

- die Versionszeile von `aquarium --version`,
- die Ausgabe von `scripts/doctor`,
- was du getan hast, was du erwartet hast und was stattdessen geschehen ist,
- den Eintrag des Fehlers (`type error <ID>`), falls es einen gibt.

Geheime Werte werden maskiert, bevor das Programm etwas speichert. Lies trotzdem, was du in ein öffentliches Issue
einfügst.

Dein Agent kann einen Bericht für dich zusammenstellen. Wenn ein Programm fertig ist, zeigt er dir außerdem, was er
sich unterwegs zu den Regeln selbst notiert hat, und fragt, ob er das als Feedback senden darf. Ohne deine
Zustimmung wird nichts gesendet.

## Arbeiten mit Aquarium

<details>
<summary><b>Täglicher Gebrauch: die Befehle</b></summary>

Alle Skripte starten auf dem Host. Was Python, uv oder npm braucht, läuft im Dev-Container, den die Skripte selbst
starten.

| Zweck | Befehl |
| --- | --- |
| Diesen Rechner prüfen | `scripts/doctor` |
| Eine Shell oder ein Befehl im Dev-Container | `scripts/dev`, `scripts/dev <command>` |
| Die Oberfläche mit Hot Reload | `scripts/dev scripts/vue.py dev` |
| Gates vor einem Commit, nach einem Schritt, an einem Meilenstein | `scripts/gates fast`, `scripts/gates check`, `scripts/gates full` |
| Mutationstests | `scripts/gates mutation` |
| Der Einrichtungsschritt | `scripts/setup check`, `scripts/setup apply` |
| Bausteine entfernen oder wiederherstellen | `scripts/prune <block>`, `scripts/prune --restore <block>` |
| Lizenzen und Hinweise | `scripts/licenses generate`, `scripts/licenses audit` |
| Die Abschlussprüfungen eines Projekts | `scripts/finish check` |
| Ein bestehendes Repository umwandeln | `scripts/convert prepare`, `scripts/convert check` |
| Das Programm starten | `docker compose up --build` |
| Ein Befehl im laufenden Programm | `docker compose exec app aquarium <command>` |

</details>

<details>
<summary><b>Dateikarte: was wo liegt</b></summary>

| Pfad | Was er enthält |
| --- | --- |
| `AGENTS.md` | der Einstieg für jeden KI-Agenten |
| `CLAUDE.md`, `GEMINI.md`, `QWEN.md`, `.aider.conf.yml`, `.github/copilot-instructions.md` | Zeigerdateien, die jedes Werkzeug zu `AGENTS.md` führen |
| `.agents/skills/` | die Aquarium-Skills: die Regeln und die Anleitungen für Agenten |
| `.claude/skills/` | Zeiger, damit Claude Code die Skills findet |
| `src/app/` | das Programm: Kernel, Plattform, Module, Befehlskatalog, Einstiegspunkte |
| `frontend/` | die Vue-App |
| `config/` | Verhalten (`backend/`), der Build (`build/`), Aussehen und Texte (`frontend/`), die Einstellungen, die Nutzer ändern (`settings/`) |
| `docs/` | die Dokumentation des Programms |
| `docs/reference/` | eine Offline-Referenz der Oberflächenteile, für Agenten; sie ist Dokumentation |
| `reference/` | die Referenzdaten, die das Programm mitbringt, als CSV-Seeds; sie sind Daten |
| `tests/` | die Tests nach Art: `unit`, `integration`, `contract`, `structure`, `browser`, `e2e` |
| `scripts/` | die Befehle der Tabelle oben |
| `toolchain/` | ein lokaler Cache für die wenigen Build-Dateien ohne verlässliche Quelle; Git ignoriert ihn |
| `Dockerfile`, `compose.yaml`, `compose.dev.yaml`, `compose.database.yaml`, `.env.example` | das Image, das Programm im Betrieb, der Dev-Container, ein PostgreSQL für den Baustein `external-db`, die Werte für deinen Rechner |
| `pyproject.toml`, `uv.lock` | das Projekt, seine Python-Pakete und die Konfiguration der Werkzeuge |
| `.devcontainer/` | der Dev-Container für Editoren |
| `biome.json`, `.pre-commit-config.yaml`, `.gitattributes`, `.gitignore`, `.dockerignore` | die Einstellungen der Prüfungen, der Hooks, von Git und von Docker |
| `LICENSE`, `THIRD_PARTY_NOTICES.md` | die Lizenz und jede ausgelieferte Komponente mit ihrer Lizenz |

</details>

<details>
<summary><b>Aktualisieren</b></summary>

- **Ein Paket:** `scripts/dev uv lock --upgrade-package <name>` für Python, und im Dev-Container `npm install
  --save-exact <name>@<version>` in `frontend/` für die Oberfläche. Beide nehmen nur Versionen, die mindestens 5
  Tage alt sind.
- **Python, die Werkzeuge und der Debian-Snapshot:** `scripts/update_toolchain update`, danach die vollen Gates.
- **Aquarium selbst:** `scripts/update_standards check` zeigt eine neuere Version der Regeln, und
  `scripts/update_standards apply` übernimmt sie. Es ersetzt nur die Dateien, die zum Template gehören, und berührt
  deinen Code nie. Das funktioniert, weil die Dateien des Templates eine feste Liste sind: die Skills, die
  Zeigerdateien deiner KI-Werkzeuge und die markierten Blöcke von `AGENTS.md`. Das Update prüft die Prüfsummen der
  Skills und ersetzt sonst nichts. Änderungen am Code des Fundaments kommen mit demselben Release, als
  Migrationshinweise, und dein Agent setzt sie in deinem Projekt als eigenen Schritt um. So bekommt ein bestehendes
  Projekt weiter Korrekturen und Verbesserungen, und du entscheidest wann.
- **Ein laufendes Programm:** Starte das neue Image auf denselben Volumes. Das Programm sichert zuerst und migriert
  dann. Schlägt eine Migration fehl, stellt es die Daten wieder her und sagt es.

Mehr in [docs/build.md](docs/build.md#keeping-packages-and-tools-current) und
[docs/operations.md](docs/operations.md#updates).

</details>

<details>
<summary><b>Fehlersuche beim ersten Start</b></summary>

Jede Ablehnung des Programms nennt, was nicht stimmt und was zu tun ist. Das sind die, denen du am Anfang am ehesten
begegnest. Die volle Tabelle steht in [docs/operations.md](docs/operations.md#troubleshooting).

| Was du siehst | Warum | Was zu tun ist |
| --- | --- | --- |
| `scripts/doctor` hält bei WSL1 oder bei Windows ohne WSL an | Docker braucht einen Linux-Kernel | installiere WSL2, wie die Meldung es beschreibt |
| `kernel_too_old` | der Kernel ist älter als 5.3, den Aquarium Core braucht | aktualisiere das Betriebssystem des Hosts |
| `shm_too_small` | der Container hat Dockers Standard von 64 MiB Shared Memory | starte ihn wie `compose.yaml`, mit `shm_size: 1g` |
| `cache_not_tmpfs` | `/run/aquarium` ist kein tmpfs | binde es ein wie `compose.yaml` |
| `config_volume_network`, `config_volume_fuse` | `/config` liegt auf einer Netzfreigabe oder einem FUSE-Dateisystem, wo die Datenbanken Schaden nähmen | lege `/config` auf eine lokale Platte; unter Unraid unter `/mnt/cache/appdata/` |
| `data_volume_not_mounted` | `/data` fehlt | binde es ein; das Programm schreibt nie stattdessen in den Container |
| `config_volume_not_writable`, `data_volume_not_writable` | der Benutzer des Containers darf den Ordner nicht beschreiben | gib den Ordner diesem Benutzer, oder starte mit `--user`, gesetzt auf dessen Eigentümer |
| die Einrichtungsseite fragt nach einem Code | es gibt noch keinen Benutzer | der Code ist das Ereignis `web_setup_code` im Log des Containers |
| `request_rejected` mit `reason=host` | du hast das Programm unter einem Namen geöffnet, den es nicht kennt | trage den Namen in `web.allowed_hosts` ein |

</details>

Wo dein Programm laufen wird, ist eine der ersten Fragen deines Agenten: Unraid, TrueNAS SCALE, Synology, Portainer,
CasaOS oder einfaches Docker Compose. Das Template bringt keine fertigen Dateien für diese Systeme mit. Dein Agent
schreibt sie im Einrichtungsschritt für dein Programm, nach festen Regeln, und
[docs/operations.md](docs/operations.md#running-on-another-system) nennt die Werte, die jedes System braucht.

## Berechtigte Zweifel, ehrliche Antworten

**„Es hat einen Maintainer.“** Bisher habe ich Aquarium allein gebaut. Ein zweiter Maintainer kommt bald dazu, und
später möchte ich das Projekt für Mitwirkende öffnen. So oder so haben die tragenden Teile Namen, Tests und
Dokumente, statt in einem Kopf zu leben. Und ein Projekt aus dem Template ist deine eigene Kopie mit dem ganzen
Code. Es hängt im Betrieb weder von mir noch von einem Dienst von mir ab.

**„Es bringt eigene Infrastruktur mit.“** Ja, an einer Stelle und unter einem Namen: Aquarium Core, gebaut, wo kein
fertiges Paket die Aufgabe erfüllt hat. Der Grund für den Aufwand ist Stabilität. Das ist ein Fundament für ein
Programm, das über Jahre rund um die Uhr läuft, nicht für eines, das du startest, nutzt und wieder schließt. Alles
andere ist ein fertiges Paket, genutzt nach seiner Einsatzregel. Aquarium Core wird in [What is Aquarium
Core?](AQUARIUM_CORE.md) geöffnet und in [docs/architecture.md](docs/architecture.md) dokumentiert, und jeder seiner
Teile hat eigene Tests.

**„Ein Agent wird diese Abstraktionen nicht verstehen.“** Agenten müssen nicht raten. Die Teile haben feste Namen,
die Regeln sagen, welcher wofür zu nehmen ist, und ein falscher Weg lässt einen Test scheitern, statt
durchzurutschen.

**„Was passiert, wenn Django oder Vue eine neue Hauptversion veröffentlichen?“** Die Versionen sind festgelegt,
Updates laufen durch die Gates, und eine Änderung, die in bestehenden Projekten Arbeit braucht, kommt als
Hauptversion von Aquarium mit Migrationshinweisen. Du entscheidest, ob und wann du sie nimmst. Korrekturen und
Verbesserungen an Aquarium selbst erreichen ein bestehendes Projekt auf demselben Weg: siehe „Aktualisieren“ unter
[Arbeiten mit Aquarium](#arbeiten-mit-aquarium).

**„Die Regeln sind viel.“** Das sind sie, und du musst sie nicht lesen. Dein Agent liest sie. Für dich gibt es diese
Seite und die Dokumente in [`docs`](docs).

**Grenzen, die du kennen solltest.** Aquarium-Programme rechnen nur auf der CPU, und ein Container arbeitet mit den
Daten einer Installation zugleich, es gibt also keine Skalierung über mehrere Maschinen. Die internen Daten brauchen
eine lokale Platte. PostgreSQL ist die externe Datenbank, die heute getestet ist, und weitere sind geplant.

## FAQ

<details>
<summary><b>Warum Django und Granian und nicht FastAPI?</b></summary>

Djangos Konten, Sitzungen und Sicherheits-Middleware sind ausgereift, und viele Menschen und Modelle kennen sie gut.
Aquarium nutzt Django genau dafür und hält die Geschäftslogik außerhalb davon, in Anwendungsfällen, die sich die
CLI, die API und die Jobs teilen. Granian betreibt einen kleinen Server je Web-Worker, wodurch Aquarium Core einen
einzelnen Worker ergänzen, leeren oder erneuern kann, während die anderen weiter bedienen.

</details>

<details>
<summary><b>Warum Tabler und Bootstrap und nicht Tailwind?</b></summary>

Tabler bringt ein klares, ruhiges Aussehen, das für Programmoberflächen gemacht wurde, und es bringt die Teile mit,
die ein solches Programm zeigt: Karten mit Kennzahlen, Zustände, Leerzustände, Zeitleisten. Aquarium nutzt nur sein
Sass. Das Verhalten bleibt bei Vue, und das ganze Aussehen liegt in einer Datei mit Design-Tokens, sodass ein
Programm seine Farben und Schriften an einer Stelle ändert. Ein zweites Styling-System daneben hieße zwei Wege, jede
Ansicht zu bauen.

</details>

<details>
<summary><b>Warum SQLite innen und ein Datenbankserver nur außen?</b></summary>

Interne Daten wie Konten, Einstellungen, Jobs und das Audit-Log sind das, was das Programm zum Laufen braucht. Sie
sind begrenzt und gehören zum Container. Sie in SQLite zu halten heißt, dass kein zweiter Container laufen,
gesichert und im Gleichschritt gehalten werden muss. Externe Daten, die Daten, an denen dein Programm arbeitet, sind
eine andere Sache: Sie können in Dateien unter `/data` liegen oder in einer externen Datenbank wie PostgreSQL,
erreicht über ein Gateway. Was heute unterstützt wird, steht in [docs/data.md](docs/data.md).

</details>

<details>
<summary><b>Warum nicht einfaches SQLite mit einem Schreiber zur Zeit?</b></summary>

Einfaches SQLite lässt eine Verbindung zur Zeit schreiben, und jeder andere Schreiber wartet auf sie. In einem
Aquarium-Programm schreiben die Web-Worker, die Jobs und die Kommandozeile. Mit sqlite-multiwriter arbeitet jede
Transaktion auf ihrem eigenen Schnappschuss, und nur zwei, die dieselbe Seite berühren, treffen aufeinander. Der
Lasttest im vollen Gate läuft genau dagegen.

</details>

<details>
<summary><b>Warum kein Redis und kein Celery?</b></summary>

Beides sind gute Werkzeuge, und beide bedeuten mehr bewegliche Teile, die laufen und beobachtet werden müssen. Für
einen Container auf einer Maschine erledigen Dateien auf einem tmpfs, was der Cache braucht, und eine Warteschlange
in der Datenbank erledigt, was die Jobs brauchen. Jeder Job läuft als eigener Prozess, und unterbrochene Arbeit kann
nach einem Neustart weitermachen, was auf Maschinen zählt, die für Updates neu starten.

</details>

<details>
<summary><b>Warum Polling statt WebSockets?</b></summary>

Mit mehreren Prozessen brauchen stehende Verbindungen einen gemeinsamen Kanal zwischen ihnen, und das wäre ein
weiterer Dienst. Fortschritt alle paar Sekunden braucht das nicht. Eine Abfrage mit ETag kostet fast nichts, solange
sich nichts ändert.

</details>

<details>
<summary><b>Warum zwei ORMs?</b></summary>

Wegen der Glass Wall. Djangos ORM bedient die internen Daten, SQLAlchemy bedient eine externe Datenbank, und jedes
ist für seine Seite gemacht. Kein Code wechselt von einer zur anderen, und ein Strukturtest sorgt dafür, dass es so
bleibt.

</details>

<details>
<summary><b>Kann ich einen Teil des Stacks austauschen?</b></summary>

Für einen Zweck, den der Stack abdeckt, nein. Der Agent lehnt ab und sagt dir offen, dass Aquarium dann vielleicht
nicht das richtige Template ist. Für alles, was der Stack nicht abdeckt, bist du frei: Der Agent ergänzt ein
Werkzeug nach festen Regeln, mit einer kurzen Notiz zum Warum.

</details>

<details>
<summary><b>Braucht das Programm im Betrieb das Internet?</b></summary>

Nein. Der Container lädt nie etwas herunter. Er greift nur dort nach außen, wo du es selbst eingerichtet hast, etwa
für Benachrichtigungen oder für einen Dienst, den dein Programm aufruft.

</details>

<details>
<summary><b>Läuft es unter Windows oder macOS?</b></summary>

Aquarium baut Linux-Container. Unter Windows heißt das WSL2, unter macOS eine Linux-VM, in der Docker läuft. Siehe
die Hinweise unter [Schnellstart](#schnellstart).

</details>

<details>
<summary><b>Kann ich ein Programm umwandeln, das ich schon habe?</b></summary>

Ja. Der Agent prüft zuerst, ob das Programm ein Python-Programm in einem Linux-Container sein kann, hält dann fest,
was es heute tut, lässt dich entscheiden, was bleibt, und baut es Schritt für Schritt neu. Ein Programm in einer
anderen Sprache wird aus seinem Verhalten heraus in Python neu gebaut.

</details>

## Über den Namen und über mich

Seit Jahren ist mein Spitzname in Spielen und in sozialen Medien unclefish870. Er geht auf mein Sternzeichen zurück,
aus meiner Jugend. Der Name lag also nahe. Er passt auch zur Idee.

Für mich ist eine Docker-App ein bisschen wie ein Aquarium: eine feste Hülle, die du innen frei einrichten kannst,
und du entscheidest, welche Fische darin leben. Aber ein Becken muss zuerst seine Arbeit tun. Es muss dicht sein. Es
braucht eine Pumpe, die durchläuft, denn wenn die Pumpe ausfällt, sterben die Fische. Das Wasser muss umgewälzt
werden, jemand muss den Sauerstoff im Blick behalten, die Temperatur muss stabil bleiben, und je nach Fischen auch
der Salzgehalt oder die Härte und der pH-Wert.

Das ist der Teil, den ich dir fertig übergeben möchte: ein Becken, das funktioniert. Was darin lebt, wofür es da ist
und wie es innen aussieht, gehört dir.

Ich bin Andreas, Entwickler und Open-Source-Fan, und mir macht Freude, was KI-Agenten möglich machen. Aquarium ist
mein Versuch, dir die Sorge um das Fundament abzunehmen. Du baust das Programm, seine Logik und was es tut. Ich
liefere das getestete Fundament, gemacht für die Arbeit mit Agenten, und ich betreibe es selbst seit Langem rund um
die Uhr.

## Wie es weitergeht

Aquarium ist als Familie in drei Größen geplant.

- **Cove** wird die leichte, für kleine Programme.
- **Reef** ist die mittlere. Das ist dieses Template, und es trägt den Namen, sobald es die anderen gibt.
- **Atoll** wird die große, mit mehreren Containern und Raum für mehr Last und für Dinge wie eine GPU.

Cove und Atoll sind geplant und existieren noch nicht, deshalb hängt nichts auf dieser Seite von ihnen ab. Weitere
Datenbanken und Arten von Speicher für die Gateways sind ebenfalls geplant.

## Dokumentation

Die Dokumentation ist auf Englisch.

| Dokument | Was es abdeckt |
| --- | --- |
| [AQUARIUM_CORE.md](AQUARIUM_CORE.md) | was Aquarium Core ist: seine Teile, wie sie im Container sitzen und wie jedes geprüft wird |
| [docs/architecture.md](docs/architecture.md) | Schichten, Module, Prozesse, die Glass Wall, Bausteine, wie eine Funktion dazukommt |
| [docs/operations.md](docs/operations.md) | Volumes, Updates, andere Systeme, Logs, Status, Kapazität, Notbetrieb, Fehlersuche |
| [docs/data.md](docs/data.md) | wo jedes Stück Daten liegt und wie lange es aufbewahrt wird |
| [docs/backup.md](docs/backup.md) | Sichern, Prüfen, Wiederherstellen, Signatur und Verschlüsselung |
| [docs/configuration.md](docs/configuration.md) | Dateien, Einstellungen, Geheimnisse, Benachrichtigungen |
| [docs/security.md](docs/security.md) | das Bedrohungsmodell mit dem Test für jeden Schutz |
| [docs/build.md](docs/build.md) | das Image, die Toolchain, die Gates und die Tests |
| [docs/cli.md](docs/cli.md), [docs/api.md](docs/api.md), [docs/mcp.md](docs/mcp.md) | die drei Zugänge für Menschen, Skripte und Agenten |

## Lizenz und Dank

Aquarium steht unter der [MIT-Lizenz](LICENSE). Programme, die du damit baust, gehören dir, unter der Lizenz, die du
wählst.

Aquarium steht auf der Arbeit vieler Projekte, darunter Django, Granian, Vue, Tabler, Bootstrap, SQLite,
sqlite-multiwriter und TinyDB. Alle stehen mit ihren Lizenzen in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Danke an alle, die sie bauen und pflegen.

Zum Start drückst du **Use this template** und sagst deinem Agenten, was du bauen willst. Wenn Aquarium dir Zeit
spart, hilft ein Stern anderen, es zu finden. Und wenn etwas nicht funktioniert, hilft mir ein Issue, es zu beheben.
