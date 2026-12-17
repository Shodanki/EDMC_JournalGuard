<!--
This Source Code Form is subject to the terms of the Mozilla Public
License, v. 2.0. If a copy of the MPL was not distributed with this
file, You can obtain one at https://mozilla.org/MPL/2.0/.
SPDX-License-Identifier: MPL-2.0
Copyright (c) 2026 Shodanki
-->
# Releasing (maintainer)

Not part of the release ZIP (`docs/` is export-ignored).

1. Every second release: run the audit in CONTRIBUTING.md section 6 first and add its record line.
2. Raise `VERSION` in `version.py` (SemVer) and move the CHANGELOG section from "unreleased" to the date. One release commit.
3. CI green on `main`.
4. Tag `v<version>` on that commit.
5. Build the ZIP from git, with the plugin folder inside:

   ```
   git archive --format=zip --prefix=JournalGuard/ -o JournalGuard-v<version>.zip v<version>
   ```

6. List the ZIP: only run-time files, no tests, no `data/`, no `.pyc`. Note its SHA-256.
7. Check it on VirusTotal; 0 malicious and 0 suspicious.
8. Publish the GitHub release with the ZIP, its SHA-256 and the CHANGELOG section.
9. For the EDMC plugin browser listing: follow EDMC's current wiki and PLUGINS.md at that time.
