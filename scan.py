# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""Check all existing journal files for past rewrites - from the plugin settings or as a script.

A journal file counts as rewritten when:

* its first line is a Fileheader with ``part`` 1,
* that Fileheader is more than 120 s later than the local start time in the file name, and
* none of its first 12 events is Commander, LoadGame or Continued.

A normal session file starts with Fileheader, Commander and LoadGame within seconds of
its name; a rewritten one starts later, straight with gameplay. The result is a Markdown
table for a ticket, with the rule written under it so a reader can judge it.

As a script: ``python scan.py`` checks the default journal folder on Windows; give the
folder as the only argument on other systems. Only reading, nothing is changed.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

NAME_RE = re.compile(r"^Journal\.(\d{4}-\d\d-\d\dT\d{6})\.(\d\d)\.log$")
LATE_S = 120
HEAD_EVENTS = 12
SESSION_START = {"Commander", "LoadGame", "Continued"}
RULE = ("Rule: the file's first Fileheader (part 1) is more than %d s later than the local start time in its "
        "name, and none of its first %d events is Commander, LoadGame or Continued." % (LATE_S, HEAD_EVENTS))


def default_journal_dir() -> Optional[str]:
    """The game's journal folder on Windows (Saved Games), or None when it isn't there."""
    home = os.environ.get("USERPROFILE")
    if not home:
        return None
    path = os.path.join(home, "Saved Games", "Frontier Developments", "Elite Dangerous")
    return path if os.path.isdir(path) else None


def _head(path: str) -> List[Dict[str, Any]]:
    """The first events of a file (unreadable lines skipped)."""
    out: List[Dict[str, Any]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(e, dict):
                    out.append(e)
                if len(out) > HEAD_EVENTS:
                    break
    except OSError:
        pass
    return out


def check_file(path: str) -> Optional[Dict[str, Any]]:
    """A table row when the file was rewritten, else None."""
    m = NAME_RE.match(os.path.basename(path))
    events = _head(path)
    if not m or not events or events[0].get("event") != "Fileheader" or events[0].get("part", 1) != 1:
        return None
    start = datetime.strptime(m.group(1), "%Y-%m-%dT%H%M%S").astimezone(timezone.utc)
    try:
        first = datetime.strptime(events[0].get("timestamp", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    late = (first - start).total_seconds()
    if late <= LATE_S or any(e.get("event") in SESSION_START for e in events[1:HEAD_EVENTS + 1]):
        return None
    return {"file": os.path.basename(path), "start_utc": start.strftime("%Y-%m-%d %H:%M"),
            "header_utc": first.strftime("%H:%M:%S"), "lost_minutes": round(late / 60.0),
            "game_version": events[0].get("gameversion"), "build": str(events[0].get("build") or "").strip(),
            "next_events": [e.get("event") for e in events[1:4]]}


def scan(journal_dir: str) -> List[Dict[str, Any]]:
    """Every rewritten journal file in the folder, oldest first."""
    try:
        names = sorted(n for n in os.listdir(journal_dir) if NAME_RE.match(n))
    except OSError:
        return []
    rows = []
    for name in names:
        row = check_file(os.path.join(journal_dir, name))
        if row:
            rows.append(row)
    return rows


def count_files(journal_dir: str) -> int:
    """How many journal files the folder holds."""
    try:
        return sum(1 for n in os.listdir(journal_dir) if NAME_RE.match(n))
    except OSError:
        return 0


def to_markdown(rows: List[Dict[str, Any]], files: int) -> str:
    """The table for a ticket: one row per rewrite, the totals and the rule."""
    out = ["# Journal rewrites found", "",
           "%d of %d journal files were rewritten mid-session; about %d minutes of events were lost in total."
           % (len(rows), files, sum(r["lost_minutes"] for r in rows)), ""]
    if rows:
        out += ["| File | Started (UTC) | Fileheader now (UTC) | Lost | Game version | Right after |",
                "|---|---|---|---|---|---|"]
        out += ["| `%s` | %s | %s | ~%d min | %s (%s) | %s |" % (
            r["file"], r["start_utc"], r["header_utc"], r["lost_minutes"], r["game_version"], r["build"],
            ", ".join(str(e) for e in r["next_events"])) for r in rows]
        out.append("")
    out += [RULE, ""]
    return "\n".join(out)


def main(argv: List[str]) -> int:
    """Script entry: check the folder given, or the default one; print the Markdown."""
    folder = argv[1] if len(argv) > 1 else default_journal_dir()
    if not folder or not os.path.isdir(folder):
        sys.stderr.write("Journal folder not found - give it as the only argument.\n")
        return 2
    sys.stdout.write(to_markdown(scan(folder), count_files(folder)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
