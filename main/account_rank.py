# -*- coding: utf-8 -*-
"""
Account Rank - Read current account rank from the League client LCU API
"""

from typing import Optional, Dict, Any

from lcu.core.client import LCU


def read_current_account(lcu: LCU) -> Optional[Dict[str, Any]]:
    """Read the current account's summoner info and rank from the LCU.

    Returns a dict with username (the Riot login name), riot_id, level, tier,
    division, lp and last_season, or None if the client isn't ready or the requests fail.
    """
    if not lcu.ok:
        return None

    # Which login is signed in; used to match the saved account
    try:
        login_session = lcu.get("/lol-login/v1/session")
    except Exception:
        return None
    username = (login_session or {}).get("username", "")
    if not username:
        return None

    # Get current summoner info
    summoner = None
    try:
        summoner = lcu.get("/lol-summoner/v1/current-summoner")
    except Exception:
        return None

    if not summoner:
        return None

    # Get ranked stats
    ranked_stats = None
    try:
        ranked_stats = lcu.get("/lol-ranked/v1/current-ranked-stats")
    except Exception:
        return None

    if not ranked_stats:
        return None

    # Extract RANKED_SOLO_5x5 queue data
    solo_queue = None
    for queue in ranked_stats.get("queues", []):
        if queue.get("queueType") == "RANKED_SOLO_5x5":
            solo_queue = queue
            break

    tier = ""
    division = ""
    lp = 0
    last_season = ""

    if solo_queue:
        tier = solo_queue.get("tier", "")
        division = solo_queue.get("division", "")
        if division == "NA":
            division = ""
        lp = solo_queue.get("leaguePoints", 0)
        prev_tier = solo_queue.get("previousSeasonEndTier", "")
        prev_div = solo_queue.get("previousSeasonEndDivision", "")
        last_season = f"{prev_tier} {prev_div}".strip() if prev_tier else ""

    # Build riot_id from gameName and tagLine
    game_name = summoner.get("gameName", "")
    tag_line = summoner.get("tagLine", "")
    riot_id = f"{game_name}#{tag_line}" if tag_line else game_name

    return {
        "username": username,
        "riot_id": riot_id,
        "level": summoner.get("summonerLevel", 0),
        "tier": tier,
        "division": division,
        "lp": lp,
        "last_season": last_season,
    }
