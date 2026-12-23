"""scripts/vue.py: serve ends with the dev server; the npm audit with its exceptions (SEC-13)."""

import argparse
import datetime
import json
import subprocess
import tomllib
from pathlib import Path

# Any (QUA-02): npm's JSON audit report and its exception list.
from typing import Any

import pytest

import vue
from conftest import ROOT


class _Serve:
    """A `serve` that ignores SIGTERM: waiting for it runs out until it is killed."""

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        self.killed = False
        self.signals: list[int] = []

    def poll(self) -> int | None:
        return -9 if self.killed else None

    def send_signal(self, number: int) -> None:
        self.signals.append(number)

    def wait(self, timeout: float | None = None) -> int:
        if not self.killed:
            raise subprocess.TimeoutExpired("serve", timeout or 0)
        return -9

    def kill(self) -> None:
        self.killed = True


def test_a_serve_that_does_not_stop_is_killed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    started: list[_Serve] = []

    def popen(*args: object, **kwargs: object) -> _Serve:
        started.append(_Serve(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(
        subprocess, "run", lambda *_args, **_kwargs: subprocess.CompletedProcess([], 0)
    )
    assert vue.dev(tmp_path) == 0
    assert started[0].signals
    assert started[0].killed


TODAY = datetime.date(2026, 10, 29)
DEEPMERGE = "GHSA-gcqx-w48m-w2h4"


def _report(severity: str = "low", advisory: str = DEEPMERGE) -> dict[str, Any]:
    """An `npm audit --json` report as npm 11 writes it: the advisory and what it comes through."""
    return {
        "auditReportVersion": 2,
        "vulnerabilities": {
            "deepmerge": {
                "severity": severity,
                "via": [
                    {
                        "name": "deepmerge",
                        "url": f"https://github.com/advisories/{advisory}",
                        "severity": severity,
                        "title": "prototype poisoning",
                    }
                ],
            },
            "workbox-build": {"severity": severity, "via": ["@rollup/plugin-node-resolve"]},
        },
    }


def _exception(review: datetime.date = TODAY) -> dict[str, Any]:
    return {"id": DEEPMERGE, "package": "deepmerge", "reason": "build only", "review": review}


def test_an_advisory_counts_once_with_its_id_whatever_it_comes_through() -> None:
    assert vue.advisories(_report()) == {DEEPMERGE: ("deepmerge", "low", "prototype poisoning")}


@pytest.mark.parametrize("shipped", [set(), {DEEPMERGE}])
def test_a_low_advisory_with_an_exception_until_its_review_date_passes(shipped: set[str]) -> None:
    assert vue.audit_problems(_report(), [_exception()], TODAY, shipped) == []


def test_an_advisory_without_an_exception_fails() -> None:
    other = "GHSA-aaaa-bbbb-cccc"
    problems = vue.audit_problems(_report(advisory=other), [], TODAY, set())
    assert problems == [f"{other} (deepmerge, low): prototype poisoning"]


def test_a_moderate_advisory_passes_only_in_a_package_of_development_and_build() -> None:
    assert vue.audit_problems(_report("moderate"), [_exception()], TODAY, set()) == []
    problems = vue.audit_problems(_report("moderate"), [_exception()], TODAY, {DEEPMERGE})
    assert problems == [
        f"{DEEPMERGE} (deepmerge) is moderate in a shipped package; an exception covers only low"
        " there"
    ]


@pytest.mark.parametrize("package", ["workbox-precaching", *sorted(vue.BUNDLED)])
def test_a_moderate_advisory_in_a_development_package_the_browser_gets_counts_as_shipped(
    package: str,
) -> None:
    report = _report("moderate")
    report["vulnerabilities"]["deepmerge"]["via"][0]["name"] = package
    exception = {**_exception(), "package": package}
    assert vue.audit_problems(report, [exception], TODAY, set()) == [
        f"{DEEPMERGE} ({package}) is moderate in a shipped package; an exception covers only low"
        " there"
    ]


def test_the_build_tool_of_workbox_stays_a_development_package() -> None:
    assert not vue.bundled("workbox-build")
    assert vue.bundled("workbox-routing")


def test_every_bundled_package_is_in_the_lock_as_a_development_package() -> None:
    """The list names packages that exist; one that left the lock would protect nothing."""
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    for package in vue.BUNDLED:
        assert lock["packages"][f"node_modules/{package}"].get("dev") is True, package


@pytest.mark.parametrize("severity", ["high", "critical"])
def test_an_exception_never_covers_more_than_moderate(severity: str) -> None:
    problems = vue.audit_problems(_report(severity), [_exception()], TODAY, set())
    assert problems == [
        f"{DEEPMERGE} (deepmerge) is {severity}; an exception covers at most moderate"
    ]


def test_an_exception_after_its_review_date_fails() -> None:
    late_exception = _exception(TODAY - datetime.timedelta(days=1))
    late = vue.audit_problems(_report(), [late_exception], TODAY, set())
    assert late == [f"{DEEPMERGE} (deepmerge): its review date 2026-10-28 has passed"]


def test_an_exception_npm_no_longer_reports_fails_so_that_the_list_stays_true() -> None:
    problems = vue.audit_problems({"vulnerabilities": {}}, [_exception()], TODAY, set())
    assert problems == [f"{DEEPMERGE}: no longer reported; remove its exception"]


@pytest.mark.parametrize(("in_shipped", "code"), [(False, 0), (True, 1)])
def test_the_audit_asks_npm_again_without_the_devdependencies(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, in_shipped: bool, code: int
) -> None:
    exceptions = tmp_path / "audit_exceptions.toml"
    exceptions.write_text(
        f'[[exception]]\nid = "{DEEPMERGE}"\npackage = "deepmerge"\nreason = "build only"\n'
        f"review = {TODAY + datetime.timedelta(days=365)}\n",
        encoding="utf-8",
    )
    asked: list[list[str]] = []

    def run(arguments: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        asked.append(arguments)
        omitted = "--omit=dev" in arguments
        report = {"vulnerabilities": {}} if omitted and not in_shipped else _report("moderate")
        return subprocess.CompletedProcess(arguments, 1, json.dumps(report), "")

    monkeypatch.setattr(subprocess, "run", run)
    assert vue.audit(tmp_path, exceptions) == code
    assert asked == [["npm", "audit", "--json"], ["npm", "audit", "--json", "--omit=dev"]]


def test_the_audit_fails_when_npm_gives_no_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def run(arguments: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(arguments, 1, '{"error": {"code": "ENOTFOUND"}}', "")

    monkeypatch.setattr(subprocess, "run", run)
    assert vue.audit(tmp_path, tmp_path / "unread.toml") == 1


def test_every_shipped_exception_names_its_reason_and_review_date() -> None:
    listed = tomllib.loads(vue.EXCEPTIONS.read_text(encoding="utf-8"))["exception"]
    for entry in listed:
        assert set(entry) == {"id", "package", "reason", "review"}, entry
        assert isinstance(entry["review"], datetime.date), entry
        assert entry["reason"].strip(), entry


def test_mutation_of_named_files_keeps_every_exclusion_of_the_configuration() -> None:
    """QUA-11: the mutation gate names the changed modules; what the configuration leaves out
    stays out, such as the generated client."""
    configured = json.loads((ROOT / "frontend" / vue.STRYKER_CONFIG).read_text())["mutate"]
    only = vue.mutated(ROOT / "frontend", ["src/app/jobs.ts", "src/api/generated.ts"])
    assert only[:2] == ["src/app/jobs.ts", "src/api/generated.ts"]
    assert only[2:] == [glob for glob in configured if glob.startswith("!")]
    assert "!src/api/generated.ts" in only


def test_mutation_shards_partition_every_configured_file_without_overlap(tmp_path: Path) -> None:
    """QUA-11: parallel CI frontend mutation shards cover 100% of mutated TS files once."""
    fe = tmp_path / "frontend"
    fe.mkdir()
    (fe / vue.STRYKER_CONFIG).write_text(
        (ROOT / "frontend" / vue.STRYKER_CONFIG).read_text(encoding="utf-8"), encoding="utf-8"
    )
    included = [f"src/app/mod{i}.ts" for i in range(6)]
    excluded = [
        "src/app/main.ts",
        "src/app/types.d.ts",
        "src/api/generated.ts",
        "src/workbench/demo.ts",
    ]
    for rel in [*included, *excluded]:
        path = fe / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("export const x = 1;\n", encoding="utf-8")

    shards = [vue.shard_files(fe, i, 4) for i in range(1, 5)]
    assert all(shards)
    combined = [path for shard in shards for path in shard]
    assert len(combined) == len(set(combined))
    assert sorted(combined) == sorted(included)


def test_mutation_shards_balance_heavy_files_across_shards(tmp_path: Path) -> None:
    """QUA-11: largest files are spread across different shards so no single CI runner times out."""
    fe = tmp_path / "frontend"
    fe.mkdir()
    (fe / vue.STRYKER_CONFIG).write_text(
        (ROOT / "frontend" / vue.STRYKER_CONFIG).read_text(encoding="utf-8"), encoding="utf-8"
    )
    sizes = {
        "src/app/heavy_a.ts": 4000,
        "src/app/heavy_b.ts": 3800,
        "src/app/light_1.ts": 200,
        "src/app/light_2.ts": 200,
        "src/app/light_3.ts": 200,
        "src/app/light_4.ts": 200,
    }
    for rel, size in sizes.items():
        path = fe / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x" * size, encoding="utf-8")

    shard1 = set(vue.shard_files(fe, 1, 2))
    shard2 = set(vue.shard_files(fe, 2, 2))
    assert ("src/app/heavy_a.ts" in shard1) != ("src/app/heavy_b.ts" in shard1)
    assert shard1 | shard2 == set(sizes)
    assert not (shard1 & shard2)


def test_parse_shard_validates_bounds() -> None:
    assert vue.parse_shard("1/4") == (1, 4)
    assert vue.parse_shard("4/4") == (4, 4)
    for bad in ("0/4", "5/4", "1", "a/b"):
        try:
            vue.parse_shard(bad)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {bad!r}")


def test_mutation_score_combines_shards_with_exact_stryker_formula(tmp_path: Path) -> None:
    """QUA-11: Killed+Timeout count as detected, Survived+NoCoverage as undetected."""
    r1 = tmp_path / "s1.json"
    r2 = tmp_path / "s2.json"
    r1.write_text(
        json.dumps(
            {
                "files": {
                    "src/a.ts": {
                        "mutants": [
                            {"status": "Killed"},
                            {"status": "Killed"},
                            {"status": "Timeout"},
                            {"status": "Ignored"},
                            {"status": "CompileError"},
                        ]
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    r2.write_text(
        json.dumps(
            {
                "files": {
                    "src/b.ts": {
                        "mutants": [
                            {"status": "Killed"},
                            {"status": "Survived"},
                        ]
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    # 4 detected (3 Killed + 1 Timeout) of 5 valid (4 + 1 Survived) = 80.0% -> passes 80% break
    assert vue.mutation_score([r1, r2], ROOT / "frontend") == 0
    r2.write_text(
        json.dumps(
            {
                "files": {
                    "src/b.ts": {
                        "mutants": [
                            {"status": "Survived"},
                            {"status": "NoCoverage"},
                        ]
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    # 3 of 5 valid = 60.0% -> fails 80% break
    assert vue.mutation_score([r1, r2], ROOT / "frontend") == 1


@pytest.mark.parametrize(
    ("gates", "kept"),
    [
        (None, True),
        ("", True),
        ('package = "standard"\n', True),
        ('package = "complete"\n', True),
        ('package = "light"\n', False),
    ],
)
def test_the_coverage_limits_hold_with_every_package_but_light(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, gates: str | None, kept: bool
) -> None:
    """QUA-10: the package `light` in gates.toml measures without a limit; all else keeps them."""
    monkeypatch.delenv("AQUARIUM_TEST_PACKAGE", raising=False)
    if gates is not None:
        (tmp_path / "config" / "build").mkdir(parents=True)
        (tmp_path / "config" / "build" / "gates.toml").write_text(gates, encoding="utf-8")
    test = argparse.Namespace(command="test", frontend=tmp_path / "frontend", out=None)

    assert vue.coverage_limits(tmp_path) is kept
    assert vue._passed_on(test) == ([] if kept else ["--", *vue.NO_COVERAGE_LIMITS])
    assert all(limit.endswith("=0") for limit in vue.NO_COVERAGE_LIMITS)
    # `scripts/gates verify --package <package>` names another one for its run.
    monkeypatch.setenv("AQUARIUM_TEST_PACKAGE", "standard" if gates and not kept else "light")
    assert vue.coverage_limits(tmp_path) is bool(gates and not kept)


def test_build_passes_its_folder_on_and_never_the_limits(tmp_path: Path) -> None:
    """QUA-10: only `test` hears of the coverage limits; `build --out` passes its folder on."""
    (tmp_path / "config" / "build").mkdir(parents=True)
    (tmp_path / "config" / "build" / "gates.toml").write_text(
        'package = "light"\n', encoding="utf-8"
    )
    build = argparse.Namespace(
        command="build", frontend=tmp_path / "frontend", out=tmp_path / "dist"
    )

    assert vue._passed_on(build) == ["--", "--outDir", str((tmp_path / "dist").resolve())]
