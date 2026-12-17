# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The hand-over from the worker thread to Tk.

EDMC allows a thread exactly one Tk call, ``event_generate()`` (PLUGINS.md), and none while
it shuts down. Workers queue a function with ``ui()``; the main thread runs the queue when the
virtual event arrives. Before ``bind()`` (no window yet) updates wait in the queue.
"""

from __future__ import annotations

import queue
import threading
from typing import Any, Callable

from .log import logger

try:
    from config import config                                    # EDMC
except ImportError:                                              # outside EDMC (tests)
    config = None

EVENT = "<<JournalGuardUpdate>>"
QUEUE_MAX = 50
_queue: "queue.Queue[Callable[[], Any]]" = queue.Queue()
_target: Any = None


def shutting_down() -> bool:
    """EDMC is closing (``config.shutting_down`` is a property, not a function)."""
    return bool(getattr(config, "shutting_down", False))


def bind(widget: Any) -> None:
    """Main thread, from plugin_app: run the queue whenever the event reaches the top-level window."""
    global _target
    _target = widget.winfo_toplevel()
    _target.bind(EVENT, drain, add="+")
    drain()


def unbind() -> None:
    """From plugin_stop: no more events are sent."""
    global _target
    _target = None


def ui(fn: Callable[[], Any]) -> None:
    """Run ``fn`` on Tk's main thread; from a worker the only Tk call is ``event_generate``."""
    if shutting_down() or _queue.qsize() >= QUEUE_MAX:
        return
    _queue.put(fn)
    target = _target
    if target is None:
        return
    if threading.current_thread() is threading.main_thread():
        drain()
        return
    try:
        target.event_generate(EVENT, when="tail")
    except Exception:
        pass                                     # the window is gone: nothing left to update


def drain(_event: Any = None) -> None:
    """Main thread: run every queued update."""
    while True:
        try:
            fn = _queue.get_nowait()
        except queue.Empty:
            return
        if shutting_down():
            continue
        try:
            fn()
        except Exception:
            logger.exception("UI update failed")
