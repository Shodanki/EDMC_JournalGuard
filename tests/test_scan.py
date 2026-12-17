# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""scan.py: only real rewrites are found."""

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from JournalGuard import scan


def name_for(local):
    """The journal file name for a local start time."""
    return "Journal.%s.01.log" % local.strftime("%Y-%m-%dT%H%M%S")


class TestScan(unittest.TestCase):
    """Four files: one rewritten, one normal, one continuation part, one late but with LoadGame."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        base = datetime(2026, 12, 12, 16, 39, 54)
        for i, (late_min, part, events) in enumerate((
                (184, 1, ["Docked", "Music", "RefuelAll"]),
                (0, 1, ["Commander", "LoadGame", "Music"]),
                (90, 2, ["Music", "Scan"]),
                (30, 1, ["Music", "Commander", "LoadGame"]))):
            local = base + timedelta(hours=i * 5)
            utc = local.astimezone(timezone.utc) + timedelta(minutes=late_min)
            ts = utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            lines = [{"timestamp": ts, "event": "Fileheader", "part": part, "gameversion": "4.5.0.0",
                      "build": "r337337/r0 "}] + [{"timestamp": ts, "event": e} for e in events]
            with open(os.path.join(self.tmp, name_for(local)), "w") as fh:
                fh.write("".join(json.dumps(x) + "\n" for x in lines))
        with open(os.path.join(self.tmp, "Status.json"), "w") as fh:
            fh.write("{}")
        self.first = name_for(base)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_only_the_rewrite(self):
        rows = scan.scan(self.tmp)
        self.assertEqual([r["file"] for r in rows], [self.first])
        self.assertEqual(rows[0]["lost_minutes"], 184)
        self.assertEqual(rows[0]["next_events"], ["Docked", "Music", "RefuelAll"])

    def test_markdown(self):
        text = scan.to_markdown(scan.scan(self.tmp), scan.count_files(self.tmp))
        self.assertIn("1 of 4 journal files were rewritten", text)
        self.assertIn("about 184 minutes", text)
        self.assertIn(scan.RULE, text)

    def test_missing_folder(self):
        self.assertEqual(scan.scan(os.path.join(self.tmp, "none")), [])
        self.assertEqual(scan.main(["scan.py", os.path.join(self.tmp, "none")]), 2)


if __name__ == "__main__":
    unittest.main()
