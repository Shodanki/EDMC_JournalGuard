# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The EDMC layer with stand-ins for EDMC's modules: hooks, worker, threads, settings, texts."""

import ast
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest

from tests import ROOT


class FakeConfig:
    """EDMC's config: get_int / get_str with default=, set, shutting_down as a property."""

    def __init__(self):
        self.values = {}

    def get_int(self, key, default=0):
        return self.values.get(key, default)

    def get_str(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value

    @property
    def shutting_down(self):
        return False


CONFIG = FakeConfig()

# the widgets EDMC 6.1.2's myNotebook really has (read from its library.zip, 17.12.2026);
# there is no plain Entry - an entry field is EntryMenu
NB_NAMES = ("Notebook", "ScrollableNotebook", "Frame", "Label", "EntryMenu", "Button", "Checkbutton",
            "Radiobutton", "OptionMenu")


def _stubs():
    """Stand-ins for EDMC's config and myNotebook (installed once)."""
    if "myNotebook" not in sys.modules:
        cfg = types.ModuleType("config")
        cfg.config = CONFIG
        cfg.appname = "EDMarketConnector"
        cfg.appversion = lambda: "6.1.2"
        sys.modules["config"] = cfg
        nb = types.ModuleType("myNotebook")
        for name in NB_NAMES:
            setattr(nb, name, type(name, (), {}))
        sys.modules["myNotebook"] = nb


_stubs()
from JournalGuard import load, settings, uithread, worker  # noqa: E402

MODULES = sorted(n for n in os.listdir(ROOT) if n.endswith(".py"))
OFF_MAIN = ("guard.py", "worker.py", "report.py", "netlog.py", "status.py", "scan.py", "settings.py", "log.py")


def header(ts):
    """A Fileheader line."""
    return (json.dumps({"timestamp": ts, "event": "Fileheader", "part": 1, "gameversion": "4.5.0.0"}) + "\n").encode()


class TestHooks(unittest.TestCase):
    """plugin_start3 / journal_entry / plugin_stop with a temp journal folder."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.jdir = os.path.join(self.tmp, "journal")
        os.makedirs(self.jdir)
        CONFIG.values.clear()
        CONFIG.set(settings.JOURNAL_DIR, self.jdir)

    def tearDown(self):
        load.plugin_stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_start_and_stop(self):
        self.assertEqual(load.plugin_start3(self.tmp), "Journal Guard")
        w = load._s["worker"]
        self.assertIsNotNone(w)
        load.journal_entry("cmdr", False, "Sol", None, {"event": "Music"}, {})
        self.assertIsNotNone(w.last_delivered)
        load.plugin_stop()
        self.assertFalse(any(t.name.startswith(worker.THREAD_PREFIX) and t.is_alive()
                             for t in threading.enumerate()))

    def test_off_starts_nothing(self):
        CONFIG.set(settings.ENABLED, 0)
        self.assertEqual(load.plugin_start3(self.tmp), "Journal Guard")
        self.assertIsNone(load._s["worker"])

    def test_settings_change_does_not_wait_on_the_main_thread(self):
        """Audit E07: the old worker is stopped and joined off the main thread; the new one starts after it."""
        class Slow:
            stopped = threading.Event()
            last_delivered, _pending = 123.0, [(1.0, {"x": 1}, {})]

            def stop(self, timeout=2.0):
                time.sleep(0.6)
                self.stopped.set()
                return True

        tmp = self.tmp

        class Tab:
            def values(self):
                return {"enabled": True, "journal_dir": CONFIG.get_str(settings.JOURNAL_DIR), "netlog": False,
                        "netlog_dir": tmp}

        load._s["data"], load._s["stopped"] = os.path.join(self.tmp, "data"), False
        old = Slow()
        load._s["worker"], load._s["prefs"] = old, Tab()
        t0 = time.monotonic()
        load.prefs_changed("cmdr", False)
        self.assertLess(time.monotonic() - t0, 0.3)
        self.assertTrue(old.stopped.wait(3))
        for _ in range(50):
            if isinstance(load._s["worker"], worker.Worker):
                break
            time.sleep(0.05)
        self.assertIsInstance(load._s["worker"], worker.Worker)
        self.assertEqual(load._s["worker"].last_delivered, 123.0)         # review 4: carried over
        self.assertEqual(load._s["worker"]._pending, [(1.0, {"x": 1}, {})])
        load._s["prefs"] = None

    def tab(self):
        class Tab:
            def values(self):
                return {"enabled": True, "journal_dir": CONFIG.get_str(settings.JOURNAL_DIR), "netlog": False,
                        "netlog_dir": ""}
        return Tab()

    def test_unchanged_settings_keep_the_worker(self):
        """Review 4: closing the settings without a change keeps the worker and its pending follow-up."""
        load.plugin_start3(self.tmp)
        w = load._s["worker"]
        load._s["prefs"] = self.tab()
        load.prefs_changed("cmdr", False)
        time.sleep(0.2)
        self.assertIs(load._s["worker"], w)
        load._s["prefs"] = None

    def test_no_second_guard_while_the_old_runs(self):
        """Review 5 + re-review 2: a worker that does not end stays the worker - no second one, now or later."""
        class Stuck:
            last_delivered, _pending = None, []

            def stop(self, timeout=2.0):
                return False

        stuck = Stuck()
        load._s["data"], load._s["stopped"], load._s["worker"] = os.path.join(self.tmp, "data"), False, stuck
        for _ in range(2):
            with self.assertLogs(level="WARNING"):
                load._restart()
            self.assertIs(load._s["worker"], stuck)
        load._s["worker"] = None

    def guards(self):
        return [t for t in threading.enumerate() if t.name == worker.THREAD_PREFIX + "guard" and t.is_alive()]

    def test_quick_changes_leave_one_guard(self):
        """Re-review 1: two settings changes in a row end with one guard, on the newest settings."""
        load.plugin_start3(self.tmp)
        tmp = self.tmp

        class Tab:
            def __init__(self, sub):
                self.sub = sub

            def values(self):
                return {"enabled": True, "journal_dir": CONFIG.get_str(settings.JOURNAL_DIR), "netlog": True,
                        "netlog_dir": os.path.join(tmp, self.sub)}

        for sub in ("a", "b", "c"):
            load._s["prefs"] = Tab(sub)
            load.prefs_changed("cmdr", False)
        for t in threading.enumerate():
            if t.name == worker.THREAD_PREFIX + "restart":
                t.join(10)
        self.assertEqual(len(self.guards()), 1)
        self.assertEqual(load._s["worker"].netlog_dir, os.path.join(tmp, "c"))
        load._s["prefs"] = None
        load.plugin_stop()
        self.assertEqual(self.guards(), [])

    def test_stop_does_not_wait_for_a_restart(self):
        """Re-review 5: plugin_stop does not wait for the lock a restart holds."""
        with load._lock:
            t0 = time.monotonic()
            load.plugin_stop()
            self.assertLess(time.monotonic() - t0, 0.5)

    def test_restart_after_stop_starts_nothing(self):
        """Re-review B1: EDMC closes while a restart waits for the old worker - no worker starts after that."""
        class Old:
            last_delivered, _pending = None, []

            def stop(self, timeout=2.0):
                load._s["stopped"] = True          # plugin_stop ran meanwhile
                return True

        load._s["data"], load._s["stopped"], load._s["worker"] = os.path.join(self.tmp, "data"), False, Old()
        load._restart()
        self.assertIsNone(load._s["worker"])
        self.assertEqual(self.guards(), [])

    def test_stopped_before_start_does_nothing(self):
        """Re-review B1+B2: a worker stopped before its thread runs neither copies nor fails to stop."""
        w = worker.Worker(self.jdir, os.path.join(self.tmp, "data"), {}, lambda inc: None)
        w._thread = threading.Thread(target=lambda: None)
        self.assertTrue(w.stop())                   # not started yet: no "cannot join" error
        w.start()
        w._thread.join(2)
        self.assertFalse(w._thread.is_alive())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "data")))

    def test_start_keeps_a_live_worker(self):
        """Re-review B3: plugin_start3 never starts a second guard beside one still running."""
        load.plugin_start3(self.tmp)
        w = load._s["worker"]
        load._s["stopped"] = True                   # as if plugin_stop could not end it
        load.plugin_start3(self.tmp)
        self.assertIs(load._s["worker"], w)
        self.assertEqual(len(self.guards()), 1)

    def test_worker_started_after_stop_is_stopped(self):
        """A restart that starts its worker just after plugin_stop stops that worker itself."""
        load._s["data"], load._s["stopped"] = os.path.join(self.tmp, "data"), True
        w = worker.Worker(self.jdir, load._s["data"], {}, lambda inc: None)
        load._run_worker(w)
        self.assertIsNone(w._thread)                # never started
        self.assertIsNone(load._s["worker"])

    def test_hook_errors_stay_inside(self):
        self.assertIsNone(load.prefs_changed("cmdr", False))       # no tab built: nothing to do, no exception
        load._s["prefs"] = object()                                 # broken state: logged, not raised
        with self.assertLogs(level="ERROR"):
            self.assertIsNone(load.prefs_changed("cmdr", False))
        load._s["prefs"] = None


class TestWorker(unittest.TestCase):
    """A rewrite through the worker: report, main-window callback, follow-up."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.jdir = os.path.join(self.tmp, "journal")
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.jdir)
        self.path = os.path.join(self.jdir, "Journal.2026-12-12T163954.01.log")
        self.t = [time.time()]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_rewrite(self, deliver_after):
        with open(self.path, "wb") as fh:
            fh.write(header("2026-12-12T15:39:54Z") + b'{"timestamp":"2026-12-12T15:40:00Z","event":"LoadGame"}\n')
        seen = []
        w = worker.Worker(self.jdir, self.data, {"journalguard": "0.1.0", "edmc": "6.1.2"}, seen.append,
                          now=lambda: self.t[0])
        w.handle(w.guard.start())
        with open(self.path, "wb") as fh:
            fh.write(header("2026-12-12T18:43:40Z"))
        w.step()
        self.assertEqual(len(seen), 1)
        if deliver_after:
            w.delivered(self.t[0] + 5)
        self.t[0] += worker.FOLLOW_UP_S + 1
        w.step()
        files = sorted(os.listdir(os.path.join(self.data, "incidents")))
        self.assertEqual(len(files), 2)
        with open(os.path.join(self.data, "incidents", files[0]), encoding="utf-8") as fh:
            return json.load(fh)

    def test_edmc_stalled(self):
        rec = self.run_rewrite(False)
        self.assertIs(rec["edmc_delivered_after"], False)
        self.assertEqual(rec["lost_events"], 2)

    def test_edmc_delivers(self):
        self.assertIs(self.run_rewrite(True)["edmc_delivered_after"], True)

    def test_same_failure_logged_once(self):
        """Review 2: a poll that keeps failing writes one traceback, not one every 2 s."""
        w = worker.Worker(self.jdir, self.data, {}, lambda inc: None)

        def boom():
            raise FileNotFoundError("gone")
        w.guard.poll = boom
        with self.assertLogs(level="ERROR") as logs:
            for _ in range(5):
                w.step()
        self.assertEqual(len(logs.records), 1)

    def test_scan_report(self):
        found, files, path = worker.run_scan(self.jdir, self.data)
        self.assertEqual((found, files), (0, 0))
        self.assertTrue(os.path.exists(path))


class TestRules(unittest.TestCase):
    """EDMC's rules, checked in the code."""

    def src(self, name):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            return fh.read()

    def tree(self, name):
        return ast.parse(self.src(name))

    def test_no_tk_off_the_main_thread(self):
        """Modules a worker runs touch no Tk: no tkinter, no myNotebook, no after() or event_generate."""
        for name in OFF_MAIN:
            for node in ast.walk(self.tree(name)):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                    for m in mods:
                        self.assertNotIn(m.split(".")[0], ("tkinter", "myNotebook", "theme"), name)
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ("after", "event_generate", "after_idle"), name)

    def test_event_generate_only_in_uithread(self):
        for name in MODULES:
            if name == "uithread.py":
                continue
            self.assertNotIn("event_generate", self.src(name), name)
        self.assertIn('event_generate(EVENT, when="tail")', self.src("uithread.py"))

    def test_only_own_config_keys(self):
        """Every config key the plugin reads or writes starts with journalguard_."""
        for key in settings.KEYS:
            self.assertTrue(key.startswith("journalguard_"), key)
        for name in MODULES:
            for node in ast.walk(self.tree(name)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                        node.func.attr in ("get_int", "get_str", "get_bool", "get_list", "set", "delete") and \
                        isinstance(node.func.value, ast.Name) and node.func.value.id == "config":
                    arg = node.args[0]
                    ok = isinstance(arg, ast.Name) and arg.id in ("ENABLED", "JOURNAL_DIR", "NETLOG", "NETLOG_DIR")
                    self.assertTrue(ok, "%s: config key" % name)

    def test_documented_edmc_imports_only(self):
        allowed = {"config", "myNotebook", "l10n", "theme", "plug"}
        edmc_core = {"config", "myNotebook", "l10n", "theme", "plug", "monitor", "companion", "prefs", "EDMCLogging",
                     "edmc_data", "timeout_session", "ttkHyperlinkLabel", "killswitch", "protocol", "dashboard"}
        for name in MODULES:
            for node in ast.walk(self.tree(name)):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in edmc_core:
                    self.assertIn(node.module, allowed, name)
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name in edmc_core:
                            self.assertIn(a.name, allowed, name)

    def test_every_text_is_translated(self):
        with open(os.path.join(ROOT, "L10n", "de.strings"), encoding="utf-8") as fh:
            pairs = dict(re.findall(r'^"((?:[^"\\]|\\.)*)" = "((?:[^"\\]|\\.)*)";$', fh.read(), re.M))
        used = set()
        for name in MODULES:
            for node in ast.walk(self.tree(name)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tl":
                    self.assertIsInstance(node.args[0], ast.Constant, name)
                    used.add(node.args[0].value)
        self.assertTrue(used)
        self.assertEqual(used - set(pairs), set(), "texts without German")
        self.assertEqual(set(pairs) - used, set(), "German texts no longer used")
        for en, de in pairs.items():
            self.assertEqual(sorted(re.findall(r"\{\w+\}", en)), sorted(re.findall(r"\{\w+\}", de)), en)

    def test_only_real_mynotebook_widgets(self):
        """Settings use only widgets myNotebook has (nb.Entry broke the settings tab in EDMC 6.1.2)."""
        for name in MODULES:
            for node in ast.walk(self.tree(name)):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "nb":
                    self.assertIn(node.attr, NB_NAMES, name)

    def test_translation_file_reads_cleanly_in_edmc(self):
        """Every line is a pair or a one-line comment, as EDMC's l10n reads it (else: "Bad translation")."""
        pair = re.compile(r'\s*"((?:[^"]|\")+)"\s*=\s*"((?:[^"]|\")+)"\s*;\s*$')
        comment = re.compile(r"\s*/\*.*\*/\s*$")
        with open(os.path.join(ROOT, "L10n", "de.strings"), encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if line.strip():
                    self.assertTrue(pair.match(line) or comment.match(line), "line %d: %s" % (n, line))

    def test_uithread_queues_before_bind(self):
        ran = []
        uithread.unbind()
        uithread.ui(lambda: ran.append(1))
        self.assertEqual(ran, [])
        uithread.drain()
        self.assertEqual(ran, [1])


if __name__ == "__main__":
    unittest.main()
