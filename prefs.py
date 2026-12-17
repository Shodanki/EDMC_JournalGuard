# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The plugin's tab in EDMC's settings. Main thread only (EDMC calls plugin_prefs and prefs_changed there)."""

from __future__ import annotations

import os
import pathlib
import tkinter as tk
import webbrowser
from tkinter import filedialog
from typing import Any, Callable, Dict

import myNotebook as nb                                          # EDMC

from .texts import tl

PAD = 10


class Prefs:
    """The settings tab: its Tk variables, built in ``build`` and read back in ``values``."""

    def __init__(self, current: Dict[str, Any], data_dir: str, on_scan: Callable[[Callable[[str], None]], None],
                 version: str) -> None:
        self.current = current
        self.data_dir = data_dir
        self.on_scan = on_scan
        self.version = version
        self.enabled = tk.IntVar(value=1 if current.get("enabled") else 0)
        self.journal_dir = tk.StringVar(value=current.get("journal_dir") or "")
        self.netlog = tk.IntVar(value=1 if current.get("netlog") else 0)
        self.netlog_dir = tk.StringVar(value=current.get("netlog_dir") or "")
        self.scan_text = tk.StringVar(value="")

    def build(self, parent: Any) -> Any:
        """The nb.Frame EDMC shows as the plugin's tab."""
        frame = nb.Frame(parent)
        frame.columnconfigure(1, weight=1)
        row = 0
        nb.Label(frame, text="Journal Guard %s" % self.version).grid(row=row, column=0, columnspan=3, sticky=tk.W,
                                                                     padx=PAD, pady=(PAD, 0))
        row += 1
        nb.Checkbutton(frame, text=tl("Keep a running copy of the journal and report rewrites"),
                       variable=self.enabled).grid(row=row, column=0, columnspan=3, sticky=tk.W, padx=PAD)
        row = self._folder_row(frame, row + 1, tl("Journal folder:"), self.journal_dir)
        text = tl("Add the game's connection log (netLog) to reports - only times and kinds of connection lines")
        nb.Checkbutton(frame, text=text, variable=self.netlog).grid(row=row, column=0, columnspan=3, sticky=tk.W,
                                                                    padx=PAD, pady=(PAD, 0))
        row = self._folder_row(frame, row + 1, tl("netLog folder (the game's Logs folder):"), self.netlog_dir)
        nb.Button(frame, text=tl("Check my journals now"), command=self._scan).grid(
            row=row, column=0, sticky=tk.W, padx=PAD, pady=PAD)
        nb.Button(frame, text=tl("Open data folder"), command=self._open_data).grid(
            row=row, column=1, sticky=tk.W, pady=PAD)
        nb.Label(frame, textvariable=self.scan_text).grid(row=row + 1, column=0, columnspan=3, sticky=tk.W, padx=PAD)
        nb.Label(frame, text=incident_line(self.data_dir)).grid(
            row=row + 2, column=0, columnspan=3, sticky=tk.W, padx=PAD, pady=(0, PAD))
        return frame

    def _folder_row(self, frame: Any, row: int, label: str, var: Any) -> int:
        nb.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, padx=PAD)
        nb.EntryMenu(frame, textvariable=var).grid(row=row, column=1, sticky=tk.EW)
        nb.Button(frame, text=tl("Choose..."), command=lambda: self._choose(var)).grid(row=row, column=2, padx=PAD)
        return row + 1

    def _choose(self, var: Any) -> None:
        path = filedialog.askdirectory(initialdir=var.get() or None, mustexist=True)
        if path:
            var.set(path)

    def _scan(self) -> None:
        self.scan_text.set(tl("Checking the journals ..."))
        self.on_scan(self.scan_text.set)

    def _open_data(self) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        webbrowser.open(pathlib.Path(self.data_dir).as_uri())

    def values(self) -> Dict[str, Any]:
        """The settings as they stand in the tab."""
        return {"enabled": bool(self.enabled.get()), "journal_dir": self.journal_dir.get().strip(),
                "netlog": bool(self.netlog.get()), "netlog_dir": self.netlog_dir.get().strip()}


def incident_line(data_dir: str) -> str:
    """"Rewrites recorded: n, the last: <file>" from data/incidents/."""
    try:
        names = sorted(n for n in os.listdir(os.path.join(data_dir, "incidents")) if n.endswith(".json"))
    except OSError:
        names = []
    if not names:
        return tl("Rewrites recorded: none")
    return tl("Rewrites recorded: {n}, the last: {name}").format(n=len(names), name=names[-1][:-5])
