<!-- Template for the project README (DOC-04). The setup step replaces the template README with this file (SET-04).
Keep the section order. Write it in the documentation languages (DOC-06); with English and German, add the notice and
the complete German part below the English part. Remove sections 6 and 11 if they do not apply. The setup step keeps
the CI badge only with the GitHub CI and the release badge only for a project that publishes (REL-11). -->
# <program_name>

<One sentence: what the program does.>

<!-- 2. Notice, only with English and German as documentation languages (DOC-06): one line in each language saying
that the English part comes first and is authoritative, then the links [English](#english) · [Deutsch](#deutsch). -->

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

- **Web interface:** <URL, first sign-in>
- **Single commands:** `docker compose exec app <program_name> <verb> <object> …` while the program runs; while it is
  stopped, `docker compose run --rm app <program_name> <verb> <object> …`
- **Interactive shell:** `docker compose exec app <program_name> shell`

## For AI agents and scripts

- Command reference: [docs/cli.md](docs/cli.md)
- Machine-readable command list: `<program_name> --help --json`; every command supports `--json`, exit codes are
  listed in [docs/operations.md](docs/operations.md).
- A short guide for agents: `/llms.txt` of the web interface (with a web interface).
- The HTTP API: the OpenAPI document `/api/openapi.json`, explained in [docs/api.md](docs/api.md).
- With an access token from another program or a service such as n8n: [docs/api.md](docs/api.md), "Access from
  outside" (only with access from outside).
- MCP server: `docker exec -i <container> <program_name> mcp --profile read`, setup per AI client in
  [docs/mcp.md](docs/mcp.md) (only with access from outside).
- Webhooks to other services: [docs/api.md](docs/api.md), "Webhooks" (only with connections to other services).
- The image names the same places in its labels: `docker inspect <image>`.

## Configuration

<Overview of the most important settings: changed with `set` (`--user` for your own preferences) or on the settings page, moved to
another installation as a JSON document with `export setting` and `import setting`, your own preferences with
`export preference` and `import preference` on your account page.> Details: [docs/configuration.md](docs/configuration.md).

## Backup and restore

<Overview: backups go to `/data/backups`, so put `/data` on another disk or a NAS share; how to restore, also
into a new installation from its setup page.> Details: [docs/backup.md](docs/backup.md).

## Updating

<Pull the new image and restart; the program backs up first (named after the previous version), then migrates; if a
migration fails, the data stays as it was and the previous image runs again. Rollback: see docs/installation.md.>

## Documentation

All documents: [docs/README.md](docs/README.md).

## Security

Please report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License

<license chosen by the user (LIC-01)>, see [LICENSE](LICENSE). Copyright (c) <year> <project owner>.
Third-party components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Credits

Built with [Aquarium](https://github.com/unclefish870/aquarium-template-docker-python) (MIT, Copyright (c) 2026 Andreas
Manz [unclefish870]).
