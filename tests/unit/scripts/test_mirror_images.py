"""scripts/mirror_images keeps the images by digest, in the registry or as files (SET-08, FIN-10).

The script runs in a copy of the project with a Docker and a dev container that only record
their calls.
"""

import json
import os
import shutil
import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest

from conftest import ROOT

BASE = "sha256:" + "a" * 64
UV = "sha256:" + "b" * 64
TARGETS = f"""[toolchain]
repository = "{{repository}}"
architectures = ["x86_64", "aarch64"]
images = "{{images}}"

[base_image]
name = "debian"
release = "13-slim"
mirror = "ghcr.io/owner/template/debian"
index_digest = "{BASE}"

[uv]
image = "ghcr.io/astral-sh/uv"
version = "0.13.9"
mirror = "ghcr.io/owner/template/uv"
index_digest = "{UV}"
"""
# Records every call; `imagetools inspect` answers with the digest of the image it copied,
# `image inspect` fails while nothing is loaded.
DOCKER = """#!/bin/sh
echo "docker $*" >>"$CALLS"
case "$*" in
  *"imagetools inspect"*debian*) echo "$BASE_DIGEST" ;;
  *"imagetools inspect"*uv*) echo "$UV_DIGEST" ;;
  "image inspect"*) exit 1 ;;
esac
"""
DEV = """#!/bin/sh
echo "dev $*" >>"$CALLS"
"""


def _project(tmp_path: Path, *, images: str, repository: str = "jane/ledger") -> Path:
    """A copy of the script and a targets.toml without the blocks' images (postgres)."""
    project = tmp_path / "project"
    (project / "scripts").mkdir(parents=True)
    (project / "config" / "build").mkdir(parents=True)
    text = (ROOT / "scripts" / "mirror_images").read_text(encoding="utf-8")
    # Split, so that scripts/prune does not take the strings for markers of this file.
    marker = "  # aquarium" + ":{} block external-db\n"
    start, end = marker.format("begin"), marker.format("end")
    if start in text:
        text = text[: text.index(start)] + text[text.index(end) + len(end) :]
    (project / "scripts" / "mirror_images").write_text(text, encoding="utf-8")
    (project / "scripts" / "dev").write_text(DEV, encoding="utf-8")
    for script in ("mirror_images", "dev"):
        (project / "scripts" / script).chmod(0o755)
    targets = TARGETS.format(repository=repository, images=images)
    (project / "config" / "build" / "targets.toml").write_text(targets, encoding="utf-8")
    return project


def _run(project: Path, *args: str, **env: str) -> tuple[subprocess.CompletedProcess[str], str]:
    tools = project.parent / "bin"
    tools.mkdir(exist_ok=True)
    (tools / "docker").write_text(DOCKER, encoding="utf-8")
    (tools / "docker").chmod(0o755)
    calls = project.parent / "calls.log"
    base = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "MIRROR_"))}
    base |= {"PATH": f"{tools}:{base['PATH']}", "CALLS": str(calls)}
    base |= {"BASE_DIGEST": BASE, "UV_DIGEST": UV, **env}
    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [str(project / "scripts" / "mirror_images"), *args],
        cwd=project,
        env=base,
        capture_output=True,
        text=True,
        check=False,
    )
    return done, calls.read_text(encoding="utf-8") if calls.exists() else ""


def _kept(project: Path, stem: str, digest: str, arch: str) -> None:
    """A kept image as scripts/toolchain.py split-image writes it: the index at the root."""
    folder = project / "toolchain" / "images"
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / "index.json"
    index.write_text(json.dumps({"manifests": [{"digest": digest}]}, sort_keys=True), "utf-8")
    with tarfile.open(folder / f"{stem}-{arch}.tar", "w") as tar:
        tar.add(index, arcname="index.json")
    index.unlink()


def _keep_all(project: Path) -> None:
    for arch in ("x86_64", "aarch64"):
        _kept(project, f"debian-13-slim-{BASE[7:19]}", BASE, arch)
        _kept(project, f"uv-0.13.9-{UV[7:19]}", UV, arch)


def test_the_build_takes_the_kept_images_from_their_layouts(tmp_path: Path) -> None:
    """SET-08: loaded for docker run, and a named context under the exact FROM of the Dockerfile."""
    project = _project(tmp_path, images="local")
    _keep_all(project)
    done, calls = _run(project, "--load")
    assert done.returncode == 0, done.stderr
    assert calls.count("docker load") == 2  # this computer's architecture, base image and uv
    compose = (project / "toolchain" / "images" / "compose.app.yaml").read_text(encoding="utf-8")
    layout = f"oci-layout://./toolchain/images/debian-13-slim-{BASE[7:19]}@{BASE}"
    assert f'"debian:13-slim@{BASE}": "{layout}"' in compose
    assert f'"ghcr.io/astral-sh/uv:0.13.9@{UV}"' in compose
    assert "  app:" in compose
    assert "  dev:" in (project / "toolchain" / "images" / "compose.dev.yaml").read_text("utf-8")
    assert (
        project / "toolchain" / "images" / f"debian-13-slim-{BASE[7:19]}" / "index.json"
    ).is_file()


def test_the_dockerfile_starts_from_the_names_the_compose_file_points_at() -> None:
    """The keys must be the FROM references themselves, or the build would ask the registry."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    base, uv = targets["base_image"], targets["uv"]
    assert f"ARG BASE_IMAGE={base['name']}:{base['release']}@{base['index_digest']}\n" in dockerfile
    assert f"ARG UV_IMAGE={uv['image']}:{uv['version']}@{uv['index_digest']}\n" in dockerfile


def test_a_missing_or_other_kept_image_stops_the_load(tmp_path: Path) -> None:
    project = _project(tmp_path, images="local")
    done, _ = _run(project, "--load")
    assert done.returncode == 1
    assert (
        "debian-13-slim-aaaaaaaaaaaa-x86_64.tar is missing; run scripts/mirror_images --save"
        in done.stderr
    )
    _keep_all(project)
    _kept(project, f"uv-0.13.9-{UV[7:19]}", BASE, "aarch64")
    done, _ = _run(project, "--load")
    assert done.returncode == 1
    assert f"does not hold ghcr.io/astral-sh/uv:0.13.9@{UV}" in done.stderr


def test_with_the_registry_a_load_removes_what_an_earlier_one_wrote(tmp_path: Path) -> None:
    project = _project(tmp_path, images="registry")
    folder = project / "toolchain" / "images"
    folder.mkdir(parents=True)
    (folder / "compose.app.yaml").write_text("services: {}\n", encoding="utf-8")
    done, calls = _run(project, "--load")
    assert done.returncode == 0, done.stderr
    assert not (folder / "compose.app.yaml").exists()
    assert "docker" not in calls
    done, _ = _run(project, "--save")
    assert done.returncode == 1
    assert 'images is not "local"' in done.stderr


def test_saving_pulls_every_architecture_and_splits_each_in_the_dev_container(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, images="local")
    done, calls = _run(project, "--save")
    # The fake dev container writes no archive, so the load at the end stops.
    assert done.returncode == 1
    assert f"docker pull --quiet --platform linux/arm64 debian:13-slim@{BASE}" in calls
    assert f"docker save --output toolchain/images/.uv-0.13.9-{UV[7:19]}.saved.tar" in calls
    split = "scripts/toolchain.py split-image --archive toolchain/images/.debian-13-slim-"
    assert calls.count(split) == 2


def test_the_upload_of_local_first_moves_the_images_to_the_project_s_registry(
    tmp_path: Path,
) -> None:
    """FIN-10: the mirrors point at the project's registry, then the images are copied there."""
    project = _project(tmp_path, images="local")
    done, _ = _run(project)
    assert done.returncode == 0, done.stderr
    assert "--confirm first points the mirrors at ghcr.io/jane/ledger/<name>" in done.stderr
    assert f"would copy debian:13-slim@{BASE} to ghcr.io/jane/ledger/debian:13-slim" in done.stderr
    _keep_all(project)
    done, calls = _run(project, "--confirm", MIRROR_PREFIX="localhost:5000/test")
    assert done.returncode == 0, done.stderr
    targets = tomllib.loads((project / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert targets["base_image"]["mirror"] == "ghcr.io/jane/ledger/debian"
    assert targets["uv"]["mirror"] == "ghcr.io/jane/ledger/uv"
    assert targets["toolchain"]["images"] == "registry"
    assert (
        f"imagetools create --tag localhost:5000/test/debian:13-slim debian:13-slim@{BASE}" in calls
    )
    assert not (project / "toolchain" / "images" / "compose.app.yaml").exists()


def test_local_only_has_no_registry_to_move_to(tmp_path: Path) -> None:
    project = _project(tmp_path, images="local", repository="local/ledger")
    done, calls = _run(project, "--confirm")
    assert done.returncode == 1
    assert "names no GitHub repository (local/ledger)" in done.stderr
    assert "imagetools" not in calls


@pytest.mark.parametrize(("args", "saved"), [(["apply"], True), (["apply", "--dry-run"], False)])
def test_setup_apply_keeps_the_images_of_local_variants_on_the_host(
    tmp_path: Path, args: list[str], saved: bool
) -> None:
    """SET-08: right after apply, without a step left to the agent."""
    project = _project(tmp_path, images="local")
    shutil.copy(ROOT / "scripts" / "setup", project / "scripts" / "setup")
    (project / "scripts" / "mirror_images").write_text(DEV.replace("dev", "mirror_images"), "utf-8")
    calls = tmp_path / "calls.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "AQUARIUM_DEV"))}
    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [str(project / "scripts" / "setup"), *args],
        cwd=project,
        env={**env, "CALLS": str(calls)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    log = calls.read_text(encoding="utf-8")
    assert f"dev python3 scripts/setup.py {' '.join(args)}" in log
    assert ("mirror_images --save" in log) is saved
