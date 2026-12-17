# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The worker thread: polls the Guard, writes the incident reports and their follow-up.

Everything here runs off EDMC's main thread and never touches Tk: each incident goes
to the ``on_incident`` callback, which the caller routes through ``uithread.ui``.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import guard, netlog, report, scan, status
from .log import logger

POLL_S = 2.0
FOLLOW_UP_S = 120.0          # after this the report says whether EDMC delivered events again
THREAD_PREFIX = "JournalGuard-"


class Worker:
    """One daemon thread that follows the journal folder until ``stop()``."""

    def __init__(self, journal_dir: str, data_dir: str, versions: Dict[str, Any],
                 on_incident: Callable[[Dict[str, Any]], None], netlog_dir: Optional[str] = None,
                 now: Callable[[], float] = time.time) -> None:
        self.journal_dir = journal_dir
        self.data_dir = data_dir
        self.versions = versions
        self.on_incident = on_incident
        self.netlog_dir = netlog_dir
        self.now = now
        self.guard = guard.Guard(journal_dir, data_dir, now=now)
        self.last_delivered: Optional[float] = None     # wall time of EDMC's last journal_entry call
        self._pending: List[Tuple[float, Dict[str, Any], Dict[str, Any]]] = []
        self._last_error: Optional[str] = None           # the same failure is logged once, not every 2 s
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ---- public
    def start(self) -> None:
        """Start the thread (returns at once)."""
        self._thread = threading.Thread(target=self._run, name=THREAD_PREFIX + "guard", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> bool:
        """Ask the thread to end and wait for it at most ``timeout`` seconds; True once it has ended."""
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            try:
                t.join(timeout)
            except RuntimeError:
                pass                            # not started yet: _run sees the stop and returns at once
        return t is None or not t.is_alive()

    def alive(self) -> bool:
        """True while the thread runs."""
        return self._thread is not None and self._thread.is_alive()

    def adopt(self, old: Any) -> None:
        """Take over an old worker's pending follow-ups and EDMC's last delivery (settings changed)."""
        self.last_delivered = old.last_delivered
        self._pending = list(old._pending)

    def delivered(self, wall: float) -> None:
        """Main thread, from journal_entry: EDMC passed an event on now."""
        self.last_delivered = wall

    # ---- the thread
    def _run(self) -> None:
        if self._stop.is_set():
            return                              # stopped before the thread ran: touch nothing
        try:
            self.handle(self.guard.start())
        except Exception:
            logger.exception("journal guard: start failed")
        while not self._stop.wait(POLL_S):
            self.step()

    def step(self) -> None:
        """One poll and the follow-ups that are due (one round of the thread, callable from tests)."""
        try:
            self.handle(self.guard.poll())
            self.follow_up()
            self._last_error = None
        except Exception as e:
            key = "%s: %s" % (type(e).__name__, e)
            if key != self._last_error:
                logger.exception("journal guard: poll failed (logged once until it changes)")
            self._last_error = key

    def handle(self, incidents: List[Dict[str, Any]]) -> None:
        """Report each incident: files, a WARNING in the log, the main-window line, a follow-up later."""
        for inc in incidents:
            extra = {"status": status.read(self.journal_dir), "netlog": None,
                     "edmc_last_delivered": self.last_delivered, "edmc_delivered_after": None}
            if self.netlog_dir:
                extra["netlog"] = netlog.extract(self.netlog_dir, inc["detected"])
            _, md = report.write(inc, self.data_dir, self.versions, extra)
            logger.warning("journal guard | %s was rewritten%s: %d events (~%s min) lost, %s - report %s",
                           inc["file"], " (found at start)" if inc["at_start"] else "", inc["lost_events"],
                           inc["lost_minutes"], "a copy was rescued" if inc["rescued"] else "no copy to rescue",
                           os.path.basename(md))
            self.on_incident(inc)
            if not inc["at_start"]:
                self._pending.append((inc["detected"] + FOLLOW_UP_S, inc, extra))

    def follow_up(self) -> None:
        """Write again the reports whose follow-up time has come: did EDMC deliver events after the rewrite?"""
        now = self.now()
        due = [p for p in self._pending if p[0] <= now]
        self._pending = [p for p in self._pending if p[0] > now]
        for _, inc, extra in due:
            extra["edmc_delivered_after"] = self.last_delivered is not None and self.last_delivered > inc["detected"]
            report.write(inc, self.data_dir, self.versions, extra)
            logger.info("journal guard | after the rewrite of %s EDMC %s", inc["file"],
                        "delivers events again" if extra["edmc_delivered_after"] else "delivered no event")


def run_scan(journal_dir: str, data_dir: str) -> Tuple[int, int, Optional[str]]:
    """Check all journals and write ``data/scans/scan-<UTC time>.md``: (rewrites, files, path)."""
    rows = scan.scan(journal_dir)
    files = scan.count_files(journal_dir)
    folder = os.path.join(data_dir, "scans")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "scan-%s.md" % datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(scan.to_markdown(rows, files))
    logger.info("journal guard | journal check: %d of %d files rewritten - %s", len(rows), files, path)
    return len(rows), files, path


def scan_async(journal_dir: str, data_dir: str, done: Callable[[int, int, Optional[str]], None]) -> None:
    """Run ``run_scan`` in its own daemon thread; ``done`` gets the result (route it through uithread.ui)."""
    def _work() -> None:
        try:
            done(*run_scan(journal_dir, data_dir))
        except Exception:
            logger.exception("journal guard: journal check failed")
            done(-1, 0, None)
    threading.Thread(target=_work, name=THREAD_PREFIX + "scan", daemon=True).start()
