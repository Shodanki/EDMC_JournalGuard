<!--
This Source Code Form is subject to the terms of the Mozilla Public
License, v. 2.0. If a copy of the MPL was not distributed with this
file, You can obtain one at https://mozilla.org/MPL/2.0/.
SPDX-License-Identifier: MPL-2.0
Copyright (c) 2026 Shodanki
-->
# Changelog

Versions follow [SemVer](https://semver.org): fixes raise the patch version, features the minor version.

## 0.1.0 - 2026-12-18

First version:
- running copy of the journal in `data/shadow/`;
- rewrite detection by the Fileheader and the file size, and rescue of the lost part to `data/rescued/`;
- incident report per rewrite (Markdown and JSON) with a paragraph for Frontier's issue tracker;
- optional netLog counts around a rewrite: times and kinds of connection lines only, no text of the netLog;
- the check of old journals, from the settings or as `scan.py`;
- settings tab and main-window line, in English and German.
