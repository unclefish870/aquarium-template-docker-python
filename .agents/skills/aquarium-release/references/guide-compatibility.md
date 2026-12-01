# Breaking or not

How the agent decides whether a change breaks something users rely on, how it finds every such change before a
version, and how it keeps a change compatible when that is possible. The number that follows is REL-08
([guide-versions.md](guide-versions.md)).

A user updates by starting the newer version. Everything that worked before must work after a MINOR or PATCH
update without the user doing anything. Whatever would make them act is breaking.

## 1. The public surface

| Surface | Where it is described | Breaks when |
| --- | --- | --- |
| Commands, objects, options, arguments | `docs/cli.md` (generated from the catalog) | removed, renamed, an option becomes required, an argument changes its meaning or its unit |
| `--json` output | the catalog, `schema_version` | a field removed or renamed, its type or meaning changed, `schema_version` raised |
| Exit codes | ARC-11, `docs/operations.md` | a case gets a different code |
| HTTP API below `/api/v1/` | `docs/openapi.json` (generated) | an endpoint, a parameter or a response field removed or renamed, a parameter becomes required, a status code changes |
| MCP tools (block `external-access`) | the catalog, `docs/mcp.md` | as the API |
| Settings | `config/settings/settings.xml`, the table in `docs/configuration.md` | a key removed or renamed, its type or unit changed, its default changes behaviour |
| Environment variables | `config/build/environment.toml`, `docs/configuration.md` | a name removed or renamed, its meaning changed |
| Data | the migrations, `docs/data.md` | data cannot be read, or something stored is lost (never allowed: §4) |
| `/config` and `/data` | the data map, `docs/data.md` | a file or folder users or their tools read or write moves |
| Deployment files | `deploy/<target>/`, `docs/installation.md` | a port, a volume, a secret's name, the user ID or a required variable changes |
| Events and error IDs | `docs/operations.md` | an event users alert on is renamed or no longer sent |
| Backups | `docs/backup.md` | an older backup can no longer be restored |
| Roles and permissions | UI-04 | an account loses a command it had |
| Image tags | REL-09 | a tag scheme changes |

Not part of the surface: how the interface looks and where things are on a page, texts and translations, the
program's internals (module layout, functions, tables as such), log lines other than the event names, performance
within the documented limits. A change there is not breaking; one users will notice is named in the changelog.

## 2. Compatible, breaking, or a fix

| Change | Kind |
| --- | --- |
| a new command, option with a default that keeps the old behaviour, endpoint, optional field, setting with a default that keeps the old behaviour | compatible (MINOR) |
| a new field in a `--json` result or an API response | compatible (MINOR) |
| a new behaviour switched on by a setting whose default keeps the old one | compatible (MINOR) |
| a new look, a new layout, new texts | compatible; named when visible |
| a bug fixed whose old behaviour was clearly wrong (a wrong total, a crash, a check that let invalid data through) | a fix (PATCH), named in the changelog |
| something removed, renamed, its meaning changed | breaking |
| a default of behaviour changed (what runs, when, how often, what is kept) | breaking |
| an input refused that used to be accepted, unless it was invalid and harmed data | breaking |
| a manual step after the update (a new required secret, a new volume, a changed port) | breaking |
| a raised requirement of the host (more memory, a newer Docker, another architecture dropped) | breaking |

**A rename is always breaking.** Every command, object and option has exactly one name (CLI-08): the old name cannot
stay beside the new one as an alias. A rename therefore waits for the next MAJOR version (in 0.x the next MINOR).

**When in doubt, it is breaking.** A wrong MINOR costs users a broken system; a cautious MAJOR costs them one look at
the changelog.

## 3. Finding every change since the last version

Never from memory and never from the commit subjects alone: the diff against the last version tag shows what really
changed.

```bash
LAST=$(git describe --tags --abbrev=0 --match 'v[0-9]*' --exclude '*-*')
git diff --stat "$LAST"..HEAD -- docs/cli.md docs/openapi.json docs/configuration.md docs/data.md docs/mcp.md \
  config/settings/settings.xml config/build/environment.toml deploy/ docs/installation.md
git diff "$LAST"..HEAD -- docs/cli.md docs/configuration.md config/build/environment.toml | grep -E '^-[^-]'
git diff --name-status "$LAST"..HEAD -- 'src/app/**/migrations/*.py'
git diff "$LAST"..HEAD -- docs/operations.md | grep -E '^-\|'
```

- Lines removed (`-`) from the generated references are the candidates: a command, an option, a setting or an
  endpoint that is gone or changed.
- With the block `external-access`, `scripts/dev python3 scripts/api_stability.py` compares the API document with the last
  version from `1.0.0` on in every fast gate; a change it rates breaking already fails there.
- New migrations are read one by one: does each keep every stored value, and does it run without the user?
- Every removed line is checked against §1 and §2; each breaking one needs its commit with `!` and `BREAKING CHANGE:`,
  or, if the commit missed it, a line in the migration section ([guide-changelog.md](guide-changelog.md) §3).

## 4. Data is never broken

User data moves forward with the program, in every version:

- every schema change comes with its Django migration, which runs by itself at start after a backup (DAT-04);
- a renamed or moved value is carried over by a data migration in the same version, never left for the user;
- a migration is tested from the state of the last version with data in it;
- nothing a user stored is dropped silently; when the program stops keeping something, the version keeps the old
  data readable or exports it, and the changelog says where it went.

The older program refuses data a newer one migrated; the way back is the backup the update made (REL-09).

## 5. Keeping a change compatible

| Instead of | Do |
| --- | --- |
| changing what an option or setting does | a new option or setting; the old one keeps its meaning |
| changing a default of behaviour | the new behaviour behind a setting whose default is the old one; the default may flip in the next MAJOR |
| removing a command, option, setting or field | keep it working, mark it deprecated in its help text, in `docs/` and under "Deprecated" in the changelog, and remove it in the next MAJOR |
| making an argument or a parameter required | give it a default that reproduces the old behaviour |
| refusing input that used to work | accept it as before and warn in the log, or convert it; refuse only in the next MAJOR |
| removing a field from `--json` or an API response | keep it until the next MAJOR, even when nothing in the program reads it |
| moving a file in `/config` or `/data` that users touch | move it with a migration and leave nothing behind that they would miss |
| a breaking change of the API (block `external-access`) | add it beside the old one, or wait for `/api/v2/` |

A deprecated thing keeps working until it is removed; deprecation only announces. The removal is a breaking change of
its own and goes into the migration section of the MAJOR version.

## 6. When a break cannot be avoided

Some changes have no compatible form: a rename, a dropped function, a changed unit, a new required secret. Then:

1. the commit carries `!` and `BREAKING CHANGE:` with what users must do (GIT-08);
2. the version is a MAJOR one (in 0.x a MINOR one);
3. the changelog's migration section shows every step, with before and after ([guide-changelog.md](guide-changelog.md));
4. the user is told at the milestone end what breaks and for whom; in a project that publishes, they may choose to
   collect more breaking changes into one MAJOR version before publishing (guide-publishing.md §1).

Never split a breaking change to slip one half into a MINOR version.
