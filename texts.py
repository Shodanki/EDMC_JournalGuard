# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""Translated texts: EDMC's own localisation with the plugin's ``L10n/<language>.strings`` (PLUGINS.md).

The English text is the key. Outside EDMC (tests) every text stays English.
"""

import functools

try:
    import l10n                                                  # EDMC
    _tl = functools.partial(l10n.translations.tl, context=__file__)
except (ImportError, AttributeError):                            # outside EDMC
    _tl = None


def tl(text: str) -> str:
    """The text in EDMC's language, English when there is no translation."""
    if _tl is None:
        return text
    try:
        return _tl(text)
    except Exception:
        return text
