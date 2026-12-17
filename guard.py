# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The running copy of the journal and the rewrite detection.

Elite Dangerous sometimes starts its current journal file again under the same
name in the middle of a session: the file then begins with a new Fileheader and
everything written before is gone from disk. The Guard copies every complete line
of the newest journal file into ``data/shadow/<same name>``. When the file's first
line (its Fileheader) changes, or the file becomes shorter than what was copied,
the shadow is moved to ``data/rescued/`` - it holds exactly the lost part - and an
incident dict is returned.

Plain Python: no EDMC, no Tk. The journal folder is only read, never written.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

JOURNAL_RE = re.compile(r"^Journal\.\d{4}-\d\d-\d\dT\d{6}\.\d\d\.log$")
SHADOW_DAYS = 14                    # running copies older than this are deleted at start
RESCUED_CAP = 500 * 1024 * 1024     # bytes kept in data/rescued/, the oldest file goes first
EDGE = 20                           # events listed before and after the rewrite
HEAD_MAX = 64 * 1024                # a Fileheader line is far shorter

Incident = Dict[str, Any]


def newest_journal(journal_dir: str) -> Optional[str]:
    """The newest ``Journal.<date>T<time>.<part>.log`` in the folder (names sort by time), or None."""
    try:
        names = [n for n in os.listdir(journal_dir) if JOURNAL_RE.match(n)]
    except OSError:
        return None
    return os.path.join(journal_dir, max(names)) if names else None


def first_line(path: str) -> Optional[bytes]:
    """The file's first line with its newline, or None while it is incomplete or unreadable."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(HEAD_MAX)
    except OSError:
        return None
    end = head.find(b"\n")
    return head[:end + 1] if end >= 0 else None


def parse_header(raw: Optional[bytes]) -> Optional[Dict[str, Any]]:
    """The fields of a Fileheader line that matter for a report, or None."""
    e = _event(raw) if raw else None
    if not e or e.get("event") != "Fileheader":
        return None
    return {k: e.get(k) for k in ("timestamp", "gameversion", "build", "part", "Odyssey", "language")}


def epoch(ts: Any) -> Optional[float]:
    """A journal timestamp (``2026-12-12T18:43:40Z``) as seconds since 1970, or None."""
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def _event(raw: bytes) -> Optional[Dict[str, Any]]:
    try:
        e = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None
    return e if isinstance(e, dict) else None


def brief_events(data: bytes) -> List[Dict[str, Any]]:
    """Time and name of every journal line in ``data`` - nothing else, so a report shows no names or places."""
    out = []
    for raw in data.splitlines():
        e = _event(raw)
        if e is not None:
            out.append({"timestamp": e.get("timestamp"), "event": e.get("event")})
    return out


def prune(data_dir: str, now: float, keep: Optional[str] = None, cap: int = RESCUED_CAP) -> None:
    """Delete running copies older than SHADOW_DAYS (never ``keep``) and keep data/rescued/ under ``cap``."""
    shadow = os.path.join(data_dir, "shadow")
    for name in _listdir(shadow):
        path = os.path.join(shadow, name)
        if name != keep and now - _mtime(path) > SHADOW_DAYS * 86400:
            _remove(path)
    rescued = os.path.join(data_dir, "rescued")
    files = sorted((os.path.join(rescued, n) for n in _listdir(rescued)), key=_mtime)
    total = sum(_size(p) for p in files)
    while files and total > cap:
        path = files.pop(0)
        total -= _size(path)
        _remove(path)


def _listdir(path: str) -> List[str]:
    try:
        return [n for n in os.listdir(path) if os.path.isfile(os.path.join(path, n))]
    except OSError:
        return []


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


class Guard:
    """Follows the newest journal file, keeps its running copy and reports rewrites.

    ``start()`` once, then ``poll()`` every few seconds, both from one worker thread.
    Each returns a list of incident dicts (see ``_incident``).
    """

    def __init__(self, journal_dir: str, data_dir: str, now: Callable[[], float] = time.time) -> None:
        self.journal_dir = journal_dir
        self.data_dir = data_dir
        self.now = now
        self.current: Optional[str] = None      # the journal file followed
        self._header: Optional[bytes] = None    # its first line when it was attached
        self._offset = 0                        # bytes of it copied into the shadow

    # ---- public
    def start(self) -> List[Incident]:
        """Prune old copies and attach to the newest journal file, continuing its copy from an earlier run.

        A copy whose first line differs from the file's means the game rewrote the file while
        EDMC was closed: that copy is rescued and reported with ``at_start``.
        """
        for sub in ("shadow", "rescued", "incidents", "scans"):
            os.makedirs(os.path.join(self.data_dir, sub), exist_ok=True)
        path = newest_journal(self.journal_dir)
        prune(self.data_dir, self.now(), keep=os.path.basename(path) if path else None)
        if path is None:
            return []
        return self._attach(path, at_start=True)

    def poll(self) -> List[Incident]:
        """Copy what the game appended; switch to a new session file; report a rewrite."""
        path = newest_journal(self.journal_dir)
        if path is None:
            return []
        if path != self.current:
            return self._attach(path, at_start=False)
        line = first_line(path)
        if line is None:
            return []                           # the game is writing the first line right now
        if self._header is None:
            self._header = line
        if line != self._header or _size(path) < self._offset:
            return [self._rewrite(path, line, at_start=False)]
        self._copy()
        return []

    # ---- inside
    def _shadow(self, path: str) -> str:
        return os.path.join(self.data_dir, "shadow", os.path.basename(path))

    def _attach(self, path: str, at_start: bool) -> List[Incident]:
        """Follow ``path``: continue an existing copy of it, or rescue a copy that no longer matches."""
        self.current, self._header, self._offset = path, first_line(path), 0
        shadow = self._shadow(path)
        if self._header is None and os.path.exists(shadow):
            self.current = None                 # first line still being written: compare on the next poll
            return []
        if self._header is None or not os.path.exists(shadow):
            self._copy()
            return []
        old = first_line(shadow)
        if parse_header(old) is None:
            self._rescue(shadow)                # not a copy from a file's start: keep it aside, copy anew
            self._copy()
            return []
        if old == self._header and _size(shadow) <= _size(path):
            self._offset = _size(shadow)        # the copy is a prefix of the file: go on from its end
            self._copy()
            return []
        self._header = old
        return [self._rewrite(path, first_line(path) or b"", at_start)]

    def _copy(self) -> None:
        """Append every complete line after the offset to the shadow."""
        if self.current is None or self._header is None:
            return
        try:
            with open(self.current, "rb") as fh:
                fh.seek(self._offset)
                data = fh.read()
        except OSError:
            return
        end = data.rfind(b"\n")
        if end < 0:
            return
        shadow = self._shadow(self.current)
        if not os.path.exists(shadow) and self._offset:
            self._offset = 0                    # the copy was deleted: build it again from the file's start
            self._copy()
            return
        os.makedirs(os.path.dirname(shadow), exist_ok=True)
        try:
            size = os.path.getsize(shadow) if os.path.exists(shadow) else 0
        except OSError:
            return                              # unknown size: a cut-back could empty the copy, so write later
        try:
            with open(shadow, "ab") as out:     # a buffered write may fail only when the file is closed
                out.write(data[:end + 1])
        except OSError:
            try:
                os.truncate(shadow, size)       # no half-written lines: the next poll writes them whole
            except OSError:
                pass
            return
        self._offset += end + 1

    def _rescue(self, shadow: str) -> Optional[str]:
        """Move the shadow to data/rescued/ under a name that says when it was rescued."""
        if _size(shadow) == 0:
            return None
        stamp = datetime.fromtimestamp(self.now(), timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        base = os.path.join(self.data_dir, "rescued", "%s.before-%s" % (os.path.basename(shadow)[:-4], stamp))
        os.makedirs(os.path.dirname(base), exist_ok=True)
        target, n = base + ".log", 1
        while os.path.exists(target):
            n += 1
            target = "%s-%d.log" % (base, n)
        os.replace(shadow, target)
        return target

    def _rewrite(self, path: str, new_line: bytes, at_start: bool) -> Incident:
        """The file was written anew: rescue the old copy, start a new one, describe what happened."""
        shadow = self._shadow(path)
        size_before = self._offset or _size(shadow)
        rescued = self._rescue(shadow)
        lost = b""
        if rescued:
            with open(rescued, "rb") as fh:
                lost = fh.read()
        old_header = self._header
        self._header, self._offset = (new_line or None), 0
        self._copy()
        new = b""
        if os.path.exists(shadow):
            with open(shadow, "rb") as fh:
                new = fh.read(HEAD_MAX * 4)
        return self._incident(path, old_header, new_line, size_before, rescued, lost, new, at_start)

    def _incident(self, path: str, old_header: Optional[bytes], new_header: Optional[bytes], size_before: int,
                  rescued: Optional[str], lost: bytes, new: bytes, at_start: bool) -> Incident:
        old_h, new_h = parse_header(old_header), parse_header(new_header)
        t_old = epoch(old_h and old_h.get("timestamp"))
        t_new = epoch(new_h and new_h.get("timestamp"))
        lost_events = brief_events(lost)
        return {
            "file": os.path.basename(path), "detected": self.now(), "at_start": at_start,
            "old_header": old_h, "new_header": new_h,
            "size_before": size_before, "size_after": _size(path), "rescued": rescued,
            "lost_events": len(lost_events),
            "lost_minutes": round((t_new - t_old) / 60.0, 2) if t_old is not None and t_new is not None else None,
            "last_events": lost_events[-EDGE:], "first_events": brief_events(new)[:EDGE],
        }
