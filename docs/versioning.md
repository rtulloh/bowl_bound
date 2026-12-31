# Version information

The current release is **1.1.4**. Python packaging and public display versions
both use **1.1.4**. Its immutable Git tag is `v1.1.4`.

`bowl_bound.__version__`, project metadata and API OpenAPI metadata use the
Python form. Frontend package/lock metadata and `bowl_bound.DISPLAY_VERSION`
use the public form. Browser players can identify the current release from the
[release notes](../RELEASE_NOTES.md). For source or CLI play, print the public
version from the source root with:

```sh
.venv/bin/python -c "from bowl_bound import DISPLAY_VERSION; print(DISPLAY_VERSION)"
```

Application version numbers are not save compatibility profiles. The release retains
`bowl-bound-m33-v2` and the existing save schema. Current saves bind semantic
team metadata so corrected chart CSV data may resume when the recorded commands
replay to the same engine state; legacy saves without that metadata still
require their original chart content. Keep copies of saves and the earlier
version before upgrading. Version 1.1.4 does not certify historical chart
accuracy. Never delete/reuse an already published tag.

Published releases use stable `MAJOR.MINOR.PATCH` identifiers and the existing
`MAJOR.MINOR.PATCH-alpha.N` public form (Python uses `MAJOR.MINOR.PATCHaN`).
Numeric components do not contain leading zeroes. Python and frontend versions
must agree before a release is published. Other prerelease forms require
explicit support.
