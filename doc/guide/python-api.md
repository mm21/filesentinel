(python-api)=
# Python API

The CLI is a thin layer over the `Archive` class, which is usable directly:

<!-- pyprojkit-example-start test="test/test_examples.py::test_python_api" show="code" -->
```python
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
```
<!-- pyprojkit-example-end -->

Output:

<!-- pyprojkit-example-start test="test/test_examples.py::test_python_api" show="stdout" -->
```text
add docs/report.pdf
add photo.jpg
repaired: ['photo.jpg']
```
<!-- pyprojkit-example-end -->

`Archive.verify()` is a convenience for the common case: it returns `True` only if a full scan of both files and par2 data comes back clean.
