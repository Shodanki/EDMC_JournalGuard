<!--
This Source Code Form is subject to the terms of the Mozilla Public
License, v. 2.0. If a copy of the MPL was not distributed with this
file, You can obtain one at https://mozilla.org/MPL/2.0/.
SPDX-License-Identifier: MPL-2.0
Copyright (c) 2026 Shodanki
-->
# Security

Journal Guard only reads files: the game's journal folder, `Status.json`, and - if you switch it on - the game's netLog folder. It writes only into its own `data` folder. It has no network code and starts no programs.

If you find a way it could write elsewhere, leak data from the netLog into a report, or block or crash EDMC, please report it privately: use GitHub's **Report a vulnerability** (Security tab of the repository) instead of a public issue. You get an answer within a week.
