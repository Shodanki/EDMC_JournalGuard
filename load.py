# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""Journal Guard - the layer EDMC talks to.

Elite Dangerous sometimes writes its current journal file anew under the same name in
the middle of a session, and everything written before is lost. This plugin keeps a
running copy of the journal in its own ``data`` folder, rescues the lost part, writes an
incident report per rewrite and can check all old journals. It only reads: nothing goes
to the game, nothing goes online, and the journal folder is never written.

Every hook catches and logs its own errors, so nothing escapes to EDMC.
"""

from __future__ import annotations

import functools
import os
import threading
import time
import tkinter as tk
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from . import prefs, settings, uithread, worker
from .log import logger
from .texts import tl
from .version import VERSION

NAME = "Journal Guard"
_s: Dict[str, Any] = {"dir": None, "data": None, "worker": None, "label": None, "prefs": None, "stopped": False}
RESTART_WAIT_S = 30.0
_lock = threading.Lock()          # one worker at a time: start, restart and stop take it


def _safe(default: Any = None) -> Callable:
    """A hook that logs its own errors instead of passing them to EDMC."""
    def _wrap(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def _hook(*args: Any, **kw: Any) -> Any:
            try:
                return fn(*args, **kw)
            except Exception:
                logger.exception("%s failed", fn.__name__)
                return default
        return _hook
    return _wrap


def _edmc_version() -> str:
    try:
        from config import appversion
        return str(appversion() if callable(appversion) else appversion)
    except Exception:
        return "?"


def _label(text: str) -> None:
    """Main thread: the line in EDMC's main window."""
    if _s["label"] is not None:
        _s["label"]["text"] = text


def _status_text() -> str:
    cur = settings.load()
    if not cur["enabled"]:
        return tl("Journal Guard: off")
    if not cur["journal_dir"] or not os.path.isdir(cur["journal_dir"]):
        return tl("Journal Guard: journal folder not found - see the settings")
    return tl("Journal Guard: watching the journal")


def _incident_text(inc: Dict[str, Any]) -> str:
    when = datetime.fromtimestamp(inc["detected"], timezone.utc).strftime("%H:%M")
    if inc.get("rescued"):
        return tl("Journal rewritten {time} UTC - {n} events rescued").format(time=when, n=inc["lost_events"])
    return tl("Journal rewritten {time} UTC - nothing to rescue").format(time=when)


def _on_incident(inc: Dict[str, Any]) -> None:
    """Worker thread: hand the main-window line to Tk."""
    uithread.ui(lambda: _label(_incident_text(inc)))


def _new_worker(cur: Dict[str, Any], old: Any = None) -> Optional[worker.Worker]:
    """A worker for these settings (not started), taking over the old one's follow-ups; None if off."""
    if not cur["enabled"] or not cur["journal_dir"] or not os.path.isdir(cur["journal_dir"]):
        return None
    netlog_dir: Optional[str] = cur["netlog_dir"] if cur["netlog"] and cur["netlog_dir"] else None
    w = worker.Worker(cur["journal_dir"], _s["data"], {"journalguard": VERSION, "edmc": _edmc_version()},
                      _on_incident, netlog_dir=netlog_dir)
    if old is not None:
        w.adopt(old)
    return w


def _run_worker(w: Optional[worker.Worker]) -> None:
    """Make ``w`` the worker and start it. Caller holds _lock.

    plugin_stop sets ``stopped`` first and then stops ``_s["worker"]``; this assigns first and then
    checks ``stopped`` - so a worker started while EDMC closes is always stopped by one of the two.
    """
    if w is None or _s["stopped"]:
        _s["worker"] = None
        return
    _s["worker"] = w
    w.start()
    logger.info("journal guard %s | watching %s%s", VERSION, w.guard.journal_dir,
                " (with netLog)" if w.netlog_dir else "")
    if _s["stopped"]:
        w.stop()


@_safe(default=NAME)
def plugin_start3(plugin_dir: str) -> str:
    """EDMC start: note the folders and start the worker; returns at once with the plugin's name."""
    _s["dir"] = plugin_dir
    _s["data"] = os.path.join(plugin_dir, "data")
    _s["stopped"] = False
    with _lock:
        if _s["worker"] is not None and _s["worker"].alive():
            logger.warning("journal guard: the earlier worker still runs - not starting a second one")
            return NAME
        _run_worker(_new_worker(settings.load()))
    return NAME


@_safe()
def plugin_stop() -> None:
    """EDMC closes: stop the worker and wait for it (at most 2 s). Takes no lock - see _run_worker."""
    uithread.unbind()
    _s["stopped"] = True
    w = _s["worker"]
    if w is not None:
        w.stop()


@_safe()
def plugin_app(parent: Any) -> Any:
    """One line in EDMC's main window: watching, off, or the last rewrite."""
    _s["label"] = tk.Label(parent, text=_status_text(), anchor=tk.W)
    uithread.bind(_s["label"])
    return _s["label"]


def _scan(show: Callable[[str], None]) -> None:
    """Main thread, from the settings tab: check all journals in a worker thread."""
    folder = settings.load()["journal_dir"]

    def _done(found: int, files: int, path: Optional[str]) -> None:
        if found < 0 or path is None:
            text = tl("The check failed - see the EDMC log")
        else:
            text = tl("{found} of {files} journal files were rewritten - report: {path}").format(
                found=found, files=files, path=os.path.basename(path))
        uithread.ui(lambda: show(text))

    worker.scan_async(folder, _s["data"], _done)


@_safe()
def plugin_prefs(parent: Any, cmdr: str, is_beta: bool) -> Any:
    """The settings tab."""
    _s["prefs"] = prefs.Prefs(settings.load(), _s["data"], _scan, VERSION)
    return _s["prefs"].build(parent)


@_safe()
def prefs_changed(cmdr: str, is_beta: bool) -> None:
    """Settings closed: store them and restart the worker with them."""
    if _s["prefs"] is None:
        return
    before = settings.load()
    settings.save(_s["prefs"].values())
    cur = settings.load()
    _label(_status_text())
    if cur == before and _s["worker"] is not None:
        return                                  # nothing changed: keep the worker and its pending follow-ups
    threading.Thread(target=_restart, name=worker.THREAD_PREFIX + "restart", daemon=True).start()


def _restart() -> None:
    """Worker thread: stop the running worker, then start one with the settings as they are now.

    Everything happens under _lock with what is current at that moment, so restarts in quick
    succession end with one worker on the newest settings. A worker that does not end within
    RESTART_WAIT_S stays the worker and nothing new starts: two guards never write one copy.
    """
    try:
        with _lock:
            if _s["stopped"]:
                return
            cur = settings.load()
            old = _s["worker"]
            if old is not None and not old.stop(RESTART_WAIT_S):
                logger.warning("journal guard: the old worker did not end - restart EDMC to apply the settings")
                return
            _run_worker(_new_worker(cur, old))
    except Exception:
        logger.exception("journal guard: restart failed")


@_safe()
def journal_entry(cmdr: str, is_beta: bool, system: str, station: str, entry: Dict[str, Any],
                  state: Dict[str, Any]) -> None:
    """Note that EDMC passed an event on - the report says whether it still does after a rewrite."""
    w = _s["worker"]
    if w is not None:
        w.delivered(time.time())
