# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The plugin's settings in EDMC's config: only its own keys, all starting with ``journalguard_``.

The journal folder is a setting of its own (default: the game's folder on Windows), so the
plugin reads no EDMC key but its own.
"""

from __future__ import annotations

from typing import Any, Dict

from . import scan

try:
    from config import config                                    # EDMC
except ImportError:                                              # outside EDMC (tests)
    config = None

PREFIX = "journalguard_"
ENABLED = PREFIX + "enabled"
JOURNAL_DIR = PREFIX + "journal_dir"
NETLOG = PREFIX + "netlog"
NETLOG_DIR = PREFIX + "netlog_dir"
KEYS = (ENABLED, JOURNAL_DIR, NETLOG, NETLOG_DIR)


def load() -> Dict[str, Any]:
    """The settings now, with their defaults: on, the game's journal folder, netLog off."""
    if config is None:
        return {"enabled": True, "journal_dir": scan.default_journal_dir() or "", "netlog": False, "netlog_dir": ""}
    return {
        "enabled": bool(config.get_int(ENABLED, default=1)),
        "journal_dir": config.get_str(JOURNAL_DIR, default="") or scan.default_journal_dir() or "",
        "netlog": bool(config.get_int(NETLOG, default=0)),
        "netlog_dir": config.get_str(NETLOG_DIR, default="") or "",
    }


def save(values: Dict[str, Any]) -> None:
    """Store the settings (main thread, from prefs_changed)."""
    if config is None:
        return
    config.set(ENABLED, 1 if values.get("enabled") else 0)
    config.set(JOURNAL_DIR, str(values.get("journal_dir") or ""))
    config.set(NETLOG, 1 if values.get("netlog") else 0)
    config.set(NETLOG_DIR, str(values.get("netlog_dir") or ""))
