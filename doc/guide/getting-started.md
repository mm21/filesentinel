(getting-started)=
# Getting started

First, install from PyPI:

```bash
pip install filesentinel
```

No system-level dependencies are required for the core functionality. FileSentinel just needs the `par2` binary on `PATH` for redundancy and repair, and `ddrescue` if you want to rip disks:

```bash
sudo apt install par2 gddrescue
```

Point it at a folder to take an initial snapshot, optionally creating par2 redundancy data as it goes:

```bash
filesentinel scan --apply --par2 /path/to/archive
```

Later, check whether anything has changed:

```bash
filesentinel scan /path/to/archive
```

And if a file has been corrupted, restore it from redundancy data:

```bash
filesentinel repair /path/to/archive
```
