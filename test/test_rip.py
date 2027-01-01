"""
Tests for ripping disks, using a fake `ddrescue` and a regular file as the disk.
"""

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from filesentinel import Archive
from filesentinel.cli import app

DISK_CONTENT = b"disk content"

# logs its arguments, and succeeds if there's no `fail-<flag>` file for any of them
FAKE_DDRESCUE = """\
#!/bin/sh
bin=$(dirname "$0")
echo "$@" >> "$bin/log"
for arg in "$@"; do
  if [ -e "$bin/fail$arg" ]; then exit 1; fi
  src=$dest; dest=$map; map=$arg
done
cp "$src" "$dest"
"""


@pytest.fixture
def bin_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "bin"
    path.mkdir()
    ddrescue = path / "ddrescue"
    ddrescue.write_text(FAKE_DDRESCUE)
    ddrescue.chmod(0o755)
    monkeypatch.setenv("PATH", f"{path}{os.pathsep}{os.environ['PATH']}")
    return path


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    path = tmp_path / "disk"
    path.write_bytes(DISK_CONTENT)
    return path


def test_rip_adds_to_manifest(archive: Archive, bin_dir: Path, disk: Path):
    file = archive.rip_disk(disk, Path("disc.iso"))

    dest = archive.root / "disc.iso"
    assert file.path == dest
    assert dest.read_bytes() == DISK_CONTENT
    assert Archive(archive.root).manifest.entries["disc.iso"].digest == file.digest
    # only the fast pass was needed
    assert (bin_dir / "log").read_text() == f"-b 2048 -n {disk} {dest} {dest}.map\n"


def test_rip_scrapes_if_first_pass_fails(archive: Archive, bin_dir: Path, disk: Path):
    (bin_dir / "fail-n").touch()
    archive.rip_disk(disk, Path("disc.iso"))

    dest = archive.root / "disc.iso"
    assert dest.read_bytes() == DISK_CONTENT
    assert (bin_dir / "log").read_text().splitlines() == [
        f"-b 2048 -n {disk} {dest} {dest}.map",
        f"-b 2048 -d -r 3 {disk} {dest} {dest}.map",
    ]


def test_rip_rejects_invalid_destination(archive: Archive, bin_dir: Path, disk: Path):
    with pytest.raises(ValueError, match="inside archive root"):
        archive.rip_disk(disk, Path("../disc.iso"))
    with pytest.raises(FileExistsError):
        archive.rip_disk(disk, Path("a.txt"))
    with pytest.raises(FileNotFoundError):
        archive.rip_disk(disk, Path("discs/disc.iso"))

    assert not (bin_dir / "log").exists()
    assert (archive.root / "a.txt").read_bytes() == b"alpha\n"


def test_rip_requires_ddrescue(
    archive: Archive, disk: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(RuntimeError, match="ddrescue binary not found"):
        archive.rip_disk(disk, Path("disc.iso"))


@pytest.mark.usefixtures("bin_dir")
def test_rip_command(archive_root: Path, disk: Path):
    args = ["rip", str(archive_root), str(disk), "discs/disc.iso", "--parents"]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0, r.output
    assert "discs/disc.iso" in r.output
    assert (archive_root / "discs" / "disc.iso").read_bytes() == DISK_CONTENT
    assert "discs/disc.iso" in Archive(archive_root).manifest.entries
