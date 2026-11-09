"""mod_checker runs rose-mod-check.exe (LTK Manager's rules, without LTK Manager) and reads its verdict."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from injection.tools import mod_checker

HEALTHY = {"health": "healthy", "fixable": 0, "counts": {"fatals": 0, "errors": 0, "warnings": 0, "infos": 0}, "rules": []}
SKINHACK = {"rule": "bin/skinhack", "title": "Another skin's model", "description": "This base skin uses the mesh of another skin.",
            "severity": "error", "count": 1, "fixable": 0}


class CheckModFileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="rose_modcheck_"))
        self.checker = self.root / "rose-mod-check.exe"
        self.checker.write_bytes(b"MZ")
        self.archive = self.root / "Talon Mahoraga.fantome"
        self.archive.write_bytes(b"PK")
        self.calls = []
        patcher = patch.object(mod_checker, "CHECKER", self.checker)
        patcher.start()
        self.addCleanup(patcher.stop)

    def answer(self, stdout="", code=0, error=None):
        def run(command, **kwargs):
            self.calls.append((command, kwargs))
            if error is not None:
                raise error
            return SimpleNamespace(returncode=code, stdout=stdout.encode("utf-8"), stderr=b"")
        return patch.object(mod_checker.subprocess, "run", run)

    def test_a_verdict_is_read_from_the_last_line(self):
        with self.answer("starting\n" + json.dumps(HEALTHY) + "\n"):
            self.assertEqual(mod_checker.check_mod_file(self.archive, r"C:\Riot Games\League of Legends\Game"), HEALTHY)

    def test_the_league_folder_is_the_parent_of_game(self):
        with self.answer(json.dumps(HEALTHY)):
            mod_checker.check_mod_file(self.archive, r"C:\Riot Games\League of Legends\Game")
        command, kwargs = self.calls[0]
        self.assertEqual(command, [str(self.checker), str(self.archive), "--league", str(Path(r"C:\Riot Games\League of Legends"))])
        self.assertTrue(kwargs["capture_output"])
        self.assertEqual(kwargs["timeout"], mod_checker.CHECK_TIMEOUT_S)

    def test_no_game_folder_runs_without_league(self):
        with self.answer(json.dumps(HEALTHY)):
            mod_checker.check_mod_file(self.archive, None)
        self.assertEqual(self.calls[0][0], [str(self.checker), str(self.archive)])

    def test_a_missing_checker_gives_no_verdict(self):
        self.checker.unlink()
        with self.answer(json.dumps(HEALTHY)):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))
        self.assertEqual(self.calls, [])

    def test_an_unreadable_mod_gives_no_verdict(self):
        with self.answer(json.dumps({"error": "not a zip"}), code=1):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))

    def test_output_that_is_not_json_gives_no_verdict(self):
        with self.answer("thread 'main' panicked", code=101):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))

    def test_no_output_gives_no_verdict(self):
        with self.answer(""):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))

    def test_a_timeout_gives_no_verdict(self):
        with self.answer(error=subprocess.TimeoutExpired("rose-mod-check", 120)):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))

    def test_a_program_that_cannot_start_gives_no_verdict(self):
        with self.answer(error=OSError("blocked")):
            self.assertIsNone(mod_checker.check_mod_file(self.archive))


class RejectedTests(unittest.TestCase):
    def test_an_unrepairable_error_is_rejected(self):
        self.assertEqual(mod_checker.rejected({"rules": [SKINHACK]}), [
            {"rule": "bin/skinhack", "title": "Another skin's model", "description": "This base skin uses the mesh of another skin."}])

    def test_a_fatal_ltk_manager_can_repair_is_kept(self):
        rule = {"rule": "bin/property-type", "title": "Meta property type mismatch", "description": "",
                "severity": "fatal", "count": 28, "fixable": 28}
        self.assertEqual(mod_checker.rejected({"rules": [rule]}), [])

    def test_a_partly_repairable_error_is_rejected(self):
        self.assertEqual(len(mod_checker.rejected({"rules": [dict(SKINHACK, count=3, fixable=2)]})), 1)

    def test_warnings_and_infos_are_not_rejected(self):
        rules = [dict(SKINHACK, severity="warning"), dict(SKINHACK, severity="info")]
        self.assertEqual(mod_checker.rejected({"rules": rules}), [])

    def test_a_verdict_without_rules_rejects_nothing(self):
        self.assertEqual(mod_checker.rejected(HEALTHY), [])
        self.assertEqual(mod_checker.rejected({}), [])


if __name__ == "__main__":
    unittest.main()
