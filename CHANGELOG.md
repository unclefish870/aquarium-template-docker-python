# Changelog

All notable changes to Aquarium are documented in this file.

## [1.0.0] - 2026-12-04

### Highlights

This is the first public release of Aquarium. Earlier 0.x prototypes were built and tested locally on x86-64 and ARM64 across the full quality gates, mutation testing, browser tests, load tests and real-project trials before stabilizing the 1.0.0 baseline.

### Added

- **Core runtime:** supervised single-container Python 3.15 + Django 6.1 + Granian 2.8 + Vue 3.5 + Tabler 1.7 stack with SQLite multi-writer concurrency (`sqlite-multiwriter` and `scratchvfs`), bounded tmpfs caching (`diskcache`), memory regulator with emergency modes, job queue, schedules, streaming transfers and atomic backups/restores.
- **Optional building blocks:** `two-factor`, `backup-encryption`, `external-access` (external HTTP API with OAuth2/tokens and MCP server), `external-connections` (outbound HTTP gateway and webhooks), `installable-app`, `sortable`, `dashboard`, `panes`, `feedback` and `external-db` (PostgreSQL gateway with Alembic migrations), all cleanly removable via `scripts/prune`.
- **Reproducible supply chain:** pinned Debian snapshot, `python-build-standalone`, `uv.lock`, `package-lock.json`, 5-day release cooldown, SHA-256 verification in the `fetch` stage, offline build stages, license inventory and release toolchain bundling.
- **Agent skill suite and rules:** 23 domain-focused Aquarium skills under `.agents/skills/`, thin `.claude/skills/` pointers, path-scoped hints, post-edit formatting hooks, offline Tabler reference and a chat package under `chat/`.
- **Quality gates and CI/CD:** `scripts/gates` (`fast`, `check`, `full`, `mutation`), native multi-arch GitHub Actions workflows (`ci.yml`, `release.yml`), Dependabot settings for projects on GitHub, `actionlint`, `zizmor` and `git-cliff` changelog generation.
