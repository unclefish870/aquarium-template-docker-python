"""Sharding and score aggregation for Python mutation testing with mutmut (QUA-11).

Full Python mutation runs (`scripts/gates mutation --all`) test nearly ten thousand mutants.
Splitting them across parallel CI jobs (`--part python-K/N`) keeps each container's runtime
short and `/dev/shm` fresh, while `score` combines all shard reports against the exact global
threshold (`caught / checked >= minimum`).
"""

import argparse
import json
import re
import sys
import tomllib
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Exact status mapping of mutmut (`status_by_exit_code`), kept stdlib-only so `score` runs directly
# on CI runners without launching the dev container; a unit test compares it with mutmut's own.
_STATUS_BY_EXIT_CODE: dict[int | None, str] = {
    1: "killed",
    3: "killed",
    0: "survived",
    5: "no tests",
    2: "check was interrupted by user",
    None: "not checked",
    33: "no tests",
    34: "skipped",
    35: "suspicious",
    36: "timeout",
    37: "caught by type check",
    -24: "timeout",
    24: "timeout",
    152: "timeout",
    255: "timeout",
    -11: "segfault",
    -9: "segfault",
}
_CAUGHT_STATES = frozenset({"killed", "timeout", "segfault", "caught by type check"})
_UNCHECKED_STATES = frozenset({"not checked", "skipped"})


def parse_shard(spec: str) -> tuple[int, int]:
    """Parses a `K/N` shard specification (1-based index `K` of `N` shards)."""
    match = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", spec)
    if not match:
        raise ValueError(f"invalid shard {spec!r}: expected K/N (for example 1/4)")
    index, total = int(match[1]), int(match[2])
    if index > total:
        raise ValueError(f"invalid shard {spec!r}: shard index exceeds shard count")
    return index, total


def _expand_mutmut_glob(root: Path, pattern: str) -> set[Path]:
    """Expands one `only_mutate` / `do_not_mutate` pattern the way mutmut walks `src/`."""
    cleaned = pattern.rstrip("/")
    if cleaned.endswith("/*"):
        base_glob = cleaned[:-2]
        matched: set[Path] = set()
        for folder in root.glob(base_glob):
            if folder.is_dir():
                matched.update(p for p in folder.rglob("*.py") if p.is_file())
        return matched
    return {p for p in root.glob(cleaned) if p.is_file() and p.suffix == ".py"}


def mutated_files(root: Path = ROOT) -> list[Path]:
    """Every Python source file mutmut mutates according to `[tool.mutmut]` in `pyproject.toml`."""
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    only_mutate: list[str] = list(config.get("only_mutate", []))
    do_not_mutate: list[str] = list(config.get("do_not_mutate", []))
    included: set[Path] = set()
    for pattern in only_mutate:
        included.update(_expand_mutmut_glob(root, pattern))
    excluded: set[Path] = set()
    for pattern in do_not_mutate:
        excluded.update(_expand_mutmut_glob(root, pattern))
    return sorted(included - excluded)


# Kernel modules are exercised by tests from every module, so each mutant runs many more tests.
# `app/kernel/background.py` and `app/kernel/paths.py` are split across exhaustive, disjoint mutmut
# mangled-name globs so their slow thread/timer and path mutants run in parallel across separate
# shards instead of timing out a single job; backup use-case files are weighted higher so heavy
# snapshot/restore tests do not stack in one shard.
_KERNEL_WEIGHT = 8
_HEAVY_USE_CASE_WEIGHT = 4
_SLOW_KERNEL_WEIGHTS: dict[str, int] = {
    "app/kernel/background.py": 56,
    "app/kernel/paths.py": 20,
}
_FILE_PARTITIONS: dict[str, tuple[tuple[str, float], ...]] = {
    "app/kernel/background.py": (
        ("x_*", 0.02),
        ("xǁ[A-M]*ǁ__*", 0.24),
        ("xǁ[!A-M]*ǁ__*", 0.14),
        ("xǁ*ǁ_[!_]*", 0.26),
        ("xǁ*ǁ[a-m]*", 0.18),
        ("xǁ*ǁ[!_a-m]*", 0.16),
    ),
    "app/kernel/paths.py": (
        ("x_*", 0.60),
        ("xǁ*", 0.40),
    ),
}


def module_globs(module: str) -> list[str]:
    """The mutmut filter globs of every mutant of `module` (dotted, below `src/`).

    mutmut names a package's own mutants without `.__init__`: `app.kernel.x_name__mutmut_1` for
    `src/app/kernel/__init__.py`, so a glob `app.kernel.__init__.*` would match none of them.
    """
    if module.endswith(".__init__"):
        package = module.removesuffix(".__init__")
        return [f"{package}.x_*", f"{package}.xǁ*"]
    return [f"{module}.*"]


def _file_units(root: Path, path: Path) -> list[tuple[str, int]]:
    """Mutmut filter glob(s) and estimated relative mutation cost(s) for `path`."""
    size = path.stat().st_size
    rel = path.relative_to(root / "src").as_posix()
    module = rel.removesuffix(".py").replace("/", ".")
    if module.endswith(".__init__"):
        globs = module_globs(module)
        return [(glob, max(1, size // len(globs))) for glob in globs]
    if rel in _FILE_PARTITIONS:
        total = size * _SLOW_KERNEL_WEIGHTS[rel]
        return [
            (f"{module}.{suffix}", max(1, int(total * share)))
            for suffix, share in _FILE_PARTITIONS[rel]
        ]
    if rel in _SLOW_KERNEL_WEIGHTS:
        return [(f"{module}.*", size * _SLOW_KERNEL_WEIGHTS[rel])]
    if rel.startswith("app/kernel/"):
        return [(f"{module}.*", size * _KERNEL_WEIGHT)]
    if rel.startswith("app/modules/backup/application/use_cases/"):
        return [(f"{module}.*", size * _HEAVY_USE_CASE_WEIGHT)]
    return [(f"{module}.*", size)]


def shard_globs(root: Path, index: int, total: int) -> list[str]:
    """Deterministic cost-balanced slice `index` (1-based) of `total` mutmut filter globs."""
    sized = sorted(
        (unit for path in mutated_files(root) for unit in _file_units(root, path)),
        key=lambda item: (-item[1], item[0]),
    )
    buckets: list[list[str]] = [[] for _ in range(total)]
    loads = [0] * total
    for glob, weight in sized:
        lightest = min(range(total), key=lambda i: (loads[i], i))
        buckets[lightest].append(glob)
        loads[lightest] += weight
    return sorted(buckets[index - 1])


def _status(code: int | None) -> str:
    return _STATUS_BY_EXIT_CODE.get(code, "suspicious")


@dataclass(frozen=True)
class Summary:
    """Aggregated counts from one or more mutmut `.py.meta` runs."""

    checked: int
    caught: int
    counts: dict[str, int]
    suspicious_codes: dict[str, int]

    def to_json(self) -> dict[str, object]:
        """Serializes the summary for a CI shard artifact."""
        return {
            "checked": self.checked,
            "caught": self.caught,
            "counts": self.counts,
            "suspicious_codes": self.suspicious_codes,
        }


def collect_meta(mutants_dir: Path) -> Summary:
    """Reads every `*.py.meta` under `mutants_dir` into counts and exact suspicious exit codes."""
    counts: dict[str, int] = {}
    suspicious_codes: dict[str, int] = {}
    for meta in sorted(mutants_dir.rglob("*.py.meta")):
        for code in json.loads(meta.read_text(encoding="utf-8"))["exit_code_by_key"].values():
            state = _status(code)
            counts[state] = counts.get(state, 0) + 1
            if state == "suspicious":
                key = str(code)
                suspicious_codes[key] = suspicious_codes.get(key, 0) + 1
    checked = sum(n for state, n in counts.items() if state not in _UNCHECKED_STATES)
    caught = sum(counts.get(state, 0) for state in _CAUGHT_STATES)
    return Summary(
        checked=checked,
        caught=caught,
        counts=counts,
        suspicious_codes=suspicious_codes,
    )


def _print_breakdown(summary: Summary) -> None:
    parts = ", ".join(f"{k}={v}" for k, v in sorted(summary.counts.items()))
    sys.stdout.write(f"mutmut breakdown: {parts}\n")
    if summary.suspicious_codes:
        codes = ", ".join(f"{k}:{v}" for k, v in sorted(summary.suspicious_codes.items()))
        sys.stderr.write(f"mutmut suspicious exit codes: {codes}\n")


def _print_log_tail(log_path: Path | None) -> None:
    if log_path is None or not log_path.is_file():
        return
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    highlights = [
        line
        for line in lines
        if any(k in line for k in ("FAILED ", "ERROR ", "failed to collect stats"))
    ]
    if highlights:
        sys.stderr.write("".join(highlights[-20:]))
    sys.stderr.write("".join(lines[-40:]))


def summarize(
    mutants_dir: Path,
    minimum: float,
    *,
    report: Path | None = None,
    log_path: Path | None = None,
) -> int:
    """Evaluates `mutants_dir`; writes a shard report if given, or enforces `minimum` directly."""
    summary = collect_meta(mutants_dir)
    if not summary.counts:
        sys.stderr.write("no mutants: check only_mutate in pyproject.toml\n")
        _print_log_tail(log_path)
        return 2
    if summary.checked == 0:
        sys.stderr.write("no mutant was checked: the unmutated test run in mutants/ failed\n")
        _print_log_tail(log_path)
        return 2
    score = 100.0 * summary.caught / summary.checked
    sys.stdout.write(f"{summary.caught} of {summary.checked} mutants killed ({score:.1f}%)\n")
    _print_breakdown(summary)
    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(summary.to_json(), indent=2) + "\n", encoding="utf-8")
        return 0
    return 0 if score >= minimum else 1


def combine_reports(reports: Collection[Path], minimum: float) -> int:
    """Combines shard JSON reports and enforces the exact global Python mutation score."""
    if not reports:
        sys.stderr.write("python_mutation: score requires at least one JSON report\n")
        return 2
    checked = 0
    caught = 0
    counts: dict[str, int] = {}
    suspicious_codes: dict[str, int] = {}
    for path in sorted(reports):
        data = json.loads(path.read_text(encoding="utf-8"))
        checked += int(data["checked"])
        caught += int(data["caught"])
        for state, num in data.get("counts", {}).items():
            counts[str(state)] = counts.get(str(state), 0) + int(num)
        for code, num in data.get("suspicious_codes", {}).items():
            suspicious_codes[str(code)] = suspicious_codes.get(str(code), 0) + int(num)
    if checked == 0:
        sys.stderr.write("python_mutation: no checked mutants across shard reports\n")
        return 2
    score = 100.0 * caught / checked
    sys.stdout.write(
        f"Python mutation score: {caught} of {checked} mutants killed "
        f"({score:.2f}%, minimum {minimum:.1f}%)\n"
    )
    _print_breakdown(Summary(checked, caught, counts, suspicious_codes))
    return 0 if score >= minimum else 1


def main(arguments: Sequence[str] | None = None) -> int:
    """CLI entry point for `shard`, `summarize`, and `score`."""
    parser = argparse.ArgumentParser(description="Python mutmut sharding and score aggregation.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_shard = sub.add_parser("shard", help="Print mutmut module globs for shard K/N")
    p_shard.add_argument("spec", help="Shard K/N (for example 1/4)")
    p_shard.add_argument("--root", type=Path, default=ROOT)

    p_sum = sub.add_parser("summarize", help="Summarize mutants/*.py.meta and write optional JSON")
    p_sum.add_argument("minimum", type=float)
    p_sum.add_argument("--mutants-dir", type=Path, default=Path("mutants"))
    p_sum.add_argument("--report", type=Path)
    p_sum.add_argument("--log", type=Path, default=Path("mutants.log"))

    p_score = sub.add_parser("score", help="Combine shard JSON reports and enforce minimum score")
    p_score.add_argument("--minimum", type=float, default=80.0)
    p_score.add_argument("reports", nargs="+", type=Path)

    options = parser.parse_args(arguments)
    if options.command == "shard":
        index, total = parse_shard(options.spec)
        for glob in shard_globs(options.root, index, total):
            sys.stdout.write(f"{glob}\n")
        return 0
    if options.command == "summarize":
        return summarize(
            options.mutants_dir,
            options.minimum,
            report=options.report,
            log_path=options.log,
        )
    return combine_reports(options.reports, options.minimum)


if __name__ == "__main__":
    raise SystemExit(main())
