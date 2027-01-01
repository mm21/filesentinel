import hashlib
from pathlib import Path

from filesentinel import Archive, File


def test_file_properties(archive_root: Path, archive: Archive):
    path = archive_root / "sub" / "c.txt"
    file = File(path, archive)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    assert file.path == path
    assert file.rel_path == Path("sub/c.txt")
    assert file.stat == path.stat()
    assert file.size == 500
    # loaded on demand
    assert file.digest == digest
    assert file.manifest_path == archive.manifest.map_digest(digest)
    assert file.par2_path == file.manifest_path / "redundancy.par2"
