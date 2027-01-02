Files sitting on disk for years quietly rot: a bit flips, a drive develops a bad sector, a sync tool truncates a file. Nothing reports an error &mdash; the file is simply no longer what you put there. Backups don't necessarily help, since a corrupted file gets faithfully backed up right over the good copy once the corruption goes unnoticed long enough.

FileSentinel treats an archive folder as content to be watched rather than merely stored. It records a SHA-256 manifest of every file and tells you exactly what changed since the last time you looked. If you opt into redundancy, it stores [par2](https://github.com/Parchive/par2cmdline) recovery data alongside the manifest so corrupted files can be repaired in place, without restoring from a backup.

Intentional changes are just as important as unintentional ones: adding, deleting, and renaming files are all reported, and renames are detected as `move` operations by digest rather than showing up as an unrelated delete/add pair.
