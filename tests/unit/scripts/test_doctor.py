"""scripts/doctor checks every supported host through its Docker engine and names fixes (CTR-01)."""

import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import ROOT

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

NOW = 1_795_000_000
GIB_KIB = 1_048_576
UBUNTU = 'PRETTY_NAME="Ubuntu 24.04.3 LTS"\nID=ubuntu\nID_LIKE=debian\n'
FEDORA = 'PRETTY_NAME="Fedora Linux 43 (Workstation Edition)"\nID=fedora\n'
ARCH = 'PRETTY_NAME="Arch Linux"\nID=arch\n'
MINT = 'PRETTY_NAME="Linux Mint 22"\nID=linuxmint\nID_LIKE="ubuntu debian"\n'
# The real tools the script uses besides the stubs; the PATH holds nothing else, so no Docker of the
# test machine.
TOOLS = ("awk", "cat", "dirname", "ls", "mktemp", "rm", "sed", "sort", "tr")
# The builder's garbage collection as docker buildx inspect shows it: a limit on the last rule, the
# one for every record, or none there (the first rule, for a few kinds of record, always has one).
GC_FIRST = (
    "GC Policy rule#0:\n All:            false\n"
    " Filters:        type==source.local type==exec.cachemount\n Max Used Space: 1.382GiB\n"
)
LIMITED = (
    f"Name: default\nDriver: docker\n{GC_FIRST}"
    "GC Policy rule#1:\n All:            true\n Reserved Space: 10GiB\n"
    " Max Used Space: 50GiB\n Min Free Space: 20GiB\n"
)
UNLIMITED = f"{GC_FIRST}GC Policy rule#1:\n All:            true\n Reserved Space: 10GiB\n"

STUBS = {
    "uname": (
        'case "$1" in -s) echo "$UNAME_S" ;; -r) echo "$UNAME_R" ;; -m) echo "$UNAME_M" ;; esac\n'
    ),
    "sw_vers": "echo 15.1\n",
    "date": 'echo "$NOW"\n',
    "git": "echo 'git version 2.47.0'\n",
    "powershell.exe": (
        'case "$*" in *DistributionName*) [ -n "$WSL_DISKS" ] || exit 1\n'
        '  for disk in $WSL_DISKS; do printf "%s\\r\\n" "$disk"; done; exit 0 ;;\n'
        '  *Lxss*) [ -n "$WSL_BASES" ] || exit 1\n'
        '  for base in $WSL_BASES; do printf "%s\\r\\n" "$base"; done; exit 0 ;; esac\n'
        '[ -n "$WINDOWS_NOW" ] || exit 1\nprintf "%s\\r\\n" "$WINDOWS_NOW"\n'
    ),
    "df": (
        'case "$2" in\n'
        '  "$ENGINE_ROOT") line="$ENGINE_DEVICE 1 1 $ENGINE_KIB 1% /e" ;;\n'
        '  "$WINDOWS_MOUNTS"/*) line="C: 1 1 $WINDOWS_KIB 1% /w" ;;\n'
        '  /) line="/dev/sdc 1 $ROOT_USED_KIB 1 1% /" ;;\n'
        '  *) line="/dev/disk 1 1 $PROJECT_KIB 1% /p" ;;\n'
        "esac\n"
        'printf "Filesystem 1024-blocks Used Available Capacity Mounted on\\n%s\\n" "$line"\n'
    ),
    "docker": (
        'case "$1" in\n'
        '  --version) echo "$DOCKER_CLIENT" ;;\n'
        '  info) if [ -n "$INFO_ERROR" ]; then echo "$INFO_ERROR" >&2; exit 1; fi\n'
        '        printf "%s\\n" "$ENGINE_VERSION" "$ENGINE_KERNEL" "$ENGINE_ARCH" \\\n'
        '          "$ENGINE_MEMORY" "$ENGINE_TIME" "$ENGINE_SYSTEM" "$ENGINE_ROOT" \\\n'
        '          "$ENGINE_SECURITY" ;;\n'
        '  compose) [ -z "$NO_COMPOSE" ] || exit 1; echo v2.40.3 ;;\n'
        '  buildx) [ -z "$NO_BUILDX" ] || exit 1\n'
        '          if [ "$2" = inspect ]; then printf "%s" "$BUILDX_INSPECT"\n'
        '          else echo "github.com/docker/buildx v0.29.1 a1b2c3"; fi ;;\n'
        '  system) printf "Images 3.5GB\\nBuild Cache %s\\n" "$BUILD_CACHE" ;;\n'
        '  image) case "$*" in\n'
        '    *"dangling=true --filter label=com.docker.compose.project=project "*)\n'
        '      printf "%s" "$DANGLING" ;;\n'
        '    *) printf "%s" "$IMAGES" ;; esac ;;\n'
        '  ps) printf "%s" "$CONTAINERS" ;;\n'
        '  volume) if [ "$2" = inspect ]; then echo "$VOLUME_MADE"\n'
        '          else printf "%s" "$VOLUMES"; fi ;;\n'
        '  network) printf "%s" "$NETWORKS" ;;\n'
        "esac\n"
    ),
}


def rfc3339(epoch: int, hours: int = 1, minutes: int = 0) -> str:
    """The time as Docker writes it: nanoseconds and the engine's offset."""
    offset = timedelta(hours=hours, minutes=minutes)
    stamp = datetime.fromtimestamp(epoch, tz=timezone(offset)).strftime("%Y-%m-%dT%H:%M:%S")
    sign = "-" if offset < timedelta(0) else "+"
    total = abs(int(offset.total_seconds())) // 60
    return f"{stamp}.123456789{sign}{total // 60:02d}:{total % 60:02d}"


def wsl(tmp_path: Path) -> dict[str, str]:
    """A healthy Windows computer with WSL2 and the Docker Engine inside it."""
    return {
        "UNAME_S": "Linux",
        "UNAME_R": "6.6.87.2-microsoft-standard-WSL2",
        "UNAME_M": "x86_64",
        "NOW": str(NOW),
        "WINDOWS_NOW": str(NOW),
        "PROJECT_KIB": str(200 * GIB_KIB),
        "ENGINE_KIB": str(200 * GIB_KIB),
        "ENGINE_DEVICE": "/dev/disk",
        "WINDOWS_KIB": str(200 * GIB_KIB),
        "WINDOWS_MOUNTS": str(tmp_path / "mnt"),
        "WSL_BASES": r"C:\Users\me\AppData\Local\wsl\{ecfcdd67}",
        "WSL_DISTRO_NAME": "Ubuntu",
        "WSL_DISKS": r"Debian|C:\Users\me\AppData\Local\wsl\{0a1b2c3d} "
        r"Ubuntu|C:\Users\me\AppData\Local\wsl\{ecfcdd67}",
        "VHDX_GIB": "60",
        "ROOT_USED_KIB": str(40 * GIB_KIB),
        "BUILDX_INSPECT": LIMITED,
        "BUILD_CACHE": "7.863GB",
        "DOCKER_CLIENT": "Docker version 29.1.0, build 1a2b3c4",
        "ENGINE_VERSION": "29.1.0",
        "ENGINE_KERNEL": "6.6.87.2-microsoft-standard-WSL2",
        "ENGINE_ARCH": "x86_64",
        "ENGINE_MEMORY": str(16 * 1024**3),
        "ENGINE_TIME": rfc3339(NOW),
        "ENGINE_SYSTEM": "Ubuntu 24.04.3 LTS",
        "ENGINE_ROOT": str(tmp_path / "engine"),
        "ENGINE_SECURITY": "name=seccomp,profile=builtin name=cgroupns",
    }


def mac(tmp_path: Path) -> dict[str, str]:
    """A Mac with Apple Silicon and Colima."""
    return wsl(tmp_path) | {
        "UNAME_S": "Darwin",
        "UNAME_R": "24.1.0",
        "UNAME_M": "arm64",
        "ENGINE_KERNEL": "6.8.0-50-generic",
        "ENGINE_ARCH": "aarch64",
        "ENGINE_MEMORY": str(2 * 1024**3 - 50_000_000),
        "ENGINE_ROOT": "/var/lib/docker",
    }


def linux(tmp_path: Path) -> dict[str, str]:
    """A Linux computer with the Docker Engine."""
    return wsl(tmp_path) | {
        "UNAME_R": "6.12.9-arch1-1",
        "ENGINE_KERNEL": "6.12.9-arch1-1",
        "WINDOWS_NOW": "",
    }


def doctor(
    tmp_path: Path,
    env: dict[str, str],
    os_release: str = UBUNTU,
    *,
    drop: tuple[str, ...] = (),
    args: tuple[str, ...] = (),
) -> str:
    """Run a copy of scripts/doctor against stubs: its output, the exit status as the last line."""
    project, tools = tmp_path / "project", tmp_path / "bin"
    (project / "scripts").mkdir(parents=True)
    tools.mkdir()
    (tmp_path / "engine").mkdir()
    for drive in ("c", "d"):
        (tmp_path / "mnt" / drive).mkdir(parents=True)
    if env.get("VHDX_GIB"):
        drive = env.get("VHDX_DRIVE", "c")
        disk = (
            tmp_path / "mnt" / drive / "Users" / "me" / "AppData" / "Local" / "wsl" / "{ecfcdd67}"
        )
        disk.mkdir(parents=True)
        with (disk / "ext4.vhdx").open("wb") as sparse:
            sparse.truncate(int(env["VHDX_GIB"]) * 1024**3)
    shutil.copy(ROOT / "scripts" / "doctor", project / "scripts" / "doctor")
    for name, body in STUBS.items():
        if name not in drop:
            (tools / name).write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
            (tools / name).chmod(0o755)
    for name in TOOLS:
        (tools / name).symlink_to(shutil.which(name) or name)
    release = tmp_path / "os-release"
    release.write_text(os_release, encoding="utf-8")
    bash = shutil.which("bash") or "bash"
    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [
            bash,
            "-c",
            'source "$1" && os_release=$2 && windows_mounts=$3 && shift 3 && main "$@"',
            "-",
            project / "scripts" / "doctor",
            release,
            tmp_path / "mnt",
            *args,
        ],
        env=env | {"PATH": str(tools), "TMPDIR": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    return f"{done.stdout}{done.stderr}exit {done.returncode}"


def test_a_healthy_wsl_computer_is_ready(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path))
    assert "ok       Windows with WSL2 (Ubuntu 24.04.3 LTS), x86-64" in out
    assert "ok       clock, the same as Windows" in out
    assert "ok       200 GiB free for the project and the Docker engine" in out
    assert (
        "ok       200 GiB free on the Windows drive C:, where the virtual disks of WSL grow" in out
    )
    assert "ok       Docker's build cache 7 GiB, limited to 50GiB" in out
    assert "ok       WSL's virtual disk 60 GiB, 40 GiB of it in use" in out
    assert (
        "ok       Docker of this project: 0 pinned image(s), 0 of its own; 0 of other programs"
        in out
    )
    assert out.endswith("doctor: ready\nexit 0"), out


def test_a_mac_with_colima_checks_the_vm_not_the_host(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path))
    assert "ok       macOS 15.1, ARM64" in out
    assert "ok       kernel 6.8.0-50-generic" in out
    assert "ok       architecture ARM64" in out
    assert "ok       memory 1.9 GiB" in out
    assert "the disk of the Docker VM is not visible from here" in out
    assert out.endswith("exit 0")


@pytest.mark.parametrize(
    ("system", "license_note"),
    [
        ("Docker Desktop", "Docker Desktop: free only for personal use"),
        ("OrbStack", "OrbStack: free only for personal"),
    ],
)
def test_the_license_of_a_proprietary_docker_tool_is_named(
    tmp_path: Path, system: str, license_note: str
) -> None:
    out = doctor(tmp_path, mac(tmp_path) | {"ENGINE_SYSTEM": system})
    assert f"note     {license_note}" in out
    assert out.endswith("exit 0")


@pytest.mark.parametrize(
    ("kernel", "message"),
    [("MINGW64_NT-10.0-26100", "Windows without WSL"), ("CYGWIN_NT-10.0", "Windows without WSL")],
)
def test_windows_without_wsl_stops_at_once(tmp_path: Path, kernel: str, message: str) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"UNAME_S": kernel})
    assert f"failed   {message}" in out
    assert "wsl --install" in out
    assert "Git" not in out
    assert out.endswith("exit 1")


def test_wsl1_needs_wsl2(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"UNAME_R": "4.4.0-19041-Microsoft"})
    assert "failed   Windows with WSL1: Docker needs WSL2" in out
    assert "wsl --set-version" in out
    assert out.endswith("exit 1")


@pytest.mark.parametrize(
    ("os_release", "fix"),
    [
        (UBUNTU, "https://docs.docker.com/engine/install/ubuntu/"),
        (MINT, "https://docs.docker.com/engine/install/ubuntu/"),
        (
            'ID=debian\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n',
            "https://docs.docker.com/engine/install/debian/",
        ),
        (FEDORA, "https://docs.docker.com/engine/install/fedora/"),
        (ARCH, "sudo pacman -S docker docker-buildx docker-compose"),
        ("ID=gentoo\n", "https://docs.docker.com/engine/install/"),
    ],
)
def test_a_missing_docker_names_the_way_of_the_distribution(
    tmp_path: Path, os_release: str, fix: str
) -> None:
    out = doctor(tmp_path, linux(tmp_path), os_release, drop=("docker",))
    assert "failed   Docker is missing" in out
    assert fix in out
    assert "note     the other checks need the Docker engine" in out
    assert out.endswith("exit 1")


def test_a_mac_without_docker_gets_the_vm_choices(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path), drop=("docker",))
    assert "Colima, Docker Desktop, OrbStack or Rancher Desktop" in out
    assert out.endswith("exit 1")


def test_podman_in_place_of_docker_is_refused(tmp_path: Path) -> None:
    out = doctor(tmp_path, linux(tmp_path) | {"DOCKER_CLIENT": "podman version 5.6.2"}, FEDORA)
    assert "failed   docker is Podman here; Aquarium needs the Docker Engine" in out
    assert out.endswith("exit 1")


def test_a_user_outside_the_docker_group_gets_the_command(tmp_path: Path) -> None:
    error = "permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock"
    out = doctor(tmp_path, linux(tmp_path) | {"INFO_ERROR": error})
    assert "failed   Docker runs, but this user may not use it" in out
    assert 'sudo usermod -aG docker "$USER"' in out
    assert "gives root rights on this computer" in out
    assert "docker version shows a Client and a Server" in out
    assert out.endswith("exit 1")


@pytest.mark.parametrize(
    ("host", "fix"), [(mac, "colima start"), (linux, "sudo systemctl enable --now docker")]
)
def test_an_engine_that_does_not_answer_is_started(
    tmp_path: Path, host: Callable[[Path], dict[str, str]], fix: str
) -> None:
    error = "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is it running?"
    out = doctor(tmp_path, host(tmp_path) | {"INFO_ERROR": error})
    assert "failed   the Docker engine does not answer" in out
    assert fix in out
    assert "Docker said: Cannot connect" in out
    assert out.endswith("exit 1")


@pytest.mark.parametrize(
    ("os_release", "missing", "fix"),
    [
        (UBUNTU, "buildx", "sudo apt install docker-buildx-plugin"),
        (FEDORA, "compose", "sudo dnf install docker-compose-plugin"),
        (ARCH, "buildx", "sudo pacman -S docker-buildx"),
    ],
)
def test_a_missing_plugin_names_its_package(
    tmp_path: Path, os_release: str, missing: str, fix: str
) -> None:
    out = doctor(tmp_path, linux(tmp_path) | {f"NO_{missing.upper()}": "1"}, os_release)
    assert fix in out
    assert out.endswith("exit 1")


def test_an_old_kernel_fails(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"ENGINE_KERNEL": "5.2.21-microsoft-standard"})
    assert (
        "failed   kernel 5.2.21-microsoft-standard: the containers need Linux 5.3 or newer" in out
    )
    assert "wsl --update" in out
    assert out.endswith("exit 1")


def test_less_than_one_gib_of_memory_fails(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path) | {"ENGINE_MEMORY": str(1000 * 1024**2)})
    assert "failed   memory 0.9 GiB: below 1 GiB it does not run stably" in out
    assert "colima start --memory 4" in out
    assert out.endswith("exit 1")


def test_an_engine_of_another_architecture_warns(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path) | {"UNAME_M": "x86_64"})
    assert "warning  the Docker engine runs on ARM64, this computer on x86-64" in out
    assert "not under Rosetta" in out
    assert out.endswith("ready, with 1 warning(s)\nexit 0")


def test_a_vm_clock_that_is_off_warns(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path) | {"ENGINE_TIME": rfc3339(NOW - 90)})
    assert "warning  the Docker engine's clock is 90 s off this computer's" in out
    assert "colima restart" in out


def test_a_wsl_clock_behind_windows_warns(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"WINDOWS_NOW": str(NOW + 300)})
    assert "warning  the clock of WSL is 300 s off Windows" in out
    assert "wsl --shutdown" in out


def test_without_windows_interop_the_wsl_clock_gets_a_note(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path), drop=("powershell.exe",))
    assert "note     the clock of WSL can fall behind Windows after sleep" in out
    assert out.endswith("doctor: ready\nexit 0")


def test_little_space_warns_for_project_and_engine_apart(tmp_path: Path) -> None:
    env = linux(tmp_path) | {
        "PROJECT_KIB": str(4 * GIB_KIB),
        "ENGINE_KIB": str(20 * GIB_KIB),
        "ENGINE_DEVICE": "/e",
    }
    out = doctor(tmp_path, env)
    assert "warning  4 GiB free for the project; it needs about 10 GiB" in out
    assert (
        f"warning  20 GiB free for the Docker engine ({tmp_path / 'engine'}); it needs about 30 GiB"
        in out
    )
    assert "docker builder prune" in out
    assert "Windows drive" not in out
    assert out.endswith("ready, with 2 warning(s)\nexit 0")


def test_below_the_stop_the_engine_space_fails(tmp_path: Path) -> None:
    out = doctor(tmp_path, linux(tmp_path) | {"PROJECT_KIB": str(14 * GIB_KIB)})
    assert "failed   14 GiB free for the project and the Docker engine; below 15 GiB" in out
    assert out.endswith("exit 1")


def test_a_full_windows_drive_fails_although_wsl_shows_room(tmp_path: Path) -> None:
    """WSL's virtual disk shows the room it may grow to; drive C: holds what it really has."""
    out = doctor(tmp_path, wsl(tmp_path) | {"WINDOWS_KIB": str(4 * GIB_KIB)})
    assert "ok       200 GiB free for the project and the Docker engine" in out
    assert "failed   4 GiB free on the Windows drive C:" in out
    assert "does not give the room back by itself" in out
    assert out.endswith("exit 1")
    out = doctor(tmp_path / "2", wsl(tmp_path / "2") | {"WINDOWS_KIB": str(20 * GIB_KIB)})
    assert "warning  20 GiB free on the Windows drive C:, where the" in out
    assert "WSL grow; it needs about 30 GiB" in out
    assert out.endswith("exit 0")


@pytest.mark.parametrize(
    ("bases", "drives"),
    [
        (r"\\?\D:\wsl\ubuntu C:\Users\me\AppData\Local\wsl\{x}", ["C:", "D:"]),
        ("", ["C:"]),
    ],
)
def test_the_windows_drives_come_from_where_wsl_keeps_its_disks(
    tmp_path: Path, bases: str, drives: list[str]
) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"WSL_BASES": bases})
    assert re.findall(r"on the Windows drive (\w:)", out) == drives


@pytest.mark.parametrize(
    ("system", "fix"),
    [
        ("Ubuntu 24.04.3 LTS", "to /etc/docker/daemon.json, then: sudo systemctl restart docker"),
        ("Docker Desktop", "Docker Desktop, Settings, Docker Engine: add"),
    ],
)
def test_a_build_cache_without_a_limit_warns_with_the_right_keys(
    tmp_path: Path, system: str, fix: str
) -> None:
    env = wsl(tmp_path) | {
        "BUILDX_INSPECT": UNLIMITED,
        "BUILD_CACHE": "728.6GB",
        "ENGINE_SYSTEM": system,
    }
    out = doctor(tmp_path, env)
    assert "warning  Docker's build cache has no limit (it holds 678 GiB)" in out
    assert fix in out
    assert '"defaultMaxUsedSpace": "50GB"' in out
    assert "defaultKeepStorage" not in out
    assert "warning  Docker's build cache holds 678 GiB" in out
    assert out.endswith("ready, with 2 warning(s)\nexit 0")


@pytest.mark.parametrize(
    ("size", "gib"), [("1.2TB", 1117), ("512MB", 0), ("0B", 0), ("101.5GB", 94)]
)
def test_the_size_of_the_build_cache_is_read_in_every_unit(
    tmp_path: Path, size: str, gib: int
) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"BUILD_CACHE": size})
    assert f"ok       Docker's build cache {gib} GiB, limited to 50GiB" in out
    assert ("holds" in out) is (gib > 100)


def test_an_unreadable_limit_gets_a_note(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"BUILDX_INSPECT": "Name: default\n"})
    assert "note     the limit of Docker's build cache could not be read (it holds 7 GiB)" in out
    assert out.endswith("doctor: ready\nexit 0")


def test_the_space_mode_checks_only_the_room_and_stops_below_it(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path), args=("--space",))
    assert out.startswith("== room on the disks (scripts/doctor --space)\n")
    assert "kernel" not in out
    assert "Docker's build cache 7 GiB" in out
    assert out.endswith("exit 0")
    full = wsl(tmp_path / "2") | {"WINDOWS_KIB": str(3 * GIB_KIB)}
    out = doctor(tmp_path / "2", full, args=("--space",))
    assert "doctor: too little room for a heavy run" in out
    assert out.endswith("exit 1")
    out = doctor(tmp_path / "3", wsl(tmp_path / "3") | {"INFO_ERROR": "down"}, args=("--space",))
    assert out == "exit 0"


def test_rootless_docker_warns_and_selinux_gets_a_note(tmp_path: Path) -> None:
    security = "name=seccomp,profile=builtin name=rootless name=selinux name=cgroupns"
    out = doctor(tmp_path, linux(tmp_path) | {"ENGINE_SECURITY": security}, FEDORA)
    assert "warning  rootless Docker" in out
    assert "note     SELinux is on in Docker: the dev container labels the project itself" in out
    assert "chcon -Rt container_file_t" in out


def test_a_project_on_a_windows_drive_warns() -> None:
    script = ROOT / "scripts" / "doctor"
    bash = shutil.which("bash") or "bash"
    done = subprocess.run(  # noqa: S603 - the script's own function, a list without shell
        [
            bash,
            "-c",
            'source "$1" && host=wsl2 && check_project_path /mnt/c/Users/me/app',
            "-",
            script,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "warning  the project lies on a Windows drive (/mnt/c/Users/me/app)" in done.stdout


def test_it_does_not_run_in_the_dev_container(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"AQUARIUM_DEV_CONTAINER": "1"})
    assert "doctor: run it on the host, not in the dev container" in out
    assert out.endswith("exit 1")


@pytest.mark.parametrize(
    ("epoch", "hours", "minutes"),
    [
        (NOW, 1, 0),
        (NOW, 0, 0),
        (NOW, -5, -30),
        (951_825_600, 2, 0),
        (1_709_208_000, 0, 0),
        (0, 0, 0),
    ],
)
def test_the_engine_time_is_read_in_every_offset(epoch: int, hours: int, minutes: int) -> None:
    stamp = rfc3339(epoch, hours, minutes)
    if (hours, minutes) == (0, 0):
        stamp = stamp.replace("+00:00", "Z")
    bash = shutil.which("bash") or "bash"
    done = subprocess.run(  # noqa: S603 - the script's own function, a list without shell
        [bash, "-c", 'source "$1" && epoch_of "$2"', "-", ROOT / "scripts" / "doctor", stamp],
        capture_output=True,
        text=True,
        check=True,
    )
    assert int(done.stdout) == epoch


PINNED = "sha256:" + "a" * 64
OLDER = "sha256:" + "b" * 64
TARGETS = f"""[base_image]
name = "debian"
mirror = "ghcr.io/owner/project/debian"
index_digest = "{PINNED}"

[server]
image = "server"
index_digest = "sha256:{"c" * 64}"
"""


def listed(epoch: int) -> str:
    """A time as docker ls writes it."""
    zone = timezone(timedelta(hours=1))
    return datetime.fromtimestamp(epoch, tz=zone).strftime("%Y-%m-%d %H:%M:%S +0100 CET")


def test_every_docker_object_of_the_project_is_held_to_its_expiry_date(tmp_path: Path) -> None:
    """CTR-17: pinned and own stay; older pins, builds and old leftovers named; others untouched."""
    build = tmp_path / "project" / "config" / "build"
    build.mkdir(parents=True)
    (build / "targets.toml").write_text(TARGETS, encoding="utf-8")
    day = 86_400
    images = "\n".join(
        [
            f"i1|debian|trixie-slim|{PINNED}|261MB|{listed(NOW - 30 * day)}",
            f"i2|ghcr.io/owner/project/debian|<none>|{PINNED}|261MB|{listed(NOW - 30 * day)}",
            f"i3|debian|13-slim|{OLDER}|120MB|{listed(NOW - 40 * day)}",
            f"i4|project-dev|latest|<none>|2.8GB|{listed(NOW)}",
            f"i5|project-app|latest|<none>|612MB|{listed(NOW)}",
            f"i6|project-app|old|<none>|611MB|{listed(NOW - 9 * day)}",
            f"i7|nginx|latest|sha256:{'d' * 64}|50MB|{listed(NOW - 99 * day)}",
        ]
    )
    env = linux(tmp_path) | {
        "IMAGES": images,
        "DANGLING": "f00d|600MB",
        "CONTAINERS": "\n".join(
            [
                f"project-dev-run-1|exited|{listed(NOW - day)}|project",
                f"aquarium-e2e-serve-41-web|exited|{listed(NOW - 8 * day)}|",
                f"aquarium-e2e-db-77-server|running|{listed(NOW - day)}|",
                f"jellyfin|running|{listed(NOW - 99 * day)}|jellyfin",
            ]
        ),
        "VOLUMES": "project_config|project\naquarium-e2e-old|\nmedia|jellyfin",
        "VOLUME_MADE": rfc3339(NOW - 10 * day),
        "NETWORKS": "\n".join(
            [
                f"bridge|{listed(NOW - 99 * day)}|",
                f"project_default|{listed(NOW)}|project",
                f"aquarium-e2e-db-77|{listed(NOW - 2 * day)}|",
            ]
        ),
    }
    out = doctor(tmp_path, env)
    assert (
        "warning  image debian:13-slim (120MB): an older debian that "
        "config/build/targets.toml no longer pins" in out
    )
    assert "docker image rm debian:13-slim" in out
    assert "warning  image project-app:old (611MB): an older build of this project (CTR-17)" in out
    assert (
        "warning  image f00d (600MB): a build of this project "
        "without a name, replaced by a newer one" in out
    )
    assert (
        "container aquarium-e2e-serve-41-web, left by a test run, expired 1 day(s) ago (CTR-17)"
        in out
    )
    assert "docker rm -f aquarium-e2e-serve-41-web" in out
    assert (
        "note     container aquarium-e2e-db-77-server, left by a test run, expires in 6 day(s)"
        in out
    )
    assert "volume aquarium-e2e-old, left by a test run, expired 3 day(s) ago (CTR-17)" in out
    assert "note     network aquarium-e2e-db-77, left by a test run, expires in 5 day(s)" in out
    assert (
        "ok       Docker of this project: 2 pinned image(s), 5 of "
        "its own; 3 of other programs, not touched" in out
    )
    for other in ("nginx", "jellyfin", "media"):
        assert other not in out, other
    assert out.endswith("doctor: ready, with 5 warning(s)\nexit 0"), out


def test_a_wsl_disk_far_larger_than_its_content_warns(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"VHDX_GIB": "120"})
    assert (
        "warning  WSL's virtual disk is 120 GiB on drive C: but "
        "holds 40 GiB: 80 GiB to give back" in out
    )
    assert "wsl --manage Ubuntu --compact (WSL 3.0 and later; older: diskpart)" in out
    moved = doctor(
        tmp_path / "moved",
        wsl(tmp_path / "moved")
        | {
            "VHDX_GIB": "120",
            "VHDX_DRIVE": "d",
            "WSL_BASES": r"d:\Users\me\AppData\Local\wsl\{ecfcdd67}",
            "WSL_DISKS": r"Ubuntu|d:\Users\me\AppData\Local\wsl\{ecfcdd67}",
        },
    )
    assert "WSL's virtual disk is 120 GiB on drive D: but holds 40 GiB" in moved
    assert "Giving the room back to Windows" in out
    space = doctor(
        tmp_path / "space", wsl(tmp_path / "space") | {"VHDX_GIB": "120"}, args=("--space",)
    )
    assert "80 GiB to give back" in space
    assert space.endswith("exit 0"), space


def test_a_wsl_disk_that_cannot_be_found_gets_a_note(tmp_path: Path) -> None:
    out = doctor(tmp_path, wsl(tmp_path) | {"WSL_DISTRO_NAME": "Fedora"})
    assert (
        "note     the virtual disk of WSL could not be found; it "
        "grows and does not give room back by itself" in out
    )


def test_a_mac_hears_that_the_vm_disk_does_not_shrink(tmp_path: Path) -> None:
    out = doctor(tmp_path, mac(tmp_path))
    assert (
        "the Docker VM keeps its disk in a file on this Mac; it "
        "grows and does not give room back by itself" in out
    )
