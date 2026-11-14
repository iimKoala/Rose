#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The player stats panel: both teams in role order with rank, win rate, peak and ladder position, over the game.

Ctrl+X shows it: a tap keeps it open until the next tap, holding the keys shows it only while they are held.
Part of the in-game strip's program (main/build_overlay.py); the numbers are saved by Rose when the game
starts (main/player_stats.py). Like the strip it never touches the game: always on top, lets the mouse
through, never takes the keyboard. Design: docs/player-stats-panel.md.
"""

import ctypes
import os
import time
import tkinter as tk
from typing import Optional

from main.game_build import guide_dir
from main.gold_board import GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TRANSPARENT, GoldBoard
from main.player_stats import STATS_FILE, load

VK_CONTROL, VK_X = 0x11, 0x58
HOLD_S = 0.35  # the keys held at least this long: the panel was only being peeked at, and hides on release
SIDE, ROW, HEAD, PAD = 440, 44, 26, 10  # a team's width, a player's height, the heading's height, the edge
WIDTH = 2 * SIDE + 3 * PAD
DARK, GOLD, DIM, TEXT, GREY, GREEN, RED = "#010a13", "#c8aa6e", "#3c3c41", "#f0e6d2", "#a09b8c", "#3ddc97", "#e84057"
ROLES = {"TOP": "TOP", "JUNGLE": "JNG", "MIDDLE": "MID", "BOTTOM": "BOT", "UTILITY": "SUP"}
TIER_COLOURS = {"IRON": "#8a8380", "BRONZE": "#b0785a", "SILVER": "#a8b6c0", "GOLD": "#e0a040", "PLATINUM": "#4fb0aa",
                "EMERALD": "#35b578", "DIAMOND": "#7f93f0", "MASTER": "#b866f0", "GRANDMASTER": "#e05555", "CHALLENGER": "#f4c874"}


class Hotkey:
    """Whether the panel is open, from the keys being down or up at each tick: a tap opens it and the next
    tap closes it; keys held for HOLD_S or longer only peek, so it closes when they are let go."""

    def __init__(self):
        self.open, self.was_down, self.pressed_at, self.opened_by_this_press = False, False, 0.0, False

    def update(self, down: bool, now: float) -> bool:
        if down and not self.was_down:
            self.opened_by_this_press = not self.open
            self.open = not self.open
            self.pressed_at = now
        elif not down and self.was_down:
            if self.opened_by_this_press and now - self.pressed_at >= HOLD_S:
                self.open = False
            self.opened_by_this_press = False
        self.was_down = down
        return self.open


def rank_text(player: dict) -> str:
    """ "Gold II 45 LP", "Master 310 LP", or "Unranked" """
    if not player.get("tier"):
        return "Unranked"
    return " ".join(part for part in (player["tier"].title(), player.get("division") or "", f"{player.get('lp', 0)} LP") if part)


def win_rate(player: dict) -> Optional[float]:
    """The season's win rate in solo queue; None before the first game, and while the losses are not known
    (the League client tells them for the user's own account only; deeplol for the others)"""
    games = int(player.get("wins") or 0) + int(player.get("losses") or 0)
    return 100 * player["wins"] / games if games and player.get("lossesKnown") else None


def record_text(player: dict) -> str:
    """ "58% of 120 games" this season; only "35 wins" while the losses are not known; "" before the first game"""
    rate, wins = win_rate(player), int(player.get("wins") or 0)
    if rate is None:
        return f"{wins} wins" if wins else ""
    return f"{round(rate)}% of {wins + int(player.get('losses') or 0)} games"


def peak_text(player: dict) -> str:
    """The season's highest rank when it is known and not the rank the player has now: "Peak Emerald 77 LP" """
    tier = player.get("peakTier") or ""
    if not tier:
        return ""
    peak = " ".join(part for part in (tier.title(), player.get("peakDivision") or "", f"{player['peakLp']} LP" if player.get("peakLp") else "") if part)
    now = " ".join(part for part in ((player.get("tier") or "").title(), player.get("division") or "") if part)
    return "" if peak == now else f"Peak {peak}"


def ladder_text(player: dict) -> str:
    """ "Top 12%" of the ladder (deeplol), or "" when it isn't known"""
    percent = player.get("ladderPercent")
    return f"Top {percent:.2g}%" if isinstance(percent, (int, float)) and percent > 0 else ""


class StatsPanel:
    def __init__(self, root: tk.Tk):
        self.hotkey, self.visible, self.stats, self.stamp, self.checked_at = Hotkey(), False, None, None, 0.0
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.attributes("-alpha", 0.94)
        self.height = HEAD + 5 * ROW + 2 * PAD
        self.canvas = tk.Canvas(self.top, width=WIDTH, height=self.height, bg=DARK, highlightthickness=1, highlightbackground=DIM)
        self.canvas.pack()
        # above the scoreboard's place, in the middle
        self.top.geometry(f"{WIDTH + 2}x{self.height + 2}+{(root.winfo_screenwidth() - WIDTH) // 2}+{round(root.winfo_screenheight() * 0.03)}")
        self.top.withdraw()
        self.top.update_idletasks()
        user32 = ctypes.windll.user32
        window = user32.GetParent(self.top.winfo_id())
        user32.SetWindowLongW(window, GWL_EXSTYLE, user32.GetWindowLongW(window, GWL_EXSTYLE)
                              | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def _keys_down(self) -> bool:
        user32 = ctypes.windll.user32
        return bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000 and user32.GetAsyncKeyState(VK_X) & 0x8000)

    def _reload(self) -> bool:
        """Read the stats again when Rose saved new ones (deeplol's extras arrive after the client's); whether they changed"""
        now = time.monotonic()
        if now - self.checked_at < 1.0:
            return False
        self.checked_at = now
        try:
            saved = os.stat(guide_dir() / STATS_FILE)
            stamp = (saved.st_mtime_ns, saved.st_size)
        except OSError:
            stamp = None
        if stamp == self.stamp:
            return False
        self.stamp, self.stats = stamp, load() if stamp else None
        return True

    def _draw(self) -> None:
        self.canvas.delete("all")
        teams = (self.stats or {}).get("teams") or []
        if not any(teams):
            self.canvas.create_text(WIDTH // 2, self.height // 2, text="Player stats are not ready yet", fill=GREY, font=("Segoe UI", 11))
            return
        for column, (title, team) in enumerate(zip(("YOUR TEAM", "ENEMY TEAM"), teams)):
            left = PAD + column * (SIDE + PAD)
            self.canvas.create_text(left, PAD + HEAD // 2, text=title, anchor="w", fill=GOLD, font=("Segoe UI", 9, "bold"))
            for index, player in enumerate(team[:5]):
                top = PAD + HEAD + index * ROW
                self.canvas.create_line(left, top, left + SIDE, top, fill=DIM)
                role = ROLES.get(player.get("position") or "", "")
                self.canvas.create_text(left, top + 13, text=role, anchor="w", fill=GREY, font=("Segoe UI", 8, "bold"))
                self.canvas.create_text(left + 34, top + 13, text=player.get("champion") or "?", anchor="w", fill=TEXT, font=("Segoe UI", 10, "bold"))
                name = (player.get("name") or "")[:22] + (f" #{player['tag']}" if player.get("tag") else "")
                self.canvas.create_text(left + SIDE, top + 13, text=name, anchor="e", fill=GOLD if player.get("me") else GREY, font=("Segoe UI", 9))
                x = left + 34
                rate = win_rate(player)
                for text, colour in ((rank_text(player), TIER_COLOURS.get(player.get("tier") or "", GREY)),
                                     (record_text(player), GREEN if rate is not None and rate >= 55 else RED if rate is not None and rate <= 45 else TEXT),
                                     (peak_text(player), GREY), (ladder_text(player), GREY)):
                    if text:
                        item = self.canvas.create_text(x, top + 31, text=text, anchor="w", fill=colour, font=("Segoe UI", 9))
                        x = self.canvas.bbox(item)[2] + 14

    def tick(self) -> None:
        """Called by the strip's program many times a second"""
        front = GoldBoard._game_in_front()
        if not (self.hotkey.update(front and self._keys_down(), time.monotonic()) and front):
            if self.visible:
                self.visible = False
                self.top.withdraw()
            return
        if self._reload() or not self.visible:
            self._draw()
        if not self.visible:
            self.visible = True
            self.top.deiconify()
            self.top.attributes("-topmost", True)
