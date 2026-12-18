<!--
This Source Code Form is subject to the terms of the Mozilla Public
License, v. 2.0. If a copy of the MPL was not distributed with this
file, You can obtain one at https://mozilla.org/MPL/2.0/.
SPDX-License-Identifier: MPL-2.0
Copyright (c) 2026 Shodanki
-->
# Journal Guard

An [EDMC](https://github.com/EDCD/EDMarketConnector) plugin for Elite Dangerous that protects your journal against a game bug: in the middle of a session, the game sometimes **writes its current journal file anew under the same name**. Everything written to that file before is then gone from disk, often hours of scans, bio samples, mining and jumps.

Journal Guard:
- keeps a running copy of your journal, so the lost part can be **rescued**;
- writes an **incident report** for every rewrite, ready for Frontier's issue tracker;
- can **check all your old journals** for rewrites that already happened.

It only reads. Nothing goes to the game, nothing goes online, and your journal folder is never written to.

## The bug

After a rewrite the current `Journal.<date>T<time>.01.log` begins with a new `Fileheader` timestamped in the middle of the session. Gameplay events follow directly, with no `Commander`, `LoadGame` or `Continued`. The events before it are lost.

On the author's PC this happened 9 times between May and December 2026, on game versions 4.3.3.0, 4.4.2.1 and 4.5.0.0. About 11 hours of events were lost in total. It often comes with connection problems: a session loss while switching ships, or the mission server stalling for 20-30 s again and again. Tools that read the journal as it grows (EDMC, EDDiscovery, EDDI ...) miss the lost part. EDMC also stops passing on journal events until it is restarted, because the file became shorter than its read position.

Frontier confirms an issue once ten players report it. If it happens to you, your report counts: see [Reporting it to Frontier](#reporting-it-to-frontier).

## What it does

1. **Running copy.** Every 2 seconds the plugin copies new complete lines of the newest journal file into its `data/shadow/` folder.
   - A copy older than 14 days is deleted.
   - When EDMC starts, the copy of the current file is completed from its start, so a session that began before EDMC is covered too.
2. **Rewrite detection.** A rewrite is detected when either of these happens:
   - the file's first line (the Fileheader) changes while its name stays the same;
   - the file becomes shorter than what was copied.

   The detection reads the file itself, so it works even while EDMC is passing on nothing.
3. **Rescue.** On a rewrite the copy is moved to `data/rescued/<file>.before-<time>.log`. That file holds exactly the lost part. It can be read like any journal file, for example by your own tools or by EDDiscovery after you copy it into a separate folder.
   - Rescued files are kept up to 500 MB in total; above that, the oldest goes first.
4. **Incident report.** Every rewrite writes a report to `data/incidents/<time>-<file>.md`, plus a `.json` file for tools. It holds:
   - when it happened, and how many events and minutes were lost;
   - the game version and build before and after;
   - the last 20 events before and the first 20 after the rewrite, by time and name only;
   - the game state from `Status.json`;
   - whether EDMC still passed on events 2 minutes later;
   - a paragraph in English ready for the ticket.
5. **Main window line.** EDMC's main window shows "Journal Guard: watching the journal", or the time of the last rewrite and how many events were rescued. The EDMC log gets a WARNING line.
6. **Checking old journals.** *Check my journals now* in the settings goes through every journal file and writes a table of past rewrites to `data/scans/`. A file counts as rewritten when both of these hold:
   - its first Fileheader (part 1) is more than 2 minutes later than the start time in its name;
   - none of its first 12 events is `Commander`, `LoadGame` or `Continued`.

## Install

1. In EDMC: **File > Settings > Plugins > Open** opens the plugins folder.
2. Download the newest `JournalGuard-v<version>.zip` from the [Releases page](https://github.com/Shodanki/EDMC_JournalGuard/releases) and unzip it there, so that the folder `JournalGuard` holds `load.py`.
3. Restart EDMC.

Python 3.13 standard library only; nothing else to install. Built for EDMC 6.x (Windows and Linux).

## Settings

The **Journal Guard** tab in EDMC's settings:

| Setting | Default | What it does |
|---|---|---|
| Keep a running copy of the journal and report rewrites | on | the whole plugin; off, it reads nothing |
| Journal folder | the game's folder on Windows | where the game writes its journal; set it on Linux or for a moved folder |
| Add the game's connection log (netLog) to reports | off | adds the connection lines around a rewrite to the report (see below) |
| netLog folder | empty | the game's `Logs` folder, e.g. `...\Products\elite-dangerous-odyssey-64\Logs` |
| Check my journals now | button | the check of old journals |
| Open data folder | button | opens `JournalGuard\data` |

## Privacy

- **Reports** (`data/incidents/`) hold no commander name, no place and no local path. They list events by time and name only.
- **Rescued files and running copies** (`data/rescued/`, `data/shadow/`) are journal lines as the game wrote them, with your commander name and the places you visited. Check them before you attach them anywhere.
- **The netLog** holds IP addresses, server numbers and account and session IDs. The plugin reads it only when you switch it on. It counts five kinds of connection lines in the 30 minutes before to 5 minutes after the rewrite:
  - `First packet received ... for a while`;
  - `TransmitJournal: error`;
  - `UploadJournal`;
  - `Webserver request failed`;
  - `machines overdue`.

  The report gets only counts, times, the kind of each line and the stall seconds, plus at most 10 sample rows of the same (time and kind). No text of a netLog line reaches a report, so no address or ID can. Never post a netLog itself in public.
- Nothing is sent anywhere. The plugin has no network code.

## Reporting it to Frontier

1. Open the report in `data/incidents/` (*Open data folder*).
2. Search [Frontier's issue tracker](https://issues.frontierstore.net) for "journal rewritten". If an issue exists, add a **Can reproduce** with the report's paragraph *For the ticket*. If not, file a new one.
3. Attach the rescued file only if you are fine with your commander name and places in it.
4. Run *Check my journals now* and add the table: it shows how often it happened before.
5. If you like, share the facts here too: [Journal rewrite seen](https://github.com/Shodanki/EDMC_JournalGuard/issues/new?template=rewrite_report.md). It asks for times and counts only, no personal data.

## Without EDMC

`scan.py` runs on its own with Python 3:

```
python scan.py                      # the default journal folder on Windows
python scan.py "/path/to/journals"  # any other folder
```

It prints the Markdown table and changes nothing.

## Files

| File | Purpose |
|---|---|
| `load.py` | the hooks EDMC calls |
| `guard.py` | the running copy, rewrite detection and rescue |
| `worker.py` | the worker thread, reports and their follow-up |
| `report.py` | incident report (JSON and Markdown) |
| `netlog.py` | netLog counts around a rewrite (times and kinds only) |
| `status.py` | Status.json flags by name |
| `scan.py` | the check of old journals, also as a script |
| `prefs.py`, `settings.py` | the settings tab and its `journalguard_*` keys |
| `uithread.py` | the hand-over from the worker thread to Tk |
| `texts.py`, `L10n/de.strings` | German texts through EDMC's localisation |
| `log.py`, `version.py` | logger and version |

## Contributing, licence, AI

- Repository, releases and issues: <https://github.com/Shodanki/EDMC_JournalGuard>.
- Rules for changes, the EDMC plugin rules and the audit are in [CONTRIBUTING.md](CONTRIBUTING.md); security reports go as described in [SECURITY.md](SECURITY.md); changes per version are in [CHANGELOG.md](CHANGELOG.md).
- Licence: [Mozilla Public License 2.0](LICENSE), compatible with EDMC's GPL-2.0-or-later.
- AI disclosure: Journal Guard is written with the help of an AI assistant and reviewed by its author. The plugin itself contains no AI. See [AI_TRANSPARENCY.md](AI_TRANSPARENCY.md).

Elite Dangerous is © Frontier Developments plc. Journal Guard is not affiliated with or endorsed by Frontier.
