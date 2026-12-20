"""Python mutation sharding and score aggregation (scripts/python_mutation.py, QUA-11)."""

import json
from pathlib import Path

import pytest

import python_mutation
from conftest import ROOT


def test_parse_shard_validates_bounds() -> None:
    assert python_mutation.parse_shard("1/4") == (1, 4)
    assert python_mutation.parse_shard("4/4") == (4, 4)
    for bad in ("0/4", "5/4", "1", "a/b"):
        with pytest.raises(ValueError, match="invalid shard"):
            python_mutation.parse_shard(bad)


def test_mutated_files_matches_mutmut_configuration_exactly() -> None:
    """QUA-11: our shard walker discovers the exact same file set that mutmut mutates."""
    from mutmut.configuration import config  # noqa: PLC0415 - dev-container dependency

    mutmut_config = config()
    expected = sorted(
        p for p in (ROOT / "src").rglob("*.py") if mutmut_config.should_mutate(p.relative_to(ROOT))
    )
    assert python_mutation.mutated_files(ROOT) == expected


def test_shard_globs_partition_every_mutated_file_and_balance_size(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["src/app/kernel/*"]\n',
        encoding="utf-8",
    )
    sizes = {
        "src/app/kernel/heavy_a.py": 4000,
        "src/app/kernel/heavy_b.py": 3900,
        "src/app/kernel/light_1.py": 200,
        "src/app/kernel/light_2.py": 200,
        "src/app/kernel/sub/nested.py": 500,
    }
    for rel, size in sizes.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# " + "x" * size + "\n", encoding="utf-8")

    s1 = set(python_mutation.shard_globs(tmp_path, 1, 2))
    s2 = set(python_mutation.shard_globs(tmp_path, 2, 2))
    assert ("app.kernel.heavy_a.*" in s1) != ("app.kernel.heavy_b.*" in s1)
    assert not (s1 & s2)
    assert s1 | s2 == {
        "app.kernel.heavy_a.*",
        "app.kernel.heavy_b.*",
        "app.kernel.light_1.*",
        "app.kernel.light_2.*",
        "app.kernel.sub.nested.*",
    }


def test_shard_globs_weights_kernel_modules_heavier_than_module_files(tmp_path: Path) -> None:
    """QUA-11: kernel modules run tests from every module, so they are spread across shards."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["src/app/kernel/*", "src/app/modules/*/domain/*"]\n',
        encoding="utf-8",
    )
    files = {
        "src/app/kernel/k1.py": 500,
        "src/app/kernel/k2.py": 500,
        "src/app/modules/demo/domain/d1.py": 600,
        "src/app/modules/demo/domain/d2.py": 600,
    }
    for rel, size in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# " + "x" * size + "\n", encoding="utf-8")

    s1 = set(python_mutation.shard_globs(tmp_path, 1, 2))
    assert ("app.kernel.k1.*" in s1) != ("app.kernel.k2.*" in s1)


def test_background_and_paths_partitions_cover_every_mutant_exactly_once(tmp_path: Path) -> None:
    """QUA-11: method/kind globs split background.py and paths.py exhaustively and disjointly."""
    import fnmatch  # noqa: PLC0415 - test-only check

    from mutmut.mutation.file_mutation import mutate_file_contents  # noqa: PLC0415

    # Synthetic clean modules so the test also works when pytest runs inside mutmut's `mutants/`
    # directory where real `src/app/kernel/*.py` files are already rewritten with trampolines.
    bg_sample = (
        "def nudge(x: int) -> int:\n"
        "    return x + 1\n\n"
        "class Batches:\n"
        "    def __init__(self, n: int) -> None:\n"
        "        self.n = n + 1\n"
        "    def _run(self) -> int:\n"
        "        return self.n * 2\n"
        "    def _ready(self) -> bool:\n"
        "        return self.n > 0\n"
        "    def add(self, v: int) -> int:\n"
        "        return self.n + v\n"
        "    def stop(self) -> int:\n"
        "        return self.n - 1\n\n"
        "class Periodic:\n"
        "    def __init__(self, n: int) -> None:\n"
        "        self.n = n + 2\n"
        "    def start(self) -> int:\n"
        "        return 1 + 2\n"
    )
    paths_sample = (
        "def rack_cache_for(x: int) -> int:\n"
        "    return x + 1\n\n"
        "class AppPaths:\n"
        "    def container(self, n: int) -> int:\n"
        "        return n * 2\n"
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["src/app/kernel/*"]\n',
        encoding="utf-8",
    )
    kernel = tmp_path / "src" / "app" / "kernel"
    kernel.mkdir(parents=True)
    (kernel / "background.py").write_text(bg_sample, encoding="utf-8")
    (kernel / "paths.py").write_text(paths_sample, encoding="utf-8")

    shards = [python_mutation.shard_globs(tmp_path, i, 8) for i in range(1, 9)]
    for rel, mod, sample in (
        ("app/kernel/background.py", "app.kernel.background", bg_sample),
        ("app/kernel/paths.py", "app.kernel.paths", paths_sample),
    ):
        result = mutate_file_contents(rel, sample)
        assert result.mutant_names
        for name in result.mutant_names:
            full = f"{mod}.{name}"
            mangled = full.rsplit("__mutmut_", 1)[0]
            full_hits = [
                idx
                for idx, globs in enumerate(shards)
                if any(fnmatch.fnmatch(full, g) for g in globs)
            ]
            mangled_hits = [
                idx
                for idx, globs in enumerate(shards)
                if any(fnmatch.fnmatch(mangled, g) for g in globs)
            ]
            assert len(full_hits) == 1, f"{full} matched shards {full_hits}"
            assert full_hits == mangled_hits, f"{full}: full={full_hits} vs mangled={mangled_hits}"


def test_summarize_writes_shard_report_and_records_suspicious_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mutants = tmp_path / "mutants"
    mutants.mkdir()
    (mutants / "a.py.meta").write_text(
        json.dumps(
            {
                "exit_code_by_key": {
                    "m1": 1,
                    "m2": -24,
                    "m3": 0,
                    "m4": -7,
                    "m5": None,
                }
            }
        ),
        encoding="utf-8",
    )
    report = tmp_path / "shard.json"
    # Even below 80%, shard mode returns 0 so the global score job decides across all shards.
    assert python_mutation.summarize(mutants, 80.0, report=report) == 0
    saved = json.loads(report.read_text(encoding="utf-8"))
    assert saved["checked"] == 4
    assert saved["caught"] == 2
    assert saved["suspicious_codes"] == {"-7": 1}
    assert "-7:1" in capsys.readouterr().err


def test_combine_reports_enforces_exact_global_threshold(tmp_path: Path) -> None:
    r1 = tmp_path / "s1.json"
    r2 = tmp_path / "s2.json"
    r1.write_text(
        json.dumps({"checked": 10, "caught": 9, "counts": {"killed": 9, "survived": 1}}),
        encoding="utf-8",
    )
    r2.write_text(
        json.dumps({"checked": 10, "caught": 7, "counts": {"killed": 7, "survived": 3}}),
        encoding="utf-8",
    )
    # 16 / 20 = 80.0% -> passes
    assert python_mutation.combine_reports([r1, r2], 80.0) == 0
    # 16 / 20 < 81.0% -> fails
    assert python_mutation.combine_reports([r1, r2], 81.0) == 1


def test_the_status_table_is_mutmut_s_own() -> None:
    """QUA-11: the stdlib copy of mutmut's exit-code table must follow a mutmut update."""
    from mutmut.stats import status_by_exit_code  # noqa: PLC0415 - dev-container dependency

    assert dict(status_by_exit_code) == python_mutation._STATUS_BY_EXIT_CODE


def test_the_mutants_of_a_package_s_own_file_are_matched_once(tmp_path: Path) -> None:
    """QUA-11: mutmut names the mutants of `__init__.py` without `.__init__`; the globs follow."""
    import fnmatch  # noqa: PLC0415 - test-only check

    from mutmut.mutation.file_mutation import mutate_file_contents  # noqa: PLC0415
    from mutmut.utils.format_utils import get_mutant_name  # noqa: PLC0415

    sample = (
        "def nudge(x: int) -> int:\n"
        "    return x + 1\n\n"
        "class Batches:\n"
        "    def add(self, v: int) -> int:\n"
        "        return v * 2\n"
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["src/app/kernel/*"]\n', encoding="utf-8"
    )
    package = tmp_path / "src" / "app" / "kernel"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(sample, encoding="utf-8")
    (package / "clock.py").write_text(sample, encoding="utf-8")
    shards = [python_mutation.shard_globs(tmp_path, i, 2) for i in (1, 2)]
    for source in ("app/kernel/__init__.py", "app/kernel/clock.py"):
        names = mutate_file_contents(source, sample).mutant_names
        assert names
        for name in names:
            full = get_mutant_name(Path("src") / source, name)
            hits = [i for i, globs in enumerate(shards) for g in globs if fnmatch.fnmatch(full, g)]
            assert len(hits) == 1, f"{full} matched {hits}"
    globs = python_mutation.module_globs("app.kernel.__init__")
    assert globs == ["app.kernel.x_*", "app.kernel.xǁ*"]


def test_every_also_copy_file_has_its_parent_directory_in_mutants() -> None:
    """QUA-11: mutmut's copy2 fails on a single file whose parent directory was not copied first."""
    import tomllib  # noqa: PLC0415 - stdlib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    copied_dirs: set[Path] = {Path()}
    missing_parents: list[str] = []
    for entry in config.get("also_copy", []):
        rel = Path(entry)
        target = ROOT / rel
        if entry.endswith("/") or target.is_dir():
            for parent in (rel, *rel.parents):
                copied_dirs.add(parent)
        elif rel.parent not in copied_dirs:
            missing_parents.append(entry)
    assert missing_parents == []


def test_summarize_prints_log_when_mutmut_produced_no_mutants(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mutants = tmp_path / "mutants"
    mutants.mkdir()
    log = tmp_path / "mutants.log"
    log.write_text("Traceback:\nFileNotFoundError: missing\n", encoding="utf-8")
    assert python_mutation.summarize(mutants, 80.0, log_path=log) == 2
    err = capsys.readouterr().err
    assert "no mutants" in err
    assert "FileNotFoundError: missing" in err
