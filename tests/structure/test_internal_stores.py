"""Everything the program keeps for itself has a bound and a clean-up that runs, tested (DAT-17).

A program that runs for years must not grow: every table of the models and every other store of
its own data is either of a fixed size by design (`FIXED`) or has a bound, a setting or a constant
or a test that shows the bound by its design, and a clean-up that the worker process calls and
that a test covers (`STORES`). A new table that is in neither list fails here, so that nobody adds
one without deciding how it stays small; an entry whose table, setting, constant or clean-up is
gone fails too.
"""

import importlib
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from app.platform import config
from blocks import ROOT

SRC = ROOT / "src"
TESTS = ROOT / "tests"
# Tables that are not in a `models.py` of the program: Django's and django-oauth-toolkit's.
OUTSIDE_MODELS = {
    "django_session",
    "oauth2_provider_accesstoken",  # aquarium:block external-access
    "oauth2_provider_refreshtoken",  # aquarium:block external-access
    "oauth2_provider_grant",  # aquarium:block external-access
    "oauth2_provider_idtoken",  # aquarium:block external-access
}


@dataclass(frozen=True, slots=True)
class Store:
    """One kind of data the program keeps for itself, with what keeps it small.

    Attributes:
        name: What it is.
        tables: The tables it is, if it is a table.
        bounds: What limits it: `setting:<key>`, `constant:<module>:<name>` or
            `design:<test file>::<test>` for a size the design bounds, shown by that test.
        cleaners: What removes the rest, `<module>:<Class.method>` or `<module>:<function>`.
        called_in: The file in `src/app` that calls the clean-up.
        tested_by: The test file that calls it, where the tests name neither its class nor a
            fake of it.
    """

    name: str
    tables: tuple[str, ...]
    bounds: tuple[str, ...]
    cleaners: tuple[str, ...]
    called_in: str
    tested_by: str = ""


BOOTSTRAP = "bootstrap.py"
STORES = (
    Store(
        "events of every process",
        ("event",),
        ("setting:log.events_keep_days", "setting:log.events_keep_max"),
        ("app.platform.event_table:EventTable.prune", "app.platform.event_table:EventTable.cap"),
        BOOTSTRAP,
    ),
    Store(
        "audit log",
        ("audit",),
        ("setting:log.audit_keep_days", "setting:log.audit_keep_max"),
        ("app.platform.audit:AuditLog.prune", "app.platform.audit:AuditLog.cap"),
        BOOTSTRAP,
    ),
    Store(
        "audit entries of changes of the program database on their way into the audit log",
        ("program_audit",),
        ("constant:app.platform.audit:AGAIN_SECONDS", "constant:app.platform.audit:MOVE_MOST"),
        ("app.platform.audit:AuditLog.move_staged",),
        BOOTSTRAP,
    ),
    Store(
        "answers of requests by their ID",
        ("request_answer", "program_answer"),
        ("constant:app.platform.request_ids:KEEP",),
        ("app.platform.request_ids:forget",),
        BOOTSTRAP,
    ),
    Store(
        "jobs with their attempts, items and the copies of `undo job`",
        ("job", "job_attempt", "job_item", "undo_change"),
        ("setting:jobs.keep_days", "setting:jobs.keep_max"),
        (
            "app.modules.jobs.adapters.django_jobs:DjangoJobStore.prune",
            "app.modules.jobs.adapters.django_jobs:DjangoJobStore.cap",
        ),
        BOOTSTRAP,
    ),
    Store(
        "output of jobs",
        ("job_output",),
        ("setting:jobs.output_keep_days", "constant:app.modules.jobs.domain.job:OUTPUT_KEPT_LINES"),
        ("app.modules.jobs.adapters.django_output:DjangoJobOutput.prune",),
        BOOTSTRAP,
    ),
    Store(
        "sessions",
        ("django_session",),
        ("constant:app.entrypoints.web.settings:SESSION_AGE_SECONDS",),
        ("app.entrypoints.web.interface:DjangoInterface.forget_sessions",),
        BOOTSTRAP,
    ),
    Store(
        "failed sign-ins per address",
        ("web_signinthrottle",),
        ("constant:app.entrypoints.web.protection:LoginThrottle._FORGET_AFTER",),
        ("app.entrypoints.web.throttle_store:DatabaseThrottleStore.forget",),
        "entrypoints/web/protection.py",
    ),
    Store(
        "the measured minutes of the last day",
        ("activity",),
        ("constant:app.modules.system.domain.activity:DAY",),
        ("app.modules.system.adapters.django_activity:DjangoActivity.record",),
        "bootstrap.py",
    ),
    Store(
        "API call counts per minute",
        ("api_call",),
        ("constant:app.platform.call_limit:_KEEP_SECONDS",),
        ("app.platform.call_limit:CallLimit.save",),
        "platform/call_limit.py",
    ),
    Store(
        "counters of `/metrics`",
        ("metric",),
        (
            "design:tests/integration/test_django_program.py::"
            "test_a_made_up_method_counts_as_other_in_the_metrics",
            "design:tests/integration/test_django_program.py::"
            "test_unknown_addresses_count_as_one_series_in_the_metrics",
        ),
        ("app.platform.meter:Meter.take",),
        "platform/metrics.py",
    ),
    # aquarium:begin block external-connections
    Store(
        "deliveries of webhooks",
        ("webhook_delivery",),
        ("setting:connections.deliveries_keep_days",),
        ("app.modules.connections.adapters.django_connections:DjangoWebhookStore.forget",),
        "modules/connections/application/use_cases/manage_webhooks.py",
    ),
    # aquarium:end block external-connections
    # aquarium:begin block example
    Store(
        "requests of the example module that waited for a decision",
        ("pending_approval",),
        ("constant:app.modules.example.domain.pending_approval:ENDED_KEEP",),
        ("app.modules.example.adapters.django_approvals:DjangoApprovalStore.forget_ended",),
        BOOTSTRAP,
    ),
    # aquarium:end block example
    # aquarium:begin block external-access
    Store(
        "ended OAuth tokens, codes and the clients nobody used",
        (
            "oauth2_provider_accesstoken",
            "oauth2_provider_refreshtoken",
            "oauth2_provider_grant",
            "oauth2_provider_idtoken",
        ),
        ("constant:app.modules.accounts.adapters.django_accesses:ROTATED_KEPT",),
        (
            "app.modules.accounts.adapters.django_accesses:DjangoAccessStore.forget_tokens",
            "app.modules.accounts.adapters.django_accesses:DjangoAccessStore.forget_clients",
        ),
        BOOTSTRAP,
        "tests/integration/test_mcp_consent.py",
    ),
    # aquarium:end block external-access
    Store(
        "the file cache in /config/cache",
        (),
        ("setting:cache.files_max_mb",),
        ("app.platform.file_cache:FileCache.prune",),
        BOOTSTRAP,
    ),
    Store(
        "temporary files a killed process left in /config",
        (),
        ("constant:app.platform.housekeeping:LEFTOVER_SECONDS",),
        ("app.platform.housekeeping:remove_leftovers",),
        BOOTSTRAP,
    ),
    Store(
        "part files of interrupted writes on /data",
        (),
        ("constant:app.platform.gateways.file_gateway.area:PART_SECONDS",),
        ("app.platform.gateways.file_gateway:StaleParts.__call__",),
        BOOTSTRAP,
    ),
    Store(
        "unfinished uploads",
        (),
        ("setting:transfer.unfinished_hours",),
        ("app.modules.transfer.application.use_cases.uploads:TidyUploads.__call__",),
        BOOTSTRAP,
    ),
    Store(
        "exports and downloads waiting to be fetched",
        (),
        ("constant:app.modules.transfer.domain.exports:KEEP_MINUTES",),
        ("app.modules.transfer.application.use_cases.exports:TidyExports.__call__",),
        BOOTSTRAP,
    ),
    Store(
        "backups on /data and the ones waiting on /config",
        (),
        ("setting:backup.keep",),
        ("app.modules.backup.application.use_cases.create_backup:DeliverBackups.__call__",),
        BOOTSTRAP,
    ),
    Store(
        "event spool files in memory",
        (),
        ("constant:app.platform.event_table:SPOOL_MOST_BYTES",),
        ("app.platform.event_table:take_spool",),
        "processes.py",
    ),
)

# Tables of a size the user or the program's own files decide, never a flood of its own.
FIXED = {
    "schedule": "one row per schedule a user entered, until `del schedule`",
    "command": "one row per command the program ever had",
    "command_argument": "with its command",
    "text": "one row per text and language of the shipped files",
    "shipped": "one row per kind of shipped information",
    "setting": "one row per setting a user changed from its default",
    "version": "one counter per kind of what the processes keep in memory",
    "web_account": "one row per user",
    "web_retired_account": "one row per deleted user name, never pruned so the name stays retired",
    "web_account_cleanup": "one row per cleanup still due for a deleted account, gone once it ran",
    # aquarium:begin block two-factor
    "web_twofactor": "one row per user",
    # aquarium:end block two-factor
    # aquarium:begin block external-access
    "access": "one row per access from outside, until the user deletes it",
    # aquarium:end block external-access
    # aquarium:begin block external-connections
    "connection": "one row per service or named instance the program calls, until `del connection`",
    "webhook": "one row per webhook, until `del webhook`",
    # aquarium:end block external-connections
    # aquarium:begin block example
    "exclude_pattern": "one row per exclusion a user entered",
    "file_fingerprint": "one row per file an administrator uploaded; the file is never replaced",
    # aquarium:end block example
    "media_type": "shipped reference data, replaced with each update",
}

# What a process or the browser keeps in memory beside the caches (DAT-18), each bounded by its
# design and so without a clean-up: the file, the text there that bounds it, and how. Every
# `functools.cache` of the program is one of them.
IN_MEMORY = (
    ("src/app/platform/system.py", "@functools.cache\ndef read_banner(", "one value, the banner"),
    (
        "src/app/platform/django_setup.py",
        "@functools.cache\ndef migration_files(",
        "one value per folder of migrations, and the program reads its own",
    ),
    (
        "src/app/platform/live_settings.py",
        "class LiveSettings:",
        "one set of effective settings per process, replaced when their version moves",
    ),
    (
        "src/app/platform/versions.py",
        "class _Request(threading.local):",
        "the counters of the kinds once per thread, read anew for each request",
    ),
    (
        "frontend/src/api/http.ts",
        "const REMEMBERED = 50;",
        "the browser's last 50 answers with their ETag, the oldest dropped first",
    ),
    (
        "frontend/src/app/main.ts",
        ".use(PiniaColada)",
        "the answers of Pinia Colada: one that no view uses goes after its gcTime of 5 minutes",
    ),
    # aquarium:begin block installable-app
    (
        "frontend/build/installable-app.ts",
        "expiration: { maxEntries: 20 }",
        "the service worker's copies of the app's page, at most 20, beside the files of one build",
    ),
    # aquarium:end block installable-app
)


def _modeled() -> set[str]:
    texts = [path.read_text(encoding="utf-8") for path in SRC.rglob("models.py")]
    return {m.group(1) for text in texts for m in re.finditer(r'db_table = "(\w+)"', text)}


def _setting_keys() -> set[str]:
    """The settings users change and those of app_config.yaml, by their dotted keys."""
    shipped = yaml.safe_load((ROOT / "config" / "backend" / "app_config.yaml").read_text())
    keys = {
        f"{group}.{key}"
        for group, values in shipped.items()
        if isinstance(values, dict)
        for key in values
    }
    return keys | set(config.setting_keys())


def _resolved(path: str) -> object:
    """`module:Name.attribute` as the object it names."""
    module, _, name = path.partition(":")
    found: object = importlib.import_module(module)
    for part in name.split("."):
        found = vars(found)[part] if isinstance(found, type) else getattr(found, part)
    return found


def _test_source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _tests_text() -> dict[Path, str]:
    return {path: path.read_text(encoding="utf-8") for path in TESTS.rglob("test_*.py")}


def test_every_table_is_bounded_or_of_a_fixed_size() -> None:
    """A new table must say how it stays small before its tests pass."""
    covered = {table for store in STORES for table in store.tables}
    assert not covered & FIXED.keys(), "a table is both bounded and fixed"
    assert _modeled() - OUTSIDE_MODELS <= covered | FIXED.keys(), (
        "tables without a bound or a fixed size: "
        f"{sorted(_modeled() - OUTSIDE_MODELS - covered - FIXED.keys())}"
    )
    gone = (covered | FIXED.keys()) - _modeled() - OUTSIDE_MODELS
    assert not gone, f"entries of tables that do not exist: {sorted(gone)}"


@pytest.mark.parametrize("store", STORES, ids=lambda store: store.name)
def test_every_bound_exists(store: Store) -> None:
    keys = _setting_keys()
    for bound in store.bounds:
        kind, _, what = bound.partition(":")
        if kind == "setting":
            assert what in keys, f"{what} is not a setting"
        elif kind == "constant":
            assert _resolved(what) is not None, bound
        else:
            assert kind == "design", bound
            file, _, name = what.partition("::")
            assert f"def {name}(" in _test_source(file), f"{name} is not in {file}"


@pytest.mark.parametrize("store", STORES, ids=lambda store: store.name)
def test_every_clean_up_exists_runs_and_is_tested(store: Store) -> None:
    caller = (SRC / "app" / store.called_in).read_text(encoding="utf-8")
    tests = _tests_text()
    for cleaner in store.cleaners:
        assert callable(_resolved(cleaner)), cleaner
        owner, _, name = cleaner.partition(":")[2].rpartition(".")
        # `__call__` is run by calling the object: look for the class instead of the method.
        called = owner if name == "__call__" else name
        assert re.search(rf"(?<!def )\b{re.escape(called)}\b", caller), (
            f"{store.called_in} never calls {cleaner}"
        )
        wanted = owner or name
        if store.tested_by:
            assert re.search(rf"\.{re.escape(name)}\(", _test_source(store.tested_by)), cleaner
            continue
        assert any(
            re.search(rf"\b{re.escape(wanted)}\b", text)
            and (name == "__call__" or re.search(rf"\b{re.escape(name)}\(", text))
            for text in tests.values()
        ), f"no test covers {cleaner}"


@pytest.mark.parametrize(("file", "bound", "how"), IN_MEMORY, ids=[e[0] for e in IN_MEMORY])
def test_what_stays_in_memory_has_the_bound_the_list_names(file: str, bound: str, how: str) -> None:
    assert bound in (ROOT / file).read_text(encoding="utf-8"), f"{file}: {bound!r} ({how}) is gone"


def test_every_value_a_function_keeps_is_in_the_list() -> None:
    """A new `functools.cache` must say how it stays small before its tests pass (DAT-17)."""
    memo = re.compile(
        r"^@(?:functools\.)?(?:cache|lru_cache)\b[^\n]*\n(?:@[^\n]*\n)*def (\w+)\(", re.M
    )
    listed = {(file, bound) for file, bound, _ in IN_MEMORY}
    missing = [
        f"{path.relative_to(ROOT)}:{name}"
        for path in sorted((SRC / "app").rglob("*.py"))
        for name in memo.findall(path.read_text(encoding="utf-8"))
        if not any(
            file == path.relative_to(ROOT).as_posix() and f"def {name}(" in bound
            for file, bound in listed
        )
    ]
    assert not missing, f"kept values without an entry in IN_MEMORY: {missing}"


def test_the_browser_keeps_an_unused_answer_only_for_pinia_coladas_gc_time() -> None:
    """No query sets its own `gcTime`, which could keep an answer no view uses for ever."""
    sources = [
        path
        for path in sorted((ROOT / "frontend" / "src").rglob("*"))
        if path.suffix in {".ts", ".vue"} and "gcTime" in path.read_text(encoding="utf-8")
    ]
    assert not sources, f"gcTime set in {sources}"
