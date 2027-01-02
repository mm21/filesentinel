"""
Examples shown in `README.md`, updated by `doit examples`.
"""

from pytest import MonkeyPatch, mark

from .conftest import needs_par2


@needs_par2
@mark.example
def test_python_api(monkeypatch: MonkeyPatch):
    # example: off
    import pathlib

    from filesentinel.utils import console

    # progress bars vanish in a terminal, but leave blank lines when captured
    monkeypatch.setattr(console, "quiet", True)

    pathlib.Path("archive/docs").mkdir(parents=True)
    pathlib.Path("archive/docs/report.pdf").write_bytes(b"report" * 1000)
    pathlib.Path("archive/photo.jpg").write_bytes(b"photo" * 1000)

    # example: on
    from pathlib import Path

    from filesentinel import Archive

    archive = Archive(Path("archive"))

    # report differences from the manifest
    changes = archive.scan()
    for change in changes:
        if change.new:
            print(change.change_type, change.new.rel_path)
        elif change.old:
            print(change.change_type, change.old.path)

    # commit them, maintaining par2 data
    archive.apply(changes, par2=True)
    archive.manifest.update_index_sha()

    # simulate corruption
    photo = Path("archive/photo.jpg")
    photo.write_bytes(photo.read_bytes().replace(b"photo", b"ph0to", 1))

    # repair corrupted files
    report = archive.repair(archive.scan())
    assert report.ok
    print("repaired:", report.repaired)
    # example: off
    assert photo.read_bytes() == b"photo" * 1000
    assert archive.verify()
