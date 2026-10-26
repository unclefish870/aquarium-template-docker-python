<!-- Template for the project README (DOC-04). The setup step replaces the template README with this file (SET-04).
Keep the section order. If the working language is German, add the bilingual notice and the complete German part
below the English part (DOC-06). Remove sections 6 and 11 if they do not apply. -->
# <program_name>

<One sentence: what the program does.>

<!-- 2. Bilingual notice, only with German as working language:
> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)
-->

[![CI](https://github.com/<owner>/<repo>/actions/workflows/ci.yml/badge.svg)](https://github.com/<owner>/<repo>/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/<owner>/<repo>)](https://github.com/<owner>/<repo>/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## What it does

<Purpose and for whom, in a short paragraph.>

## Features

- <feature>

## Screenshots

<Web interface only: screenshots from the Playwright tests.>

## Quick start

<Requirement in one sentence: Docker in a Linux environment – Linux itself, WSL2 on Windows, a Linux VM on
macOS (CTR-01).>

<Only the chosen deployment targets, each ready to copy. Example for plain Docker Compose:>

```bash
mkdir <program_name> && cd <program_name>
curl -LO https://raw.githubusercontent.com/<owner>/<repo>/main/deploy/compose/compose.yaml
docker compose up -d
```

Installation on every supported system: [docs/installation.md](docs/installation.md).

## Usage

- **Web interface:** <URL, first login>
- **Single commands:** `docker compose run --rm <program_name> <verb> <object> …`
- **Interactive shell:** `docker compose run --rm <program_name> shell`

## For AI agents and scripts

- Command reference: [docs/cli.md](docs/cli.md)
- Machine-readable command list: `<program_name> --help --json`
- MCP server: `<program_name> mcp --profile read` – setup per AI client in [docs/mcp.md](docs/mcp.md)
- Every command supports `--json`; exit codes are listed in [docs/operations.md](docs/operations.md).

## Configuration

<Overview of the most important settings.> Details: [docs/configuration.md](docs/configuration.md).

## Backup and restore

<Overview: where backups go, how to restore.> Details: [docs/backup.md](docs/backup.md).

## Updating

<Pull the new image and restart; migrations run automatically after a backup. Rollback: see docs/installation.md.>

## Documentation

All documents: [docs/index.md](docs/index.md).

## Security

Please report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License

<license chosen by the user (LIC-01)>, see [LICENSE](LICENSE). Copyright (c) <year> <project owner>.
Third-party components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Credits

Built with [Aquarium](https://github.com/unclefish870/aquarium-template-docker-python) (MIT, Copyright (c) 2026 Andreas
Manz [unclefish870]).
