# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""Tests of Journal Guard."""

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# EDMC loads the plugin folder as a package of its folder name; the tests do the same,
# whatever the checkout folder is called.
if "JournalGuard" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("JournalGuard", os.path.join(ROOT, "__init__.py"),
                                                   submodule_search_locations=[ROOT])
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["JournalGuard"] = _mod
    _spec.loader.exec_module(_mod)
