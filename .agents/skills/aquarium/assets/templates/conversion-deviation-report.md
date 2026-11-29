<!-- Template for records/conversion/deviation-report.md (CNV-03, CNV-11). Write it in the working language. -->
# Conversion Deviation Report: <program_name>

Date: <YYYY-MM-DD>
Inventory: [inventory.md](inventory.md)
Status: <draft / approved on YYYY-MM-DD by …> (`migration`, PLN-05)

## 1. Conversion commitment (CNV-11)

- All fixed Aquarium rules apply in full: no shortcuts, no half implementations, no second path beside Aquarium's
  built-in mechanisms (STK-01, STK-05).
- Rebuild scope accepted: <light adaptation / partial rebuild / full reimplementation> (from
  [inventory.md](inventory.md)).
- Only genuinely new domain functions that Aquarium does not cover are added as Aquarium modules (ARC-02–ARC-05,
  ARC-13) and extensions with ADRs (STK-06).

## 2. Rule-area assessment (CNV-03)

| Rule area | Status | Current state | Aquarium means to use / rebuild plan | Effort | Rule IDs |
| --- | --- | --- | --- | --- | --- |
| Architecture & modules | <complies / deviates / n/a> | <…> | <domain/application/adapters, catalog, bootstrap> | <small / medium / large> | ARC-01–ARC-15 |
| Package & tools | <complies / deviates / n/a> | <…> | <replace overlaps per STK-02; extend only per STK-06> | <…> | STK-01–STK-07 |
| Data formats & settings | <complies / deviates / n/a> | <…> | <TOML/YAML/JSON/XML/CSV> | <…> | FMT-01–FMT-14 |
| Persistence, jobs & backup | <complies / deviates / n/a> | <…> | </config SQLite+multiwriter, /data gateways, queue, backup> | <…> | DAT-01–DAT-18, BAK-01–BAK-09 |
| CLI & shell | <complies / deviates / n/a> | <…> | <command catalog, fixed verbs, `--json`, shell> | <…> | CLI-01–CLI-12 |
| Interfaces, API & look | <complies / deviates / n/a> | <…> | <Vue 3 + BootstrapVueNext + Tabler Sass + ui.json + Lucide> | <…> | UI-01–UI-20 |
| Access from outside: API and MCP | <complies / deviates / n/a> | <…> | <block `external-access`: tokens, OAuth clients, MCP profiles> | <…> | UI-18, MCP-01–MCP-06 |
| Logging, audit & metrics | <complies / deviates / n/a> | <…> | <logfmt, event table, audit trail, `/metrics`> | <…> | LOG-01–LOG-14 |
| Security & auth | <complies / deviates / n/a> | <…> | <Django accounts/roles, `/run/secrets`, CSP, throttling> | <…> | SEC-01–SEC-13 |
| Container & deployment | <complies / deviates / n/a> | <…> | <debian:13-slim, uv/npm locks, `serve`, read-only, non-root> | <…> | CTR-01–CTR-16 |
| Documentation & records | <complies / deviates / n/a> | <…> | <DOC-03 set, `docs/functional-spec.md`, `records/`> | <…> | DOC-01–DOC-14 |
| Tests & quality gates | <complies / deviates / n/a> | <…> | <characterisation tests, pytest, Vitest, Playwright, gates> | <…> | QUA-01–QUA-16, CNV-05 |
| Licensing & notices | <complies / deviates / n/a> | <…> | <LIC-01–LIC-05, `THIRD_PARTY_NOTICES.md`, CNV-08> | <…> | LIC-01–LIC-05, CNV-08 |

## 3. Existing functions (including undocumented behaviour)

Every function found in the inventory is accounted for. Dropping a function is always the user's decision and becomes
a non-goal.

| Function | Current implementation | Target Aquarium module / command / view | Decision | Characterisation / AC ID |
| --- | --- | --- | --- | --- |
| `<name>` | `<file / route / job>` | `<module / verb noun / view>` | <keep / drop (user)> | <…> |

## 4. Pitfalls remediation (CNV-02)

Every AI-prototype or legacy pitfall recorded in [inventory.md](inventory.md) and how it is eliminated (never carried
over).

| Pitfall # | Finding | Mandatory fix | Verified by |
| --- | --- | --- | --- |
| <1–7 or none> | <…> | <…> | <gate / test> |

## 5. Overlapping files to merge (Way A, CNV-06)

Files present in both the existing repository and the Aquarium template (reported by `scripts/convert prepare`).

| Path | Existing content | Merge plan into Aquarium structure |
| --- | --- | --- |
| `<e.g. README.md, .gitignore, pyproject.toml>` | <…> | <…> |

## 6. Visual preservation and rule-forced UI differences (CNV-03, CNV-05)

- **Reference screenshots:** `records/conversion/screens/`
- **Transferred tokens:** `config/frontend/ui.json` (colours, fonts, spacing, sidebar, header)
- **Side-by-side comparison:** generated with
  `scripts/convert screens --old records/conversion/screens --new <dir> --out records/conversion/comparison`

| Screen / element | Original look | Nearest allowed Aquarium solution | Rule ID | User decision |
| --- | --- | --- | --- | --- |
| <…> | <…> | <…> | <e.g. UI-14 contrast, STK-02 Lucide> | <approved / adjusted> |

## 7. Explicit rule deviations requested by the user (PRI-05, PRI-06)

None. (Package tools under STK-05 are never eligible as a deviation.)

| Rule ID | Requested deviation | Consequences | ADR | User decision |
| --- | --- | --- | --- | --- |

## 8. User approval (`migration`, PLN-05)

- Approved by: <user name>
- Date: <YYYY-MM-DD>
- Notes: <…>
