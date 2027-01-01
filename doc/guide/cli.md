(cli)=
# CLI

Global options apply to all commands and come before the command name:

```bash
filesentinel --manifest /media/backup/archive-manifest scan /path/to/archive
```

- `--manifest`, `-m`: path to the manifest folder (default: `<root>/.filesentinel`)
- `--config`, `-c`: path to the config file (default: `<manifest>/config.yaml`)

Most commands accept trailing glob patterns to restrict the paths considered, matched against archive-relative posix paths:

```bash
filesentinel scan /path/to/archive 'docs/*.pdf'
```

## `list`

Show the manifest contents without touching the disk:

```bash
filesentinel list /path/to/archive
```

Use `--depth`/`-d` to limit how deep into the tree to report.

## `scan`

Walk the archive, hash its files, and report differences from the manifest:

```bash
filesentinel scan /path/to/archive
```

- `--fast`: skip hashing for files whose size and mtime both match the manifest. Much faster for large archives, but blind to corruption that preserves both &mdash; use it for routine checks, not for integrity audits.
- `--par2`: also scan the par2 redundancy data itself for damage, and maintain it when combined with `--apply`.
- `--apply`: update the manifest to reflect the detected changes, prompting first unless `-y`/`--yes` is given.
- `--verify`: exit with a nonzero status if anything differs, for use in cron jobs and CI.

Applying with `--par2` keeps redundancy data in sync: par2 sets are created for new content and dropped once no manifest entry references their digest.

## `repair`

Scan the archive and restore files reported as `edit` from their par2 sets:

```bash
filesentinel repair /path/to/archive
```

Each repaired file has its par2 set rebuilt afterward, since `par2 repair` consumes it. Files that are missing outright, or whose damage exceeds the available redundancy, are reported as unrepairable and cause a nonzero exit status. Files on disk but not in the manifest are reported as extraneous and left alone.

## `rip`

Rip a disk to an `.iso` inside the archive and add it to the manifest, using `ddrescue` with a conservative two-pass strategy (a fast pass without scraping, then a scraping pass with retries only if needed):

```bash
filesentinel rip /path/to/archive /dev/sr0 discs/backup-2015.iso --parents
```
