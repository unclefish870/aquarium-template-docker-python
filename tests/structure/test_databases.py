"""The border between the two databases (DAT-03): which app lies where, and nothing crosses it.

`core.sqlite` holds the frame every program has; `program.sqlite` the data of the program's own
modules, every app whose `AppConfig` derives from `ProgramApp`. The core's apps are a fixed list:
an agent never adds one, it makes a program app.
"""

import ast
import tempfile
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from blocks import ROOT

# The apps of the core database: the platform, the modules of the frame, the web, Django's own.
CORE_LABELS = frozenset(
    {
        "platform",
        "accounts",
        "two_factor",  # aquarium:block two-factor
        "accesses",  # aquarium:block external-access
        "oauth2_provider",  # aquarium:block external-access
        "connections",  # aquarium:block external-connections
        "jobs",
        "schedules",
        "system",
        "protection",
        "web",
        "auth",
        "contenttypes",
        "sessions",
        "staticfiles",
    }
)
# Apps of neither: the read-only reference database, and the answers of requests in the program
# database (DAT-11), a program app of the platform.
OTHER_LABELS = frozenset({"reference", "answers"})
MODULES = ROOT / "src" / "app" / "modules"


def _installed() -> Iterable[Any]:  # Any (QUA-02): Django's AppConfig
    """The program's Django apps, as it installs them, Django set up on a migrated copy."""
    from databases import schema_copy  # noqa: PLC0415 - only these tests

    schema_copy(Path(tempfile.mkdtemp()) / "core.sqlite")
    from django.apps import apps  # noqa: PLC0415 - set up above

    return apps.get_app_configs()


def _misplaced(configs: Iterable[Any]) -> list[str]:
    """The apps on the wrong side: a core app not in the list, a listed one made a program app,
    or a program app outside `app.modules`."""
    from app.platform.apps import ProgramApp  # noqa: PLC0415 - Django is set up

    found = []
    for config in configs:
        program = isinstance(config, ProgramApp)
        listed = config.label in CORE_LABELS
        outside = program and not config.name.startswith("app.modules.")
        if config.label not in OTHER_LABELS and (program == listed or outside):
            found.append(config.label)
    return found


def test_every_app_is_a_core_app_of_the_list_or_a_program_app() -> None:
    configs = list(_installed())
    assert _misplaced(configs) == []
    assert {config.label for config in configs} >= CORE_LABELS | OTHER_LABELS


def test_the_check_finds_a_new_core_app_and_a_listed_program_app() -> None:
    """The counter-check: a plain `AppConfig` outside the list (`fakes.later`), a list entry
    that derives from `ProgramApp`, and a program app outside the modules are found; a program
    app of a module (`fakes.later_program`, checked by its kind) is not."""
    from app.platform.apps import ProgramApp  # noqa: PLC0415 - Django is set up

    _installed()
    from django.apps import apps  # noqa: PLC0415 - set up above
    from django.conf import settings  # noqa: PLC0415

    class Notes(ProgramApp):
        pass

    def program_app(label: str, name: str) -> Notes:
        config = Notes.__new__(Notes)
        config.label, config.name = label, name
        return config

    apps.set_installed_apps([*settings.INSTALLED_APPS, "fakes.later", "fakes.later_program"])
    try:
        later = [apps.get_app_config("later"), apps.get_app_config("later_program")]
        assert _misplaced(later) == ["later", "later_program"]  # the latter: not in app.modules
        assert _misplaced([program_app("notes", "app.modules.notes.adapters")]) == []
        listed = program_app("jobs", "app.modules.jobs.adapters")
        assert _misplaced([listed, program_app("x", "app.platform.x")]) == ["jobs", "x"]
    finally:
        apps.unset_installed_apps()


def _crossing(models: Iterable[Any]) -> list[str]:  # Any (QUA-02): Django's models
    """The relations from a model to one in another database."""
    from app.platform.routers import database_of  # noqa: PLC0415 - Django is set up

    found = []
    for model in models:
        own = database_of(model._meta.app_label)
        for field in model._meta.get_fields(include_hidden=True):
            related = getattr(field, "related_model", None)
            if not field.is_relation or related is None or isinstance(related, str):
                continue
            if database_of(related._meta.app_label) != own:
                found.append(f"{model._meta.label}.{field.name} → {related._meta.label}")
    return found


def test_no_relation_crosses_the_two_databases() -> None:
    """DAT-03: an account in a program table is its name, never a `ForeignKey`."""
    _installed()
    from django.apps import apps  # noqa: PLC0415 - set up above

    assert _crossing(apps.get_models(include_auto_created=True)) == []


def test_the_relation_check_finds_a_crossing_relation() -> None:
    """The counter-check: a program model with a `ForeignKey` to an account is found."""
    _installed()
    from django.apps import apps  # noqa: PLC0415 - set up above
    from django.conf import settings  # noqa: PLC0415

    account = apps.get_model("accounts", "Account")
    owner = SimpleNamespace(is_relation=True, related_model=account, name="owner")
    meta = SimpleNamespace(
        app_label="later_program", label="later_program.Note", get_fields=lambda **_: [owner]
    )
    apps.set_installed_apps([*settings.INSTALLED_APPS, "fakes.later_program"])
    try:
        assert _crossing([SimpleNamespace(_meta=meta)]) == [
            "later_program.Note.owner → accounts.Account"
        ]
    finally:
        apps.unset_installed_apps()


def _program_modules() -> list[Path]:
    """The folders of the modules with a program app."""
    from app.platform.apps import ProgramApp  # noqa: PLC0415 - Django is set up

    folders = set()
    for config in _installed():
        if isinstance(config, ProgramApp):
            folders.add(MODULES / config.name.removeprefix("app.modules.").split(".")[0])
    return sorted(folders)


def test_a_program_module_writes_in_the_program_databases_transaction() -> None:
    """DAT-03: Django's `atomic()` opens its transaction on the core database; a program
    module's writes would run outside it. It names the program database: `retrying(PROGRAM)`,
    `retried(work, PROGRAM)`."""
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for folder in _program_modules()
        for path in sorted(folder.rglob("*.py"))
        for line in _unnamed_transactions(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_transaction_check_finds_each_unnamed_form() -> None:
    source = (
        "from django.db import transaction\n"
        "with transaction.atomic(using=PROGRAM):\n"
        "    pass\n"
        "for attempt in retrying():\n"
        "    pass\n"
        "retried(work)\n"
        "for attempt in retrying(PROGRAM):\n"
        "    pass\n"
        "retried(work, PROGRAM)\n"
        "retried(work, using=PROGRAM)\n"
    )
    assert _unnamed_transactions(source) == [2, 4, 6]


def _unnamed_transactions(source: str) -> list[int]:
    """The lines of a transaction on the core database: `retrying()` and `retried(work)` without
    a database, and any `atomic` (only platform/orm.py opens one, test_transactions.py)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr == "atomic":
            found.append(node.lineno)
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        named = any(k.arg == "using" for k in node.keywords)
        if node.func.id == "retrying" and not (node.args or named):
            found.append(node.lineno)
        if node.func.id == "retried" and not (len(node.args) > 1 or named):
            found.append(node.lineno)
    return sorted(found)
