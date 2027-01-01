(redundancy-data)=
# Redundancy data

Par2 redundancy is optional and off by default, since generating it costs time and disk space proportional to the archive. Without it, FileSentinel still detects corruption &mdash; it just can't undo it.

The recovery target defaults to 10% of file size, meaning roughly that fraction of a file can be damaged and still recovered. Raise it for irreplaceable data or media you don't trust; lower it if space is tight.

Because the par2 files are themselves subject to the same rot they protect against, their digests are recorded in the manifest too. `scan --par2` verifies them, and `scan --par2 --apply` rebuilds any set that has drifted &mdash; from the current archive file, after confirming that file still matches its recorded digest. If it doesn't, the rebuild is refused: the user data is suspect and should go through `repair` first.
