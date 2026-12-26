"""Shared test setup: Hypothesis profiles (QUA-12) and a program wired against temporary volumes."""

import fnmatch
import io
import logging
import multiprocessing.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Generator, Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import FrameType
from typing import Any

import pytest
from hypothesis import settings
from hypothesis import strategies as st

from app.bootstrap import MODULE_SETTINGS, Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.events import Event
from app.kernel.json_value import JsonValue
from app.kernel.local_user import name_the_local_user
from app.kernel.paths import AppPaths
from app.kernel.settings import Language, LogSettings, Settings
from app.modules.backup.adapters.tar_archives import Reader
from app.modules.backup.domain.archive import ENCRYPTED_SUFFIX, SUFFIX
from app.platform import database_engine, database_owner
from app.platform.config import AppConfig, load_app_config

# aquarium:begin block backup-encryption
from app.platform.encryption import AesGcmCipher

# aquarium:end block backup-encryption
from app.platform.log import context_fields
from app.platform.settings_definition import Definition, load_definition, load_schema
from app.platform.system import read_program_info
from next_version import NextVersion
from project_strategies import PROJECT_STRATEGIES
from web_client import WebFactory, web_factory

ROOT = Path(__file__).resolve().parents[1]
# The program's name, which names its cookies and its page "About": the template's, or after the
# setup step the project's (SET-01).
PROGRAM_NAME = read_program_info(ROOT / "pyproject.toml").name
# How the name of a backup ends: a project may encrypt its backups (BAK-07).
BACKUP_ENDINGS = (SUFFIX, ENCRYPTED_SUFFIX)


# What scripts/hooks/pre-commit hands the dev container besides Git's own variables (scripts/dev).
HOOK_VARIABLES = ("PRE_COMMIT_HOME", "AQUARIUM_COMMIT")
# aquarium:begin block backup-encryption

# The password of encrypted backups in the tests (`paths`): the logs mask it, so it is like no
# other text.
BACKUP_PASSWORD = "backup-password-of-the-tests\n"
# aquarium:end block backup-encryption


def _forget_the_commit_that_runs_the_tests() -> None:
    """Removes what a commit's hooks hand the tests: Git's variables that bind it to one repository,
    as Git names them, and those of scripts/hooks/pre-commit.

    A commit runs the tests with `GIT_INDEX_FILE` of the project (scripts/dev hands it to the dev
    container), the gates with an index of their own. Inherited, `git add` in a test's throwaway
    repository writes into that index, and scripts/dev called by a test passes the hook's folder on.
    Here, before any test module copies `os.environ`; a test that needs one sets it itself.
    """
    names = list(HOOK_VARIABLES)
    if shutil.which("git") is not None:
        listed = subprocess.run(
            ["git", "rev-parse", "--local-env-vars"],  # noqa: S607 - git from PATH
            capture_output=True,
            text=True,
            check=True,
        )
        names += listed.stdout.split()
    for name in names:
        os.environ.pop(name, None)


_forget_the_commit_that_runs_the_tests()
# As `python -m app` does at its start: a user without a name gets one (tests/e2e/storage runs the
# tests so, like the image's 10001).
name_the_local_user()
# The fixtures of the browser tests (tests/browser/); they start a server and a browser when asked.
pytest_plugins = ["browsing"]


# A test marked `serial` needs the machine or a shared file for itself; next to other tests it
# would measure them, not the code (QUA-09).
_ALONE = pytest.mark.skip(
    reason="serial: runs alone, never beside other tests (`pytest -m serial`, as the gates do)"
)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--slice",
        default="",
        metavar="K/N",
        help="run slice K of N: every N-th test by name, from the K-th (REL-06)",
    )


@pytest.hookimpl(specname="pytest_collection_modifyitems", trylast=True)
def pytest_take_the_slice(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keeps slice K of N of the tests with `--slice K/N` (REL-06).

    The CI runs the slices side by side; every N-th test in the order of their names, so the
    slow files spread over all slices, and every worker of pytest-xdist keeps the same tests.
    An option, not a variable: a test that starts pytest itself runs its tests whole.
    """
    spec = str(config.getoption("slice"))
    if not spec:
        return
    index, _, total = spec.partition("/")
    if not (index.isdigit() and total.isdigit() and 1 <= int(index) <= int(total)):
        raise pytest.UsageError(f"--slice {spec}: not K/N with K from 1 to N")
    names = sorted(item.nodeid for item in items)
    kept = set(names[int(index) - 1 :: int(total)])
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in kept])
    items[:] = [item for item in items if item.nodeid in kept]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skips `serial` tests in a worker of pytest-xdist; leaves out Aquarium Core tests when
    `AQUARIUM_PROJECT_TESTS_ONLY=1` (QUA-14).

    The test files in `AQUARIUM_CORE_TESTS_ALSO` (one per line) stay: scripts/core_changed.py names
    them for the project's changes.
    """
    if os.environ.get("PYTEST_XDIST_WORKER"):
        for item in items:
            if item.get_closest_marker("serial"):
                item.add_marker(_ALONE)
    if os.environ.get("AQUARIUM_PROJECT_TESTS_ONLY") != "1":
        return
    from blocks import core_owned, owner  # noqa: PLC0415 - loaded only when filtering core tests

    also = set(os.environ.get("AQUARIUM_CORE_TESTS_ALSO", "").split())
    root = ROOT.resolve()
    kept: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    for item in items:
        try:
            rel = item.path.resolve().relative_to(root).as_posix()
        except ValueError:
            kept.append(item)
            continue
        if rel not in also and (core_owned(rel) or owner(rel) == "template_only"):
            deselected.append(item)
        else:
            kept.append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept


# The files the part of the gates that runs leaves out of its state, and those it keeps of them
# (`leaves_out` and `keeps` in scripts/gates). A change of such a file does not run the part again.
_PART = os.environ.get("AQUARIUM_PART", "")
_LEFT_OUT = tuple(os.environ.get("AQUARIUM_PART_LEAVES_OUT", "").split())
_KEPT = tuple(os.environ.get("AQUARIUM_PART_KEEPS", "").split())
_read_although_left_out: list[str] = []  # by the running test and the fixtures made for it
_read_by_import: dict[str, list[str]] = {}  # by a test module while it is collected
_read_by_helpers: list[str] = []  # by a module that several test modules may import
_collected: list[str] = []  # the module that is collected now
_all_collected: list[bool] = []


def _is_left_out(name: str) -> bool:
    """Whether the part leaves out the file `name` of the repository."""
    # a file of a variant counts as at its place in the program, as in scripts/gates
    placed = re.sub(r"^variants/[^/]+/", "", name)
    return any(fnmatch.fnmatchcase(placed, one) for one in _LEFT_OUT) and not any(
        fnmatch.fnmatchcase(placed, one) for one in _KEPT
    )


def _imported_by_a_helper() -> bool:
    """Whether the module that runs its top level just now is not the test module itself.

    Only the first test module that imports a helper runs it, so what it reads counts for all.
    A file the part leaves out is no helper: what a script imports belongs to who imported it.
    """
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        source = frame.f_code.co_filename
        name = source.removeprefix(f"{ROOT}/")
        if frame.f_code.co_name == "<module>" and name != source and not _is_left_out(name):
            return source != _collected[-1]
        frame = frame.f_back
    return False


_COMPILED = re.compile(r"__pycache__/([^/]+)\.cpython-\d+(?:-pytest-[\d.]+)?\.pyc$")


def _starts_here(arguments: tuple[object, ...]) -> bool:
    """Whether a program starts that works in the repository or is one of its scripts.

    The linker's cache, which `ctypes` asks for the path of a library, is none.
    """
    _, command, folder, _ = arguments
    words = command if isinstance(command, (list, tuple)) else [command]
    if str(words[0]).endswith("/ldconfig"):
        return False
    if any(str(word).startswith(f"{ROOT}/scripts/") for word in words):
        return True
    return os.path.realpath(str(folder or ".")) == str(ROOT)


def _watch_reads(event: str, arguments: tuple[object, ...]) -> None:
    if not (_collected or _all_collected):
        return
    if event == "subprocess.Popen" and _PART == "quick" and _starts_here(arguments):
        # What it reads there is not seen from here: it may be every text.
        name = "whatever the program it starts in the repository reads"
        if not (_collected and _imported_by_a_helper()):
            _note(name)
        return
    if event != "open" or not isinstance(arguments[0], (str, os.PathLike)):
        return
    path = os.fspath(arguments[0])
    if not isinstance(path, str):
        return
    name = os.path.abspath(path).removeprefix(f"{ROOT}/")  # noqa: PTH100 - fast, without touching the file
    # a compiled module stands for its source, which Python does not open then
    name = _COMPILED.sub(r"\1.py", name)
    if not name.startswith("/") and _is_left_out(name) and (ROOT / name).is_file():
        if _collected and _imported_by_a_helper():
            _read_by_helpers.append(name)
            return
        _note(name)


def _note(name: str) -> None:
    """Remembers for the test, or the module that is collected, what it read although left out."""
    by = _read_by_import.setdefault(_collected[-1], []) if _collected else _read_although_left_out
    by.append(name)


if _LEFT_OUT:
    sys.addaudithook(_watch_reads)


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, Any, Any]:
    """Notes what a test module reads while it is imported."""
    if not isinstance(collector, pytest.Module):
        return (yield)
    _collected.append(str(collector.path))
    try:
        return (yield)
    finally:
        _collected.pop()


def pytest_collection_finish() -> None:
    """From here on, what is read belongs to the tests."""
    _all_collected.append(True)


@pytest.fixture(autouse=True)
def _the_part_reads_only_what_its_state_holds(request: pytest.FixtureRequest) -> Iterator[None]:
    """QUA-14: fails the test that reads a file whose change would not run it again.

    What its module read on import and what a fixture for several tests read counts as well. In the
    part `quick` that are the texts of the repository, which tests with the marker `texts` read.
    """
    yield
    read = {
        *_read_although_left_out,
        *_read_by_helpers,
        *_read_by_import.get(str(request.path), ()),
    }
    _read_although_left_out.clear()
    if read:
        names = ", ".join(sorted(read))
        marked = "; one that needs it carries the marker `texts`" if _PART == "quick" else ""
        pytest.fail(
            f"the test reads {names}, which its part of scripts/gates leaves out (QUA-14){marked}"
        )


@pytest.fixture(autouse=True)
def _django_keeps_the_programs_apps() -> Iterator[None]:
    """Fails the test that leaves Django's apps without the program's, not every test after it.

    Django's apps are set up once per process; a test that left them without the program's apps
    would make every later start in its worker fail (`Activity ... isn't in an application in
    INSTALLED_APPS`).
    """
    yield
    django_apps = sys.modules.get("django.apps")
    if django_apps is None:
        return
    registry = django_apps.apps
    if registry.ready and not registry.is_installed("app.modules.system.adapters"):
        left = ", ".join(registry.app_configs)
        pytest.fail(f"the test left Django's apps without the program's: {left}")


# `fast` in the fast and check gates; in the verify and full gates by the test package: `fast` for
# light and standard, `standard` for heavy, `full` for complete (scripts/gates sets
# HYPOTHESIS_PROFILE).
settings.register_profile("fast", max_examples=50, deadline=None)
settings.register_profile("standard", max_examples=200, deadline=None)
settings.register_profile("full", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "fast"))
st.register_type_strategy(Path, st.builds(Path, st.text(min_size=1).map(lambda text: "/" + text)))
# A stored result (`type job`): small and finite, as JSON holds it; the type nests without end.
st.register_type_strategy(
    JsonValue,
    st.recursive(
        st.none() | st.booleans() | st.integers() | st.text(),
        lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
        max_leaves=8,
    ),
)
# The strategies of the project's own types (tests/support/project_strategies.py, QUA-14).
for kind, strategy in PROJECT_STRATEGIES.items():
    st.register_type_strategy(kind, strategy)


def logged(caplog: pytest.LogCaptureFixture, event: Event) -> dict[str, object]:
    """The context fields of the one record of an event (LOG-06)."""
    (record,) = [record for record in caplog.records if record.msg is event]
    return context_fields(record)


def shipped_definition() -> Definition:
    """The shipped settings definition, config/settings/settings.xml."""
    folder = ROOT / "config" / "settings"
    return load_definition(folder / "settings.xml", load_schema(folder / "settings.xsd"))


def shipped_config() -> AppConfig:
    """The shipped configuration: app_config.yaml with the settings definition."""
    path = ROOT / "config" / "backend" / "app_config.yaml"
    return load_app_config(path, shipped_definition(), MODULE_SETTINGS)


def settings_with(log: LogSettings, language: Language) -> Settings:
    """The shipped defaults with other log settings and another language of the interface."""
    defaults = shipped_config().defaults
    return replace(defaults, log=log, ui=replace(defaults.ui, language=language))


@dataclass(frozen=True)
class Run:
    """The outcome of one command line."""

    code: int
    stdout: str
    stderr: str


class Answer(io.StringIO):
    """Standard input that pretends to be a terminal, for confirmations (CLI-07)."""

    def isatty(self) -> bool:
        return True


@pytest.fixture(autouse=True, scope="session")
def _temporary_files(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Temporary files, such as the caches of the processes, in pytest's folder, which it removes.

    Child processes inherit `TMPDIR`, so that they find the files of their parent. Python's
    `multiprocessing` temp dir (used by forkserver sockets) is initialized first in the stable
    system temp dir so pytest's session rotation never deletes it between mutmut's runs.
    """
    multiprocessing.util.get_temp_dir()
    folder = tmp_path_factory.mktemp("tmp")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TMPDIR", str(folder))
        patch.setattr(tempfile, "tempdir", str(folder))
        yield


@pytest.fixture(autouse=True)
def _every_request_ends() -> Iterator[None]:
    """A request ends when its response is closed, as a WSGI server does (DAT-18).

    Until then the thread keeps the counters it read: a later test in the same worker would take
    them for its own database's and find another test's values in the cache. A test that leaves
    a response open fails here, where the cause is.
    """
    yield
    from app.platform import versions  # noqa: PLC0415 - not every test loads the program

    if versions._REQUEST.active:
        versions.request_finished()
        pytest.fail("a request never ended: close its response, as a WSGI server does (DAT-18)")


@pytest.fixture(autouse=True)
def _documents_closed() -> Iterator[None]:
    """Closes the files of documents a test read (DAT-07): each reader keeps its file open."""
    yield
    from app.platform.documents import Documents  # noqa: PLC0415 - not every test loads the program

    Documents.forget_all()


@pytest.fixture(autouse=True)
def _root_handlers() -> Iterator[None]:
    """Takes back the root handlers a test added, so none of them outlives its test (LOG-12).

    A started program adds its handlers to the root logger, the event table's among them. Left
    there, it would store the warnings of later tests in whatever database those use.
    """
    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    yield
    for handler in [handler for handler in root.handlers if handler not in before]:
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)


@pytest.fixture(autouse=True)
def _databases_allowed() -> Iterator[None]:
    """Lets the next test open databases again after one ran `serve` in this process.

    `serve` (PID 1) forbids itself every database once it started (platform/database_engine.py); in
    a test it runs in the test's own process.
    """
    yield
    database_engine.allow_again()


# aquarium:begin part rack-cache
@pytest.fixture(autouse=True)
def _cache_shards_closed() -> Iterator[None]:
    """Closes the connections to the rack cache's shards a test opened (DAT-18).

    Django keeps each test's cache in the test's context, and with it the open shards of its
    folder: three files each, some sixty per started program, until the worker runs out of them.
    """
    yield
    from app.platform import cache_shards  # noqa: PLC0415 - diskcache loads Django

    cache_shards.close_all()


# aquarium:end part rack-cache


@pytest.fixture(autouse=True)
def _audit_logs_closed() -> Iterator[None]:
    """Stops the audit logs a started program left running (LOG-14).

    A program staged an entry and started the thread that moves staged entries; it ends only with
    the process. Left running, it would read the next test's program database every few seconds,
    with its own clock and connection: it would move that test's staged entries and hold its file
    open while the test removes it.
    """
    yield
    audit = sys.modules.get("app.platform.audit")  # only where a test loaded it
    if audit is not None:
        audit.close_all()


@pytest.fixture(autouse=True)
def _databases_released() -> Iterator[None]:
    """Gives up the claims a started program made on its config volume (DAT-11).

    A process holds its claim on the databases of a volume until it ends; in a test it is the
    test's own process, which would otherwise keep one lock file open for every test's volume.
    """
    yield
    database_owner.release_all()


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The program from this repository with empty volumes in a temporary folder."""
    return volumes_in(tmp_path, ROOT)


def volumes_in(folder: Path, program: Path) -> AppPaths:
    """`program` with the empty volumes config, data and secrets in `folder`, as a new installation.

    The secrets hold the password of encrypted backups, so that a project that encrypts its backups
    (BAK-07) makes them in its tests as well.
    """
    for name in ("config", "data"):
        (folder / name).mkdir()
    return AppPaths(program, folder / "config", folder / "data", secrets_in(folder / "secrets"))


def secrets_in(folder: Path) -> Path:
    """Makes `folder` the secrets of a new installation, with the password of encrypted backups."""
    folder.mkdir()
    # aquarium:begin block backup-encryption
    (folder / "backup_password").write_text(BACKUP_PASSWORD, encoding="utf-8")
    # aquarium:end block backup-encryption
    return folder


def backups_in(folder: Path) -> list[Path]:
    """The backups in `folder`, encrypted or not (BAK-07), sorted by name."""
    return sorted(p for p in folder.iterdir() if p.name.endswith(BACKUP_ENDINGS))


def longer_backup(archive: Path, zeros: int) -> bytes:
    """The backup in `archive`, `zeros` bytes longer: gzip allows zeros after its last member.

    An encrypted backup gets them inside its encryption, which allows nothing after its last chunk.
    """
    data = archive.read_bytes()
    # aquarium:begin block backup-encryption
    if archive.name.endswith(ENCRYPTED_SUFFIX):
        cipher = AesGcmCipher(lambda: BACKUP_PASSWORD.rstrip("\n"))
        encrypted = io.BytesIO()
        writer = cipher.writer(encrypted)
        writer.write(cipher.reader(io.BytesIO(data)).read() + bytes(zeros))
        writer.close()
        return encrypted.getvalue()
    # aquarium:end block backup-encryption
    return data + bytes(zeros)


def backup_members(archive: Path) -> list[str]:
    """The names of the files in a backup, read through its encryption if it has one."""
    with archive.open("rb") as raw:
        stream: Reader = raw
        # aquarium:begin block backup-encryption
        if archive.name.endswith(ENCRYPTED_SUFFIX):
            stream = AesGcmCipher(lambda: BACKUP_PASSWORD.rstrip("\n")).reader(raw)
        # aquarium:end block backup-encryption
        with tarfile.open(fileobj=stream, mode="r|gz") as tar:  # type: ignore[call-overload]  # typeshed has no overload for a stream from a file object
            return [member.name for member in tar]


def program_with(folder: Path, old: str, new: str) -> AppPaths:
    """A copy of the program whose app_config.yaml has `new` for `old`, with empty volumes."""
    program = folder / "app"
    for name in ("config", "reference"):
        shutil.copytree(ROOT / name, program / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", program)
    (program / ".git").mkdir()  # the dev container builds the reference database
    config = program / "config" / "backend" / "app_config.yaml"
    text = config.read_text(encoding="utf-8")
    assert old in text
    config.write_text(text.replace(old, new), encoding="utf-8")
    return volumes_in(folder, program)


@pytest.fixture
def cli(paths: AppPaths) -> Callable[..., Run]:
    """Runs a command line like the program does, against the temporary volumes."""

    def run(
        *argv: str, environ: Mapping[str, str] | None = None, stdin: str | io.StringIO = ""
    ) -> Run:
        stdout, stderr = io.StringIO(), io.StringIO()
        terminal = Terminal(io.StringIO(stdin) if isinstance(stdin, str) else stdin, stdout, stderr)
        code = main(list(argv), Bootstrap(paths, environ or {}), terminal)
        return Run(code, stdout.getvalue(), stderr.getvalue())

    return run


@pytest.fixture
def events(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    """Captures the program's log records, also after the program configured logging (LOG-12).

    The program replaces the root handlers when it configures logging, so the capture hangs at the
    `app` logger, which it leaves alone; the records stop there, so that none is captured twice.
    """
    logger = logging.getLogger("app")
    level, propagate = logger.level, logger.propagate
    logger.addHandler(caplog.handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    caplog.handler.setLevel(logging.DEBUG)
    try:
        yield caplog
    finally:
        logger.removeHandler(caplog.handler)
        logger.setLevel(level)
        logger.propagate = propagate


@pytest.fixture
def web(paths: AppPaths) -> WebFactory:
    """The Django interface of the wired program and a browser for it (web_client.py)."""
    return web_factory(paths)


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Iterator[NextVersion]:
    """The next version's migration, installed while the test runs (next_version.py)."""
    installed = NextVersion(monkeypatch)
    try:
        yield installed
    finally:
        installed.remove()
