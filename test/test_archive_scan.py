import os
import shutil
import time
from pathlib import Path

import pytest

from filesentinel import Archive, Par2Change

from .conftest import needs_par2


def _types(changes) -> list[str]:
    return sorted(c.change_type for c in changes)


def test_initial_scan_all_adds(archive: Archive):
    changes = archive.scan()
    assert _types(changes) == ["add", "add", "add"]


def test_clean_after_apply(archive: Archive):
    archive.apply(archive.scan())
    assert archive.scan() == []
    assert archive.verify() is True


def test_apply_does_not_create_par2_by_default(archive: Archive):
    archive.apply(archive.scan())
    assert archive.manifest.par2_sets == {}
    assert not archive.manifest.tree_root.exists()


def test_edit_detected(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())

    (archive_root / "a.txt").write_bytes(b"DIFFERENT\n")

    a2 = Archive(archive_root)
    changes = a2.scan()
    assert len(changes) == 1
    assert changes[0].change_type == "edit"
    assert changes[0].new
    assert changes[0].new.rel_path.as_posix() == "a.txt"


def test_move_detected(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())

    (archive_root / "a.txt").rename(archive_root / "renamed.txt")

    a2 = Archive(archive_root)
    changes = a2.scan()
    assert len(changes) == 1
    assert changes[0].change_type == "move"
    assert changes[0].old
    assert changes[0].new
    assert changes[0].old.path == "a.txt"
    assert changes[0].new.rel_path.as_posix() == "renamed.txt"


def test_delete_detected(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())

    (archive_root / "a.txt").unlink()

    a2 = Archive(archive_root)
    changes = a2.scan()
    assert len(changes) == 1
    assert changes[0].change_type == "delete"
    assert changes[0].old
    assert changes[0].old.path == "a.txt"


@needs_par2
def test_apply_records_par2_files(archive: Archive):
    archive.apply(archive.scan(), par2=True)
    # every referenced content digest has a recorded par2 set
    for fm in archive.manifest.entries.values():
        par2_dir = archive.manifest.map_digest(fm.digest)
        on_disk = sorted(p.name for p in par2_dir.iterdir() if p.is_file())
        recorded = sorted(archive.manifest.par2_sets[fm.digest])
        assert on_disk == recorded


@needs_par2
def test_scan_par2_detects_deleted_par2_file(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    digest = next(iter(a.manifest.entries.values())).digest
    par2_dir = a.manifest.map_digest(digest)
    victim = next(p for p in par2_dir.iterdir() if p.name.endswith(".par2"))
    victim.unlink()

    a2 = Archive(archive_root)
    changes = a2.scan_par2()
    assert any(c.change_type == "delete" and c.name == victim.name for c in changes)


@needs_par2
def test_scan_par2_detects_modified_par2_file(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    digest = next(iter(a.manifest.entries.values())).digest
    par2_dir = a.manifest.map_digest(digest)
    victim = next(p for p in par2_dir.iterdir() if p.name.endswith(".par2"))
    victim.write_bytes(b"corrupted")

    a2 = Archive(archive_root)
    changes = a2.scan_par2()
    assert any(c.change_type == "edit" and c.name == victim.name for c in changes)


@needs_par2
def test_apply_par2_rebuilds(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    digest = next(iter(a.manifest.entries.values())).digest
    par2_dir = a.manifest.map_digest(digest)
    victim = next(p for p in par2_dir.iterdir() if p.name.endswith(".par2"))
    victim.unlink()

    a2 = Archive(archive_root)
    par2_changes = a2.scan_par2()
    assert par2_changes
    a2.apply_par2(par2_changes)

    a3 = Archive(archive_root)
    assert a3.scan_par2() == []
    assert a3.verify() is True


def test_fast_mode_uses_size_mtime(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())

    target = archive_root / "a.txt"
    # bump mtime without changing content
    new_mtime = time.time() + 60
    os.utime(target, (new_mtime, new_mtime))

    a2 = Archive(archive_root)
    fast_changes = a2.scan(fast=True)
    # fast mode trusts stat: mtime mismatch -> emit edit even though content matches
    assert len(fast_changes) == 1
    assert fast_changes[0].change_type == "edit"

    # full mode rehashes -> sees content unchanged
    full_changes = a2.scan(fast=False)
    assert full_changes == []


@needs_par2
def test_apply_par2_shares_set_between_identical_files(archive_root: Path):
    content = (archive_root / "a.txt").read_bytes()
    (archive_root / "copy1.txt").write_bytes(content)

    # two identical files added at once
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    assert len(a.manifest.entries) == 4
    assert len(a.manifest.par2_sets) == 3

    # another one added once the set exists
    (archive_root / "copy2.txt").write_bytes(content)
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    assert len(a.manifest.par2_sets) == 3
    assert Archive(archive_root).verify() is True

    # the set is kept until the last file using it is gone
    digest = a.manifest.entries["a.txt"].digest
    (archive_root / "a.txt").unlink()
    (archive_root / "copy1.txt").unlink()
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    assert a.manifest.map_digest(digest).exists()

    (archive_root / "copy2.txt").unlink()
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    assert not a.manifest.map_digest(digest).exists()
    assert digest not in Archive(archive_root).manifest.par2_sets


def test_paths_and_config_from_custom_locations(archive_root: Path, tmp_path: Path):
    config_path = tmp_path / "custom.yaml"
    config_path.write_text("recovery_pct: 25\nignore_globs: ['sub/*']\n")
    manifest_path = tmp_path / "manifest"

    a = Archive(archive_root, manifest_path=manifest_path, config_path=config_path)
    assert a.manifest_path == manifest_path.resolve()
    assert a.config.recovery_pct == 25

    # ignored files aren't reported, and nothing is written to the archive
    changes = a.scan()
    assert [c.new.rel_path.as_posix() for c in changes if c.new] == ["a.txt", "b.txt"]
    a.apply(changes)
    assert (manifest_path / "manifest.yaml").exists()
    assert not (archive_root / ".filesentinel").exists()


def test_fast_mode_skips_matching_files(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())

    # corruption which preserves size and mtime is only found by a full scan
    target = archive_root / "a.txt"
    stat = target.stat()
    target.write_bytes(b"ALPHA\n")
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    a = Archive(archive_root)
    assert a.scan(fast=True) == []
    assert _types(a.scan()) == ["edit"]


@needs_par2
def test_apply_par2_keeps_set_of_moved_file(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    par2_sets = dict(a.manifest.par2_sets)

    (archive_root / "a.txt").rename(archive_root / "renamed.txt")
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    a = Archive(archive_root)
    assert "a.txt" not in a.manifest.entries
    assert "renamed.txt" in a.manifest.entries
    assert a.manifest.par2_sets == par2_sets
    assert a.verify() is True


@needs_par2
def test_apply_par2_replaces_set_of_edited_file(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)
    old_digest = a.manifest.entries["a.txt"].digest

    (archive_root / "a.txt").write_bytes(b"new content\n")
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    new_digest = a.manifest.entries["a.txt"].digest
    assert old_digest not in a.manifest.par2_sets
    assert not a.manifest.map_digest(old_digest).exists()
    assert new_digest in a.manifest.par2_sets
    assert Archive(archive_root).verify() is True


@needs_par2
def test_scan_par2_detects_added_par2_file(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    digest = a.manifest.entries["a.txt"].digest
    (a.manifest.map_digest(digest) / "extra.par2").write_bytes(b"extra")

    changes = Archive(archive_root).scan_par2()
    assert [(c.change_type, c.content_digest, c.name) for c in changes] == [
        ("add", digest, "extra.par2")
    ]


def test_apply_par2_skips_digest_not_in_manifest(archive: Archive):
    archive.apply(archive.scan())
    change = Par2Change("delete", content_digest="0" * 64, name="redundancy.par2")
    archive.apply_par2([change])
    assert archive.manifest.par2_sets == {}


def test_apply_par2_requires_intact_source(archive_root: Path, archive: Archive):
    archive.apply(archive.scan())
    digest = archive.manifest.entries["a.txt"].digest
    change = Par2Change("delete", content_digest=digest, name="redundancy.par2")

    (archive_root / "a.txt").write_bytes(b"corrupted\n")
    with pytest.raises(RuntimeError, match="run `repair` first"):
        archive.apply_par2([change])

    (archive_root / "a.txt").unlink()
    with pytest.raises(RuntimeError, match="source missing: a.txt"):
        archive.apply_par2([change])

    # no redundancy data was created from the bad source
    assert not archive.manifest.map_digest(digest).exists()


@needs_par2
def test_apply_par2_skips_empty_files(archive_root: Path):
    (archive_root / "empty.txt").touch()
    a = Archive(archive_root)
    a.apply(a.scan(), par2=True)

    a = Archive(archive_root)
    assert a.manifest.entries["empty.txt"].digest not in a.manifest.par2_sets
    assert len(a.manifest.par2_sets) == 3
    assert a.verify() is True


@needs_par2
def test_missing_par2_of_moved_and_deleted_files(archive_root: Path):
    a = Archive(archive_root)
    a.apply(a.scan())
    (archive_root / "a.txt").rename(archive_root / "moved.txt")
    (archive_root / "b.txt").unlink()

    a = Archive(archive_root)
    changes = a.scan()
    missing = a.scan_missing_par2(changes)
    assert [fm.path for fm in missing] == ["moved.txt", "sub/c.txt"]

    # files which vanish after the scan are skipped
    (archive_root / "sub" / "c.txt").unlink()
    a.apply(changes, par2=True)
    report = a.create_missing_par2(missing)
    assert report.created == ["moved.txt"]
    assert report.skipped == ["sub/c.txt"]
    assert list(a.manifest.par2_sets) == [a.manifest.entries["moved.txt"].digest]


def test_scan_skips_custom_manifest_folder(archive_root: Path):
    manifest_path = archive_root / "sub" / "meta"
    a = Archive(archive_root, manifest_path)
    a.apply(a.scan())
    # only the manifest folder itself is skipped, not others of the same name
    (archive_root / "meta").mkdir()
    (archive_root / "meta" / "d.txt").write_bytes(b"delta\n")

    a = Archive(archive_root, manifest_path)
    assert [c.new.rel_path.as_posix() for c in a.scan() if c.new] == ["meta/d.txt"]
    assert a.skipped_entries == []


@needs_par2
def test_entries_in_manifest_folder_are_kept(archive_root: Path):
    # create a manifest listing files which are now in its own folder, as done by
    # earlier versions, including the user's own
    manifest_path = archive_root / "meta"
    manifest_path.mkdir()
    (manifest_path / "user.txt").write_bytes(b"user file\n")
    outside = archive_root.parent / "outside"
    a = Archive(archive_root, outside)
    a.apply(a.scan(), par2=True)
    user_digest = a.manifest.entries["meta/user.txt"].digest
    shutil.copytree(outside, manifest_path, dirs_exist_ok=True)

    # not reported as deleted, even if the redundancy data is damaged
    a = Archive(archive_root, manifest_path)
    (a.manifest.map_digest(user_digest) / "extra.par2").write_bytes(b"extra")
    assert a.skipped_entries == ["meta/user.txt"]
    assert a.scan() == []
    assert a.verify() is True
    assert a.scan_missing_par2([]) == []

    # applying other changes keeps the entry, redundancy data and file
    (archive_root / "a.txt").unlink()
    a.apply(a.scan(), par2=True)
    a = Archive(archive_root, manifest_path)
    assert sorted(a.manifest.entries) == ["b.txt", "meta/user.txt", "sub/c.txt"]
    assert user_digest in a.manifest.par2_sets
    assert a.manifest.map_digest(user_digest).exists()
    assert (manifest_path / "user.txt").read_bytes() == b"user file\n"

    # a new file with the same content doesn't take the entry's place
    (archive_root / "copy.txt").write_bytes(b"user file\n")
    assert _types(a.scan()) == ["add"]
