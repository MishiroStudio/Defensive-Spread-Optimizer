"""Coordinator transaction tests; no network or external snapshot required."""
from pathlib import Path
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from tools import update_data as update


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.initial = {}
        for filename in update.FILES:
            value = [] if filename not in ("data/regulations.json", "data/usage_stats.json") else {
                "current_regulation_id": "reg-m-d", "formats": {}, "regulations": [],
            }
            update.write_json(self.root / filename, value)
            self.initial[filename] = (self.root / filename).read_bytes()
        update.write_json(self.root / update.calculator_review.BASELINE_FILE,
                          update.calculator_review.make_baseline(update.calculator_review.load_data(self.root), {}))
        self.patchers = ExitStack()
        self.addCleanup(self.patchers.close)
        self.snapshot = {"commit": "a" * 40}
        self.loader = self.patchers.enter_context(patch.object(update.showdown_data, "load_snapshot",
                                                              return_value=self.snapshot))
        for name in ("validate_snapshot", "resolved_learnset_sources", "regulation_sources"):
            self.patchers.enter_context(patch.object(update.showdown_data, name))
        self.pokemon = self.patchers.enter_context(patch.object(
            update.pokemon, "migrate_catalog", return_value=([], {
                "unmatched": [], "unrepresented_showdown_forms": [],
            })))
        self.events = []
        def importer(name):
            def run(snapshot, *, apply, data_directory, cache_directory):
                self.assertIs(snapshot, self.snapshot)
                self.assertTrue(apply)
                self.assertNotEqual(data_directory, self.root / "data")
                self.events.append(name)
                id_field = {"abilities": "ability_id", "moves": "move_id",
                            "items": "item_id", "learnsets": "pokemon_id"}
                value = ({"current_regulation_id": "reg-m-d",
                          "regulations": [{"id": "reg-m-d", "pokemon_ids": []}]}
                         if name == "regulations" else
                         [{id_field[name]: 1, "api_name": name, "name_de": name}])
                update.write_json(data_directory / (name + ".json"), value)
            return run
        self.importers = {}
        for name, module, function in (
            ("abilities", update.abilities, "import_abilities"),
            ("moves", update.moves, "import_moves"),
            ("regulations", update.regulations, "import_regulations"),
            ("items", update.items, "import_items"),
            ("learnsets", update.learnsets, "import_learnsets"),
        ):
            self.importers[name] = self.patchers.enter_context(patch.object(module, function, side_effect=importer(name)))
        self.validate = self.patchers.enter_context(patch.object(update, "validate_catalogs",
                                                               return_value={"current_regulation": "reg-m-d"}))
        self.usage = self.patchers.enter_context(patch.object(update.usage, "import_usage_stats"))
        self.report = update.cache(self.root) / "update_report.json"

    def assert_original(self):
        for name, original in self.initial.items():
            self.assertEqual((self.root / name).read_bytes(), original, name)

    def test_preview_then_apply_exact_bytes(self):
        result = update.preview(self.root, ref="master")
        self.loader.assert_called_once_with("master")
        self.assertEqual(self.events, ["abilities", "moves", "regulations", "items", "learnsets"])
        self.assertEqual(result["status"], "ready")
        self.assert_original()
        self.usage.assert_not_called()
        self.loader.side_effect = AssertionError("apply must not fetch")
        stage = update.cache(self.root) / "runs" / result["run_id"]
        report = update.read(stage / "change_report.json")
        self.assertEqual(report["snapshot_commit"], self.snapshot["commit"])
        self.assertEqual(report["sections"]["moves"]["counts"]["added"], 1)
        self.assertIn("Datenänderungsbericht", (stage / "change_report.md").read_text())
        self.assertEqual(result["change_summary"]["counts"]["moves"]["added"], 1)
        applied = update.apply_preview(self.root)
        self.assertEqual(applied["status"], "applied")
        for filename in update.FILES:
            self.assertEqual((self.root / filename).read_bytes(), (stage / filename).read_bytes())
        for filename in result["changed_files"]:
            self.assertEqual((stage / "backup" / filename).read_bytes(), self.initial[filename])
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_failed_import_invalidates_previous_ready_preview(self):
        update.preview(self.root)
        self.importers["items"].side_effect = ValueError("missing structured mechanics")
        with self.assertRaisesRegex(ValueError, "missing structured mechanics"):
            update.preview(self.root)
        self.assertEqual(update.read(self.report)["status"], "blocked")
        self.assertEqual(update.read(self.report)["active_step"], "items")
        self.assert_original()
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_failed_snapshot_invalidates_previous_preview(self):
        update.preview(self.root)
        self.loader.side_effect = ValueError("no snapshot")
        with self.assertRaisesRegex(ValueError, "no snapshot"):
            update.preview(self.root)
        self.assert_original()
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_no_new_forms_without_explicit_discovery(self):
        self.pokemon.return_value[1]["unrepresented_showdown_forms"] = [
            {"showdown_id": "newform", "placeholder": False, "baseline_omission": False}]
        with self.assertRaisesRegex(ValueError, "Unresolved Pokémon"):
            update.preview(self.root)
        self.assert_original()
        self.importers["abilities"].assert_not_called()

    def test_snapshot_file_does_not_fetch(self):
        snapshot_file = self.root / "snapshot.json"
        update.write_json(snapshot_file, self.snapshot)
        # Parsed JSON is equal, but not the same object as the fixture.
        for mock in self.importers.values():
            mock.side_effect = None
        update.preview(self.root, snapshot_path=snapshot_file)
        self.loader.assert_not_called()

    def test_live_edit_blocks_apply(self):
        update.preview(self.root)
        path = self.root / "data/moves.json"
        path.write_text("[123]")
        with self.assertRaisesRegex(ValueError, "Production changed"):
            update.apply_preview(self.root)
        self.assertEqual(path.read_text(), "[123]")
        self.assertEqual((self.root / "data/abilities.json").read_bytes(),
                         self.initial["data/abilities.json"])

    def test_staged_edit_blocks_apply(self):
        result = update.preview(self.root)
        stage = update.cache(self.root) / "runs" / result["run_id"]
        (stage / "data/moves.json").write_text("[123]")
        with self.assertRaisesRegex(ValueError, "Preview changed"):
            update.apply_preview(self.root)
        self.assert_original()

    def test_missing_usage_is_optional(self):
        self.usage.side_effect = FileNotFoundError("new regulation not published")
        result = update.preview(self.root, include_usage=True)
        self.assertEqual(result["status"], "ready")
        self.assertTrue(any("new regulation" in w for w in result["warnings"]))
        self.assertNotIn("data/usage_stats.json", result["changed_files"])
        self.assert_original()

    def test_validation_failure_blocks_apply(self):
        self.validate.side_effect = ValueError("cross-catalog validation")
        with self.assertRaisesRegex(ValueError, "cross-catalog"):
            update.preview(self.root)
        self.assert_original()
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_apply_rolls_back_after_second_file_failure(self):
        result = update.preview(self.root)
        fail = self.root / result["changed_files"][1]
        real_write = update.atomic_write
        def fail_second(path, content):
            if path == fail:
                raise OSError("disk failure")
            return real_write(path, content)
        with patch.object(update, "atomic_write", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "disk failure"):
                update.apply_preview(self.root)
        self.assert_original()
        self.assertEqual(update.read(self.report)["status"], "blocked")

    def test_sprite_staged_and_published_only_after_apply(self):
        filename = "assets/sprites/home/normal/test-form.png"
        from io import BytesIO
        from PIL import Image
        buffer = BytesIO()
        Image.new("RGBA", (100, 50), (255, 0, 0, 255)).save(buffer, "PNG")
        content = buffer.getvalue()
        thumbnail = "assets/sprites/list/normal/test-form.png"
        def discover(catalog, snapshot, report, *, output_root):
            update.atomic_write(output_root / filename, content)
            return catalog
        with patch.object(update.pokemon, "discover_new_forms", side_effect=discover):
            result = update.preview(self.root, discover_new=True)
        self.assertIn(filename, result["changed_files"])
        self.assertIn(thumbnail, result["changed_files"])
        self.assertFalse((self.root / filename).exists())
        self.assertFalse((self.root / thumbnail).exists())
        update.apply_preview(self.root)
        self.assertEqual((self.root / filename).read_bytes(), content)
        with Image.open(self.root / thumbnail) as image:
            self.assertEqual(image.size, (64, 32))

    def test_change_report_edit_blocks_apply(self):
        result = update.preview(self.root)
        stage = update.cache(self.root) / "runs" / result["run_id"]
        (stage / "change_report.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Change report changed"):
            update.apply_preview(self.root)
        self.assert_original()

    def test_report_generation_failure_blocks_apply(self):
        update.preview(self.root)
        with patch.object(update.data_change_report, "build_report", side_effect=ValueError("report failure")):
            with self.assertRaisesRegex(ValueError, "report failure"):
                update.preview(self.root)
        self.assertEqual(update.read(self.report)["active_step"], "change_report")
        self.assertEqual(update.read(self.report)["status"], "blocked")
        self.assert_original()
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_champions_review_requires_explicit_apply_and_persists(self):
        real = self.importers["items"].side_effect
        def introduced_item(snapshot, *, apply, data_directory, cache_directory):
            real(snapshot, apply=apply, data_directory=data_directory, cache_directory=cache_directory)
            items = update.read(data_directory / "items.json")
            items[0]["legal_in_regulations"] = ["reg-m-d"]
            update.write_json(data_directory / "items.json", items)
        self.importers["items"].side_effect = introduced_item
        result = update.preview(self.root)
        self.assertEqual(result["calculator_review"]["champions_pending_count"], 1)
        with self.assertRaisesRegex(ValueError, "Champions calculator mechanics"):
            update.apply_preview(self.root)
        self.assert_original()
        update.apply_preview(self.root, allow_calculator_review=True)
        result = update.preview(self.root)
        self.assertEqual(result["calculator_review"]["champions_pending_count"], 1)

    def test_review_baseline_and_report_are_bound_to_preview(self):
        result = update.preview(self.root)
        stage = update.cache(self.root) / "runs" / result["run_id"]
        path = stage / "calculator_review.md"
        path.write_text("changed")
        with self.assertRaisesRegex(ValueError, "Calculator review report changed"):
            update.apply_preview(self.root)
        self.assert_original()
        update.preview(self.root)
        path = self.root / update.calculator_review.BASELINE_FILE
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            update.apply_preview(self.root)
        self.assert_original()

    def test_require_verified_refuses_unverified_candidate(self):
        update.preview(self.root)
        with self.assertRaisesRegex(ValueError, "No verified candidate"):
            update.apply_preview(self.root, require_verified=True)
        self.assert_original()

    def fake_verification(self, root, stage, manifest):
        log = stage / "verification.log"
        log.write_text("test results")
        return {"status": "passed", "checks": ["python", "showdown_exporter", "pwa"],
                "source_sha256": "source-hash", "log_sha256": update.digest(log)}

    def test_verified_candidate_is_bound_to_source_and_log(self):
        with patch.object(update.verify_data_update, "verify_staged", side_effect=self.fake_verification):
            result = update.preview(self.root, verify=True)
        self.assert_original()
        with patch.object(update.verify_data_update, "fingerprint", return_value="different"):
            with self.assertRaisesRegex(ValueError, "Verification evidence or project inputs changed"):
                update.apply_preview(self.root, require_verified=True)
        self.assert_original()
        with patch.object(update.verify_data_update, "fingerprint", return_value="source-hash"):
            applied = update.apply_preview(self.root, require_verified=True)
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(result["verification"]["status"], "passed")

    def test_log_edit_blocks_apply_even_without_require_flag(self):
        with patch.object(update.verify_data_update, "verify_staged", side_effect=self.fake_verification):
            result = update.preview(self.root, verify=True)
        stage = update.cache(self.root) / "runs" / result["run_id"]
        (stage / "verification.log").write_text("edited")
        with patch.object(update.verify_data_update, "fingerprint", return_value="source-hash"):
            with self.assertRaisesRegex(ValueError, "Verification evidence"):
                update.apply_preview(self.root)
        self.assert_original()

    def test_failed_verification_invalidates_prior_candidate(self):
        update.preview(self.root)
        with patch.object(update.verify_data_update, "verify_staged", side_effect=ValueError("test failed")):
            with self.assertRaisesRegex(ValueError, "test failed"):
                update.preview(self.root, verify=True)
        self.assertEqual(update.read(self.report)["status"], "blocked")
        self.assertEqual(update.read(self.report)["active_step"], "verification")
        self.assert_original()
        with self.assertRaisesRegex(ValueError, "No applicable"):
            update.apply_preview(self.root)

    def test_unsafe_manifest_path_rejected(self):
        result = update.preview(self.root)
        result["base"]["../outside"] = None
        result["staged"]["../outside"] = "invalid"
        result["changed_files"].append("../outside")
        update.write_json(self.report, result)
        with self.assertRaisesRegex(ValueError, "Unexpected update path"):
            update.apply_preview(self.root)
        self.assert_original()


if __name__ == "__main__":
    unittest.main()
