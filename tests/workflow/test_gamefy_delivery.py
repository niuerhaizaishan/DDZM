"""Exercise publication guards without contacting a platform or changing a card."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/workflow/gamefy_delivery.py"
SPEC = importlib.util.spec_from_file_location("gamefy_delivery", SCRIPT)
delivery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(delivery)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / "repo"
        self.game = self.repo / "game"
        self.game.mkdir(parents=True)
        (self.game / "publish").mkdir()
        (self.game / "publish/index.html").write_text("<title>Game</title>", encoding="utf-8")
        delivery.write_json(self.game / "dzmm.json", {
            "cardId": 123, "site": "https://www.dzmm.ai", "publishDir": "publish"
        })
        self.registry = self.base / "registry.json"
        delivery.write_json(self.registry, {"projects": {"game": {
            "root": "game", "card_id": "123", "site": "https://www.dzmm.ai",
            "backend": "platform-functions", "checks": [["python", "-c", "print('ok')"]],
            "build": []
        }}})
        self.out = self.base / "run"
        self.out.mkdir()

    def args(self, action, **overrides):
        values = dict(action=action, repo_root=self.repo, registry=self.registry, game="game",
                      expected_card_id="123", site=None, output_dir=self.out,
                      profile="verified-profile", acceptance=None, label="candidate",
                      timeout=10, locks_root=self.base / "locks")
        values.update(overrides)
        return argparse.Namespace(**values)

    def evidence(self):
        digest, _ = delivery.fingerprint(self.game, ["publish", "functions", "rt"])
        common = {"game": "game", "project_root": str(self.game), "fingerprint": digest,
                  "passed": True}
        delivery.write_json(self.out / "verify.json", common)
        delivery.write_json(self.out / "platform-check.json", {**common, "profile": "verified-profile"})
        proof = self.out / "browser-report.txt"
        proof.write_text("Observed acceptance scenarios", encoding="utf-8")
        delivery.write_json(self.out / "gamefy-acceptance.json", {
            **common, "verifier": "test-verifier", "evidence_paths": [str(proof)],
            "checks": {name: True for name in (
                "startup", "main_loop", "save_reload", "failure_retry", "mobile_layout")}
        })

    def test_wrong_card_and_site_are_rejected(self):
        for overrides in ({"expected_card_id": "999"}, {"site": "https://other.example"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                delivery.execute(self.args("plan", **overrides))

    def test_source_change_invalidates_evidence_before_network_calls(self):
        self.evidence()
        (self.game / "publish/index.html").write_text("changed", encoding="utf-8")
        with patch.object(delivery, "run") as run, self.assertRaisesRegex(ValueError, "stale"):
            delivery.execute(self.args("publish"))
        run.assert_not_called()

    def test_incomplete_browser_acceptance_blocks_publication(self):
        self.evidence()
        acc = delivery.read_json(self.out / "gamefy-acceptance.json")
        acc["checks"]["save_reload"] = False
        delivery.write_json(self.out / "gamefy-acceptance.json", acc)
        with patch.object(delivery, "run") as run, self.assertRaisesRegex(ValueError, "scenario"):
            delivery.execute(self.args("publish"))
        run.assert_not_called()

    def test_real_local_check_captures_success_and_failure(self):
        report, code = delivery.execute(self.args("verify"))
        self.assertEqual(code, 0)
        self.assertTrue(report["passed"])
        self.assertIn("ok", Path(report["results"][0]["log"]).read_text())
        registry = delivery.read_json(self.registry)
        registry["projects"]["game"]["checks"] = [["python", "-c", "raise SystemExit(7)"]]
        delivery.write_json(self.registry, registry)
        report, code = delivery.execute(self.args("verify"))
        self.assertEqual(code, 1)
        self.assertEqual(report["results"][0]["exit_code"], 7)

    def test_publication_records_intent_and_blocks_blind_retry(self):
        self.evidence()
        seen = []

        def fake_run(command, cwd, log, timeout):
            seen.append(command)
            return {"command": command, "exit_code": 0, "log": str(log)}

        with patch.object(delivery, "run", side_effect=fake_run), patch.object(
            delivery.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="")
        ):
            report, code = delivery.execute(self.args("publish"))
            self.assertEqual(code, 0)
            self.assertTrue(report["publication_attempted"])
            self.assertEqual(seen[1][1:4], ["deploy", "--yes", "--verify"])
            self.assertFalse(any("listing" in command for command in seen))
            with self.assertRaisesRegex(ValueError, "already attempted"):
                delivery.execute(self.args("publish"))
        self.assertEqual(len(seen), 3)
        self.assertFalse((self.out / "operation.lock").exists())
        self.assertEqual(list((self.base / "locks").glob("*.lock")), [])

    def test_failed_deploy_retains_attempt_for_reconciliation(self):
        self.evidence()
        def fail(command, cwd, log, timeout):
            return {"command": command, "exit_code": 124, "log": str(log)}
        with patch.object(delivery, "run", side_effect=fail), patch.object(
            delivery.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="")
        ):
            report, code = delivery.execute(self.args("publish"))
        self.assertEqual(code, 1)
        self.assertTrue(delivery.read_json(self.out / "publish.json")["publication_attempted"])
        self.assertFalse(report["passed"])

    def test_private_key_and_path_escape_are_rejected(self):
        with self.assertRaises(ValueError):
            delivery.inside(self.repo, "../outside")
        (self.game / "publish/server.key").write_text("private", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Private"):
            delivery.execute(self.args("plan"))

    def test_external_backend_requires_formal_compatibility(self):
        self.evidence()
        digest, _ = delivery.fingerprint(self.game, ["publish", "functions", "rt"])
        with self.assertRaisesRegex(ValueError, "External backend"):
            delivery.validate_acceptance(self.out / "gamefy-acceptance.json", "game", digest,
                                         self.game, True)

    def test_build_required_projects_cannot_publish_without_build_receipt(self):
        self.evidence()
        registry = delivery.read_json(self.registry)
        registry["projects"]["game"]["build"] = [["python", "-c", "print('build')"]]
        delivery.write_json(self.registry, registry)
        with patch.object(delivery, "run") as run, self.assertRaises((OSError, ValueError)):
            delivery.execute(self.args("publish"))
        run.assert_not_called()

    def test_build_source_changes_invalidate_fingerprint(self):
        registry = delivery.read_json(self.registry)
        registry["projects"]["game"]["build_inputs"] = ["src"]
        (self.game / "src").mkdir()
        source = self.game / "src/core.js"
        source.write_text("old", encoding="utf-8")
        info = delivery.project_info(self.repo, registry, "game")
        first, _ = delivery.fingerprint(self.game, info[-1])
        source.write_text("new", encoding="utf-8")
        second, _ = delivery.fingerprint(self.game, info[-1])
        self.assertNotEqual(first, second)

    def test_card_lock_blocks_other_task(self):
        lock = self.base / "locks/card.lock"
        with delivery.operation_lock(lock):
            with self.assertRaisesRegex(ValueError, "locked"):
                with delivery.operation_lock(lock):
                    self.fail("Concurrent publisher acquired the same lock")
        self.assertFalse(lock.exists())

    def test_windows_cli_labels_are_arguments_not_shell_code(self):
        shim = self.base / "gamefy.cmd"
        shim.touch()
        entry = self.base / "node_modules/@dzmm/gamefy-cli/dist/index.js"
        entry.parent.mkdir(parents=True)
        entry.write_text("", encoding="utf-8")
        label = "release&echo[inert]"
        def which(name):
            return str(shim) if name == "gamefy" else "node.exe"
        with patch.object(delivery.shutil, "which", side_effect=which):
            command = delivery.expand_command(["gamefy", "deploy", "--label", label], self.game)
        self.assertEqual(command, ["node.exe", str(entry), "deploy", "--label", label])


if __name__ == "__main__":
    unittest.main()
