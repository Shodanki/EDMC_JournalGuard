# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The game's connection log (netLog) around a rewrite - only if the commander switches it on.

Only lines that match a fixed list of connection patterns are counted, and only in a
window around the rewrite. The netLog carries IP addresses, server and account IDs:
every line kept as a sample goes through ``redact`` first, and nothing else of the file
leaves this module. The folder is only read.

netLog lines look like ``{16:43:47GMT 174.959s} First packet received ... (23.9s)``: a
time of day in UTC. The date comes from the file name (local start time).
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

NAME_RE = re.compile(r"^netLog\.(\d{4}-\d\d-\d\dT\d{6})\.\d\d\.log$")
LINE_RE = re.compile(r"^\{(\d\d):(\d\d):(\d\d)GMT [\d.]+s\} (.*)$")
PATTERNS: Tuple[Tuple[str, "re.Pattern[str]"], ...] = (
    ("first_packet", re.compile(r"First packet received .* for a while \((\d+(?:\.\d+)?)s\)")),
    ("transmit_error", re.compile(r"TransmitJournal: error")),
    ("upload_journal", re.compile(r"UploadJournal:")),
    ("webserver_failed", re.compile(r"Webserver request failed")),
    ("machines_overdue", re.compile(r"machines overdue")),
)
SAMPLE_MAX = 10
_REDACT = (
    (re.compile(r'"CommanderName"\s*:\s*"[^"]*"'), '"CommanderName":"<removed>"'),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<removed>"),
    (re.compile(r"\[?\b[0-9a-fA-F]{0,4}(?::[0-9a-fA-F]{0,4}){2,7}\b\]?(?::\d+)?"), "<removed>"),
    (re.compile(r"EDServer#\d+"), "EDServer#<removed>"),
    (re.compile(r"\b\d{9,}\b"), "<removed>"),
)


def redact(line: str) -> str:
    """The line without IP addresses, ports, server numbers, long IDs and commander names."""
    for pat, repl in _REDACT:
        line = pat.sub(repl, line)
    return line


def name_start_utc(name: str) -> Optional[datetime]:
    """The UTC start of a netLog file from its name (the name carries local time), or None."""
    m = NAME_RE.match(name)
    if not m:
        return None
    return datetime.strptime(m.group(1), "%Y-%m-%dT%H%M%S").astimezone(timezone.utc)


def _lines(path: str, start: datetime):
    """(UTC time, text) of every timed line; the date rolls on when the time of day goes back."""
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    prev = None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                m = LINE_RE.match(raw.rstrip("\r\n"))
                if not m:
                    continue
                tod = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                if prev is not None and tod < prev - 3600:
                    day += timedelta(days=1)
                prev = tod
                yield day + timedelta(seconds=tod), m.group(4)
    except OSError:
        return


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def extract(log_dir: str, t_utc: float, before: float = 1800, after: float = 300) -> Dict[str, Any]:
    """Counts, first and last time per pattern, the longest server stall and a redacted sample
    of the netLog lines between ``before`` seconds before and ``after`` seconds after ``t_utc``."""
    lo = datetime.fromtimestamp(t_utc - before, timezone.utc)
    hi = datetime.fromtimestamp(t_utc + after, timezone.utc)
    out: Dict[str, Any] = {"files": [], "counts": {k: 0 for k, _ in PATTERNS}, "first": {}, "last": {},
                           "max_stall_s": None, "sample": [], "window": [_iso(lo), _iso(hi)]}
    for name, start in _candidates(log_dir, lo, hi):
        out["files"].append(name)
        for t, text in _lines(os.path.join(log_dir, name), start):
            if lo <= t <= hi:
                _count(out, t, text)
    return out


def _candidates(log_dir: str, lo: datetime, hi: datetime) -> List[Tuple[str, datetime]]:
    """netLog files that may hold lines of the window: started before its end, at most 2 days before it."""
    try:
        names = os.listdir(log_dir)
    except OSError:
        return []
    found = []
    for name in sorted(names):
        start = name_start_utc(name)
        if start is not None and lo - timedelta(days=2) <= start <= hi:
            found.append((name, start))
    return found


def _count(out: Dict[str, Any], t: datetime, text: str) -> None:
    for key, pat in PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        out["counts"][key] += 1
        out["first"].setdefault(key, _iso(t))
        out["last"][key] = _iso(t)
        if key == "first_packet":
            stall = float(m.group(1))
            out["max_stall_s"] = max(out["max_stall_s"] or 0.0, stall)
        if len(out["sample"]) < SAMPLE_MAX:
            out["sample"].append("%s %s" % (_iso(t), redact(text)))
        return
