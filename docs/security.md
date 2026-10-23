# Security · Sicherheit

> **English:** This document is bilingual. The English version comes first, the German version follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)

## English

The threat model of the program, row by row: for every kind of input, the danger, the countermeasure, where the code
does it and which test proves it. Everything from outside is hostile until it is checked. Paths are relative to the
repository root; a test is named by its file and function.

### How this document is kept

The full gate checks the known patterns with tools (below). Walking the threat model finds the gaps between them: at
every milestone, release and the closing milestone, the agent goes through each section, checks that the code
locations and tests still hold, and adds a row for every new input, such as a new module, adapter or building block.
A countermeasure without a code location is a gap and goes under [Known limits](#known-limits).

### Security gate

`scripts/gates full` runs these checks; any finding stops the gate.

| Check | What it finds | Where |
| --- | --- | --- |
| ruff with the `S` rules (bandit) | `shell=True`, `eval`, `pickle`, unsafe temporary files, hard-coded passwords | `pyproject.toml` (`select`), every commit (pre-commit) |
| pip-audit | known vulnerabilities in the pinned Python packages, checked with their hashes | `scripts/gates` |
| npm audit | known vulnerabilities in the locked npm packages | `scripts/gates`, `scripts/vue.py audit` | <!-- aquarium:block vue -->
| gitleaks over the history | secrets in any commit, also on every commit (pre-commit) | `scripts/gates`, `.pre-commit-config.yaml` |
| `git check-ignore .secrets/` | the agent's secrets folder is not ignored by Git (SEC-06) | `scripts/gates` |

### File names

A name like `-delete.jpg` read as a tool option, path traversal, control characters.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Paths are resolved (`..` and symbolic links included) and must lie below an allowed root: `/data`, `/backups` and the configured folders; writing only below the writable ones | `src/app/kernel/paths.py` (`AppPaths.resolve_allowed`) | `tests/unit/kernel/test_kernel.py`: `test_paths_outside_the_roots_are_not_allowed`, `test_a_symbolic_link_out_of_a_root_is_not_allowed` |
| Every file access of the example module goes through that check; a path outside is refused and logged | `src/app/modules/example/adapters/local_files.py` | `tests/integration/test_example_program.py`: `test_a_path_outside_the_volumes_is_rejected_and_logged` | <!-- aquarium:block example -->
| Tools get file paths after `--` and as absolute paths, so no name is read as an option | `src/app/modules/example/adapters/sha256sum.py` (`digest`) | `tests/unit/modules/example/test_checksum.py`: `test_the_real_tool_computes_the_checksum` | <!-- aquarium:block example -->
| Control and format characters in names reach the log and the terminal escaped (`\u001b`), never raw; a data line also escapes line breaks, so a name cannot forge a second line; JSON output escapes what `json.dumps` leaves raw (C1, DEL, bidi marks) | `src/app/platform/log.py` (`escaped`), `src/app/entrypoints/cli/output.py` (`_shown`, `_json_char`) | `tests/unit/platform/test_log.py`: `test_any_value_stays_on_one_parsable_line`; `tests/unit/entrypoints/test_cli.py`: `test_control_characters_in_names_reach_the_terminal_escaped`, `test_json_output_escapes_what_json_dumps_leaves_raw` |
| A restore takes only paths that stay inside the folder it restores to: relative, without `..`, regular files listed in the manifest | `src/app/modules/backup/domain/archive.py` (`safe_path`), `src/app/modules/backup/adapters/tar_archives.py` (`extract`) | `tests/unit/modules/backup/test_backup_domain.py`: `test_paths_must_stay_inside_the_folder` | <!-- aquarium:block backup -->
| Static files are served only from the program's own folder: Flask's static route joins paths safely, WhiteNoise serves only files it found | `src/app/entrypoints/web_flask/app.py`, `src/app/entrypoints/web_django/settings.py` (`WHITENOISE_USE_FINDERS`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation` | <!-- aquarium:block playwright -->

### File contents and metadata

Manipulated metadata, huge files, archive bombs.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every external program runs with a timeout (`tools.timeout_seconds`) and is stopped after it; its stderr is shortened before it reaches a message or the log | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_a_tool_that_runs_too_long_is_stopped`, `test_a_failing_tool_is_reported_with_shortened_stderr` | <!-- aquarium:block tool-adapter -->
| A backup archive is read as one stream; only regular files count, each written only up to the size in its header and checked against the size and SHA-256 of the manifest; the data is replaced only after every file matched | `src/app/modules/backup/adapters/tar_archives.py` (`extract`, `_extract`), `src/app/modules/backup/application/use_cases/restore_backup.py` | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_truncated_archive_is_damaged`, `test_a_full_disk_while_extracting_leaves_the_data` | <!-- aquarium:block backup -->
| The web server refuses a request body above `web.max_request_bytes` before it reads it, for both frameworks | `src/app/entrypoints/web/serve.py` (`waitress_server`) | `tests/unit/web/test_serve.py`: `test_waitress_refuses_a_body_above_the_limit_before_reading_it` | <!-- aquarium:block web -->
| Flask also checks the limit itself | `src/app/entrypoints/web_flask/app.py` (`MAX_CONTENT_LENGTH`) | `tests/integration/test_flask_program.py`: `test_a_request_above_the_size_limit_is_refused` | <!-- aquarium:block web-flask -->
| Django also checks the limit of form fields itself | `src/app/entrypoints/web_django/settings.py` (`DATA_UPLOAD_MAX_MEMORY_SIZE`) | `tests/unit/web_django/test_settings.py`: `test_the_values_come_from_the_programs_settings` | <!-- aquarium:block web-django -->
| The preview of a restore in the browser reads only the manifest; the restore itself checks the whole archive | `src/app/modules/backup/application/use_cases/restore_backup.py` (`verify`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_changed_file_fails_verification_and_restore` | <!-- aquarium:block backup -->

### Settings and configuration files

Manipulated YAML, XML or JSON.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| YAML only with `safe_load`, as a mapping with an integer `schema_version` | `src/app/platform/files.py` (`read_yaml`) | `tests/unit/platform/test_files.py`: `test_yaml_never_builds_python_objects` |
| `app_config.yaml` is checked against the settings dataclasses: unknown keys, missing keys and wrong types stop the start; `user_overridable` and `environment` may only name known keys | `src/app/platform/config.py`, `src/app/kernel/settings.py` | `tests/unit/platform/test_config.py`: `test_wrong_keys_and_values_stop_the_start`, `test_wrong_lists_stop_the_start` |
| The user settings XML is parsed with defusedxml and `forbid_dtd` (no entities, no external references); only known keys are applied, values that XML cannot hold are refused | `src/app/platform/user_settings.py` | `tests/unit/platform/test_user_settings.py`: `test_a_control_character_is_refused_and_the_file_kept`, `test_a_damaged_file_is_kept_aside_and_replaced`; `tests/unit/platform/test_config.py`: `test_invalid_stored_values_are_skipped_with_a_warning` |
| `ui.json` is checked before it becomes CSS: token names, values without characters that could end a declaration, colors only as `#rrggbb` | `src/app/entrypoints/web/theme.py` | `tests/unit/web/test_theme.py`: `test_an_invalid_ui_json_stops_the_start` | <!-- aquarium:block web -->
| The Docker secret `web_secret_key` must have at least 32 characters | `src/app/entrypoints/web/protection.py` (`secret_key`) | `tests/unit/web/test_web_protection.py`: `test_a_secret_key_from_the_docker_secret_wins` | <!-- aquarium:block web -->

### Tool outputs

Unexpected format, encoding garbage.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Output is decoded as UTF-8 with invalid bytes replaced | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_invalid_bytes_in_the_output_are_replaced` | <!-- aquarium:block tool-adapter -->
| An adapter translates the output into a domain value and treats anything it does not recognise as the error `tool_output_invalid` | `src/app/modules/example/adapters/sha256sum.py` (`parse_digest`) | `tests/unit/modules/example/test_checksum.py`: `test_unexpected_output_is_an_adapter_error` | <!-- aquarium:block example -->
| Tools are called by their absolute path, never through `PATH`, without a shell, and see no secrets: they run with an environment of their own (SEC-02) | `src/app/platform/tools.py` | `tests/unit/platform/test_tools.py`: `test_a_tool_must_be_an_executable_file_at_an_absolute_path`, `test_a_tool_sees_no_secret_from_the_environment` | <!-- aquarium:block tool-adapter -->

<!-- aquarium:begin block web -->
### Web requests

XSS, CSRF, host header attacks (DNS rebinding), brute force. Both frameworks share the protections in
`src/app/entrypoints/web/protection.py`.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every page needs the login, also an address without a page; only `/health`, `/llms.txt`, the login, the setup, the theme and the static files do not (UI-02) | `src/app/entrypoints/web_flask/app.py` (`_guard`, `PUBLIC`) | `tests/integration/test_flask_program.py`: `test_every_page_needs_the_login` | <!-- aquarium:block web-flask -->
| The same for Django; settings, backups, jobs, the recent events and the admin are for administrators only | `src/app/entrypoints/web_django/middleware.py` (`AccessMiddleware`), `src/app/entrypoints/web_django/models.py` (`Account`) | `tests/integration/test_django_program.py`: `test_every_page_needs_the_login`, `test_other_accounts_see_the_status_and_change_only_their_password` | <!-- aquarium:block web-django -->
| Only `localhost`, IP addresses and the names in `web.allowed_hosts` are answered (DNS rebinding needs a name); `/health` answers any host | `src/app/entrypoints/web/protection.py` (`host_allowed`) | `tests/unit/web/test_web_protection.py`: `test_only_localhost_addresses_and_listed_names_are_answered` |
| Flask checks the host before every request and logs a refusal | `src/app/entrypoints/web_flask/app.py` (`_guard`) | `tests/integration/test_flask_program.py`: `test_unknown_host_names_are_refused` | <!-- aquarium:block web-flask -->
| Django does it in its middleware, behind the header middleware | `src/app/entrypoints/web_django/middleware.py` (`GuardMiddleware`) | `tests/integration/test_django_program.py`: `test_unknown_host_names_are_refused` | <!-- aquarium:block web-django -->
| XSS: the templates escape every value (Jinja2 and Django autoescaping); no template or component marks data as safe or inserts HTML; htmx runs without `eval` and script tags and only against the program itself | `src/app/entrypoints/web_flask/templates/base.html`, `src/app/entrypoints/web_django/templates/pages/base.html` (`htmx-config`) | `tests/unit/web/test_no_raw_html.py`: `test_nothing_marks_data_as_safe_html` |
| The content security policy allows only the program's own files, no inline scripts or styles, no frames | `src/app/entrypoints/web/protection.py` (`CONTENT_SECURITY_POLICY`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation`, `test_htmx_runs_under_the_csp` | <!-- aquarium:block playwright -->
| Vue islands get their props as JSON in an attribute the template escapes, render text only through interpolation, and give every island ids of its own | `src/app/entrypoints/web/islands.py` (`props`), `frontend/src/mount.ts` | `tests/unit/web/test_islands.py`; `frontend/tests/mount.test.ts` | <!-- aquarium:block vue -->
| CSRF: a token in the session for every state-changing request, as a form field or, for htmx, as a header; a HEAD request never takes the path of a form | `src/app/entrypoints/web_flask/security.py` (`csrf_token`, `csrf_valid`), `src/app/entrypoints/web_flask/views.py` | `tests/integration/test_flask_program.py`: `test_a_state_changing_request_without_the_token_is_refused`, `test_a_head_request_never_signs_in_or_counts_as_a_failure` | <!-- aquarium:block web-flask -->
| CSRF in Django: `CsrfViewMiddleware`; behind a reverse proxy with HTTPS the names of `web.allowed_hosts` are trusted origins (E140) | `src/app/entrypoints/web_django/settings.py` (`MIDDLEWARE`, `CSRF_TRUSTED_ORIGINS`) | `tests/integration/test_django_program.py`: `test_a_state_changing_request_without_the_token_is_refused`, `test_the_login_works_behind_a_reverse_proxy_with_https` | <!-- aquarium:block web-django -->
| Tokens and one-time codes are compared in constant time as bytes; other characters are refused, never an error | `src/app/entrypoints/web/protection.py` (`code_matches`), `src/app/entrypoints/web_flask/security.py` (`csrf_valid`) | `tests/unit/web/test_web_protection.py`: `test_code_and_token_comparisons_refuse_other_characters_without_an_error` |
| Brute force: every failed login, setup or password form doubles the wait for that client address, up to 60 seconds; an attempt being checked makes parallel ones wait; nobody is locked out | `src/app/entrypoints/web/protection.py` (`LoginThrottle`) | `tests/unit/web/test_web_protection.py`: `test_every_failure_doubles_the_wait_up_to_the_longest`, `test_a_parallel_attempt_waits_while_one_is_checked` |
| Flask applies the wait on the login, setup and password forms | `src/app/entrypoints/web_flask/views.py` | `tests/integration/test_flask_program.py`: `test_a_wrong_password_is_refused_and_the_next_attempt_waits`, `test_changing_the_password_signs_out_other_browsers` | <!-- aquarium:block web-flask -->
| Django applies it on the login, setup and password forms; the admin's login and password pages lead to these | `src/app/entrypoints/web_django/views.py`, `src/app/entrypoints/web_django/admin_site.py` | `tests/integration/test_django_program.py`: `test_a_wrong_password_is_refused_and_the_next_attempt_waits`, `test_the_admin_manages_accounts_and_shows_the_reference_data` | <!-- aquarium:block web-django -->
| The first setup needs the one-time code from the log, unless the first-visit mode was chosen (`web.password_setup`) | `src/app/entrypoints/web/protection.py` (`new_setup_code`), `src/app/entrypoints/web/serve.py` (`_setup_code`) | `tests/integration/test_flask_program.py`: `test_the_first_password_needs_the_code_from_the_log` | <!-- aquarium:block web-flask -->
| The same for Django's first account | `src/app/entrypoints/web_django/views.py` (`setup`) | `tests/integration/test_django_program.py`: `test_the_first_account_needs_the_code_from_the_log` | <!-- aquarium:block web-django -->
| Debug mode is off for good; an error page shows only its error ID | `src/app/entrypoints/web_flask/app.py` (`DEBUG=False`) | `tests/integration/test_flask_program.py`: `test_the_debugger_stays_off_and_errors_show_only_their_id` | <!-- aquarium:block web-flask -->
| The same for Django; its own log lines about refused requests stay out of the log | `src/app/entrypoints/web_django/settings.py` (`DEBUG`), `config/backend/logging.yaml` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` | <!-- aquarium:block web-django -->
| Headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` for pages; Waitress sends no `Server` header | `src/app/entrypoints/web_flask/security.py` (`HEADERS`) | `tests/integration/test_flask_program.py`: `test_every_response_carries_the_security_headers`; `tests/unit/web/test_serve.py`: `test_waitress_listens_on_the_container_port_without_a_server_header` | <!-- aquarium:block web-flask -->
| The same headers through Django's settings, also on a refused host and the maintenance page | `src/app/entrypoints/web_django/settings.py` (`MIDDLEWARE`) | `tests/integration/test_django_program.py`: `test_every_page_carries_the_security_headers` | <!-- aquarium:block web-django -->
| The secret key comes from the Docker secret `web_secret_key`, otherwise it is generated once on `/data` (mode 0640); backups hold it only with `web.backup_key` (E141), otherwise a restore keeps the current one | `src/app/entrypoints/web/protection.py` (`secret_key`), `src/app/modules/backup/adapters/local_data.py` (`kept_out`) | `tests/unit/web/test_web_protection.py`: `test_the_secret_key_is_generated_once_and_kept`; `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_file_kept_out_is_not_backed_up_and_a_restore_keeps_the_current_one` |
| Sessions: cookie `HttpOnly`, `SameSite=Lax`, at most 24 hours from signing in; a new password signs out every other browser | `src/app/entrypoints/web_flask/app.py`, `src/app/entrypoints/web_flask/security.py` (`sign_in`, `signed_in`) | `tests/integration/test_flask_program.py`: `test_the_session_cookie_is_http_only_and_same_site`; `tests/unit/web_flask/test_security.py`: `test_a_login_ends_a_day_after_signing_in_however_often_it_is_used`, `test_signing_in_binds_the_session_to_the_password` | <!-- aquarium:block web-flask -->
| Sessions in Django's database with the same cookie settings, 24 hours after the session last changed | `src/app/entrypoints/web_django/settings.py` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` | <!-- aquarium:block web-django -->
| The password only as a salted scrypt hash (mode 0640); `edit password` asks twice without echo and takes no password on the command line | `src/app/modules/access/adapters/password_file.py`, `src/app/entrypoints/cli/parser.py` (`Kind.SECRET`) | `tests/unit/modules/access/test_access.py`: `test_the_file_keeps_a_salted_scrypt_hash_only`; `tests/integration/test_flask_program.py`: `test_edit_password_takes_no_password_on_the_command_line` | <!-- aquarium:block web-flask -->
| Django's hashers, scrypt first, with its password rules; every changed password is logged | `src/app/entrypoints/web_django/settings.py` (`PASSWORD_HASHERS`), `src/app/entrypoints/web_django/models.py` (`Account.save`) | `tests/integration/test_django_program.py`: `test_an_administrator_without_superuser_manages_the_accounts` | <!-- aquarium:block web-django -->
| Refused requests and failed logins anyone can cause never push an error out of the status page | `src/app/platform/log.py` (`RingBufferHandler`) | `tests/unit/platform/test_log.py`: `test_a_flood_of_warnings_never_pushes_an_error_out` |
<!-- aquarium:end block web -->

### Supply chain

Manipulated binaries or packages.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every file the build uses is pinned with version, SHA-256 and size in one place | `config/build/targets.toml` | the `fetch` stage, below |
| The base image is pinned by digest | `Dockerfile` (`BASE_IMAGE`), `config/build/targets.toml` (`[base_image]`) | `tests/structure/test_forced_duplicates.py`: `test_dockerfile_base_image_is_the_pinned_one` |
| The `fetch` stage checks the Python archive with `sha256sum` before running anything from it, then every other file of the architecture; a mismatch stops the build and names every file | `Dockerfile` (stage `fetch`), `scripts/fetch_toolchain.py` (`check`) | `tests/unit/scripts/test_fetch_toolchain.py`: `test_a_damaged_local_file_stops_the_build_with_every_problem_named` |
| Only `fetch` may reach the network; every later step runs with `--network=none` | `Dockerfile` | the build itself |
| pip installs only from the toolchain, only wheels, each with its SHA-256 (`PIP_NO_INDEX`, `PIP_REQUIRE_HASHES`, `PIP_ONLY_BINARY`) | `Dockerfile` (stage `deps`), `requirements.txt`, `requirements-dev.txt` | the build itself |
| npm packages are checked against the `sha512` of the lock file when they enter the toolchain; npm installs offline from it, without install scripts; Node.js and `node_modules` stay out of the image | `scripts/toolchain.py` (npm), `scripts/vue.py` (`install`), `frontend/.npmrc`, `Dockerfile` (stage `frontend`) | `tests/unit/scripts/test_toolchain_update.py`: `test_an_npm_tarball_must_match_the_integrity_of_the_lock_file`; `tests/integration/test_vue_script.py`; `tests/e2e/run` | <!-- aquarium:block vue -->
| Known vulnerabilities: pip-audit and npm audit in the full gate | `scripts/gates` | the gate itself |

### Own errors

Half-written files, migrations that go wrong, a process killed in between.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Files are written to a temporary file in the same folder, synced and renamed; a failed write keeps the old content | `src/app/platform/files.py` (`write_atomic`, `atomic_file`) | `tests/unit/platform/test_files.py`: `test_a_failed_atomic_write_keeps_the_old_content` |
| SQL only with parameters; temporary files only through `tempfile` (SEC-04) | `src/app/platform/database.py`, `src/app/platform/files.py` | ruff's `S` rules in the gate | <!-- aquarium:block user-db -->
| A backup before every migration of a database with data, one per start; a failed migration is rolled back completely | `src/app/platform/database.py` (`Database.migrate`), `src/app/bootstrap.py` (`_once`) | `tests/unit/platform/test_database.py`: `test_the_backup_runs_before_migrating_a_database_with_data`, `test_a_failing_migration_is_rolled_back_completely` | <!-- aquarium:block user-db -->
| The same for the user settings file | `src/app/platform/user_settings.py` | `tests/unit/platform/test_user_settings.py`: `test_an_older_file_is_migrated_after_a_backup` |
| Django's database: a backup first, its migrations one process at a time; Django rolls back only the failing migration | `src/app/entrypoints/web_django/startup.py` (`prepare`) | `tests/integration/test_django_program.py`: `test_pending_migrations_of_a_database_with_data_run_after_a_backup`, `test_a_fresh_database_is_migrated_without_a_backup` | <!-- aquarium:block web-django -->
| A restore makes a safety backup first and switches with a journal, so an interruption rolls back; a maintenance flag left by a killed restore does not count | `src/app/modules/backup/adapters/local_data.py` (`replace`, `recover`), `src/app/modules/backup/adapters/program_state.py` (`MaintenanceFlag`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_restore_brings_back_the_state_and_keeps_a_safety_backup`, `test_a_flag_left_by_a_killed_restore_does_not_block_the_web` | <!-- aquarium:block backup -->
| A restore refuses a Django database with migrations this version does not know and migrates an older one at once | `src/app/entrypoints/web_django/restore.py` | `tests/unit/web_django/test_restore.py`: `test_a_database_from_a_newer_version_is_refused`; `tests/integration/test_django_program.py`: `test_a_backup_is_made_verified_and_restored_after_the_confirmation` | <!-- aquarium:block web-django -->

### Further measures

| Rule | Measure | Where |
| --- | --- | --- |
| SEC-05 | Secrets only from Docker secrets (`/run/secrets/<name>` or `<NAME>_FILE`); a plain variable is a logged fallback; secret values are masked in the log and never logged with the arguments | `src/app/platform/secrets.py`, `src/app/platform/log.py` (`SecretFilter`), `compose.yaml` |
| SEC-06 | `.secrets/` ignored by Git and Docker, hidden from the dev container | `.gitignore`, `.dockerignore`, `compose.dev.yaml` |
| SEC-10 | Non-root user, any user ID in group 0, read-only root file system, all capabilities dropped, `no-new-privileges`, port published on `127.0.0.1` | `Dockerfile` (`USER`), `compose.yaml`; checked by `tests/e2e/run` |
| SEC-12 | ruff and gitleaks on every commit | `.pre-commit-config.yaml` |

### Known limits

<!-- aquarium:begin block backup -->
- A restore does not check the free space on `/data` beforehand. An archive larger than the free space stops with
  `restore_failed`; the half-restored folder is removed and the data stays as it was.
<!-- aquarium:end block backup -->
<!-- aquarium:begin block web -->
- Behind a reverse proxy or Docker's port forwarding, every browser has the same client address, and the login
  throttle slows them down together (it never locks anyone out). Someone who changes addresses, for example with
  IPv6, is slowed down per address only. The program does not yet read the client address from proxy headers, does
  not mark the session cookie `Secure` for HTTPS and does not support a URL subpath (SEC-07, planned for milestone 7).
<!-- aquarium:end block web -->
<!-- aquarium:begin block web-flask -->
- Flask keeps the session in the signed cookie. Signing out ends it in this browser; a copy of the cookie stays valid
  until its 24 hours end or the password changes.
<!-- aquarium:end block web-flask -->

---

## Deutsch

Das Bedrohungsmodell des Programms, Zeile für Zeile: für jede Art von Eingabe die Gefahr, die Gegenmaßnahme, wo der
Code sie umsetzt und welcher Test sie belegt. Alles von außen ist feindlich, bis es geprüft ist. Pfade sind relativ zum
Wurzelordner des Repositorys; ein Test ist mit Datei und Funktion genannt.

### Wie dieses Dokument gepflegt wird

Das volle Gate prüft die bekannten Muster mit Werkzeugen (unten). Der Gang durch das Bedrohungsmodell findet die Lücken
dazwischen: Bei jedem Meilenstein, Release und im Abschlussmeilenstein geht der Agent jeden Abschnitt durch, prüft, ob
Code-Stellen und Tests noch stimmen, und ergänzt eine Zeile für jede neue Eingabe, etwa durch ein neues Modul, einen
Adapter oder einen Baustein. Eine Gegenmaßnahme ohne Code-Stelle ist eine Lücke und gehört unter
[Bekannte Grenzen](#bekannte-grenzen).

### Sicherheits-Gate

`scripts/gates full` führt diese Prüfungen aus; jeder Fund stoppt das Gate.

| Prüfung | Was sie findet | Wo |
| --- | --- | --- |
| ruff mit den `S`-Regeln (bandit) | `shell=True`, `eval`, `pickle`, unsichere temporäre Dateien, fest eingetragene Passwörter | `pyproject.toml` (`select`), jeder Commit (pre-commit) |
| pip-audit | bekannte Schwachstellen in den gepinnten Python-Paketen, geprüft mit ihren Hashes | `scripts/gates` |
| npm audit | bekannte Schwachstellen in den gesperrten npm-Paketen | `scripts/gates`, `scripts/vue.py audit` | <!-- aquarium:block vue -->
| gitleaks über die Historie | Geheimnisse in irgendeinem Commit, auch bei jedem Commit (pre-commit) | `scripts/gates`, `.pre-commit-config.yaml` |
| `git check-ignore .secrets/` | der Geheimnisordner des Agenten wird von Git nicht ignoriert (SEC-06) | `scripts/gates` |

### Dateinamen

Ein Name wie `-delete.jpg`, der als Option eines Werkzeugs gelesen wird, Pfad-Traversal, Steuerzeichen.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Pfade werden aufgelöst (`..` und symbolische Links eingeschlossen) und müssen unter einer erlaubten Wurzel liegen: `/data`, `/backups` und die konfigurierten Ordner; geschrieben wird nur unter den beschreibbaren | `src/app/kernel/paths.py` (`AppPaths.resolve_allowed`) | `tests/unit/kernel/test_kernel.py`: `test_paths_outside_the_roots_are_not_allowed`, `test_a_symbolic_link_out_of_a_root_is_not_allowed` |
| Jeder Dateizugriff des Beispielmoduls läuft über diese Prüfung; ein Pfad außerhalb wird abgelehnt und geloggt | `src/app/modules/example/adapters/local_files.py` | `tests/integration/test_example_program.py`: `test_a_path_outside_the_volumes_is_rejected_and_logged` | <!-- aquarium:block example -->
| Werkzeuge bekommen Dateipfade nach `--` und als absolute Pfade, damit kein Name als Option gilt | `src/app/modules/example/adapters/sha256sum.py` (`digest`) | `tests/unit/modules/example/test_checksum.py`: `test_the_real_tool_computes_the_checksum` | <!-- aquarium:block example -->
| Steuer- und Formatzeichen in Namen erreichen Log und Terminal maskiert (`\u001b`), nie roh; eine Datenzeile maskiert auch Zeilenumbrüche, damit ein Name keine zweite Zeile vortäuscht; die JSON-Ausgabe maskiert, was `json.dumps` roh lässt (C1, DEL, Bidi-Zeichen) | `src/app/platform/log.py` (`escaped`), `src/app/entrypoints/cli/output.py` (`_shown`, `_json_char`) | `tests/unit/platform/test_log.py`: `test_any_value_stays_on_one_parsable_line`; `tests/unit/entrypoints/test_cli.py`: `test_control_characters_in_names_reach_the_terminal_escaped`, `test_json_output_escapes_what_json_dumps_leaves_raw` |
| Eine Wiederherstellung nimmt nur Pfade, die im Zielordner bleiben: relativ, ohne `..`, reguläre Dateien aus dem Manifest | `src/app/modules/backup/domain/archive.py` (`safe_path`), `src/app/modules/backup/adapters/tar_archives.py` (`extract`) | `tests/unit/modules/backup/test_backup_domain.py`: `test_paths_must_stay_inside_the_folder` | <!-- aquarium:block backup -->
| Statische Dateien kommen nur aus dem eigenen Ordner des Programms: Flasks Route für statische Dateien verbindet Pfade sicher, WhiteNoise liefert nur gefundene Dateien | `src/app/entrypoints/web_flask/app.py`, `src/app/entrypoints/web_django/settings.py` (`WHITENOISE_USE_FINDERS`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation` | <!-- aquarium:block playwright -->

### Dateiinhalte und Metadaten

Manipulierte Metadaten, riesige Dateien, Archivbomben.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Jedes externe Programm läuft mit Zeitlimit (`tools.timeout_seconds`) und wird danach gestoppt; sein stderr wird gekürzt, bevor es eine Meldung oder das Log erreicht | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_a_tool_that_runs_too_long_is_stopped`, `test_a_failing_tool_is_reported_with_shortened_stderr` | <!-- aquarium:block tool-adapter -->
| Ein Sicherungsarchiv wird als ein Datenstrom gelesen; nur reguläre Dateien zählen, jede wird nur bis zur Größe aus ihrem Kopf geschrieben und gegen Größe und SHA-256 des Manifests geprüft; die Daten werden erst ersetzt, wenn jede Datei passt | `src/app/modules/backup/adapters/tar_archives.py` (`extract`, `_extract`), `src/app/modules/backup/application/use_cases/restore_backup.py` | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_truncated_archive_is_damaged`, `test_a_full_disk_while_extracting_leaves_the_data` | <!-- aquarium:block backup -->
| Der Webserver lehnt einen Anfragekörper über `web.max_request_bytes` ab, bevor er ihn liest, für beide Frameworks | `src/app/entrypoints/web/serve.py` (`waitress_server`) | `tests/unit/web/test_serve.py`: `test_waitress_refuses_a_body_above_the_limit_before_reading_it` | <!-- aquarium:block web -->
| Flask prüft die Grenze zusätzlich selbst | `src/app/entrypoints/web_flask/app.py` (`MAX_CONTENT_LENGTH`) | `tests/integration/test_flask_program.py`: `test_a_request_above_the_size_limit_is_refused` | <!-- aquarium:block web-flask -->
| Django prüft die Grenze der Formularfelder zusätzlich selbst | `src/app/entrypoints/web_django/settings.py` (`DATA_UPLOAD_MAX_MEMORY_SIZE`) | `tests/unit/web_django/test_settings.py`: `test_the_values_come_from_the_programs_settings` | <!-- aquarium:block web-django -->
| Die Vorschau einer Wiederherstellung im Browser liest nur das Manifest; die Wiederherstellung selbst prüft das ganze Archiv | `src/app/modules/backup/application/use_cases/restore_backup.py` (`verify`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_changed_file_fails_verification_and_restore` | <!-- aquarium:block backup -->

### Einstellungen und Konfigurationsdateien

Manipuliertes YAML, XML oder JSON.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| YAML nur mit `safe_load`, als Mapping mit ganzzahliger `schema_version` | `src/app/platform/files.py` (`read_yaml`) | `tests/unit/platform/test_files.py`: `test_yaml_never_builds_python_objects` |
| `app_config.yaml` wird gegen die Dataclasses der Einstellungen geprüft: unbekannte und fehlende Schlüssel und falsche Typen stoppen den Start; `user_overridable` und `environment` dürfen nur bekannte Schlüssel nennen | `src/app/platform/config.py`, `src/app/kernel/settings.py` | `tests/unit/platform/test_config.py`: `test_wrong_keys_and_values_stop_the_start`, `test_wrong_lists_stop_the_start` |
| Das XML der Nutzereinstellungen wird mit defusedxml und `forbid_dtd` gelesen (keine Entitäten, keine externen Verweise); nur bekannte Schlüssel gelten, Werte, die XML nicht fassen kann, werden abgelehnt | `src/app/platform/user_settings.py` | `tests/unit/platform/test_user_settings.py`: `test_a_control_character_is_refused_and_the_file_kept`, `test_a_damaged_file_is_kept_aside_and_replaced`; `tests/unit/platform/test_config.py`: `test_invalid_stored_values_are_skipped_with_a_warning` |
| `ui.json` wird geprüft, bevor es CSS wird: Namen der Tokens, Werte ohne Zeichen, die eine Deklaration beenden könnten, Farben nur als `#rrggbb` | `src/app/entrypoints/web/theme.py` | `tests/unit/web/test_theme.py`: `test_an_invalid_ui_json_stops_the_start` | <!-- aquarium:block web -->
| Das Docker-Secret `web_secret_key` muss mindestens 32 Zeichen haben | `src/app/entrypoints/web/protection.py` (`secret_key`) | `tests/unit/web/test_web_protection.py`: `test_a_secret_key_from_the_docker_secret_wins` | <!-- aquarium:block web -->

### Ausgaben von Werkzeugen

Unerwartetes Format, kaputte Zeichenkodierung.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Die Ausgabe wird als UTF-8 dekodiert, ungültige Bytes werden ersetzt | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_invalid_bytes_in_the_output_are_replaced` | <!-- aquarium:block tool-adapter -->
| Ein Adapter übersetzt die Ausgabe in einen Wert der Domäne und behandelt alles, was er nicht erkennt, als Fehler `tool_output_invalid` | `src/app/modules/example/adapters/sha256sum.py` (`parse_digest`) | `tests/unit/modules/example/test_checksum.py`: `test_unexpected_output_is_an_adapter_error` | <!-- aquarium:block example -->
| Werkzeuge werden über ihren absoluten Pfad aufgerufen, nie über `PATH`, ohne Shell, und sehen keine Geheimnisse: Sie laufen mit eigener Umgebung (SEC-02) | `src/app/platform/tools.py` | `tests/unit/platform/test_tools.py`: `test_a_tool_must_be_an_executable_file_at_an_absolute_path`, `test_a_tool_sees_no_secret_from_the_environment` | <!-- aquarium:block tool-adapter -->

<!-- aquarium:begin block web -->
### Webanfragen

XSS, CSRF, Angriffe über den Host-Header (DNS-Rebinding), Durchprobieren von Passwörtern. Beide Frameworks teilen die
Schutzmaßnahmen in `src/app/entrypoints/web/protection.py`.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Jede Seite braucht die Anmeldung, auch eine Adresse ohne Seite; nur `/health`, `/llms.txt`, die Anmeldung, die Einrichtung, das Theme und die statischen Dateien nicht (UI-02) | `src/app/entrypoints/web_flask/app.py` (`_guard`, `PUBLIC`) | `tests/integration/test_flask_program.py`: `test_every_page_needs_the_login` | <!-- aquarium:block web-flask -->
| Dasselbe für Django; Einstellungen, Sicherungen, Jobs, die letzten Ereignisse und der Admin sind nur für Administratoren | `src/app/entrypoints/web_django/middleware.py` (`AccessMiddleware`), `src/app/entrypoints/web_django/models.py` (`Account`) | `tests/integration/test_django_program.py`: `test_every_page_needs_the_login`, `test_other_accounts_see_the_status_and_change_only_their_password` | <!-- aquarium:block web-django -->
| Nur `localhost`, IP-Adressen und die Namen in `web.allowed_hosts` bekommen eine Antwort (DNS-Rebinding braucht einen Namen); `/health` antwortet jedem Host | `src/app/entrypoints/web/protection.py` (`host_allowed`) | `tests/unit/web/test_web_protection.py`: `test_only_localhost_addresses_and_listed_names_are_answered` |
| Flask prüft den Host vor jeder Anfrage und loggt eine Ablehnung | `src/app/entrypoints/web_flask/app.py` (`_guard`) | `tests/integration/test_flask_program.py`: `test_unknown_host_names_are_refused` | <!-- aquarium:block web-flask -->
| Django tut es in seiner Middleware, hinter der Middleware der Header | `src/app/entrypoints/web_django/middleware.py` (`GuardMiddleware`) | `tests/integration/test_django_program.py`: `test_unknown_host_names_are_refused` | <!-- aquarium:block web-django -->
| XSS: Die Vorlagen maskieren jeden Wert (Autoescaping von Jinja2 und Django); keine Vorlage und keine Komponente erklärt Daten für sicher oder setzt HTML ein; htmx läuft ohne `eval` und Script-Tags und nur gegen das Programm selbst | `src/app/entrypoints/web_flask/templates/base.html`, `src/app/entrypoints/web_django/templates/pages/base.html` (`htmx-config`) | `tests/unit/web/test_no_raw_html.py`: `test_nothing_marks_data_as_safe_html` |
| Die Content Security Policy erlaubt nur die eigenen Dateien des Programms, keine Inline-Skripte oder -Stile, keine Frames | `src/app/entrypoints/web/protection.py` (`CONTENT_SECURITY_POLICY`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation`, `test_htmx_runs_under_the_csp` | <!-- aquarium:block playwright -->
| Vue-Inseln bekommen ihre Props als JSON in einem Attribut, das die Vorlage maskiert, zeigen Text nur über Interpolation und bekommen je Insel eigene IDs | `src/app/entrypoints/web/islands.py` (`props`), `frontend/src/mount.ts` | `tests/unit/web/test_islands.py`; `frontend/tests/mount.test.ts` | <!-- aquarium:block vue -->
| CSRF: ein Token in der Sitzung für jede zustandsändernde Anfrage, als Formularfeld oder, für htmx, als Header; eine HEAD-Anfrage nimmt nie den Weg eines Formulars | `src/app/entrypoints/web_flask/security.py` (`csrf_token`, `csrf_valid`), `src/app/entrypoints/web_flask/views.py` | `tests/integration/test_flask_program.py`: `test_a_state_changing_request_without_the_token_is_refused`, `test_a_head_request_never_signs_in_or_counts_as_a_failure` | <!-- aquarium:block web-flask -->
| CSRF in Django: `CsrfViewMiddleware`; hinter einem Reverse Proxy mit HTTPS gelten die Namen aus `web.allowed_hosts` als vertrauenswürdige Herkunft (E140) | `src/app/entrypoints/web_django/settings.py` (`MIDDLEWARE`, `CSRF_TRUSTED_ORIGINS`) | `tests/integration/test_django_program.py`: `test_a_state_changing_request_without_the_token_is_refused`, `test_the_login_works_behind_a_reverse_proxy_with_https` | <!-- aquarium:block web-django -->
| Tokens und Einmal-Codes werden in konstanter Zeit als Bytes verglichen; andere Zeichen werden abgelehnt, nie ein Fehler | `src/app/entrypoints/web/protection.py` (`code_matches`), `src/app/entrypoints/web_flask/security.py` (`csrf_valid`) | `tests/unit/web/test_web_protection.py`: `test_code_and_token_comparisons_refuse_other_characters_without_an_error` |
| Durchprobieren: Jeder fehlgeschlagene Versuch bei Anmeldung, Einrichtung oder Passwort verdoppelt die Wartezeit für diese Client-Adresse, bis 60 Sekunden; ein Versuch in Prüfung lässt parallele warten; niemand wird ausgesperrt | `src/app/entrypoints/web/protection.py` (`LoginThrottle`) | `tests/unit/web/test_web_protection.py`: `test_every_failure_doubles_the_wait_up_to_the_longest`, `test_a_parallel_attempt_waits_while_one_is_checked` |
| Flask wendet die Wartezeit auf Anmeldung, Einrichtung und Passwortformular an | `src/app/entrypoints/web_flask/views.py` | `tests/integration/test_flask_program.py`: `test_a_wrong_password_is_refused_and_the_next_attempt_waits`, `test_changing_the_password_signs_out_other_browsers` | <!-- aquarium:block web-flask -->
| Django wendet sie auf Anmeldung, Einrichtung und Passwortformular an; Anmeldung und Passwortseite des Admins führen dorthin | `src/app/entrypoints/web_django/views.py`, `src/app/entrypoints/web_django/admin_site.py` | `tests/integration/test_django_program.py`: `test_a_wrong_password_is_refused_and_the_next_attempt_waits`, `test_the_admin_manages_accounts_and_shows_the_reference_data` | <!-- aquarium:block web-django -->
| Die erste Einrichtung braucht den Einmal-Code aus dem Log, außer der Modus „erster Besuch“ wurde gewählt (`web.password_setup`) | `src/app/entrypoints/web/protection.py` (`new_setup_code`), `src/app/entrypoints/web/serve.py` (`_setup_code`) | `tests/integration/test_flask_program.py`: `test_the_first_password_needs_the_code_from_the_log` | <!-- aquarium:block web-flask -->
| Dasselbe für Djangos erstes Konto | `src/app/entrypoints/web_django/views.py` (`setup`) | `tests/integration/test_django_program.py`: `test_the_first_account_needs_the_code_from_the_log` | <!-- aquarium:block web-django -->
| Der Debug-Modus ist dauerhaft aus; eine Fehlerseite zeigt nur ihre Fehler-ID | `src/app/entrypoints/web_flask/app.py` (`DEBUG=False`) | `tests/integration/test_flask_program.py`: `test_the_debugger_stays_off_and_errors_show_only_their_id` | <!-- aquarium:block web-flask -->
| Dasselbe für Django; seine eigenen Logzeilen über abgelehnte Anfragen bleiben aus dem Log | `src/app/entrypoints/web_django/settings.py` (`DEBUG`), `config/backend/logging.yaml` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` | <!-- aquarium:block web-django -->
| Header bei jeder Antwort: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` für Seiten; Waitress sendet keinen `Server`-Header | `src/app/entrypoints/web_flask/security.py` (`HEADERS`) | `tests/integration/test_flask_program.py`: `test_every_response_carries_the_security_headers`; `tests/unit/web/test_serve.py`: `test_waitress_listens_on_the_container_port_without_a_server_header` | <!-- aquarium:block web-flask -->
| Dieselben Header über Djangos Einstellungen, auch bei abgelehntem Host und auf der Wartungsseite | `src/app/entrypoints/web_django/settings.py` (`MIDDLEWARE`) | `tests/integration/test_django_program.py`: `test_every_page_carries_the_security_headers` | <!-- aquarium:block web-django -->
| Der geheime Schlüssel kommt aus dem Docker-Secret `web_secret_key`, sonst wird er einmal auf `/data` erzeugt (Modus 0640); Sicherungen enthalten ihn nur mit `web.backup_key` (E141), sonst behält eine Wiederherstellung den aktuellen | `src/app/entrypoints/web/protection.py` (`secret_key`), `src/app/modules/backup/adapters/local_data.py` (`kept_out`) | `tests/unit/web/test_web_protection.py`: `test_the_secret_key_is_generated_once_and_kept`; `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_file_kept_out_is_not_backed_up_and_a_restore_keeps_the_current_one` |
| Sitzungen: Cookie `HttpOnly`, `SameSite=Lax`, höchstens 24 Stunden ab der Anmeldung; ein neues Passwort meldet alle anderen Browser ab | `src/app/entrypoints/web_flask/app.py`, `src/app/entrypoints/web_flask/security.py` (`sign_in`, `signed_in`) | `tests/integration/test_flask_program.py`: `test_the_session_cookie_is_http_only_and_same_site`; `tests/unit/web_flask/test_security.py`: `test_a_login_ends_a_day_after_signing_in_however_often_it_is_used`, `test_signing_in_binds_the_session_to_the_password` | <!-- aquarium:block web-flask -->
| Sitzungen in Djangos Datenbank mit denselben Cookie-Einstellungen, 24 Stunden nach der letzten Änderung der Sitzung | `src/app/entrypoints/web_django/settings.py` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` | <!-- aquarium:block web-django -->
| Das Passwort nur als gesalzener scrypt-Hash (Modus 0640); `edit password` fragt zweimal ohne Echo und nimmt kein Passwort auf der Befehlszeile | `src/app/modules/access/adapters/password_file.py`, `src/app/entrypoints/cli/parser.py` (`Kind.SECRET`) | `tests/unit/modules/access/test_access.py`: `test_the_file_keeps_a_salted_scrypt_hash_only`; `tests/integration/test_flask_program.py`: `test_edit_password_takes_no_password_on_the_command_line` | <!-- aquarium:block web-flask -->
| Djangos Hasher, scrypt zuerst, mit seinen Passwortregeln; jedes geänderte Passwort wird geloggt | `src/app/entrypoints/web_django/settings.py` (`PASSWORD_HASHERS`), `src/app/entrypoints/web_django/models.py` (`Account.save`) | `tests/integration/test_django_program.py`: `test_an_administrator_without_superuser_manages_the_accounts` | <!-- aquarium:block web-django -->
| Abgelehnte Anfragen und fehlgeschlagene Anmeldungen, die jeder auslösen kann, verdrängen nie einen Fehler von der Statusseite | `src/app/platform/log.py` (`RingBufferHandler`) | `tests/unit/platform/test_log.py`: `test_a_flood_of_warnings_never_pushes_an_error_out` |
<!-- aquarium:end block web -->

### Lieferkette

Manipulierte Programme oder Pakete.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Jede Datei, die der Build verwendet, ist an einer Stelle mit Version, SHA-256 und Größe festgelegt | `config/build/targets.toml` | die Stufe `fetch`, unten |
| Das Basis-Image ist über seinen Digest festgelegt | `Dockerfile` (`BASE_IMAGE`), `config/build/targets.toml` (`[base_image]`) | `tests/structure/test_forced_duplicates.py`: `test_dockerfile_base_image_is_the_pinned_one` |
| Die Stufe `fetch` prüft das Python-Archiv mit `sha256sum`, bevor sie etwas daraus startet, danach jede andere Datei der Architektur; eine Abweichung stoppt den Build und nennt jede Datei | `Dockerfile` (Stufe `fetch`), `scripts/fetch_toolchain.py` (`check`) | `tests/unit/scripts/test_fetch_toolchain.py`: `test_a_damaged_local_file_stops_the_build_with_every_problem_named` |
| Nur `fetch` darf ins Netz; jeder spätere Schritt läuft mit `--network=none` | `Dockerfile` | der Build selbst |
| pip installiert nur aus der Toolchain, nur Wheels, jedes mit seinem SHA-256 (`PIP_NO_INDEX`, `PIP_REQUIRE_HASHES`, `PIP_ONLY_BINARY`) | `Dockerfile` (Stufe `deps`), `requirements.txt`, `requirements-dev.txt` | der Build selbst |
| npm-Pakete werden beim Eintritt in die Toolchain gegen den `sha512` der Lock-Datei geprüft; npm installiert offline daraus, ohne Installationsskripte; Node.js und `node_modules` bleiben aus dem Image | `scripts/toolchain.py` (npm), `scripts/vue.py` (`install`), `frontend/.npmrc`, `Dockerfile` (Stufe `frontend`) | `tests/unit/scripts/test_toolchain_update.py`: `test_an_npm_tarball_must_match_the_integrity_of_the_lock_file`; `tests/integration/test_vue_script.py`; `tests/e2e/run` | <!-- aquarium:block vue -->
| Bekannte Schwachstellen: pip-audit und npm audit im vollen Gate | `scripts/gates` | das Gate selbst |

### Eigene Fehler

Halb geschriebene Dateien, Migrationen, die schiefgehen, ein Prozess, der mittendrin endet.

| Gegenmaßnahme | Wo | Belegt durch |
| --- | --- | --- |
| Dateien werden in eine temporäre Datei im selben Ordner geschrieben, synchronisiert und umbenannt; ein fehlgeschlagener Schreibvorgang lässt den alten Inhalt stehen | `src/app/platform/files.py` (`write_atomic`, `atomic_file`) | `tests/unit/platform/test_files.py`: `test_a_failed_atomic_write_keeps_the_old_content` |
| SQL nur mit Parametern; temporäre Dateien nur über `tempfile` (SEC-04) | `src/app/platform/database.py`, `src/app/platform/files.py` | die `S`-Regeln von ruff im Gate | <!-- aquarium:block user-db -->
| Eine Sicherung vor jeder Migration einer Datenbank mit Daten, eine je Start; eine fehlgeschlagene Migration wird vollständig zurückgerollt | `src/app/platform/database.py` (`Database.migrate`), `src/app/bootstrap.py` (`_once`) | `tests/unit/platform/test_database.py`: `test_the_backup_runs_before_migrating_a_database_with_data`, `test_a_failing_migration_is_rolled_back_completely` | <!-- aquarium:block user-db -->
| Dasselbe für die Datei der Nutzereinstellungen | `src/app/platform/user_settings.py` | `tests/unit/platform/test_user_settings.py`: `test_an_older_file_is_migrated_after_a_backup` |
| Djangos Datenbank: zuerst eine Sicherung, ihre Migrationen ein Prozess nach dem anderen; Django rollt nur die fehlgeschlagene Migration zurück | `src/app/entrypoints/web_django/startup.py` (`prepare`) | `tests/integration/test_django_program.py`: `test_pending_migrations_of_a_database_with_data_run_after_a_backup`, `test_a_fresh_database_is_migrated_without_a_backup` | <!-- aquarium:block web-django -->
| Eine Wiederherstellung macht zuerst eine Sicherheitskopie und tauscht mit einem Journal, sodass eine Unterbrechung zurückgerollt wird; ein Wartungsflag, das eine abgebrochene Wiederherstellung hinterlässt, zählt nicht | `src/app/modules/backup/adapters/local_data.py` (`replace`, `recover`), `src/app/modules/backup/adapters/program_state.py` (`MaintenanceFlag`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_restore_brings_back_the_state_and_keeps_a_safety_backup`, `test_a_flag_left_by_a_killed_restore_does_not_block_the_web` | <!-- aquarium:block backup -->
| Eine Wiederherstellung lehnt eine Django-Datenbank mit Migrationen ab, die diese Version nicht kennt, und migriert eine ältere sofort | `src/app/entrypoints/web_django/restore.py` | `tests/unit/web_django/test_restore.py`: `test_a_database_from_a_newer_version_is_refused`; `tests/integration/test_django_program.py`: `test_a_backup_is_made_verified_and_restored_after_the_confirmation` | <!-- aquarium:block web-django -->

### Weitere Maßnahmen

| Regel | Maßnahme | Wo |
| --- | --- | --- |
| SEC-05 | Geheimnisse nur aus Docker-Secrets (`/run/secrets/<name>` oder `<NAME>_FILE`); eine einfache Variable ist ein geloggter Rückfall; geheime Werte werden im Log maskiert und nie mit den Argumenten geloggt | `src/app/platform/secrets.py`, `src/app/platform/log.py` (`SecretFilter`), `compose.yaml` |
| SEC-06 | `.secrets/` von Git und Docker ignoriert, im Dev-Container verborgen | `.gitignore`, `.dockerignore`, `compose.dev.yaml` |
| SEC-10 | Nutzer ohne Root-Rechte, jede Nutzer-ID in Gruppe 0, nur lesbares Wurzeldateisystem, alle Capabilities entzogen, `no-new-privileges`, Port auf `127.0.0.1` veröffentlicht | `Dockerfile` (`USER`), `compose.yaml`; geprüft von `tests/e2e/run` |
| SEC-12 | ruff und gitleaks bei jedem Commit | `.pre-commit-config.yaml` |

### Bekannte Grenzen

<!-- aquarium:begin block backup -->
- Eine Wiederherstellung prüft den freien Platz auf `/data` nicht vorab. Ein Archiv, das größer ist als der freie
  Platz, stoppt mit `restore_failed`; der halb wiederhergestellte Ordner wird entfernt, die Daten bleiben, wie sie waren.
<!-- aquarium:end block backup -->
<!-- aquarium:begin block web -->
- Hinter einem Reverse Proxy oder Dockers Portweiterleitung haben alle Browser dieselbe Client-Adresse, und die
  Login-Bremse verlangsamt sie gemeinsam (sie sperrt nie jemanden aus). Wer die Adresse wechselt, etwa mit IPv6, wird nur
  je Adresse gebremst. Das Programm liest die Client-Adresse noch nicht aus Proxy-Headern, markiert das Sitzungscookie
  für HTTPS noch nicht als `Secure` und unterstützt keinen Unterpfad (SEC-07, geplant für Meilenstein 7).
<!-- aquarium:end block web -->
<!-- aquarium:begin block web-flask -->
- Flask hält die Sitzung im signierten Cookie. Abmelden beendet sie in diesem Browser; eine Kopie des Cookies bleibt
  gültig, bis ihre 24 Stunden enden oder das Passwort sich ändert.
<!-- aquarium:end block web-flask -->
