"""The stats panel (main/stats_panel.py): its picture, when the loading screen opens it, the champions' art,
and that Windows can draw its window. No window is ever shown, and nothing is asked of a network."""

import ctypes
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock


def player(**changes) -> dict:
    """A player as main/player_stats.py saves one"""
    return {"position": "MIDDLE", "championId": 103, "champion": "Ahri", "name": "Player", "tag": "NA1", "level": 200,
            "me": False, "hidden": False, "tier": "DIAMOND", "division": "III", "lp": 75, "wins": 70, "losses": 50,
            "lossesKnown": True, "peakTier": "MASTER", "peakDivision": "", "peakLp": 120, "ladderRank": 0,
            "ladderPercent": 0.8, "championWins": 30, "championLosses": 10, "championKnown": True,
            "championRecent": False, **changes}


class RenderTest(unittest.TestCase):
    def test_a_game_is_drawn_whatever_is_missing(self):
        from main.stats_panel import HEIGHT, WIDTH, render

        odd = [player(me=True, championRecent=True), player(hidden=True, name="", tier=""), player(tier="", division="", wins=0, losses=0),
               player(lossesKnown=False, championKnown=False), player(tier="CHALLENGER", division="", lp=1400, championWins=0, championLosses=0)]
        with tempfile.TemporaryDirectory() as folder:  # no art and no icons in it
            for stats in (None, {"teams": []}, {"teams": [odd, [player()] * 5]}, {"teams": [odd[:3], [player(position="")] * 4]}):
                self.assertEqual(render(stats, Path(folder)).size, (WIDTH, HEIGHT))

    def test_the_tags_and_the_better_record_of_a_lane(self):
        from main.stats_panel import ahead, matchup_parts, tag

        self.assertEqual(tag(player(championWins=0, championLosses=0))[0], "FIRST TIME")
        self.assertEqual(tag(player(championWins=40, championLosses=30))[0], "ONE TRICK")
        self.assertIsNone(tag(player()))  # 40 of 120 games
        self.assertIsNone(tag(player(me=True, championRecent=True, championWins=0, championLosses=0)))
        strong, weak, new = matchup_parts(player()), matchup_parts(player(championWins=4, championLosses=6)), matchup_parts(player(championWins=1, championLosses=0))
        self.assertEqual((ahead(strong, weak), ahead(weak, strong), ahead(strong, strong), ahead(strong, new)), (0, 1, None, None))
        self.assertEqual(matchup_parts(player(championWins=0, championLosses=0))[1:3], ("58%", "season · 120"))

    def test_the_bars_are_the_damage_physical_or_magic_of_a_champion_and_of_a_team(self):
        from PIL import ImageColor

        from main.stats_panel import AD, AP, CARD_H, CARD_W, PAD, TEAM_W, TRACK, _card, render, team_ad_share

        carry, mage, support = player(adShare=1.0, damage=3), player(adShare=0.0, damage=3), player(adShare=0.0, damage=1)
        self.assertAlmostEqual(team_ad_share([carry, support]), 0.75)  # the support deals a third of the carry's damage
        self.assertAlmostEqual(team_ad_share([carry, mage, player(adShare=0.5, damage=0), player()]), 3.5 / 7)  # no rating counts as 1
        self.assertIsNone(team_ad_share([player(), player(adShare=None)]))  # saved by an older Rose, or the client didn't say
        with tempfile.TemporaryDirectory() as folder:
            edge = lambda one, x: _card(one, Path(folder)).getpixel((x, CARD_H - 3))  # a card's bottom bar
            colours = [ImageColor.getrgb(colour) for colour in (AD, AP, TRACK)]
            self.assertEqual([edge(carry, 20), edge(mage, 20), edge(player(), 20)], colours)
            mixed = player(adShare=0.5, hidden=True)  # the champion is known, whoever plays it
            self.assertEqual([edge(mixed, 20), edge(mixed, CARD_W - 20)], colours[:2])
            panel = render({"teams": [[carry, support], [mage]]}, Path(folder))
            heading = lambda row, x: panel.getpixel((PAD + TEAM_W // 2 + x, PAD + 16 + row * (34 + CARD_H + 10)))  # a team's bar
            self.assertEqual([heading(0, -100), heading(0, 100), heading(1, -100)], [colours[0], colours[1], colours[1]])


class LoadingScreenTest(unittest.TestCase):
    def test_the_loading_screen_opens_it_once_and_the_game_closes_it(self):
        from main.stats_panel import Hotkey

        keys = Hotkey()
        keys.follow_loading(True, False)
        self.assertFalse(keys.update(False, 0.0))  # loading, but no stats yet
        keys.follow_loading(True, True)
        self.assertTrue(keys.update(False, 1.0))  # the stats came: open without a key
        self.assertFalse(keys.update(True, 2.0))  # a tap puts it away
        keys.update(False, 2.1)
        keys.follow_loading(True, True)
        self.assertFalse(keys.update(False, 3.0))  # and it stays away
        self.assertTrue(keys.update(True, 4.0))  # until the next tap
        keys.update(False, 4.1)
        keys.follow_loading(False, True)
        self.assertFalse(keys.update(False, 5.0))  # the game began
        self.assertTrue(keys.update(True, 6.0))  # in the game the keys work as ever


class ArtTest(unittest.TestCase):
    def test_pictures_come_from_the_game_data_only_and_are_fetched_once(self):
        from main import player_stats

        skins = [{"id": 103000, "isBase": True, "loadScreenPath": "/lol-game-data/assets/ASSETS/Characters/Ahri/AhriLoadScreen.jpg"},
                 {"id": 103014, "loadScreenPath": "/lol-game-data/assets/ASSETS/Characters/Ahri/AhriLoadScreen_14.jpg", "chromas": [{"id": 103015}]}]
        lcu = mock.Mock(base="https://127.0.0.1:1")
        lcu.get.side_effect = lambda path, timeout: {"skins": skins if "/103.json" in path else [{"loadScreenPath": "https://elsewhere/a.jpg"}]}
        lcu.s.get.return_value = mock.Mock(status_code=200, content=b"picture")
        stats = {"teams": [[player(), player(skinId=103015)], [player(championId=1), player(championId=0)]]}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(player_stats, "guide_dir", lambda: Path(folder)):
            self.assertEqual(player_stats.save_art(lcu, stats), 4)  # two icons and Ahri's two skins: the other art is not in the game data
            saved = sorted(path.name for path in (Path(folder) / player_stats.ART_FOLDER).iterdir())
            self.assertEqual(saved, ["1.png", "103.png", "103000.jpg", "103015.jpg"])  # no skin saved with a player: the base skin
            fetched = [call.args[0] for call in lcu.s.get.call_args_list]
            self.assertTrue(all(url.startswith("https://127.0.0.1:1/lol-game-data/assets/") for url in fetched))
            self.assertEqual(sum(url.endswith("AhriLoadScreen_14.jpg") for url in fetched), 1)  # a chroma has its skin's art
            lcu.s.get.reset_mock()
            player_stats.save_art(lcu, stats)
            self.assertEqual(lcu.s.get.call_count, 0)  # nothing that is saved is fetched again

    def test_a_card_has_the_skin_rose_puts_on_or_else_the_one_the_client_lists(self):
        from main import player_stats

        game = {"teamOne": [{"puuid": "a", "championId": 103, "summonerName": "A"}, {"puuid": "b", "championId": 1, "summonerName": "B"}],
                "teamTwo": [{"puuid": "c", "championId": 2, "summonerName": "C"}, {"puuid": "d", "championId": 3, "summonerName": "D"}],
                "playerChampionSelections": [{"puuid": "a", "championId": 103, "selectedSkinIndex": 14},
                                             {"puuid": "b", "championId": 1, "selectedSkinIndex": 7},
                                             {"puuid": "c", "championId": 2, "selectedSkinIndex": 5}]}
        lcu = mock.Mock()
        ahri = {"tacticalInfo": {"damageType": "kMagic"}, "playstyleInfo": {"damage": 3}}
        lcu.get.side_effect = lambda path, **_: {"gameData": game} if path.endswith("/session") else ahri if path.endswith("/champions/103.json") else {}
        teams = player_stats.read_players(lcu, {1: 1019, 2: 103001})["teams"]  # Rose's skin for 2 is not a skin of 2
        self.assertEqual([one["skinId"] for team in teams for one in team], [103014, 1019, 2005, 3000])
        # the client's damage type of the champion, and nothing for a champion it says nothing about
        self.assertEqual([(one["adShare"], one["damage"]) for one in teams[0]], [(0.0, 3), (None, 0)])
        self.assertEqual(player_stats.damage_profile(mock.Mock(**{"get.return_value": {"tacticalInfo": {"damageType": "kMixed"}}}), 96),
                         {"adShare": 0.5, "damage": 0})


@unittest.skipUnless(sys.platform == "win32", "the panel is a Windows window")
class StatsPanelWindowTest(unittest.TestCase):
    def test_windows_can_draw_the_panel_and_it_is_fully_solid(self):
        from main.stats_panel import StatsPanel

        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        panel = StatsPanel(root)
        user32 = ctypes.windll.user32
        window = user32.GetParent(panel.top.winfo_id())
        alpha = ctypes.c_ubyte(0)
        # This fails for a layered window that was never told how solid it is, and Windows draws nothing
        # of such a window: on Nov 14 the panel lost its "-alpha" and never appeared in two games
        self.assertTrue(user32.GetLayeredWindowAttributes(window, None, ctypes.byref(alpha), None))
        self.assertEqual(alpha.value, 255)
        panel._draw()  # the picture fits the window, also on a screen smaller than the panel
        self.assertEqual((panel.photo.width(), panel.photo.height()), panel.size)

    def test_it_shows_itself_on_the_loading_screen_and_goes_when_the_game_begins(self):
        from main import player_stats, stats_panel

        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        panel = stats_panel.StatsPanel(root)
        panel.top = mock.Mock(wraps=panel.top, deiconify=mock.Mock(), withdraw=mock.Mock(), attributes=mock.Mock())  # never on the screen
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(player_stats, "guide_dir", lambda: Path(folder)), \
                mock.patch.object(stats_panel, "guide_dir", lambda: Path(folder)), \
                mock.patch.object(stats_panel.GoldBoard, "_game_in_front", lambda: True), mock.patch.object(panel, "_keys_down", lambda: False):
            panel.tick(True)
            self.assertFalse(panel.visible)  # the loading screen, but Rose has saved no stats yet
            player_stats.save({"teams": [[player(me=True)], [player()]]})
            panel.checked_at = 0.0  # the file is looked at once a second
            panel.tick(True)
            self.assertTrue(panel.visible and panel.photo is not None)
            panel.tick(False)
            self.assertFalse(panel.visible)


if __name__ == "__main__":
    unittest.main()
