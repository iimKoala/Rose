"""The fork's guard: after two games in a row that left play within seconds of their loading screen with
Rose's mods in them, Rose turns its mods off by itself (injection/core/early_exits.py, mods_switch).

The game logs here are made of real lines of Nov 25, in a temporary folder; no game or tray.
"""

import tempfile
import unittest
from pathlib import Path

from injection.core import early_exits

ENTER = "000003.433| ALWAYS|  FLOW| Switching Game State from GAMESTATE_SPAWN to GAMESTATE_GAMELOOP for reason Received Game Start Packet."
NOISE = "000003.484| ALWAYS| GAMESTATE_GAMELOOP UpdateVis"
QUIT = "000008.441| ALWAYS|  FLOW| Switching Game State from GAMESTATE_GAMELOOP to GAMESTATE_PRE_EXIT for reason Quit Game Confirmed"
CLOSED = "\n".join((ENTER, NOISE, QUIT))
PLAYED = "\n".join((ENTER, NOISE, "001803.120| ALWAYS|  FLOW| Switching Game State from GAMESTATE_GAMELOOP to GAMESTATE_ENDGAME for reason Game Over"))
KILLED = "\n".join((ENTER, NOISE))  # Rose closed it for a restart, or it crashed: no leaving line


class PlayedSecondsTests(unittest.TestCase):
    def test_the_time_between_entering_play_and_leaving_it(self):
        self.assertAlmostEqual(early_exits.played_seconds(CLOSED), 5.008, places=3)
        self.assertAlmostEqual(early_exits.played_seconds(PLAYED), 1799.687, places=3)

    def test_a_log_without_both_moments_cannot_be_told(self):
        for text in (KILLED, ENTER, "", NOISE, "\n".join((QUIT, ENTER)), "not a log at all"):
            self.assertIsNone(early_exits.played_seconds(text), text[:40])

    def test_a_line_without_its_time_cannot_be_told(self):
        self.assertIsNone(early_exits.played_seconds("\n".join((ENTER, QUIT.split("|", 1)[1]))))


class CountTests(unittest.TestCase):
    def test_two_in_a_row_with_mods_and_nothing_else_counts(self):
        guard = early_exits.EarlyExits()
        self.assertFalse(guard.game_over(2.0, True))
        self.assertFalse(guard.game_over(None, True), "cannot be told: the count stays")
        self.assertFalse(guard.game_over(2.0, False), "a game without mods says nothing about mods")
        self.assertTrue(guard.game_over(1.7, True))
        self.assertFalse(guard.game_over(2.0, True), "the count began anew")
        self.assertFalse(guard.game_over(1800.0, True), "a game that ran")
        self.assertFalse(guard.game_over(2.0, True))

    def test_a_quit_by_hand_is_not_early(self):
        guard = early_exits.EarlyExits()
        for _ in range(5):
            self.assertFalse(guard.game_over(early_exits.EARLY_EXIT_S, True), "ten seconds of play and more is a player's quit")


class GameFolderCase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        self.game = self.root / "League of Legends" / "Game"
        self.game.mkdir(parents=True)
        self.logs = self.root / "League of Legends" / "Logs" / "GameLogs"

    def log(self, folder: str, text: str) -> None:
        (self.logs / folder).mkdir(parents=True, exist_ok=True)
        (self.logs / folder / f"{folder}_r3dlog.txt").write_text(text, encoding="utf-8")
        (self.logs / folder / f"{folder}_netlog.txt").write_text("not this one", encoding="utf-8")


class NewestLogTests(GameFolderCase):
    def test_the_newest_game_is_the_folder_whose_name_sorts_last(self):
        self.log("2026-11-25T21-12-45", PLAYED)
        self.log("2026-11-25T21-15-27", CLOSED)
        self.log("2026-11-21T17-10-56", PLAYED)

        self.assertEqual(early_exits.newest_game_log(self.game).name, "2026-11-25T21-15-27_r3dlog.txt")
        self.assertAlmostEqual(early_exits.read_played(self.game), 5.008, places=3)

    def test_no_logs_no_folder_or_no_game_folder_is_nothing(self):
        self.assertIsNone(early_exits.newest_game_log(self.game))
        self.assertIsNone(early_exits.read_played(self.game))
        self.assertIsNone(early_exits.newest_game_log(None))
        (self.logs / "2026-11-25T21-15-27").mkdir(parents=True)
        self.assertIsNone(early_exits.read_played(self.game), "a game folder without its log yet")
if __name__ == "__main__":
    unittest.main()
