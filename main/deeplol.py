#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What deeplol.gg adds to a player's stats: the season's losses (so a win rate), the peak, the ladder position.

The site's pages hold no data: it all comes from the data service the site itself asks
(b2c-api-cdn.deeplol.gg). That is not an official API: it can change or stop answering, and then the panel
just shows what the League client gave. Two questions a player, asked only about the other players of a game
the user is in; the user's own account is never sent. Design: docs/player-stats-panel.md.
"""

from typing import Optional

import requests

SERVICE = "https://b2c-api-cdn.deeplol.gg"
# The League client's region -> deeplol's platform id
PLATFORMS = {"NA": "NA1", "EUW": "EUW1", "EUNE": "EUN1", "KR": "KR", "JP": "JP1", "BR": "BR1",
             "LAN": "LA1", "LAS": "LA2", "OCE": "OC1", "TR": "TR1", "RU": "RU"}
TIMEOUT_S = 6.0


def new_session() -> requests.Session:
    """One kept connection for a game's questions, with a plain browser name: nothing about the user or Rose"""
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    return session


def solo_extras(solo) -> Optional[dict]:
    """The numbers the panel uses, from deeplol's solo queue answer; None when it has no rank in it"""
    if not isinstance(solo, dict) or not solo.get("tier"):
        return None
    percent = solo.get("ranking_rate")  # already a percentage: 0.0003 is the top 0.0003 %; -1 when deeplol has none
    return {"wins": int(solo.get("wins") or 0), "losses": int(solo.get("losses") or 0),
            "ladderRank": max(0, int(solo.get("ranking") or 0)),
            "ladderPercent": float(percent) if isinstance(percent, (int, float)) and percent > 0 else None,
            # the peak comes as a tier, with its division when it has one ("PLATINUM I", "MASTER"), and its LP
            "peakTier": str(solo.get("high_tier") or ""), "peakLp": int(solo.get("high_lp") or 0)}


def player_extras(session, name: str, tag: str, region: str = "NA") -> Optional[dict]:
    """{"wins", "losses", "ladderRank", "ladderPercent", "peakTier", "peakLp"} of a player's solo queue on deeplol; None when
    deeplol doesn't know the player, doesn't answer, or the region is one this file has no platform for."""
    platform = PLATFORMS.get(str(region or "").upper())
    if not (name and tag and platform):
        return None
    try:
        found = session.get(f"{SERVICE}/summoner/summoner", timeout=TIMEOUT_S,
                            params={"riot_id_name": name, "riot_id_tag_line": tag, "platform_id": platform})
        info = (found.json() or {}).get("summoner_basic_info_dict") or {}
        if found.status_code != 200 or not info.get("puu_id"):
            return None
        now = session.get(f"{SERVICE}/summoner/summoner-realtime", timeout=TIMEOUT_S,
                          params={"platform_id": platform, "summoner_id": info.get("summoner_id") or "", "puu_id": info["puu_id"]})
        if now.status_code != 200:
            return None
        return solo_extras(((now.json() or {}).get("season_tier_info_dict") or {}).get("ranked_solo_5x5"))
    except (requests.RequestException, ValueError, AttributeError, TypeError):
        return None
