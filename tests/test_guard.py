# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""guard.py: the shadow copy and the rewrite detection, on temp folders."""

import json
import os
import shutil
import tempfile
import unittest

from JournalGuard import guard

NAME = "Journal.2026-12-12T163954.01.log"


def line(ts, event, **kw):
    """One journal line as bytes."""
    e = {"timestamp": ts, "event": event}
    e.update(kw)
    return (json.dumps(e) + "\n").encode()


def header(ts, version="4.5.0.0"):
    """A Fileheader line."""
    return line(ts, "Fileheader", part=1, gameversion=version, build="r337337/r0 ")


class Clock:
    """A clock the test moves."""

    def __init__(self, t=1765550000.0):
        self.t = t

    def __call__(self):
        return self.t


class GuardTest(unittest.TestCase):
    """A Guard on a temp journal folder and a temp data folder."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jg-")
        self.jdir = os.path.join(self.tmp, "journal")
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.jdir)
        self.clock = Clock()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, data, name=NAME, mode="wb"):
        with open(os.path.join(self.jdir, name), mode) as fh:
            fh.write(data)

    def shadow(self, name=NAME):
        with open(os.path.join(self.data, "shadow", name), "rb") as fh:
            return fh.read()

    def guard(self):
        g = guard.Guard(self.jdir, self.data, now=self.clock)
        return g, g.start()

    def old_session(self):
        return (header("2026-12-12T15:39:54Z", "4.4.2.1") + line("2026-12-12T15:40:00Z", "Commander", Name="X")
                + line("2026-12-12T15:40:01Z", "LoadGame") + line("2026-12-12T16:00:00Z", "Scan"))


class TestCopy(GuardTest):
    """The running copy."""

    def test_append_copies_complete_lines_only(self):
        self.write(self.old_session())
        g, inc = self.guard()
        self.assertEqual(inc, [])
        self.assertEqual(self.shadow(), self.old_session())
        self.write(b'{"timestamp":"2026-12-12T16:01:00Z","event":"FSDJ', mode="ab")
        self.assertEqual(g.poll(), [])
        self.assertEqual(self.shadow(), self.old_session())
        self.write(b'ump"}\n', mode="ab")
        g.poll()
        self.assertTrue(self.shadow().endswith(b'"FSDJump"}\n'))

    def test_new_session_is_no_incident(self):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(header("2026-12-12T18:00:00Z") + line("2026-12-12T18:00:01Z", "LoadGame"),
                   name="Journal.2026-12-12T190000.01.log")
        self.assertEqual(g.poll(), [])
        self.assertTrue(g.current.endswith("Journal.2026-12-12T190000.01.log"))
        self.assertEqual(self.shadow(), self.old_session())          # the old shadow is kept

    def test_missing_folder(self):
        shutil.rmtree(self.jdir)
        g, inc = self.guard()
        self.assertEqual((inc, g.poll()), ([], []))


class TestRewrite(GuardTest):
    """The game writes the file anew under the same name."""

    def test_rewrite_is_rescued(self):
        self.write(self.old_session())
        g, _ = self.guard()
        new = header("2026-12-12T18:43:40Z") + line("2026-12-12T18:43:41Z", "Docked")
        self.write(new)
        inc = g.poll()
        self.assertEqual(len(inc), 1)
        i = inc[0]
        with open(i["rescued"], "rb") as fh:
            self.assertEqual(fh.read(), self.old_session())
        self.assertEqual(i["lost_events"], 4)
        self.assertAlmostEqual(i["lost_minutes"], 183.77, places=2)
        self.assertEqual((i["size_before"], i["size_after"]), (len(self.old_session()), len(new)))
        self.assertEqual(i["old_header"]["gameversion"], "4.4.2.1")
        self.assertEqual(i["new_header"]["gameversion"], "4.5.0.0")
        self.assertEqual([e["event"] for e in i["last_events"]], ["Fileheader", "Commander", "LoadGame", "Scan"])
        self.assertEqual([e["event"] for e in i["first_events"]], ["Fileheader", "Docked"])
        self.assertFalse(i["at_start"])
        self.assertEqual(self.shadow(), new)
        self.assertEqual(g.poll(), [])

    def test_rewrite_longer_than_old_offset(self):
        self.write(header("2026-12-12T15:39:54Z"))
        g, _ = self.guard()
        self.write(header("2026-12-12T18:43:40Z") + b"".join(line("2026-12-12T18:44:00Z", "Music")
                                                             for _ in range(10)))
        self.assertEqual(len(g.poll()), 1)

    def test_header_still_being_written(self):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(b'{"timestamp":"2026-12-12T18:43:40Z","event":"Filehea')
        self.assertEqual(g.poll(), [])
        self.write(header("2026-12-12T18:43:40Z"))
        self.assertEqual(len(g.poll()), 1)

    def test_shorter_with_same_header(self):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(header("2026-12-12T15:39:54Z", "4.4.2.1"))
        self.assertEqual(len(g.poll()), 1)

    def test_two_rewrites_keep_two_rescued_files(self):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(header("2026-12-12T18:43:40Z") + line("2026-12-12T18:43:41Z", "Docked"))
        a = g.poll()[0]["rescued"]
        self.write(header("2026-12-12T18:50:00Z") + line("2026-12-12T18:50:01Z", "Undocked"))
        b = g.poll()[0]["rescued"]
        self.assertNotEqual(a, b)
        self.assertTrue(os.path.exists(a) and os.path.exists(b))

    def test_shadow_deleted_while_running(self):
        """Review 1+2: a deleted copy (or data folder) is rebuilt from the file's start - no false incident later."""
        self.write(self.old_session())
        g, _ = self.guard()
        shutil.rmtree(self.data)
        self.write(line("2026-12-12T16:10:00Z", "FSDJump"), mode="ab")
        self.assertEqual(g.poll(), [])
        whole = self.old_session() + line("2026-12-12T16:10:00Z", "FSDJump")
        self.assertEqual(self.shadow(), whole)
        _, inc = self.guard()
        self.assertEqual(inc, [])
        self.assertEqual(self.shadow(), whole)

    def test_broken_copy_at_start_is_no_incident(self):
        """Review 1: a copy that does not start with a Fileheader is not a rewrite; it is copied again."""
        self.write(self.old_session())
        os.makedirs(os.path.join(self.data, "shadow"))
        with open(os.path.join(self.data, "shadow", NAME), "wb") as fh:
            fh.write(line("2026-12-12T16:00:00Z", "Scan"))
        _, inc = self.guard()
        self.assertEqual(inc, [])
        self.assertEqual(self.shadow(), self.old_session())
        rescued = os.listdir(os.path.join(self.data, "rescued"))        # re-review 4: kept, not deleted
        self.assertEqual(len(rescued), 1)
        with open(os.path.join(self.data, "rescued", rescued[0]), "rb") as fh:
            self.assertEqual(fh.read(), line("2026-12-12T16:00:00Z", "Scan"))

    def test_failed_write_leaves_no_partial_bytes(self):
        """Review 6: a write that fails half-way is cut back, so the next poll does not duplicate it."""
        self.check_failed_write(at_close=False)

    def test_failed_close_leaves_no_partial_bytes(self):
        """Re-review 3: a buffered write fails only when the file is closed - cut back all the same."""
        self.check_failed_write(at_close=True)

    def test_unreadable_size_writes_nothing(self):
        """Re-review B4: if the copy's size cannot be read, nothing is written (a cut-back could empty it)."""
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(line("2026-12-12T16:10:00Z", "FSDJump"), mode="ab")
        real = os.path.getsize

        def broken(path):
            if os.sep + "shadow" + os.sep in path:
                raise OSError("busy")
            return real(path)
        guard.os.path.getsize = broken
        try:
            self.assertEqual(g.poll(), [])
        finally:
            guard.os.path.getsize = real
        self.assertEqual(self.shadow(), self.old_session())
        g.poll()
        self.assertEqual(self.shadow(), self.old_session() + line("2026-12-12T16:10:00Z", "FSDJump"))

    def check_failed_write(self, at_close):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(line("2026-12-12T16:10:00Z", "FSDJump"), mode="ab")
        real_open = open

        class Half:
            def __init__(self, fh):
                self.fh = fh

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.fh.close()
                if at_close and a[0] is None:
                    raise OSError("disk full")

            def write(self, data):
                self.fh.write(data[:10])
                if not at_close:
                    raise OSError("disk full")

        def fake_open(path, mode="r", *a, **kw):
            fh = real_open(path, mode, *a, **kw)
            return Half(fh) if mode == "ab" else fh

        guard.open = fake_open
        try:
            self.assertEqual(g.poll(), [])
        finally:
            del guard.open
        self.assertEqual(self.shadow(), self.old_session())
        g.poll()
        self.assertEqual(self.shadow(), self.old_session() + line("2026-12-12T16:10:00Z", "FSDJump"))


class TestStart(GuardTest):
    """EDMC started again: continue or report what happened while it was closed."""

    def test_continue_without_duplicates(self):
        self.write(self.old_session())
        g, _ = self.guard()
        self.write(line("2026-12-12T16:10:00Z", "FSDJump"), mode="ab")
        g2, inc = self.guard()
        self.assertEqual(inc, [])
        self.assertEqual(self.shadow(), self.old_session() + line("2026-12-12T16:10:00Z", "FSDJump"))

    def test_rewrite_while_closed(self):
        self.write(self.old_session())
        self.guard()
        self.write(header("2026-12-12T18:43:40Z") + line("2026-12-12T18:43:41Z", "Docked"))
        _, inc = self.guard()
        self.assertEqual(len(inc), 1)
        self.assertTrue(inc[0]["at_start"])
        self.assertIsNotNone(inc[0]["rescued"])
        self.assertEqual(inc[0]["lost_events"], 4)

    def test_start_while_the_header_is_being_written(self):
        self.write(self.old_session())
        self.guard()
        self.write(b'{"timestamp":"2026-12-12T18:43:40Z","event":"Filehea')
        g, inc = self.guard()
        self.assertEqual((inc, g.poll()), ([], []))
        self.write(header("2026-12-12T18:43:40Z"))
        inc = g.poll()
        self.assertEqual(len(inc), 1)
        self.assertEqual(inc[0]["lost_events"], 4)
        self.assertEqual(self.shadow(), header("2026-12-12T18:43:40Z"))


class TestPrune(GuardTest):
    """Old copies go, rescued files keep under their cap, incidents stay."""

    def test_prune(self):
        sh = os.path.join(self.data, "shadow")
        rs = os.path.join(self.data, "rescued")
        os.makedirs(sh)
        os.makedirs(rs)
        now = self.clock()
        for name, age in (("old.log", 15), ("new.log", 1), (NAME, 30)):
            p = os.path.join(sh, name)
            open(p, "wb").close()
            os.utime(p, (now - age * 86400, now - age * 86400))
        for i in range(3):
            p = os.path.join(rs, "r%d.log" % i)
            with open(p, "wb") as fh:
                fh.write(b"x" * 100)
            os.utime(p, (now - (10 - i) * 86400, now - (10 - i) * 86400))
        guard.prune(self.data, now, keep=NAME, cap=250)
        self.assertEqual(sorted(os.listdir(sh)), sorted(["new.log", NAME]))
        self.assertEqual(sorted(os.listdir(rs)), ["r1.log", "r2.log"])


if __name__ == "__main__":
    unittest.main()
