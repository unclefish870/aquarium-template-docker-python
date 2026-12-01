"""Shorter times in every process of the steady test's `serve` (test_steady_program.py).

Python imports `sitecustomize` when each interpreter starts; the test puts this folder first on the
`PYTHONPATH` of its `serve`, and every child inherits it, Granian's workers too. Nothing changes
unless `STEADY_SHORT` is set. Then, as each module below is imported, the times of the clean-up are
shortened: it runs every few seconds and keeps for seconds what it keeps for days, and the counted
bounds are small, so that a minute under load reaches the steady state the program holds for years
(DAT-17, LOG-09). A name that is no longer there fails the import loudly, never silently.
"""

import importlib.abc
import importlib.machinery
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta
from types import ModuleType

# Any (QUA-02): patches whatever the program's modules hold.
from typing import Any

# Seconds between two rounds of the clean-up, and how long it keeps answers by request ID.
UPKEEP_SECONDS = 3
KEEP_SECONDS = 10.0
# What the clean-up keeps, in days of the settings: a day lasts these seconds.
DAY_SECONDS = 15.0
# The bounds by number.
MOST = {"events": 300, "audit": 3000, "jobs": 15}


def _have(module: ModuleType, name: str) -> Any:
    if not hasattr(module, name):
        raise ImportError(f"steady test: {module.__name__}.{name} is gone, shorten its new name")
    return getattr(module, name)


def _days(seconds: float) -> float:
    return seconds / 24 / 3600


def _short(settings: Any) -> Any:
    log, jobs, transfer = settings.log, settings.jobs, settings.transfer
    return replace(
        settings,
        log=replace(
            log,
            events_keep_days=_days(DAY_SECONDS),
            audit_keep_days=_days(DAY_SECONDS),
            events_keep_max=MOST["events"],
            audit_keep_max=MOST["audit"],
        ),
        jobs=replace(
            jobs,
            keep_days=_days(DAY_SECONDS),
            keep_max=MOST["jobs"],
            output_keep_days=_days(DAY_SECONDS / 2),
        ),
        transfer=replace(transfer, unfinished_hours=DAY_SECONDS / 3600),
    )


def _processes(module: ModuleType) -> None:
    _have(module, "UPKEEP_SECONDS")
    setattr(module, "UPKEEP_SECONDS", UPKEEP_SECONDS)  # noqa: B010 - a name mypy cannot see


def _request_ids(module: ModuleType) -> None:
    _have(module, "KEEP")
    setattr(module, "KEEP", timedelta(seconds=KEEP_SECONDS))  # noqa: B010 - as above


def _bootstrap(module: ModuleType) -> None:
    for name in ("_clean_up", "_transfer"):
        made = _have(module, name)

        def shortened(
            parts: Any, *args: Any, _made: Callable[..., Any] = made, **kwargs: Any
        ) -> Any:
            _main()
            return _made(replace(parts, settings=_short(parts.settings)), *args, **kwargs)

        setattr(module, name, shortened)


def _main() -> None:
    """The worker process runs `python -m app.processes`: its module is `__main__`, which runpy
    runs without the import above. Its interval is shortened here, once the module ran and wires
    the program, before the first round waits."""
    main = sys.modules.get("__main__")
    spec = getattr(main, "__spec__", None)
    if main is not None and spec is not None and spec.name == "app.processes":
        _processes(main)


SHORTEN: dict[str, Callable[[ModuleType], None]] = {
    "app.processes": _processes,
    "app.platform.request_ids": _request_ids,
    "app.bootstrap": _bootstrap,
}


class _Shortening(importlib.abc.MetaPathFinder):
    """Finds the modules above as usual and shortens their times once they ran."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname not in SHORTEN:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is None or spec.loader is None:
            return spec
        run = spec.loader.exec_module

        def exec_module(module: ModuleType) -> None:
            run(module)
            SHORTEN[fullname](module)

        spec.loader.exec_module = exec_module  # type: ignore[method-assign]  # the test replaces the method
        return spec


if os.environ.get("STEADY_SHORT"):
    sys.meta_path.insert(0, _Shortening())
