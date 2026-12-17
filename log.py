# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The plugin's logger, as PLUGINS.md asks: ``<appname>.<plugin folder name>``; EDMC sets up its handlers."""

import logging
import os

try:
    from config import appname                                   # EDMC
except ImportError:                                              # outside EDMC (tests, scan.py)
    appname = "EDMarketConnector"

PLUGIN_NAME = os.path.basename(os.path.dirname(os.path.abspath(__file__)))
logger = logging.getLogger("%s.%s" % (appname, PLUGIN_NAME))
