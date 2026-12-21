#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The player stats panel: the game's loading screen as cards, both teams in role order, and the lanes' matchups.

Two rows of five tall cards, the user's team above the enemy's. A card is the champion's loading screen art
with the player's rank, the season's win rate and the win rate on the champion being played; a column on the
right compares the two players of each lane. It shows by itself on the loading screen, once the stats are
there, and goes when the game begins. Ctrl+X hides and shows it, there and in the game: a tap keeps it open
until the next tap, holding the keys shows it only while they are held. Part of the in-game strip's program
(main/build_overlay.py); the numbers and the pictures are saved by Rose when the game starts
(main/player_stats.py). Like the strip it never touches the game: always on top, lets the mouse through,
never takes the keyboard. Design: docs/player-stats-panel.md.
"""

import ctypes
import os
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk

from main.game_build import guide_dir
from main.gold_board import GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TRANSPARENT, GoldBoard
from main.player_stats import ART_FOLDER, STATS_FILE, load

VK_CONTROL, VK_X = 0x11, 0x58
HOLD_S = 0.35  # the keys held at least this long: the panel was only being peeked at, and hides on release
CARD_W, CARD_H, HEAD, PAD, GAP = 236, 372, 34, 16, 10  # a card's width and height, a team's heading, the edge, between cards
SIDE = 330  # the matchups column's width
TEAM_W = 5 * CARD_W + 4 * GAP
WIDTH, HEIGHT = TEAM_W + SIDE + 3 * PAD, 2 * (HEAD + CARD_H) + GAP + 2 * PAD
FADE = (150, 215)  # the art fades into the card's colour between these two heights of a card
EMBLEM = (46, 30)  # the room the rank emblem has on a card
ICON = 56  # a champion's square icon in the matchups column
# The account switcher's colours (main/account_web/style.css)
DARK, PANEL, CARD, EDGE = "#010a13", "#0a1428", "#0b1621", "#1e2d3d"
GOLD, TEXT, GREY, GREEN, RED = "#c8aa6e", "#f0e6d2", "#a09b8c", "#0ac8b9", "#e84057"
TRACK = "#2d312f"  # a bar's empty part: the card's colour under 18% gold, as on the account cards
AD, AP = "#f0883a", "#4c9be8"  # physical and magic damage: orange and blue, as the game writes the two
ROLES = {"TOP": "TOP", "JUNGLE": "JNG", "MIDDLE": "MID", "BOTTOM": "BOT", "UTILITY": "SUP"}
APEX = ("MASTER", "GRANDMASTER", "CHALLENGER")  # no divisions, and a full LP bar, as on the account cards
SMALL_SAMPLE = 5  # a win rate over fewer games than this keeps the plain colour: it says little
ONE_TRICK_GAMES = 20  # at least this many games on the champion, and half the season's, make a one trick
ASSETS = Path(__file__).resolve().parent / "account_web"  # the account switcher's emblems and font
LWA_ALPHA = 0x2


class Hotkey:
    """Whether the panel is open, from the keys being down or up at each tick: a tap opens it and the next
    tap closes it; keys held for HOLD_S or longer only peek, so it closes when they are let go."""

    def __init__(self):
        self.open, self.was_down, self.pressed_at, self.opened_by_this_press = False, False, 0.0, False
        self.auto_opened, self.was_loading = False, False

    def follow_loading(self, loading: bool, ready: bool) -> None:
        """The loading screen opens the panel without a key, once, when the stats are there (*ready*); the
        game beginning closes it. In between the keys work as ever, so a tap puts it away."""
        if loading and ready and not self.auto_opened:
            self.auto_opened = self.open = True
        elif self.was_loading and not loading:
            self.open = False
        self.was_loading = loading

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


def tier_text(player: dict) -> str:
    """ "DIAMOND III", "MASTER", or "UNRANKED": the tier as an account card writes it"""
    tier = (player.get("tier") or "").upper()
    if not tier:
        return "UNRANKED"
    return tier if tier in APEX or not player.get("division") else f"{tier} {player['division']}"


def lp_share(player: dict) -> float:
    """How full the LP bar is, 0 to 1: the LP out of 100, and full from Master up (as the account cards)"""
    if (player.get("tier") or "").upper() in APEX:
        return 1.0
    return min(max(int(player.get("lp") or 0), 0), 100) / 100


def win_rate(player: dict) -> Optional[float]:
    """The season's win rate in solo queue; None before the first game, and while the losses are not known
    (the League client tells them for the user's own account only; deeplol for the others)"""
    games = int(player.get("wins") or 0) + int(player.get("losses") or 0)
    return 100 * player["wins"] / games if games and player.get("lossesKnown") else None


def team_rate(team: list) -> Optional[float]:
    """The players' season win rates averaged, over those that are known; None when none is"""
    rates = [rate for rate in map(win_rate, team) if rate is not None]
    return sum(rates) / len(rates) if rates else None


def team_ad_share(team: list) -> Optional[float]:
    """How much of a team's damage is physical, 0 to 1: its champions' shares (main/player_stats.py), each
    counted by how much damage the client says the champion deals (1 to 3), so a support weighs less than a
    carry. None when no champion's share is known."""
    known = [(player["adShare"], player.get("damage") or 1) for player in team if isinstance(player.get("adShare"), (int, float))]
    weight = sum(damage for _, damage in known)
    return sum(share * damage for share, damage in known) / weight if weight else None


def record_parts(wins, losses, known: bool = True, recent: bool = False) -> tuple:
    """(win rate or None, the big text, the small text, the games) of a record: (58.3, "58%", "120 games",
    120). While the losses are not known only the wins: (None, "35", "wins", 0). No game: (None, "-", "", 0).
    *recent*: the games are among the last the client lists, not a season's: "3 recent"."""
    wins, losses = int(wins or 0), int(losses or 0)
    if not known:
        return (None, str(wins), "wins", 0) if wins else (None, "-", "", 0)
    games = wins + losses
    if not games:
        return None, "-", "", 0
    rate = 100 * wins / games
    return rate, f"{round(rate)}%", f"{games} recent" if recent else f"{games} game" + ("" if games == 1 else "s"), games


def season_parts(player: dict) -> tuple:
    """The season's solo queue record, as record_parts gives it"""
    return record_parts(player.get("wins"), player.get("losses"), bool(player.get("lossesKnown")))


def champion_parts(player: dict) -> tuple:
    """The record on the champion being played: the season's in solo queue (deeplol), or for the user's own
    account the last ranked games the client lists. (None, "-", "", 0) while it is not known; a player with
    no game on the champion says so, which is worth knowing"""
    if not player.get("championKnown"):
        return None, "-", "", 0
    parts = record_parts(player.get("championWins"), player.get("championLosses"), True, bool(player.get("championRecent")))
    return parts if parts[3] else (None, "-", "none recent" if player.get("championRecent") else "no games", 0)


def matchup_parts(player: dict) -> tuple:
    """What a lane's row compares: the record on the champion being played, or the season's while there is
    none on the champion (the small text then says so: "season · 120")"""
    parts = champion_parts(player)
    if parts[3] or player.get("hidden"):
        return parts
    rate, big, small, games = season_parts(player)
    return rate, big, f"season · {games}" if games else small, games


def ahead(mine: tuple, theirs: tuple) -> Optional[int]:
    """Whose record of a lane's two is the better: 0 mine, 1 the enemy's; None when they are even, or either
    is not known or over a handful of games"""
    if None in (mine[0], theirs[0]) or min(mine[3], theirs[3]) < SMALL_SAMPLE or mine[0] == theirs[0]:
        return None
    return 0 if mine[0] > theirs[0] else 1


def tag(player: dict) -> Optional[tuple]:
    """What stands out about a player on this champion, as (text, colour): no solo queue game on it this
    season, or little else played. None for nothing, and for the user's own account, whose champion record
    is the last games only, not a season's."""
    if not player.get("championKnown") or player.get("championRecent"):
        return None
    on_champion = int(player.get("championWins") or 0) + int(player.get("championLosses") or 0)
    season = int(player.get("wins") or 0) + int(player.get("losses") or 0)
    if not on_champion:
        return "FIRST TIME", RED
    if on_champion >= ONE_TRICK_GAMES and player.get("lossesKnown") and 2 * on_champion >= season:
        return "ONE TRICK", GOLD
    return None


def rate_colour(rate: Optional[float], games: int) -> str:
    """Teal for a winning record, red for a losing one, plain otherwise and for a handful of games"""
    if rate is None or games < SMALL_SAMPLE:
        return TEXT
    return GREEN if rate >= 55 else RED if rate <= 45 else TEXT


def peak_text(player: dict) -> str:
    """The season's highest rank when it is known and not the rank the player has now: "Peak Emerald 77 LP" """
    tier = player.get("peakTier") or ""
    if not tier:
        return ""
    tier = " ".join([tier.split()[0].title()] + tier.split()[1:])  # "DIAMOND IV" -> "Diamond IV": the division stays capitals
    peak = " ".join(part for part in (tier, player.get("peakDivision") or "", f"{player['peakLp']} LP" if player.get("peakLp") else "") if part)
    now = " ".join(part for part in ((player.get("tier") or "").title(), player.get("division") or "") if part)
    return "" if peak == now else f"Peak {peak}"


def ladder_text(player: dict) -> str:
    """ "Top 12%" of the ladder (deeplol), or "" when it isn't known"""
    percent = player.get("ladderPercent")
    return f"Top {percent:.2g}%" if isinstance(percent, (int, float)) and percent > 0 else ""


@lru_cache(maxsize=None)
def _font(size: int, title: bool = False, bold: bool = False):
    """Segoe UI at *size* pixels, or with *title* the account switcher's title font (read from its file:
    nothing is installed); the next one down the list when one can't be read"""
    names = ([str(ASSETS / "fonts" / "BeaufortforLOL-Bold.ttf")] if title else []) + ["segoeuib.ttf" if bold or title else "segoeui.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _open(path: Path, mode: str = "RGB") -> Optional[Image.Image]:
    """A saved picture, or None when it isn't there or can't be read: the panel is drawn without it"""
    try:
        return Image.open(path).convert(mode)
    except Exception:  # noqa: BLE001 - a card without its picture still says everything in words
        return None


@lru_cache(maxsize=None)
def _emblem(tier: str) -> Optional[Image.Image]:
    """The tier's emblem without the empty space around it, at a card's size; None when it can't be read"""
    picture = _open(ASSETS / "emblems" / f"{tier.lower()}.png", "RGBA")
    return ImageOps.contain(picture.crop(picture.getbbox()), EMBLEM, Image.LANCZOS) if picture else None


@lru_cache(maxsize=None)
def _fade() -> Image.Image:
    """How much of the card's colour covers the art at each height: none at the top, nearly all under the fade"""
    top, bottom = FADE
    mask = Image.new("L", (CARD_W, CARD_H), 0)
    mask.paste(Image.linear_gradient("L").resize((CARD_W, bottom - top)), (0, top))
    mask.paste(255, (0, bottom, CARD_W, CARD_H))
    return mask.point(lambda value: value * 240 // 255)


def _badge(draw, x: int, y: int, text: str, colour: str = GREY, right: bool = False) -> int:
    """A small label on a dark box, from x on (up to x with *right*); returns where the next one goes"""
    font = _font(11, bold=True)
    width = round(draw.textlength(text, font=font)) + 12
    left = x - width if right else x
    draw.rounded_rectangle((left, y, left + width, y + 20), 4, fill=DARK, outline=EDGE)
    draw.text((left + width // 2, y + 10), text, font=font, fill=colour, anchor="mm")
    return left - 6 if right else left + width + 6


def _split(draw, box: tuple, share: Optional[float], first: str = GREEN, rest: str = RED) -> None:
    """A bar in two colours: *first* (teal) for *share* of it (0 to 1), *rest* (red) for the remainder; plain while it isn't known"""
    left, top, right, bottom = box
    draw.rectangle(box, fill=TRACK if share is None else rest)
    if share:
        draw.rectangle((left, top, left + round((right - left) * share), bottom), fill=first)


def _card(player: dict, pictures: Path) -> Image.Image:
    """One player's card: the champion's art, fading into the rank and the two records"""
    card = Image.new("RGB", (CARD_W, CARD_H), PANEL)
    art = _open(pictures / f"{player.get('skinId') or (player.get('championId') or 0) * 1000}.jpg")  # the skin the player wears
    if art:
        card.paste(ImageOps.fit(art, (CARD_W, CARD_H), Image.LANCZOS, centering=(0.5, 0.2)))  # the art's top: the face
    card.paste(CARD, (0, 0), _fade())
    draw, x, right = ImageDraw.Draw(card), 10, CARD_W - 10
    end = x
    for badge in (ROLES.get(player.get("position") or "", ""), f"Lv {player['level']}" if player.get("level") else ""):
        if badge:
            end = _badge(draw, end, 8, badge)
    champion = player.get("champion") or "?"
    draw.text((x, 200), champion, font=_font(20, title=True), fill=TEXT, anchor="lm")
    _split(draw, (0, CARD_H - 5, CARD_W - 1, CARD_H - 1), player.get("adShare"), AD, AP)  # the champion's damage: physical, magic
    if player.get("hidden"):  # streamer mode: the slot stays, with the champion and the role only
        draw.text((x, 252), "STREAMER MODE", font=_font(16, title=True), fill=GREY, anchor="lm")
        draw.text((x, 276), "Name and stats are hidden", font=_font(11), fill=GREY, anchor="lm")
        draw.text((x, 291), "by this player", font=_font(11), fill=GREY, anchor="lm")
        draw.rectangle((0, 0, CARD_W - 1, CARD_H - 1), outline=EDGE)
        return card
    mark = tag(player)
    if mark:
        _badge(draw, right, 8, mark[0], mark[1], right=True)
    name = (player.get("name") or "")[:20] + (f" #{player['tag']}" if player.get("tag") else "")
    draw.text((x, 223), name, font=_font(12), fill=GOLD if player.get("me") else GREY, anchor="lm")
    tier = (player.get("tier") or "").upper()
    emblem = _emblem(tier) if tier else None
    if emblem:
        card.paste(emblem, (x + (EMBLEM[0] - emblem.width) // 2, 255 - emblem.height // 2), emblem)
    else:
        draw.ellipse((x + 9, 241, x + 37, 269), outline=EDGE, width=2)
    left = x + EMBLEM[0] + 8
    draw.text((left, 250), tier_text(player), font=_font(16, title=True), fill=GOLD if tier else GREY, anchor="lm")
    if tier:
        draw.text((right, 251), f"{int(player.get('lp') or 0)} LP", font=_font(12), fill=TEXT, anchor="rm")
        draw.rectangle((left, 265, right, 267), fill=TRACK)
        if lp_share(player) > 0:
            draw.rectangle((left, 265, left + round((right - left) * lp_share(player)), 267), fill=GOLD)
    below = " · ".join(text for text in (peak_text(player), ladder_text(player)) if text)
    draw.text((x, 287), below, font=_font(11), fill=GREY, anchor="lm")
    draw.line((x, 302, right, 302), fill=EDGE)
    for column, (label, parts) in enumerate((("SEASON", season_parts(player)), (champion.upper()[:12], champion_parts(player)))):
        rate, big, small, games = parts
        left = x + column * (CARD_W // 2)
        draw.text((left, 315), label, font=_font(10, bold=True), fill=GREY, anchor="lm")
        draw.text((left, 336), big, font=_font(20, title=True), fill=rate_colour(rate, games), anchor="lm")
        draw.text((left, 355), small, font=_font(11), fill=GREY, anchor="lm")
    draw.rectangle((0, 0, CARD_W - 1, CARD_H - 1), outline=GOLD if player.get("me") else EDGE, width=2 if player.get("me") else 1)
    return card


def _matchups(image: Image.Image, teams: list, pictures: Path, left: int, top: int) -> None:
    """The column on the right: a row a lane, my team's player against the enemy's"""
    draw, height = ImageDraw.Draw(image), HEIGHT - 2 * PAD
    draw.rectangle((left, top, left + SIDE - 1, top + height - 1), fill=PANEL, outline=EDGE)
    draw.text((left + SIDE // 2, top + 22), "MATCHUPS", font=_font(16, title=True), fill=GOLD, anchor="mm")
    row = (height - 44) // 5
    for index, pair in enumerate(zip(teams[0][:5], teams[1][:5])):
        middle = top + 44 + index * row + row // 2
        draw.line((left + 14, middle - row // 2, left + SIDE - 15, middle - row // 2), fill=EDGE)
        draw.text((left + SIDE // 2, middle - 56), ROLES.get(pair[0].get("position") or "", ""), font=_font(11, bold=True), fill=GREY, anchor="mm")
        parts = [matchup_parts(player) for player in pair]
        better = ahead(*parts)
        for side, (player, edge, anchor, colour) in enumerate(zip(pair, (left + 14, left + SIDE - 14), "lr", (GREEN, RED))):
            icon_left, icon_top = edge if anchor == "l" else edge - ICON, middle - 44
            icon = _open(pictures / f"{player.get('championId')}.png")
            if icon:
                image.paste(icon.resize((ICON, ICON), Image.LANCZOS), (icon_left, icon_top))
            draw.rectangle((icon_left, icon_top, icon_left + ICON - 1, icon_top + ICON - 1), outline=colour)
            inner = edge + (ICON + 10) * (1 if anchor == "l" else -1)
            _, big, small, _ = parts[side]
            draw.text((inner, middle - 26), big, font=_font(24, title=True), fill=colour if better == side else TEXT, anchor=anchor + "m")
            draw.text((inner, middle - 2), small, font=_font(11), fill=GREY, anchor=anchor + "m")
            rank = "STREAMER MODE" if player.get("hidden") else tier_text(player)
            draw.text((edge, middle + 46), rank, font=_font(13, title=True), fill=GOLD if player.get("tier") else GREY, anchor=anchor + "m")
        mine, theirs = parts[0][0], parts[1][0]
        _split(draw, (left + 14, middle + 24, left + SIDE - 15, middle + 29), mine / (mine + theirs) if None not in (mine, theirs) and mine + theirs else None)


def render(stats: Optional[dict], pictures: Optional[Path] = None) -> Image.Image:
    """The whole panel as a picture, WIDTH x HEIGHT: my team's cards above the enemy's, the matchups on the
    right. *pictures*: the folder of the champions' art and icons (main/player_stats.py saves them)."""
    pictures = pictures or guide_dir() / ART_FOLDER
    image = Image.new("RGB", (WIDTH, HEIGHT), DARK)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), outline=EDGE)
    teams = (stats or {}).get("teams") or []
    if not any(teams):
        draw.text((WIDTH // 2, HEIGHT // 2), "Player stats are not ready yet", font=_font(15), fill=GREY, anchor="mm")
        return image
    for row, (title, colour, team) in enumerate(zip(("YOUR TEAM", "ENEMY TEAM"), (GREEN, RED), teams)):
        top = PAD + row * (HEAD + CARD_H + GAP)
        draw.rectangle((PAD, top + 8, PAD + 3, top + HEAD - 10), fill=colour)
        draw.text((PAD + 12, top + HEAD // 2 - 1), title, font=_font(16, title=True), fill=GOLD, anchor="lm")
        average = team_rate(team)
        if average is not None:
            draw.text((PAD + TEAM_W, top + HEAD // 2 - 1), f"average win rate {round(average)}%", font=_font(12), fill=GREY, anchor="rm")
        physical = team_ad_share(team)
        if physical is not None:  # the team's damage, in the middle of its heading; the two labels say which colour is which
            left, right, middle = PAD + TEAM_W // 2 - 150, PAD + TEAM_W // 2 + 150, top + HEAD // 2 - 1
            draw.text((left - 8, middle), f"AD {round(100 * physical)}%", font=_font(12, bold=True), fill=AD, anchor="rm")
            _split(draw, (left, middle - 3, right, middle + 3), physical, AD, AP)
            draw.text((right + 8, middle), f"{100 - round(100 * physical)}% AP", font=_font(12, bold=True), fill=AP, anchor="lm")
        for index, player in enumerate(team[:5]):
            image.paste(_card(player, pictures), (PAD + index * (CARD_W + GAP), top + HEAD))
    if len(teams) > 1:
        _matchups(image, teams, pictures, 2 * PAD + TEAM_W, PAD)
    return image


class StatsPanel:
    def __init__(self, root: tk.Tk):
        self.hotkey, self.visible, self.stats, self.stamp, self.checked_at = Hotkey(), False, None, None, 0.0
        self.photo = None  # the panel as drawn; None: the stats changed, to be drawn again
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        # shortcut: one size, made smaller only for a screen it doesn't fit (it fits 1920x1080); draw it
        # larger instead if it ever looks small on a 4K screen
        scale = min(1.0, (screen_w - 40) / WIDTH, (screen_h - 40) / HEIGHT)
        self.size = (round(WIDTH * scale), round(HEIGHT * scale))
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.canvas = tk.Canvas(self.top, width=self.size[0], height=self.size[1], bg=DARK, highlightthickness=0)
        self.canvas.pack()
        self.picture = self.canvas.create_image(0, 0, anchor="nw")
        # the middle of the screen, as the loading screen's own cards
        self.top.geometry(f"{self.size[0]}x{self.size[1]}+{(screen_w - self.size[0]) // 2}+{(screen_h - self.size[1]) // 2}")
        self.top.withdraw()
        self.top.update_idletasks()
        user32 = ctypes.windll.user32
        window = user32.GetParent(self.top.winfo_id())
        user32.SetWindowLongW(window, GWL_EXSTYLE, user32.GetWindowLongW(window, GWL_EXSTYLE)
                              | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        # Windows draws a layered window only once it has been told how solid it is (Nov 14: without this
        # line the panel never appeared). 255: fully solid, a see-through panel is hard to read over a game
        user32.SetLayeredWindowAttributes(window, 0, 255, LWA_ALPHA)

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
        image = render(self.stats)
        if image.size != self.size:
            image = image.resize(self.size, Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(image, master=self.top)  # kept: Tk shows a picture only while Python holds it
        self.canvas.itemconfigure(self.picture, image=self.photo)

    def tick(self, loading: bool = False) -> None:
        """Called by the strip's program many times a second. *loading*: the game is still on its loading screen"""
        if self._reload():
            self.photo = None
        self.hotkey.follow_loading(loading, bool(self.stats))
        front = GoldBoard._game_in_front()
        if not (self.hotkey.update(front and self._keys_down(), time.monotonic()) and front):
            if self.visible:
                self.visible = False
                self.top.withdraw()
            return
        if self.photo is None:
            self._draw()
        if not self.visible:
            self.visible = True
            self.top.deiconify()
            self.top.attributes("-topmost", True)
