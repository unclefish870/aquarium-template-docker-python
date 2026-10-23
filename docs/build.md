# Build and toolchain · Build und Toolchain

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

How the image is built, why it brings everything with it, where the files it is built from live, and how they are
kept current.

### Why Aquarium bundles everything

The image contains everything the program needs, and the build installs only from a fixed set of files with known
checksums, the toolchain. That is unusual: most projects install from PyPI and other package indexes while they
build. The reasons come in three levels, followed by the costs.

#### What you get: a finished image

- **It starts in seconds.** Nothing is downloaded or compiled at start; large libraries are already in place.
- **Its parts were tested together.** System libraries and Python packages are fixed and were tested as one set.
- **It runs offline.** The container never downloads anything, at start or at runtime, model files included.
- **Nothing unpredictable happens at start.** The program files are read-only (CTR-07); what runs is what was tested.

You never install anything for the program: no `pip install`, no system package, no setup script (PRI-15).

#### Why the build installs only from the toolchain

- **Reproducible.** The same commit builds the same image years later, offline, because every file is archived with
  its SHA-256 and every build stage after `fetch` runs without network (CTR-04, CTR-05).
- **Supply chain.** Version pins do not protect against a malicious new release of a package or against a package of
  the same name from the wrong index. The toolchain changes only through a reviewed update, never during a build.
- **Availability.** Sources move or disappear: download pages change, projects change hands, packages are yanked. A
  toolchain release keeps every file the build needs (REL-01).
- **One set for the license audit.** The licenses are checked for exactly the files that are built in (LIC-02).
- **Old versions stay buildable.** Toolchain releases are never changed or overwritten.
- **The CI resolves nothing.** It builds from the same files as your computer.

#### Why not the usual alternatives

| Alternative | Why not |
| --- | --- |
| A lock file with hashes | Proves that a file is genuine, not that it is still available. |
| An own package mirror or proxy | One more service to run and secure. |
| Git LFS | Not available for GitHub template repositories, and its quotas limit downloads. |
| Everything in the repository | GitHub's file size limits, and every clone becomes slow. |

#### What it costs

- **Storage and upkeep.** Every new version of a package means new files in a new toolchain release
  (`scripts/update_toolchain`). Dependabot reports updates; its pull requests stay red until the toolchain is updated
  (REL-02).
- **A large first download.** The template's own toolchain holds about 1.2 GB for both architectures (about 0.6 GB
  for one), plus about 0.9 GB of source packages that only the license obligations need. A developer loads only
  their own architecture, once; the build caches it.
- **Very large files.** For packages or model files of several gigabytes, archiving every version costs more than it
  is worth to some users, and GitHub cannot store files of 2 GiB or more at all. Above a threshold such files may come
  directly from their source instead (see the size zones below).

#### Incidents that show the risk

- **ultralytics, December 2024.** Attackers compromised the project's GitHub Actions workflows, including a poisoned
  build cache, and published versions 8.3.41 and 8.3.42 with a cryptocurrency miner to PyPI; versions 8.3.45 and
  8.3.46 followed through a PyPI API token that had not been revoked. Anyone installing the newest version during the
  build received the miner. Source: [PyPI blog](https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/).
- **PyTorch nightly, 25 to 30 December 2022.** A package named `torchtriton` on PyPI took precedence over the
  dependency of the same name on PyTorch's own index; it read SSH keys and files and sent them away. Pins on the
  PyTorch package did not help. Source:
  [PyTorch blog](https://pytorch.org/blog/compromised-nightly-dependency/).
- **python-build-standalone, December 2024.** The project that supplies the Python runtime moved from its author to
  Astral; its repository is now `astral-sh/python-build-standalone`. Nothing went wrong, but every download address
  changed. Sources:
  [Gregory Szorc](https://gregoryszorc.com/blog/2024/12/03/transferring-python-build-standalone-stewardship-to-astral/),
  [Astral](https://astral.sh/blog/python-build-standalone).

### The toolchain

#### What it contains

| Kind | Content | Folder |
| --- | --- | --- |
| `python` | Python from python-build-standalone, per architecture (CTR-03) | `python/` |
| `wheel` | Python packages for runtime and development, per architecture where needed | `wheels/` |
| `tool` | bundled programs such as gitleaks, syft, Biome, Node.js | `tools/` |
| `browser` | the Chrome Headless Shell for Playwright | `browsers/` |
| `deb` | Ubuntu packages the base image lacks, for the dev stage only (git, the browser's libraries) | `debs/` |
| `npm` | the npm packages of `frontend/package-lock.json`, only those that install on Linux with glibc | `npm/` <!-- aquarium:block vue --> |
| `model` | model files, if the program has any | `models/` |
| `source`, `sbom` | source packages and SBOMs for the licenses; never read by the build | `sources/` |

Every file is stored exactly as its vendor delivers it, checked against the checksum the vendor publishes: PyPI for
wheels, the GitHub release for tools and Python, `SHASUMS256.txt` for Node.js, the signed Ubuntu index for packages and
sources, the integrity values of the lock file for npm packages. Chrome for Testing publishes no checksum: the x86-64
file is compared with Google's own copy, and the ARM64 file is recorded when it is first loaded. A file whose source
address did not change must keep its checksum.

#### Where it lives

- **Toolchain releases** of the repository: `toolchain-<date>` with the files for the build, and
  `toolchain-<date>-sources` with the source packages and SBOMs (REL-01, REL-04). A release holds at most 1000 files,
  which is why they are separate. An update release holds only the files that changed; every entry in
  `targets.toml` names the release of its file. Releases are never changed; a new version goes into a new release.
- **The local cache `toolchain/`.** Git ignores it except its `README.md` and `.dockerignore`.
  `scripts/update_toolchain fetch` fills it from the releases, with `gh` (private repositories too) or `curl`, and
  loads a damaged file again.

#### How the build uses it

The Dockerfile reads `toolchain/` as the named build context `toolchain`; its `.dockerignore` keeps the source
packages out, because the build never reads them. The `fetch` stage checks every file of the target architecture
against `targets.toml` and stops when files are missing or damaged, naming all of them. Only `fetch` may reach the
network, for files taken directly from their source. All later stages build without network (CTR-04).

```bash
docker buildx build --build-context toolchain=toolchain --target runtime .
```

`compose.yaml`, `compose.dev.yaml`, `scripts/dev` and `scripts/gates` pass the context themselves, and `scripts/dev`
runs `scripts/update_toolchain fetch` before every build.

### `config/build/targets.toml`

The single source for versions, checksums and sources of everything the build uses (PRI-13). Written by
`scripts/update_toolchain`, read by the Dockerfile, the scripts and the structural tests.

| Section | Content |
| --- | --- |
| `[standards]` | the Aquarium version the project is built with (REL-12) |
| `[python]` | Python version, python-build-standalone build and flavour |
| `[base_image]` | Ubuntu release, codename, glibc, the digests, the mirror |
| `[toolchain]` | the repository that holds the toolchain releases; the architectures the project builds, the only ones whose files are loaded |
| `[tools]` | versions of the bundled programs; the browser follows the Playwright pin |
| `[ubuntu_packages]` | snapshot time and the package groups per tool |
| `[[file]]` | one entry per file: `name`, `kind`, `tool`, `arch`, `sha256`, `size`, `source`, `from`, `release` |

`from` says where the build takes the file: `release` (the toolchain, through the local cache), `source` (directly
from its source in `fetch`, large zones only) or `sources` (never; for the licenses). An entry without `release` is
not uploaded yet. `update` keeps `from`, also for a new version of the same package or tool. A file the project adds
itself, such as a program called through a tool adapter, gets an entry of its own tool through
`scripts/update_toolchain add`; `update` leaves it unchanged. Other sections come before the `[[file]]` entries.

### Size zones and files directly from their source

Where a file of the project's toolchain lives depends on its size and on whether the project uses GitHub (REL-03).
The zones apply per file and per architecture.

| Zone | Size | With GitHub | Local only, and local first until the upload |
| --- | --- | --- | --- |
| Small | every file below 50 MiB and the whole set below 100 MiB | directly in Git | local Git |
| Medium | above the small zone, up to the threshold | the project's toolchain release | local Git |
| Large | a file of 500 MiB or more, or more than 2 GiB of additional packages per architecture | the toolchain release or directly from the source | local Git or directly from the source |
| Very large | a file of 2 GiB or more | only directly from the source, or a GPU vendor image that contains it | directly from the source |

**Directly from the source** means: only in the `fetch` stage, always with SHA-256 and source in `targets.toml`, never
at container start. The archive guarantee is lost: if the source disappears, that version can no longer be rebuilt,
though images already published remain. The choice is recorded as an ADR. Model files follow the same zones.

### Keeping the toolchain current

All commands run on the host; parts that need Python run in the dev container by themselves.

| Command | What it does |
| --- | --- |
| `scripts/update_toolchain fetch [--arch x86_64\|aarch64\|all]` | loads missing and damaged files from the releases into `toolchain/` (default: this computer's architecture) |
| `scripts/update_toolchain verify [--arch …]` | checks the SHA-256 of every file the build takes from `toolchain/` |
| `scripts/update_toolchain update` | brings the toolchain to the pins and versions: wheels, tools, Python, the browser, npm packages, Ubuntu packages, sources and SBOMs; rewrites `requirements*.txt`, `frontend/package-lock.json` and `targets.toml`; reports a newer Python (QUA-01) |
| `scripts/update_toolchain add --tool <name> --arch <arch> [--kind tool\|model] [--sha256 <hex>] [--from release\|source] <url>` | adds a file the project brings itself, one call per architecture: loads it, checks it against the vendor's SHA-256 (recorded on first download without one) and writes its entry; the stage that needs the file then copies it from `/fetch` |
| `scripts/update_toolchain upload [--confirm]` | uploads the files that are in no release yet; without `--confirm` it only shows what it would upload; an interrupted upload continues on the next run |
| `scripts/mirror_base_image [--confirm]` | copies the base image by digest into the project's registry (SET-08) |

After a Dependabot pull request or a new pin:

```bash
scripts/update_toolchain update
scripts/gates full
scripts/update_toolchain upload            # shows what would be published
scripts/update_toolchain upload --confirm  # only with the owner's permission (GIT-10)
```

`update` resolves every requirements file completely and offline before it writes anything; a missing dependency
stops it with the package's name. `update` and the `fetch` stage repeat server errors and lost connections up to
eight times; Ubuntu files fall back to the main archive under the same path. On another computer, before the new
files are uploaded, `scripts/dev` cannot fetch them; `update` then still runs and loads them itself.

<!-- aquarium:begin block vue -->
### Islands and the app with Vue

`frontend/` holds the Vue sources: `package.json` with exact versions, `package-lock.json` with the integrity checksum
of every package, and the configuration of Vite, TypeScript, ESLint and Vitest. `scripts/vue.py` installs the npm
packages offline from `toolchain/npm/` whenever `node_modules` does not match the lock file (`npm ci --offline`,
without install scripts), then runs the command:

| Command | What it does |
| --- | --- |
| `scripts/dev scripts/vue.py build` | builds the islands and the app into `src/app/entrypoints/web/static/build/vue/` |
| `scripts/dev scripts/vue.py watch` | rebuilds on every change |
| `scripts/dev scripts/vue.py check` | ESLint and `vue-tsc`; part of the fast gates, and of a commit that changes `frontend/` |
| `scripts/dev scripts/vue.py test` | Vitest; part of the full gates |
| `scripts/dev scripts/vue.py audit` | `npm audit`: known vulnerabilities of every locked package; part of the full gates (SEC-13), the one command that asks the registry |

The Dockerfile runs the same build in a stage of its own, `frontend`, with Node.js and the npm packages from `fetch`;
only the built files go on to `build`, so Node.js, `node_modules` and the sources never reach the image, and a change of
the Python sources does not build the frontend again. The build is never committed; without it the pages show what the
server renders. An island is an element with `data-island="<name>"` and its props as JSON in `data-props`;
`frontend/src/islands.ts` names the components.
<!-- aquarium:end block vue -->
<!-- aquarium:begin block vue-app -->
The app lives under `/app/`: the server answers every address below it with the same page, and Vue Router shows the
view.
<!-- aquarium:end block vue-app -->
<!-- aquarium:begin block vue -->
A new npm package goes into `package.json` with an exact version and into the `npm` list of its block in
`config/build/blocks.toml`; then `scripts/update_toolchain update` brings the lock file up to date and loads the
packages (PRI-07, with license check). If a download or check fails, the old lock file is put back. A package under a
weak copyleft license whose files are in the toolchain release gets its source archive in `[npm_sources]` of
`targets.toml` (REL-04).

<!-- aquarium:end block vue -->
### The base image, its sources and SBOM

The base image is the current Ubuntu LTS release, pinned by its index digest (CTR-02). A new project first uses the
Aquarium copy and then its own, with the same digest (SET-08). Distributing an image distributes every component of
every layer, including GPL components of the base. The sources release therefore contains the source packages of the
exact versions in the base image and in the Ubuntu packages of the toolchain, and an SPDX SBOM of the base image per
architecture (REL-04, LIC-05). This follows the usual interpretation of the license obligations and is not legal
advice.

### Releases

A program is delivered three ways: the Dockerfile in the repository, the image in `ghcr.io`, and an image archive
`.tar` per release for offline installation (CTR-14). Images are multi-arch for the chosen architectures (CTR-06).
Toolchain releases and the base image mirror are separate from program releases and are marked as not latest. Every
publication needs the owner's permission (GIT-10).

### Standards updates

The project records its Aquarium version in `[standards]`. `scripts/update_standards` fetches newer versions of the
rules from the template repository and replaces only template-owned files; pruned blocks stay pruned (REL-12). The
agent recommends an update when one is available; the owner decides.

---

## Deutsch

Wie das Image gebaut wird, warum es alles mitbringt, wo die Dateien liegen, aus denen es gebaut wird, und wie sie
aktuell gehalten werden.

### Warum Aquarium alles mitliefert

Das Image enthält alles, was das Programm braucht, und der Build installiert nur aus einem festen Satz von Dateien
mit bekannten Prüfsummen, der Toolchain. Das ist ungewöhnlich: Die meisten Projekte installieren beim Bauen aus PyPI
und anderen Paketquellen. Die Gründe kommen in drei Ebenen, danach die Kosten.

#### Was Sie bekommen: ein fertiges Image

- **Es startet in Sekunden.** Beim Start wird nichts geladen oder kompiliert; große Bibliotheken sind schon da.
- **Seine Teile wurden zusammen getestet.** Systembibliotheken und Python-Pakete stehen fest und wurden als ein Satz
  getestet.
- **Es läuft offline.** Der Container lädt nie etwas, weder beim Start noch im Betrieb, auch keine Modelldateien.
- **Beim Start passiert nichts Unvorhersehbares.** Die Programmdateien sind nur lesbar (CTR-07); es läuft, was getestet
  wurde.

Sie installieren nie etwas für das Programm: kein `pip install`, kein Systempaket, kein Einrichtungsskript (PRI-15).

#### Warum der Build nur aus der Toolchain installiert

- **Reproduzierbar.** Derselbe Commit ergibt Jahre später dasselbe Image, offline, weil jede Datei mit ihrer SHA-256
  archiviert ist und jede Build-Stufe nach `fetch` ohne Netz läuft (CTR-04, CTR-05).
- **Lieferkette.** Versions-Pins schützen nicht vor einer bösartigen neuen Version eines Pakets oder vor einem
  gleichnamigen Paket aus der falschen Quelle. Die Toolchain ändert sich nur durch ein geprüftes Update, nie während
  eines Builds.
- **Verfügbarkeit.** Quellen ziehen um oder verschwinden: Download-Seiten ändern sich, Projekte wechseln den Besitzer,
  Pakete werden zurückgezogen. Ein Toolchain-Release hält jede Datei, die der Build braucht (REL-01).
- **Ein Satz für die Lizenzprüfung.** Geprüft werden genau die Dateien, die eingebaut werden (LIC-02).
- **Alte Versionen bleiben baubar.** Toolchain-Releases werden nie geändert oder überschrieben.
- **Die CI löst nichts auf.** Sie baut aus denselben Dateien wie Ihr Rechner.

#### Warum nicht die üblichen Alternativen

| Alternative | Warum nicht |
| --- | --- |
| Eine Lock-Datei mit Hashes | Beweist, dass eine Datei echt ist, nicht, dass sie noch verfügbar ist. |
| Ein eigener Paketspiegel oder Proxy | Ein weiterer Dienst, der betrieben und abgesichert werden muss. |
| Git LFS | In GitHub-Template-Repositories nicht verfügbar, und seine Kontingente begrenzen Downloads. |
| Alles im Repository | GitHubs Größengrenzen für Dateien, und jeder Clone wird langsam. |

#### Was es kostet

- **Speicher und Pflege.** Jede neue Version eines Pakets bedeutet neue Dateien in einem neuen Toolchain-Release
  (`scripts/update_toolchain`). Dependabot meldet Updates; seine Pull Requests bleiben rot, bis die Toolchain
  aktualisiert ist (REL-02).
- **Ein großer erster Download.** Die Toolchain des Templates umfasst etwa 1,2 GB für beide Architekturen (etwa
  0,6 GB für eine), dazu etwa 0,9 GB Quellpakete, die nur die Lizenzpflichten brauchen. Ein Entwickler lädt nur
  seine eigene Architektur, einmal; der Build hält sie im Cache.
- **Sehr große Dateien.** Bei Paketen oder Modelldateien von mehreren Gigabyte kostet es manche Nutzer mehr, als es
  ihnen bringt, jede Version zu archivieren, und Dateien ab 2 GiB kann GitHub gar nicht speichern. Ab einer Schwelle
  dürfen solche Dateien stattdessen direkt von ihrer Quelle kommen (siehe die Größenzonen unten).

#### Vorfälle, die das Risiko zeigen

- **ultralytics, Dezember 2024.** Angreifer kompromittierten die GitHub-Actions-Workflows des Projekts, auch über
  einen vergifteten Build-Cache, und veröffentlichten die Versionen 8.3.41 und 8.3.42 mit einem
  Kryptowährungs-Miner auf PyPI; 8.3.45 und 8.3.46 folgten über ein PyPI-API-Token, das nicht widerrufen worden war.
  Wer beim Bauen die neueste Version installierte, bekam den Miner. Quelle:
  [PyPI-Blog](https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/).
- **PyTorch nightly, 25. bis 30. Dezember 2022.** Ein Paket namens `torchtriton` auf PyPI hatte Vorrang vor der
  gleichnamigen Abhängigkeit aus PyTorchs eigener Paketquelle; es las SSH-Schlüssel und Dateien und schickte sie weg.
  Pins auf das PyTorch-Paket halfen nicht. Quelle:
  [PyTorch-Blog](https://pytorch.org/blog/compromised-nightly-dependency/).
- **python-build-standalone, Dezember 2024.** Das Projekt, das die Python-Laufzeit liefert, ging von seinem Autor an
  Astral über; sein Repository heißt jetzt `astral-sh/python-build-standalone`. Nichts ging schief, aber jede
  Download-Adresse änderte sich. Quellen:
  [Gregory Szorc](https://gregoryszorc.com/blog/2024/12/03/transferring-python-build-standalone-stewardship-to-astral/),
  [Astral](https://astral.sh/blog/python-build-standalone).

### Die Toolchain

#### Was sie enthält

| Art | Inhalt | Ordner |
| --- | --- | --- |
| `python` | Python aus python-build-standalone, je Architektur (CTR-03) | `python/` |
| `wheel` | Python-Pakete für Laufzeit und Entwicklung, je Architektur, wo nötig | `wheels/` |
| `tool` | mitgelieferte Programme wie gitleaks, syft, Biome, Node.js | `tools/` |
| `browser` | die Chrome Headless Shell für Playwright | `browsers/` |
| `deb` | Ubuntu-Pakete, die dem Basis-Image fehlen, nur für die dev-Stufe (git, die Bibliotheken des Browsers) | `debs/` |
| `npm` | die npm-Pakete aus `frontend/package-lock.json`, nur die, die sich unter Linux mit glibc installieren | `npm/` <!-- aquarium:block vue --> |
| `model` | Modelldateien, falls das Programm welche hat | `models/` |
| `source`, `sbom` | Quellpakete und SBOMs für die Lizenzen; der Build liest sie nie | `sources/` |

Jede Datei liegt genau so vor, wie ihr Hersteller sie liefert, geprüft gegen die Prüfsumme, die der Hersteller
veröffentlicht: PyPI für Wheels, das GitHub-Release für Werkzeuge und Python, `SHASUMS256.txt` für Node.js, der
signierte Ubuntu-Index für Pakete und Quellen, die Integritätswerte der Lock-Datei für npm-Pakete. Chrome for Testing
veröffentlicht keine Prüfsumme: Die x86-64-Datei wird mit Googles eigener Kopie verglichen, die ARM64-Datei beim ersten
Laden aufgezeichnet. Eine Datei, deren Quelladresse sich nicht geändert hat, muss ihre Prüfsumme behalten.

#### Wo sie liegt

- **Toolchain-Releases** des Repositorys: `toolchain-<date>` mit den Dateien für den Build und
  `toolchain-<date>-sources` mit den Quellpaketen und SBOMs (REL-01, REL-04). Ein Release fasst höchstens 1000
  Dateien, deshalb sind es zwei. Ein Update-Release enthält nur die geänderten Dateien; jeder Eintrag in
  `targets.toml` nennt das Release seiner Datei. Releases werden nie geändert; eine neue Version kommt in ein neues
  Release.
- **Der lokale Zwischenspeicher `toolchain/`.** Git ignoriert ihn bis auf seine `README.md` und `.dockerignore`.
  `scripts/update_toolchain fetch` füllt ihn aus den Releases, mit `gh` (auch private Repositories) oder `curl`, und
  lädt eine beschädigte Datei neu.

#### Wie der Build sie nutzt

Das Dockerfile liest `toolchain/` als benannten Build-Kontext `toolchain`; dessen `.dockerignore` lässt die
Quellpakete draußen, weil der Build sie nie liest. Die Stufe `fetch` prüft jede Datei der Zielarchitektur gegen
`targets.toml` und bricht ab, wenn Dateien fehlen oder beschädigt sind, und nennt sie alle. Nur `fetch` darf ins
Netz, für Dateien direkt von ihrer Quelle. Alle späteren Stufen bauen ohne Netz (CTR-04).

```bash
docker buildx build --build-context toolchain=toolchain --target runtime .
```

`compose.yaml`, `compose.dev.yaml`, `scripts/dev` und `scripts/gates` geben den Kontext selbst mit, und `scripts/dev`
führt vor jedem Build `scripts/update_toolchain fetch` aus.

### `config/build/targets.toml`

Die eine Quelle für Versionen, Prüfsummen und Quellen von allem, was der Build verwendet (PRI-13). Geschrieben von
`scripts/update_toolchain`, gelesen vom Dockerfile, den Skripten und den Strukturtests.

| Abschnitt | Inhalt |
| --- | --- |
| `[standards]` | die Aquarium-Version, mit der das Projekt gebaut wird (REL-12) |
| `[python]` | Python-Version, Build und Variante von python-build-standalone |
| `[base_image]` | Ubuntu-Version, Codename, glibc, die Digests, der Spiegel |
| `[toolchain]` | das Repository mit den Toolchain-Releases; die Architekturen, die das Projekt baut, nur für sie werden Dateien geladen |
| `[tools]` | Versionen der mitgelieferten Programme; der Browser folgt dem Playwright-Pin |
| `[ubuntu_packages]` | Zeitpunkt des Snapshots und die Paketgruppen je Werkzeug |
| `[[file]]` | ein Eintrag je Datei: `name`, `kind`, `tool`, `arch`, `sha256`, `size`, `source`, `from`, `release` |

`from` sagt, woher der Build die Datei nimmt: `release` (die Toolchain, über den lokalen Zwischenspeicher), `source`
(direkt von ihrer Quelle in `fetch`, nur große Zonen) oder `sources` (nie; für die Lizenzen). Ein Eintrag ohne
`release` ist noch nicht hochgeladen. `update` behält `from`, auch für eine neue Version desselben Pakets oder
Werkzeugs. Eine Datei, die das Projekt selbst ergänzt, etwa ein Programm hinter einem Tool-Adapter, bekommt über
`scripts/update_toolchain add` einen Eintrag mit eigenem Werkzeug; `update` lässt ihn unverändert. Andere Abschnitte
stehen vor den `[[file]]`-Einträgen.

### Größenzonen und Dateien direkt von der Quelle

Wo eine Datei der Projekt-Toolchain liegt, hängt von ihrer Größe ab und davon, ob das Projekt GitHub nutzt (REL-03).
Die Zonen gelten je Datei und je Architektur.

| Zone | Größe | Mit GitHub | Nur lokal, und erst lokal bis zum Upload |
| --- | --- | --- | --- |
| Klein | jede Datei unter 50 MiB und der ganze Satz unter 100 MiB | direkt in Git | lokales Git |
| Mittel | über der kleinen Zone, bis zur Schwelle | das Toolchain-Release des Projekts | lokales Git |
| Groß | eine Datei ab 500 MiB oder mehr als 2 GiB zusätzliche Pakete je Architektur | das Toolchain-Release oder direkt von der Quelle | lokales Git oder direkt von der Quelle |
| Sehr groß | eine Datei ab 2 GiB | nur direkt von der Quelle oder ein GPU-Hersteller-Image, das sie enthält | direkt von der Quelle |

**Direkt von der Quelle** heißt: nur in der Stufe `fetch`, immer mit SHA-256 und Quelle in `targets.toml`, nie beim
Start des Containers. Die Archivgarantie geht verloren: Verschwindet die Quelle, lässt sich diese Version nicht mehr
neu bauen; bereits veröffentlichte Images bleiben. Die Wahl wird als ADR festgehalten. Modelldateien folgen denselben
Zonen.

### Die Toolchain aktuell halten

Alle Befehle laufen auf dem Rechner; Teile, die Python brauchen, laufen von selbst im Dev-Container.

| Befehl | Was er tut |
| --- | --- |
| `scripts/update_toolchain fetch [--arch x86_64\|aarch64\|all]` | lädt fehlende und beschädigte Dateien aus den Releases nach `toolchain/` (Standard: die Architektur dieses Rechners) |
| `scripts/update_toolchain verify [--arch …]` | prüft die SHA-256 jeder Datei, die der Build aus `toolchain/` nimmt |
| `scripts/update_toolchain update` | bringt die Toolchain auf die Pins und Versionen: Wheels, Werkzeuge, Python, den Browser, npm-Pakete, Ubuntu-Pakete, Quellen und SBOMs; schreibt `requirements*.txt`, `frontend/package-lock.json` und `targets.toml` neu; meldet eine neuere Python-Version (QUA-01) |
| `scripts/update_toolchain add --tool <name> --arch <arch> [--kind tool\|model] [--sha256 <hex>] [--from release\|source] <url>` | ergänzt eine Datei, die das Projekt selbst mitbringt, ein Aufruf je Architektur: lädt sie, prüft sie gegen die SHA-256 des Herstellers (ohne eine wird sie beim ersten Laden aufgezeichnet) und schreibt ihren Eintrag; die Stufe, die die Datei braucht, kopiert sie dann aus `/fetch` |
| `scripts/update_toolchain upload [--confirm]` | lädt die Dateien hoch, die noch in keinem Release liegen; ohne `--confirm` zeigt es nur, was es hochladen würde; ein abgebrochener Upload geht beim nächsten Lauf weiter |
| `scripts/mirror_base_image [--confirm]` | kopiert das Basis-Image per Digest in die Registry des Projekts (SET-08) |

Nach einem Pull Request von Dependabot oder einem neuen Pin:

```bash
scripts/update_toolchain update
scripts/gates full
scripts/update_toolchain upload            # shows what would be published
scripts/update_toolchain upload --confirm  # only with the owner's permission (GIT-10)
```

`update` löst jede Requirements-Datei vollständig und offline auf, bevor es etwas schreibt; eine fehlende Abhängigkeit
stoppt es mit dem Namen des Pakets. `update` und die Stufe `fetch` wiederholen Serverfehler und abgebrochene
Verbindungen bis zu achtmal; Ubuntu-Dateien weichen auf das Hauptarchiv unter demselben Pfad aus. Auf einem anderen
Rechner, bevor die neuen Dateien hochgeladen sind, kann `scripts/dev` sie nicht holen; `update` läuft dann trotzdem
und lädt sie selbst.

<!-- aquarium:begin block vue -->
### Inseln und App mit Vue

`frontend/` enthält die Vue-Quellen: `package.json` mit genauen Versionen, `package-lock.json` mit der
Integritäts-Prüfsumme jedes Pakets und die Konfiguration von Vite, TypeScript, ESLint und Vitest. `scripts/vue.py`
installiert die npm-Pakete offline aus `toolchain/npm/`, sobald `node_modules` nicht zur Lock-Datei passt
(`npm ci --offline`, ohne Install-Skripte), und führt dann den Befehl aus:

| Befehl | Was er tut |
| --- | --- |
| `scripts/dev scripts/vue.py build` | baut die Inseln und die App nach `src/app/entrypoints/web/static/build/vue/` |
| `scripts/dev scripts/vue.py watch` | baut bei jeder Änderung neu |
| `scripts/dev scripts/vue.py check` | ESLint und `vue-tsc`; Teil der schnellen Gates und eines Commits, der `frontend/` ändert |
| `scripts/dev scripts/vue.py test` | Vitest; Teil der vollen Gates |
| `scripts/dev scripts/vue.py audit` | `npm audit`: bekannte Schwachstellen jedes Pakets der Lock-Datei; Teil der vollen Gates (SEC-13), der einzige Befehl, der die Registry fragt |

Das Dockerfile führt denselben Build in einer eigenen Stufe aus, `frontend`, mit Node.js und den npm-Paketen aus
`fetch`; nur die gebauten Dateien gehen weiter nach `build`, sodass Node.js, `node_modules` und die Quellen nie ins
Image kommen und eine Änderung der Python-Quellen das Frontend nicht neu baut. Der Build wird nie committet; ohne ihn
zeigen die Seiten, was der Server rendert. Eine Insel ist ein Element mit `data-island="<name>"` und ihren Props als
JSON in `data-props`; `frontend/src/islands.ts` nennt die Komponenten.
<!-- aquarium:end block vue -->
<!-- aquarium:begin block vue-app -->
Die App liegt unter `/app/`: Der Server beantwortet jede Adresse darunter mit derselben Seite, und Vue Router zeigt die
Ansicht.
<!-- aquarium:end block vue-app -->
<!-- aquarium:begin block vue -->
Ein neues npm-Paket kommt mit genauer Version in `package.json` und in die `npm`-Liste seines Bausteins in
`config/build/blocks.toml`; danach bringt `scripts/update_toolchain update` die Lock-Datei auf den Stand und lädt die
Pakete (PRI-07, mit Lizenzprüfung). Scheitert ein Download oder eine Prüfung, kommt die alte Lock-Datei zurück. Ein
Paket unter schwachem Copyleft, dessen Dateien im Toolchain-Release liegen, bekommt sein Quellarchiv über
`[npm_sources]` in `targets.toml` (REL-04).

<!-- aquarium:end block vue -->
### Das Basis-Image, seine Quellen und seine SBOM

Das Basis-Image ist die aktuelle Ubuntu-LTS-Version, festgelegt über ihren Index-Digest (CTR-02). Ein neues Projekt
nutzt zuerst die Aquarium-Kopie und dann eine eigene, mit demselben Digest (SET-08). Wer ein Image verteilt, verteilt
jeden Bestandteil jeder Schicht, auch GPL-Bestandteile der Basis. Das Quell-Release enthält deshalb die Quellpakete
der genauen Versionen im Basis-Image und in den Ubuntu-Paketen der Toolchain sowie eine SPDX-SBOM des Basis-Images
je Architektur (REL-04, LIC-05). Das folgt der üblichen Auslegung der Lizenzpflichten und ist keine Rechtsberatung.

### Releases

Ein Programm wird auf drei Wegen ausgeliefert: das Dockerfile im Repository, das Image in `ghcr.io` und ein
Image-Archiv `.tar` je Release für die Installation ohne Internet (CTR-14). Images sind Multi-Arch für die gewählten
Architekturen (CTR-06). Toolchain-Releases und der Spiegel des Basis-Images sind von den Programm-Releases getrennt
und als „nicht latest“ markiert. Jede Veröffentlichung braucht die Erlaubnis des Eigentümers (GIT-10).

### Standards-Updates

Das Projekt hält seine Aquarium-Version in `[standards]` fest. `scripts/update_standards` holt neuere Versionen der
Regeln aus dem Template-Repository und ersetzt nur Dateien, die dem Template gehören; entfernte Bausteine bleiben
entfernt (REL-12). Der Agent empfiehlt ein Update, wenn eines verfügbar ist; der Eigentümer entscheidet.
