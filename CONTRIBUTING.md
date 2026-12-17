<!--
This Source Code Form is subject to the terms of the Mozilla Public
License, v. 2.0. If a copy of the MPL was not distributed with this
file, You can obtain one at https://mozilla.org/MPL/2.0/.
SPDX-License-Identifier: MPL-2.0
Copyright (c) 2026 Shodanki
-->
# Contributing to Journal Guard

Every change keeps the rules below. They follow EDMC's [PLUGINS.md](https://github.com/EDCD/EDMarketConnector/blob/main/PLUGINS.md); the version checked is in the audit record (section 6).

## 1. The game and the network

- **Read only.** Nothing is sent to the game: no key presses, no input, nothing automated (Frontier's EULA).
- **No network at all.** No module imports `socket`, `urllib`, `requests`, `http` or any other network library (`tests/test_repo.py`).
- **No processes.** No `subprocess`, no autostart, no registry, no elevated rights. The *Open data folder* button asks the system to open a local folder (`webbrowser.open` with a `file://` URI) and nothing else.

## 2. EDMC's plugin rules

- **Hooks:**
  - `plugin_start3(plugin_dir)` returns the plugin's name at once;
  - `plugin_stop()` stops and joins the worker thread;
  - every hook catches and logs its own errors (`load._safe`).
- **Documented imports only:** `config` (only the plugin's own `journalguard_*` keys, read with `get_int` / `get_str` and a `default=`), `myNotebook`, `l10n`, `theme`, `plug`. Nothing else from EDMC's core (`tests/test_edmc.py`). `config.shutting_down` is used as a property.
- **Tk only on the main thread.** The worker never touches Tk. It hands updates to `uithread.ui()`, whose one Tk call from a thread is `event_generate()`. Nothing is sent while EDMC shuts down (`tests/test_edmc.py` checks that the worker's modules import no Tk and call no `after()` or `event_generate`).
- **Never block the main thread.** Polling, reports and the journal check run in daemon threads named `JournalGuard-*`.
- **Logging** through `log.logger` (`<appname>.<folder name>`), in English, never `print()` in plugin code. `scan.py` prints only when run as a script.
- **Package plugin:** the folder name `JournalGuard` is importable; modules import each other relatively (`from . import guard`) and never touch `sys.path`.
- **Localisation** through EDMC's `l10n` with `L10n/<lang>.strings`; every text has its German line (`tests/test_edmc.py`).

## 3. Least privilege

- **Reads only:**
  - the journal folder (the plugin's own setting, default the game's folder);
  - `Status.json` in it;
  - the netLog folder, only when the user switches it on.
- **Writes only** below `<plugin folder>/data/`.
- **The release ZIP** holds only what runs. Tests, CI, docs and dotfiles are `export-ignore` (`.gitattributes`, checked by `tests/test_repo.py`), and `data/` is never committed.
- **No packages:** Python's standard library as EDMC ships it, nothing else.

## 4. Licence

- Own code is under the **Mozilla Public License 2.0**. Every own file starts with the MPL header with SPDX identifier and copyright line.
- The MPL's Exhibit B notice (incompatible with secondary licences) is never used, so the code stays compatible with EDMC's GPL-2.0-or-later.
- Third-party code needs a GPL-compatible licence, a `SOURCE.md` and a README credit. There is none today.

## 5. Code, tests, versions

- `python -m flake8` is clean (120 characters, complexity 15).
- Every module, hook, public function and class has a docstring (`tests/test_repo.py`).
- Python 3.13 (EDMC's interpreter): no newer language features.
- Every fix comes with a test that fails without it.
- `python -m unittest discover -s tests -t .` passes; CI runs it with flake8 on every push.
- **SemVer** in `version.py`: fixes raise the patch version, features the minor version.
- One commit per fix or feature. AI-assisted commits end with a `Co-Authored-By` line (see [AI_TRANSPARENCY.md](AI_TRANSPARENCY.md)).
- Releases follow [docs/RELEASING.md](docs/RELEASING.md).

## 6. Compliance and security audit

Every **second release** (the first one too) is audited before its release commit:

1. Read EDMC's newest release notes and the latest PLUGINS.md (note its last commit). If PLUGINS.md changed, update section 2 and the matrix first.
2. Check every rule of the matrix: by its test, and by hand where it says *audit*.
3. Security by hand:
   - every file writer stays below `data/`;
   - that no netLog text reaches a report;
   - thread start and stop;
   - what a report holds.
4. Fix every confirmed finding with its own commit and test.
5. Add a line to the record.

### Rule matrix

| Id | Rule | Checked by |
|---|---|---|
| E01 | `load.py` with `plugin_start3(plugin_dir)` returning the name | `tests/test_edmc.py` |
| E02 | Importable folder name, package plugin, relative imports | `tests/__init__.py`, `tests/test_edmc.py` |
| E03 | SemVer `VERSION` | `tests/test_repo.py` |
| E04 | Documented EDMC imports only | `tests/test_edmc.py` |
| E05 | Own `journalguard_*` config keys only, `shutting_down` as a property | `tests/test_edmc.py`, audit |
| E06 | Logger `<appname>.<folder>`, no `print()` in plugin code | audit |
| E07 | Nothing slow on the main thread; Tk only via `event_generate` from a thread | `tests/test_edmc.py`, audit |
| E08 | `plugin_stop` stops and joins the worker | `tests/test_edmc.py` |
| E09 | Hooks catch their own errors | `tests/test_edmc.py`, audit |
| E10 | Localisation through `l10n` and `L10n/*.strings` | `tests/test_edmc.py` |
| E11 | ZIP of the plugin folder, run-time files only, no `.pyc` | `tests/test_repo.py`, audit (list the ZIP) |
| R01 | Read only, nothing to the game, no network, no processes | `tests/test_repo.py`, audit |
| R02 | Files read and written only where section 3 says | `tests/test_guard.py`, audit |
| R03 | netLog: only times, kinds and stall seconds, only when switched on | `tests/test_report.py`, audit |
| R04 | MPL-2.0 header everywhere, no Exhibit B | `tests/test_repo.py` |
| R05 | flake8, complexity 15, docstrings | CI, `tests/test_repo.py` |
| R06 | Every fix with a test | audit |

### Audit record

| Version | Date | PLUGINS.md (last commit) | EDMC read | Result |
|---|---|---|---|---|
| 0.1.0 | 2026-12-17 | 2026-01-21 (8320209) | 6.1.2 | 2 rule findings (E07 main-thread wait, R03 netLog text) and 16 review findings fixed, each with a test; 1 accepted (plugin_stop waits up to 2 s) |
