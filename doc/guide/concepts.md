(concepts)=
# Concepts

## Archive layout

An archive is simply a folder of files, plus a manifest folder holding everything FileSentinel maintains:

```
archive/
├── docs/
│   └── report.pdf
├── photo.jpg
└── .filesentinel/
    ├── config.yaml
    ├── manifest.yaml
    ├── manifest.yaml.sha256
    └── tree/
        └── ab/
            └── cd/
                └── abcd1234.../
                    ├── redundancy.par2
                    └── redundancy.vol000+01.par2
```

The `.filesentinel` folder is excluded from scans. It can also live outside the archive root entirely &mdash; pass `--manifest` to keep it on separate media, for example when the archive itself is read-only or lives on removable storage.

Redundancy data is content-addressed: par2 sets live under `tree/` keyed by the digest of the file they protect, sharded 2 levels deep to keep directory sizes manageable. Identical files therefore share a single par2 set, and moving or renaming a file doesn't invalidate its redundancy data.

## Change types

A scan compares the files on disk against the manifest and reports:

| Change   | Meaning                                                       |
| -------- | ------------------------------------------------------------- |
| `add`    | File on disk, not in the manifest                              |
| `delete` | File in the manifest, missing from disk                        |
| `move`   | A delete and an add with the same digest, paired up            |
| `edit`   | Same path, different content: possible corruption       |

If a file is marked with `edit`, it means the content no longer matches what was recorded. If you did not change the file yourself, this is exactly the case `repair` addresses.
