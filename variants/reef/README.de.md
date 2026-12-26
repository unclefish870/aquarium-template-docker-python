# Aquarium Reef

[English](README.md) · **Deutsch**

Die mittlere Variante der [Aquarium-Familie](../../README.de.md#welche-passt-zu-dir) und die, die du heute benutzen
kannst. Sie ist für mittelgroße Programme gemacht: eine vollständige Web-App mit eigener Logik, mit Arbeit im
Hintergrund und auf Wunsch einem Datenbankserver daneben.

Was jede Variante von Aquarium mitbringt, von Aquarium Core bis zu den Regeln für deinen Agenten, steht im
[README der Familie](../../README.de.md). Diese Seite sagt nur, was Reef zu Reef macht.

## Was Reef ausmacht

| Was | Wie Reef es macht | Mehr dazu |
| --- | --- | --- |
| **Ein Container, viele Prozesse** | von zwei Web-Workern bis zu einem je Kern, und jeder Job in einem eigenen Prozess; ihre Zahl folgt der Last und dem Speicher, den der Container gerade hat | [docs/operations.md](../../docs/operations.md#capacity-and-memory) |
| **Viele Schreiber zugleich** | jeder Prozess schreibt zur selben Zeit in die internen Datenbanken, über sqlite-multiwriter; ein Datenbankserver ist dafür nicht nötig | [docs/data.md](../../docs/data.md) |
| **Dokumente mit einem Schreiber** | Informationen ohne feste Struktur liegen in TinyDB, jeder Prozess liest sie aus seinem eigenen Speicher, und der Scribe schreibt sie für alle | [docs/architecture.md](../../docs/architecture.md#processes) |
| **Ein Cache, den die Prozesse teilen** | Aquarium Halo hat beide Stufen: Halo 1 in jedem Prozess, Halo 2 für den ganzen Container auf einem tmpfs | [AQUARIUM_CORE.md](../../AQUARIUM_CORE.md#the-tank-and-its-parts) |
| **Externe Datenbanken** | PostgreSQL, MariaDB, MySQL oder eine SQLite-Datei für die Arbeitsdaten, und eine Sicherung bringt die Daten von jeder in jede andere | [Datenbank wechseln, Daten behalten](../../README.de.md#datenbank-wechseln-daten-behalten) |
| **Zugriff von außen** | Zugriffstoken, OAuth-Clients, MCP für KI-Agenten und eine API-Referenz, als Baustein | [docs/api.md](../../docs/api.md) |
| **Eine eigene Obergrenze** | `WEB_MAX_WORKERS` in `.env` begrenzt die Web-Worker, wenn Reef weniger vom Rechner nehmen soll | [docs/configuration.md](../../docs/configuration.md) |

## Wann eine andere besser passen wird

- **Aquarium Cove**, wenn dein Programm klein ist. Es ist in Entwicklung.
- **Aquarium Atoll**, wenn die Arbeit eine GPU oder mehrere eigene Container braucht. Es ist geplant.

Noch kann man keine von beiden benutzen. [Wie es weitergeht](../../README.de.md#wie-es-weitergeht) sagt, was sie werden.

## Damit anfangen

Heute gibt es nichts auszuwählen: Das Template ist Reef. Der [Schnellstart](../../README.de.md#schnellstart) führt dich
vom Knopf **Use this template** bis zum ersten Gespräch mit deinem Agenten. In deinem Projekt gibt es diesen Ordner
nicht mehr, seine Dateien liegen an ihrem Platz zwischen den anderen, und die Seite „Über“ deines Programms nennt die
Variante.

Wenn du Aquarium selbst entwickelst: Was in diesem Ordner liegt und wie sich die Varianten den Rest teilen, steht in
[docs/development.md](../../docs/development.md#variants).
