(manifest-integrity)=
# Manifest integrity

The manifest is the reference against which everything else is judged, so it gets a sidecar of its own: `manifest.yaml.sha256`, written whenever changes are applied. Every scan reports whether the manifest still matches its sidecar.

An unexpected mismatch means the manifest itself was modified or damaged, and its verdict about your files can't be trusted &mdash; worth noticing before concluding that a hundred files were edited.
