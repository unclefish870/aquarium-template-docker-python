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
| `config/settings/user_settings.default.xml` | template of the user settings | the developer | replaced |
| `/data/settings/user_settings.xml` | your settings | the program, through `set` | never touched |
| `pyproject.toml`, `config/build/*.toml` | name, version, build | the developer | replaced |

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
| `log.file_max_bytes` | whole number | `10000000` | no | – | size at which a log file is rotated |
| `log.file_count` | whole number | `5` | no | – | rotated files kept per log file |
| `ui.language` | `en`, `de` | `en` | yes | – | language of messages; `--lang` overrides it for one call |
| `external_paths` | folders by name | none | no | – | folders of processed data outside the program |

### External folders

A program that processes your files, for example photos on a NAS share, reads them from a folder you mount into the
container. Each such folder is listed in `external_paths` with its container path, whether the program may only read
it, and its purpose:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Commands accept paths only below `/data`, `/backups` and these folders.

### Format exceptions

Formats other than TOML, YAML, JSON, XML and CSV appear only where a tool requires them: `requirements*.txt` (pip),
`compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, the SPDX SBOM,
`.agents/skills/aquarium/SHA256SUMS` (checksums of the rule files, `sha256sum` format) and the JSON output of the
command line (`--json`). Logs are plain text in logfmt.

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
| `config/settings/user_settings.default.xml` | Vorlage der Nutzereinstellungen | der Entwickler | ersetzt |
| `/data/settings/user_settings.xml` | Ihre Einstellungen | das Programm, über `set` | nie angefasst |
| `pyproject.toml`, `config/build/*.toml` | Name, Version, Build | der Entwickler | ersetzt |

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
| `log.file_max_bytes` | ganze Zahl | `10000000` | nein | – | Größe, ab der eine Log-Datei rotiert wird |
| `log.file_count` | ganze Zahl | `5` | nein | – | aufbewahrte rotierte Dateien je Log-Datei |
| `ui.language` | `en`, `de` | `en` | ja | – | Sprache der Meldungen; `--lang` überschreibt sie für einen Aufruf |
| `external_paths` | Ordner nach Name | keine | nein | – | Ordner mit verarbeiteten Daten außerhalb des Programms |

### Externe Ordner

Ein Programm, das Ihre Dateien verarbeitet, etwa Fotos auf einer NAS-Freigabe, liest sie aus einem Ordner, den Sie in
den Container einhängen. Jeder solche Ordner steht in `external_paths` mit seinem Pfad im Container, ob das Programm
ihn nur lesen darf, und seinem Zweck:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

Befehle nehmen Pfade nur unter `/data`, `/backups` und diesen Ordnern an.

### Formatausnahmen

Andere Formate als TOML, YAML, JSON, XML und CSV kommen nur vor, wo ein Werkzeug sie verlangt: `requirements*.txt`
(pip), `compose*.yaml`, `.pre-commit-config.yaml`, `devcontainer.json`, `.aider.conf.yml`, die SPDX-SBOM,
`.agents/skills/aquarium/SHA256SUMS` (Prüfsummen der Regeldateien, Format von `sha256sum`) und die JSON-Ausgabe der
Befehlszeile (`--json`). Logs sind Klartext im logfmt-Format.
