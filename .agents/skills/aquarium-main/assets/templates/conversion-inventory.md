<!-- Template for records/conversion/inventory.md (CNV-02, CNV-11). Write it in the working language. Never copy
secret values into this file (SEC-06). -->
# Conversion Inventory: <program_name>

Date: <YYYY-MM-DD>
Source: <repository URL or inbox/ path>
Chosen conversion way: <Way A: Aquarium into existing repo / Way B: program into template> (CNV-01)

## 1. Python & Docker suitability assessment (CNV-11)

Verdict: <Suitable for Aquarium / Not suitable — explain why>

| Constraint | Assessment | Evidence / Notes |
| --- | --- | --- |
| Runs as a Python Linux Docker app | <yes / no> | <…> |
| CPU-only compute (no GPU, CTR-09) | <yes / no> | <…> |
| Non-root, read-only program filesystem (CTR-07, SEC-10) | <yes / no> | <…> |
| Web interface + CLI + HTTP API feasible (UI-01) | <yes / no> | <…> |
| Licenses compatible with LIC-02 / PRI-08 | <yes / no> | <…> |

## 2. Origin tool and stack proximity (CNV-02, CNV-11)

- **Origin tool:** <hand-written / Lovable / Bolt / v0 / Replit / Figma Make / other — identified directly from the
  repository, no percentages>
- **Existing language(s) and frameworks:** <…>
- **Backend proximity to Aquarium:** <modular Python (adapt into Aquarium modules) / non-modular Python (extract logic
  into Aquarium modules) / other language or binary (full Python rebuild or reverse engineering)>
- **Frontend proximity to Aquarium:** <already Tabler (faster transfer) / other web UI (full rebuild in Vue 3 +
  BootstrapVueNext + Tabler Sass + ui.json + Lucide) / no web interface (build new Aquarium UI per UI-01)>
- **Estimated rebuild spectrum:** <light adaptation / partial rebuild / full reimplementation>

## 3. AI-prototype and legacy pitfalls checklist (CNV-02)

Check every item directly in the source material. Never copy secret values into this table.

| # | Pitfall | Found? | Where (file / line) | Mandatory action |
| --- | --- | --- | --- | --- |
| 1 | Secrets or keys in browser-exposed variables (`VITE_*`, `NEXT_PUBLIC_*`, `REACT_APP_*`, `NUXT_PUBLIC_*`) | <yes / no> | <…> | Move to Docker secrets under `/run/secrets` (SEC-05); revoke if leaked (CNV-07) |
| 2 | Service keys, admin tokens or DB credentials in frontend code or client config (Supabase, Firebase, third-party APIs) | <yes / no> | <…> | Remove from frontend; route through backend `outgoing` / secrets (SEC-05, UI-20) |
| 3 | Duplicate lockfiles or mixed package managers (`package-lock.json` + `yarn.lock`/`pnpm-lock.yaml`/`bun.lockb`, etc.) | <yes / no> | <…> | Consolidate to `uv.lock` and `frontend/package-lock.json` (CTR-05, FMT-14) |
| 4 | Hardcoded ports, hostnames, absolute paths, or writes into the code directory | <yes / no> | <…> | Move to Aquarium settings, `/config` and `/data` gateways (CTR-07, CTR-13, SEC-03) |
| 5 | Unauthenticated endpoints, missing CSRF/origin checks, `ALLOWED_HOSTS = ["*"]`, `verify=False`, or client-only auth | <yes / no> | <…> | Enforce Django session / OAuth + role checks and strict web protections (SEC-01, SEC-08, SEC-09, UI-18) |
| 6 | Direct browser-to-database/third-party calls or business state in `localStorage`/IndexedDB | <yes / no> | <…> | Move behind backend use cases, catalog API and gateways (ARC-14, DAT-01, STK-04) |
| 7 | External CDN scripts, remote fonts, or inline `<script>`/`<style>` violating offline image and strict CSP | <yes / no> | <…> | Self-host or replace with Aquarium package assets; enforce CSP (PRI-15, SEC-08, STK-04) |

## 4. Structure, entry points, commands and screens

- **Directory layout and entry points:** <…>
- **Existing commands / CLI / API routes / background jobs:** <…>
- **Existing screens (reference screenshots saved in `records/conversion/screens/`):**

| Screen | Route / trigger | Screenshot file | Key functions shown |
| --- | --- | --- | --- |
| `<name>` | `<route>` | `records/conversion/screens/<name>.png` | <…> |

## 5. Dependencies, external tools and licenses (CNV-08)

| Component | Version | Kind (Python / npm / OS / binary) | License | Notes / Aquarium equivalent |
| --- | --- | --- | --- | --- |
| `<name>` | `<ver>` | <…> | <SPDX or unclear> | <…> |

## 6. Existing tests

- **Test suite and framework:** <…>
- **Run result (in container or playground, PRI-15):** <pass / fail / none>
- **Gaps to cover with characterization tests (CNV-05):** <…>

## 7. Data formats, configuration and persistence

- **Configuration files and environment variables:** <…>
- **Databases, files and schemas (approximate sizes):** <…>
- **Where user data lives today (migration input for CNV-10):** <…>

## 8. Secrets found (never copy values here, SEC-06, CNV-07)

| Location (file / commit / env) | Kind of secret | Revocation / rotation needed? |
| --- | --- | --- |
| <none or path> | <…> | <yes / no> |

## 9. Current deployment and runtime

- **How it is built and run today:** <…>
- **Volumes, ports, schedules, external services:** <…>

## 10. Existing Git repository (Way A only, CNV-07)

- **Default branch and open branches (merge / keep / delete decision):** <…>
- **Remotes and hosting (already published?):** <…>
- **Tags, CI workflows, files > 100 MiB, repository settings:** <…>
