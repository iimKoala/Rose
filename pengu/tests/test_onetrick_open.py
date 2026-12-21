"""Ctrl+X in the client (the ROSE-OneTrick plugin's message) opens the OneTricks window, except while a game runs."""

import unittest
from unittest.mock import Mock, patch

from pengu.communication import message_handler


class OneTrickOpenTests(unittest.TestCase):
    def press(self, in_game: bool) -> bool:
        """Whether the window was opened by the plugin's message, sent the way the bridge hands it over"""
        instance = object.__new__(message_handler.MessageHandler)
        with (
            patch("main.account_login.game_in_progress", return_value=in_game),
            patch("main.account_gui.open_onetrick") as opened,
        ):
            instance._route("onetrick-open", {"type": "onetrick-open"})
        return opened.called

    def test_opens_in_the_client(self):
        self.assertTrue(self.press(in_game=False))

    def test_stays_shut_during_a_game(self):
        self.assertFalse(self.press(in_game=True))

    def test_the_message_runs_off_the_bridges_loop(self):
        self.assertIn("onetrick-open", message_handler.BACKGROUND_MESSAGE_TYPES)

    def brought_forward(self, windows: list, in_front: int, running: list) -> tuple:
        """(whether the starting window was brought to the front, how often it was waited for). *windows*:
        what is found at each look; *running*: whether the window's program still runs at each look"""
        from main import account_gui

        proc, waits = Mock(), []
        proc.poll.side_effect = [None if alive else 0 for alive in running]
        with (
            patch.object(account_gui, "_rose_windows", side_effect=windows),
            patch.object(account_gui, "_show_window") as shown,
            patch.object(account_gui, "ctypes") as windows_api,
        ):
            windows_api.windll.user32.GetForegroundWindow.return_value = in_front
            account_gui._front_when_open(account_gui.ONETRICK_TITLE, proc, waits.append)
        return shown.called, len(waits)

    def test_a_window_that_opens_behind_the_client_is_brought_to_the_front(self):
        self.assertEqual(self.brought_forward([[], [], [77]], in_front=5, running=[True] * 3), (True, 2))

    def test_a_window_already_in_front_is_left_alone(self):  # opened from the tray: no flicker
        self.assertEqual(self.brought_forward([[77]], in_front=77, running=[True]), (False, 0))

    def test_it_stops_waiting_when_the_window_never_comes(self):
        self.assertEqual(self.brought_forward([[], []], in_front=5, running=[True, True, False]), (False, 2))


if __name__ == "__main__":
    unittest.main()
