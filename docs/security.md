# Security

The threat model of the program, row by row: for every kind of input, the danger, the countermeasure, where the code
does it and which test proves it. Everything from outside is hostile until it is checked. Paths are relative to the
repository root; a test is named by its file and function.

## How this document is kept

The full gate checks the known patterns with tools (below). Walking the threat model finds the gaps between them: at
every milestone, release and the closing milestone, the agent goes through each section, checks that the code
locations and tests still hold, and adds a row for every new input, such as a new module, adapter or building block.
A countermeasure without a code location is a gap and goes under [Known limits](#known-limits).

## Security gate

`scripts/gates full` runs these checks; any finding stops the gate.

| Check | What it finds | Where |
| --- | --- | --- |
| ruff with the `S` rules (bandit) | `shell=True`, `eval`, `pickle`, unsafe temporary files, hard-coded passwords | `pyproject.toml` (`select`), every commit (pre-commit) |
| pip-audit | known vulnerabilities in the pinned Python packages, checked with their hashes | `scripts/gates` |
| npm audit | known vulnerabilities in the locked npm packages; only the accepted ones below pass | `scripts/gates`, `scripts/vue.py audit`, `config/build/audit-exceptions.toml` |
| gitleaks over the history | secrets in any commit, also on every commit (pre-commit) | `scripts/gates`, `.pre-commit-config.yaml` |
| `git check-ignore .secrets/` | the agent's secrets folder is not ignored by Git (SEC-06) | `scripts/gates` |

### Accepted advisories

An advisory passes the gate only when `config/build/audit-exceptions.toml` lists it: low, or moderate in a package
only development and build use (`npm audit --omit=dev` does not report it, and it is not one of the build packages
whose own code goes into the browser's files: `BUNDLED` and the Workbox modules in `scripts/vue.py`), without a fixed
version the depending
packages accept, in a package that never runs on input from outside, with its reason and a review date. One that
rises above that, one past its review date and one npm no longer reports stop the gate
(`tests/unit/scripts/test_vue.py`).

| Advisory | Package | Why it is accepted | Review |
| --- | --- | --- | --- |
| [GHSA-gcqx-w48m-w2h4](https://github.com/advisories/GHSA-gcqx-w48m-w2h4) (low) | `deepmerge` 4.3.1 | Prototype poisoning in `mergeObject()`, no fixed version. Only in the build, through `vite-plugin-pwa` → `workbox-build` → `@rollup/plugin-node-resolve`, which merges the build's own Rollup options; nothing of it is in the image or the browser | 2027-01-29 |
| [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249) (moderate) | `minimatch` 10.2.6, 5.1.9 | Denial of service through amplifying glob patterns, fixed only in 11.0.1, which none of the depending packages accepts. Only in development and build: ESLint, typescript-eslint, `@vue/test-utils` → `js-beautify` and `workbox-build` match patterns of the project's own configuration; nothing of it is in the image or the browser | 2027-02-04 |
| [GHSA-3g3m-2fjr-6pw4](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4) (moderate) | `glob` 13.0.6, 11.1.0 | A search cancelled through `AbortSignal` goes on walking the file system, fixed only in 14.0.2, which none of the depending packages accepts. Only in development and build: `@vue/test-utils` → `js-beautify` and `workbox-build` search with the project's own patterns and pass no `AbortSignal`; nothing of it is in the image or the browser | 2027-02-04 |
| [GHSA-4mjr-xmp4-gh2g](https://github.com/advisories/GHSA-4mjr-xmp4-gh2g) (moderate) | `qs` 6.15.1 | Denial of service through an attacker-controlled `isBuffer`, fixed only above 6.16.0, while `typed-rest-client` pins `qs` to 6.15.1. Only in development: `@stryker-mutator/core` → `typed-rest-client`, the HTTP client of Stryker's dashboard reporter, which the project does not use; nothing of it is in the image or the browser | 2027-02-12 |
| [GHSA-6pq8-jhm2-2vcw](https://github.com/advisories/GHSA-6pq8-jhm2-2vcw) (moderate) | `qs` 6.15.1 | `qs.stringify` with `arrayFormat: 'comma'` throws on array elements with a non-callable own `toString`, fixed only above 6.16.0, while `typed-rest-client` pins `qs` to 6.15.1. Only in development: `@stryker-mutator/core` → `typed-rest-client`, the HTTP client of Stryker's dashboard reporter, which the project does not use; nothing of it is in the image or the browser | 2027-02-12 |
| [GHSA-q8mj-m7cp-5q26](https://github.com/advisories/GHSA-q8mj-m7cp-5q26) (moderate) | `qs` 6.15.1 | `qs.stringify` throws on null or undefined entries in comma-format arrays with `encodeValuesOnly`, fixed only above 6.16.0, while `typed-rest-client` pins `qs` to 6.15.1. Only in development: `@stryker-mutator/core` → `typed-rest-client`, the HTTP client of Stryker's dashboard reporter, which the project does not use; nothing of it is in the image or the browser | 2027-02-12 |
| [GHSA-x5fp-wj9c-mxmx](https://github.com/advisories/GHSA-x5fp-wj9c-mxmx) (moderate) | `qs` 6.15.1 | Array-limit bypass through bracket-key comma parsing, fixed only above 6.16.0, while `typed-rest-client` pins `qs` to 6.15.1. Only in development: `@stryker-mutator/core` → `typed-rest-client`, the HTTP client of Stryker's dashboard reporter, which the project does not use; nothing of it is in the image or the browser | 2027-02-12 |

## File names

A name like `-delete.jpg` read as a tool option, path traversal, control characters.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Working data lies only in the areas of the file arm, `/data` and the configured folders, never in `/config`; a user's path is resolved by its text (`..`), then reached relative to its area, each folder opened without following a symbolic link; writing only in `/data` and the writable folders, never in `/data/backups` | `src/app/platform/file_arm/area.py` (`LocalArea`), `src/app/platform/safe_walk.py`, `src/app/modules/example/adapters/area_files.py` | `tests/unit/modules/example/test_area_files.py`: `test_paths_outside_the_areas_are_not_allowed`, `test_a_symbolic_link_out_of_an_area_is_never_followed`, `test_the_backups_are_readable_but_not_writable`, `test_the_config_volume_is_no_working_data`; `tests/unit/platform/test_file_arm.py`: `test_a_folder_swapped_for_a_link_while_open_is_not_followed` |
| Every file access of the example module goes through the file arm: only `/data` and the external folders, never `/config`, each path relative to its area, never through a symbolic link; a path outside is refused and logged | `src/app/modules/example/adapters/area_files.py`, `src/app/platform/file_arm/` | `tests/integration/test_example_program.py`: `test_a_path_outside_the_volumes_is_rejected_and_logged` | <!-- aquarium:block example -->
| Tools get file paths after `--` and as absolute paths, so no name is read as an option | `src/app/modules/example/adapters/sha256sum.py` (`digest`) | `tests/unit/modules/example/test_checksum.py`: `test_the_real_tool_computes_the_checksum` | <!-- aquarium:block example -->
| Control and format characters in names reach the log and the terminal escaped (`\u001b`), never raw; a data line also escapes line breaks, so a name cannot forge a second line; JSON output escapes what `json.dumps` leaves raw (C1, DEL, bidi marks) | `src/app/platform/log.py` (`escaped`), `src/app/entrypoints/cli/output.py` (`_shown`, `_json_char`) | `tests/unit/platform/test_log.py`: `test_any_value_stays_on_one_parsable_line`; `tests/unit/entrypoints/test_cli.py`: `test_control_characters_in_names_reach_the_terminal_escaped`, `test_json_output_escapes_what_json_dumps_leaves_raw` |
| A restore takes only paths that stay inside the folder it restores to: relative, without `..`, regular files listed in the manifest | `src/app/modules/backup/domain/archive.py` (`safe_path`), `src/app/modules/backup/adapters/tar_archives.py` (`extract`) | `tests/unit/modules/backup/test_backup_domain.py`: `test_paths_must_stay_inside_the_folder` |
| Static files are served only from the program's own folder: WhiteNoise serves only files it found | `src/app/entrypoints/web/settings.py` (`WHITENOISE_USE_FINDERS`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation` |

## File contents and metadata

Manipulated metadata, huge files, archive bombs.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every external program runs with a timeout (`tools.timeout_seconds`) and is stopped after it; its stderr is shortened before it reaches a message or the log | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_a_tool_that_runs_too_long_is_stopped`, `test_a_failing_tool_is_reported_with_shortened_stderr` |
| A backup archive is read as one stream; only regular files count, each written only up to the size in its header and checked against the size and SHA-256 of the manifest; the data is replaced only after every file matched | `src/app/modules/backup/adapters/tar_archives.py` (`extract`, `_extract`), `src/app/modules/backup/application/use_cases/restore_backup.py` | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_truncated_archive_is_damaged`, `test_a_full_disk_while_extracting_leaves_the_data` |
| A request body above `web.max_request_bytes` is refused with 413 before it is read, one without a length with 411, before Django sees either | `src/app/entrypoints/web/limits.py` (`BodyLimit`) | `tests/unit/web/test_limits.py`: `test_a_larger_body_is_refused_before_it_is_read`, `test_a_body_of_unknown_size_is_refused` |
| Django also checks the limit of form fields itself | `src/app/entrypoints/web/settings.py` (`DATA_UPLOAD_MAX_MEMORY_SIZE`) | `tests/unit/web/test_settings.py`: `test_the_values_come_from_the_programs_settings` |
| The preview of a restore in the browser reads only the manifest; the restore itself checks the whole archive | `src/app/modules/backup/application/use_cases/restore_backup.py` (`verify`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_changed_file_fails_verification_and_restore` |

## Settings and configuration files

Manipulated YAML, XML or JSON.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| YAML only with `safe_load`, as a mapping with an integer `schema_version` | `src/app/platform/files.py` (`read_yaml`) | `tests/unit/platform/test_files.py`: `test_yaml_never_builds_python_objects` |
| `app_config.yaml` and the settings definition are checked against the settings dataclasses: unknown keys, missing keys, a key in both files and wrong types stop the start; the definition's types, limits and choices must match | `src/app/platform/config.py`, `src/app/platform/settings_definition.py`, `src/app/kernel/settings.py` | `tests/unit/platform/test_config.py`: `test_wrong_keys_and_values_stop_the_start`, `test_a_definition_that_does_not_match_settings_stops_the_start` |
| The settings definition and exported settings are parsed with defusedxml and `forbid_dtd` (no entities, no external references) and checked against `settings.xsd`; only values the definition allows apply | `src/app/platform/settings_definition.py`, `src/app/platform/config.py` | `tests/unit/platform/test_settings_definition.py`: `test_a_document_the_schema_refuses_stops_the_start`, `test_invalid_text_values_are_rejected`; `tests/unit/platform/test_config.py`: `test_only_usable_stored_values_apply` |
| `ui.json` is checked before it becomes CSS, by the build and again at start: token names, values without characters that could end a declaration, colors only as `#rrggbb` | `frontend/build/tokens.ts`, `src/app/entrypoints/web/theme.py` | `frontend/tests/build/tokens.test.ts`; `tests/unit/web/test_theme.py`: `test_an_invalid_ui_json_stops_the_start` |
| The built stylesheets hold no `data:` addresses (the CSP allows images only from the program); only through Vite's dev server, in development mode, inline styles and `data:` images are allowed | `frontend/build/data-urls.ts`, `src/app/entrypoints/web/assets.py` (`through_dev_server`), `src/app/entrypoints/web/protection.py` (`DEV_SERVER_POLICY`) | `frontend/tests/build/data-urls.test.ts`; `tests/integration/test_django_program.py`: `test_only_in_development_mode_the_dev_server_gets_its_sources_and_a_looser_csp` |
| `.env` holds only harmless values: every variable is listed with its type, names and values that look like secrets are refused, no `env_file:`, a local `.env` is checked by the same rules and ignored by Git | `config/build/environment.toml`, `.env.example`, `compose.yaml` | `tests/structure/test_environment.py`: `test_compose_env_example_and_the_listing_agree`, `test_each_check_finds_its_problem`, `test_a_local_env_with_a_problem_is_refused` |
| The external database's password is the Docker secret `db_password`, built into the connection from parts; neither it nor the user reaches the log or an answer, and an error of the database names only its kind | `src/app/platform/external_db/connection.py`, `src/app/platform/external_db/backup.py` | `tests/unit/platform/test_external_db.py`: `test_the_url_is_built_from_the_parts_with_the_secret`; `tests/integration/test_external_db_backup.py`: `test_neither_password_nor_user_reaches_the_log_or_the_output`, `test_a_value_the_database_refuses_names_only_its_kind` | <!-- aquarium:block external-db --> |
| The Docker secret `web_secret_key` must have at least 32 characters | `src/app/entrypoints/web/protection.py` (`secret_key`) | `tests/unit/web/test_web_protection.py`: `test_a_secret_key_from_the_docker_secret_wins` |

## Tool outputs

Unexpected format, encoding garbage.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Output is decoded as UTF-8 with invalid bytes replaced | `src/app/platform/tools.py` (`ToolRunner.run`) | `tests/unit/platform/test_tools.py`: `test_invalid_bytes_in_the_output_are_replaced` |
| An adapter translates the output into a domain value and treats anything it does not recognise as the error `tool_output_invalid` | `src/app/modules/example/adapters/sha256sum.py` (`parse_digest`) | `tests/unit/modules/example/test_checksum.py`: `test_unexpected_output_is_an_adapter_error` | <!-- aquarium:block example -->
| Tools are called by their absolute path, never through `PATH`, without a shell, and see no secrets: they run with an environment of their own (SEC-02) | `src/app/platform/tools.py` | `tests/unit/platform/test_tools.py`: `test_a_tool_must_be_an_executable_file_at_an_absolute_path`, `test_a_tool_sees_no_secret_from_the_environment` |

## Web requests

XSS, CSRF, host header attacks (DNS rebinding), brute force. The protections are in
`src/app/entrypoints/web/protection.py` and Django's middleware.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every page and every address of the API needs the sign-in, except those in `PUBLIC`: `/health` and `llms.txt`, the sign-in and its API, the icons, the service worker and the manifest, and the first setup with its API (restore, preview and uploads of a backup), which only works while there is no account and only with the one-time code from the container log (wrong codes count in the sign-in throttle); settings, backups, jobs, the recent events, the accounts and the API reference are for administrators only | `src/app/entrypoints/web/middleware.py` (`AccessMiddleware`, `PUBLIC`), `src/app/modules/accounts/adapters/models.py` (`Account`) | `tests/integration/test_django_program.py`: `test_every_page_needs_the_login`; `tests/integration/test_api_program.py`: `test_administrator_commands_are_refused_to_other_accounts` |
| Only `localhost`, IP addresses and the names in `web.allowed_hosts` are answered (DNS rebinding needs a name); `/health` answers any host | `src/app/entrypoints/web/protection.py` (`host_allowed`) | `tests/unit/web/test_web_protection.py`: `test_only_localhost_addresses_and_listed_names_are_answered` |
| A request with an unknown host name is refused in the middleware, before any view runs, with the security headers of every answer (`request_rejected`) | `src/app/entrypoints/web/middleware.py` (`GuardMiddleware`) | `tests/integration/test_django_program.py`: `test_unknown_host_names_are_refused` |
| XSS: the templates escape every value (Django's autoescaping); no template or component marks data as safe or inserts HTML; htmx runs without `eval` and script tags and only against the program itself | `src/app/entrypoints/web/templates/pages/base.html` (`htmx-config`) | `tests/unit/web/test_no_raw_html.py`: `test_nothing_marks_data_as_safe_html` |
| The content security policy allows only the program's own files, no inline scripts, no frames; no inline styles but two fixed ones by their hash and, on the app's page, style elements with the nonce of that answer (CodeMirror's base theme) | `src/app/entrypoints/web/protection.py` (`CONTENT_SECURITY_POLICY`), `src/app/entrypoints/web/settings.py` (`SECURE_CSP`), `src/app/entrypoints/web/vue_app_views.py` (`page`) | `tests/browser/test_interface.py`: `test_every_page_loads_without_a_console_error_or_csp_violation`, `test_htmx_runs_under_the_csp`, `test_the_app_page_allows_a_style_element_only_with_the_nonce_of_its_answer`; `tests/integration/test_django_program.py`: `test_the_app_page_names_a_nonce_of_its_own_for_codemirrors_style_element` |
| The Vue app's page is the built `index.html` without data; the app reads every value as JSON from the API and renders text only through interpolation | `src/app/entrypoints/web/vue_app_views.py`, `frontend/src/api/http.ts` | `tests/integration/test_django_program.py`: `test_every_address_of_the_app_answers_with_its_page_behind_the_login`; `tests/unit/web/test_no_raw_html.py`: `test_nothing_marks_data_as_safe_html` |
| The service worker keeps only the app's own files: the built files and the app's page; never an answer of the API, the sign-in or an error page, so signing out leaves nothing behind; a new version only on the user's reload | `frontend/build/installable-app.ts`, `frontend/src/installable-app/service-worker.ts` | `tests/browser/test_installable_app.py`: `test_the_service_worker_holds_the_app_and_never_the_api_or_the_sign_in`; `tests/integration/test_public_files_program.py`: `test_the_service_worker_is_the_built_one_or_one_that_removes_itself` | <!-- aquarium:block installable-app -->
| The workbench and its demo data (Faker) are only in a development build, never in the image's bundle | `frontend/vite.config.ts` | `tests/integration/test_vue_bundles.py`: `test_the_images_build_has_no_workbench_and_no_development_package` |
| The sign-in, setup and signed-out pages are Vue islands of their own bundle without the app's code: their start values come as JSON that no browser runs, they load no htmx, and their forms call the API's sign-in endpoints, where Django checks CSRF, the throttle, the second factor and the password rules | `src/app/entrypoints/web/islands.py`, `src/app/entrypoints/web/sign_in.py`, `frontend/src/islands/main.ts` | `tests/integration/test_django_program.py`: `test_the_sign_in_pages_are_vue_islands_without_htmx`; `tests/structure/test_repository.py`: `test_there_are_exactly_three_islands`; `tests/browser/test_interface.py`: `test_the_islands_look_like_the_app_in_both_schemes_and_on_a_phone` |
| Signing out tells the browser to forget the program's pages (`Clear-Site-Data: "cache"`); a `401` of the API names why the session ended, from a fixed list | `src/app/entrypoints/web/sign_in.py` (`logout`), `src/app/entrypoints/web/middleware.py` (`signed_out_reason`) | `tests/integration/test_django_program.py`: `test_signing_in_opens_the_pages_and_signing_out_closes_them`, `test_the_api_tells_why_a_browser_is_signed_out` |
| Sessions are read from the cache the container's processes share, never from a copy of one process: signing out counts at once in every worker, and a session ended in the database, also by a command in a container of its own, raises the counter `sessions`, so that no cached copy outlives it; nothing cached is pickled (SEC-04) | `src/app/platform/sessions.py`, `src/app/platform/shared_cache.py`, `src/app/platform/versions.py` | `tests/integration/test_django_program.py`: `test_sessions_ended_in_another_container_sign_the_browser_out`; `tests/integration/test_web_workers.py`: `test_signing_out_in_one_worker_counts_at_once_in_every_worker` |
| The error and maintenance pages read neither the database nor the session, so that they show when the core database fails | `src/app/entrypoints/web/middleware.py` (`page_from_memory`) | `tests/integration/test_django_program.py`: `test_the_error_and_maintenance_pages_show_in_full_without_a_database` |
| CSRF in Django: `CsrfViewMiddleware`; behind a reverse proxy with HTTPS the names of `web.allowed_hosts` are trusted origins | `src/app/entrypoints/web/settings.py` (`MIDDLEWARE`, `CSRF_TRUSTED_ORIGINS`) | `tests/integration/test_django_program.py`: `test_a_state_changing_request_without_the_token_is_refused`, `test_the_login_works_behind_a_reverse_proxy_with_https` |
| After the sign-in the browser goes back only to an address of the program itself (`next`), never to another host | `src/app/entrypoints/web/sign_in.py` (`next_page`) | `tests/integration/test_django_program.py`: `test_the_login_leads_back_to_the_page_that_asked_for_it` |
| One-time codes are compared in constant time as bytes; other characters are refused, never an error | `src/app/entrypoints/web/protection.py` (`code_matches`) | `tests/unit/web/test_web_protection.py`: `test_code_and_token_comparisons_refuse_other_characters_without_an_error` |
| Brute force: every failed login, setup or password form doubles the wait for that client address, up to 60 seconds; an attempt being checked makes parallel ones wait; nobody is locked out | `src/app/entrypoints/web/protection.py` (`LoginThrottle`) | `tests/unit/web/test_web_protection.py`: `test_every_failure_doubles_the_wait_up_to_the_longest`, `test_a_parallel_attempt_waits_while_one_is_checked` |
| The throttle guards the sign-in, the setup and the confirmation with the own password; the waits are kept in the core database, the same for every worker and across restarts | `src/app/entrypoints/web/sign_in.py`, `src/app/entrypoints/web/accounts.py` (`confirm_password`), `src/app/entrypoints/web/throttle_store.py` (`DatabaseThrottleStore`) | `tests/integration/test_django_program.py`: `test_a_wrong_password_is_refused_and_the_next_attempt_waits`, `test_an_account_command_needs_a_fresh_confirmation`; `tests/integration/test_web_workers.py`: `test_a_failed_sign_in_slows_down_the_next_on_every_worker` |
| The first account needs the one-time code from the container log (`web.password_setup: code`), under the same throttle | `src/app/entrypoints/web/sign_in.py` (`setup`) | `tests/integration/test_django_program.py`: `test_the_first_account_needs_the_code_from_the_log` |
| Django's debug mode is off, so no error page shows code or settings; Django's own log lines about refused requests stay out of the log | `src/app/entrypoints/web/settings.py` (`DEBUG`), `config/backend/logging.yaml` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` |
| Every answer carries the security headers (content security policy, no sniffing, no framing, referrer policy), also on a refused host and the maintenance page | `src/app/entrypoints/web/settings.py` (`MIDDLEWARE`) | `tests/integration/test_django_program.py`: `test_every_page_carries_the_security_headers` |
| The secret key comes from the Docker secret `web_secret_key`, otherwise it is generated once on `/config` (mode 0640); backups hold it only with `web.backup_key`, otherwise a restore keeps the current one | `src/app/entrypoints/web/protection.py` (`secret_key`), `src/app/modules/backup/adapters/local_data.py` (`kept_out`) | `tests/unit/web/test_web_protection.py`: `test_the_secret_key_is_generated_once_and_kept`; `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_file_kept_out_is_not_backed_up_and_a_restore_keeps_the_current_one` |
| The session cookie is HTTP only and same-site; sessions live in the core database and end 24 hours after they last changed | `src/app/entrypoints/web/settings.py` | `tests/integration/test_django_program.py`: `test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off` |
| Django's hashers, scrypt first, with its password rules; every changed password is logged | `src/app/platform/django_setup.py` (`PASSWORD_HASHERS`), `src/app/modules/accounts/application/use_cases/manage_accounts.py` | `tests/integration/test_django_program.py`: `test_an_administrator_without_superuser_manages_the_accounts` |
| Refused requests and failed logins anyone can cause never push an error out of the status page: the event table counts errors apart | `src/app/platform/event_table.py` (`latest`) | `tests/unit/platform/test_event_table.py`: `test_a_flood_of_warnings_never_pushes_an_error_out` |

## HTTP API and accounts

Calls of other accounts' or administrators' commands, changes without a fresh password, lost updates, floods of
expensive calls, secrets in logs and backups, a second factor that can be replayed.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every address below `/api/` needs the login and answers JSON, also its errors; an error of the program names only its error ID | `src/app/entrypoints/web/api_answers.py` (`error_json`), `src/app/entrypoints/web/middleware.py` | `tests/integration/test_api_program.py`: `test_every_address_below_api_answers_json_and_needs_the_login`, `test_an_unknown_object_is_404_and_an_error_of_the_program_names_its_id` |
| Commands of the level `admin` are for administrators only (403); the use cases check whose jobs, schedules and passwords an account may change | `src/app/entrypoints/web/api.py` (`command`), `src/app/modules/accounts/application/use_cases/manage_accounts.py`, `src/app/modules/schedules/application/use_cases/manage_schedules.py` | `tests/integration/test_api_program.py`: `test_administrator_commands_are_refused_to_other_accounts`; `tests/unit/modules/jobs/test_job_use_cases.py`: `test_an_account_stops_only_its_own_jobs_an_administrator_every_job`; `tests/unit/modules/schedules/test_schedules.py`: `test_an_account_changes_its_own_schedules_an_administrator_every_one` |
| Changing calls need Django's CSRF token; long commands are always `POST`, so that no `GET` makes a job | `src/app/entrypoints/web/api_calls.py` (`methods`) | `tests/integration/test_api_program.py`: `test_a_changing_call_without_the_csrf_token_is_refused`; `tests/unit/web/test_api_calls.py`: `test_reading_is_get_del_is_delete_and_every_other_change_post` |
| Account commands (accounts, passwords, second factor) need the account's own password again, valid for five minutes; deleting needs `dry_run` or `confirm` | `src/app/entrypoints/web/site.py` (`call`), `src/app/entrypoints/web/accounts.py` (`confirm_password`) | `tests/integration/test_api_program.py`: `test_deleting_needs_a_dry_run_or_confirm_and_a_fresh_password`; `tests/integration/test_django_program.py`: `test_an_account_command_needs_a_fresh_confirmation` |
| Secrets are taken only in the body of a `POST`, never answered, and masked in the audit log | `src/app/entrypoints/web/api_calls.py`, `src/app/platform/audit.py` | `tests/integration/test_api_program.py`: `test_a_secret_goes_only_in_the_body_and_never_back`; `tests/unit/entrypoints/test_perform.py`: `test_secret_arguments_are_masked_and_the_way_is_kept` |
| Settings and schedules change only with the version they were read at (`If-Match`, 412) | `src/app/entrypoints/web/api_calls.py` (`version_of`) | `tests/integration/test_api_program.py`: `test_a_setting_changes_only_with_the_version_it_was_read_at`, `test_a_schedule_changes_only_with_the_version_and_asks_before_it_deletes` |
| Expensive commands are limited per account and minute (429 with `Retry-After`), across all workers | `src/app/platform/call_limit.py` (`CallLimit`) | `tests/integration/test_api_program.py`: `test_an_expensive_command_is_throttled_per_account` |
| A schedule runs its command only while its owner may still run it | `src/app/modules/schedules/application/use_cases/manage_schedules.py` | `tests/unit/modules/schedules/test_schedules.py`: `test_the_clock_refuses_what_the_owner_or_the_catalog_no_longer_allow` |
| Two-factor codes count one step early or late and never twice; recovery codes are kept as SHA-256 and work once; the secret is encrypted (AES-GCM) with a key from the secret key | `src/app/modules/accounts/adapters/django_two_factor.py` (`DjangoTwoFactorStore`) | `tests/unit/modules/accounts/test_two_factor.py`: `test_a_code_counts_one_step_early_or_late_and_never_twice`, `test_the_sign_in_takes_a_code_once_and_each_recovery_code_once`; `tests/integration/test_two_factor_program.py`: `test_a_secret_from_another_key_counts_as_off` | <!-- aquarium:block two-factor -->
| The second factor is a step of the sign-in page; the right password does not reset the count of wrong codes; with `web.two_factor_admins` an administrator sets it up there before any session exists | `src/app/entrypoints/web/sign_in.py` (`_second_step`), `src/app/entrypoints/web/protection.py` (`LoginThrottle.passed`) | `tests/integration/test_two_factor_program.py`: `test_an_account_with_a_second_factor_signs_in_with_its_code`, `test_an_administrator_sets_it_up_at_the_sign_in_when_it_is_required` | <!-- aquarium:block two-factor -->
| Uploads and downloads go through one module only: a purpose names who may use it, the largest size and the endings; an upload belongs to its account (others get `404`), needs the CSRF token and room for all of it on `/config`; a piece is appended whole or not at all, at the offset the server has; the setup page uploads only backups, with the one-time code, while no account exists | `src/app/entrypoints/web/transfer.py`, `src/app/modules/transfer/` | `tests/integration/test_transfer_program.py`: `test_the_protocol_is_checked`, `test_the_setup_uploads_a_backup_and_restores_it`; `tests/unit/modules/transfer/test_transfer_use_cases.py`: `test_another_account_never_sees_an_upload`, `test_a_piece_at_the_wrong_offset_keeps_nothing`; `tests/structure/test_repository.py`: `test_files_come_in_and_go_out_only_through_transfer` |
| A piece of an upload may be larger than other request bodies (`transfer.chunk_mb`), and only a piece | `src/app/entrypoints/web/limits.py` (`BodyLimit`) | `tests/unit/web/test_limits.py`: `test_only_a_piece_of_an_upload_may_be_larger` |
| Downloads are streams of at most a mebibyte at a time, never a whole file in memory | `src/app/entrypoints/web/transfer.py` (`download`) | `tests/e2e/serve`: large files go up in pieces and down as a stream, memory stays flat |
| `/metrics` is for administrators only | `src/app/entrypoints/web/metrics.py` | `tests/integration/test_web_workers.py`: `test_metrics_are_for_administrators_only` |

## Exhaustion and failure

Floods of reports, memory that runs short, an update that fails: the program keeps running with less and says so
(docs/operations.md, Emergency modes).

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Memory: after a minute short of it, the emergency mode steps down one stage at a time, at most every ten minutes: jobs one at a time, one web worker less (never below 2), no new jobs | `src/app/platform/capacity.py` (`EmergencyMode`), `src/app/entrypoints/web/supervisor.py` | `tests/unit/platform/test_capacity.py`: `test_short_memory_steps_down_one_stage_at_a_time_and_never_below_two_workers`; `tests/unit/modules/jobs/test_executor.py`: `test_the_emergency_mode_holds_new_jobs_back` |
| A failed update: the databases are put back, and `serve` answers every request with 503 and a page that loads nothing, `/health` too, until the previous image is back | `src/app/entrypoints/web/update_failed.py` (`application`) | `tests/unit/web/test_update_failed.py`: `test_every_page_answers_503_and_loads_nothing`, `test_health_answers_503_with_the_reason`; `tests/unit/entrypoints/test_cli.py`: `test_a_failed_update_keeps_serve_running_in_its_emergency_mode`; `tests/integration/test_backup_program.py`: `test_a_failed_update_leaves_the_data_as_it_was` |
| Error reports of browsers have a fixed form, lose query and fragment of every address, and at most 60 a minute reach the log of a process | `src/app/entrypoints/web/browser_errors.py` (`parse_errors`, `without_queries`, `LogBudget`) | `tests/unit/web/test_browser_errors.py`: `test_a_report_of_another_form_is_refused`, `test_addresses_lose_their_query_and_fragment_and_nothing_else`, `test_the_budget_logs_so_many_a_minute_and_says_the_first_drop` |
| The web vitals of browsers are counted only with the known names and ratings and values in range; any other report is refused with 400, so no browser adds a series to the metrics | `src/app/entrypoints/web/api.py` (`vitals`, `_vitals`) | `tests/integration/test_api_program.py`: `test_the_browsers_web_vitals_are_counted_for_the_metrics` |

## Supply chain

Manipulated binaries or packages.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Every file the build installs is pinned with its checksum: the Python packages in `uv.lock`, the npm packages in `package-lock.json`, Python and the tools with version, SHA-256 and size in `targets.toml` | `uv.lock`, `frontend/package-lock.json`, `config/build/targets.toml` | the `fetch` stage, below |
| The base image and uv are pinned by digest | `Dockerfile` (`BASE_IMAGE`, `UV_IMAGE`), `config/build/targets.toml` (`[base_image]`, `[uv]`) | `tests/structure/test_forced_duplicates.py`: `test_dockerfile_base_image_is_the_pinned_one`, `test_dockerfile_uv_image_is_the_pinned_one` |
| A new version waits 5 days before a build may take it; uv knows only PyPI and builds nothing from source, npm knows only its registry and runs no install scripts; a security update skips the wait only for its one package, with its reason in the records | `pyproject.toml` (`[tool.uv]`), `frontend/.npmrc` | `tests/structure/test_repository.py`: `test_new_versions_wait_five_days_and_come_from_one_index` |
| The `fetch` stage checks the Python archive with `sha256sum` before running anything from it, then every tool and archived file of the architecture, downloaded only over https; a mismatch stops the build and names every file | `Dockerfile` (stage `fetch`), `scripts/fetch_toolchain.py` (`check`) | `tests/unit/scripts/test_fetch_toolchain.py`: `test_a_damaged_local_file_stops_the_build_with_every_problem_named`, `test_a_file_from_its_source_with_a_wrong_checksum_is_rejected`, `test_only_https_sources_are_allowed` |
| uv installs `uv.lock` unchanged (`--frozen`), each file checked against its SHA-256 | `Dockerfile` (stage `fetch`), `uv.lock` | the build itself |
| `npm ci` installs `package-lock.json` unchanged, each package checked against its integrity value; Node.js and `node_modules` stay out of the image | `scripts/vue.py` (`install`), `Dockerfile` (stages `fetch`, `frontend`) | `tests/integration/test_vue_script.py`: `test_the_packages_are_installed_once_per_lock_file`; `tests/e2e/run` |
| Debian packages come only from the fixed snapshot, checked against Debian's signed index; an unreachable snapshot or a package apt cannot install stops the build, with no fallback | `Dockerfile` (stage `fetch`), `scripts/fetch_toolchain.py` (`apt_download`) | `tests/structure/test_repository.py`: `test_the_debian_snapshot_is_the_only_source_and_stops_the_build_when_it_fails`; `tests/unit/scripts/test_fetch_toolchain.py`: `test_a_package_apt_cannot_install_stops_the_build` |
| Only `fetch` may reach the network; every later step runs with `--network=none` | `Dockerfile` | the build itself |
| Known vulnerabilities: pip-audit and npm audit in the full gate | `scripts/gates` | the gate itself |

## Own errors

Half-written files, migrations that go wrong, a process killed in between.

| Countermeasure | Where | Proven by |
| --- | --- | --- |
| Files are written to a temporary file in the same folder, synced and renamed (the folder synced too); a failed write keeps the old content: on `/config` by its one writer, on `/data` and the external folders by the file arm | `src/app/platform/config_files.py` (`ConfigFiles.writing`), `src/app/platform/file_arm/area.py` (boltons' `AtomicSaver`) | `tests/unit/platform/test_config_files.py`: `test_a_failed_write_leaves_the_old_file_and_no_temporary_one`; `tests/unit/platform/test_file_arm.py`: `test_a_failed_write_leaves_the_old_content_and_no_part_file` |
| SQL only with parameters; temporary files only through `tempfile` (SEC-04) | `src/app/platform/database.py`, `src/app/platform/files.py` | ruff's `S` rules in the gate |
| A backup before every migration of a database with data, one per start; a failed migration is rolled back completely | `src/app/platform/django_setup.py` (`migrate`), `src/app/bootstrap.py` (`_once`) | `tests/integration/test_django_program.py`: `test_pending_migrations_of_a_database_with_data_run_after_a_backup`; `tests/integration/test_backup_program.py`: `test_a_failed_update_leaves_the_data_as_it_was` |
| Stored settings change in one transaction with their version; a change that names an older version is refused, and every process reads them again when the version moved | `src/app/modules/system/adapters/django_settings.py`, `src/app/platform/live_settings.py` | `tests/contract/test_settings_repository_contract.py`: `test_a_change_with_an_old_version_is_refused`; `tests/unit/platform/test_live_settings.py`: `test_a_change_in_another_process_applies_at_the_next_look` |
| Django's database: a backup first, its migrations one process at a time; Django rolls back only the failing migration | `src/app/entrypoints/web/startup.py` (`prepare`) | `tests/integration/test_django_program.py`: `test_pending_migrations_of_a_database_with_data_run_after_a_backup`, `test_a_fresh_database_is_migrated_without_a_backup` |
| A restore makes a safety backup first and switches with a journal, so an interruption rolls back; a maintenance flag left by a killed restore does not count | `src/app/modules/backup/adapters/local_data.py` (`replace`, `recover`), `src/app/modules/backup/adapters/program_state.py` (`MaintenanceFlag`) | `tests/unit/modules/backup/test_backup_use_cases.py`: `test_a_restore_brings_back_the_state_and_keeps_a_safety_backup`, `test_a_flag_left_by_a_killed_restore_does_not_block_the_web` |
| A restore refuses a Django database with migrations this version does not know and migrates an older one at once | `src/app/entrypoints/web/restore.py` | `tests/unit/web/test_restore.py`: `test_a_database_from_a_newer_version_is_refused`; `tests/integration/test_api_program.py`: `test_a_backup_is_made_verified_and_restored_after_the_confirmation` |

## Further measures

| Rule | Measure | Where |
| --- | --- | --- |
| SEC-05 | Secrets only from Docker secrets (`/run/secrets/<name>` or `<NAME>_FILE`); a plain variable is a logged fallback; secret values are masked in the log and never logged with the arguments | `src/app/platform/secrets.py`, `src/app/platform/log.py` (`SecretFilter`), `compose.yaml` |
| SEC-06 | `.secrets/` ignored by Git and Docker, hidden from the dev container | `.gitignore`, `.dockerignore`, `compose.dev.yaml` |
| SEC-10 | Non-root user, any user ID in group 0, read-only root file system, all capabilities dropped, `no-new-privileges`, port published on `127.0.0.1` | `Dockerfile` (`USER`), `compose.yaml`; checked by `tests/e2e/run` |
| SEC-12 | ruff and gitleaks on every commit | `.pre-commit-config.yaml` |

## Known limits

- A restore does not check the free space on `/config` beforehand. An archive larger than the free space stops with
  `restore_failed`; the half-restored folder is removed and the data stays as it was.
- Behind a reverse proxy or Docker's port forwarding, every browser has the same client address, and the login
  throttle slows them down together (it never locks anyone out). Someone who changes addresses, for example with
  IPv6, is slowed down per address only. The program does not yet read the client address from proxy headers, does
  not mark the session cookie `Secure` for HTTPS and does not support a URL subpath (SEC-07, planned for milestone 7).
