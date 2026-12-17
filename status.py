# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""The game's Status.json at the moment of a rewrite, with its flags as names.

The flag names follow Frontier's journal documentation (Status file). They are the
plugin's own constants so that this module also runs without EDMC (tests, scan).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

FLAGS = ("Docked", "Landed", "LandingGearDown", "ShieldsUp", "Supercruise", "FlightAssistOff",
         "HardpointsDeployed", "InWing", "LightsOn", "CargoScoopDeployed", "SilentRunning", "ScoopingFuel",
         "SrvHandbrake", "SrvUsingTurretView", "SrvTurretRetracted", "SrvDriveAssist", "FsdMassLocked",
         "FsdCharging", "FsdCooldown", "LowFuel", "OverHeating", "HasLatLong", "IsInDanger", "BeingInterdicted",
         "InMainShip", "InFighter", "InSRV", "HudInAnalysisMode", "NightVision", "AltitudeFromAverageRadius",
         "FsdJump", "SrvHighBeam")
FLAGS2 = ("OnFoot", "InTaxi", "InMulticrew", "OnFootInStation", "OnFootOnPlanet", "AimDownSight", "LowOxygen",
          "LowHealth", "Cold", "Hot", "VeryCold", "VeryHot", "GlideMode", "OnFootInHangar", "OnFootSocialSpace",
          "OnFootExterior", "BreathableAtmosphere", "TelepresenceMulticrew", "PhysicalMulticrew",
          "FsdHyperdriveCharging")


def names(value: Any, table: tuple) -> List[str]:
    """The names of the bits set in ``value``; a bit without a name reads ``bitN``."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return []
    return [table[i] if i < len(table) else "bit%d" % i for i in range(value.bit_length()) if value >> i & 1]


def read(journal_dir: str) -> Dict[str, Any]:
    """Status.json now: its time, flags, flags2 and GUI focus; empty fields when it can't be read."""
    try:
        with open(os.path.join(journal_dir, "Status.json"), encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    if not isinstance(st, dict):
        st = {}
    return {"timestamp": st.get("timestamp"), "flags": names(st.get("Flags"), FLAGS),
            "flags2": names(st.get("Flags2"), FLAGS2), "gui_focus": st.get("GuiFocus")}
