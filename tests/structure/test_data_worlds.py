"""One data world, one tool, and nothing goes past it (ARC-14).

Each world of data has its tool, and its packages are imported only in the place of that tool:

| World | Tool | Place |
| --- | --- | --- |
| files on `/data` and the external paths | fsspec, boltons, pathvalidate | file gateway (DAT-01) |
| an external relational database | SQLAlchemy, Alembic, the drivers | its gateway (DAT-13) |
| the program's documents | the variant's store | `platform/documents.py` (DAT-07) |
| services outside the program | httpx2 | `platform/outgoing.py` (UI-20) |
| notifications | Apprise | `platform/notify.py` (UI-16) |

Every storage target is an area of the file gateway: only the gateway implements the port
`FileArea` and makes areas; the modules get them through their ports. Every external database is a
backend of the relational database gateway: only the gateway makes an engine, and only the wiring
makes the gateway. An external program has no way of its own to data (SEC-02): its wrapper opens,
writes, connects and imports nothing of a data world, holds no path of data, and gets the files a
tool reads and writes only from its caller, who has them from a port of the file gateway. That
gateway alone makes a `LocalFile`, and a wrapper takes a file as nothing else, so that the path of a
file in a remote area never reaches a tool: the type checker refuses it (`ToolFiles`, DAT-01).
"""

import ast
import re
from pathlib import PurePosixPath

from blocks import ROOT, sources

SOURCE = ROOT / "src"

# The tool of each world: its packages, by the name they are imported with.
TOOLS = {
    "fsspec": "the file gateway",
    "boltons": "the file gateway",
    "pathvalidate": "the file gateway",
    "sqlalchemy": "the relational database gateway",
    "alembic": "the relational database gateway",
    # aquarium:begin block external-db
    "psycopg": "the relational database gateway",  # aquarium:part database-servers
    "pymysql": "the relational database gateway",  # aquarium:part database-servers
    # aquarium:end block external-db
    "tinydb": "the documents",  # aquarium:variant reef
    "tinydb_smartcache": "the documents",  # aquarium:variant reef
    "httpx2": "the one way out",
    "requests": "the requests bridge of the one way out",
    "httpx": "the httpx bridge of the one way out",
    "apprise": "the notifications",
    "asyncssh": "the SFTP adapter of the file gateway",
    "sshfs": "the SFTP adapter of the file gateway",
    "webdav4": "the WebDAV adapter of the file gateway",
}
_FILES = frozenset({"fsspec", "boltons", "pathvalidate"})
_DATABASES = frozenset(
    {
        "sqlalchemy",
        "alembic",
        # aquarium:begin block external-db
        "psycopg",  # aquarium:part database-servers
        "pymysql",  # aquarium:part database-servers
        # aquarium:end block external-db
    }
)
# Where each tool may be imported: a folder ends with `/`, a pattern holds `*`.
PLACES: dict[str, frozenset[str]] = {
    "src/app/platform/gateways/file_gateway/": _FILES,
    # aquarium:begin variant reef
    "variants/reef/src/app/platform/documents.py": frozenset({"tinydb", "tinydb_smartcache"}),
    # aquarium:end variant reef
    "src/app/platform/notify.py": frozenset({"apprise"}),
    # Inside the program, never a way out: the steward hands requests to its own web workers over
    # their Unix sockets (checked below).
    "src/app/entrypoints/web/steward.py": frozenset({"httpx2"}),
    "src/app/platform/outgoing.py": frozenset({"httpx2"}),
    "src/app/platform/outgoing_requests.py": frozenset({"requests"}),
    "src/app/platform/outgoing_httpx.py": frozenset({"httpx"}),
    # A remote area: each protocol's library in its own adapter of the file gateway (STK-06).
    "src/app/platform/gateways/file_gateway/sftp.py": frozenset({"asyncssh", "sshfs"}),
    "src/app/platform/gateways/file_gateway/webdav.py": frozenset({"webdav4"}),
    # aquarium:begin block external-db
    "src/app/platform/gateways/relational_gateway/": _DATABASES,
    # aquarium:end block external-db
    # A module's tables and queries in the external database, through the gateway's session.
    "src/app/modules/*/adapters/sql_*.py": frozenset({"sqlalchemy"}),
}
FILE_GATEWAY = "src/app/platform/gateways/file_gateway/"
RELATIONAL_GATEWAY = "src/app/platform/gateways/relational_gateway/"
# Where the program is wired: Aquarium Core, and the project's modules (a foreign database, DAT-13).
WIRING = ("src/app/bootstrap.py", "src/app/wiring.py")
STEWARD = "src/app/entrypoints/web/steward.py"


def _modules() -> dict[str, ast.Module]:
    return {
        path.relative_to(ROOT).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sources()
    }


def _imports(tree: ast.AST) -> set[str]:
    """Every absolute import, with each name imported from a module."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names |= {node.module} | {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def _in(relative: str, place: str) -> bool:
    if place.endswith("/"):
        return relative.startswith(place)
    return PurePosixPath(relative).full_match(place) if "*" in place else relative == place


def tool_findings(relative: str, names: set[str]) -> list[str]:
    """The packages a file imports that belong to a tool whose place it is not."""
    allowed: set[str] = set()
    for place, packages in PLACES.items():
        if _in(relative, place):
            allowed |= packages
    tops = {name.split(".")[0] for name in names}
    return [
        f"{relative}: {package} belongs to {TOOLS[package]}"
        for package in sorted(tops & TOOLS.keys() - allowed)
    ]


def test_each_world_s_tool_is_imported_only_in_its_place() -> None:
    found = [
        finding
        for relative, tree in _modules().items()
        for finding in tool_findings(relative, _imports(tree))
    ]
    assert found == []


def test_every_place_of_a_tool_exists_and_names_a_tool() -> None:
    missing = [
        place for place in PLACES if "*" not in place and not (ROOT / place.rstrip("/")).exists()
    ]
    assert missing == []
    assert [place for place, packages in PLACES.items() if packages - TOOLS.keys()] == []


def test_the_tool_check_finds_each_breach() -> None:
    assert (
        tool_findings("src/app/platform/gateways/file_gateway/area.py", {"boltons.fileutils"}) == []
    )
    assert tool_findings("src/app/modules/example/adapters/sql_runs.py", {"sqlalchemy.orm"}) == []
    assert tool_findings("src/app/modules/example/adapters/area_files.py", {"fsspec"})
    # aquarium:begin block external-db
    # aquarium:begin part database-servers
    assert tool_findings("src/app/modules/example/adapters/sql_runs.py", {"psycopg"})
    assert tool_findings("src/app/entrypoints/cli/run.py", {"psycopg"})
    # aquarium:end part database-servers
    # aquarium:end block external-db
    assert tool_findings("src/app/modules/example/adapters/sql_runs.py", {"alembic.op"})
    assert tool_findings("src/app/modules/example/adapters/django_runs.py", {"sqlalchemy"})
    assert tool_findings("src/app/entrypoints/cli/run.py", {"alembic.op"})
    assert tool_findings("src/app/modules/example/domain/run.py", {"alembic.op"})
    assert tool_findings("src/app/modules/system/adapters/sqlite_dump.py", {"sqlalchemy"})
    # aquarium:begin variant reef
    assert tool_findings("variants/reef/src/app/platform/document_writer.py", {"tinydb.table"})
    assert tool_findings("src/app/modules/system/adapters/json.py", {"tinydb_smartcache"})
    # aquarium:end variant reef
    assert tool_findings("src/app/modules/connections/adapters/http.py", {"httpx2"})
    assert tool_findings("src/app/modules/connections/adapters/http.py", {"requests"})
    assert tool_findings("src/app/modules/connections/adapters/http.py", {"httpx"})
    assert tool_findings("src/app/platform/log.py", {"apprise"})
    assert tool_findings("src/app/platform/notify.py", {"httpx2"})
    # aquarium:begin variant reef
    assert tool_findings("variants/reef/src/app/platform/documents.py", {"tinydb.storages"}) == []
    # aquarium:end variant reef
    assert tool_findings("src/app/platform/notify.py", {"apprise"}) == []
    assert tool_findings("src/app/platform/outgoing_requests.py", {"requests"}) == []
    assert tool_findings("src/app/platform/outgoing_httpx.py", {"httpx"}) == []
    assert tool_findings(f"{FILE_GATEWAY}sftp.py", {"asyncssh"}) == []
    assert tool_findings(f"{FILE_GATEWAY}webdav.py", {"webdav4.fsspec"}) == []
    assert tool_findings(f"{FILE_GATEWAY}remote.py", {"sshfs"})
    assert tool_findings(f"{FILE_GATEWAY}sftp.py", {"webdav4"})
    assert tool_findings("src/app/modules/connections/adapters/http_outside.py", {"asyncssh"})


# Besides the module adapters, the WebDAV adapter of the file gateway: webdav4 speaks classic
# `httpx`.
WEBDAV = "src/app/platform/gateways/file_gateway/webdav.py"


def outgoing_httpx_findings(relative: str, names: set[str]) -> list[str]:
    """Files outside module adapters that import `app.platform.outgoing_httpx` (STK-06)."""
    if relative == WEBDAV or PurePosixPath(relative).full_match("src/app/modules/*/adapters/*.py"):
        return []
    hits = sorted(
        name
        for name in names
        if name == "app.platform.outgoing_httpx" or name.startswith("app.platform.outgoing_httpx.")
    )
    return [f"{relative}: {name}" for name in hits]


def test_outgoing_httpx_is_imported_only_by_module_adapters() -> None:
    """Classic `httpx` is not in the runtime image unless a module's library brings it in."""
    found = [
        finding
        for relative, tree in _modules().items()
        for finding in outgoing_httpx_findings(relative, _imports(tree))
    ]
    assert found == []


def test_the_outgoing_httpx_check_finds_imports_outside_module_adapters() -> None:
    assert (
        outgoing_httpx_findings(
            "src/app/modules/weather/adapters/sdk.py", {"app.platform.outgoing_httpx"}
        )
        == []
    )
    assert outgoing_httpx_findings(WEBDAV, {"app.platform.outgoing_httpx.routed_client"}) == []
    assert outgoing_httpx_findings("src/app/bootstrap.py", {"app.platform.outgoing_httpx"})
    assert outgoing_httpx_findings(
        "src/app/platform/gateways/file_gateway/sftp.py", {"app.platform.outgoing_httpx"}
    )
    assert outgoing_httpx_findings(
        "src/app/platform/outgoing.py", {"app.platform.outgoing_httpx.HttpxTransport"}
    )


def test_the_steward_reaches_only_its_own_workers() -> None:
    """The steward's `httpx2` goes over Unix sockets only, and it never makes a client."""
    tree = _modules()[STEWARD]
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if ast.unparse(node.func.value) != "httpx2":
            continue
        name = node.func.attr
        uds = any(keyword.arg == "uds" for keyword in node.keywords)
        if (name.endswith("Transport") and not uds) or name.endswith("Client"):
            found.append(f"{node.lineno}: {name}")
    assert found == []


# Every storage target is an area of the file gateway.

# The parts of the platform that make an area of the gateway themselves, and why; a module never
# does, it gets its areas from the wiring.
AREA_MAKERS = {
    "src/app/platform/data_volume.py": "the start's check of /data and its markers, before wiring",
    "src/app/platform/outbox.py": "the outbox on /config, read-only, the source of a copy to /data",
}


def _port_members() -> set[str]:
    """The members of the port `FileArea`."""
    tree = ast.parse((SOURCE / "app/kernel/files.py").read_text(encoding="utf-8"))
    port = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and node.name == "FileArea"
    )
    return {node.name for node in port.body if isinstance(node, ast.FunctionDef)}


def areas_in(tree: ast.AST, members: set[str]) -> list[str]:
    """The classes that are areas: derived from `FileArea`, or with every member of the port."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name == "FileArea":
            continue
        bases = {ast.unparse(base).rsplit(".", 1)[-1] for base in node.bases}
        defined = {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        if "FileArea" in bases or members <= defined:
            found.append(node.name)
    return found


def made(tree: ast.AST, classes: set[str]) -> list[int]:
    """The lines that call one of the classes, by its name or as an attribute."""
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func).rsplit(".", 1)[-1] in classes
    ]


def test_only_the_file_gateway_implements_an_area() -> None:
    members = _port_members()
    found = [
        f"{relative}: {name}"
        for relative, tree in _modules().items()
        if not relative.startswith(FILE_GATEWAY)
        for name in areas_in(tree, members)
    ]
    assert found == []


def test_only_the_file_gateway_makes_an_area() -> None:
    modules = _modules()
    members = _port_members()
    classes = {
        name
        for relative, tree in modules.items()
        if relative.startswith(FILE_GATEWAY)
        for name in areas_in(tree, members)
    }
    assert classes
    found = [
        f"{relative}:{line}"
        for relative, tree in modules.items()
        if not relative.startswith(FILE_GATEWAY) and relative not in AREA_MAKERS
        for line in made(tree, classes)
    ]
    assert found == []


def test_every_named_maker_of_an_area_exists_in_the_platform() -> None:
    assert [name for name in AREA_MAKERS if not (ROOT / name).is_file()] == []
    assert all(name.startswith("src/app/platform/") for name in AREA_MAKERS)


def test_the_area_checks_find_an_area_of_their_own() -> None:
    members = _port_members()
    assert "below" in members
    assert "healthy" in members
    derived = ast.parse("class WebDavArea(files.FileArea):\n    pass\n")
    assert areas_in(derived, members) == ["WebDavArea"]
    methods = "".join(f"    def {name}(self): ...\n" for name in sorted(members))
    assert areas_in(ast.parse(f"class Shaped:\n{methods}"), members) == ["Shaped"]
    assert areas_in(ast.parse("class Store:\n    def read(self): ...\n"), members) == []
    calls = ast.parse("a = LocalArea('x', p)\nb = area.LocalArea('y', q)\nc = locate(p)\n")
    assert made(calls, {"LocalArea"}) == [1, 2]


# Every external database is a backend of the relational database gateway.

# aquarium:begin block external-db
# What makes a connection to a database, of SQLAlchemy or a driver.
_ENGINE_MAKERS = frozenset(
    {"create_engine", "create_async_engine", "engine_from_config", "create_pool_from_url"}
)
_GATEWAY_OF_DATABASES = "ExternalDatabase"


def database_findings(relative: str, tree: ast.AST) -> list[str]:
    """What makes a connection to a database outside the gateway, or the gateway outside the
    wiring."""
    gateway = relative.startswith(RELATIONAL_GATEWAY)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and not gateway:
            found += [
                f"{relative}:{node.lineno}: {alias.name}"
                for alias in node.names
                if alias.name in _ENGINE_MAKERS
            ]
        elif isinstance(node, ast.Call):
            name = ast.unparse(node.func).rsplit(".", 1)[-1]
            if name in _ENGINE_MAKERS and not gateway:
                found.append(f"{relative}:{node.lineno}: {name}")
            if name == _GATEWAY_OF_DATABASES and not (gateway or relative in WIRING):
                found.append(f"{relative}:{node.lineno}: {name}")
    return found


def test_every_external_database_is_a_backend_of_the_relational_gateway() -> None:
    found = [
        finding
        for relative, tree in _modules().items()
        for finding in database_findings(relative, tree)
    ]
    assert found == []


def test_the_database_check_finds_each_way_around_the_gateway() -> None:
    adapter = "src/app/modules/example/adapters/sql_runs.py"
    assert database_findings(adapter, ast.parse("from sqlalchemy import create_engine\n"))
    assert database_findings(adapter, ast.parse("e = sqlalchemy.create_engine(url)\n"))
    assert database_findings(adapter, ast.parse("e = create_async_engine(url)\n"))
    assert database_findings(adapter, ast.parse("d = ExternalDatabase(settings)\n"))
    for wiring in WIRING:
        assert database_findings(wiring, ast.parse("d = ExternalDatabase(settings)\n")) == []
    inside = RELATIONAL_GATEWAY + "connection.py"
    assert database_findings(inside, ast.parse("from sqlalchemy import create_engine\n")) == []
    assert database_findings(adapter, ast.parse("with database.transaction() as s: pass\n")) == []


# aquarium:end block external-db


# An external program has no way of its own to data (SEC-02).

# What a wrapper never imports: the tools of the data worlds, the program's own databases and
# files, the gateways, the paths, and every way to the network or to a folder of its own.
_NO_WAY = frozenset(
    {
        *TOOLS,
        "django",
        "sqlite3",
        "diskcache",  # aquarium:part rack-cache
        "socket",
        "http",
        "urllib",
        "ftplib",
        "smtplib",
        "tempfile",
        "shutil",
        "glob",
    }
)
_NO_MODULE = (
    "app.platform.gateways",
    "app.platform.config_files",
    "app.platform.documents",
    "app.platform.database",
    "app.platform.safe_walk",
    "app.kernel.paths",
)
# Where the image keeps programs: the only absolute paths a wrapper may name, its tool's.
_PROGRAMS = ("/usr/bin/", "/usr/sbin/", "/usr/local/bin/", "/usr/lib/", "/opt/")
# The file calls a wrapper never makes: the tool reads and writes, the wrapper does not. Those of
# `pathlib.Path` by their names, which no string or list has; those of `os` and `open` itself.
_PATH_CALLS = frozenset(
    {
        "read_text", "read_bytes", "write_text", "write_bytes", "unlink", "rename", "mkdir",
        "rmdir", "touch", "iterdir", "glob", "rglob", "walk", "symlink_to", "hardlink_to",
    }
)  # fmt: skip
_OS_CALLS = frozenset(
    {
        "open", "remove", "unlink", "rename", "replace", "mkdir", "makedirs", "rmdir",
        "removedirs", "listdir", "scandir", "walk", "link", "symlink", "truncate",
    }
)  # fmt: skip
_DATA_PATH = re.compile(r"/[A-Za-z]")


def _wrapper_classes(tree: ast.AST) -> list[ast.ClassDef]:
    """The classes that take the tool runner: the wrappers of the tools."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(
            isinstance(item, ast.arg)
            and item.annotation is not None
            and ast.unparse(item.annotation) == "ToolRunner"
            for item in ast.walk(node)
        )
    ]


def _arguments(function: ast.FunctionDef) -> list[ast.arg]:
    named = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
    return named + [extra for extra in (function.args.vararg, function.args.kwarg) if extra]


# What a wrapper's argument is called when it is a file or folder, whatever its type says.
_FILE_NAMES = re.compile(r"(^|_)(path|file|folder|dir|directory|source|target)s?$")


def _takes_any_path(argument: ast.arg) -> bool:
    """Whether a wrapper's argument is a path that need not be a `LocalFile`."""
    kinds = set(re.findall(r"\w+", ast.unparse(argument.annotation or ast.Constant(None))))
    if kinds & {"Path", "PurePath", "PosixPath", "PurePosixPath", "PathLike", "FilePath"}:
        return True
    return bool(_FILE_NAMES.search(argument.arg)) and "str" in kinds


def local_file_findings(relative: str, tree: ast.AST) -> list[str]:
    """Where a `LocalFile` is made, by its call or by a cast, outside the file gateway."""
    if relative.startswith(FILE_GATEWAY):
        return []
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func).rsplit(".", 1)[-1]
        cast = name == "cast" and node.args and "LocalFile" in ast.unparse(node.args[0])
        if name == "LocalFile" or cast:
            found.append(f"{relative}:{node.lineno}: makes a LocalFile")
    return found


def _path_arguments(method: ast.FunctionDef) -> list[str]:
    """The arguments of a wrapper's method that hand it a path past the file gateway."""
    if method.name == "__init__":
        return [
            f"{method.lineno}: built with the path {argument.arg}"
            for argument in _arguments(method)
            if argument.annotation is not None
            and "Path" in ast.unparse(argument.annotation)
            and argument.arg != "tool"
        ]
    return [
        f"{method.lineno}: takes {argument.arg} as {ast.unparse(argument.annotation)}"
        for argument in _arguments(method)
        if argument.annotation is not None and _takes_any_path(argument)
    ]


def wrapper_findings(source: str) -> list[str]:
    """What gives a wrapper a way of its own to data."""
    tree = ast.parse(source)
    if not _wrapper_classes(tree):
        return []
    found = [
        f"imports {name}"
        for name in sorted(_imports(tree))
        if name.split(".")[0] in _NO_WAY or name.startswith(_NO_MODULE)
    ]
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _DATA_PATH.match(node.value) and not node.value.startswith(_PROGRAMS):
                found.append(f"{node.lineno}: names {node.value}")
        elif isinstance(node, ast.Call):
            call = ast.unparse(node.func)
            owner, _, name = call.rpartition(".")
            if (
                call == "open"
                or (owner == "os" and name in _OS_CALLS)
                or (owner and name in _PATH_CALLS)
            ):
                found.append(f"{node.lineno}: calls {call}")
    methods = (
        item
        for wrapper in _wrapper_classes(tree)
        for item in wrapper.body
        if isinstance(item, ast.FunctionDef)
    )
    return found + [finding for method in methods for finding in _path_arguments(method)]


def test_a_tool_s_wrapper_has_no_way_of_its_own_to_data() -> None:
    found = [
        f"{path.relative_to(ROOT)}: {finding}"
        for path in sources()
        for finding in wrapper_findings(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_only_the_file_gateway_makes_a_local_file() -> None:
    found = [
        finding
        for relative, tree in _modules().items()
        for finding in local_file_findings(relative, tree)
    ]
    assert found == []
    wiring = "src/app/wiring.py"
    for breach in ("f = LocalFile(p)", "f = files.LocalFile(p)", "f = cast('LocalFile', p)"):
        assert local_file_findings(wiring, ast.parse(breach)), breach
        assert local_file_findings(f"{FILE_GATEWAY}tool_files.py", ast.parse(breach)) == []
    assert local_file_findings(wiring, ast.parse("def f(p: LocalFile): return cast(str, p)")) == []


def test_the_wrapper_check_finds_a_path_that_may_lie_in_a_remote_area() -> None:
    head = "class Tool:\n    def __init__(self, runner: ToolRunner) -> None: ...\n"
    for argument in ("path: LocalFile", "files: Sequence[LocalFile]", "width: int", "text: str"):
        assert wrapper_findings(f"{head}    def run(self, {argument}) -> str: ...\n") == []
    for argument in (
        "path: Path",
        "p: Path | None",
        "files: Sequence[Path]",
        "p: PurePosixPath",
        "path: str",
        "source_file: str",
        "*paths: Path",
        "*, target: Path",
    ):
        assert wrapper_findings(f"{head}    def run(self, {argument}) -> str: ...\n"), argument


def test_the_wrapper_check_finds_each_way_of_its_own() -> None:
    head = "from app.platform.tools import ToolRunner\n"
    wrapper = (
        "class Tool:\n"
        "    def __init__(self, runner: ToolRunner, tool: Path = Path('/usr/bin/x')) -> None:\n"
        "        self._runner = runner\n"
        "    def digest(self, path: LocalFile) -> str:\n"
        "        return self._runner.run(self._tool, ['--', path.absolute()]).stdout\n"
    )
    assert wrapper_findings(head + wrapper) == []
    assert wrapper_findings("import sqlite3\nclass Store:\n    pass\n") == []  # no wrapper
    breaches = [
        "import sqlite3\n",
        "from sqlalchemy import create_engine\n",
        "import socket\n",
        "import tempfile\n",
        "from app.platform.gateways.file_gateway import areas\n",
        "from app.kernel.paths import AppPaths\n",
        "STAGING = '/data/.staging'\n",
        "def f(p):\n    return p.read_bytes()\n",
        "def f(p):\n    open(p, 'w')\n",
        "def f(p):\n    os.remove(p)\n",
    ]
    harmless = "def f(text, items):\n    items.remove(text.replace('/', '-').split('/')[0])\n"
    assert wrapper_findings(head + harmless + wrapper) == []
    for breach in breaches:
        assert wrapper_findings(head + breach + wrapper), breach
    built = wrapper.replace("tool: Path", "folder: Path, tool: Path")
    assert wrapper_findings(head + built)
