import hashlib
from pathlib import Path

import pytest

from filesentinel.utils import (
    iter_par2_files,
    par2_create,
    par2_repair,
    par2_verify,
    sha256_file,
)

from .conftest import needs_par2


def test_sha256_file_matches_hashlib(tmp_path: Path):
    p = tmp_path / "f.bin"
    data = b"hello world\n" * 1000
    p.write_bytes(data)
    assert sha256_file(p) == hashlib.sha256(data).hexdigest()


def test_sha256_file_chunk_independence(tmp_path: Path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"x" * (65536 * 3 + 7))
    assert sha256_file(p, chunk=4096) == sha256_file(p, chunk=65536)


def test_iter_par2_files_sorted(tmp_path: Path):
    d = tmp_path / "par2"
    d.mkdir()
    (d / "redundancy.vol0+1.par2").write_bytes(b"vol")
    (d / "redundancy.par2").write_bytes(b"idx")
    files = iter_par2_files(d)
    assert [f.name for f in files] == ["redundancy.par2", "redundancy.vol0+1.par2"]


@needs_par2
def test_par2_verify(tmp_path: Path):
    src = tmp_path / "f.bin"
    src.write_bytes(b"data" * 1000)
    par2_dir = tmp_path / "par2"

    # no par2 set yet
    assert par2_verify(src, par2_dir) is False
    assert par2_repair(src, par2_dir) is False

    par2_create(src, par2_dir, recovery_pct=10)
    assert par2_verify(src, par2_dir) is True

    src.write_bytes(b"DATA" + b"data" * 999)
    assert par2_verify(src, par2_dir) is False


def test_par2_binary_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    src = tmp_path / "f.bin"
    src.write_bytes(b"data")
    with pytest.raises(RuntimeError, match="par2 binary not found"):
        par2_create(src, tmp_path / "par2", recovery_pct=10)


@needs_par2
def test_par2_supports_name_starting_with_dash(tmp_path: Path):
    src = tmp_path / "-f.bin"
    src.write_bytes(b"data" * 1000)
    par2_dir = tmp_path / "par2"

    par2_create(src, par2_dir, recovery_pct=10)
    assert par2_verify(src, par2_dir) is True
    src.write_bytes(b"DATA" + b"data" * 999)
    assert par2_repair(src, par2_dir) is True
    assert src.read_bytes() == b"data" * 1000
