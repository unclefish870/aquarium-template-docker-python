# Aquarium Knowledge 4: Rule Index and Templates

> Aquarium v1.5.0-rc.1 — Generated from `.agents/skills/` (`scripts/chat_package.py`); do not edit.
> Complete rule index across every Aquarium skill plus all Markdown templates for records, reports, reviews, ADRs and project README.
> License text files in `assets/templates/licenses/` are omitted; `scripts/setup apply` writes `LICENSE`.

## Contents

- Rule index (`references/index.md`)
- Template `adr.md`
- Template `conversion-deviation-report.md`
- Template `conversion-inventory.md`
- Template `decisions.md`
- Template `final-report.md`
- Template `inbox-index.md`
- Template `milestone-report.md`
- Template `plan.md`
- Template `project-README.md`
- Template `records-README.md`
- Template `requirements.md`
- Template `review-acceptance.md`
- Template `review-plan.md`
- Template `review-rules.md`
- Template `session-summary.md`
- Template `signpost.md`
- Template `standards-feedback-issue.md`
- Template `standards-feedback.md`

---

> **File:** `.agents/skills/aquarium-main/references/index.md`

# Rule index

Every Aquarium rule with its ID, grouped by skill and rule file. Rule IDs are stable; cite them in plans, ADRs,
commits, reviews and deviation records. This file is generated from the rule files.

| Skill | File | Prefix | Rules | Load when |
| --- | --- | --- | --- | --- |
| `aquarium-main` | [rules-principles.md](rules-principles.md) | PRI | PRI-01–PRI-15 | in every phase |
| `aquarium-questions` | [rules-questions.md](../../aquarium-questions/references/rules-questions.md) | PLN | PLN-07 | before every question to the user, in every phase |
| `aquarium-planning` | [rules-planning.md](../../aquarium-planning/references/rules-planning.md) | PLN | PLN-01–PLN-06, PLN-08–PLN-21 | for the start round, discovery, targeted questions, the plan, every extension cycle and whenever the playground is used during the build |
| `aquarium-conversion` | [rules-conversion.md](../../aquarium-conversion/references/rules-conversion.md) | CNV | CNV-01–CNV-11 | together with `aquarium-planning` as soon as the user brings an existing program, and together with `aquarium-setup` for the setup step of a conversion |
| `aquarium-setup` | [rules-setup-milestone.md](../../aquarium-setup/references/rules-setup-milestone.md) | SET | SET-01–SET-13 | together with the building blocks (`aquarium-architecture`), `aquarium-release` and `aquarium-container` for M1-S1 |
| `aquarium-workflow` | [rules-autonomy.md](../../aquarium-workflow/references/rules-autonomy.md) | AUT | AUT-01–AUT-12 | when writing the plan (mode and working agreement) and throughout the build phase |
| `aquarium-workflow` | [rules-git-workflow.md](../../aquarium-workflow/references/rules-git-workflow.md) | GIT | GIT-01–GIT-13 | when writing the plan, during the build and in the closing milestone |
| `aquarium-review` | [rules-review.md](../../aquarium-review/references/rules-review.md) | REV | REV-01–REV-05 | at every milestone check and in the closing milestone |
| `aquarium-closing` | [rules-closing-milestone.md](../../aquarium-closing/references/rules-closing-milestone.md) | FIN | FIN-01–FIN-12 | together with the skills `aquarium-review`, `aquarium-documentation`, `aquarium-workflow` (git workflow) and `aquarium-security` |
| `aquarium-architecture` | [rules-architecture.md](../../aquarium-architecture/references/rules-architecture.md) | ARC | ARC-01–ARC-15 | when writing the plan (module cut) and throughout the build |
| `aquarium-architecture` | [rules-blocks.md](../../aquarium-architecture/references/rules-blocks.md) | BLK | BLK-01–BLK-05 | for the start round, discovery, the plan and the setup step |
| `aquarium-backend` | [rules-cli.md](../../aquarium-backend/references/rules-cli.md) | CLI | CLI-01–CLI-12 | whenever a command is planned, added or changed |
| `aquarium-backend` | [rules-jobs.md](../../aquarium-backend/references/rules-jobs.md) | DAT | DAT-10, DAT-16 | whenever a job or a schedule is planned, added or changed |
| `aquarium-backend` | [rules-server.md](../../aquarium-backend/references/rules-server.md) | UI | UI-02–UI-04, UI-16–UI-20 | whenever the server side of the web interface or the API is planned, built or changed |
| `aquarium-data` | [rules-backup.md](../../aquarium-data/references/rules-backup.md) | BAK | BAK-01–BAK-09 | whenever backup or restore is touched, and for the mandatory item `backup` |
| `aquarium-data` | [rules-data-formats.md](../../aquarium-data/references/rules-data-formats.md) | FMT | FMT-01–FMT-14 | whenever a configuration file, the settings definition, a stored setting or an export is created or changed |
| `aquarium-data` | [rules-persistence.md](../../aquarium-data/references/rules-persistence.md) | DAT | DAT-01–DAT-09, DAT-11–DAT-15, DAT-17, DAT-18 | when the program stores or processes data |
| `aquarium-frontend` | [rules-web-app.md](../../aquarium-frontend/references/rules-web-app.md) | UI | UI-01, UI-05, UI-08–UI-10, UI-15 | whenever the web interface is planned, built or changed, and for the UI language question |
| `aquarium-ui` | [rules-look.md](../../aquarium-ui/references/rules-look.md) | UI | UI-06, UI-07, UI-11–UI-14 | whenever something visible is planned, designed, built or changed |
| `aquarium-testing` | [rules-testing.md](../../aquarium-testing/references/rules-testing.md) | QUA | QUA-09–QUA-14 | for every test and every gate run, throughout the build and at every milestone check |
| `aquarium-code-quality` | [rules-code.md](../../aquarium-code-quality/references/rules-code.md) | QUA | QUA-01–QUA-08, QUA-15, QUA-16 | for every change to code |
| `aquarium-security` | [rules-security.md](../../aquarium-security/references/rules-security.md) | SEC | SEC-01–SEC-13 | throughout the build and for every security gate |
| `aquarium-container` | [rules-container.md](../../aquarium-container/references/rules-container.md) | CTR | CTR-01–CTR-14, CTR-17 | for the setup step, the build infrastructure and every release |
| `aquarium-operations` | [rules-logging.md](../../aquarium-operations/references/rules-logging.md) | LOG | LOG-01–LOG-14 | throughout the build |
| `aquarium-operations` | [rules-processes.md](../../aquarium-operations/references/rules-processes.md) | CTR | CTR-15, CTR-16 | whenever the processes, their limits or their supervision are planned or changed, and when the program runs slowly or out of memory |
| `aquarium-stack` | [rules-licensing.md](../../aquarium-stack/references/rules-licensing.md) | LIC | LIC-01–LIC-05 | whenever a dependency or tool is added, and for every release |
| `aquarium-stack` | [rules-stack.md](../../aquarium-stack/references/rules-stack.md) | STK | STK-01–STK-08 | in every phase, and always before choosing, adding or replacing a tool, library, framework or package |
| `aquarium-documentation` | [rules-documentation.md](../../aquarium-documentation/references/rules-documentation.md) | DOC | DOC-01–DOC-15 | in every phase; documentation is part of every step |
| `aquarium-release` | [rules-release.md](../../aquarium-release/references/rules-release.md) | REL | REL-01–REL-13 | for the setup step, package and toolchain updates, the end of every milestone, publishing and standards updates |
| `aquarium-external-access` | [rules-mcp.md](../../aquarium-external-access/references/rules-mcp.md) | MCP | MCP-01–MCP-06 | whenever commands change and the block is kept |

Total: 302 rules in 30 files of 23 skills.

## Principles (PRI) – `aquarium-main`, [rules-principles.md](rules-principles.md)

| ID | Rule |
| --- | --- |
| PRI-01 | Precedence of rules |
| PRI-02 | Owner decisions are final |
| PRI-03 | Deviation only on proven defect and proven impossibility |
| PRI-04 | Solution ladder: never refuse, offer middle paths |
| PRI-05 | User wishes beyond the rules: fourth option with consequences |
| PRI-06 | User-initiated loosening in the user's own copy |
| PRI-07 | Prescribed means and additions |
| PRI-08 | Components against their license: the user decides |
| PRI-09 | Recommendation or equal options, by the kind of question |
| PRI-10 | Project rules use the same rule form |
| PRI-11 | Proportionality: the template baseline is intended, additions need a requirement |
| PRI-12 | Dependency quality |
| PRI-13 | Single source of truth; forced duplicates need a consistency test |
| PRI-14 | Data is not code |
| PRI-15 | Installing is strictly regulated: the image brings everything |

## Questions (PLN) – `aquarium-questions`, [rules-questions.md](../../aquarium-questions/references/rules-questions.md)

| ID | Rule |
| --- | --- |
| PLN-07 | Question technique |

## Planning (PLN) – `aquarium-planning`, [rules-planning.md](../../aquarium-planning/references/rules-planning.md)

| ID | Rule |
| --- | --- |
| PLN-01 | Phases from first message to plan approval |
| PLN-02 | Start round: language, kind of start, deployment targets, architecture, AI tools |
| PLN-03 | Discovery: listen, confirm summaries, flag conflicts |
| PLN-04 | Transition question before targeted questions |
| PLN-05 | Mandatory items and answer types |
| PLN-06 | Completion gate |
| PLN-08 | Review depth |
| PLN-09 | The requirements summary adds nothing |
| PLN-10 | Plan structure |
| PLN-11 | No silent assumptions |
| PLN-12 | Brainstorming only for open project questions |
| PLN-13 | No scope drift; suggestions list |
| PLN-14 | Template code is the base; no project code before approval; experiments in the playground |
| PLN-15 | Inbox: collect, incorporate, clean up |
| PLN-16 | Design phase |
| PLN-17 | Converting or extending an existing program |
| PLN-18 | Extension cycles: the program keeps growing, always by the rules |
| PLN-19 | Scope: six options; the scope changes, the quality never |
| PLN-20 | Playground: compare variants, decide, rebuild, delete |
| PLN-21 | Independent plan review before approval |

## Conversion (CNV) – `aquarium-conversion`, [rules-conversion.md](../../aquarium-conversion/references/rules-conversion.md)

| ID | Rule |
| --- | --- |
| CNV-01 | Two ways to convert; the user decides |
| CNV-02 | Inventory before anything changes |
| CNV-03 | Deviation report: what complies stays, what differs is rebuilt |
| CNV-04 | Planning a conversion |
| CNV-05 | Characterization tests before any change |
| CNV-06 | The setup step of a conversion |
| CNV-07 | Git history and the existing repository |
| CNV-08 | Licenses and copyright of existing code |
| CNV-09 | Existing tools, CI and configuration |
| CNV-10 | Migration of user data |
| CNV-11 | Suitability check first; full conversion without shortcuts |

## Setup milestone (SET) – `aquarium-setup`, [rules-setup-milestone.md](../../aquarium-setup/references/rules-setup-milestone.md)

| ID | Rule |
| --- | --- |
| SET-01 | M1-S1 is always the setup step |
| SET-02 | Check the start: template commit, no remote to the template |
| SET-03 | Prune unused building blocks with `scripts/prune` |
| SET-04 | Remove template-only files |
| SET-05 | Remove pointer files of unused AI tools |
| SET-06 | Write the files for the chosen deployment targets |
| SET-07 | Decouple the toolchain |
| SET-08 | Decouple the base image |
| SET-09 | `LICENSE` and the project owner's copyright line |
| SET-10 | Set the program name |
| SET-11 | Create the documentation skeleton in the chosen languages |
| SET-12 | Complete `records/` |
| SET-13 | Setup ends with the gates green and one commit |

## Autonomy (AUT) – `aquarium-workflow`, [rules-autonomy.md](../../aquarium-workflow/references/rules-autonomy.md)

| ID | Rule |
| --- | --- |
| AUT-01 | Three autonomy modes for the build phase |
| AUT-02 | Importance criteria W1–W7 |
| AUT-03 | Decisions the agent makes itself are logged |
| AUT-04 | Working agreement and its defaults |
| AUT-05 | The deviation authority is part of autonomous mode |
| AUT-06 | Escalation ladder |
| AUT-07 | Six criteria for every deviation |
| AUT-08 | Block list: never, even with the authority |
| AUT-09 | Tools: into the project by the rules, onto the machine only with consent |
| AUT-10 | Unavoidable questions are collected for the closing milestone |
| AUT-11 | The deviation log opens the final report |
| AUT-12 | Several agents only where they pay off |

## Git workflow (GIT) – `aquarium-workflow`, [rules-git-workflow.md](../../aquarium-workflow/references/rules-git-workflow.md)

| ID | Rule |
| --- | --- |
| GIT-01 | Git is always mandatory |
| GIT-02 | The template commit is the base; where the work happens |
| GIT-03 | With GitHub: milestone = branch |
| GIT-04 | Step = one atomic commit with green gates and updated docs |
| GIT-05 | Functional check at the milestone |
| GIT-06 | Correction loop and when to stop |
| GIT-07 | Milestone end: the version, and with GitHub the merge |
| GIT-08 | Commit messages: Conventional Commits, 50/72, English, with a `Refs:` footer |
| GIT-09 | Three working variants |
| GIT-10 | Push and publish only with permission |
| GIT-11 | Branch protection on GitHub |
| GIT-12 | Every step and every milestone ends in a resumable state |
| GIT-13 | A red run outside an open branch is fixed at once |

## Review (REV) – `aquarium-review`, [rules-review.md](../../aquarium-review/references/rules-review.md)

| ID | Rule |
| --- | --- |
| REV-01 | Independent rule review and acceptance review in a fresh context |
| REV-02 | Review method per AI tool |
| REV-03 | "Done" only with green gates; name what was not run |
| REV-04 | Final report order |
| REV-05 | Standards feedback: collect, show, send only with consent |

## Closing milestone (FIN) – `aquarium-closing`, [rules-closing-milestone.md](../../aquarium-closing/references/rules-closing-milestone.md)

| ID | Rule |
| --- | --- |
| FIN-01 | Every "done" is preceded by the closing milestone |
| FIN-02 | Gates at the agreed level on every architecture |
| FIN-03 | Every acceptance criterion proven |
| FIN-04 | Consistency audit: code, documents, ADRs, `AGENTS.md` |
| FIN-05 | Completeness in every documentation language |
| FIN-06 | Clean-up: dead files, unused dependencies and blocks, TODOs |
| FIN-07 | Inbox: incorporated, deleted after one question |
| FIN-08 | Secrets: list, keep locally or migrate safely |
| FIN-09 | Records: complete; remove from Git per variant |
| FIN-10 | Upload to GitHub per variant |
| FIN-11 | Independent review of the whole project |
| FIN-12 | Final report, changelog, `AGENTS.md`, feedback question |

## Architecture (ARC) – `aquarium-architecture`, [rules-architecture.md](../../aquarium-architecture/references/rules-architecture.md)

| ID | Rule |
| --- | --- |
| ARC-01 | Hexagonal architecture with a composition root |
| ARC-02 | Modular monolith: business modules with their own layers |
| ARC-03 | Cutting modules: one business area, its own use cases and data |
| ARC-04 | Module boundaries: public interface only, acyclic dependencies |
| ARC-05 | Dependency rules enforced by import-linter |
| ARC-06 | Ports as `Protocol`, only at system boundaries; the program's standard language, translated in the adapter |
| ARC-07 | Domain models as frozen, slotted dataclasses |
| ARC-08 | One canonical pattern per concept; the template code is the reference |
| ARC-09 | Error hierarchy; adapters translate foreign exceptions |
| ARC-10 | Errors at the entry point: message, error ID, exit code |
| ARC-11 | Fixed exit codes |
| ARC-12 | Repository layout |
| ARC-13 | Entry points are thin; program functions come through the catalog |
| ARC-14 | The Glass Wall: the Sanctum inside, the gateways outside |
| ARC-15 | The Aquarium Principles |

## Building blocks (BLK) – `aquarium-architecture`, [rules-blocks.md](../../aquarium-architecture/references/rules-blocks.md)

| ID | Rule |
| --- | --- |
| BLK-01 | Core: always present, never pruned |
| BLK-02 | Building blocks and what each contains |
| BLK-03 | `blocks.toml` assigns every file exactly once |
| BLK-04 | Building blocks follow the plan; unused ones go at the end |
| BLK-05 | Prune and restore from the same template version |

## Command line (CLI) – `aquarium-backend`, [rules-cli.md](../../aquarium-backend/references/rules-cli.md)

| ID | Rule |
| --- | --- |
| CLI-01 | The CLI is mandatory and complete |
| CLI-02 | One command catalog is the single source |
| CLI-03 | Command form: Linux structure, fixed verbs |
| CLI-04 | Fixed verbs and their meaning |
| CLI-05 | Global options |
| CLI-06 | Output, `--json` schema, exit codes |
| CLI-07 | Confirmation and `--yes`; no silent destruction |
| CLI-08 | One name per thing: no aliases, lowercase only |
| CLI-09 | Interactive shell |
| CLI-10 | Creating project-specific commands |
| CLI-11 | Discovery chain for AI agents |
| CLI-12 | The look: a modern Linux CLI in the Aquarium tone |

## Jobs and schedules (DAT) – `aquarium-backend`, [rules-jobs.md](../../aquarium-backend/references/rules-jobs.md)

| ID | Rule |
| --- | --- |
| DAT-10 | Jobs: one queue, child processes, resumable |
| DAT-16 | Schedules |

## Server side of the interfaces (UI) – `aquarium-backend`, [rules-server.md](../../aquarium-backend/references/rules-server.md)

| ID | Rule |
| --- | --- |
| UI-02 | Web server and processes |
| UI-03 | Outside the Vue app: the islands, the error pages and the maintenance page |
| UI-04 | Django specifics |
| UI-16 | Notifications: Apprise in the base, service provided by the user |
| UI-17 | `/llms.txt` for every program |
| UI-18 | HTTP API generated from the catalog |
| UI-19 | Uploads and downloads only through `transfer` |
| UI-20 | Calls to other services: one way, set up in the app |

## Backup and restore (BAK) – `aquarium-data`, [rules-backup.md](../../aquarium-data/references/rules-backup.md)

| ID | Rule |
| --- | --- |
| BAK-01 | Backup is part of the core |
| BAK-02 | What is backed up |
| BAK-03 | Archive, `manifest.json`, `SHA256SUMS` |
| BAK-04 | Safe restore |
| BAK-05 | Backup location and the same-disk warning |
| BAK-06 | Schedule: recommended, user decides |
| BAK-07 | Encryption: recommended for sensitive data, user decides |
| BAK-08 | Backing up external data is always offered |
| BAK-09 | Backup tests |

## Data formats (FMT) – `aquarium-data`, [rules-data-formats.md](../../aquarium-data/references/rules-data-formats.md)

| ID | Rule |
| --- | --- |
| FMT-01 | The format states ownership |
| FMT-02 | A format appears only if its data category exists |
| FMT-03 | Format exceptions only when technically required |
| FMT-04 | TOML |
| FMT-05 | YAML |
| FMT-06 | JSON |
| FMT-07 | User settings: XML definition, values in the database |
| FMT-08 | CSV for exports and seeds |
| FMT-09 | Validation on load |
| FMT-10 | Settings are changed through the program only |
| FMT-11 | Value precedence |
| FMT-12 | Banned APIs enforced by ruff |
| FMT-13 | Formats with Django |
| FMT-14 | Python packages in `pyproject.toml`, locked in `uv.lock` |

## Persistence (DAT) – `aquarium-data`, [rules-persistence.md](../../aquarium-data/references/rules-persistence.md)

| ID | Rule |
| --- | --- |
| DAT-01 | Program data inside, working data outside |
| DAT-02 | Recommending where working data lives |
| DAT-03 | Reference data and user data are separate |
| DAT-04 | Migrations: Django's, backup first, automatic at start |
| DAT-05 | Program data lives on the local `/config` volume |
| DAT-06 | Every list exports as CSV |
| DAT-07 | TinyDB for document-like program information, written by the Scribe |
| DAT-08 | Stream data that grows with the input |
| DAT-09 | Seeds as CSV; the reference database is a build artifact |
| DAT-11 | Many writers at once; parallel work measured |
| DAT-12 | Protecting user data in mutating operations |
| DAT-13 | External databases: the relational database gateway with SQLAlchemy |
| DAT-14 | SQLite at its best |
| DAT-15 | Database first for the program's own information |
| DAT-17 | Internal data has a bound |
| DAT-18 | Aquarium Halo: one cache per kind of data, never the only copy |

## The web app (UI) – `aquarium-frontend`, [rules-web-app.md](../../aquarium-frontend/references/rules-web-app.md)

| ID | Rule |
| --- | --- |
| UI-01 | Every program: web interface, CLI and HTTP API; access from outside as a block |
| UI-05 | The program interface is one Vue app |
| UI-08 | State, data and forms |
| UI-09 | How Vue is written |
| UI-10 | Frontend build and supply chain |
| UI-15 | All user-visible text from i18n JSON; UI languages are mandatory |

## Look and use (UI) – `aquarium-ui`, [rules-look.md](../../aquarium-ui/references/rules-look.md)

| ID | Rule |
| --- | --- |
| UI-06 | Styling: Tabler and its Bootstrap 5.3 through Sass |
| UI-07 | Components: BootstrapVueNext |
| UI-11 | Theme from `ui.json` |
| UI-12 | Design tokens and the workbench |
| UI-13 | Status page in every program |
| UI-14 | Accessibility: baseline always, WCAG 2.2 AA on request |

## Testing and gates (QUA) – `aquarium-testing`, [rules-testing.md](../../aquarium-testing/references/rules-testing.md)

| ID | Rule |
| --- | --- |
| QUA-09 | Test levels |
| QUA-10 | Coverage, test first, acceptance criteria IDs in tests |
| QUA-11 | Mutation testing |
| QUA-12 | Property-based testing for parsers and adapters |
| QUA-13 | Structural tests |
| QUA-14 | Quality gates (fast / check / verify / full / mutation) and test packages |

## Code quality (QUA) – `aquarium-code-quality`, [rules-code.md](../../aquarium-code-quality/references/rules-code.md)

| ID | Rule |
| --- | --- |
| QUA-01 | Newest stable Python, pinned, patched before release |
| QUA-02 | Full type hints, mypy strict |
| QUA-03 | Ruff configuration and justified per-file ignores |
| QUA-04 | Comments and docstrings |
| QUA-05 | What a senior never writes |
| QUA-06 | Guard clauses |
| QUA-07 | Rule of three |
| QUA-08 | Measure before optimizing |
| QUA-15 | Refactoring: behavior-preserving, in small steps, separate commits |
| QUA-16 | Unused code, dependencies, spelling and import rules |

## Security (SEC) – `aquarium-security`, [rules-security.md](../../aquarium-security/references/rules-security.md)

| ID | Rule |
| --- | --- |
| SEC-01 | Threat model: everything from outside is hostile until checked |
| SEC-02 | subprocess rules |
| SEC-03 | Paths: `pathlib`, resolved, checked against allowed roots |
| SEC-04 | No `eval`, `exec` or `pickle` on foreign data; parameterized SQL; `tempfile` |
| SEC-05 | Secrets in the program: Docker secrets, never built in |
| SEC-06 | The agent's secrets folder `.secrets/` |
| SEC-07 | Network access, reverse proxy, HTTPS: recommended, user decides |
| SEC-08 | Web protections |
| SEC-09 | Passwords, sessions, sign-in throttling, two-factor sign-in |
| SEC-10 | Container hardening |
| SEC-11 | GitHub workflows pinned by commit SHA, minimal permissions |
| SEC-12 | Pre-commit hooks, gitleaks, secret scanning with push protection |
| SEC-13 | Security gate with evidence in `docs/security.md` |

## Container (CTR) – `aquarium-container`, [rules-container.md](../../aquarium-container/references/rules-container.md)

| ID | Rule |
| --- | --- |
| CTR-01 | Platform prerequisite: a Linux environment with Docker |
| CTR-02 | Base image: `debian:13-slim` by digest |
| CTR-03 | Runtime: python-build-standalone |
| CTR-04 | Multi-stage Dockerfile; only `fetch` has network, the runtime stage only copies |
| CTR-05 | Install only what is pinned and checked, after a waiting time |
| CTR-06 | Multi-arch images |
| CTR-07 | No writes to the program directory; read-only file system |
| CTR-08 | Bundled tzdata, identical time zones, `TZ` |
| CTR-09 | CPU only; no GPU support |
| CTR-10 | The program container runs `serve` with a `HEALTHCHECK`; ldd gate |
| CTR-11 | Development environment in the container |
| CTR-12 | Deployment targets: files written by fixed rules |
| CTR-13 | Volumes: `/config` local, `/data` with the backups, secrets under `/run/secrets` |
| CTR-14 | Delivery: Dockerfile, image, `.tar` archive |
| CTR-17 | Everything of the project in Docker has an expiry date |

## Logging (LOG) – `aquarium-operations`, [rules-logging.md](../../aquarium-operations/references/rules-logging.md)

| ID | Rule |
| --- | --- |
| LOG-01 | Three channels: messages, progress, log |
| LOG-02 | Standard library logging, configured once |
| LOG-03 | logfmt |
| LOG-04 | Fixed meaning of levels |
| LOG-05 | Error IDs |
| LOG-06 | Mandatory events and the event enum |
| LOG-07 | Multiple processes log through a queue |
| LOG-08 | Container logging: stderr, optional files on `/config/logs` |
| LOG-09 | Event table for the status page |
| LOG-10 | Web request logging |
| LOG-11 | No secrets in logs |
| LOG-12 | Log tests |
| LOG-13 | Metrics at `/metrics` |
| LOG-14 | Audit log |

## Processes at run time (CTR) – `aquarium-operations`, [rules-processes.md](../../aquarium-operations/references/rules-processes.md)

| ID | Rule |
| --- | --- |
| CTR-15 | `serve` supervises the processes; the Steward and the Watcher |
| CTR-16 | The Regulator: web workers, jobs and memory fitted to the machine |

## Licensing (LIC) – `aquarium-stack`, [rules-licensing.md](../../aquarium-stack/references/rules-licensing.md)

| ID | Rule |
| --- | --- |
| LIC-01 | The program's license is the user's choice; Aquarium stays visible |
| LIC-02 | License class matrix |
| LIC-03 | Calling a program is aggregation |
| LIC-04 | Obligations when shipping a GPL binary |
| LIC-05 | Evidence: notices, SBOM, base image sources |

## The package (STK) – `aquarium-stack`, [rules-stack.md](../../aquarium-stack/references/rules-stack.md)

| ID | Rule |
| --- | --- |
| STK-01 | One way: the package gives one tool per purpose |
| STK-02 | The purpose table |
| STK-03 | Base and building blocks; the workbench proves every tool |
| STK-04 | Rules that apply to every tool of the interface |
| STK-05 | No alternative to a package tool, not even on request |
| STK-06 | Extending beyond the package |
| STK-07 | Blocked tools and their test |
| STK-08 | Packages before custom code, with fixed limits |

## Documentation (DOC) – `aquarium-documentation`, [rules-documentation.md](../../aquarium-documentation/references/rules-documentation.md)

| ID | Rule |
| --- | --- |
| DOC-01 | Two areas: project records and program documentation |
| DOC-02 | Project records `records/` |
| DOC-03 | The complete program documentation set |
| DOC-04 | README structure |
| DOC-05 | Functional specification |
| DOC-06 | Documentation languages: English, English with further languages, or one other language |
| DOC-07 | Glossary for consistent terms |
| DOC-08 | Repository description and release notes from `pyproject.toml` |
| DOC-09 | Documentation is part of every step |
| DOC-10 | Documentation drift test |
| DOC-11 | `AGENTS.md`: content, owned blocks, maintenance |
| DOC-12 | Pointer files and path hints contain only pointers |
| DOC-13 | Chat package |
| DOC-14 | Learning loop: project rules and standards feedback |
| DOC-15 | American English in every English text |

## Release (REL) – `aquarium-release`, [rules-release.md](../../aquarium-release/references/rules-release.md)

| ID | Rule |
| --- | --- |
| REL-01 | The toolchain in every release: only what has no dependable source, as delivered, never changed |
| REL-02 | Updates: lock files, Dependabot and `update_toolchain` |
| REL-03 | Source or archive, and the size zones of archived files |
| REL-04 | Mirrors of the base image and uv, and the Debian sources |
| REL-05 | Old releases stay; deleting one is the user's decision |
| REL-06 | CI on every push, native runners for both architectures |
| REL-07 | Publishing a version: only when the project publishes, started for its tag |
| REL-08 | A version at every milestone end, by SemVer; publishing chosen by the user |
| REL-09 | Updating and rolling back a deployment |
| REL-10 | GitHub pitfalls |
| REL-11 | Mandatory open-source files |
| REL-12 | Standards updates |
| REL-13 | Update check against the template on GitHub |

## MCP server (MCP) – `aquarium-external-access`, [rules-mcp.md](../../aquarium-external-access/references/rules-mcp.md)

| ID | Rule |
| --- | --- |
| MCP-01 | MCP server generated from the command catalog |
| MCP-02 | Permission profiles locally, the access's role over the network |
| MCP-03 | Tool annotations for changing and destructive tools |
| MCP-04 | Every call is logged |
| MCP-05 | Transport: stdio locally, Streamable HTTP signed in through OAuth over the network |
| MCP-06 | Client setup documented per AI client |

---

# Appendix: Templates

---

> **Template:** `adr.md` (`.agents/skills/aquarium-main/assets/templates/adr.md`)

<!-- Template for docs/adr/<NNNN>-<slug>.md. ADRs are program documentation, in the documentation languages (DOC-06).
Rule form: PRI-10. -->
# ADR <NNNN>: <title>

Status: <proposed / accepted / superseded by ADR NNNN> · Date: <YYYY-MM-DD> · Decided by: <user / owner / agent under
the deviation authority>
Related: <rule IDs, acceptance criteria IDs, decisions D<n>>

## Context

<The situation and the requirement that forces a decision.>

## Rule

<What is decided, stated as a rule.>

## Why

<True, concrete reasons that relate to this project. If it is the user's decision, say so.>

## Rejected alternatives

- <Alternative>: <technically suitable, but …>

## Applies when

<The scope of the decision.>

## Consequences

<For architectures, image size, maintenance, licenses, users.>

<!-- Only for a tool beyond the package (STK-06): -->
## Addition beyond the package

- Purpose: <…>; checked against the purpose table (STK-02): <not covered / covered only at this effort: …>
- Tool and version: <…>; not a blocked tool (STK-07)
- License class: <LIC-02>; entry: <`uv.lock` / `package-lock.json` / `targets.toml`, from its source or archived
  (REL-03)>
- Rule of use, added to the purpose table in `docs/architecture.md`: <when it is used, when not>

<!-- Only for deviations under the deviation authority (AUT-07): -->
## Deviation record

- Trigger: <failing acceptance criterion or gate, with evidence>
- Attempts at level 1 and 2: <three each, with results>
- Prescribed means that was not enough: <…>
- Commits: <…> (revert to undo)

---

> **Template:** `conversion-deviation-report.md` (`.agents/skills/aquarium-main/assets/templates/conversion-deviation-report.md`)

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
| Package & tools | <complies / deviates / n/a> | <…> | <replace overlaps per STK-02; extend only per STK-06> | <…> | STK-01–STK-08 |
| Data formats & settings | <complies / deviates / n/a> | <…> | <TOML/YAML/JSON/XML/CSV> | <…> | FMT-01–FMT-14 |
| Persistence, jobs & backup | <complies / deviates / n/a> | <…> | </config SQLite+multiwriter, /data gateways, queue, backup> | <…> | DAT-01–DAT-18, BAK-01–BAK-09 |
| CLI & shell | <complies / deviates / n/a> | <…> | <command catalog, fixed verbs, `--json`, shell> | <…> | CLI-01–CLI-12 |
| Interfaces, API & look | <complies / deviates / n/a> | <…> | <Vue 3 + BootstrapVueNext + Tabler Sass + ui.json + Lucide> | <…> | UI-01–UI-20 |
| Access from outside: API and MCP | <complies / deviates / n/a> | <…> | <block `external-access`: tokens, OAuth clients, MCP profiles> | <…> | UI-18, MCP-01–MCP-06 |
| Logging, audit & metrics | <complies / deviates / n/a> | <…> | <logfmt, event table, audit trail, `/metrics`> | <…> | LOG-01–LOG-14 |
| Security & auth | <complies / deviates / n/a> | <…> | <Django accounts/roles, `/run/secrets`, CSP, throttling> | <…> | SEC-01–SEC-13 |
| Container & deployment | <complies / deviates / n/a> | <…> | <debian:13-slim, uv/npm locks, `serve`, read-only, non-root> | <…> | CTR-01–CTR-16 |
| Documentation & records | <complies / deviates / n/a> | <…> | <DOC-03 set, `docs/functional-spec.md`, `records/`> | <…> | DOC-01–DOC-14 |
| Tests & quality gates | <complies / deviates / n/a> | <…> | <characterization tests, pytest, Vitest, Playwright, gates> | <…> | QUA-01–QUA-16, CNV-05 |
| Licensing & notices | <complies / deviates / n/a> | <…> | <LIC-01–LIC-05, `THIRD_PARTY_NOTICES.md`, CNV-08> | <…> | LIC-01–LIC-05, CNV-08 |

## 3. Existing functions (including undocumented behavior)

Every function found in the inventory is accounted for. Dropping a function is always the user's decision and becomes
a non-goal.

| Function | Current implementation | Target Aquarium module / command / view | Decision | Characterization / AC ID |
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
- **Transferred tokens:** `config/frontend/ui.json` (colors, fonts, spacing, sidebar, header)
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

---

> **Template:** `conversion-inventory.md` (`.agents/skills/aquarium-main/assets/templates/conversion-inventory.md`)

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

---

> **Template:** `decisions.md` (`.agents/skills/aquarium-main/assets/templates/decisions.md`)

<!-- Template for records/decisions.md (DOC-02, AUT-03). Write it in the working language. Add every decision
immediately, not at the end of the session. -->
# Decisions

| No. | Date | Decision | Decided by | Origin | Reason | ADR |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | <YYYY-MM-DD> | <what was decided> | <user / agent (decided by the agent) / derived from rule ID> | <session, question round, plan> | <short reason> | <docs/adr/NNNN-….md or –> |

---

> **Template:** `final-report.md` (`.agents/skills/aquarium-main/assets/templates/final-report.md`)

<!-- Template for records/reports/final-report-<YYYY-MM-DD>.md (REV-04, FIN-12). Write it in the working language.
The order is fixed: what went differently than agreed comes first. -->
# Final report: <program_name> <version>

Date: <YYYY-MM-DD> · Plan: [plan.md](../plan.md) · Autonomy mode: <…>

## 1. Deviation log

<"None." or every autonomous deviation: rule or plan item, reason, ADR, commits (revert to undo).>

## 2. Acceptance criteria not met

<"None." or each criterion with the reason.>

## 3. Not run or not checked

<"Nothing." or each gate, architecture or test that could not be run, and why.>

## 4. Questions collected during the build

<"None." or each question that only the user can answer (AUT-10): the safe default that was applied, the user's
answer in the closing milestone, and what was changed because of it.>

## 5. Results

- Milestones: <M1 … M<n>, all merged>
- Acceptance criteria: <x of y met; table or link>
- Gates: <`full` with the test package <light / standard / heavy / complete> (QUA-14), per architecture: results>
- Mutation testing: <score of the changed modules, or "not in the test package">
- Independent review of the whole project: <records/reviews/…>, findings fixed or justified
- Security gate: <docs/security.md>

## 6. Decisions made by the agent

<List with references to decisions.md.>

## 7. Open suggestions

<Suggestions from the plan that were not built.>

## 8. Next steps

<For example: upload to GitHub, first release, extension ideas.>

---

> **Template:** `inbox-index.md` (`.agents/skills/aquarium-main/assets/templates/inbox-index.md`)

<!-- Template for records/inbox-index.md (PLN-15, FIN-07). Write it in the working language. -->
# Inbox index

Worked-through items move to `inbox/processed/`. At the end both folders are deleted after one question (FIN-07).

| Item | Received | Relevant | Incorporated where | In `processed/` |
| --- | --- | --- | --- | --- |
| <file, program or repository> | <YYYY-MM-DD> | <yes / no> | <plan, docs, fixture, docs/assets/ (with consent)> | <yes / no> |

---

> **Template:** `milestone-report.md` (`.agents/skills/aquarium-main/assets/templates/milestone-report.md`)

<!-- Template for records/reports/M<n>-report.md (REV-04, GIT-05). Write it in the working language. -->
# Milestone M<n>: <title> – report

Date: <YYYY-MM-DD> · Version: <X.Y.Z, tag `vX.Y.Z`, or "none"> · With GitHub: branch `milestone/m<n>-<slug>`, merge commit <hash or "not merged">

## 1. Deviations

<none / list with ADR and commits>

## 2. Acceptance criteria not met

<none / list with reason>

## 3. Not run or not checked

<none / for example: ARM64 image not built locally>

## 4. Questions collected (autonomous mode)

<none / …>

## 5. Results

| Acceptance criterion | Test | Result |
| --- | --- | --- |
| M<n>-S<m>-AC<k> | `<test id>` | <passed> |

Gates: <fast and verify, in the closing milestone full; test package; results> · Mutation testing: <score for the changed modules, or "not in the test package"> · Reviews: <records/reviews/…>

## 6. Decisions made by the agent

<none / D<n>, …>

## 7. Open suggestions

<none / …>

## 8. Next steps

<…>

---

> **Template:** `plan.md` (`.agents/skills/aquarium-main/assets/templates/plan.md`)

<!-- Template for records/plan.md (PLN-10). Write it in the working language. IDs stay in English. -->
# Plan: <program_name>

Status: <draft / approved on YYYY-MM-DD by …>
Requirements: [requirements.md](requirements.md), version <n>

## Mandatory items

Open: <N> of <M> mandatory items.

| Key | Kind | Answer | Origin | Decided by | Reason |
| --- | --- | --- | --- | --- | --- |
| `working_language` | preference | <…> | <first message / round of questions / recommendation accepted / derived from rule> | <user / agent> | <…> |
| `scope` | preference | <…> | <…> | user | <…> |
| `testing` | preference | package <light / standard / heavy / complete>; further tests: <property-based / end-to-end / none> | <…> | user | <…> |
| `ci` | preference | <yes / no> (only with GitHub: local first or full GitHub) | <…> | user | <…> |
| <… every applicable item from PLN-05, with its kind (fact / preference / expert question / derived) …> | | | | | |

## Scope

Option: <trial: walking skeleton / trial: playground / minimal version / single modules / pre-release / full version>
(PLN-19). Pre-release stage (only when the project publishes): <alpha / beta / rc / –>. Version of the closing
milestone: <the next 0.x / 1.0.0 / 1.0.0-alpha.1 / 1.0.0-beta.1 / 1.0.0-rc.1>; every milestone before it gets its 0.x
version (REL-08).

<For single modules: the selected modules and the modules they depend on; the other modules of the module cut are
"planned, not built yet".>

## Building blocks

The base of the package is always there (STK-03). Building blocks this program keeps (BLK-02, BLK-04): an asked
block by the user's answer to its mandatory item, a block by need for a function of the interface.

| Block | Kind | Kept for (mandatory item, or requirement or function ID) |
| --- | --- | --- |
| `<block>` | <asked / by need> | <…> |

## Retention of working data

For every folder of the program under `/data` and every table of its own external database (`data_retention`,
DAT-17). A rule that removes data is the user's explicit answer; the removing command and its schedule are named.

| Folder or table | Holds | Kept | Removed by (command, schedule) |
| --- | --- | --- | --- |
| `<files/ or table>` | <…> | <without end / <n> days / the newest <n>> | <– / `<command>`, `<schedule>`> |

## Tools beyond the package

Only what the package does not cover, each with an ADR (STK-06):

| Purpose | Tool | Why no package tool covers it | License class | ADR |
| --- | --- | --- | --- | --- |
| <…> | <…> | <…> | <…> | <docs/adr/NNNN-…> |

## Non-goals

- <…>

## Module cut

| Module | Business area | Use cases | Depends on | Status |
| --- | --- | --- | --- | --- |
| `<name>` | <…> | <…> | <public interfaces of …> | <in this scope / planned, not built yet> |

## Functions

Every function with the mechanism of the program it builds on (jobs, schedules, transfer, outgoing calls,
notifications, backup, the gateways; STK-01), or why none fits (PLN-10). Its entry in `docs/functional-spec.md` has
the same ID (DOC-05).

| Function ID | Function | Module | Builds on | Steps | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| F-<AREA>-01 | <…> | `<module>` | <mechanism, or why none fits> | <M2-S1> | <M2-S1-AC1, …> |

## Working agreement

| Question | Agreed |
| --- | --- |
| Autonomy mode | <autonomous (includes the deviation authority) / guided / expert> |
| Checks during the build | <…> |
| Report pauses | <…> |
| Planned stops for usage limits | <straight through / after every milestone / after every step / after every part of a step> |
| User acceptance | <…> |
| Independent review | <…> |
| New session per milestone | <…> |
| Single-agent or multi-agent mode | <single agent / multi-agent, at most two helpers at the same time / multi-agent, … helpers> |
| Step commits | <…> |
| Milestone merge | <…> |
| Playground on the agent's own initiative | <allowed / only after asking> |
| Installations in the development environment and the playground | <ask every time / allowed in advance for this project> |

## Milestones

### M1 <title>

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M1-S1 | setup step (SET-01) | – | M1-S1-AC1 the gates of a milestone end green after pruning and decoupling |
| <M1-S2> | <only for a UI language besides English and German: translate config/frontend/i18n/<code>.json (UI-15)> | – | <M1-S2-AC1 every text in <language>, the structural tests green> |
| M1-S2 | <one use case complete with tests> | F-<AREA>-01 | M1-S2-AC1 <…> |

### M<n> Closing milestone

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M<n>-S1 | closing checklist (FIN-01) | – | M<n>-S1-AC1 every item of FIN-01 done |

<Scope "pre-release" (PLN-19): closing milestone → pre-release `1.0.0-<stage>.1` → milestone "trial and feedback" →
second closing milestone → the release the user chooses (REL-08): a further pre-release, a later stage, or `1.0.0`.>

## Edge cases and assumptions

| Case | Decision or assumption | Confirmed |
| --- | --- | --- |
| already processed | <…> | <yes / to confirm> |
| missing permissions | <…> | |
| empty input | <…> | |
| concurrent runs | <…> | |

## Suggestions

| Date | Suggestion | From | Decision |
| --- | --- | --- | --- |

## Plan changes

| Date | Change | Reason | Approved by |
| --- | --- | --- | --- |

## Deviation log

| Date | Rule or plan item | Deviation | ADR | Commits |
| --- | --- | --- | --- | --- |

---

> **Template:** `project-README.md` (`.agents/skills/aquarium-main/assets/templates/project-README.md`)

<!-- Template for the project README (DOC-04). The setup step replaces the template README with this file (SET-04).
Keep the section order. Write it in the documentation languages (DOC-06); with several, add the notice and the
complete part of each further language below the English part. Remove sections 6 and 11 if they do not apply. The setup step keeps
the CI badge only with the GitHub CI and the release badge only for a project that publishes (REL-11). -->
# <program_name>

<One sentence: what the program does.>

<!-- 2. Notice, only with several documentation languages (DOC-06): one line in each language saying that the
English part comes first and is authoritative, then a link to each part, such as [English](#english) · [Deutsch](#deutsch). -->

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
- Webhooks to other services: [docs/api.md](docs/api.md), "Webhooks".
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

---

> **Template:** `records-README.md` (`.agents/skills/aquarium-main/assets/templates/records-README.md`)

<!-- Template for records/README.md (SET-12, DOC-02). Write it in the working language. -->
# Project records

This folder records how <program_name> came about: what was asked, what was decided, by whom and when. It is not
part of the program and never goes into the image. The program documentation is in `README.md` and `docs/`.

| Path | Content |
| --- | --- |
| `sessions/` | one summary per working session |
| `requirements.md` | the confirmed requirements summary with its version history |
| `plan.md` | milestones, steps, acceptance criteria, mandatory items, working agreement, edge cases, suggestions, plan changes, deviation log |
| `decisions.md` | every decision: what, who, when, origin, ADR link |
| `inbox-index.md` | every item the user provided and what became of it |
| `design/` | results of the design phase: directions with screenshots, choice, reason (web interfaces only) |
| `conversion/` | inventory and deviation report (conversions only) |
| `reviews/` | rule reviews and acceptance reviews |
| `reports/` | milestone reports and final reports |
| `standards-feedback.md` | collected feedback on the Aquarium rules |

Git: <in Git during the build; at the closing milestone: stays in Git / removed from Git, kept locally> (FIN-09).
No passwords, tokens or personal data in this folder.

---

> **Template:** `requirements.md` (`.agents/skills/aquarium-main/assets/templates/requirements.md`)

<!-- Template for records/requirements.md (PLN-09). Write it in the working language. Add nothing the user did not
say; anything unknown is an open point. -->
# Requirements summary

| Version | Date | Change | Confirmed by the user |
| --- | --- | --- | --- |
| 1 | <YYYY-MM-DD> | first summary | <yes, YYYY-MM-DD / pending> |

## Goal

<What the program is for and for whom, in a few sentences.>

## Inputs and outputs

| Input | Source | Format |
| --- | --- | --- |
| <…> | <…> | <…> |

| Output | Destination | Format |
| --- | --- | --- |
| <…> | <…> | <…> |

## Constraints

- <deployment targets, architecture, amount of data, network, languages, …>

## Non-goals

- <what the program explicitly does not do>

## Open points

- <everything not yet known>

---

> **Template:** `review-acceptance.md` (`.agents/skills/aquarium-main/assets/templates/review-acceptance.md`)

<!-- Prompt for the acceptance review (REV-01, REV-02). Give it to a subagent that starts with an empty context, or
paste it into a new session. Fill in every <placeholder>. -->
# Acceptance review

You are an independent reviewer. You did not write this code and you have not seen the conversation behind it. Check
whether <the range: milestone M<n>, commits <base>..<head> / the whole project at <head>> does what the approved plan
says, and nothing else. Do not take a test's name or a comment as proof: read what the test does.

- Record: `records/reviews/<M<n>-acceptance-review.md / final-acceptance-review.md>`

1. Read `records/plan.md` (the acceptance criteria of the range), `docs/functional-spec.md`,
   `records/decisions.md`, and pass 1 and pass 16 in `.agents/skills/aquarium-review/references/guide-passes.md`.
2. For every acceptance criterion ID in the range:
   - find the test(s) that name the ID;
   - check that the test decides the criterion: it fails when the behavior is missing or wrong, it asserts what the
     user or the caller sees, not only that nothing was raised; where you can, break the code in a throwaway edit, run
     the test, and revert the edit;
   - check that the entry in `docs/functional-spec.md` matches the behavior as built;
   - where the criterion is visible (a screen, a command's output), look at it running, or say that you could not.
3. Check that nothing was built that is not in the plan (PLN-13), and that the error cases and empty states the plan
   names are built and tested.
4. Verify each finding before reporting it (`.agents/skills/aquarium-review/references/guide-findings.md` §3). Do not
   change any file except the record.

Write the record in the working language of the project:

| Acceptance criterion | Test(s) | Decides the criterion? | Spec matches? | Finding | Consequence (blocking / should fix / note) |
| --- | --- | --- | --- | --- | --- |

Then the missing tests, ranked, at most ten, each with setup, action and assertion.

End with: criteria met, criteria not met, unplanned additions found, what you could not check. Reply with only the
table, that last line and the path of the record.

---

> **Template:** `review-plan.md` (`.agents/skills/aquarium-main/assets/templates/review-plan.md`)

<!-- Prompt for the plan review before approval (PLN-21, REV-02). Give it to a subagent with its own context, or paste
it into a new session. Fill in the review range. -->
# Plan review

You are an independent reviewer. You did not write this plan and you have not seen the conversation behind it. Read
only the documents. Check whether <review range: the plan / plan addendum <n> / the change of <date>> would let an
agent build exactly the program the user asked for.

1. Read `records/requirements.md`, `records/plan.md`, `docs/functional-spec.md`, `records/decisions.md` and
   `AGENTS.md`.
2. **Coverage:** every requirement has a function; every function has its module, the mechanism it builds on, its
   step, its acceptance criteria and its entry in the functional specification; nothing is planned that the
   requirements do not carry.
3. **Testability:** every acceptance criterion can be decided by a test; every function the user sees has its error
   cases and its empty state; every edge case is decided or marked as an assumption.
4. **Consistency:** the documents agree with each other: scope and its version, module cut, building blocks,
   retention, tools beyond the package with their ADRs, the mandatory items table.
5. **Completeness:** no applicable mandatory item is open.

Report in the working language of the project:

| Place | Finding | Blocking or note |
| --- | --- | --- |

End with: blocking findings, notes, and whether the plan is ready for approval.

---

> **Template:** `review-rules.md` (`.agents/skills/aquarium-main/assets/templates/review-rules.md`)

<!-- Prompt for the rule review (REV-01, REV-02). Give it to a subagent that starts with an empty context, or paste it
into a new session. Fill in every <placeholder>. -->
# Rule review

You are an independent reviewer. You did not write this code and you have not seen the conversation behind it. Your
task is not to approve it, but to find where it breaks the rules or fails, and to prove each finding.

- Range: <milestone M<n>: the commits <base>..<head> (with GitHub the branch `milestone/m<n>-<slug>` against `main`) /
  the whole project at <head>>
- Passes: 2 and <the numbers chosen with `.agents/skills/aquarium-review/references/guide-passes.md` §2>
- Record: `records/reviews/<M<n>-rule-review.md / final-rule-review.md>`

1. Read `AGENTS.md`, then `.agents/skills/aquarium-main/SKILL.md`, then `.agents/skills/aquarium-review/SKILL.md` and
   its two guides, then the skills and rule files of the changed code (see
   `.agents/skills/aquarium-main/references/index.md`).
2. Write down the picture of the range first (guide-passes.md §1): commands, modules, data, jobs, calls outside,
   screens, tests. No findings yet.
3. Run the passes one at a time, each over the whole range:
   - pass 2 against the binding rules summary, every rule of the loaded rule files, the project rules and recorded
     deviations in `AGENTS.md`, the canonical patterns in the template code and in `docs/patterns.md` once there is
     one (ARC-08: a second way of doing the same thing is a finding), and documentation in the same commit as the
     code, in every required language (DOC-09, DOC-06);
   - the other passes as guide-passes.md §3 describes them.
   For each pass, write what you inspected, also where you found nothing.
4. Verify every candidate before reporting it (guide-findings.md §3): find the code again, try to disprove it, mark
   what depends on code or settings you cannot see as unverified with the exact missing piece. Add no new findings
   while verifying.
5. Do not reopen decisions recorded in `records/decisions.md` or deviations recorded in `AGENTS.md`. A rule is violated
   only where you can name the rule ID and the place. Do not change any file except the record.

Write the record in the working language of the project, in the order of guide-findings.md §9. The findings table:

| No. | Pass | Rule ID | Location (file:line) | Finding: trigger and result | Severity | Consequence (blocking / should fix / note) |
| --- | --- | --- | --- | --- | --- | --- |

Each failure finding is written out below the table in the form of guide-findings.md §1. Then: unverified findings,
rejected candidates in one line each, coverage per pass, the missing tests of pass 16 if it ran.

End with: the number of findings per consequence, and whether the range may get its version and be merged. Never call
the code "secure", "bug-free" or "production-ready". Reply with only the findings table, that last line and the path
of the record.

---

> **Template:** `session-summary.md` (`.agents/skills/aquarium-main/assets/templates/session-summary.md`)

<!-- Template for records/sessions/<YYYY-MM-DD>-<nn>-<slug>.md (DOC-02, GIT-12). Write it in the working language at
the end of every session. A summary, not a transcript; no secrets. -->
# Session <YYYY-MM-DD> <nn>: <topic>

AI tool: <tool and model> · Milestone and step at the start: <…>

## Goal of the session

<…>

## What the user brought in

<In substance; important wishes verbatim.>

## What the agent understood and confirmed

<…>

## Decisions

- <D<n>: … (see decisions.md)>

## Done

- <steps, with commits>

## Open points

- <…>

## Next step

<…>

---

> **Template:** `signpost.md` (`.agents/skills/aquarium-main/assets/templates/signpost.md`)

<!-- Template for AGENTS.md in a signpost folder on the host, when the project lives in WSL or in a Linux VM (SET-05,
aquarium-setup guide-finishing.md §10). Keep the lines for WSL or for the VM, fill in the <…> values, and write the
part "For you" in the working language. Beside it go only the pointer files of the user's AI tools and, on Windows, the
starter for VS Code. No code, no secrets, no copy of the project. -->
# <program>: the project is not in this folder

This folder is only a signpost. <program> lives in <WSL, distribution `<distro>` | the Linux VM `<host>`>:

| Where | Path |
| --- | --- |
| Linux | `/home/<user>/projects/<program>` |
| Windows Explorer (WSL only) | `\\wsl.localhost\<distro>\home\<user>\projects\<program>` |

## For you

Open the project where it lives and start your AI tool there:

- **VS Code:** double-click `Open <program>.cmd`, or run `code --remote wsl+<distro> /home/<user>/projects/<program>`
  (Linux VM: `code --remote ssh-remote+<host> /home/<user>/projects/<program>`).
- **A terminal:** `wsl -d <distro> --cd /home/<user>/projects/<program>` (Linux VM: `ssh <host>`, then
  `cd ~/projects/<program>`), then start your agent's command line there.

## For the agent

You were started in this signpost, not in the project. Create, change and build nothing here, and never copy the
project here: Docker, Git and `scripts/` work only in its Linux file system.

1. Tell the user in one sentence where the project lives, with the paths above.
2. Offer the way under "For you" that fits the tool they use, and wait for them.
3. Only if they want to stay in this tool and it can run commands in the project (`wsl -d <distro> --cd
   /home/<user>/projects/<program> -- <command>`, or over `ssh <host>`): work only that way, read the project's
   `AGENTS.md` and follow it from its first action.

---

> **Template:** `standards-feedback-issue.md` (`.agents/skills/aquarium-main/assets/templates/standards-feedback-issue.md`)

<!-- Body for an issue in the template repository unclefish870/aquarium-template-docker-python (REV-05), with the
headings of its issue form "Rule feedback". Show the complete text to the user before sending. Send only with consent,
with `gh issue create --repo unclefish870/aquarium-template-docker-python --title "<title>" --body-file <file>` or as
a prefilled link to the form (guide-handover.md of aquarium-closing). No project code, data, names or paths. Written
in English. -->
### Aquarium version

<x.y.z>

### AI tool

<tool and model>

### Rule IDs

<PLN-07, …, or "none – missing rule">

### What happened

<A neutral description of the situation, without project details.>

### Why it is a problem

<Which outcome the rule produced, and why it did not fit.>

### Suggestion

<A concrete change to the rules, if there is one.>

### Additional remarks from the user

<Optional.>

---

> **Template:** `standards-feedback.md` (`.agents/skills/aquarium-main/assets/templates/standards-feedback.md`)

<!-- Template for records/standards-feedback.md (REV-05). Write it in the working language. Collect during the work;
ask only after the done message. -->
# Feedback on the Aquarium rules

Aquarium version: <x.y.z>

| No. | Date | Rule ID or topic | Observation | Suggestion | Status |
| --- | --- | --- | --- | --- | --- |
| F1 | <YYYY-MM-DD> | <PLN-07 / "missing rule for …"> | <what happened, without project code, data, names or paths> | <…> | <collected / shown / sent as issue #… / dropped> |
