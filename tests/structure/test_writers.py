"""One writer for the config volume (DAT-05, CTR-13): no other way creates or removes a file there.

Every call that writes, creates, moves or removes a file or folder is found in the adapters, the
platform and the entrypoints (domain and application touch no files at all, ARC-05). It is
allowed in the writer of `/config` (platform/config_files.py), in the modules named below with
their reason, or on a line that says `# not /config:` and why.
"""

import ast

from blocks import ROOT, sources

# Whole modules that write on their own, and why.
OWN_WRITERS = {
    "src/app/platform/config_files.py": "the writer of /config",
    "src/app/platform/safe_walk.py": "the folders on the way of the writers of /config and /data",
    "src/app/platform/gateways/file_gateway/area.py": "the file gateway: /data, the external paths",
    "src/app/platform/locks.py": "lock files: a lock needs the open file itself, and it is empty",
    "src/app/platform/log.py": "the log files (LOG-08)",
    "variants/reef/src/app/platform/database.py": "SQLite: the database files and their folder",
    "variants/reef/src/app/platform/sqlite_backend/base.py": "SQLite: the folder of the database",
    "src/app/platform/django_setup.py": "SQLite: the folder of the migration lock",
    "src/app/platform/shipped.py": "the folder of the lock of the shipped catalog",
    "src/app/platform/serve_state.py": "the state file of `serve` in /tmp",
    "src/app/entrypoints/web/serve.py": "the folders of sockets, marks, steward in /run (CTR-15)",
    "src/app/entrypoints/web/steward.py": "the steward's counts and complaint in /run (DAT-11)",
    "src/app/entrypoints/web/stewarded.py": "the marks of running requests in /run (DAT-11)",
    "src/app/entrypoints/cli/steward.py": "the marks and counts of the command line (DAT-11)",
    "src/app/entrypoints/cli/parent.py": "the folders, lock and process ID of the core in /run",
    "src/app/platform/watched.py": "the registration of a process for the watcher in /run (CTR-15)",
    "src/app/platform/watcher_state.py": "the watcher's state file in /run (CTR-15)",
    "src/app/platform/waiting_board.py": "a web worker's waiting board beside its socket in /run",
    "src/app/platform/memory_share.py": "a process's report of its caches in /run (CTR-16)",
    "src/app/entrypoints/watcher.py": "the registrations of ended processes and its state in /run",
    "src/app/watching.py": "the watcher's folder in /run (CTR-15)",
    # aquarium:begin variant reef
    "variants/reef/src/app/platform/document_writer.py": "the scribe's files in /run (DAT-07)",
    # aquarium:end variant reef
    "src/app/platform/event_table.py": "the spool of the steward's events in /run (LOG-09)",
    "src/app/platform/group_folder.py": "the folders the processes share in memory (CTR-13)",
    # aquarium:begin part rack-cache
    "src/app/platform/cache_store.py": "the rack cache's folder on its tmpfs (DAT-18)",
    "src/app/platform/cache_shards.py": "the rack cache's shards, folders and files (DAT-18)",
    "src/app/platform/cache_disk.py": "the files of large values in the rack cache (DAT-18)",
    "src/app/platform/cache_backend.py": "the rack cache's entries; `touch` is a new expiry",
    # aquarium:end part rack-cache
    "src/app/platform/volumes.py": "the self-test of the config volume (CTR-13)",
    "src/app/platform/system.py": "the probe whether a folder can be written",
    "src/app/platform/reference/__init__.py": "the reference database, built in the image (DAT-09)",
    "src/app/modules/backup/adapters/local_data.py": "the snapshot of a backup, in /config/outbox",
    "variants/reef/src/app/platform/database_engine.py": "the lock of a restore's switch (BAK-04)",
    "src/app/platform/restore_handover.py": "the handover of a restore in /run (BAK-04)",
    "src/app/platform/scratch.py": "the temporary databases of large intermediate data (DAT-08)",
    "src/app/platform/gateways/file_gateway/remote.py": "the file gateway: a remote area's server",
    "src/app/platform/gateways/file_gateway/sftp.py": "the file gateway: an SFTP server",
    "src/app/platform/gateways/file_gateway/webdav.py": "the file gateway: a WebDAV server",
    # aquarium:begin block external-db
    "src/app/modules/backup/adapters/external_data.py": "the export's folder, in /config/outbox",
    "src/app/platform/gateways/relational_gateway/backup.py": "an export's files, in its folder",
    # aquarium:end block external-db
}
MARK = "# not /config:"

_PATH_METHODS = {
    "write_bytes", "write_text", "unlink", "rename", "mkdir", "rmdir", "touch", "chmod",
    "symlink_to", "hardlink_to",
}  # fmt: skip
_OS = {
    "remove", "unlink", "rename", "replace", "link", "symlink", "mkdir", "makedirs", "rmdir",
    "removedirs", "chmod", "fchmod", "truncate", "ftruncate",
}  # fmt: skip
_SHUTIL = {
    "copy",
    "copy2",
    "copyfile",
    "copytree",
    "rmtree",
    "move",
    "copystat",
    "copymode",
    "chown",
}
_TEMP = {"mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryDirectory", "TemporaryFile"}
_HELPERS = {"write_atomic", "atomic_file"}
_WRITE_FLAGS = ("O_CREAT", "O_WRONLY", "O_RDWR", "O_APPEND")
_MODULE_CALLS = {("os", n) for n in _OS} | {("shutil", n) for n in _SHUTIL}


def _writing_mode(call: ast.Call, position: int) -> bool:
    mode = call.args[position] if len(call.args) > position else None
    mode = next((k.value for k in call.keywords if k.arg == "mode"), mode)
    return isinstance(mode, ast.Constant) and bool(set(str(mode.value)) & set("wax+"))


def write_kind(call: ast.Call) -> str | None:
    """What a call does to the file system, `None` if it only reads or is no file call."""
    func = call.func
    if isinstance(func, ast.Name):
        writes = func.id in _HELPERS or (func.id == "open" and _writing_mode(call, 1))
        return func.id if writes else None
    if not isinstance(func, ast.Attribute):
        return None
    owner, name = ast.unparse(func.value), func.attr
    flags = ast.unparse(call.args[1]) if len(call.args) > 1 else ""
    checks = [
        (owner == "os" and name == "open" and any(f in flags for f in _WRITE_FLAGS), "os.open"),
        ((owner, name) in _MODULE_CALLS, f"{owner}.{name}"),
        # One in /tmp writes nowhere else.
        (owner == "tempfile" and name in _TEMP and any(k.arg == "dir" for k in call.keywords),
         f"tempfile.{name}"),
        (name in _PATH_METHODS | _HELPERS, name),
        (name == "replace" and len(call.args) == 1 and not call.keywords, "replace"),  # Path's
        (name == "open" and _writing_mode(call, 0), "open"),
    ]  # fmt: skip
    return next((kind for hit, kind in checks if hit), None)


def _writes(source: str) -> list[tuple[int, str]]:
    return [
        (node.lineno, kind)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and (kind := write_kind(node))
    ]


def test_only_the_writer_of_the_config_volume_writes_files() -> None:
    found = []
    for path in sources():
        name = path.relative_to(ROOT).as_posix()
        if name in OWN_WRITERS or "/domain/" in name or "/application/" in name:
            continue
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        found += [
            f"{name}:{line}: {kind}"
            for line, kind in _writes(source)
            if MARK not in lines[line - 1]
        ]
    assert found == []


def test_every_named_writer_exists() -> None:
    assert [name for name in OWN_WRITERS if not (ROOT / name).is_file()] == []


def test_the_check_finds_each_way_of_writing() -> None:
    source = "\n".join(
        [
            'open(p, "w")',
            'p.open("ab")',
            "p.write_text('x')",
            "p.unlink()",
            "p.replace(q)",
            "os.open(p, os.O_RDWR | os.O_CREAT)",
            "shutil.rmtree(p)",
            "tempfile.mkstemp(dir=p)",
            "write_atomic(p, b'')",
            "os.rename(p, q)",
            'open(p, "rb")',  # reading
            "text.replace('a', 'b')",  # a string
            "tempfile.mkstemp()",  # in /tmp
            "os.open(p, os.O_RDONLY)",  # reading
        ]
    )
    assert [line for line, _ in _writes(source)] == list(range(1, 11))


def test_a_marked_line_is_allowed_and_an_unmarked_one_found() -> None:
    lines = ["p.unlink()  # not /config: the state file in /tmp", "p.unlink()"]
    found = [n for n, _ in _writes("\n".join(lines)) if MARK not in lines[n - 1]]
    assert found == [2]


# The safe walk of the two writers stays where it belongs (DAT-01); the file gateway's packages
# are checked with every data world's tool in test_data_worlds.py.
_FILE_GATEWAY = "src/app/platform/gateways/file_gateway/"
_SAFE_WALK_USERS = {
    "src/app/platform/config_files.py",
    "src/app/platform/gateways/file_gateway/area.py",
    # Only its check of a relative path (`parts`), on the server's folders.
    "src/app/platform/gateways/file_gateway/remote.py",
}


def _imported(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names |= {module} | {f"{module}.{alias.name}" for alias in node.names}
    return names


def _uses(names: set[str], package: str) -> bool:
    return any(name == package or name.startswith(f"{package}.") for name in names)


def test_only_the_two_writers_walk_safely() -> None:
    found = [
        path.relative_to(ROOT).as_posix()
        for path in sources()
        if _uses(_imported(path.read_text(encoding="utf-8")), "app.platform.safe_walk")
        and path.relative_to(ROOT).as_posix() not in _SAFE_WALK_USERS
    ]
    assert found == []


def test_the_import_check_finds_each_form() -> None:
    names = _imported("import app.platform.safe_walk\nfrom app.platform import files\nimport json")
    assert _uses(names, "app.platform.safe_walk")
    assert _uses(_imported("from app.platform.safe_walk import walk"), "app.platform.safe_walk")
    assert not _uses(names, "app.platform.files.x")
    assert not _uses({"app.platform.safe_walker"}, "app.platform.safe_walk")
