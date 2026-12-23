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
