import os
import runpy
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from filesentinel import Archive
from filesentinel.cli import _format_size, app

from .conftest import needs_par2

runner = CliRunner()


def test_scan_apply_creates_no_par2_by_default(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output
    assert (archive_root / ".filesentinel" / "manifest.yaml").exists()

    a = Archive(archive_root)
    assert a.manifest.par2_sets == {}
    assert not a.manifest.tree_root.exists()

    # clean scan without --par2 verifies fine
    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 0, r.output


def test_scan_verify_ignores_par2_without_flag(archive_root: Path):
    root = str(archive_root)
    # populate with par2
    r = runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    digest = next(iter(a.manifest.entries.values())).digest
    par2_dir = a.manifest.map_digest(digest)
    victim = next(p for p in par2_dir.iterdir() if p.name.endswith(".par2"))
    victim.unlink()

    # verify without --par2 ignores the par2 damage
    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 0, r.output

    # verify with --par2 catches it
    r = runner.invoke(app, ["scan", root, "--verify", "--par2"])
    assert r.exit_code == 1
    assert "par2-delete" in r.output


@needs_par2
def test_scan_apply_with_par2_creates_redundancy(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    assert a.manifest.par2_sets
    for fm in a.manifest.entries.values():
        par2_dir = a.manifest.map_digest(fm.digest)
        assert par2_dir.exists()
        on_disk = sorted(p.name for p in par2_dir.iterdir() if p.is_file())
        recorded = sorted(a.manifest.par2_sets[fm.digest])
        assert on_disk == recorded


@needs_par2
def test_e2e_corrupt_and_repair(archive_root: Path):
    root = str(archive_root)
    # initial population with par2
    r = runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    assert r.exit_code == 0, r.output
    assert (archive_root / ".filesentinel" / "manifest.yaml").exists()

    # clean scan
    r = runner.invoke(app, ["scan", root, "--verify", "--par2"])
    assert r.exit_code == 0, r.output

    # corrupt
    target = archive_root / "a.txt"
    original = target.read_bytes()
    target.write_bytes(original + b"X")

    # scan reports edit; --verify exits non-zero
    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 1
    assert "edit" in r.output

    # repair restores
    r = runner.invoke(app, ["repair", root])
    assert r.exit_code == 0, r.output
    assert target.read_bytes() == original

    # verify clean again
    r = runner.invoke(app, ["scan", root, "--verify", "--par2"])
    assert r.exit_code == 0


def test_list_command(archive_root: Path):
    # no manifest yet -> empty list
    r = runner.invoke(app, ["list", str(archive_root)])
    assert r.exit_code == 0


def test_apply_writes_manifest_sha_sidecar(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    assert a.manifest.index_path.exists()
    assert a.manifest.index_sha_path.exists()
    assert a.manifest.read_index_sha() == a.manifest.compute_index_sha()


def test_scan_prints_unchanged_after_apply(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    r = runner.invoke(app, ["scan", root])
    assert r.exit_code == 0, r.output
    assert "manifest.yaml: unchanged" in r.output


def test_verify_passes_when_sidecar_matches(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 0, r.output
    assert "manifest.yaml: unchanged" in r.output


def test_verify_fails_when_manifest_tampered(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    # tamper with manifest.yaml (append a trailing comment so it remains valid YAML
    # and does not register any user-file changes)
    with a.manifest.index_path.open("a", encoding="utf-8") as f:
        f.write("# tampered\n")

    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 1
    assert "manifest.yaml: changed" in r.output


def test_verify_fails_when_sidecar_missing(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    a.manifest.index_sha_path.unlink()

    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 1
    assert "manifest.yaml: changed" in r.output


def test_apply_refreshes_sidecar_after_change(archive_root: Path):
    root = str(archive_root)
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    old_sha = a.manifest.read_index_sha()
    assert old_sha is not None

    # introduce a real user-file change so apply rewrites the manifest
    (archive_root / "new.txt").write_bytes(b"new content\n")
    r = runner.invoke(app, ["scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    new_sha = a.manifest.read_index_sha()
    assert new_sha is not None
    assert new_sha != old_sha
    assert new_sha == a.manifest.compute_index_sha()


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (1023, "1023 B"),
        (1536, "1.5 KiB"),
        (1024**4, "1.0 TiB"),
        (3 * 1024**5, "3.0 PiB"),
    ],
)
def test_format_size(size: int, expected: str):
    assert _format_size(size) == expected


def test_list_filters_entries(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])

    r = runner.invoke(app, ["list", root])
    assert r.exit_code == 0, r.output
    assert all(name in r.output for name in ["a.txt", "b.txt", "sub/c.txt"])
    assert "516 B" in r.output  # total

    r = runner.invoke(app, ["list", root, "--depth", "0"])
    assert "a.txt" in r.output
    assert "sub/c.txt" not in r.output

    r = runner.invoke(app, ["list", root, "sub/*"])
    assert "a.txt" not in r.output
    assert "sub/c.txt" in r.output


def test_scan_filters_changes(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])
    (archive_root / "a.txt").unlink()
    (archive_root / "sub" / "c.txt").unlink()
    (archive_root / "new.txt").write_bytes(b"new\n")

    # only the selected changes are shown and applied
    r = runner.invoke(app, ["scan", root, "a.*", "new.*", "--apply", "-y"])
    assert r.exit_code == 0, r.output
    assert "2 pending change(s)" in r.output
    assert "sub/c.txt" not in r.output
    assert sorted(Archive(archive_root).manifest.entries) == [
        "b.txt",
        "new.txt",
        "sub/c.txt",
    ]


def test_scan_shows_deletes_and_moves(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])
    (archive_root / "a.txt").unlink()
    (archive_root / "b.txt").rename(archive_root / "z.txt")

    r = runner.invoke(app, ["scan", root])
    assert r.exit_code == 0, r.output
    assert "b.txt -> z.txt" in r.output
    assert "add: 0  edit: 0  delete: 1  move: 1" in r.output


def test_scan_apply_asks_for_confirmation(archive_root: Path):
    root = str(archive_root)
    index_path = archive_root / ".filesentinel" / "manifest.yaml"

    r = runner.invoke(app, ["scan", root, "--apply"], input="n\n")
    assert r.exit_code == 1
    assert not index_path.exists()

    r = runner.invoke(app, ["scan", root, "--apply"], input="y\n")
    assert r.exit_code == 0, r.output
    assert index_path.exists()


@needs_par2
def test_scan_apply_rebuilds_damaged_par2(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    m = Archive(archive_root).manifest
    par2_dir = m.map_digest(m.entries["a.txt"].digest)
    (par2_dir / "redundancy.par2").write_bytes(b"corrupted")
    (par2_dir / "extra.par2").write_bytes(b"extra")

    r = runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    assert r.exit_code == 0, r.output
    assert "par2-edit" in r.output
    assert "par2-add" in r.output
    assert Archive(archive_root).verify() is True


def test_scan_reports_missing_manifest(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])
    Archive(archive_root).manifest.index_path.unlink()

    r = runner.invoke(app, ["scan", root, "--verify"])
    assert r.exit_code == 1
    assert "manifest.yaml: missing" in r.output


def test_repair_reports_unrepairable_and_extraneous(
    archive_root: Path, caplog: pytest.LogCaptureFixture
):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])

    r = runner.invoke(app, ["repair", root])
    assert r.exit_code == 0, r.output
    assert "archive matches manifest" in r.output

    (archive_root / "a.txt").unlink()
    (archive_root / "new.txt").write_bytes(b"new\n")
    r = runner.invoke(app, ["repair", root])
    assert r.exit_code == 1
    assert caplog.messages == ["extraneous new.txt", "unrepairable a.txt"]


# already imported by this module
@pytest.mark.filterwarnings("ignore:'filesentinel.cli' found in sys.modules")
def test_run_as_module(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(sys, "argv", ["filesentinel", "--help"])
    with pytest.raises(SystemExit) as e:
        runpy.run_module("filesentinel.cli", run_name="__main__")
    assert e.value.code == 0
    assert "filesentinel [OPTIONS] COMMAND" in capsys.readouterr().out


@needs_par2
def test_scan_apply_ignores_obsolete_damaged_par2(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    m = Archive(archive_root).manifest
    old_digests = [m.entries[p].digest for p in ("a.txt", "b.txt")]
    for digest in old_digests:
        (m.map_digest(digest) / "redundancy.par2").write_bytes(b"corrupted")

    (archive_root / "a.txt").write_bytes(b"edited\n")
    (archive_root / "b.txt").unlink()
    r = runner.invoke(app, ["scan", root, "--apply", "--par2", "-y"])
    assert r.exit_code == 0, r.output

    a = Archive(archive_root)
    assert sorted(a.manifest.par2_sets) == sorted(
        fm.digest for fm in a.manifest.entries.values()
    )
    assert not any(a.manifest.map_digest(d).exists() for d in old_digests)
    assert a.verify() is True
    assert a.manifest.read_index_sha() == a.manifest.compute_index_sha()


@needs_par2
def test_scan_par2_creates_missing_redundancy(archive_root: Path):
    root = str(archive_root)
    (archive_root / "copy.txt").write_bytes(b"alpha\n")
    (archive_root / "empty.txt").touch()
    runner.invoke(app, ["scan", root, "--apply", "-y"])

    # without --apply, only show what would be created
    r = runner.invoke(app, ["scan", root, "--par2"])
    assert r.exit_code == 0, r.output
    assert "4 file(s) without par2 redundancy" in r.output
    assert "sub/c.txt" in r.output
    assert "empty.txt" not in r.output
    assert not Archive(archive_root).manifest.tree_root.exists()

    r = runner.invoke(app, ["scan", root, "--par2", "--apply", "-y"])
    assert r.exit_code == 0, r.output
    assert "par2 redundancy created for 4 file(s)" in r.output
    a = Archive(archive_root)
    assert len(a.manifest.par2_sets) == 3
    assert a.verify() is True
    assert a.manifest.read_index_sha() == a.manifest.compute_index_sha()

    r = runner.invoke(app, ["scan", root, "--par2"])
    assert "without par2 redundancy" not in r.output

    # the new redundancy data works
    (archive_root / "sub" / "c.txt").write_bytes(b"gamma" * 99 + b"gamme")
    r = runner.invoke(app, ["repair", root])
    assert r.exit_code == 0, r.output
    assert (archive_root / "sub" / "c.txt").read_bytes() == b"gamma" * 100


@needs_par2
def test_scan_par2_creates_no_redundancy_for_unselected_files(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])
    (archive_root / "a.txt").write_bytes(b"ALPHA\n")

    # a.txt may be corrupted, and sub/c.txt isn't selected
    r = runner.invoke(app, ["scan", root, "b.txt", "--par2", "--apply", "-y"])
    assert r.exit_code == 0, r.output
    m = Archive(archive_root).manifest
    assert list(m.par2_sets) == [m.entries["b.txt"].digest]


@needs_par2
def test_scan_par2_refuses_redundancy_for_corrupted_file(
    archive_root: Path, caplog: pytest.LogCaptureFixture
):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])

    # corruption which --fast doesn't notice
    target = archive_root / "a.txt"
    stat = target.stat()
    target.write_bytes(b"ALPHA\n")
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    r = runner.invoke(app, ["scan", root, "--fast", "--par2", "--apply", "-y"])
    assert r.exit_code == 1
    assert "par2 redundancy created for 2 file(s)" in r.output
    assert any("a.txt" in m and "differs" in m for m in caplog.messages)

    a = Archive(archive_root)
    digest = a.manifest.entries["a.txt"].digest
    assert digest not in a.manifest.par2_sets
    assert not a.manifest.map_digest(digest).exists()
    assert a.manifest.read_index_sha() == a.manifest.compute_index_sha()


def test_scan_mentions_entries_in_manifest_folder(archive_root: Path):
    root = str(archive_root)
    manifest = str(archive_root / "sub")
    (archive_root / "sub" / "manifest.yaml").write_text(
        "files:\n- {path: sub/c.txt, digest: abcd, size: 1, mtime: 1}\n"
    )
    r = runner.invoke(app, ["-m", manifest, "scan", root, "--apply", "-y"])
    assert r.exit_code == 0, r.output
    assert "1 file(s) in the manifest folder aren't scanned" in r.output
    entries = Archive(archive_root, archive_root / "sub").manifest.entries
    assert sorted(entries) == ["a.txt", "b.txt", "sub/c.txt"]


@needs_par2
@pytest.mark.parametrize("fast", [False, True])
def test_verify_par2_fails_if_redundancy_missing(archive_root: Path, fast: bool):
    (archive_root / "empty.txt").touch()
    verify = ["scan", str(archive_root), "--verify", *(["--fast"] if fast else [])]
    runner.invoke(app, ["scan", str(archive_root), "--apply", "-y"])

    # only checked with --par2
    r = runner.invoke(app, verify)
    assert r.exit_code == 0, r.output

    r = runner.invoke(app, [*verify, "--par2"])
    assert r.exit_code == 1
    output = " ".join(r.output.split())
    assert "verification failed: 3 file(s) have no par2 redundancy" in output
    assert "scan --apply --par2" in output

    # only selected files count
    runner.invoke(app, ["scan", str(archive_root), "a.txt", "--apply", "--par2", "-y"])
    r = runner.invoke(app, [*verify, "--par2", "a.txt"])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, [*verify, "--par2", "a.txt", "b.txt"])
    assert r.exit_code == 1
    assert "(with the same paths)" in " ".join(r.output.split())

    # empty files don't need any
    runner.invoke(app, ["scan", str(archive_root), "--apply", "--par2", "-y"])
    r = runner.invoke(app, [*verify, "--par2"])
    assert r.exit_code == 0, r.output


@needs_par2
def test_verify_par2_advises_resolving_differences_first(archive_root: Path):
    root = str(archive_root)
    runner.invoke(app, ["scan", root, "--apply", "-y"])
    (archive_root / "a.txt").write_bytes(b"corrupted\n")

    # applying now would record the corrupted content
    r = runner.invoke(app, ["scan", root, "--verify", "--par2"])
    assert r.exit_code == 1
    output = " ".join(r.output.split())
    assert "2 file(s) have no par2 redundancy" in output
    assert "resolve the differences above first" in output
    assert "scan --apply --par2" not in output
