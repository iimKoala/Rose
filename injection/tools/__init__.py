#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Injection tooling package.

Holds the helpers the injection flow still uses directly: WAD width probing
(int_widths) and the standalone mod checker (mod_checker, which shells out to
the bundled rose-mod-check.exe when present). The old LTK Manager bridge
(LtkBridge/ToolsManager) is gone with the WadAlign backend.
"""

__all__: list[str] = []