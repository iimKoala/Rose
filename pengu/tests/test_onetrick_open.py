"""Ctrl+X in the client (the ROSE-OneTrick plugin's message) opens the OneTricks window, except while a game runs."""

import unittest
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
