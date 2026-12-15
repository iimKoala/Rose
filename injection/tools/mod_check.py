#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rose's own mod check, without LTK Manager.

LTK Manager's rules live in rose-mod-check.exe (built from native/rose-mod-check);
this module runs them on a mod file the way the old OverlayManager.check_mod did,
so a mod is judged when it arrives -- an added one at import, a store download
before the user picks where it goes -- and a repairable one is repaired once.
"""
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from injection.mods.fantome import write_fantome_zip
from injection.tools import int_widths, mod_checker
from utils.core.logging import get_logger

log = get_logger()

_PROPERTY_TYPE = "bin/property-type"  # LTK Manager's rule: a property at a type the game no longer reads


def _verdict_summary(verdict: dict) -> str:
    counts = verdict.get("counts") or {}
    return ", ".join(f"{counts.get(key, 0)} {key}" for key in ("fatals", "errors", "warnings")) + \
        f", {verdict.get('fixable', 0)} fixable"


def check(path: Path, game_dir, name: str = "", repair: bool = True) -> Optional[dict]:
    """Check a mod with LTK Manager's own rules, and repair what it can, without opening LTK Manager.

    rose-mod-check.exe (injection/tools, built from LTK Manager's rules in
    native/rose-mod-check) finds what makes the game drop or reject a mod
    (an audio bank of an old version, a bin type a patch changed, another
    skin's model...), and repairs a stored .fantome the way LTK Manager
    does. Run on a mod as it is added, the user learns then, not in a game,
    that the game will turn it off, and a repairable one is repaired once.

    With repair=False it only checks (the Mod store's Installed list).

    None when it did not run (the checker is missing or failed). Otherwise
    {"health": LTK's word before any repair (after Rose's own repair of
    numbers stored too wide, int_widths: its word on the repaired mod),
    "repaired": fixes applied, "fixable": problems left that a repair
    fixes (LTK Manager's, and those numbers), "problems":
    [{"rule", "title", "description"}] the game still rejects and LTK
    Manager cannot repair}.
    """
    staging = None
    try:
        archive = path  # an archive (.fantome, .zip, .modpkg) is checked where it is
        if not path.is_file():
            # A mod stored as a folder is packed the way LTK Manager would import it.
            # Only Rose and its child checker (same elevation) read the staging, so a
            # plain temp directory works; the old one lived under the tools dir only
            # because an unelevated LTK Manager had to read staged files back.
            staging = Path(tempfile.mkdtemp(prefix="rose-mod-check-"))
            archive = write_fantome_zip(path, staging / f"{path.name}.fantome")
        verdict = mod_checker.check_mod_file(archive, game_dir)
    except (OSError, ValueError) as e:
        log.warning(f"[MODCHECK] Could not check {name}: {e}")
        return None
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
    if verdict is None:
        return None
    health = str(verdict.get("health") or "")
    log.info(f"[MODCHECK] LTK Manager's rules on {name}: {health or 'unknown'} ({_verdict_summary(verdict)})")
    repaired = 0
    # a "healthy" mod can still have a small fixable problem (a sound bank without an id): repair that too
    if repair and (health == "repairable" or int(verdict.get("fixable") or 0) > 0):
        if staging is None:
            after = mod_checker.repair_mod_file(path, game_dir)
            if after is not None and int(after.get("repaired") or 0) > 0:
                repaired = int(after["repaired"])
                verdict = after
                log.info(f"[MODCHECK] Repaired {repaired} problem(s) in {name} ({_verdict_summary(verdict)} left)")
        else:
            log.info(f"[MODCHECK] {name} is stored as a folder: its problems are not repaired")
    problems = mod_checker.rejected(verdict)
    fixable = int(verdict.get("fixable") or 0)
    # A number stored wider than the game reads: LTK Manager's rules name it and never repair it, Rose
    # does when the number fits (int_widths). Only a stored archive, as with LTK Manager's own repair.
    if staging is None and any(problem["rule"] == _PROPERTY_TYPE for problem in problems):
        if repair:
            narrowed = int_widths.repair_archive(path)
            after = mod_checker.check_mod_file(path, game_dir) if narrowed else None
            if after is not None:
                repaired += narrowed
                verdict, health, problems = after, str(after.get("health") or health), mod_checker.rejected(after)
                fixable = int(verdict.get("fixable") or 0)
                log.info(f"[MODCHECK] Stored {narrowed} number(s) of {name} as the game reads them "
                         f"({_verdict_summary(verdict)} left)")
        else:
            left = sum(int(rule.get("count") or 0) - int(rule.get("fixable") or 0)
                       for rule in verdict.get("rules") or [] if rule.get("rule") == _PROPERTY_TYPE)
            narrowable = int_widths.narrowable(path)
            if narrowable >= left:  # every one LTK Manager leaves is such a number: a repair, not a reject
                problems = [problem for problem in problems if problem["rule"] != _PROPERTY_TYPE]
                fixable += narrowable
    if not problems and fixable > 0:
        log.warning(f"[MODCHECK] {name} still has {fixable} problem(s) a repair fixes")
    for problem in problems:
        log.warning(f"[MODCHECK] {name} will not work in game: {problem['title']} - "
                    f"{problem['description']}")
    result = {"health": health, "repaired": repaired, "fixable": fixable, "problems": problems}
    flaws = mod_checker.warnings(verdict)
    if flaws:
        result["warnings"] = flaws  # only when there are some: the mod plays, with something missing
    return result