# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The incident report of one rewrite: JSON for tools, Markdown for a person and a ticket.

Both go to ``data/incidents/<UTC time>-<journal file>``. The report lists events by time
and name only and names the rescued file relative to the data folder, so it carries no
commander name, place or local user path. The rescued file itself does hold the full
journal lines - the README says so.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

TITLE = "Journal file rewritten mid-session"


def _iso(t: Optional[float]) -> str:
    if t is None:
        return "?"
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def base_name(incident: Dict[str, Any]) -> str:
    """The incident's file name without extension: detection time (UTC) and journal file."""
    stamp = datetime.fromtimestamp(incident["detected"], timezone.utc).strftime("%Y%m%d-%H%M%S")
    return "%s-%s" % (stamp, incident["file"][:-4])


def record(incident: Dict[str, Any], data_dir: str, versions: Dict[str, Any],
           extra: Dict[str, Any]) -> Dict[str, Any]:
    """The report's content: the incident, versions and the extra facts, paths relative to the data folder."""
    rec = dict(incident)
    if rec.get("rescued"):
        rec["rescued"] = os.path.relpath(rec["rescued"], data_dir).replace(os.sep, "/")
    rec["detected_utc"] = _iso(incident.get("detected"))
    rec["versions"] = dict(versions)
    rec.update(extra)
    return rec


def write(incident: Dict[str, Any], data_dir: str, versions: Dict[str, Any],
          extra: Dict[str, Any]) -> Tuple[str, str]:
    """Write (or write again, after the follow-up) the JSON and the Markdown; their paths."""
    rec = record(incident, data_dir, versions, extra)
    folder = os.path.join(data_dir, "incidents")
    os.makedirs(folder, exist_ok=True)
    base = os.path.join(folder, base_name(incident))
    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True)
    with open(base + ".md", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(markdown(rec))
    return base + ".json", base + ".md"


def _version(h: Optional[Dict[str, Any]]) -> str:
    if not h:
        return "?"
    return "%s (%s)" % (h.get("gameversion") or "?", str(h.get("build") or "?").strip())


def ticket_text(rec: Dict[str, Any]) -> str:
    """One English paragraph for Frontier's issue tracker."""
    old, new = rec.get("old_header") or {}, rec.get("new_header") or {}
    lost = rec.get("lost_minutes")
    parts = [
        "On %s the game restarted the current journal file `%s` under the same name." % (
            (new.get("timestamp") or "?").replace("T", " ").replace("Z", " UTC"), rec.get("file")),
        "The file now begins with a new Fileheader (part %s)%s." % (new.get("part") or "?", _after_header(rec)),
        "Everything written to it before - %d events since %s, about %s minutes - was gone from disk." % (
            rec.get("lost_events") or 0, (old.get("timestamp") or "?").replace("T", " ").replace("Z", " UTC"),
            "?" if lost is None else "%.0f" % lost),
        "Game version %s." % _version(new),
    ]
    edmc = rec.get("edmc_delivered_after")
    if edmc is False:
        parts.append("EDMC passed on no further journal events afterwards (it reads on past the new end of file).")
    net = rec.get("netlog") or {}
    if net.get("counts", {}).get("first_packet"):
        parts.append("The netLog shows %d server stalls (\"First packet received ... for a while\", up to %.1f s) "
                     "between 30 minutes before and 5 minutes after." % (net["counts"]["first_packet"],
                                                                         net.get("max_stall_s") or 0))
    return " ".join(parts)


SESSION_START = ("Commander", "LoadGame", "Continued")


def _after_header(rec: Dict[str, Any]) -> str:
    """What the first events after the new Fileheader show - only what they show."""
    names = [r.get("event") for r in rec.get("first_events") or [] if r.get("event") != "Fileheader"]
    if not names:
        return ""
    for name in SESSION_START:
        if name in names:
            return ", followed by a normal session start (%s)" % name
    return ", followed directly by gameplay events with no Commander, LoadGame or Continued"


def _events(rows: List[Dict[str, Any]]) -> List[str]:
    return ["| %s | %s |" % (r.get("timestamp") or "?", r.get("event") or "?") for r in rows] or ["| - | - |"]


def markdown(rec: Dict[str, Any]) -> str:
    """The report for a person: summary, ticket paragraph, events around the rewrite, state, versions."""
    old, new = rec.get("old_header") or {}, rec.get("new_header") or {}
    st = rec.get("status") or {}
    v = rec.get("versions") or {}
    lines = [
        "# %s - %s" % (TITLE, rec.get("file")), "",
        "| | |", "|---|---|",
        "| Detected | %s%s |" % (rec.get("detected_utc"), " (at EDMC start)" if rec.get("at_start") else ""),
        "| Old Fileheader | %s, game %s |" % (old.get("timestamp") or "?", _version(old)),
        "| New Fileheader | %s, game %s |" % (new.get("timestamp") or "?", _version(new)),
        "| Lost | %s events, ~%s min |" % (rec.get("lost_events"), rec.get("lost_minutes")),
        "| Size before / after | %s / %s bytes |" % (rec.get("size_before"), rec.get("size_after")),
        "| Rescued copy | %s |" % (rec.get("rescued") or "none (no copy of the lost part)"),
        "| EDMC delivered events afterwards | %s |" % _yes_no(rec.get("edmc_delivered_after")),
        "", "## For the ticket", "", ticket_text(rec), "",
        "## Last events before the rewrite", "", "| Time | Event |", "|---|---|"] + _events(
        rec.get("last_events") or []) + [
        "", "## First events after the rewrite", "", "| Time | Event |", "|---|---|"] + _events(
        rec.get("first_events") or []) + [
        "", "## Game state (Status.json)", "",
        "- Time: %s" % (st.get("timestamp") or "?"),
        "- Flags: %s" % (", ".join(st.get("flags") or []) or "-"),
        "- Flags2: %s" % (", ".join(st.get("flags2") or []) or "-"),
        "- GuiFocus: %s" % st.get("gui_focus"), ""] + _netlog_lines(rec.get("netlog")) + [
        "## Versions", "",
        "- Journal Guard %s, EDMC %s" % (v.get("journalguard", "?"), v.get("edmc", "?")), "",
        "This report holds no commander name, place or local path. The rescued copy holds the full "
        "journal lines (with your commander name and places): check it before you attach it.", ""]
    return "\n".join(lines)


def _yes_no(v: Any) -> str:
    return {True: "yes", False: "no - EDMC stalled"}.get(v, "not known yet (checked 120 s after detection)")


def _netlog_lines(net: Optional[Dict[str, Any]]) -> List[str]:
    if not net:
        return ["## netLog", "", "Not read (switched off in the settings).", ""]
    rows = ["| %s | %d | %s | %s |" % (k, n, net.get("first", {}).get(k, "-"), net.get("last", {}).get(k, "-"))
            for k, n in sorted(net.get("counts", {}).items())]
    return (["## netLog (%s to %s, times and kinds only)" % tuple(net.get("window") or ("?", "?")), "",
             "Files: %s" % (", ".join(net.get("files") or []) or "none found"),
             "Longest server stall: %s s" % net.get("max_stall_s"), "",
             "| Pattern | Count | First | Last |", "|---|---|---|---|"] + rows + [""]
            + ["    " + s for s in net.get("sample") or []] + [""])
