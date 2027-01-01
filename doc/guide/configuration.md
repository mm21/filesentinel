(configuration)=
# Configuration

Optional `config.yaml`, living in the manifest folder by default:

```yaml
# par2 redundancy target, as a percentage of file size
recovery_pct: 10

# glob patterns to exclude from scans, relative to the archive root
ignore_globs:
  - "**/*.tmp"
  - "cache/**"
```
