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

# Any (QUA-02): Django's database configurations.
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
        "connections",
        "jobs",
        "schedules",
        "system",
        "transfer",
        "protection",
        "vault",  # aquarium:block user-secrets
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
    from django.conf import settings  # noqa: PLC0415 - set up above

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
    from django.conf import settings  # noqa: PLC0415 - set up above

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


ACCOUNT_COLUMNS = frozenset({"owner", "account", "user", "username"})


def _modules_with_account_columns() -> set[str]:
    """Program and external-DB modules whose models hold an account-name column (DAT-03)."""
    from app.platform.apps import ProgramApp  # noqa: PLC0415 - Django is set up

    found: set[str] = set()
    for config in _installed():
        if not isinstance(config, ProgramApp):
            continue
        module = config.name.removeprefix("app.modules.").split(".")[0]
        for model in config.get_models():
            columns = {field.name for field in model._meta.get_fields()}
            if columns & ACCOUNT_COLUMNS:
                found.add(module)
    for path in sorted(MODULES.glob("*/adapters/sql_*.py")):
        module = path.relative_to(MODULES).parts[0]
        if _sql_model_account_columns(path.read_text(encoding="utf-8")):
            found.add(module)
    return found


def _assigned_names(item: ast.stmt) -> list[str]:
    """Assigned attribute names on a class body statement."""
    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
        return [item.target.id]
    if isinstance(item, ast.Assign):
        return [target.id for target in item.targets if isinstance(target, ast.Name)]
    return []


def _sql_model_account_columns(source: str) -> set[str]:
    """Column names matching `ACCOUNT_COLUMNS` in SQLAlchemy model classes deriving from `Base`."""
    classes = (
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "Base" for base in node.bases)
    )
    names = {name for cls in classes for item in cls.body for name in _assigned_names(item)}
    return names & ACCOUNT_COLUMNS


def _registered_cleanup_modules(wiring_source: str) -> set[str]:
    """Module names that register an `AccountCleanup` in `bootstrap.py` or `wiring.py`."""
    tree = ast.parse(wiring_source)
    origin: dict[str, str] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("app.modules.")
        ):
            module = node.module.removeprefix("app.modules.").split(".")[0]
            for alias in node.names:
                origin[alias.asname or alias.name] = module
    registered: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "append"
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "account_cleanups"
            and node.args
            and isinstance(node.args[0], ast.Call)
            and isinstance(node.args[0].func, ast.Name)
        ):
            found = origin.get(node.args[0].func.id)
            if found:
                registered.add(found)
    return registered


def test_modules_with_account_columns_register_an_account_cleanup() -> None:
    """DAT-03: every module storing account names in program.sqlite or external DB registers a
    cleanup with `DeleteAccount`, in `bootstrap.py` or the project's `wiring.py`."""
    registered = set[str]().union(
        *(
            _registered_cleanup_modules((ROOT / "src" / "app" / name).read_text(encoding="utf-8"))
            for name in ("bootstrap.py", "wiring.py")
        )
    )
    missing = sorted(_modules_with_account_columns() - registered)
    assert missing == [], f"modules storing account names without account_cleanups: {missing}"


def test_the_account_cleanup_check_finds_an_unregistered_module() -> None:
    """The counter-check: a module with an account column not registered in the wiring is found."""
    sql_source = "class NoteRow(Base):\n    owner: Mapped[str | None] = mapped_column()\n"
    assert _sql_model_account_columns(sql_source) == {"owner"}
    wiring = (
        "from app.modules.notes import ForgetAccountNotes\n"
        "parts.account_cleanups.append(ForgetAccountNotes(notes))\n"
    )
    assert _registered_cleanup_modules(wiring) == {"notes"}
    assert {"notes", "other"} - _registered_cleanup_modules(wiring) == {"other"}
