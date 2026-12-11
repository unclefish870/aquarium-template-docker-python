"""Entry points are thin (ARC-13): they take the input, call a use case through the catalog, show
the result and translate errors. The program's work lives in the modules.

A program function reaches the web only through the catalog: `urls.py` makes one address per
command, so a function never needs a route or a view of its own. The checks are functions that
return what they find, so that the counterproofs below show each of them failing.
"""

import ast
import dataclasses
import enum
import importlib
import re
import tomllib
from collections.abc import Iterable, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTRY_POINTS = ROOT / "src" / "app" / "entrypoints"
URLS = ENTRY_POINTS / "web" / "urls.py"

# The routes of the template, by name and view. Every program function comes through the catalog
# (the last route of urls.py); a new route is refused, whatever it would serve.
ROUTES = {
    ("health", "views.health"),
    ("metrics", "views.metrics"),
    ("llms", "views.llms"),
    ("icon", "public_files.icon"),
    ("icon_alert", "public_files.icon_alert"),
    ("app_manifest", "public_files.app_manifest"),  # aquarium:block installable-app
    ("app_icon", "public_files.app_icon"),  # aquarium:block installable-app
    ("index", "views.index"),
    ("login", "islands.login"),
    ("setup", "islands.setup"),
    ("logged_out", "islands.logged_out"),
    ("logout", "sign_in.logout"),
    ("service_worker", "vue_app_views.service_worker"),
    ("vue_app", "vue_app_views.page"),
    ("vue_app_view", "vue_app_views.page"),
    ("api_openapi", "api.document"),
    ("api_confirmation", "api.confirmation"),
    ("api_events", "api.events"),
    ("api_texts", "api.texts"),
    ("api_session", "api.session"),
    ("api_settings_definition", "api.settings_definition"),
    ("api_job", "api.job_status"),
    ("api_job_output", "api.job_output"),
    ("api_activity", "api.activity"),
    ("api_vitals", "api.vitals"),
    ("api_errors", "api.browser_errors"),
    ("api_about", "api.about"),
    ("api_workbench", "api.workbench"),
    ("api_sign_in", "sign_in.password"),
    ("api_sign_in_code", "sign_in.code"),  # aquarium:block two-factor
    ("api_sign_in_enroll", "sign_in.enroll"),  # aquarium:block two-factor
    ("api_setup", "sign_in.setup"),
    ("api_setup_code", "sign_in.setup_code"),
    ("api_setup_check", "sign_in.setup_check"),
    ("api_setup_restore", "sign_in.setup_restore"),
    ("api_setup_preview", "sign_in.setup_preview"),
    ("api_setup_restored", "sign_in.setup_restored"),
    ("api_uploads", "transfer.uploads"),
    ("api_upload", "transfer.upload"),
    ("api_setup_uploads", "transfer.setup_uploads"),
    ("api_setup_upload", "transfer.setup_upload"),
    ("api_download", "transfer.download"),
    # aquarium:begin block external-access
    # django-oauth-toolkit's token, its revocation and the metadata, in its own namespace (UI-18);
    # the consent page and the registration of an MCP client, which belong to the sign-in (MCP-05)
    ("?", "(_TOOLKIT, 'oauth2_provider', 'oauth2_provider')"),
    ("authorize", "consent.Consent.as_view()"),
    ("token", "toolkit.TokenView.as_view()"),
    ("revoke-token", "toolkit.RevokeTokenView.as_view()"),
    ("dcr-register", "clients.Registration.as_view()"),
    ("dcr-register-management", "clients.Management.as_view()"),
    ("oauth-server-metadata", "clients.ServerMetadata.as_view()"),
    ("oauth-resource-metadata", "toolkit.OAuthProtectedResourceMetadataView.as_view()"),
    ("oauth-resource-metadata-mcp", "toolkit.OAuthProtectedResourceMetadataView.as_view()"),
    # aquarium:end block external-access
}
CATALOG_ROUTE = ("f'api_{command.key}'", "api.command")
_ROUTE_HINT = "a program function is a use case and a catalog command, never a route (ARC-13)"

# The entry points that call parts of a module other than the catalog's use cases, with the
# module they may call. Everything else imports only what a use case returns: dataclasses, enums,
# errors, protocols and constants.
CALLERS = {
    "jobs.py": "app.modules.jobs",  # the job process runs the queue (DAT-10)
    "schedules.py": "app.modules.jobs",  # the clock queues the schedules' runs (DAT-16)
    "web/site.py": "app.modules.transfer",  # uploads and downloads in pieces (tus)
    "web/transfer.py": "app.modules.transfer",
}
# The one function per call path that takes a use case by its key; each path ends in `perform`
# (LOG-14): `call_command` calls it, the command line and the job process hand it the call.
ACTION_CALLERS = {
    "application.py": "call_command",
    "cli/run.py": "_call",
    "jobs.py": "_call",
    "mcp/calls.py": "_deliverer",  # aquarium:block external-access
}


def _route_findings(source: str) -> list[str]:
    """The routes of `source` that are neither the template's nor the catalog's."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and ast.unparse(node.func) in {"path", "re_path"}):
            continue
        names = [ast.unparse(k.value) for k in node.keywords if k.arg == "name"]
        view = ast.unparse(node.args[1]) if len(node.args) > 1 else "?"
        route = (names[0].strip("'\"") if names else "?", view)
        if route not in ROUTES and (names[0] if names else "?", view) != CATALOG_ROUTE:
            found.append(f"{route[0]} → {view}: {_ROUTE_HINT}")
    return found


def _route_files(paths: Iterable[Path]) -> list[str]:
    """The files besides urls.py that define routes or include other URL configurations."""
    found = []
    for path in paths:
        made = {
            alias.name
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.ImportFrom) and node.module == "django.urls"
            for alias in node.names
        } & {"path", "re_path", "include"}
        if made and path != URLS:
            found.append(f"{path.name}: {sorted(made)}: {_ROUTE_HINT}")
    return found


def test_program_functions_reach_the_web_only_through_the_catalog() -> None:
    assert _route_findings(URLS.read_text(encoding="utf-8")) == []
    assert _route_files(sorted((ROOT / "src").rglob("*.py"))) == []


def test_the_route_check_finds_a_new_route_and_a_second_url_file(tmp_path: Path) -> None:
    source = URLS.read_text(encoding="utf-8")
    added = source.replace(
        "urlpatterns: list[URLPattern | URLResolver] = [",
        'urlpatterns: list[URLPattern | URLResolver] = [\n    path("x", views.parse, name="x"),',
    )
    assert _route_findings(added) == [f"x → views.parse: {_ROUTE_HINT}"]
    reused = source.replace("views.health, name=", "views.parse, name=")
    assert _route_findings(reused)  # a template route's name for another view
    other = tmp_path / "pages.py"
    other.write_text("from django.urls import path\n", encoding="utf-8")
    assert _route_files([other])


def _is_value(found: object) -> bool:
    """What an entry point may take from a module: a returned type, an error or a constant.

    Nothing of the adapters, and no class with a `__call__` of its own: a use case written as a
    dataclass stays a use case.
    """
    origin = found.__module__ if isinstance(found, type) else type(found).__module__
    if ".adapters." in f"{origin}.":
        return False
    if isinstance(found, type):
        if any("__call__" in vars(kind) for kind in found.__mro__[:-1]):
            return False
        return (
            dataclasses.is_dataclass(found)
            or issubclass(found, enum.Enum | BaseException)
            or getattr(found, "_is_protocol", False)
        )
    return not callable(found)


def _module_findings(relative: str, source: str) -> list[str]:
    """The callable parts of modules that the entry point `relative` imports without leave."""
    tree = ast.parse(source)
    imported: dict[str, object] = {}
    plain = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name.startswith("app.modules")
    ]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("app.modules"):
            if node.module == CALLERS.get(relative):
                continue
            module = importlib.import_module(node.module or "")
            imported |= {
                f"{node.module}.{alias.name}": getattr(module, alias.name, None)
                or importlib.import_module(f"{node.module}.{alias.name}")
                for alias in node.names
            }
    modules = {
        name.rsplit(".", 1)[1]: (name, found)
        for name, found in imported.items()
        if isinstance(found, type(ast))
    }
    used = dict(
        reached
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        for reached in _through(node, modules)
    )
    return sorted(
        [f"{relative}: import {name}: take from the module with `from`" for name in plain]
        + [
            f"{relative}: {name}"
            for name, found in (imported | used).items()
            if not isinstance(found, type(ast)) and not _is_value(found)
        ]
    )


def _through(
    node: ast.Attribute, modules: Mapping[str, tuple[str, object]]
) -> list[tuple[str, object]]:
    """What a chain such as `accounts.adapters.store.Store` reaches from an imported module."""
    chain: list[str] = []
    base: ast.expr = node
    while isinstance(base, ast.Attribute):
        chain.insert(0, base.attr)
        base = base.value
    if not isinstance(base, ast.Name) or base.id not in modules:
        return []
    name, found = modules[base.id]
    for attr in chain:
        if not isinstance(found, type(ast)):
            return []
        name = f"{name}.{attr}"
        found = getattr(found, attr, None) or importlib.import_module(name)
    return [(name, found)]


def test_entry_points_take_only_results_from_the_modules() -> None:
    """The catalog's use cases are the way in; CALLERS lists the exceptions."""
    found = [
        finding
        for path in sorted(ENTRY_POINTS.rglob("*.py"))
        for finding in _module_findings(
            path.relative_to(ENTRY_POINTS).as_posix(), path.read_text(encoding="utf-8")
        )
    ]
    assert found == []


def test_the_module_check_finds_a_use_case_and_a_function() -> None:
    use_case = "from app.modules.accounts import CreateAccount, AccountReport\n"
    assert _module_findings("web/pages.py", use_case) == [
        "web/pages.py: app.modules.accounts.CreateAccount"
    ]
    function = "from app.modules.transfer import parse_metadata\n"
    assert _module_findings("web/pages.py", function)
    assert _module_findings("web/transfer.py", function) == []
    module = "from app.modules import accounts\naccounts.CreateAccount\n"
    assert _module_findings("web/pages.py", module)


def test_the_module_check_finds_the_ways_around_it() -> None:
    plain = "import app.modules.accounts.application.use_cases.manage_accounts as m\n"
    assert _module_findings("web/pages.py", plain)
    chain = "from app.modules import accounts\n"
    chain += "accounts.adapters.django_accounts.DjangoAccountStore\n"
    assert _module_findings("web/pages.py", chain) == [
        "web/pages.py: app.modules.accounts.adapters.django_accounts.DjangoAccountStore"
    ]
    running = "from app.modules.accounts.application.use_cases import manage_accounts\n"
    assert _module_findings("web/pages.py", running + "manage_accounts.CreateAccount\n")
    result = "from app.modules import accounts\naccounts.AccountReport\n"
    assert _module_findings("web/pages.py", result) == []
    # a result that a use case's file defines stays a value
    sent = "from app.modules.transfer.application.use_cases.downloads import OpenedDownload\n"
    assert _module_findings("web/pages.py", sent) == []


@dataclasses.dataclass
class _DataclassUseCase:
    store: object

    def __call__(self) -> None: ...


@dataclasses.dataclass
class _Report:
    count: int


def test_a_use_case_written_as_a_dataclass_is_no_value() -> None:
    assert not _is_value(_DataclassUseCase)
    assert not _is_value(_DataclassUseCase(None))
    assert _is_value(_Report)
    assert _is_value(_Report(1))


def _action_findings(relative: str, source: str) -> list[str]:
    """`app.actions` outside the call paths: the use case would miss the audit log.

    Every use of the attribute counts, also one kept in a variable first; the function of a call
    path may use it once.
    """
    allowed = ACTION_CALLERS.get(relative)
    found: list[int] = []
    used: dict[str, int] = {}

    def visit(node: ast.AST, function: str | None) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if isinstance(node, ast.Attribute) and node.attr == "actions":
            if function is not None and function == allowed and not used.get(function):
                used[function] = node.lineno
            else:
                found.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), None)
    return [f"{relative}:{line}: call it through call_command (LOG-14)" for line in found]


def test_use_cases_are_called_only_through_perform() -> None:
    found = [
        finding
        for path in sorted(ENTRY_POINTS.rglob("*.py"))
        for finding in _action_findings(
            path.relative_to(ENTRY_POINTS).as_posix(), path.read_text(encoding="utf-8")
        )
    ]
    assert found == []


def test_the_action_check_finds_a_call_without_perform() -> None:
    source = 'def _call(app):\n    action = app.actions["dir_backup"]\n'
    assert _action_findings("cli/run.py", source) == []
    assert _action_findings("web/serve.py", source)
    # a second use in the call path's function, in another function or at module level
    assert _action_findings("cli/run.py", source + '    app.actions["del_x"]()\n')
    assert _action_findings("cli/run.py", source + 'def other(app):\n    app.actions["x"]()\n')
    assert _action_findings("cli/run.py", source + 'app.actions["x"]()\n')
    # kept in a variable first, and mentioned only in a comment
    assert _action_findings("jobs.py", 'acts = app.actions\nacts["x"]()\n')
    assert _action_findings("jobs.py", '# perform(app)\napp.actions["x"]()\n')


# What bootstrap.py hands the web interface besides the catalog: the sign-in and the process
# infrastructure, which ARC-13 names as exceptions. A program function never comes in this way.
WEB_PARTS = {
    "registry",
    "maintenance",
    "clock",
    "events",
    "upkeep",
    "call_limit",
    "metrics",
    "queue_figures",
    "housekeeping",
    "live",
    "record_activity",
    "activity",
    "preferences",
    "second_factor",
    "record_events",
    # The events the steward spooled, which `serve` stores (LOG-09).
    "store_events",
    "transfer",
    "connections",
    # What `serve`, the watcher and the scribe measured, for `/metrics`, as `queue_figures`.
    "server",
    "accounts_exist",
    "tidy_exports",
    # The sign-in's role of an account (UI-04), for the requester of every request, and the custom
    # roles the settings of scope `role` may name.
    "role",
    "custom_roles",
    # aquarium:begin block external-access
    # The accesses from outside, for the bearer door of every API call, and what a custom role
    # grants, for the requester of such a call (UI-18); the consent page of an MCP client, which is
    # the sign-in of a client in a user's name (UI-03, MCP-05).
    "accesses",
    "role_rights",
    "connect",
    # aquarium:end block external-access
    # aquarium:begin block external-connections
    # The worker's round of the webhooks (UI-20), every few seconds like the minute's parts.
    "deliver_webhooks",
    # aquarium:end block external-connections
}
_PARTS_HINT = "use case plus catalog command, never a part handed to the web (ARC-13)"


def _parts_findings(fields: Iterable[str]) -> list[str]:
    """The fields of `WebParts` beyond the template's."""
    return [f"WebParts.{name}: {_PARTS_HINT}" for name in fields if name not in WEB_PARTS]


def test_the_web_gets_only_the_template_s_parts_besides_the_catalog() -> None:
    from app.entrypoints.web.site import WebParts  # noqa: PLC0415 - Django set up by now

    fields = [field.name for field in dataclasses.fields(WebParts)]
    assert _parts_findings(fields) == []
    assert _parts_findings([*fields, "rename_files"]) == [f"WebParts.rename_files: {_PARTS_HINT}"]


def _forbidden() -> set[str]:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return set(pyproject["tool"]["app"]["entry_points"]["forbidden_imports"])


def _import_findings(relative: str, source: str, forbidden: set[str]) -> list[str]:
    """Imports of parsing and calculating libraries: that work belongs to the domain."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module or "")
    hits = {name for name in names if name.split(".")[0] in forbidden}
    return [
        f"{relative}: {name}: parse and calculate in the domain (ARC-13)" for name in sorted(hits)
    ]


def test_entry_points_neither_parse_nor_calculate() -> None:
    forbidden = _forbidden()
    found = [
        finding
        for path in sorted(ENTRY_POINTS.rglob("*.py"))
        for finding in _import_findings(
            path.relative_to(ENTRY_POINTS).as_posix(), path.read_text(encoding="utf-8"), forbidden
        )
    ]
    assert found == []


def test_the_import_check_finds_each_way_to_import() -> None:
    forbidden = _forbidden()
    assert {"csv", "decimal", "fractions", "statistics", "sqlalchemy"} <= forbidden
    for source in ("import csv\n", "from decimal import Decimal\n", "import sqlalchemy.orm\n"):
        assert _import_findings("web/pages.py", source, forbidden)
    assert _import_findings("web/pages.py", "import re\nimport json\n", forbidden) == []


# The interfaces a Granian of the program names: WSGI for Django, ASGI for MCP over the network
# (MCP-05). Granian's own default, RSGI, serves neither; a command line always says which.
GRANIAN_INTERFACES = frozenset({"wsgi", "asgi"})


def granian_without_interface(sources: Iterable[tuple[str, str]]) -> list[str]:
    """The command lines that start Granian without `--interface wsgi` or `--interface asgi`."""
    found: list[str] = []
    for name, text in sources:
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.List):
                continue
            values = [e.value for e in node.elts if isinstance(e, ast.Constant)]
            if "granian" not in values:
                continue
            at = values.index("--interface") if "--interface" in values else -1
            named = values[at + 1] if 0 <= at < len(values) - 1 else None
            if named not in GRANIAN_INTERFACES:
                found.append(f"{name}:{node.lineno}")
    return found


def test_every_granian_names_its_interface() -> None:
    sources = [
        (str(path.relative_to(ROOT)), path.read_text(encoding="utf-8"))
        for folder in (ROOT / "src", ROOT / "scripts")
        for path in folder.rglob("*.py")
    ]
    assert granian_without_interface(sources) == []
    commands = "".join(text for _, text in sources if '"granian"' in text)
    assert '"--interface", "wsgi"' in commands
    assert '"--interface", "asgi"' in commands  # aquarium:block external-access


def test_the_granian_check_finds_a_missing_and_an_unknown_interface() -> None:
    sources = [
        ("bare.py", 'c = [sys.executable, "-m", "granian", "--port", "1", "app:web"]'),
        ("rsgi.py", 'c = ["python", "-m", "granian", "--interface", "rsgi", "app:web"]'),
        ("last.py", 'c = ["granian", "--interface"]'),
        ("named.py", 'c = ["python", "-m", "granian", "--interface", "asgi", "app:mcp"]'),
    ]
    assert granian_without_interface(sources) == ["bare.py:1", "rsgi.py:1", "last.py:1"]


_ROUTER = ROOT / "frontend" / "src" / "app" / "router.ts"
_PROJECT_ROUTES = ROOT / "frontend" / "src" / "project" / "routes.ts"
_BROWSING = ROOT / "tests" / "support" / "browsing.py"
_PROJECT_PAGES = ROOT / "tests" / "support" / "project_pages.py"
_APP = "/app"


def _views_without_browser_checks(router: str, browsing: str) -> list[str]:
    """The addresses of the Vue app's views without a parameter that `APP_PATHS` does not name.

    The browser tests check only the pages in `APP_PATHS` for the CSP, console errors, labels,
    names and axe (UI-14), so every view the router opens by a fixed address must be there.
    """
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", router, flags=re.DOTALL)
    paths = re.findall(r"""\bpath:\s*["'`](/[^"'`]*)["'`]""", code)
    views = {_APP + path if path != "/" else _APP + "/" for path in paths if ":" not in path}
    return sorted(views - _checked_pages(browsing))


def _checked_pages(browsing: str) -> set[str]:
    """The addresses below `/app` that `APP_PATHS` and `PROJECT_PAGES` name, however written."""
    checked: set[str] = set()
    for node in ast.walk(ast.parse(browsing)):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        names = {target.id for target in targets if isinstance(target, ast.Name)}
        if names & {"APP_PATHS", "PROJECT_PAGES"}:
            checked |= {
                leaf.value
                for leaf in ast.walk(value)
                if isinstance(leaf, ast.Constant)
                and isinstance(leaf.value, str)
                and leaf.value.startswith(_APP)
            }
    return checked


def test_every_view_of_the_app_is_checked_in_the_browser() -> None:
    """UI-14: the frame's views and the project's (project/routes.ts, project_pages.py)."""
    router = "\n".join(path.read_text(encoding="utf-8") for path in (_ROUTER, _PROJECT_ROUTES))
    browsing = "\n".join(path.read_text(encoding="utf-8") for path in (_BROWSING, _PROJECT_PAGES))
    assert _views_without_browser_checks(router, browsing) == []


def test_the_view_check_finds_a_view_the_browser_tests_miss() -> None:
    router = 'path: "/",\n  path: "/invoices",\n  path: "/invoices/:invoice",\n'
    browsing = 'APP_PATHS = (\n    "/app/",\n)\n'
    assert _views_without_browser_checks(router, browsing) == ["/app/invoices"]
    browsing += 'PROJECT_PAGES: tuple[str, ...] = ("/app/invoices",)\n'
    assert _views_without_browser_checks(router, browsing) == []


def test_the_view_check_reads_routes_and_pages_however_they_are_written() -> None:
    router = (
        "{ path: '/rates', component: Rates },\n"
        '  // path: "/drafts",\n'
        '  /* path: "/old", */ {path:`/reports`}\n'
    )
    browsing = 'APP_PATHS = ("/app/rates",  # the rates\n    "/app/reports")\n'
    assert _views_without_browser_checks(router, browsing) == []
    browsing = 'PROJECT_PAGES = ("/app/rates",)  # (a comment)\nAPP_PATHS = ()\n'
    assert _views_without_browser_checks(router, browsing) == ["/app/reports"]
