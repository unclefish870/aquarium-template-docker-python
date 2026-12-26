"""Unit tests for scripts/prune.py (BLK-03, BLK-05, SET-03, SET-04, SET-05, SET-11, REL-04)."""

import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

import prune
from blocks import ROOT

MINI_BLOCKS = """\
[core]
files = [
    "config/build/**",
    "config/frontend/i18n/en.json",
    "pyproject.toml",
    "frontend/package.json",
    "src/shared.py",
    "src/empty_after.py",
    "src/already_empty.py",
]
requirements = ["core-pkg", "shared-pkg"]
requirements_dev = ["pytest", "shared-dev"]
toolchain = ["ca-certificates", "gitleaks"]
npm = ["vue"]

[block.alpha]
kind = "asked"
about = "Alpha feature."
files = ["src/alpha/**"]
requirements = ["alpha-only", "shared-pkg", "moved-to-dev"]
requirements_dev = ["alpha-dev", "shared-dev"]
toolchain = ["oasdiff", "libzstd1"]
npm = ["swagger-ui-dist"]
package_keys = ["scarfSettings"]
texts = ["alpha", "shared.only_alpha"]
identifiers = ["AlphaThing"]

[block.beta]
kind = "asked"
requires = ["alpha"]
about = "Beta depends on alpha."
files = ["src/beta.py"]
requirements = ["beta-only"]
identifiers = ["BetaThing"]

[block.gamma]
kind = "by need"
about = "Gamma needs moved-to-dev in dev."
files = ["src/gamma.py"]
requirements_dev = ["moved-to-dev"]

[language.de]
files = ["config/frontend/i18n/de.json"]
npm = ["@zxcvbn-ts/language-de"]
texts = ["languages.de"]

[pointer.gemini]
files = ["GEMINI.md"]

[template_only]
files = ["tests/template/**"]
requirements_dev = ["skills-ref"]
"""

# Split so the repository's own marker check does not treat these fixture strings as live markers.
_M = "aquarium" + ":"

MINI_PYPROJECT = f"""\
[project]
name = "demo"
dependencies = [
    "core-pkg==1.0.0",
    "shared-pkg==1.0.0",
    "alpha-only==1.0.0",
    "beta-only==1.0.0",
    "moved-to-dev==1.0.0",
]

[dependency-groups]
dev = [
    "pytest==9.0.0",
    "shared-dev==1.0.0",
    "alpha-dev==1.0.0",
    "skills-ref==0.1.0",
]

[tool.uv]
# {_M}begin block alpha
override-dependencies = ["uvicorn; sys_platform == 'never'"]
# {_M}end block alpha

[tool.uv.sources]
alpha-only = {{ path = "toolchain/wheels/alpha.whl" }}
core-pkg = {{ path = "toolchain/wheels/core.whl" }}
"""

MINI_TARGETS = f"""\
[standards]
version = "1.0.0"
repository = "example/template"

[tools]
gitleaks = "8.30.1"
# {_M}begin block alpha
oasdiff = "1.39.0"
# {_M}end block alpha

[debian_packages]
runtime = ["ca-certificates", "libzstd1"]

[[file]]
name = "oasdiff_1.39.0_linux_amd64.tar.gz"
kind = "tool"
tool = "oasdiff"
arch = "x86_64"
sha256 = "aaaa"
size = 10
source = "https://example.org/oasdiff"
from = "source"

[[file]]
name = "gitleaks_8.30.1_linux_x64.tar.gz"
kind = "tool"
tool = "gitleaks"
arch = "x86_64"
sha256 = "bbbb"
size = 10
source = "https://example.org/gitleaks"
from = "source"

[[file]]
name = "debian_src.tar.xz"
kind = "source"
tool = "oasdiff"
arch = "any"
sha256 = "cccc"
size = 10
source = "https://example.org/src"
from = "sources"

[[file]]
name = "base_sbom.json"
kind = "sbom"
tool = "oasdiff"
arch = "any"
sha256 = "dddd"
size = 10
source = "https://example.org/sbom"
from = "sources"
"""

MINI_PACKAGE_JSON = {
    "name": "frontend",
    "dependencies": {
        "vue": "3.5.0",
        "swagger-ui-dist": "5.0.0",
        "@zxcvbn-ts/language-de": "4.0.0",
    },
    "devDependencies": {},
    "scarfSettings": {"enabled": False},
}

MINI_SHARED = f"""\
KEEP = 1
ALPHA = 2  # {_M}block alpha
# {_M}begin block beta
BETA = 3
# {_M}end block beta
LANGS = [
    "en",
    # {_M}begin language de
    "de",
    # {_M}end language de
]
TAIL = 4
"""

MINI_EMPTY_AFTER = f"""\
# {_M}begin block alpha
ONLY_ALPHA = True
# {_M}end block alpha
"""


def _write(root: Path, rel: str, content: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def _make_repo(root: Path) -> Path:
    _write(root, "config/build/blocks.toml", MINI_BLOCKS)
    _write(root, "config/build/targets.toml", MINI_TARGETS)
    _write(root, "pyproject.toml", MINI_PYPROJECT)
    _write(root, "frontend/package.json", json.dumps(MINI_PACKAGE_JSON, indent=2) + "\n")
    _write(
        root,
        "config/frontend/i18n/en.json",
        json.dumps(
            {
                "core": "ok",
                "alpha": {"title": "Alpha"},
                "shared": {"keep": "yes", "only_alpha": "gone"},
                "languages": {"en": "English", "de": "Deutsch"},
            },
            indent=2,
        )
        + "\n",
    )
    _write(root, "config/frontend/i18n/de.json", '{"core": "gut"}\n')
    _write(root, "src/shared.py", MINI_SHARED)
    _write(root, "src/empty_after.py", MINI_EMPTY_AFTER)
    _write(root, "src/already_empty.py", "")
    _write(root, "src/alpha/mod.py", "AlphaThing = 1\n")
    _write(root, "src/beta.py", "BetaThing = 1\n")
    _write(root, "src/gamma.py", "GAMMA = 1\n")
    _write(root, "GEMINI.md", "Read AGENTS.md.\n")
    _write(root, "tests/template/test_x.py", "assert True\n")
    # PLN-20: playground must never be touched, even if it mentions block markers.
    _write(root, "playground/spike/demo.py", f"X = 1  # {_M}block alpha\n")
    return root


def test_prune_removes_block_dependents_packages_targets_empty_files_and_keeps_sources(
    tmp_path: Path,
) -> None:
    repo = _make_repo(tmp_path / "proj")
    report = prune.prune_repository(
        repo,
        prune.Selection(
            blocks=frozenset({"alpha"}),
            languages=frozenset({"de"}),
            pointers=frozenset({"gemini"}),
            template_only=True,
        ),
        relock=False,
        regenerate_docs=False,
    )
    assert report.blocks == ["alpha", "beta"]
    assert report.orphans == []
    assert not (repo / "src/alpha/mod.py").exists()
    assert not (repo / "src/alpha").exists()
    assert not (repo / "src/beta.py").exists()
    assert not (repo / "config/frontend/i18n/de.json").exists()
    assert not (repo / "GEMINI.md").exists()
    assert not (repo / "tests/template/test_x.py").exists()
    # A file that becomes empty after markers go is deleted; an already-empty file stays.
    assert "src/empty_after.py" in report.emptied_files
    assert not (repo / "src/empty_after.py").exists()
    assert (repo / "src/already_empty.py").is_file()
    # PLN-20: playground is untouched.
    assert (repo / "playground/spike/demo.py").read_text(encoding="utf-8") == (
        f"X = 1  # {_M}block alpha\n"
    )

    shared = (repo / "src/shared.py").read_text(encoding="utf-8")
    assert "ALPHA" not in shared and "BETA" not in shared and '"de"' not in shared
    assert "KEEP = 1" in shared and "TAIL = 4" in shared

    en = json.loads((repo / "config/frontend/i18n/en.json").read_text(encoding="utf-8"))
    assert en == {"core": "ok", "shared": {"keep": "yes"}, "languages": {"en": "English"}}

    pyproject = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    rt_pins = {p.split("==")[0] for p in pyproject["project"]["dependencies"]}
    dev_pins = {p.split("==")[0] for p in pyproject["dependency-groups"]["dev"]}
    assert rt_pins == {"core-pkg", "shared-pkg"}
    assert dev_pins == {"pytest", "shared-dev", "moved-to-dev"}
    assert "override-dependencies" not in pyproject["tool"]["uv"]
    assert list(pyproject["tool"]["uv"]["sources"]) == ["core-pkg"]

    pkg = json.loads((repo / "frontend/package.json").read_text(encoding="utf-8"))
    assert list(pkg["dependencies"]) == ["vue"]
    assert "scarfSettings" not in pkg

    targets = tomllib.loads((repo / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert "oasdiff" not in targets["tools"]
    assert targets["debian_packages"]["runtime"] == ["ca-certificates"]
    # oasdiff tool entry removed; REL-04 source & sbom entries preserved!
    file_kinds = {(f["kind"], f["name"]) for f in targets["file"]}
    assert ("tool", "oasdiff_1.39.0_linux_amd64.tar.gz") not in file_kinds
    assert ("tool", "gitleaks_8.30.1_linux_x64.tar.gz") in file_kinds
    assert ("source", "debian_src.tar.xz") in file_kinds
    assert ("sbom", "base_sbom.json") in file_kinds


def test_dry_run_leaves_repository_untouched(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "proj")
    before = (repo / "src/shared.py").read_text(encoding="utf-8")
    report = prune.prune_repository(
        repo, prune.Selection(blocks=frozenset({"alpha"})), dry_run=True, relock=False
    )
    assert "src/alpha/mod.py" in report.removed_files
    assert "src/empty_after.py" in report.emptied_files
    assert (repo / "src/alpha/mod.py").is_file()
    assert (repo / "src/empty_after.py").is_file()
    assert (repo / "src/shared.py").read_text(encoding="utf-8") == before


def test_prune_reports_orphan_identifiers_left_in_core(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "proj")
    _write(repo, "src/shared.py", MINI_SHARED + "LEAK = AlphaThing\n")
    report = prune.prune_repository(
        repo,
        prune.Selection(blocks=frozenset({"alpha"})),
        relock=False,
        regenerate_docs=False,
    )
    assert any("AlphaThing" in item for item in report.orphans)


@pytest.mark.texts
def test_restore_roundtrip_brings_back_files_markers_packages_targets_and_texts(
    tmp_path: Path,
) -> None:
    template = _make_repo(tmp_path / "template")
    project = tmp_path / "project"
    shutil.copytree(template, project)

    prune.prune_repository(
        project,
        prune.Selection(
            blocks=frozenset({"alpha"}),
            languages=frozenset({"de"}),
            pointers=frozenset({"gemini"}),
        ),
        relock=False,
        regenerate_docs=False,
    )
    # Restoring beta automatically brings back its required block alpha too.
    restored = prune.restore_repository(
        project,
        prune.Selection(
            blocks=frozenset({"beta"}),
            languages=frozenset({"de"}),
            pointers=frozenset({"gemini"}),
        ),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert restored.blocks == ["alpha", "beta"]
    assert restored.manual_hunks == []
    assert (project / "src/alpha/mod.py").is_file()
    assert (project / "src/beta.py").is_file()
    assert (project / "src/empty_after.py").is_file()
    assert (project / "config/frontend/i18n/de.json").is_file()
    assert (project / "GEMINI.md").is_file()
    assert (project / "playground/spike/demo.py").is_file()

    shared = (project / "src/shared.py").read_text(encoding="utf-8")
    assert "ALPHA = 2" in shared and "BETA = 3" in shared and '"de"' in shared

    pyproject = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    rt_pins = {p.split("==")[0] for p in pyproject["project"]["dependencies"]}
    assert {"alpha-only", "beta-only", "moved-to-dev"} <= rt_pins
    assert "override-dependencies" in pyproject["tool"]["uv"]
    assert "alpha-only" in pyproject["tool"]["uv"]["sources"]

    pkg = json.loads((project / "frontend/package.json").read_text(encoding="utf-8"))
    assert {"swagger-ui-dist", "@zxcvbn-ts/language-de"} <= set(pkg["dependencies"])
    assert pkg["scarfSettings"] == {"enabled": False}

    targets = tomllib.loads((project / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert targets["tools"]["oasdiff"] == "1.39.0"
    assert "libzstd1" in targets["debian_packages"]["runtime"]
    assert any(f["name"] == "oasdiff_1.39.0_linux_amd64.tar.gz" for f in targets["file"])

    en = json.loads((project / "config/frontend/i18n/en.json").read_text(encoding="utf-8"))
    assert en["alpha"] == {"title": "Alpha"}
    assert en["shared"]["only_alpha"] == "gone"
    assert en["languages"]["de"] == "Deutsch"


def test_restore_refuses_different_template_version(tmp_path: Path) -> None:
    template = _make_repo(tmp_path / "template")
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"beta"})), relock=False, regenerate_docs=False
    )
    targets = template / "config/build/targets.toml"
    targets.write_text(
        targets.read_text(encoding="utf-8").replace('version = "1.0.0"', 'version = "2.0.0"'),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="version mismatch"):
        prune.restore_repository(
            project,
            prune.Selection(blocks=frozenset({"beta"})),
            source=template,
            relock=False,
            regenerate_docs=False,
        )


@pytest.mark.texts
def test_restore_reports_manual_hunks_when_project_file_diverged(tmp_path: Path) -> None:
    template = _make_repo(tmp_path / "template")
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"beta"})), relock=False, regenerate_docs=False
    )
    _write(project, "src/shared.py", "COMPLETELY_REWRITTEN = True\n")
    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"beta"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert any("src/shared.py" in hunk for hunk in restored.manual_hunks)
    assert (project / "src/shared.py").read_text(
        encoding="utf-8"
    ) == "COMPLETELY_REWRITTEN = True\n"


def test_cli_returns_expected_exit_codes(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "proj")
    assert prune.main(["--root", str(repo)]) == 2
    assert prune.main(["--root", str(repo), "nonexistent"]) == 1
    assert prune.main(["--root", str(repo), "--dry-run", "--no-lock", "beta"]) == 0


@pytest.mark.texts
def test_restore_leaves_out_a_file_whose_own_block_is_still_removed(tmp_path: Path) -> None:
    """BLK-05: a file of gamma with a marker of alpha stays away while gamma is removed."""
    template = _make_repo(tmp_path / "template")
    _write(template, "src/gamma_alpha.py", f"GAMMA = 1\nA = 1  # {_M}block alpha\n")
    blocks = template / "config/build/blocks.toml"
    blocks.write_text(
        blocks.read_text(encoding="utf-8").replace(
            'files = ["src/gamma.py"]', 'files = ["src/gamma.py", "src/gamma_alpha.py"]'
        ),
        encoding="utf-8",
    )
    project = tmp_path / "project"
    shutil.copytree(template, project)
    selection = prune.Selection(blocks=frozenset({"alpha", "gamma"}))
    prune.prune_repository(project, selection, relock=False, regenerate_docs=False)
    assert not (project / "src/gamma_alpha.py").exists()

    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert restored.kept_away == ["src/gamma_alpha.py"]
    assert not (project / "src/gamma_alpha.py").exists()
    assert (project / "src/empty_after.py").is_file()  # a core file emptied by the markers


@pytest.mark.texts
def test_restore_is_the_exact_reverse_of_prune(tmp_path: Path) -> None:
    """BLK-05: no package twice, the texts in their place, the JSON as it was."""
    template = _make_repo(tmp_path / "template")
    package = json.loads((template / "frontend/package.json").read_text(encoding="utf-8"))
    package["description"] = "Grüße"
    _write(
        template, "frontend/package.json", json.dumps(package, indent=2, ensure_ascii=False) + "\n"
    )
    project = tmp_path / "project"
    shutil.copytree(template, project)
    selection = prune.Selection(blocks=frozenset({"alpha", "beta"}))
    prune.prune_repository(project, selection, relock=False, regenerate_docs=False)
    pyproject = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    assert any(pin.startswith("moved-to-dev") for pin in pyproject["dependency-groups"]["dev"])

    prune.restore_repository(
        project, selection, source=template, relock=False, regenerate_docs=False
    )
    pyproject = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    assert not any(pin.startswith("moved-to-dev") for pin in pyproject["dependency-groups"]["dev"])
    assert any(pin.startswith("moved-to-dev") for pin in pyproject["project"]["dependencies"])
    for name in ("config/frontend/i18n/en.json", "frontend/package.json"):
        assert (project / name).read_text(encoding="utf-8") == (template / name).read_text(
            encoding="utf-8"
        ), name


def test_restore_refuses_a_source_with_other_skill_checksums(tmp_path: Path) -> None:
    """BLK-05: the version alone does not bind the source, the skill's checksums do."""
    template = _make_repo(tmp_path / "template")
    _write(template, ".agents/skills/aquarium-main/SHA256SUMS", "aaaa  SKILL.md\n")
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"beta"})), relock=False, regenerate_docs=False
    )
    _write(template, ".agents/skills/aquarium-main/SHA256SUMS", "bbbb  SKILL.md\n")
    with pytest.raises(ValueError, match="SHA256SUMS differs"):
        prune.restore_repository(
            project,
            prune.Selection(blocks=frozenset({"beta"})),
            source=template,
            relock=False,
            regenerate_docs=False,
        )


def test_prune_never_writes_through_a_link(tmp_path: Path) -> None:
    """A link may lead out of the repository; prune leaves it and its target alone."""
    outside = tmp_path / "outside.py"
    outside.write_text(f"X = 1  # {_M}block alpha\n", encoding="utf-8")
    repo = _make_repo(tmp_path / "proj")
    (repo / "src" / "linked.py").symlink_to(outside)
    prune.prune_repository(
        repo, prune.Selection(blocks=frozenset({"alpha"})), relock=False, regenerate_docs=False
    )
    assert outside.read_text(encoding="utf-8") == f"X = 1  # {_M}block alpha\n"


@pytest.mark.skipif(
    shutil.which("ruff") is None or shutil.which("biome") is None,
    reason="ruff and Biome come with the dev container",
)
def test_tidy_formats_the_changed_files_as_the_project_s_checks_expect(tmp_path: Path) -> None:
    """SET-03: what removing marked lines leaves behind passes the project's ruff and Biome."""
    shutil.copy2(ROOT / "biome.json", tmp_path / "biome.json")
    _write(tmp_path, "pyproject.toml", "[tool.ruff]\nline-length = 100\n")
    left = {
        "src/left.py": "import sys\n\nimport os\n\n\n\nX = os.sep + sys.platform\n",
        "frontend/src/left.ts": 'export const commands = [\n  "editPassword",\n  "set",\n];\n',
        "frontend/package-lock.json": '{"a":1}\n',
        "frontend/src/Left.vue": "<template><p/></template>\n",
    }
    for name, content in left.items():
        _write(tmp_path, name, content)
    prune.tidy(tmp_path, list(left))
    assert {name: (tmp_path / name).read_text(encoding="utf-8") for name in left} == left | {
        "src/left.py": "import os\nimport sys\n\nX = os.sep + sys.platform\n",
        "frontend/src/left.ts": 'export const commands = ["editPassword", "set"];\n',
    }


def test_tidy_leaves_files_alone_without_the_project_s_configuration(tmp_path: Path) -> None:
    """Without `[tool.ruff]` and `biome.json` there is nothing to format the files after."""
    left = {
        "src/left.py": "import sys\n\nimport os\n",
        "frontend/src/left.ts": "export const values = [\n  1,\n];\n",
    }
    for name, content in left.items():
        _write(tmp_path, name, content)
    prune.tidy(tmp_path, list(left))
    assert {name: (tmp_path / name).read_text(encoding="utf-8") for name in left} == left


def test_a_source_outside_the_project_reaches_the_dev_container(tmp_path: Path) -> None:
    """BLK-05: `--from ../template` is mounted by scripts/dev, which knows the caller's folder."""
    scripts, elsewhere = tmp_path / "project" / "scripts", tmp_path / "elsewhere"
    elsewhere.mkdir()
    _write(scripts, "prune", (ROOT / "scripts" / "prune").read_text(encoding="utf-8"))
    _write(scripts, "dev", '#!/bin/sh\necho "$PWD" "$@"\n')
    (scripts / "dev").chmod(0o755)
    env = {name: value for name, value in os.environ.items() if name != "AQUARIUM_DEV_CONTAINER"}
    done = subprocess.run(  # noqa: S603 - the script under test
        ["bash", str(scripts / "prune"), "--restore", "alpha", "--from", "../template"],  # noqa: S607 - bash from PATH
        cwd=elsewhere,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    called = "--paths python3 scripts/prune.py --restore alpha --from ../template"
    assert done.stdout == f"{elsewhere} {called}\n"


def test_from_without_restore_is_refused(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "proj")
    assert prune.main(["--root", str(repo), "--from", str(repo), "beta"]) == 2


def _with_skills(root: Path) -> Path:
    """The mini repository with skills; block alpha owns `aquarium-alpha`; each has a pointer."""
    blocks = root / "config/build/blocks.toml"
    blocks.write_text(
        blocks.read_text(encoding="utf-8").replace(
            'files = ["src/alpha/**"]',
            'files = ["src/alpha/**", ".agents/skills/aquarium-alpha/**"]',
        )
        + '\n[pointer.claude]\nfiles = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]\n',
        encoding="utf-8",
    )
    for skill in ("aquarium-main", "aquarium-alpha"):
        _write(root, f".agents/skills/{skill}/SKILL.md", f"# {skill}\n")
        _write(root, f".agents/skills/{skill}/references/guide.md", "Guide.\n")
        _write(root, f".claude/skills/{skill}/SKILL.md", f"# {skill} (pointer)\n")
    _write(root, "CLAUDE.md", "Read AGENTS.md.\n")
    return root


def test_a_block_s_skill_goes_with_the_block_and_takes_its_pointer_along(tmp_path: Path) -> None:
    """BLK-03: the skill of a pruned block leaves nothing behind, not its pointer for Claude."""
    repo = _with_skills(_make_repo(tmp_path / "proj"))
    selection = prune.Selection(blocks=frozenset({"alpha"}))
    preview = prune.prune_repository(repo, selection, dry_run=True)
    assert {
        ".agents/skills/aquarium-alpha/SKILL.md",
        ".agents/skills/aquarium-alpha/references/guide.md",
        ".claude/skills/aquarium-alpha/SKILL.md",
    } <= set(preview.removed_files)
    assert (repo / ".claude/skills/aquarium-alpha/SKILL.md").is_file()  # a dry run changes nothing

    prune.prune_repository(repo, selection, relock=False, regenerate_docs=False)
    assert not (repo / ".agents/skills/aquarium-alpha").exists()
    assert not (repo / ".claude/skills/aquarium-alpha").exists()
    assert (repo / ".agents/skills/aquarium-main/SKILL.md").is_file()
    assert (repo / ".claude/skills/aquarium-main/SKILL.md").is_file()


@pytest.mark.texts
def test_a_restored_block_brings_its_skill_and_its_pointer_only_where_pointers_are(
    tmp_path: Path,
) -> None:
    """BLK-05: the pointer comes back with its skill, but never without the pointers of Claude."""
    template = _with_skills(_make_repo(tmp_path / "template"))
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"}), pointers=frozenset({"claude"})),
        relock=False,
        regenerate_docs=False,
    )
    assert not (project / ".claude").exists()

    # The pointers of Claude come back, but not one for the skill of the block still away.
    prune.restore_repository(
        project,
        prune.Selection(pointers=frozenset({"claude"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert (project / ".claude/skills/aquarium-main/SKILL.md").is_file()
    assert not (project / ".claude/skills/aquarium-alpha").exists()

    # The block comes back with its skill and, as the project has the pointers, its pointer.
    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert ".agents/skills/aquarium-alpha/SKILL.md" in restored.restored_files
    assert ".claude/skills/aquarium-alpha/SKILL.md" in restored.restored_files


@pytest.mark.texts
def test_a_restored_block_brings_no_pointer_to_a_project_without_claude(tmp_path: Path) -> None:
    template = _with_skills(_make_repo(tmp_path / "template"))
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"}), pointers=frozenset({"claude"})),
        relock=False,
        regenerate_docs=False,
    )
    prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert (project / ".agents/skills/aquarium-alpha/SKILL.md").is_file()
    assert not (project / ".claude").exists()


@pytest.mark.texts
def test_path_hints_of_a_block_go_and_come_with_the_block_for_active_tools_only(
    tmp_path: Path,
) -> None:
    """BLK-03, BLK-05: path hints of a block's skill follow both the block and the active tools."""
    template = _with_skills(_make_repo(tmp_path / "template"))
    blocks = template / "config/build/blocks.toml"
    copilot_section = (
        '\n[pointer.copilot]\nfiles = [".github/copilot-instructions.md", '
        '".github/instructions/aquarium-*.instructions.md"]\n'
    )
    blocks.write_text(
        blocks.read_text(encoding="utf-8").replace(
            'files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]',
            'files = ["CLAUDE.md", ".claude/skills/aquarium-*/**", ".claude/rules/aquarium-*.md"]',
        )
        + copilot_section
        + '\n[pointer.cursor]\nfiles = [".cursor/rules/aquarium-*.mdc"]\n',
        encoding="utf-8",
    )
    _write(template, ".github/copilot-instructions.md", "Read AGENTS.md.\n")
    for skill in ("aquarium-main", "aquarium-alpha"):
        _write(template, f".claude/rules/{skill}.md", f"# {skill}\n")
        _write(template, f".github/instructions/{skill}.instructions.md", f"# {skill}\n")
        _write(template, f".cursor/rules/{skill}.mdc", f"# {skill}\n")

    project = tmp_path / "project"
    shutil.copytree(template, project)
    # Prune alpha and claude/cursor, keeping only copilot.
    prune.prune_repository(
        project,
        prune.Selection(
            blocks=frozenset({"alpha"}),
            pointers=frozenset({"claude", "cursor"}),
        ),
        relock=False,
        regenerate_docs=False,
    )
    assert not (project / ".claude").exists()
    assert not (project / ".cursor").exists()
    assert (project / ".github/instructions/aquarium-main.instructions.md").is_file()
    assert not (project / ".github/instructions/aquarium-alpha.instructions.md").exists()

    # Restoring alpha restores its Copilot hint, never Claude's or Cursor's.
    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert ".github/instructions/aquarium-alpha.instructions.md" in restored.restored_files
    assert not (project / ".claude").exists()
    assert not (project / ".cursor").exists()


MINI_DOC = f"""\
# Guide

Keep this.
Only the template is developed this way. <!-- {_M}template -->
<!-- {_M}begin template -->

## Only the template

Gone in a project.
<!-- {_M}end template -->

| row | note |
| --- | --- |
| kept | |
| alpha's | <!-- {_M}block alpha --> |
| alpha's in the template only | <!-- {_M}block alpha --> <!-- {_M}template --> |
| plain | |
"""


def test_the_template_s_own_parts_go_with_template_only_and_stay_otherwise(
    tmp_path: Path,
) -> None:
    """SET-04: the nameless template markers go with `--template-only`, with no other choice."""
    repo = _make_repo(tmp_path / "proj")
    _write(repo, "docs/guide.md", MINI_DOC)
    prune.prune_repository(
        repo, prune.Selection(blocks=frozenset({"alpha"})), relock=False, regenerate_docs=False
    )
    doc = (repo / "docs/guide.md").read_text(encoding="utf-8")
    assert "alpha's" not in doc
    assert "Only the template is developed" in doc and "## Only the template" in doc

    _write(repo, "docs/guide.md", MINI_DOC)
    report = prune.prune_repository(
        repo, prune.Selection(template_only=True), relock=False, regenerate_docs=False
    )
    doc = (repo / "docs/guide.md").read_text(encoding="utf-8")
    assert "docs/guide.md" in report.updated_files
    assert f"{_M}template" not in doc
    assert "the template" not in doc
    assert "| alpha's | " in doc
    assert doc.startswith("# Guide\n\nKeep this.\n\n| row | note |\n")


def test_the_template_s_ci_gets_a_project_s_concurrency_with_template_only(
    tmp_path: Path,
) -> None:
    """REL-06: the push group goes with `standards-release.yml`, by `--template-only` alone too."""
    ci_file = ROOT / prune.CI_PATH
    template = ci_file.read_text(encoding="utf-8") if ci_file.is_file() else ""
    if "'push-'" not in template:
        pytest.skip("no CI of the template here: a project's, or none")
    repo = _make_repo(tmp_path / "proj")
    _write(repo, prune.CI_PATH.as_posix(), template)
    ci = repo / prune.CI_PATH
    selection = prune.Selection(template_only=True)
    report = prune.prune_repository(
        repo, selection, dry_run=True, relock=False, regenerate_docs=False
    )
    assert prune.CI_PATH.as_posix() in report.updated_files
    assert ci.read_text(encoding="utf-8") == template
    report = prune.prune_repository(repo, selection, relock=False, regenerate_docs=False)
    assert prune.CI_PATH.as_posix() in report.updated_files
    project = ci.read_text(encoding="utf-8")
    push = "${{ github.event_name == 'push' && 'push-' || '' }}"
    group = yaml.safe_load(project)["concurrency"]["group"]
    assert group == yaml.safe_load(template)["concurrency"]["group"].replace(push, "")
    assert "In the template, its forks included" not in project
    assert prune.project_ci(project) == project  # a project's already
    moved = template.replace("# In the template, its forks included", "# Elsewhere")
    with pytest.raises(ValueError, match="concurrency"):
        prune.project_ci(moved)


@pytest.mark.texts
def test_a_restored_block_brings_nothing_back_that_speaks_only_about_the_template(
    tmp_path: Path,
) -> None:
    """BLK-05, SET-04: a project without `[template_only]` keeps the template's parts away."""
    template = _make_repo(tmp_path / "template")
    _write(template, "docs/guide.md", MINI_DOC)
    project = tmp_path / "project"
    shutil.copytree(template, project)
    selection = prune.Selection(blocks=frozenset({"alpha"}), template_only=True)
    prune.prune_repository(project, selection, relock=False, regenerate_docs=False)

    prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    doc = (project / "docs/guide.md").read_text(encoding="utf-8")
    assert "| alpha's | " in doc
    assert "the template" not in doc


MINI_SETTINGS = {
    "permissions": {"deny": ["Read(.env)"]},
    "hooks": {"PostToolUse": [{"matcher": "Edit"}], "SessionStart": [{"matcher": "startup"}]},
}
MINI_ONLY_HOOK = {"hooks": {"SessionStart": [{"matcher": "startup"}]}, "keep": 1}


def _with_template_settings(repo: Path) -> None:
    """The mini template with a start hook in two settings files, the second a pointer's."""
    _write(repo, ".claude/settings.json", json.dumps(MINI_SETTINGS, indent=2) + "\n")
    _write(repo, ".gemini/settings.json", json.dumps(MINI_ONLY_HOOK, indent=2) + "\n")
    blocks = (repo / "config/build/blocks.toml").read_text(encoding="utf-8")
    blocks = blocks.replace(
        'files = ["GEMINI.md"]', 'files = ["GEMINI.md", ".gemini/settings.json"]'
    )
    blocks += (
        "settings = [\n"
        '    { file = ".claude/settings.json", key = ["hooks", "SessionStart"] },\n'
        '    { file = ".gemini/settings.json", key = ["hooks", "SessionStart"] },\n'
        '    { file = ".missing/settings.json", key = ["hooks", "SessionStart"] },\n'
        "]\n"
    )
    _write(repo, "config/build/blocks.toml", blocks)


def test_the_template_s_own_settings_keys_go_with_template_only(tmp_path: Path) -> None:
    """SET-04: the start hook leaves the agents' settings; everything else in them stays."""
    repo = _make_repo(tmp_path / "proj")
    _with_template_settings(repo)
    prune.prune_repository(
        repo, prune.Selection(blocks=frozenset({"alpha"})), relock=False, regenerate_docs=False
    )
    assert json.loads((repo / ".claude/settings.json").read_text(encoding="utf-8")) == (
        MINI_SETTINGS
    )

    report = prune.prune_repository(
        repo, prune.Selection(template_only=True), relock=False, regenerate_docs=False
    )
    assert {".claude/settings.json", ".gemini/settings.json"} <= set(report.updated_files)
    claude = json.loads((repo / ".claude/settings.json").read_text(encoding="utf-8"))
    assert claude == {
        "permissions": {"deny": ["Read(.env)"]},
        "hooks": {"PostToolUse": [{"matcher": "Edit"}]},
    }
    # An object the key leaves empty goes with it.
    assert json.loads((repo / ".gemini/settings.json").read_text(encoding="utf-8")) == {"keep": 1}
    assert not (repo / ".missing").exists()


def test_without_settings_leaves_a_file_without_the_keys_as_it_was() -> None:
    text = '{"hooks": {"PostToolUse": []}, "list": [1, 2]}\n'
    assert prune.without_settings(text, [("hooks", "SessionStart"), ("nothing", "here")]) == text
    assert prune.without_settings(text, [("list", "x")]) == text
    assert prune.without_settings('{"a": {"b": 1}}', [("a",)]) == "{}\n"


def test_a_restored_pointer_brings_no_start_hook_of_the_template_back(tmp_path: Path) -> None:
    """BLK-05, SET-04: a project without `[template_only]` keeps the template's settings away."""
    template = _make_repo(tmp_path / "template")
    _with_template_settings(template)
    project = tmp_path / "project"
    shutil.copytree(template, project)
    selection = prune.Selection(pointers=frozenset({"gemini"}), template_only=True)
    prune.prune_repository(project, selection, relock=False, regenerate_docs=False)
    assert not (project / ".gemini/settings.json").exists()

    prune.restore_repository(
        project,
        prune.Selection(pointers=frozenset({"gemini"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert json.loads((project / ".gemini/settings.json").read_text(encoding="utf-8")) == {
        "keep": 1
    }


def test_a_line_with_several_markers_goes_when_any_of_them_goes() -> None:
    line = f"| x | <!-- {_M}block alpha --> <!-- {_M}template --> |\n"
    assert prune.line_tags(line) == {("block", "alpha"), prune.TEMPLATE_MARKER}
    assert prune.without_markers(line, {("block", "alpha")}) == ""
    assert prune.without_markers(line, {prune.TEMPLATE_MARKER}) == ""
    assert prune.without_markers(line, {("block", "beta")}) == line
    assert prune.markers_in(f"<!-- {_M}begin template -->") == [("begin", prune.TEMPLATE_MARKER)]
    # Only the whole HTML comment is a template marker; a text that names it is none.
    assert prune.markers_in(f"`{_M}begin template` and `{_M}template`") == []
    assert prune.markers_in(f"<!-- {_M}templates -->") == []


def test_a_script_marks_what_only_the_template_has_with_whole_lines_of_comment() -> None:
    """SET-04: the region goes with its two lines, also indented; a comment naming it is none."""
    kept = f"one\n# The region from {_M}begin template on\n"
    region = f"  # {_M}begin template\n  two\n  # {_M}end template\n"
    assert prune.without_markers(kept + region + "three\n", {prune.TEMPLATE_MARKER}) == (
        kept + "three\n"
    )
    assert prune.without_markers(kept + region, {("block", "alpha")}) == kept + region
    assert prune.markers_in(f"two  # {_M}begin template") == []


MINI_NESTED = f"""\
KEEP = 1
# {_M}begin block alpha
ALPHAS = [
    "a",
    "b",  # {_M}block beta
]
# {_M}end block alpha
TAIL = 4
"""


@pytest.mark.texts
def test_a_restored_region_brings_nothing_back_of_a_block_still_removed(tmp_path: Path) -> None:
    """BLK-05: alpha comes back without the line of beta inside it, which stays removed."""
    template = _make_repo(tmp_path / "template")
    _write(template, "src/shared.py", MINI_NESTED)
    project = tmp_path / "project"
    shutil.copytree(template, project)
    prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"alpha"})), relock=False, regenerate_docs=False
    )
    assert (project / "src/shared.py").read_text(encoding="utf-8") == "KEEP = 1\nTAIL = 4\n"

    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert restored.manual_hunks == []
    shared = (project / "src/shared.py").read_text(encoding="utf-8")
    assert '"a",' in shared and '"b"' not in shared


@pytest.mark.texts
def test_a_restored_file_comes_as_the_project_has_its_own(tmp_path: Path) -> None:
    """BLK-05, SET-10: a whole file of alpha comes without the lines of beta and of the language
    the project left out, and with the project's command instead of the template's."""
    template = _make_repo(tmp_path / "template")
    lines = f"A = 1\nB = 2  # {_M}block beta\nLANGUAGE = 'de'  # {_M}language de\n"
    _write(template, "src/alpha/mixed.py", lines)
    _write(template, "docs/alpha.md", "Run `aquarium alpha --now` below /aquarium.\n")
    _write(
        template,
        "Dockerfile",
        f'FROM x\n# {_M}begin block alpha\nLABEL aquarium.alpha="aquarium alpha --now"\n'
        f"# {_M}end block alpha\nUSER 1\n",
    )
    blocks = template / "config/build/blocks.toml"
    blocks.write_text(
        blocks.read_text(encoding="utf-8").replace(
            'files = ["src/alpha/**"]', 'files = ["src/alpha/**", "docs/alpha.md"]'
        ),
        encoding="utf-8",
    )
    project = tmp_path / "project"
    shutil.copytree(template, project)
    away = prune.Selection(blocks=frozenset({"alpha", "beta"}), languages=frozenset({"de"}))
    prune.prune_repository(project, away, relock=False, regenerate_docs=False)

    prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert (project / "src/alpha/mixed.py").read_text(encoding="utf-8") == "A = 1\n"
    doc = (project / "docs/alpha.md").read_text(encoding="utf-8")
    assert doc == "Run `demo alpha --now` below /aquarium.\n"
    dockerfile = (project / "Dockerfile").read_text(encoding="utf-8")
    assert 'aquarium.alpha="demo alpha --now"' in dockerfile


@pytest.mark.texts
def test_a_restore_names_no_file_whose_restored_lines_are_all_the_template_s(
    tmp_path: Path,
) -> None:
    """BLK-05, SET-04: a line of a block that speaks only about the template stays away, and
    the file it stood in is not reported as updated."""
    template = _make_repo(tmp_path / "template")
    row = f"| alpha's in the template only | <!-- {_M}block alpha --> <!-- {_M}template --> |\n"
    doc = "Keep.\n" + row
    _write(template, "docs/only.md", doc + "End.\n")
    project = tmp_path / "project"
    shutil.copytree(template, project)
    selection = prune.Selection(blocks=frozenset({"alpha"}), template_only=True)
    prune.prune_repository(project, selection, relock=False, regenerate_docs=False)

    for dry_run in (True, False):
        restored = prune.restore_repository(
            project,
            prune.Selection(blocks=frozenset({"alpha"})),
            source=template,
            dry_run=dry_run,
            relock=False,
            regenerate_docs=False,
        )
        assert "docs/only.md" not in restored.updated_files
    assert (project / "docs/only.md").read_text(encoding="utf-8") == "Keep.\nEnd.\n"


@pytest.mark.texts
def test_the_project_s_registers_are_checked_for_orphans_and_restored(tmp_path: Path) -> None:
    """SET-03, BLK-05: src/app/wiring.py of the project carries marked parts like Core's files."""
    template = _make_repo(tmp_path / "template")
    blocks_toml = template / "config/build/blocks.toml"
    blocks_toml.write_text(
        blocks_toml.read_text(encoding="utf-8")
        + '\n[project]\nfiles = ["src/wiring.py", "src/leaky.py"]\n',
        encoding="utf-8",
    )
    _write(template, "src/wiring.py", MINI_EMPTY_AFTER)
    project = tmp_path / "project"
    shutil.copytree(template, project)
    _write(project, "src/leaky.py", "LEAK = AlphaThing\n")

    report = prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"alpha"})), relock=False, regenerate_docs=False
    )
    assert any("src/leaky.py" in item for item in report.orphans)
    assert not (project / "src/wiring.py").exists()

    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({"alpha"})),
        source=template,
        relock=False,
        regenerate_docs=False,
    )
    assert "src/wiring.py" in restored.restored_files
    assert (project / "src/wiring.py").read_text(encoding="utf-8") == MINI_EMPTY_AFTER
