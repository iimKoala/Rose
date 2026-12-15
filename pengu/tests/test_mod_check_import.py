"""Adding mods has Rose check them with LTK Manager's own rules, in Rose itself
(injection.tools.mod_check): an added mod is checked and repaired outside a queue,
champion select or game; one with problems no repair fixes is not added."""

import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from injection.baseskin import library as base_skin_library
from pengu.communication import message_handler

GAME = "C:/Riot Games/League of Legends/Game"
FIX = "injection.baseskin.library.fix_stored_mod"
SKINHACK = {"rule": "bin/skinhack", "title": "Skinhack",
            "description": "A base skin that uses the mesh or the name of another skin of its champion"}


def handler(phase="Lobby", injecting=False, game_dir=GAME):
    """A MessageHandler with no window: an injection manager that only knows
    the game folder and whether an injection runs, and a client phase."""
    instance = object.__new__(message_handler.MessageHandler)
    instance.injection_manager = SimpleNamespace(
        injector=SimpleNamespace(game_dir=game_dir), _injection_in_progress=injecting)
    instance.shared_state = SimpleNamespace(phase=phase)
    instance.sent = []
    instance._send_response = lambda message: instance.sent.append(json.loads(message))
    return instance


def item(name="gojo-ezreal-v1.0.0"):
    """An added mod as the import flow reports it."""
    return {"fileName": f"{name}.fantome", "path": f"C:/mods/{name}", "modName": name,
            "relativePath": f"skins/81000/{name}.fantome"}


def fixed(fixes=3):
    """A FixResult as injection.baseskin's fix returns it."""
    findings = SimpleNamespace(names=[("EzrealSkin21", "BaseEzreal")] * fixes, meshes=[], audio_merges=0,
                               unit_renames=0, bank_moves=0, event_names_unlisted=0, notes=["name: ezreal: ..."])
    return SimpleNamespace(changed=fixes > 0, fixes=fixes, findings=findings)


class ModCheckOnImportTests(unittest.TestCase):

    def test_a_checked_mod_keeps_its_verdict(self):
        verdicts = ({"health": "healthy", "repaired": 0, "fixable": 0, "problems": []},
                    {"health": "repairable", "repaired": 5500, "fixable": 0, "problems": [], "warnings": ["x"]})
        for verdict in verdicts:
            with self.subTest(health=verdict["health"]):
                instance = handler()
                spy = MagicMock(return_value=verdict)
                with patch.object(message_handler.mod_check, "check", spy):
                    kept = instance._check_imported_mods([item()], [], MagicMock())

                spy.assert_called_once_with(Path("C:/mods/gojo-ezreal-v1.0.0"), GAME, "gojo-ezreal-v1.0.0")
                self.assertIs(kept[0]["health"], verdict)
                self.assertEqual(instance.sent, [{"type": "mod-import-checking", "fileCount": 1}])

    def test_a_mod_ltk_manager_would_turn_off_is_removed_and_reported(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "repairable", "repaired": 3224, "fixable": 0, "problems": [SKINHACK]})

        with patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock())

        self.assertEqual(kept, [])

    def test_another_problem_ltk_manager_cannot_repair_is_reported_with_its_reason(self):
        problem = {"rule": "audio/bank-id", "title": "Bank", "description": "An audio bank the game will not load"}
        instance = handler()
        errors = []

        with patch.object(message_handler.mod_check, "check",
                          return_value={"health": "unrepairable", "repaired": 0, "fixable": 1, "problems": [problem]}):
            instance._check_imported_mods([item()], errors, MagicMock())

        self.assertEqual((errors[0]["code"], errors[0]["reason"]),
                         ("ltk_rejected", "An audio bank the game will not load"))

    def test_a_rejected_mod_that_could_not_be_removed_stays_with_the_verdict(self):
        verdict = {"health": "unrepairable", "repaired": 0, "fixable": 1, "problems": [SKINHACK]}
        for remove in (MagicMock(side_effect=OSError("in use")), MagicMock(return_value=False)):
            with self.subTest(remove=remove):
                instance = handler()
                errors = []

                with patch.object(message_handler.mod_check, "check", return_value=verdict):
                    kept = instance._check_imported_mods([item()], errors, remove)

                self.assertIs(kept[0]["health"], verdict)
                self.assertEqual(errors[0]["code"], "ltk_cleanup_failed")
                self.assertIn("still in your library", errors[0]["error"])

    def test_a_check_that_raised_leaves_the_mod_as_it_was_added(self):
        instance = handler()

        with patch.object(message_handler.mod_check, "check", side_effect=OSError("checker crashed")):
            kept = instance._check_imported_mods([item()], [], MagicMock())

        self.assertEqual(len(kept), 1)
        self.assertNotIn("health", kept[0])

    def test_nothing_is_checked_in_a_queue_champion_select_or_while_injecting(self):
        for phase, injecting in (("Matchmaking", False), ("ReadyCheck", False), ("ChampSelect", False),
                                 ("FINALIZATION", False), ("GameStart", False), ("InProgress", False),
                                 ("Reconnect", False), ("Lobby", True)):
            with self.subTest(phase=phase, injecting=injecting):
                instance = handler(phase, injecting)
                spy = MagicMock()

                with patch.object(message_handler.mod_check, "check", spy):
                    kept = instance._check_imported_mods([item()], [], MagicMock())

                spy.assert_not_called()
                self.assertEqual(len(kept), 1)
                self.assertEqual(instance.sent, [])

    def test_a_check_gives_way_when_the_client_queues(self):
        """A check started in the lobby held into champion select (#486): once the client queues,
        the mods left in the batch are not checked"""
        instance = handler("Lobby")

        def check(*args):
            instance.shared_state.phase = "Matchmaking"
            return {"health": "healthy", "repaired": 0, "fixable": 0, "problems": []}
        spy = MagicMock(side_effect=check)

        with patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item(), item("second-mod")], [], MagicMock())

        self.assertEqual(spy.call_count, 1)
        self.assertEqual(len(kept), 2)

    def test_a_saved_mod_added_again_is_not_checked(self):
        instance = handler()
        added = item()
        added["savedAlready"] = True
        spy = MagicMock()

        with patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([added], [], MagicMock())

        spy.assert_not_called()
        self.assertNotIn("health", kept[0])
        self.assertEqual(instance.sent, [{"type": "mod-import-checking", "fileCount": 1}],
                         "the plugins are told the check ran before its per-mod gate")


class BaseSkinFixTests(unittest.TestCase):

    def test_a_fixed_skin_is_kept_with_what_was_fixed(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "healthy", "repaired": 0, "fixable": 0, "problems": []})

        with patch(FIX, return_value=fixed(302)) as fix, patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        fix.assert_called_once_with(None, Path("C:/mods/gojo-ezreal-v1.0.0"), Path(GAME))
        self.assertEqual(kept[0]["baseSkin"], {"fixes": 302})
        spy.assert_called_once()  # Rose then checks the fixed mod

    def test_a_skin_that_already_matches_gets_no_note(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "healthy", "repaired": 0, "fixable": 0, "problems": []})

        with patch(FIX, return_value=fixed(0)), patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        self.assertNotIn("baseSkin", kept[0])
        spy.assert_called_once()

    def test_the_fix_runs_in_champion_select_when_a_game_wants_the_mods(self):
        """The fix needs the game's files, not idle: it runs while the client is in champion select;
        Rose's check then waits (the phase is busy)"""
        instance = handler("ChampSelect")
        spy = MagicMock()

        with patch(FIX, return_value=fixed(5)) as fix, patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        fix.assert_called_once()
        self.assertEqual(kept[0]["baseSkin"], {"fixes": 5})
        spy.assert_not_called()
        self.assertEqual(instance.sent, [])

    def test_the_fix_waits_for_the_client_to_be_idle_during_a_game_or_an_injection(self):
        for phase, injecting in (("FINALIZATION", False), ("GameStart", False), ("InProgress", False),
                                 ("Reconnect", False), ("Lobby", True)):
            with self.subTest(phase=phase, injecting=injecting):
                instance = handler(phase, injecting)
                spy = MagicMock()

                with patch(FIX) as fix, patch.object(message_handler.mod_check, "check", spy):
                    kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

                fix.assert_not_called()
                self.assertEqual(len(kept), 1)

    def test_map_font_and_other_mods_are_not_fixed(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "healthy", "repaired": 0, "fixable": 0, "problems": []})

        with patch(FIX) as fix, patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=False)

        fix.assert_not_called()
        self.assertEqual(len(kept), 1)
        spy.assert_called_once()

    def test_a_fix_that_fails_leaves_the_mod_as_it_was_added(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "healthy", "repaired": 0, "fixable": 0, "problems": []})

        with patch(FIX, side_effect=OSError("disk full")), patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        self.assertEqual(len(kept), 1)
        self.assertNotIn("baseSkin", kept[0])
        spy.assert_called_once()

    def test_a_fix_that_cannot_be_loaded_does_not_fail_the_import(self):
        instance = handler()
        spy = MagicMock(return_value={"health": "healthy", "repaired": 0, "fixable": 0, "problems": []})

        with patch.dict(sys.modules, {"injection.baseskin.library": None}), \
                patch.object(message_handler.mod_check, "check", spy):
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        self.assertEqual(len(kept), 1)
        spy.assert_called_once()

    def test_nothing_is_fixed_without_the_games_folder(self):
        instance = handler(game_dir=None)

        with patch(FIX) as fix, patch.object(message_handler.mod_check, "check") as spy:
            kept = instance._check_imported_mods([item()], [], MagicMock(), skins=True)

        fix.assert_not_called()
        spy.assert_not_called()
        self.assertEqual(instance.sent, [])
        self.assertEqual(len(kept), 1)

    def test_a_skin_is_checked_only_once_the_base_skin_fix_lets_go_of_it(self):
        """An idle pass rewriting the skin and Rose's repair written into it would meet on the open file,
        which Windows refuses: the check waits"""
        checked = threading.Event()

        def check(*args):
            checked.set()
            return {"health": "healthy", "repaired": 0, "fixable": 0, "problems": []}

        instance = handler()
        with patch.object(message_handler.mod_check, "check", side_effect=check):
            with base_skin_library.stored_skin_rewrite():
                worker = threading.Thread(target=instance._check_imported_mods, args=([item()], [], MagicMock()))
                worker.start()
                self.addCleanup(worker.join, 10)
                self.assertFalse(checked.wait(0.5), "checked while the base-skin fix held the skin")
            worker.join(10)

        self.assertTrue(checked.is_set())
        self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()