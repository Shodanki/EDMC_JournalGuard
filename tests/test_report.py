# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""status.py, netlog.py and report.py."""

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from JournalGuard import netlog, report, status


class TestStatus(unittest.TestCase):
    """Status.json flags as names."""

    def test_names(self):
        self.assertEqual(status.names(1 | 8 | 1 << 24, status.FLAGS), ["Docked", "ShieldsUp", "InMainShip"])
        self.assertEqual(status.names(1 << 21, status.FLAGS2), ["bit21"])
        self.assertEqual(status.names(True, status.FLAGS), [])

    def test_read(self):
        tmp = tempfile.mkdtemp()
        try:
            with open(os.path.join(tmp, "Status.json"), "w") as fh:
                json.dump({"timestamp": "2026-12-12T18:43:39Z", "Flags": 16777229, "Flags2": 0, "GuiFocus": 0}, fh)
            st = status.read(tmp)
            self.assertEqual(st["flags"], ["Docked", "LandingGearDown", "ShieldsUp", "InMainShip"])
            self.assertEqual((st["gui_focus"], st["timestamp"]), (0, "2026-12-12T18:43:39Z"))
            self.assertEqual(status.read(os.path.join(tmp, "none"))["flags"], [])
        finally:
            shutil.rmtree(tmp)


class TestNetlog(unittest.TestCase):
    """Window, counts, day rollover and redaction."""

    def test_sample_keeps_no_netlog_text(self):
        """Review 3: a sample line is time, kind and stall only - no text of the netLog line, whatever it holds."""
        out = {"counts": {k: 0 for k, _ in netlog.PATTERNS}, "first": {}, "last": {}, "max_stall_s": None,
               "sample": []}
        t = datetime(2026, 11, 22, 19, 39, 13, tzinfo=timezone.utc)
        secrets = ("10.1.2.3", "19364", "6970", "279851959327810", "2001:db8::1", "Some Cmdr", "5f2b9c0e",
                   "0xDEADBEEF12345678", "F1234567", "12345678", "token=abc")
        netlog._count(out, t, 'First packet received from 279851959327810 x 8 ((10.1.2.3:19364))EDServer#6970 '
                              'for a while (23.9s) [2001:db8::1]:443 {"CommanderName":"Some Cmdr"} session=5f2b9c0e')
        netlog._count(out, t, "Webserver request failed: https://x.example/api?token=abc&cmdr=F1234567 "
                              "0xDEADBEEF12345678 user 12345678")
        self.assertEqual(out["sample"], ["2026-11-22T19:39:13Z first_packet 23.9s",
                                         "2026-11-22T19:39:13Z webserver_failed"])
        for secret in secrets:
            self.assertFalse(any(secret in s for s in out["sample"]), secret)

    def test_extract(self):
        tmp = tempfile.mkdtemp()
        try:
            name = "netLog.2026-11-22T230000.01.log"
            start = netlog.name_start_utc(name)
            t0 = start + timedelta(minutes=50)        # the rewrite, maybe after midnight UTC
            rows = []
            for minutes, text in ((-40, "UploadJournal: upload 2 lines of journal (163)"),
                                  (-20, "First packet received from 279851959327810 x 8 [0/2]((10.1.2.3:19364))"
                                        "EDServer#6970 for a while (23.9s)"),
                                  (-5, "First packet received from 1 x 8 for a while (28.5s)"),
                                  (-1, "TransmitJournal: error on receive"),
                                  (2, "Webserver request failed: code 0, details ''"),
                                  (9, "2 machines overdue")):
                t = t0 + timedelta(minutes=minutes)
                rows.append("{%sGMT 1.0s} %s\n" % (t.strftime("%H:%M:%S"), text))
            with open(os.path.join(tmp, name), "w") as fh:
                fh.write("====\nLogs/%s (part 1)\n" % name + "".join(rows))
            out = netlog.extract(tmp, t0.timestamp())
            self.assertEqual(out["files"], [name])
            self.assertEqual(out["counts"], {"first_packet": 2, "transmit_error": 1, "upload_journal": 0,
                                             "webserver_failed": 1, "machines_overdue": 0})
            self.assertEqual(out["max_stall_s"], 28.5)
            self.assertEqual(len(out["sample"]), 4)
            self.assertFalse(any("10.1.2.3" in s or "6970" in s for s in out["sample"]))
            self.assertEqual(netlog.extract(os.path.join(tmp, "none"), t0.timestamp())["files"], [])
        finally:
            shutil.rmtree(tmp)

    def test_day_rollover(self):
        tmp = tempfile.mkdtemp()
        try:
            name = "netLog.2026-11-22T120000.01.log"
            start = netlog.name_start_utc(name)
            late = start.replace(hour=23, minute=59, second=0)
            early = late + timedelta(minutes=2)
            with open(os.path.join(tmp, name), "w") as fh:
                fh.write("{%sGMT 1s} TransmitJournal: error a\n{%sGMT 2s} TransmitJournal: error b\n"
                         % (late.strftime("%H:%M:%S"), early.strftime("%H:%M:%S")))
            out = netlog.extract(tmp, early.timestamp(), before=60, after=60)
            self.assertEqual(out["counts"]["transmit_error"], 1)
            self.assertEqual(out["first"]["transmit_error"], early.strftime("%Y-%m-%dT%H:%M:%SZ"))
        finally:
            shutil.rmtree(tmp)


def incident(tmp):
    """An incident as guard.py returns it."""
    return {"file": "Journal.2026-12-12T163954.01.log",
            "detected": datetime(2026, 12, 12, 18, 43, 42, tzinfo=timezone.utc).timestamp(), "at_start": False,
            "old_header": {"timestamp": "2026-12-12T15:39:54Z", "gameversion": "4.5.0.0", "build": "r337337/r0 ",
                           "part": 1},
            "new_header": {"timestamp": "2026-12-12T18:43:40Z", "gameversion": "4.5.0.0", "build": "r337337/r0 ",
                           "part": 1},
            "size_before": 912345, "size_after": 812, "lost_events": 2412, "lost_minutes": 183.77,
            "rescued": os.path.join(tmp, "rescued", "Journal.2026-12-12T163954.01.before-20261212T184342Z.log"),
            "last_events": [{"timestamp": "2026-12-12T18:43:01Z", "event": "Music"}],
            "first_events": [{"timestamp": "2026-12-12T18:43:40Z", "event": "Fileheader"},
                             {"timestamp": "2026-12-12T18:43:41Z", "event": "Docked"}]}


class TestReport(unittest.TestCase):
    """The JSON and Markdown of one incident."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_write(self):
        inc = incident(self.tmp)
        extra = {"status": {"flags": ["Docked"], "flags2": [], "gui_focus": 0, "timestamp": None},
                 "netlog": None, "edmc_last_delivered": None, "edmc_delivered_after": False}
        js, md = report.write(inc, self.tmp, {"journalguard": "0.1.0", "edmc": "6.1.2"}, extra)
        self.assertTrue(js.endswith(os.path.join("incidents", "20261212-184342-Journal.2026-12-12T163954.01.json")))
        with open(js, encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertEqual(rec["rescued"], "rescued/Journal.2026-12-12T163954.01.before-20261212T184342Z.log")
        self.assertEqual(rec["lost_events"], 2412)
        with open(md, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("about 184 minutes", text)
        self.assertIn("EDMC passed on no further journal events", text)
        self.assertIn("| 2026-12-12T18:43:41Z | Docked |", text)
        self.assertNotIn(self.tmp, text)

    def test_ticket_with_netlog(self):
        rec = report.record(incident(self.tmp), self.tmp, {}, {
            "netlog": {"counts": {"first_packet": 12}, "max_stall_s": 28.5}, "edmc_delivered_after": True})
        text = report.ticket_text(rec)
        self.assertIn("12 server stalls", text)
        self.assertIn("between 30 minutes before and 5 minutes after", text)
        self.assertNotIn("EDMC passed on no further", text)

    def test_ticket_says_only_what_the_events_show(self):
        """Review 7: "no Commander, LoadGame or Continued" only when the first events show it."""
        inc = incident(self.tmp)
        rows = [{"timestamp": "2026-12-12T18:43:40Z", "event": e} for e in ("Fileheader", "Music", "FSDJump")]
        inc["first_events"] = rows
        self.assertIn("with no Commander, LoadGame or Continued", report.ticket_text(report.record(inc, self.tmp,
                                                                                                   {}, {})))
        inc["first_events"] = rows[:1] + [{"timestamp": "2026-12-12T18:43:41Z", "event": "LoadGame"}]
        text = report.ticket_text(report.record(inc, self.tmp, {}, {}))
        self.assertNotIn("with no Commander", text)
        self.assertIn("followed by a normal session start (LoadGame)", text)
        inc["first_events"] = []
        text = report.ticket_text(report.record(inc, self.tmp, {}, {}))
        self.assertNotIn("followed", text)


if __name__ == "__main__":
    unittest.main()
